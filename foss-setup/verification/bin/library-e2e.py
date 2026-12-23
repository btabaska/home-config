#!/usr/bin/env python3
"""library-e2e (lai-32) — consumer-end probes for library.tabaska.us, the homelab library MCP
that Hermes Desktop and omp use (Chapo transcripts/clips, saved references, Kiwix, wiki, maps).

  library-e2e.py chapo    MCP handshake + tools/list (all 16), chapo_search finds a known moment,
                          its listen_url page renders the player, the mp3 answers a Range request
                          with 206 audio/mpeg, its clip_url returns real MPEG audio, and a
                          library_save -> library_search -> library_delete round trip (self-cleaning)
  library-e2e.py sources  the other sources THROUGH the MCP: kiwix_search (Wikipedia) + kiwix_read,
                          wiki_search, maps_geocode, web_search (SearXNG)
  library-e2e.py zim      the Tabaska Library ZIM is in the Kiwix catalog, is the file the last build
                          produced (a build older than a day that Kiwix still doesn't serve = the
                          ship or the 05:15 NAS refresh broke), covers every indexed episode, and
                          Kiwix full-text search inside it returns a transcript

Green-but-broken modes caught: token rotated without the clients, Mac rsync stopped (0 episodes /
search finds nothing), archive bind gone (pages render, audio 404s), ffmpeg missing (clip 400),
the ZIM never reaching Kiwix, Kiwix/photon/SearXNG unreachable from the container.
Reads LIBRARY_MCP_TOKEN from the runner env. Prints LIBRARY_OK <mode> … / LIBRARY_BAD <mode> <reason>.
"""
import json
import os
import re
import ssl
import sys
import time
import urllib.request

BASE = os.environ.get("LIBRARY_URL", "https://library.tabaska.us")
KIWIX = os.environ.get("KIWIX_URL", "http://192.168.10.4:8092")
TOKEN = os.environ.get("LIBRARY_MCP_TOKEN", "")
TOOLS = {"chapo_search", "chapo_transcript", "chapo_episodes", "chapo_clip", "library_save", "library_search",
         "library_read", "library_delete", "kiwix_books", "kiwix_search", "kiwix_read", "wiki_search", "wiki_read",
         "maps_geocode", "maps_reverse", "web_search"}
CTX = ssl.create_default_context()
mode = sys.argv[1] if len(sys.argv) > 1 else "chapo"


def bad(msg):
    print(f"LIBRARY_BAD {mode} {msg}")
    sys.exit(0)


def get(url, headers=None, timeout=60):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.status, r.headers.get("content-type", ""), r.read()


_id = 0


def rpc(method, params=None, timeout=120):
    global _id
    _id += 1
    body = json.dumps({"jsonrpc": "2.0", "id": _id, "method": method, "params": params or {}}).encode()
    req = urllib.request.Request(f"{BASE}/mcp", data=body, headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {TOKEN}", "MCP-Protocol-Version": "2025-06-18"})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        d = json.loads(r.read())
    if "error" in d:
        bad(f"{method} rpc error {d['error']}")
    return d["result"]


def call(name, args, timeout=120):
    res = rpc("tools/call", {"name": name, "arguments": args}, timeout)
    if res.get("isError"):
        bad(f"{name} isError {json.dumps(res)[:200]}")
    out = json.loads(res["content"][0]["text"])
    if isinstance(out, dict) and "error" in out:
        bad(f"{name} -> {out['error']}")
    return out


if not TOKEN:
    bad("LIBRARY_MCP_TOKEN not in runner env")
try:
    init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "library-e2e", "version": "1"}})
    if init.get("serverInfo", {}).get("name") != "library":
        bad(f"serverInfo {init.get('serverInfo')}")

    if mode == "chapo":
        names = {t["name"] for t in rpc("tools/list")["tools"]}
        if TOOLS - names:
            bad(f"tools missing: {sorted(TOOLS - names)}")
        eps = call("chapo_episodes", {})
        if eps["count"] < 119:
            bad(f"only {eps['count']} episodes indexed (2026 corpus is 119)")
        r = call("chapo_search", {"query": "mids market", "limit": 3})
        w = next((w for w in r["windows"] if "mids" in w["text"].lower() and "1021" in w["episode"]), None)
        if not w:
            bad(f"known moment (1021 MIDS market) not found: {r.get('windows_total')} windows")
        st, ct, page = get(w["listen_url"])
        if st != 200 or b"<audio" not in page or b"Illusion USA" not in page:
            bad(f"listen page {st} audio={b'<audio' in page}")
        audio = re.search(rb"<audio[^>]+src='([^'#]+)", page).group(1).decode()
        st, ct, data = get(audio if audio.startswith("http") else BASE + audio, {"Range": "bytes=0-65535"})
        if st != 206 or "audio/mpeg" not in ct or len(data) != 65536:
            bad(f"audio range {st} {ct} {len(data)}")
        st, ct, clip = get(w["clip_url"], timeout=120)
        mpeg = clip[:3] == b"ID3" or (len(clip) > 1 and clip[0] == 0xFF and clip[1] & 0xE0 == 0xE0)
        if st != 200 or "audio/mpeg" not in ct or len(clip) < 20000 or not mpeg:
            bad(f"clip {st} {ct} {len(clip)} bytes mpeg={mpeg}")
        tag = f"e2e-probe-{int(time.time())}"
        saved = call("library_save", {"title": f"library-e2e probe {tag}", "text": f"probe body {tag}",
                                      "tags": ["e2e-probe"], "source": "verification"})["saved"]
        try:
            found = call("library_search", {"query": tag.replace("-", " ")})["results"]
            if not any(f["id"] == saved["id"] for f in found):
                bad(f"saved note {saved['id']} not found by search")
            st, _, note = get(saved["url"])
            if st != 200 or tag.encode() not in note:
                bad(f"note page {st}")
        finally:
            call("library_delete", {"id": saved["id"]})
        print(f"LIBRARY_OK chapo episodes={eps['count']} hit={w['at']} clip={len(clip) // 1024}KB note_roundtrip")

    elif mode == "sources":
        k = call("kiwix_search", {"query": "Rochester New York", "book": "wikipedia_en_all", "limit": 3})
        if not k["results"]:
            bad("kiwix wikipedia search empty")
        art = call("kiwix_read", {"path": k["results"][0]["path"], "max_chars": 4000})
        if art["chars"] < 500:
            bad(f"kiwix article tiny ({art['chars']} chars)")
        wk = call("wiki_search", {"query": "strata", "limit": 3})
        if not wk["results"]:
            bad("wiki_search empty")
        g = call("maps_geocode", {"query": "Cobbs Hill Park", "near_lat": 43.13, "near_lon": -77.57, "limit": 3})
        if not any(abs(x["lat"] - 43.137) < 0.05 and abs(x["lon"] + 77.57) < 0.05 for x in g["results"]):
            bad(f"geocode off: {g['results'][:1]}")
        ws = call("web_search", {"query": "Chapo Trap House", "limit": 5}, timeout=60)
        if not ws["results"]:
            bad("SearXNG returned nothing")
        print(f"LIBRARY_OK sources kiwix={k['results'][0]['title']!r} wiki={len(wk['results'])} "
              f"geocode=ok web={len(ws['results'])}")

    elif mode == "zim":
        st, _, h = get(f"{BASE}/healthz")
        h = json.loads(h)
        z = h.get("zim") or {}
        if not z.get("file"):
            bad("no ZIM built yet (state.json missing)")
        if z["episodes"] != h["chapo_episodes"]:
            bad(f"ZIM has {z['episodes']} episodes, index has {h['chapo_episodes']} (build stale)")
        st, _, cat = get(f"{KIWIX}/catalog/v2/entries?count=200&name=tabaska_en_library")
        m = re.search(rb'type="text/html" href="/content/([^"]+)"', cat)
        if not m:
            bad("Tabaska Library not in the Kiwix catalog")
        served = m.group(1).decode()
        age_h = (time.time() - time.mktime(time.strptime(z["built"][:19], "%Y-%m-%dT%H:%M:%S"))) / 3600
        if served != z["file"].removesuffix(".zim") and age_h > 26:
            bad(f"Kiwix serves {served} but the build from {age_h:.0f} h ago is {z['file']} (ship/refresh broken)")
        st, _, res = get(f"{KIWIX}/search?pattern=mids+market&books.filter.name=tabaska_en_library&format=xml"
                         f"&pageLength=3", timeout=90)
        if b"/chapo/" not in res:
            bad("Kiwix search inside Tabaska Library found no transcript")
        print(f"LIBRARY_OK zim served={served} episodes={z['episodes']} notes={z['notes']}")
    else:
        bad("usage: library-e2e.py chapo|sources|zim")
except SystemExit:
    raise
except Exception as e:  # noqa: BLE001 — any transport failure is the finding
    bad(f"{type(e).__name__}: {str(e)[:200]}")
