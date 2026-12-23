"""Homelab library: one MCP endpoint + small web pages over the LAN-only sources.

MCP (bearer token) at /mcp for Hermes Desktop and omp:
  Chapo Trap House transcripts (search, read, clip), saved references (save/search/read/delete),
  Kiwix ZIM library, the homelab wiki, offline maps geocoder, SearXNG web search.
Web (no auth; Caddy keeps it LAN/tailnet only) at library.tabaska.us:
  /                  search box + episode list
  /chapo/<slug>?t=N  player that starts at N seconds + the whole transcript
  /audio/<path>      the archive mp3s (range requests)
  /clip.mp3?b=slug:start-end[&b=…]&name=  cut on demand, cached in /data/clips
  /notes/<id>        a saved reference
Runs on the mini so it works whichever OS the rig is in.
"""
import asyncio
import hashlib
import html
import json
import logging
import os
import re
import subprocess
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

import httpx
import markdown
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response

import store
from store import hms, parse_time

TOKEN = os.environ["LIBRARY_MCP_TOKEN"]
KIWIX = os.environ.get("KIWIX_URL", "http://192.168.10.4:8092")
KIWIX_PUBLIC = "https://kiwix.tabaska.us"
SEARXNG = os.environ.get("SEARXNG_URL", "http://searxng:8080")
PHOTON = os.environ.get("PHOTON_URL", "http://photon:2322")
WIKI = os.environ.get("WIKI_URL", "https://wiki.tabaska.us")
CLIPS = store.DATA / "clips"
MAX_CLIP_SECONDS = 3600

mcp = MCPServer(
    name="library",
    instructions=(
        "Brandon's homelab library (LAN-only). Chapo Trap House 2026 transcripts with listen/clip links, "
        "saved references (things he or you chose to keep), the Kiwix offline library (Wikipedia, "
        "Wiktionary, StackExchange, dev docs, game wikis, iFixit), the homelab wiki (how his fleet is run), "
        "an offline US geocoder, and private SearXNG web search. Give him the returned links: they open "
        "on his phone and Mac at home or over Tailscale."),
)
logging.getLogger("httpx").setLevel(logging.WARNING)
# an all-books Kiwix search walks every Xapian index incl. Wikipedia: ~30 s on the NAS
http = httpx.AsyncClient(timeout=90, follow_redirects=True)


# ================================================================= Chapo

@mcp.tool()
def chapo_search(query: str, exact_phrase: bool = False, episode: str | None = None, limit: int = 15) -> dict:
    """Search what was SAID on Chapo Trap House (every 2026 episode + bonus, Whisper transcripts).
    Every word must appear in one stretch of talk (prefix match: 'mamdan' finds Mamdani); set
    exact_phrase for a quoted phrase. episode narrows to one episode (number like '1050', slug, or
    title words). Returns time windows with the surrounding text, a listen_url that starts playback
    there, and a clip_url that downloads just that moment as MP3. Read the text and drop windows that
    are not really about the topic before answering."""
    with store.chapo_db() as db:
        return store.chapo_search(db, query, exact_phrase, episode, max(1, min(limit, 40)))


@mcp.tool()
def chapo_transcript(episode: str, start: str | None = None, end: str | None = None) -> dict:
    """Read a Chapo Trap House transcript with [m:ss] timestamps. episode = number ('1050'), slug,
    or title words. start/end like '12:30' or '1:02:00' (default: from the top, ~20k chars per call;
    when truncated, call again with start=next_start)."""
    with store.chapo_db() as db:
        row, cands = store.resolve_episode(db, episode)
        if not row:
            return {"error": f"no single episode matches '{episode}'",
                    "candidates": [{"title": c["title"], "slug": c["slug"], "date": c["date"]} for c in cands[:15]]}
        return store.transcript(db, row, start, end)


@mcp.tool()
def chapo_episodes(contains: str | None = None) -> dict:
    """List the Chapo Trap House 2026 episodes in the archive (date, title, length, slug, links).
    contains filters on title words, e.g. 'unlocked' or 'feat. liz'."""
    with store.chapo_db() as db:
        rows = store.episodes(db, contains)
        return {"count": len(rows), "episodes": [
            {"date": r["date"], "title": r["title"], "slug": r["slug"], "length": hms(r["duration"]),
             "listen_url": store.listen_url(r["slug"]), "audio_url": store.audio_url(r["audio"])}
            for r in rows]}


@mcp.tool()
def chapo_clip(bits: list[dict], name: str | None = None) -> dict:
    """Make ONE MP3 out of one or more moments. bits = [{"episode": "1050" or slug, "start": "12:30",
    "end": "14:05"}, …] in the order they should play (chapo_search windows give slug/start/end).
    Each cut is widened to the nearest sentence edge. Returns a download URL plus its length; on the
    Mac you can curl it into a file and send it as media."""
    with store.chapo_db() as db:
        norm = []
        for b in bits[:40]:
            row, _ = store.resolve_episode(db, b.get("episode") or b.get("slug") or "")
            s, e = parse_time(b.get("start")), parse_time(b.get("end"))
            if not row or s is None or e is None or e <= s:
                return {"error": f"bad bit {b}: need a known episode and start < end"}
            norm.append((row["slug"], s, e))
    path, dur = make_clip(norm, name)
    return {"url": store.clip_url(norm, name), "length": hms(dur), "bits": len(norm),
            "size_mb": round(path.stat().st_size / 1e6, 1)}


def make_clip(bits, name=None):
    key = hashlib.sha1(json.dumps([[s, round(a, 1), round(b, 1)] for s, a, b in bits]).encode()).hexdigest()[:16]
    CLIPS.mkdir(parents=True, exist_ok=True)
    out = CLIPS / f"{key}.mp3"
    if out.exists():
        return out, probe(out)
    with store.chapo_db() as db:
        cuts = []
        for slug, s, e in bits:
            row = db.execute("select id,audio from episodes where slug=?", (slug,)).fetchone()
            if not row:
                raise ValueError(f"unknown episode {slug}")
            s2, e2 = store.snap(db, row["id"], s, e)
            cuts.append((store.audio_file(row["audio"]), s2, e2))
    if sum(e - s for _, s, e in cuts) > MAX_CLIP_SECONDS:
        raise ValueError("clips are capped at 60 minutes total")
    parts = []
    try:
        for i, (src, s, e) in enumerate(cuts):
            part = CLIPS / f"{key}.part{i}.mp3"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s:.2f}", "-i", str(src), "-t", f"{e - s:.2f}",
                            "-vn", "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-q:a", "4", str(part)],
                           check=True, capture_output=True)
            parts.append(part)
        lst = CLIPS / f"{key}.txt"
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
        tmp = CLIPS / f"{key}.tmp.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                        "-metadata", f"title={name or 'Chapo Trap House clip'}", "-id3v2_version", "3", str(tmp)],
                       check=True, capture_output=True)
        tmp.replace(out)
    finally:
        for p in parts:
            p.unlink(missing_ok=True)
        (CLIPS / f"{key}.txt").unlink(missing_ok=True)
    return out, probe(out)


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def prune_clips(days=14):
    if CLIPS.is_dir():
        cutoff = time.time() - days * 86400
        for p in CLIPS.glob("*.mp3"):
            if p.stat().st_atime < cutoff and p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)


# ================================================================= saved references

@mcp.tool()
def library_save(title: str, text: str, tags: list[str] | None = None, source: str = "") -> dict:
    """SAVE something to Brandon's reference library so it can be found later (by you, omp, or him
    in Kiwix the next morning). Use for facts, write-ups, research results, links, or anything he asks
    you to remember as reference material. text is Markdown. source = where it came from (URL or
    'conversation'). Returns the id and a link."""
    if not title.strip() or not text.strip():
        return {"error": "title and text are required"}
    tags_s = ",".join(sorted({t.strip().lower() for t in (tags or []) if t.strip()}))
    now = time.time()
    with store.library_db() as db:
        cur = db.execute("insert into notes(title,body,tags,source,created,updated) values (?,?,?,?,?,?)",
                         (title.strip(), text, tags_s, source, now, now))
        row = db.execute("select * from notes where id=?", (cur.lastrowid,)).fetchone()
    return {"saved": store.note_out(row)}


@mcp.tool()
def library_search(query: str = "", tag: str | None = None, limit: int = 10) -> dict:
    """Search the saved references (things saved with library_save). Empty query lists the newest."""
    limit = max(1, min(limit, 50))
    with store.library_db() as db:
        if query.strip():
            match, _ = store.fts_match(query)
            if not match:
                return {"error": "give me some words to look for"}
            rows = db.execute("""select n.* from notes_fts f join notes n on n.id=f.rowid
                                 where notes_fts match ? order by rank limit ?""", (match, limit * 3)).fetchall()
        else:
            rows = db.execute("select * from notes order by created desc limit ?", (limit * 3,)).fetchall()
        if tag:
            rows = [r for r in rows if tag.lower() in r["tags"].split(",")]
        return {"results": [store.note_out(r) for r in rows[:limit]]}


@mcp.tool()
def library_read(id: int) -> dict:
    """Read one saved reference in full."""
    with store.library_db() as db:
        row = db.execute("select * from notes where id=?", (id,)).fetchone()
    return {"note": store.note_out(row, full=True)} if row else {"error": f"no saved reference {id}"}


@mcp.tool()
def library_delete(id: int) -> dict:
    """Delete a saved reference. Only when Brandon asks to forget or remove it."""
    with store.library_db() as db:
        row = db.execute("select title from notes where id=?", (id,)).fetchone()
        if not row:
            return {"error": f"no saved reference {id}"}
        db.execute("delete from notes where id=?", (id,))
    return {"deleted": id, "title": row["title"]}


# ================================================================= Kiwix

class _Text(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "noscript"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "table", "section", "dd", "dt"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("#" * int(tag[1]) + " ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def html_text(s):
    p = _Text()
    p.feed(s)
    t = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.out))
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def kiwix_human_url(path):
    m = re.match(r"/content/([^/]+)/(.*)", path)
    return f"{KIWIX_PUBLIC}/viewer#{m.group(1)}/{m.group(2)}" if m else KIWIX_PUBLIC + path


@mcp.tool()
async def kiwix_books() -> dict:
    """List the books in the Kiwix offline library (name to pass as kiwix_search book=, title)."""
    r = await http.get(f"{KIWIX}/catalog/v2/entries", params={"count": 500})
    books = []
    for e in re.findall(r"<entry>(.*?)</entry>", r.text, re.S):
        def g(tag):
            m = re.search(rf"<{tag}>(.*?)</{tag}>", e, re.S)
            return html.unescape(m.group(1)) if m else ""
        books.append({"book": g("name"), "title": g("title"), "about": g("summary")[:120],
                      "articles": g("articleCount")})
    return {"count": len(books), "books": books}


@mcp.tool()
async def kiwix_search(query: str, book: str | None = None, limit: int = 10) -> dict:
    """Full-text search the Kiwix offline library: Wikipedia, Wiktionary, StackExchange (Server Fault,
    Super User, Ask Ubuntu, Unix, Raspberry Pi), DevDocs (python, docker, git, bash, …), iFixit,
    GameFAQs, game wikis, and the Tabaska Library (Chapo transcripts + saved references). book narrows
    to one book name from kiwix_books (e.g. 'wikipedia_en_all', 'devdocs_en_docker') and is much
    faster: all books together take ~30 s. Follow up with kiwix_read on a result path."""
    params = {"pattern": query, "format": "xml", "pageLength": max(1, min(limit, 25))}
    if book:
        params["books.filter.name"] = book
    else:
        params["books.filter.lang"] = "eng"
    r = await http.get(f"{KIWIX}/search", params=params)
    if r.status_code != 200:
        return {"error": html_text(r.text)[:300]}
    total = re.search(r"<opensearch:totalResults>(\d+)", r.text)
    items = []
    for it in re.findall(r"<item>(.*?)</item>", r.text, re.S):
        def g(tag):
            m = re.search(rf"<{tag}>(.*?)</{tag}>", it, re.S)
            return html.unescape(m.group(1)).strip() if m else ""
        path = g("link")
        items.append({"title": html_text(g("title")), "book": html_text(g("book")) or path.split("/")[2],
                      "path": path, "snippet": html_text(g("description"))[:400], "url": kiwix_human_url(path)})
    return {"total": int(total.group(1)) if total else len(items), "results": items}


@mcp.tool()
async def kiwix_read(path: str, start: int = 0, max_chars: int = 15000) -> dict:
    """Read a Kiwix article as text. path = a kiwix_search result path ('/content/<book>/<article>') or a
    kiwix.tabaska.us link. Long articles: call again with start= the returned next_start."""
    path = path.replace(KIWIX_PUBLIC, "")
    if path.startswith("/viewer#"):
        path = "/content/" + path[len("/viewer#"):]
    if not path.startswith("/content/"):
        return {"error": "path must start with /content/ (use a kiwix_search result)"}
    r = await http.get(KIWIX + quote(path, safe="/:?=&%#"))
    if r.status_code != 200:
        return {"error": f"kiwix answered {r.status_code} for {path}"}
    text = html_text(r.text) if "html" in r.headers.get("content-type", "") else r.text
    chunk = text[start:start + max_chars]
    nxt = start + max_chars if start + max_chars < len(text) else None
    return {"path": path, "url": kiwix_human_url(path), "chars": len(text), "next_start": nxt, "text": chunk}


# ================================================================= homelab wiki

_wiki = {"at": 0.0, "docs": []}


async def wiki_docs():
    if time.time() - _wiki["at"] > 3600 or not _wiki["docs"]:
        r = await http.get(f"{WIKI}/search/search_index.json")
        docs = []
        for d in r.json()["docs"]:
            docs.append({"loc": d["location"], "title": html_text(d.get("title", "")),
                         "text": html_text(d.get("text", ""))})
        _wiki.update(at=time.time(), docs=docs)
    return _wiki["docs"]


@mcp.tool()
async def wiki_search(query: str, limit: int = 8) -> dict:
    """Search the homelab wiki (wiki.tabaska.us): runbooks, service pages, network, how each host and
    service is set up and fixed. Returns page sections with a link; wiki_read gets a whole page."""
    terms = [t for t in re.findall(r"[a-z0-9][a-z0-9.\-_]*", query.lower()) if t not in store.STOP]
    if not terms:
        return {"error": "give me some words to look for"}
    scored = []
    for d in await wiki_docs():
        title, text = d["title"].lower(), d["text"].lower()
        if not all(t in title or t in text or t in d["loc"] for t in terms):
            continue
        score = sum(5 * title.count(t) + 3 * d["loc"].count(t) + min(text.count(t), 10) for t in terms)
        scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return {"results": [{"title": d["title"], "path": d["loc"], "url": f"{WIKI}/{d['loc']}",
                         "snippet": d["text"][:300]} for _, d in scored[:max(1, min(limit, 25))]]}


@mcp.tool()
async def wiki_read(path: str, max_chars: int = 20000) -> dict:
    """Read a homelab wiki page as text. path = a wiki_search path ('runbooks/strata/') or a wiki URL."""
    path = path.replace(WIKI, "").lstrip("/").split("#")[0]
    docs = [d for d in await wiki_docs() if d["loc"].split("#")[0] == path]
    if not docs:
        return {"error": f"no wiki page '{path}' (use wiki_search)"}
    text = "\n\n".join((f"## {d['title']}\n" if "#" in d["loc"] else f"# {d['title']}\n") + d["text"] for d in docs)
    return {"path": path, "url": f"{WIKI}/{path}", "truncated": len(text) > max_chars, "text": text[:max_chars]}


# ================================================================= maps + web

def _place(f):
    p, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
    parts = [p.get(k) for k in ("name", "housenumber", "street", "city", "county", "state", "postcode")]
    return {"name": p.get("name") or " ".join(x for x in (p.get("housenumber"), p.get("street")) if x),
            "address": ", ".join(dict.fromkeys(x for x in parts[1:] if x)), "kind": p.get("osm_value"),
            "lat": round(lat, 6), "lon": round(lon, 6),
            "map_url": f"https://maps.tabaska.us/#16/{lat:.5f}/{lon:.5f}"}


@mcp.tool()
async def maps_geocode(query: str, limit: int = 5, near_lat: float | None = None, near_lon: float | None = None) -> dict:
    """Find a US place or address on the offline map (OpenStreetMap; no internet). Returns coordinates
    and a maps.tabaska.us link. near_lat/near_lon bias results (home is Rochester NY, 43.13,-77.57)."""
    params = {"q": query, "limit": max(1, min(limit, 15))}
    if near_lat is not None and near_lon is not None:
        params |= {"lat": near_lat, "lon": near_lon}
    r = await http.get(f"{PHOTON}/api", params=params)
    return {"results": [_place(f) for f in r.json().get("features", [])]}


@mcp.tool()
async def maps_reverse(lat: float, lon: float) -> dict:
    """What is at these coordinates (nearest address/place, offline)."""
    r = await http.get(f"{PHOTON}/reverse", params={"lat": lat, "lon": lon, "limit": 3})
    return {"results": [_place(f) for f in r.json().get("features", [])]}


@mcp.tool()
async def web_search(query: str, limit: int = 8, time_range: str | None = None) -> dict:
    """Search the live web through the private SearXNG instance. time_range: day, week, month, year."""
    params = {"q": query, "format": "json"}
    if time_range in ("day", "week", "month", "year"):
        params["time_range"] = time_range
    r = await http.get(f"{SEARXNG}/search", params=params)
    res = r.json().get("results", [])[:max(1, min(limit, 20))]
    return {"results": [{"title": x.get("title"), "url": x.get("url"), "snippet": (x.get("content") or "")[:300],
                         "published": x.get("publishedDate")} for x in res]}


# ================================================================= web pages

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1c1a;--mut:#6b675f;--line:#e4e0d8;--acc:#9a3b1f;--hl:#fff1c2}
@media (prefers-color-scheme:dark){:root{--bg:#161514;--fg:#ece8e1;--mut:#9d978c;--line:#2e2c29;--acc:#f08a5d;--hl:#3b3216}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif}
main{max-width:860px;margin:0 auto;padding:20px 16px 80px}a{color:var(--acc)}h1{font-size:1.5rem;margin:.2em 0}
.mut{color:var(--mut);font-size:.9rem}form{display:flex;gap:8px;margin:16px 0}
input[type=search]{flex:1;min-width:0;padding:10px 12px;font-size:16px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
button{padding:10px 14px;border:0;border-radius:8px;background:var(--acc);color:#fff;font-size:15px}
.hit{border-top:1px solid var(--line);padding:12px 0}.ts{font-variant-numeric:tabular-nums;font-size:.85rem;text-decoration:none;margin-right:6px}
audio{width:100%;position:sticky;top:0;z-index:2;background:var(--bg);padding:8px 0}
p.seg{margin:.4em 0}p.seg.on{background:var(--hl);border-radius:4px}
ul.eps{list-style:none;padding:0}ul.eps li{padding:6px 0;border-top:1px solid var(--line)}
"""


def page(title, body):
    return HTMLResponse(f"<!doctype html><html lang=en><head><meta charset=utf-8>"
                        f"<meta name=viewport content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title>"
                        f"<style>{CSS}</style></head><body><main>{body}</main></body></html>")


def paragraphs(segs, every=45.0):
    """Group Whisper segments into ~45 s paragraphs so the page reads like a transcript."""
    out, cur = [], None
    for s in segs:
        if cur is None or s["start"] - cur["start"] >= every:
            cur = {"start": s["start"], "text": []}
            out.append(cur)
        cur["text"].append(store.clean(s["text"]))
    return [(p["start"], " ".join(p["text"])) for p in out]


@mcp.custom_route("/", methods=["GET"])
async def home(request):
    q = request.query_params.get("q", "").strip()
    body = ["<h1>Library</h1><p class=mut>Chapo Trap House 2026 transcripts and saved references. "
            f"The same text is searchable in <a href='{KIWIX_PUBLIC}'>Kiwix</a> (Tabaska Library).</p>",
            f"<form><input type=search name=q value='{html.escape(q)}' placeholder='What did they say about…'>"
            "<button>Search</button></form>"]
    with store.chapo_db() as db:
        if q:
            res = store.chapo_search(db, q, limit=40)
            body.append(f"<p class=mut>{res.get('windows_total', 0)} moments ({res.get('mode', '')})</p>")
            for w in res.get("windows", []):
                body.append(f"<div class=hit><a href='{w['listen_url']}'>{html.escape(w['episode'])}</a> "
                            f"<span class=mut>{w['date']} · {w['at']}</span><br>{html.escape(w['text'])}"
                            f"<br><a class=ts href='{w['clip_url']}'>download clip</a></div>")
        else:
            rows = store.episodes(db)
            body.append(f"<h2>Episodes ({len(rows)})</h2><ul class=eps>")
            for r in reversed(rows):
                body.append(f"<li><a href='{store.listen_url(r['slug'])}'>{html.escape(r['title'])}</a> "
                            f"<span class=mut>{r['date']} · {hms(r['duration'])}</span></li>")
            body.append("</ul>")
    with store.library_db() as ldb:
        notes = ldb.execute("select * from notes order by created desc limit 50").fetchall()
    if notes and not q:
        body.append("<h2>Saved references</h2><ul class=eps>")
        for n in notes:
            body.append(f"<li><a href='/notes/{n['id']}'>{html.escape(n['title'])}</a> "
                        f"<span class=mut>{store.note_out(n)['saved']}</span></li>")
        body.append("</ul>")
    return page("Library", "".join(body))


@mcp.custom_route("/chapo/{slug}", methods=["GET"])
async def listen(request):
    slug = request.path_params["slug"]
    t = parse_time(request.query_params.get("t")) or 0
    with store.chapo_db() as db:
        row = db.execute("select * from episodes where slug=?", (slug,)).fetchone()
        if not row:
            return page("Not found", "<h1>No such episode</h1><a href='/'>Library</a>")
        segs = db.execute("select start,text from segs where ep=? order by start", (row["id"],)).fetchall()
    paras = "".join(f"<p class=seg data-t='{s:.0f}'><a class=ts href='?t={s:.0f}'>{hms(s)}</a>{html.escape(x)}</p>"
                    for s, x in paragraphs(segs))
    audio = store.audio_url(row["audio"])
    js = f"""<script>
const a=document.querySelector('audio'),T={float(t)};
a.addEventListener('loadedmetadata',()=>{{if(T>0)a.currentTime=T}},{{once:true}});
const ps=[...document.querySelectorAll('p.seg')];
function mark(t){{let on=null;for(const p of ps){{if(+p.dataset.t<=t+0.5)on=p;else break}}
 ps.forEach(p=>p.classList.toggle('on',p===on));return on}}
const first=mark(T);if(first&&T>0)first.scrollIntoView({{block:'center'}});
a.addEventListener('timeupdate',()=>mark(a.currentTime));
document.addEventListener('click',e=>{{const l=e.target.closest('a.ts');if(!l||!l.closest('p.seg'))return;
 e.preventDefault();a.currentTime=+l.closest('p.seg').dataset.t;a.play();history.replaceState(null,'',l.href)}});
</script>"""
    body = (f"<p class=mut><a href='/'>Library</a> · Chapo Trap House · {row['date']} · {hms(row['duration'])}</p>"
            f"<h1>{html.escape(row['title'])}</h1><audio controls preload=metadata src='{audio}#t={t:.0f}'></audio>"
            f"<p class=mut><a href='{audio}' download>Download episode</a> · tap a timestamp to jump</p>{paras}{js}")
    return page(row["title"], body)


@mcp.custom_route("/audio/{path:path}", methods=["GET", "HEAD"])
async def audio(request):
    rel = Path(request.path_params["path"])
    f = (store.ARCHIVE / rel).resolve()
    if store.ARCHIVE.resolve() not in f.parents or f.suffix != ".mp3" or not f.is_file():
        return Response("not found", status_code=404)
    return FileResponse(f, media_type="audio/mpeg")


@mcp.custom_route("/clip.mp3", methods=["GET"])
async def clip(request):
    bits = []
    for b in request.query_params.getlist("b"):
        m = re.fullmatch(r"(.+):([\d.]+)-([\d.]+)", b)
        if not m:
            return Response(f"bad bit {b}", status_code=400)
        bits.append((m.group(1), float(m.group(2)), float(m.group(3))))
    if not bits or len(bits) > 40:
        return Response("need 1-40 b= params", status_code=400)
    name = request.query_params.get("name") or "Chapo clip"
    try:
        path, _ = await asyncio.to_thread(make_clip, bits, name)
    except (ValueError, subprocess.CalledProcessError) as e:
        return Response(f"clip failed: {e}", status_code=400)
    fname = re.sub(r"[^\w .-]+", "", name)[:80] or "clip"
    return FileResponse(path, media_type="audio/mpeg", filename=f"{fname}.mp3", content_disposition_type="inline")


@mcp.custom_route("/notes/{nid:int}", methods=["GET"])
async def note(request):
    with store.library_db() as db:
        n = db.execute("select * from notes where id=?", (request.path_params["nid"],)).fetchone()
    if not n:
        return page("Not found", "<h1>No such reference</h1><a href='/'>Library</a>")
    meta = store.note_out(n)
    src = f" · <a href='{html.escape(n['source'])}'>source</a>" if n["source"].startswith("http") else \
        (f" · {html.escape(n['source'])}" if n["source"] else "")
    body = (f"<p class=mut><a href='/'>Library</a> · saved {meta['saved']}{src}"
            f"{' · ' + html.escape(', '.join(meta['tags'])) if meta['tags'] else ''}</p>"
            f"<h1>{html.escape(n['title'])}</h1>{markdown.markdown(html.escape(n['body'], quote=False), extensions=['extra'])}")
    return page(n["title"], body)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request):
    with store.chapo_db() as db:
        eps = db.execute("select count(*) from episodes").fetchone()[0]
        segs = db.execute("select count(*) from segs").fetchone()[0]
    with store.library_db() as ldb:
        notes = ldb.execute("select count(*) from notes").fetchone()[0]
    zim = {}
    st = store.DATA / "zim/state.json"
    if st.exists():
        zim = json.loads(st.read_text())
    return JSONResponse({"ok": eps > 0, "chapo_episodes": eps, "chapo_segments": segs, "notes": notes, "zim": zim})


# ================================================================= app

class BearerGate:
    """/mcp needs the token; the web pages are open (Caddy keeps the vhost LAN/tailnet-only)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            auth = dict(scope["headers"]).get(b"authorization", b"").decode()
            if not hashlib.sha256(auth.encode()).digest() == hashlib.sha256(f"Bearer {TOKEN}".encode()).digest():
                await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
                return
        await self.app(scope, receive, send)


hosts = ["library.tabaska.us", "library:8080", "127.0.0.1:*", "localhost:*"]
app = BearerGate(mcp.streamable_http_app(
    host="0.0.0.0", stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=hosts, allowed_origins=["https://library.tabaska.us", "http://127.0.0.1:*", "http://localhost:*"])))
prune_clips()
