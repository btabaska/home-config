"""Build the "Tabaska Library" ZIM for Kiwix: Chapo transcripts + saved references.

  python build_zim.py            build only when the sources changed since the last build
  python build_zim.py --force

Writes /data/zim/tabaska_library_<date>.zim and /data/zim/state.json. The host timer
(library-zim.service) ships the file to the NAS /volume1/zim, where the 05:15 kiwix
refresh picks it up because the dated filename changes the ZIM set.
Every timestamp links back to library.tabaska.us/chapo/<slug>?t=N, the player page.
"""
import hashlib
import html
import json
import sys
import time
from pathlib import Path

import markdown
from libzim.writer import Creator, Hint, Item, StringProvider

import store
from store import hms

OUT = store.DATA / "zim"
STATE = OUT / "state.json"
NAME = "tabaska_en_library"
CSS = """body{max-width:860px;margin:0 auto;padding:16px;font:16px/1.55 system-ui,sans-serif}
a.ts{font-variant-numeric:tabular-nums;font-size:.85em;margin-right:6px;text-decoration:none}
.mut{color:#6b675f;font-size:.9em}li{margin:.3em 0}"""


class Page(Item):
    def __init__(self, path, title, body, front=True):
        super().__init__()
        self.path, self.title, self.front = path, title, front
        self.html = (f"<!doctype html><html lang=en><head><meta charset=utf-8><title>{html.escape(title)}</title>"
                     f"<meta name=viewport content='width=device-width,initial-scale=1'>"
                     f"<link rel=stylesheet href='{'../' * path.count('/')}style.css'></head><body>{body}</body></html>")

    def get_path(self):
        return self.path

    def get_title(self):
        return self.title

    def get_mimetype(self):
        return "text/html"

    def get_contentprovider(self):
        return StringProvider(self.html)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: self.front}


class Asset(Item):
    def __init__(self, path, mime, data):
        super().__init__()
        self.path, self.mime, self.data = path, mime, data

    def get_path(self):
        return self.path

    def get_title(self):
        return ""

    def get_mimetype(self):
        return self.mime

    def get_contentprovider(self):
        return StringProvider(self.data)

    def get_hints(self):
        return {Hint.FRONT_ARTICLE: False}


def fingerprint():
    h = hashlib.sha256()
    with store.chapo_db() as db:
        for r in db.execute("select slug,words,transcribed from episodes order by slug"):
            h.update(repr(tuple(r)).encode())
    with store.library_db() as ldb:
        for r in ldb.execute("select id,updated from notes order by id"):
            h.update(repr(tuple(r)).encode())
    return h.hexdigest()


def icon_png():
    """48x48 solid-colour PNG (Kiwix wants an illustration); stdlib only."""
    import struct
    import zlib
    w = h = 48
    raw = b"".join(b"\x00" + bytes((154, 59, 31)) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def build(force=False):
    OUT.mkdir(parents=True, exist_ok=True)
    fp = fingerprint()
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    if not force and prev.get("fingerprint") == fp:
        print(f"unchanged since {prev.get('built')} ({prev.get('file')})")
        return prev
    date = time.strftime("%Y-%m-%d")
    # minute in the name: every build is a new file, so the NAS refresh always sees the set change
    target = OUT / f"tabaska_library_{time.strftime('%Y-%m-%d_%H%M')}.zim"
    tmp = OUT / f".building-{date}.zim"
    tmp.unlink(missing_ok=True)

    with store.chapo_db() as db:
        eps = store.episodes(db)
        ep_pages = []
        for r in eps:
            segs = db.execute("select start,text from segs where ep=? order by start", (r["id"],)).fetchall()
            ep_pages.append((r, segs))
    with store.library_db() as ldb:
        notes = ldb.execute("select * from notes order by created desc").fetchall()

    with Creator(str(tmp)).config_indexing(True, "eng") as c:
        c.set_mainpath("index")
        c.add_illustration(icon_png(), 48)
        for k, v in {"Name": NAME, "Title": "Tabaska Library", "Language": "eng", "Creator": "Tabaska homelab",
                     "Publisher": "Tabaska homelab", "Date": date, "Tags": "_category:other;_pictures:no;_videos:no",
                     "Description": "Chapo Trap House 2026 transcripts and saved references",
                     "LongDescription": "Whisper transcripts of every 2026 Chapo Trap House episode with timestamps "
                                        "that open the audio at that moment on library.tabaska.us, plus reference "
                                        "notes saved by Hermes/omp (library_save)."}.items():
            c.add_metadata(k, v)
        c.add_item(Asset("style.css", "text/css", CSS))

        lis = []
        for r, segs in ep_pages:
            paras = []
            cur = None
            for s in segs:
                if cur is None or s["start"] - cur[0] >= 45:
                    cur = [s["start"], []]
                    paras.append(cur)
                cur[1].append(store.clean(s["text"]))
            body = "".join(f"<p><a class=ts href='{store.listen_url(r['slug'], t)}'>{hms(t)}</a>"
                           f"{html.escape(' '.join(x))}</p>" for t, x in paras)
            c.add_item(Page(f"chapo/{r['slug']}", f"Chapo Trap House: {r['title']}",
                            f"<p class=mut><a href='../index'>Library</a> · Chapo Trap House · {r['date']} · "
                            f"{hms(r['duration'])}</p><h1>{html.escape(r['title'])}</h1>"
                            f"<p><a href='{store.listen_url(r['slug'])}'>Listen on library.tabaska.us</a> · "
                            f"<a href='{store.audio_url(r['audio'])}'>MP3</a> · each timestamp opens the audio there</p>"
                            + body))
            lis.append(f"<li><a href='chapo/{r['slug']}'>{html.escape(r['title'])}</a> "
                       f"<span class=mut>{r['date']} · {hms(r['duration'])}</span></li>")

        nlis = []
        for n in notes:
            tags = ", ".join(t for t in n["tags"].split(",") if t)
            src = n["source"]
            c.add_item(Page(f"notes/{n['id']}", n["title"],
                            f"<p class=mut><a href='../index'>Library</a> · saved reference"
                            f"{' · ' + html.escape(tags) if tags else ''}"
                            f"{' · source: ' + html.escape(src) if src else ''}</p><h1>{html.escape(n['title'])}</h1>"
                            + markdown.markdown(html.escape(n["body"], quote=False), extensions=["extra"])))
            nlis.append(f"<li><a href='notes/{n['id']}'>{html.escape(n['title'])}</a></li>")

        c.add_item(Page("index", "Tabaska Library",
                        "<h1>Tabaska Library</h1><p class=mut>Search box above searches every transcript and note. "
                        "Live search, player and clips: <a href='https://library.tabaska.us'>library.tabaska.us</a>.</p>"
                        + (f"<h2>Saved references ({len(notes)})</h2><ul>{''.join(nlis)}</ul>" if notes else "")
                        + f"<h2>Chapo Trap House 2026 ({len(eps)} episodes)</h2><ul>{''.join(reversed(lis))}</ul>",
                        front=False))

    for old in OUT.glob("tabaska_library_*.zim"):
        if old != target:
            old.unlink()
    tmp.replace(target)
    state = {"fingerprint": fp, "built": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "file": target.name,
             "episodes": len(eps), "notes": len(notes), "bytes": target.stat().st_size}
    STATE.write_text(json.dumps(state, indent=1))
    print(json.dumps(state))
    return state


if __name__ == "__main__":
    build(force="--force" in sys.argv)
