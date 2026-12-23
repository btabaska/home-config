"""Data access shared by the MCP server and the nightly ZIM build.

Two sources:
  - the Chapo Trap House transcript index (read-only; rsynced from the Mac by
    ~/.hermes/scripts/chapo-corpus/nightly.sh into /srv/podcast-archive/...)
  - saved references (read-write; /data/library.sqlite, written by library_save)
"""
import os
import re
import sqlite3
import time
from pathlib import Path

ARCHIVE = Path(os.environ.get("ARCHIVE_DIR", "/archive"))
HOST_ARCHIVE = "/srv/podcast-archive"  # what the Mac writes into episodes.audio
CHAPO_INDEX = ARCHIVE / "chapo-trap-house/2026/index.sqlite"
DATA = Path(os.environ.get("DATA_DIR", "/data"))
LIBRARY_DB = DATA / "library.sqlite"
BASE = os.environ.get("PUBLIC_BASE", "https://library.tabaska.us").rstrip("/")
# queue.py hands Whisper a names prompt ("Guests, Patreon, the DMs, the Fed, AOC, Mamdani."); over
# near-silence Whisper echoes it into ~290 segments, which would make every "Patreon"/"Mamdani" search
# light up the intros. Strip the echo when reading; the stored transcripts stay untouched.
_TOK = r"(?:Guests|Trap House|Patreon|the DMs|the Fed|TheFNDC|AOC|Mamdani|Zapata|Matt Christman)"
ECHO = re.compile(rf"{_TOK}(?:, {_TOK}){{2,}}[.,]?")


def clean(text):
    return re.sub(r"\s{2,}", " ", ECHO.sub(lambda m: "" if re.search(r"Patreon|the DMs", m.group(0)) else m.group(0),
                                           text)).strip()


STOP = {"the", "a", "an", "of", "in", "on", "and", "to", "they", "theyre", "about", "for", "is", "was"}


def hms(sec):
    sec = int(round(float(sec)))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_time(v):
    """'1:02:03', '62:03', '3723', 3723.0 -> seconds. None stays None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(p) for p in str(v).strip().split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


# ---------------------------------------------------------------- Chapo

def chapo_db():
    # mode=ro: the Mac replaces this file with rsync; a fresh connection per call sees the new inode
    db = sqlite3.connect(f"file:{CHAPO_INDEX}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def audio_rel(host_path):
    """/srv/podcast-archive/chapo-trap-house/2026/audio/x.mp3 -> chapo-trap-house/2026/audio/x.mp3"""
    return host_path.removeprefix(HOST_ARCHIVE).lstrip("/")


def audio_file(host_path):
    return ARCHIVE / audio_rel(host_path)


def listen_url(slug, t=None):
    return f"{BASE}/chapo/{slug}" + (f"?t={int(t)}" if t is not None else "")


def audio_url(host_path):
    return f"{BASE}/audio/{audio_rel(host_path)}"


def clip_url(bits, name=None):
    from urllib.parse import urlencode
    q = [("b", f"{slug}:{float(s):.1f}-{float(e):.1f}") for slug, s, e in bits]
    if name:
        q.append(("name", name))
    return f"{BASE}/clip.mp3?" + urlencode(q)


def episodes(db, contains=None):
    sql = "select id,slug,date,title,duration,audio,words from episodes"
    args = ()
    if contains:
        sql += " where lower(title) like ? or slug like ?"
        args = (f"%{contains.lower()}%", f"%{contains.lower()}%")
    return db.execute(sql + " order by date, slug", args).fetchall()


def resolve_episode(db, ref):
    """slug, episode number ('1050'), or words from the title. Returns (row, candidates)."""
    ref = str(ref).strip()
    row = db.execute("select * from episodes where slug=?", (ref,)).fetchone()
    if row:
        return row, []
    if ref.isdigit():
        rows = db.execute("select * from episodes where title like ? order by date", (f"{ref} - %",)).fetchall()
    else:
        words = [w for w in re.findall(r"[a-z0-9']+", ref.lower()) if w not in STOP]
        if not words:
            return None, []
        sql = "select * from episodes where " + " and ".join("lower(title) like ?" for _ in words)
        rows = db.execute(sql + " order by date", [f"%{w}%" for w in words]).fetchall()
    if len(rows) == 1:
        return rows[0], []
    return None, rows


def fts_match(query, phrase=False):
    terms = [t for t in re.findall(r"[a-z0-9']+", query.lower()) if t not in STOP]
    terms = [t.replace("'", "") for t in terms if t.replace("'", "")]
    if not terms:
        return None, []
    if phrase:
        return '"' + " ".join(terms) + '"', terms
    return " AND ".join(f'"{t}"*' for t in terms), terms


def chapo_search(db, query, phrase=False, episode=None, limit=15, merge=20.0):
    match, terms = fts_match(query, phrase)
    if not match:
        return {"error": "give me some words to look for"}
    ep_filter, args = "", [match]
    if episode:
        row, cands = resolve_episode(db, episode)
        if not row:
            return {"error": f"episode '{episode}' is ambiguous or unknown",
                    "candidates": [c["title"] for c in cands[:10]]}
        ep_filter, args = " and e.id=?", [match, row["id"]]
    rows = db.execute(f"""select f.ep, f.start, f.end, f.text, e.slug, e.date, e.title, e.audio
                          from segs_fts f join episodes e on e.id=f.ep
                          where segs_fts match ?{ep_filter} order by e.date, f.start""", args).fetchall()
    mode = "fts"
    if not rows:
        # substring fallback so Whisper's odd spellings still surface
        like = "%" + "%".join(terms) + "%"
        rows = db.execute(f"""select s.ep, s.start, s.end, s.text, e.slug, e.date, e.title, e.audio
                              from segs s join episodes e on e.id=s.ep
                              where lower(s.text) like ?{ep_filter.replace('e.id', 's.ep')}
                              order by e.date, s.start""", [like] + args[1:]).fetchall()
        mode = "substring"
    windows = []
    for r in rows:
        low = clean(r["text"]).lower()
        if not all(re.search(r"\b" + re.escape(t), low) for t in terms):
            continue  # matched only the echoed prompt
        if windows and windows[-1]["ep"] == r["ep"] and r["start"] - windows[-1]["end"] <= merge:
            windows[-1]["end"] = max(windows[-1]["end"], r["end"])
            windows[-1]["hits"] += 1
        else:
            windows.append(dict(ep=r["ep"], slug=r["slug"], date=r["date"], title=r["title"],
                                start=r["start"], end=r["end"], hits=1))
    out = []
    for w in windows[:limit]:
        ctx = db.execute("select start,text from segs where ep=? and end>=? and start<=? order by start",
                         (w["ep"], w["start"] - 12, w["end"] + 12)).fetchall()
        text = clean(" ".join(c["text"].strip() for c in ctx))
        out.append({
            "episode": w["title"], "date": w["date"], "slug": w["slug"],
            "start": round(w["start"], 1), "end": round(w["end"], 1),
            "at": f"{hms(w['start'])}-{hms(w['end'])}", "hits": w["hits"],
            "text": text[:900] + ("…" if len(text) > 900 else ""),
            "listen_url": listen_url(w["slug"], max(0, w["start"] - 3)),
            "clip_url": clip_url([(w["slug"], max(0.0, w["start"] - 2), w["end"] + 2)]),
        })
    return {"query": match, "mode": mode, "windows_total": len(windows),
            "windows": out}


def transcript(db, row, start=None, end=None, max_chars=20000):
    start = parse_time(start) or 0.0
    end = parse_time(end)
    segs = db.execute("select start,end,text from segs where ep=? and end>=?"
                      + (" and start<=?" if end is not None else "") + " order by start",
                      (row["id"], start) + ((end,) if end is not None else ())).fetchall()
    lines, used, last = [], 0, start
    for s in segs:
        t = clean(s["text"])
        if not t:
            continue
        ln = f"[{hms(s['start'])}] {t}"
        if used + len(ln) > max_chars:
            break
        lines.append(ln)
        used += len(ln) + 1
        last = s["end"]
    more = bool(segs) and last < segs[-1]["end"]
    return {"episode": row["title"], "date": row["date"], "slug": row["slug"],
            "duration": hms(row["duration"]), "from": hms(start), "to": hms(last),
            "truncated": more, "next_start": hms(last) if more else None,
            "listen_url": listen_url(row["slug"], start), "audio_url": audio_url(row["audio"]),
            "text": "\n".join(lines)}


def snap(db, ep, start, end):
    """Stretch a window out to Whisper segment edges so a cut never clips a word."""
    before = db.execute("select start from segs where ep=? and start<=? order by start desc limit 1",
                        (ep, start + 0.4)).fetchone()
    after = db.execute("select end from segs where ep=? and end>=? order by end limit 1",
                       (ep, end - 0.4)).fetchone()
    s = max(0.0, (before["start"] if before else start) - 0.3)
    e = (after["end"] if after else end) + 0.6
    return s, e


# ---------------------------------------------------------------- saved references

def library_db():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(LIBRARY_DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        create table if not exists notes(
            id integer primary key, title text not null, body text not null, tags text default '',
            source text default '', created real, updated real);
        create virtual table if not exists notes_fts using fts5(title, body, tags, content='notes', content_rowid='id');
        create trigger if not exists notes_ai after insert on notes begin
            insert into notes_fts(rowid,title,body,tags) values (new.id,new.title,new.body,new.tags); end;
        create trigger if not exists notes_ad after delete on notes begin
            insert into notes_fts(notes_fts,rowid,title,body,tags) values('delete',old.id,old.title,old.body,old.tags); end;
        create trigger if not exists notes_au after update on notes begin
            insert into notes_fts(notes_fts,rowid,title,body,tags) values('delete',old.id,old.title,old.body,old.tags);
            insert into notes_fts(rowid,title,body,tags) values (new.id,new.title,new.body,new.tags); end;
    """)
    return db


def note_url(nid):
    return f"{BASE}/notes/{nid}"


def note_out(r, full=False):
    d = {"id": r["id"], "title": r["title"], "tags": [t for t in r["tags"].split(",") if t],
         "source": r["source"], "saved": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["created"])),
         "url": note_url(r["id"])}
    if full:
        d["text"] = r["body"]
    else:
        d["preview"] = r["body"][:300] + ("…" if len(r["body"]) > 300 else "")
    return d
