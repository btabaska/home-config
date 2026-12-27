#!/usr/bin/env python3
"""today.tabaska.us: Brandon's daily news front page (2026-12-17).

Step 1: serves editions built on the Mac by ~/.hermes/scripts/today-build.py and pushed to
/data/editions/YYYY-MM-DD.json. Step 2: feedback. Every story has "More like this",
"Less like this" and "Block" (with an optional "what didn't you like?"); free-text notes become
plain rules on the Mac (today-build.py --learn) and come back through /api/rules. Hide rules apply
to the page at once; votes and rules shape tomorrow's ranking.
Step 5 (2026-12-19): /admin, the paper's one settings store. Printed-paper settings, front-page
tuning (topic weights, keyword boosts, per-topic limits), long-term guidance (the taste notes the
morning ranking reads), blocks, suggestions, metrics and a change log with undo. The Mac scripts read
it through GET /api/settings (~/.hermes/scripts/paper_rules.py keeps a copy for when the site is down);
the Paperboy bot writes it through POST /api/admin after his yes in chat. Topic weights and boosts
apply when a page is shown, so a change here moves the site's (and the printed paper's) top 5 at once.
Step 6 (2026-12-20): Paperboy tunes the ranking by itself. The top of /admin has his "more of" and "less of"
lists (comma separated); Paperboy keeps its own list of what it noticed he likes, from his votes, blocks and the
stories he opens (every story link goes through /go/DATE/ID, which counts the click). Nothing is ever hidden by
Paperboy: interests only move stories up or down, so the site keeps the full scrape. Paperboy's nightly run
(03:58) acts on the suggestions below, reports what it did here, and the reporter researches the "more of" list.
Step 7 (2026-12-20, his ask: "heroes can mean a lot, words have multiple meanings"): "Less like this" is about that
one story. Votes are examples for the morning ranking and nudge topic weights; they never become a word match or a
hide suggestion. Only his own lists match words; what Paperboy noticed reaches the ranking as text with its evidence.
Blocks stay ("I still don't want stories about Jesus, Sports, Church, Mega Man... ever... but don't block without me
giving a reason"): a block with a reason becomes a hide rule; without one it hides only that story. Nothing else hides.
Step 8 (2026-12-22, read-32 step 1, the taste-engine rebuild): the site records what it showed (each story's first
place in the top 5, Your neighborhood or a topic section), so a story he never saw is not read as one he did not want.
The Mac's paper_score.py grades each day's ranking against his votes and clicks every night, and /admin shows the result.

Stdlib only. One reading column in a fixed order (top 5, topics, folded "more", what I've learned),
because he has NVLD: linear text, no grids, same shape every day. No scripts: plain HTML forms.

Routes: GET / /d/DATE /archive /admin /healthz /api/feedback /api/edition/DATE /api/settings /api/metrics
        GET /comics/DATE/FILE /paper/DATE.pdf /go/DATE/ID (counts the click, then sends him to the story)
        POST /act and /admin/act (browser forms; same-origin only)   POST /api/rules (Mac; bearer token)
        POST /api/note {"text"} and /api/ruleoff {"rule"} (the Paperboy bot, after his yes in chat; bearer token)
        POST /api/admin {"op", ...} (Paperboy and the paper script; bearer token): the same ops as the admin forms
Everything from the feeds and from feedback is escaped. Form posts from other sites are refused
(free text here ends up in the bot's prompt). /admin has no login on purpose: the site is LAN/tailnet only.
"""
import hashlib
import html
import json
import os
import re
import sqlite3
import time
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

DATA = Path(os.environ.get('TODAY_DATA', '/data'))
EDITIONS = DATA / 'editions'
DB = DATA / 'feedback' / 'feedback.db'
TOKEN = os.environ.get('TODAY_API_TOKEN', '')
ORIGIN = os.environ.get('TODAY_ORIGIN', 'https://today.tabaska.us')
MAX_TEXT = 400
NOT_NEWS = ('Rochester', 'Comics')  # sections of their own, never in the top 5 or the topic list
IMG_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}

# ------------------------------------------------------------------ settings (one store: this site)
# The printed paper's keys are the ones paper_rules.py used to keep in ~/newsbriefs/paperboy/rules.yaml.
# A missing or bad value means the default, which is how the paper worked before.
NEWS_TOPICS = ['Games', 'Nintendo', 'Apple', 'Tech & AI', 'World & Politics', 'Science & Health', 'Culture',
               'Lifestyle', 'Sports', 'Satire']  # Lifestyle and Sports since Apple News joined (2026-12-20)
SECTIONS = ['more_headlines', 'neighborhood', 'events', 'movies', 'desks', 'recipe', 'comics']
SECTION_NAMES = {'more_headlines': 'More headlines', 'neighborhood': 'Your neighborhood',
                 'events': 'Around Rochester events', 'movies': 'At the movies', 'desks': 'Reporter desks',
                 'recipe': 'Recipe of the day', 'comics': 'Comics'}
DEFAULTS = {
    'max_pages': 10,         # the paper shrinks its type only past this
    'color': True,           # the Brother is a color laser
    'repeat_days': 7,        # nothing prints twice in this many days unless it is real news
    'more_headlines': 8,     # stories after the top 5, each with its summary
    'comics': 3,             # besides Calvin and Hobbes, on one page
    'movie_details': 'first_time',  # first_time: full details once a week, then one line | always | never
    'skip_sections': [],     # any of SECTIONS to leave off the paper (the site still has them)
    'desks': {},             # desk name -> {max: items on paper (default 5), top: may reach the top 5 (default false)}
    'top_per_topic': 2,      # the top 5 takes at most this many stories from one topic
    'shown_per_topic': 6,    # a topic section shows this many before "N more"
    'shown_min_score': 5,    # stories below this score start folded under "N more"
    'topic_weights': {},     # topic -> -3..+3, added to every story score in that topic
    'reporter_max': 8,       # topics the reporter researches each morning (his "more of" list first, then Paperboy's)
    'apple_news': True,      # mix in stories from his Apple News feed
    'local_weight': 3,       # his ask 12-24 ("raise the weight of local stories"): added to news about Rochester and
                             # Western New York, which also gets its own top 5 slots instead of its topic's
    'engine': 'profile',     # read-32: profile = the reader profile ranks in small batches + story memory; classic = the old one call
    'model': 'glimmer-u',    # the rig-win lane every paper call uses (12-27: Glimmer 1.5 uncensored, his ask; 12-26 A/B: Glimmer held old news back that fn-basalt
                             # printed as #1, and ran 280 s to 391 s)
}
LIMITS = {'max_pages': (1, 20), 'repeat_days': (0, 30), 'more_headlines': (0, 30), 'comics': (0, 4),
          'top_per_topic': (1, 5), 'shown_per_topic': (1, 30), 'shown_min_score': (1, 10), 'reporter_max': (0, 15),
          'local_weight': (0, 6)}
CHOICES = {'movie_details': ('first_time', 'always', 'never'), 'engine': ('profile', 'classic'),
           'model': ('glimmer-u', 'glimmer', 'fn-basalt')}
SAY = {'max_pages': 'Most pages before the type shrinks',
       'color': 'Print in color',
       'repeat_days': 'Days a story stays off the paper after it ran (unless there is real news)',
       'more_headlines': 'More headlines stories after the top 5',
       'comics': 'Comics besides Calvin and Hobbes',
       'movie_details': 'When a film gets its full details',
       'skip_sections': 'Sections left off the paper (the site still has them)',
       'desks': 'Reporter desk settings',
       'top_per_topic': 'Most top 5 stories from one topic',
       'shown_per_topic': 'Stories shown per topic before "more"',
       'shown_min_score': 'Lowest score shown before "more"',
       'topic_weights': 'Topic weights (added to each story score)',
       'reporter_max': 'Topics the reporter researches each morning',
       'apple_news': 'Mix in stories from Apple News',
       'local_weight': 'Points added to local news (Rochester and Western New York)',
       'engine': 'How the morning build ranks stories',
       'model': 'The model that edits the paper (on rig-win)'}
ENGINE_SAY = {'profile': 'With your reader profile and story memory (new, Dec 2026)',
              'classic': 'The old way: one ranking call and headline matching'}
MODEL_SAY = {'glimmer-u': 'Glimmer 1.5 uncensored (from Dec 27)', 'glimmer': 'Glimmer (won the Dec 26 test)',
             'fn-basalt': 'Basalt Flash Next (the model until Dec 26)'}
MOVIE_SAY = {'first_time': 'Full details the first time in a week, then one line', 'always': 'Full details every time',
             'never': 'One line every time'}
PRIORITIES = ('high', 'normal', 'low', 'avoid')  # long-term guidance, as the ranking prompt reads it
PRIORITY_SAY = {'high': 'Top interest', 'normal': 'Interest', 'low': 'Low interest', 'avoid': 'Avoid'}
WEIGHT_SAY = {-3: 'much less', -2: 'less', -1: 'a little less', 0: 'normal', 1: 'a little more', 2: 'more', 3: 'much more'}

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1c1a;--muted:#6a665e;--rule:#e3dfd6;--accent:#8a3b12;--card:#fffefb;--note:#f3efe6;
--btn:#efeae0;--on:#dfe9d8;--off:#f3dcd4}
@media (prefers-color-scheme: dark){:root{--bg:#161514;--fg:#ece8e1;--muted:#a39d92;--rule:#34312c;
--accent:#f0a36b;--card:#1d1c1a;--note:#24221f;--btn:#2a2824;--on:#26361f;--off:#3d2620}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:19px/1.55 -apple-system,system-ui,"Segoe UI",sans-serif;overflow-wrap:anywhere}
main{max-width:40rem;margin:0 auto;padding:24px 16px 64px}
a{color:inherit}
.mast{border-bottom:3px double var(--fg);padding-bottom:12px;margin-bottom:8px}
.mast h1{font:700 2.6rem/1.05 Georgia,"Times New Roman",serif;margin:0;letter-spacing:-.01em}
.mast .date{font-weight:600;margin-top:6px}
.lede{color:var(--muted);margin:4px 0 0}
.mast+h2,.notice+h2{border-top:0}
.notice{background:var(--note);border-left:4px solid var(--accent);padding:10px 14px;margin:16px 0}
h2{font:700 1.35rem/1.2 Georgia,serif;margin:36px 0 4px;padding-top:12px;border-top:1px solid var(--rule)}
h2 .n{color:var(--muted);font:400 1rem system-ui,sans-serif}
.hint{color:var(--muted);font-size:.9rem;margin:2px 0 8px}
.recipe ul,.recipe ol{padding-left:1.4em;margin:6px 0}
.recipe li{margin:4px 0}
ol.top{list-style:none;padding:0;margin:0;counter-reset:t}
ol.top>li{counter-increment:t;padding:16px 0;border-bottom:1px solid var(--rule)}
ol.top>li::before{content:counter(t);display:block;font:700 1.6rem Georgia,serif;color:var(--accent)}
.story{padding:12px 0;border-bottom:1px solid var(--rule)}
.hl{font-weight:700;text-decoration:none;font-size:1.08em;line-height:1.35}
.hl:hover,.hl:focus{text-decoration:underline}
ol.top .hl{font:700 1.3rem/1.3 Georgia,serif}
.meta{color:var(--muted);font-size:.85rem;margin-top:2px}
.sum{margin:6px 0 0}
.also{color:var(--muted);font-size:.85rem;margin-top:6px}
.also a{color:var(--muted)}
.acts{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-start;margin-top:8px;font-size:.85rem}
.acts form{margin:0}
button{font:inherit;font-size:.85rem;color:var(--fg);background:var(--btn);border:1px solid var(--rule);
border-radius:6px;padding:4px 10px;cursor:pointer}
button:hover,button:focus{border-color:var(--accent)}
button.on{background:var(--on);font-weight:600}
button.go{background:var(--off);font-weight:600}
.acts details{margin:0}
.acts details summary{color:var(--fg);font-weight:400;background:var(--btn);border:1px solid var(--rule);
border-radius:6px;padding:4px 10px;list-style:none}
.acts details summary::-webkit-details-marker{display:none}
.acts details[open]{flex-basis:100%}
.acts details[open] summary{display:inline-block;margin-bottom:6px}
textarea,input[type=text],input[type=number],input[type=date],select{width:100%;font:inherit;font-size:.95rem;color:var(--fg);
background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:8px}
input[type=number],select.short{width:auto;min-width:6rem}
label{display:block;font-size:.9rem;margin-bottom:4px}
.row{display:flex;gap:8px;margin-top:6px}
details{margin:10px 0 0}
summary{cursor:pointer;color:var(--accent);font-weight:600;padding:6px 0}
details .story{padding:8px 0}
.notes{color:var(--muted);font-size:.9rem}
.rule{padding:10px 0;border-bottom:1px solid var(--rule)}
.rule .from{color:var(--muted);font-size:.85rem}
nav.days{display:flex;justify-content:space-between;gap:12px;margin-top:40px;padding-top:12px;border-top:3px double var(--fg)}
footer{color:var(--muted);font-size:.8rem;margin-top:16px}
ul.arch{padding-left:1.2rem}
h3.sub{font:700 1.1rem Georgia,serif;margin:20px 0 4px}
.theater{margin:10px 0 14px}
.tname{font-weight:700;border-bottom:1px solid var(--rule);padding-bottom:2px;margin-bottom:4px}
.film{padding:6px 0}
.film .det{color:var(--muted);font-size:.82rem;line-height:1.4;margin-top:1px}
.film .desc{font-size:.85rem;line-height:1.45;margin-top:2px}
.why{color:var(--muted);font-size:.9rem;margin:4px 0 0}
.story.one .hl{font-size:1.3rem}
.readon{margin:10px 0}
.comic{padding:14px 0;border-bottom:1px solid var(--rule)}
.comic img{display:block;max-width:100%;height:auto;margin:8px auto;background:#fff;border-radius:2px}
.comic .alt{color:var(--muted);font-size:.9rem;font-style:italic;margin:4px 0 0}
.field{margin:12px 0}
.field .hint{margin:2px 0 4px}
.check{display:flex;gap:8px;align-items:baseline;font-size:.95rem;margin:4px 0}
.check input{margin:0}
.box{background:var(--card);border:1px solid var(--rule);border-radius:8px;padding:4px 14px 12px;margin:12px 0}
.stat{padding:4px 0}
.stat b{font-variant-numeric:tabular-nums}
.tag{display:inline-block;font-size:.75rem;color:var(--muted);border:1px solid var(--rule);border-radius:4px;padding:0 5px;margin-left:4px}
p.say{margin:6px 0}
"""


# ------------------------------------------------------------------ storage
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS votes(date TEXT, sid INT, value INT, headline TEXT, source TEXT, topic TEXT,
        summary TEXT, ts REAL, PRIMARY KEY(date, sid));
    CREATE TABLE IF NOT EXISTS blocks(date TEXT, sid INT, reason TEXT, headline TEXT, source TEXT, topic TEXT,
        summary TEXT, ts REAL, PRIMARY KEY(date, sid));
    CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, text TEXT, date TEXT, sid INT, headline TEXT,
        ts REAL, status TEXT DEFAULT 'pending', rule_id INT);
    CREATE TABLE IF NOT EXISTS rules(id INTEGER PRIMARY KEY, text TEXT, kind TEXT, keywords TEXT, sources TEXT,
        topics TEXT, origin TEXT, created REAL, active INT DEFAULT 1);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT, updated REAL, by TEXT);
    CREATE TABLE IF NOT EXISTS guidance(id INTEGER PRIMARY KEY, text TEXT, priority TEXT, until TEXT, by TEXT,
        created REAL, updated REAL, active INT DEFAULT 1);
    CREATE TABLE IF NOT EXISTS suggestions(id INTEGER PRIMARY KEY, key TEXT UNIQUE, text TEXT, why TEXT,
        action TEXT, by TEXT, created REAL, status TEXT DEFAULT 'open', decided REAL);
    CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY, ts REAL, by TEXT, what TEXT, kind TEXT, key TEXT,
        before TEXT, after TEXT, undone INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS paper_runs(date TEXT PRIMARY KEY, ts REAL, pages INT, scale REAL, printed INT,
        counts TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS interests(id INTEGER PRIMARY KEY, phrase TEXT, way INT, owner TEXT, why TEXT,
        created REAL, until TEXT, active INT DEFAULT 1, refused INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS clicks(date TEXT, sid INT, headline TEXT, source TEXT, topic TEXT, ts REAL);
    CREATE TABLE IF NOT EXISTS editor_runs(id INTEGER PRIMARY KEY, ts REAL, by TEXT, lines TEXT);
    CREATE TABLE IF NOT EXISTS shown(date TEXT, sid INT, place TEXT, rank INT, ts REAL, PRIMARY KEY(date, sid, place));
    CREATE TABLE IF NOT EXISTS scorecards(id INTEGER PRIMARY KEY, ts REAL, by TEXT, lines TEXT, numbers TEXT);
    CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY, text TEXT, not_this TEXT, queries TEXT, evidence TEXT,
        way INT, owner TEXT, strength REAL, counts TEXT, conflict TEXT, created REAL, updated REAL,
        active INT DEFAULT 1, refused INT DEFAULT 0, origin TEXT);
    """)
    if 'amount' not in [r[1] for r in con.execute("PRAGMA table_info(rules)")]:
        con.execute("ALTER TABLE rules ADD COLUMN amount INT DEFAULT 0")  # boost rules: points added to the score
    if 'settings_from' not in [r[1] for r in con.execute("PRAGMA table_info(paper_runs)")]:
        con.execute("ALTER TABLE paper_runs ADD COLUMN settings_from TEXT")  # site, cache or defaults
    if not con.execute("SELECT 1 FROM settings WHERE key='profile_migrated'").fetchone():
        migrate_profile(con)
        con.commit()
    return con


@contextmanager
def opendb():
    """One connection per request: committed on success, always closed."""
    con = db()
    try:
        with con:
            yield con
    finally:
        con.close()


def rule_dict(r):
    return {'id': r['id'], 'text': r['text'], 'kind': r['kind'], 'keywords': json.loads(r['keywords'] or '[]'),
            'sources': json.loads(r['sources'] or '[]'), 'topics': json.loads(r['topics'] or '[]'),
            'origin': r['origin'], 'created': r['created'], 'amount': r['amount'] or 0}


def active_rules(con):
    return [rule_dict(r) for r in con.execute("SELECT * FROM rules WHERE active=1 ORDER BY id")]


def rule_matches(rule, st):
    """Whole-word keywords (headline+summary, a plural is fine: "church" matches "churches"), exact source, or exact
    topic."""
    text = '%s %s' % (st.get('headline', ''), st.get('summary', ''))
    for k in rule['keywords']:
        if k and re.search(r'(?<!\w)%s(?:s|es)?(?!\w)' % re.escape(k), text, re.I):
            return True
    return st.get('source') in rule['sources'] or st.get('topic') in rule['topics']


def rule_hits(rule, st):
    """A hide rule removes the story from the page and the paper."""
    return rule['kind'] == 'hide' and rule_matches(rule, st)


def log(con, by, what, kind='', key='', before=None, after=None):
    con.execute("INSERT INTO changes(ts, by, what, kind, key, before, after) VALUES(?,?,?,?,?,?,?)",
                (time.time(), by, what[:500], kind, key, json.dumps(before), json.dumps(after)))


def check_setting(key, value):
    """The value, typed and validated, or ValueError with a plain reason (same rules as paper_rules.check)."""
    if key not in DEFAULTS:
        raise ValueError('unknown setting %r' % key)
    if key in LIMITS:
        lo, hi = LIMITS[key]
        try:
            v = int(value)
        except (TypeError, ValueError):
            raise ValueError('%s must be a whole number' % SAY[key])
        if not lo <= v <= hi:
            raise ValueError('%s must be between %d and %d' % (SAY[key], lo, hi))
        return v
    if key in ('color', 'apple_news'):
        if isinstance(value, bool):
            return value
        if str(value).lower() in ('true', 'yes', 'on', '1'):
            return True
        if str(value).lower() in ('false', 'no', 'off', '0'):
            return False
        raise ValueError('%s must be yes or no' % SAY[key])
    if key in CHOICES:
        if value not in CHOICES[key]:
            raise ValueError('%s must be one of: %s' % (key, ', '.join(CHOICES[key])))
        return value
    if key == 'skip_sections':
        vals = value if isinstance(value, list) else [x for x in re.split(r'[,\s]+', str(value or '')) if x]
        bad = [x for x in vals if x not in SECTIONS]
        if bad:
            raise ValueError('unknown section %s. Sections: %s' % (', '.join(bad), ', '.join(SECTIONS)))
        return sorted(set(vals), key=SECTIONS.index)
    if key == 'desks':
        if not isinstance(value, dict):
            raise ValueError('desks must be a mapping of desk name to settings')
        out = {}
        for name, d in value.items():
            d = d if isinstance(d, dict) else {}
            try:
                mx = int(d.get('max', 5))
            except (TypeError, ValueError):
                raise ValueError('desk %s: max must be a whole number' % name)
            out[str(name)[:40]] = {'max': max(0, min(mx, 20)), 'top': bool(d.get('top', False))}
        return out
    if key == 'topic_weights':
        if not isinstance(value, dict):
            raise ValueError('topic weights must be a mapping of topic to a number')
        out = {}
        for t, w in value.items():
            try:
                w = int(w)
            except (TypeError, ValueError):
                raise ValueError('the weight for %s must be a whole number' % t)
            if not -3 <= w <= 3:
                raise ValueError('the weight for %s must be between -3 and 3' % t)
            if w:
                out[str(t)[:40]] = w
        return out
    return value


def get_settings(con):
    out = json.loads(json.dumps(DEFAULTS))
    for r in con.execute("SELECT key, value FROM settings"):
        if r['key'] in DEFAULTS:
            try:
                out[r['key']] = check_setting(r['key'], json.loads(r['value']))
            except (ValueError, TypeError, AttributeError):
                pass  # a bad stored value never breaks the morning: the default stands
    return out


def show(key, v):
    """A setting's value in words."""
    if key in ('color', 'apple_news'):
        return 'yes' if v else 'no'
    if key == 'movie_details':
        return MOVIE_SAY.get(v, v)
    if key == 'engine':
        return ENGINE_SAY.get(v, v)
    if key == 'model':
        return MODEL_SAY.get(v, v)
    if key == 'skip_sections':
        return ', '.join(SECTION_NAMES[s] for s in v) or 'none'
    if key == 'topic_weights':
        return ', '.join('%s %+d' % (t, w) for t, w in v.items()) or 'all normal'
    if key == 'desks':
        return '; '.join('%s: up to %d on paper%s' % (n, d['max'], ', may reach the top 5' if d['top'] else '')
                         for n, d in v.items()) or 'defaults'
    return str(v)


def set_settings(con, values, by, why='', kind='setting'):
    """Validate every value first (all or nothing), then save the ones that changed. Returns the change lines."""
    cur = get_settings(con)
    new = {k: check_setting(k, v) for k, v in values.items()}
    lines = []
    for k, v in new.items():
        if v == cur[k]:
            continue
        con.execute("INSERT OR REPLACE INTO settings VALUES(?,?,?,?)", (k, json.dumps(v), time.time(), by))
        line = '%s: %s → %s' % (SAY[k], show(k, cur[k]), show(k, v)) + (' (%s)' % why if why else '')
        log(con, by, line, kind, k, cur[k], v)
        lines.append(line)
    return lines


def undo_change(con, cid, by):
    """Put one setting back to what it was before change #cid. cid None = the newest setting change not undone
    (Paperboy's "undo"); an undo is not itself undone by the next "undo", so repeated undos walk back in time."""
    q = "SELECT * FROM changes WHERE kind='setting' AND undone=0 " + ("AND id=?" if cid else "ORDER BY id DESC LIMIT 1")
    row = con.execute(q, (int(cid),) if cid else ()).fetchone()
    if not row:
        raise KeyError('nothing to undo')
    set_settings(con, {row['key']: json.loads(row['before'])}, by, 'undo of change #%d' % row['id'], kind='setting-undo')
    con.execute("UPDATE changes SET undone=1 WHERE id=?", (row['id'],))
    return row


# ------------------------------------------------------------------ long-term guidance (the ranking prompt's taste notes)
def guidance_rows(con, active_only=True):
    rows = [dict(r) for r in con.execute("SELECT * FROM guidance ORDER BY active DESC, "
                                         "CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 WHEN 'low' THEN 2 ELSE 3 END, id")]
    today = date.today().isoformat()
    for g in rows:
        g['expired'] = bool(g['until'] and g['until'] < today)
        g['live'] = bool(g['active']) and not g['expired']
    return [g for g in rows if g['live']] if active_only else rows


def taste_text(con):
    """What the morning ranking and the reporter read: the reader profile (read-32) and his own lists."""
    out = []
    prof = profile_text(con)
    if prof:
        out.append("Brandon's reader profile: the kinds of stories he likes (and, marked LESS OF, likes less), from his "
                   "own lines and his votes and clicks. A story that only shares a word with a line is not about it:")
        out.append(prof)
    ints = interest_rows(con)
    for way, say in ((1, 'He asked for MORE stories about'), (-1, 'He asked for FEWER stories about')):
        xs = [i['phrase'] for i in ints if i['owner'] == 'you' and i['way'] == way]
        if xs:
            out.append('%s: %s.' % (say, ', '.join(xs)))
    return '\n'.join(out)


# ------------------------------------------------------------------ the reader profile (read-32, 2026-12-23)
# One shared, written description of what he likes, which every bot reads instead of guessing on its own: each line is
# a kind of story ("Power held to account in US politics: vetoes overridden, ..."), with a "not this" line, the
# stories that are its evidence, search questions for the reporter and a strength from his votes and clicks.
# Paperboy drafts its own lines every night (op profile_put). Lines he writes or edits are his: Paperboy can only
# update their evidence and strength, and point out where his votes disagree (conflict). His old long-term guidance
# became his own lines on the first run (migrate_profile).
PROFILE_MAX = 16


def profile_rows(con, active_only=True):
    rows = []
    for r in con.execute("SELECT * FROM profile ORDER BY active DESC, owner DESC, way DESC, id"):
        p = dict(r)
        p['queries'] = json.loads(p['queries'] or '[]')
        p['evidence'] = json.loads(p['evidence'] or '[]')
        p['counts'] = json.loads(p['counts'] or '{}')
        p['live'] = bool(p['active'])
        rows.append(p)
    return [p for p in rows if p['live']] if active_only else rows


def query_list(x):
    xs = x if isinstance(x, list) else re.split(r'\s*[\n;]\s*', str(x or ''))
    return [q for q in (re.sub(r'\s+', ' ', str(q)).strip(' ."')[:80] for q in xs) if q][:4]


def migrate_profile(con):
    """Once: his long-term guidance becomes his own profile lines, and Paperboy's single-word likes end (the
    profile replaces them). Both stay in the database, turned off, and the change log says so."""
    now = time.time()
    if not con.execute("SELECT COUNT(*) FROM profile").fetchone()[0]:
        for g in guidance_rows(con):
            way = -1 if g['priority'] in ('low', 'avoid') else 1
            con.execute("INSERT INTO profile(text, not_this, queries, evidence, way, owner, strength, counts, created, "
                        "updated, origin) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (g['text'], '', '[]', '[]', way, 'you', None, '{}', now, now,
                         'your long-term guidance (%s)' % PRIORITY_SAY[g['priority']].lower()))
            con.execute("UPDATE guidance SET active=0, updated=? WHERE id=?", (now, g['id']))
        con.execute("UPDATE interests SET active=0 WHERE owner='Paperboy' AND active=1")
        log(con, 'the site', 'Moved the long-term guidance into the reader profile as your own lines, and ended '
            "Paperboy's single-word likes (the profile replaces them)", 'profile', 'migrate')
    con.execute("INSERT OR REPLACE INTO settings(key, value, updated, by) VALUES('profile_migrated', '1', ?, 'the site')", (now,))


def profile_text(con, numbered=False):
    """The profile as the morning ranking, the reporter and the Rochester bot read it."""
    out = []
    for p in profile_rows(con):
        tag = 'P%d: ' % p['id'] if numbered else '- '
        line = '%s%s%s' % (tag, 'LESS OF: ' if p['way'] < 0 else '', p['text'])
        if p['not_this']:
            line += ' Not this: %s' % p['not_this']
        out.append(line)
    return '\n'.join(out)


def profile_put(con, lines, by):
    """Paperboy's nightly draft. Its own lines are replaced as a set; his lines only get evidence, strength,
    conflict and (when he wrote none) search questions. A line he removed is never added back."""
    now, done = time.time(), []
    rows = {p['id']: p for p in profile_rows(con, active_only=False)}
    refused = {p['text'].strip().lower() for p in rows.values() if p['refused']}
    keep = set()
    for x in lines[:PROFILE_MAX + 10]:
        pid = x.get('id')
        stats = (json.dumps(x.get('evidence') or [])[:8000], x.get('strength'), json.dumps(x.get('counts') or {}),
                 str(x.get('conflict') or '')[:300] or None)
        if pid in rows and rows[pid]['live']:
            p = rows[pid]
            keep.add(pid)
            if p['owner'] == 'you':
                q = p['queries'] or query_list(x.get('queries'))
                con.execute("UPDATE profile SET evidence=?, strength=?, counts=?, conflict=?, queries=?, updated=? "
                            "WHERE id=?", stats + (json.dumps(q), now, pid))
            else:
                text = str(x.get('text') or p['text']).strip()[:300]
                con.execute("UPDATE profile SET text=?, not_this=?, queries=?, way=?, evidence=?, strength=?, counts=?, "
                            "conflict=?, updated=? WHERE id=?",
                            (text, str(x.get('not_this') or '')[:300], json.dumps(query_list(x.get('queries'))),
                             -1 if int(x.get('way') or 1) < 0 else 1) + stats + (now, pid))
                if text != p['text']:
                    done.append('Reworded: %s' % text)
            continue
        text = str(x.get('text') or '').strip()[:300]
        if not text or text.lower() in refused:
            continue
        cur = con.execute("INSERT INTO profile(text, not_this, queries, evidence, way, owner, strength, counts, conflict, "
                          "created, updated, origin) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          (text, str(x.get('not_this') or '')[:300], json.dumps(query_list(x.get('queries'))), stats[0],
                           -1 if int(x.get('way') or 1) < 0 else 1, 'Paperboy') + stats[1:] + (now, now, by))
        keep.add(cur.lastrowid)
        done.append('Added: %s' % text)
    for pid, p in rows.items():
        if p['owner'] == 'Paperboy' and p['live'] and pid not in keep:
            con.execute("UPDATE profile SET active=0, updated=? WHERE id=?", (now, pid))
            done.append('Dropped (no evidence left): %s' % p['text'])
    if done:
        log(con, by, 'Reader profile: ' + '; '.join(done)[:1500], 'profile', 'put')
    return done


# ------------------------------------------------------------------ interests: his "more of" / "less of" lists and Paperboy's
# An interest never hides anything. His own lists add to (or take from) the score of stories that mention the words he
# typed, so the site keeps the full scrape and the paper leads with what he likes. What Paperboy noticed only reaches
# the morning ranking, which reads meaning instead of matching words (2026-12-20: "heroes can mean a lot").
INTEREST_POINTS = {'you': 2, 'Paperboy': 1}
INTEREST_TOP = 2  # read-32: at most this many top 5 stories fit one reader profile line
LOCAL = 'Local news'
HOLD = {'crime': 'Crime and police news (your ask, Dec 26)',
        'stale': 'Old news: about something already over before today'}  # taste.HOLD  # the top 5 group for news about Rochester and Western New York (taste.rank marks local_news)
REPORTER, REPORTER_TOP = 'the reporter', 2   # the reporter searches the likes, so it could fill the top 5 alone (12-21: 3)
PAPERBOY_MAX = 15        # Paperboy keeps at most this many of its own; the oldest end first
PAPERBOY_DAYS = 30       # each of Paperboy's interests ends after this many days unless it sees new evidence


def interest_rows(con, active_only=True):
    rows = [dict(r) for r in con.execute("SELECT * FROM interests ORDER BY owner DESC, way DESC, id")]
    today = date.today().isoformat()
    for i in rows:
        i['live'] = bool(i['active']) and not (i['until'] and i['until'] < today)
    return [i for i in rows if i['live']] if active_only else rows


def phrase_list(s):
    """'Zelda, retro handhelds' (commas or new lines) -> ['Zelda', 'retro handhelds'], at most 30, 60 chars each."""
    xs = s if isinstance(s, list) else re.split(r'\s*[,\n]\s*', str(s or ''))
    out = []
    for x in xs:
        x = re.sub(r'\s+', ' ', str(x)).strip(' .;')[:60]
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out[:30]


def interest_matches(phrase, st):
    """The phrase as whole words in the headline, summary or section (a plural s is fine), or the story's whole
    topic or source by name ("sports" matches the Sports topic)."""
    p = phrase.strip().lower()
    if not p:
        return False
    topic, source = (st.get('topic') or '').lower(), (st.get('source') or '').lower()
    if p.rstrip('s') in (topic.rstrip('s'), source.rstrip('s')):
        return True
    stem = p[:-1] if len(p) > 3 and p.endswith('s') else p
    pat = r'(?<!\w)%s(?:s|es)?(?!\w)' % re.escape(stem).replace(r'\ ', r'\s+')
    text = ' '.join(str(st.get(k) or '') for k in ('headline', 'summary', 'section', 'beat'))
    return bool(re.search(pat, text, re.I))


def interest_say(i):
    if i['owner'] == 'you':
        return 'you want %s of "%s"' % ('more' if i['way'] > 0 else 'less', i['phrase'])
    return 'Paperboy noticed you %s "%s"' % ('like' if i['way'] > 0 else 'skip', i['phrase'])


def set_interest_list(con, way, phrases, by):
    """His own "more of" (way 1) or "less of" (way -1) list, replaced as a whole. Returns the change line or ''."""
    want = phrase_list(phrases)
    have = [i for i in interest_rows(con) if i['owner'] == 'you' and i['way'] == way]
    gone = [i for i in have if i['phrase'].lower() not in [w.lower() for w in want]]
    new = [w for w in want if w.lower() not in [i['phrase'].lower() for i in have]]
    now = time.time()
    for i in gone:
        con.execute("UPDATE interests SET active=0 WHERE id=?", (i['id'],))
    for w in new:
        con.execute("INSERT INTO interests(phrase, way, owner, why, created) VALUES(?,?,?,?,?)",
                    (w, way, 'you', 'Added by %s' % by, now))
        # his word wins: Paperboy's copy of the same phrase ends, and Paperboy never adds it back
        con.execute("UPDATE interests SET active=0, refused=1 WHERE owner='Paperboy' AND lower(phrase)=? AND active=1",
                    (w.lower(),))
    if not (gone or new):
        return ''
    word = 'More of' if way > 0 else 'Less of'
    line = '%s: %s → %s' % (word, ', '.join(i['phrase'] for i in have) or 'nothing',
                            ', '.join(want) or 'nothing')
    log(con, by, line, 'interest', 'more' if way > 0 else 'less', [i['phrase'] for i in have], want)
    return line


def add_paperboy_interest(con, phrase, way, why, by, until=None):
    """Paperboy's own interest (from its nightly run or chat). Refused when he removed it before or already has it."""
    phrase = (phrase_list(phrase) or [''])[0]
    if not phrase:
        raise ValueError('an interest needs a word or phrase')
    if phrase.lower().rstrip('s') in {t.lower().rstrip('s') for t in NEWS_TOPICS + list(NOT_NEWS)}:
        raise ValueError('"%s" is a whole topic: that is a topic weight, not an interest' % phrase)
    rows = interest_rows(con, active_only=False)
    same = [i for i in rows if i['phrase'].lower() == phrase.lower()]
    if any(i['refused'] for i in same):
        raise ValueError('he removed "%s" before, so Paperboy does not add it again' % phrase)
    if any(i['owner'] == 'you' and i['live'] for i in same):
        raise ValueError('"%s" is already on his own list' % phrase)
    until = clean_date(until) or (date.today() + timedelta(days=PAPERBOY_DAYS)).isoformat()
    mine = next((i for i in same if i['owner'] == 'Paperboy' and i['live'] and i['way'] == way), None)
    if mine:  # new evidence: keep it longer
        con.execute("UPDATE interests SET until=?, why=? WHERE id=?", (until, why[:300], mine['id']))
        log(con, by, 'Kept "%s" (%s) until %s: %s' % (phrase, 'likes' if way > 0 else 'skips', until, why[:200]),
            'interest', str(mine['id']))
        return 'Kept "%s" until %s.' % (phrase, until)
    for i in same:  # the opposite way: the newer evidence wins
        if i['owner'] == 'Paperboy' and i['live']:
            con.execute("UPDATE interests SET active=0 WHERE id=?", (i['id'],))
    cur = con.execute("INSERT INTO interests(phrase, way, owner, why, created, until) VALUES(?,?,?,?,?,?)",
                      (phrase, way, 'Paperboy', why[:300], time.time(), until))
    log(con, by, 'Noticed you %s "%s" (%+d until %s): %s' % ('like' if way > 0 else 'skip', phrase,
                                                            way * INTEREST_POINTS['Paperboy'], until, why[:200]),
        'interest', str(cur.lastrowid))
    live = [i for i in interest_rows(con) if i['owner'] == 'Paperboy']
    for i in sorted(live, key=lambda i: i['created'])[:max(0, len(live) - PAPERBOY_MAX)]:
        con.execute("UPDATE interests SET active=0 WHERE id=?", (i['id'],))
        log(con, by, 'Ended "%s" to stay under %d of its own interests' % (i['phrase'], PAPERBOY_MAX), 'interest', str(i['id']))
    return 'Added "%s".' % phrase


def last_editor_run(con):
    r = con.execute("SELECT * FROM editor_runs ORDER BY id DESC LIMIT 1").fetchone()
    return dict(r, lines=json.loads(r['lines'] or '[]')) if r else None


def clean_date(s):
    s = (s or '').strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        raise ValueError('the date must look like 2027-01-31')


# ------------------------------------------------------------------ editions
def editions():
    return sorted(p.stem for p in EDITIONS.glob('*.json') if re.fullmatch(r'\d{4}-\d\d-\d\d', p.stem))


def load(day):
    return json.loads((EDITIONS / ('%s.json' % day)).read_text())


def view(day, con, settings=None):
    """The edition with feedback and settings applied: what the page (and the printer) shows.
    Each story's score becomes the model's score plus its topic weight and any boost rules (model_score
    keeps the original; adjust says why), so a change on /admin moves the top 5 at once."""
    settings = settings or get_settings(con)
    ed = load(day)
    stories = [s for s in ed['stories'] if not s.get('dup_of')]
    votes = {r['sid']: r['value'] for r in con.execute("SELECT sid, value FROM votes WHERE date=?", (day,))}
    blocks = {r['sid']: r['reason'] for r in con.execute("SELECT sid, reason FROM blocks WHERE date=?", (day,))}
    rules = active_rules(con)
    boosts = [r for r in rules if r['kind'] == 'boost']
    leans = [r for r in rules if r['kind'] in ('more', 'less') and (r['keywords'] or r['sources'] or r['topics'])]
    ints = interest_rows(con)
    weights = settings['topic_weights']
    # read-32, 12-24: a profile edition's ranking already read his own more/less lists by meaning ("named"), so they
    # match no words here (the 12-24 top 5 was three Nintendo Life stories at +2 per word, and a leaked footer that
    # said "Zelda")
    by_model = ed.get('engine') == 'profile'
    live, blocked, hidden = [], [], []
    for s in stories:
        s['vote'] = votes.get(s['id'], 0)
        if s['id'] in blocks:
            s['reason'] = blocks[s['id']]
            blocked.append(s)
            continue
        hit = next((r for r in rules if rule_hits(r, s)), None)
        if hit:
            s['rule'] = hit['text']
            hidden.append(s)
            continue
        if s.get('hold') in HOLD:  # the morning ranking's crime and old-news flags (his ask 2026-12-26)
            s['rule'] = HOLD[s['hold']]
            hidden.append(s)
            continue
        base = s.get('score', 5)
        adj = []
        if weights.get(s.get('topic')):
            adj.append(('%s topic weight' % s['topic'], weights[s['topic']]))
        adj += [('boost: %s' % r['text'], r['amount'] or 3) for r in boosts if rule_matches(r, s)]
        adj += [('rule: %s' % r['text'], 2 if r['kind'] == 'more' else -2) for r in leans if rule_matches(r, s)]
        if s.get('local_news') and settings['local_weight']:
            adj.append(('local news', settings['local_weight']))
        hits = [] if by_model else [i for i in ints if i['owner'] == 'you' and interest_matches(i['phrase'], s)][:2]
        adj += [(interest_say(i), i['way'] * INTEREST_POINTS.get(i['owner'], 1)) for i in hits]
        if adj:
            s['model_score'] = base
            s['score'] = base + sum(n for _, n in adj)
            s['adjust'] = ['%s %+d' % (why, n) for why, n in adj]
        live.append(s)
    # top 5 by (adjusted) score, the build's order breaking ties; at most top_per_topic per topic and REPORTER_TOP
    # from the reporter, no satire
    build = {i: n for n, i in enumerate(ed.get('top', []))}
    order = sorted(live, key=lambda s: (-s.get('score', 5), build.get(s['id'], 99), s['id']))
    fits = lambda s: not (s.get('topic') in ('Satire',) + NOT_NEWS or s.get('ran') or s.get('no_top')
                          or s.get('editor_cut'))  # ran = already ran this week; no_top = a reporter desk;
    # editor_cut = the build's editor pass said it does not belong in his paper (12-26)
    # read-32: the build's "Something new" pick (an interest the paper is still learning about) keeps the last slot,
    # unless it was hidden, blocked or moved below the stories it would push out
    explore = next((s for s in live if s['id'] == ed.get('explore') and fits(s) and s.get('score', 5) >= 5), None)
    top, per = [], {}
    group = lambda s: LOCAL if s.get('local_news') else s.get('topic')  # local news has its own slots (12-24)
    named = lambda s: ('named', s['named'].lower()) if s.get('named') else None
    for s in order:
        if s is explore or not fits(s) or per.get(group(s), 0) >= settings['top_per_topic']:
            continue
        if s.get('extra') == REPORTER and per.get(REPORTER, 0) >= REPORTER_TOP:
            continue
        if s.get('interest') and per.get(('interest', s['interest']), 0) >= INTEREST_TOP:
            continue
        if named(s) and per.get(named(s), 0) >= INTEREST_TOP:
            continue
        top.append(s)
        for k in (group(s), REPORTER if s.get('extra') == REPORTER else None,
                  ('interest', s['interest']) if s.get('interest') else None, named(s)):
            if k:
                per[k] = per.get(k, 0) + 1
        if len(top) == (4 if explore else 5):
            break
    if explore:
        explore['explore'] = True
        top.append(explore)
    roc = sorted([s for s in live if s.get('topic') == 'Rochester' and s.get('local') != 'hood'],
                 key=lambda s: (s.get('local') == 'later', -s.get('score', 5), s['id']))
    hood = [s for s in live if s.get('topic') == 'Rochester' and s.get('local') == 'hood']  # the bot's order, best first
    comics = [s for s in live if s.get('topic') == 'Comics']
    # his blocks are "never", so a word rule also hides a film ("Hide stories about Jesus" and a nativity film, 12-21)
    # or a recipe
    words = [r for r in rules if r['kind'] == 'hide' and r['keywords']]
    hidden_text = lambda text: any(rule_matches(r, {'headline': text}) for r in words)
    movies = {where: [f for f in films if not hidden_text('%s %s' % (f.get('title'), f.get('overview')))]
              for where, films in (ed.get('movies') or {}).items()}
    recipes = [x for x in ed.get('recipes') or []
               if not hidden_text(' '.join([x.get('title') or '', x.get('summary') or ''] + (x.get('ingredients') or [])))]
    return {'date': day, 'edition': ed, 'live': live, 'top': top, 'blocked': blocked, 'hidden': hidden,
            'rochester': roc, 'hood': hood, 'comics': comics, 'calvin': ed.get('calvin'), 'movies': movies,
            'nature': ed.get('nature'), 'recipes': recipes, 'settings': settings}


# ------------------------------------------------------------------ rendering
def esc(s):
    return html.escape(s or '', quote=True)


def nice_day(day):
    d = date.fromisoformat(day)
    return d.strftime('%A, %B ') + str(d.day) + d.strftime(', %Y')


def short_day(day):
    d = date.fromisoformat(day)
    return '%s %s %d' % (d.strftime('%a'), d.strftime('%b'), d.day)


def when_ts(ts):
    d = datetime.fromtimestamp(ts)
    return '%s %s %d, %s' % (d.strftime('%a'), d.strftime('%b'), d.day, d.strftime('%-I:%M %p'))


def short_when(when, day):
    m = re.match(r'([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\s+(.+?)\s*(ET)?$', when or '')
    if not m:
        return when or ''
    try:
        d = datetime.strptime('%s %s %s' % m.group(1, 2, 3), '%b %d %Y').date()
    except ValueError:
        return when
    return m.group(4) if d.isoformat() == day else '%s %s, %s' % (m.group(1), m.group(2), m.group(4))


def first_sentence(s):
    m = re.match(r'(.+?[.!?])(\s|$)', s or '')
    return m.group(1) if m else (s or '')


def meta_line(st, day):
    bits = [st['source'] + (' / ' + st['section'] if st.get('section') else '')]
    if st.get('outlet'):
        bits.append('via ' + st['outlet'])
    if st.get('via'):
        bits.append('from ' + re.sub(r'\s*\(.*\)$', '', st['via']))
    t = short_when(st.get('when'), day)
    if t:
        bits.append(t)
    return ' · '.join(esc(b) for b in bits)


def safe_url(u):
    return u if re.match(r'^https?://', u or '', re.I) else '#'  # feed text: never javascript: or data: links


def link(st, day=None):
    """The headline link. With a day it goes through /go/DATE/ID, which counts the click (Paperboy learns from what he
    opens) and then sends him on to the story."""
    label = ('Update: ' if st.get('update_of') else '') + esc(st['headline']) + (
        ' <span class="meta">(satire)</span>' if st.get('satire') else '')
    href = safe_url(st['url'])
    if day and href != '#':
        href = '/go/%s/%d' % (day, st['id'])
    return '<a class="hl" href="%s" rel="noopener noreferrer">%s</a>' % (esc(href), label)


def why_here(st):
    """'Why it is here' for a top story: the reader profile line it fits (read-32), a "Something new" pick, an
    update to news that already ran, and any change to the ranking's score."""
    bits = []
    if st.get('explore'):
        bits.append('<b>Something new:</b> a kind of story the paper is still learning about you%s.' % (
            ' ("%s")' % esc(st['interest_text']) if st.get('interest_text') else ''))
    elif st.get('interest_text'):
        bits.append('It fits your profile line "%s".' % esc(st['interest_text']))
    if st.get('named'):
        bits.append('It is about "%s", from your own "more of" list.' % esc(st['named']))
    if st.get('local_news'):
        bits.append('It is local news.')
    if st.get('update_of'):
        bits.append('New since "%s" ran on %s.' % (esc(st['update_of'].get('headline')),
                                                   esc(short_day(st['update_of'].get('date')))))
    if st.get('adjust'):
        bits.append('The morning ranking gave it %s of 10, then %s.' % (st.get('model_score', '?'),
                                                                     esc('; '.join(st['adjust']))))
    return '<p class="why">Why it is here: %s</p>' % ' '.join(bits) if bits else ''


def also(st):
    if not st.get('also'):
        return ''
    parts = ['<a href="%s" rel="noopener noreferrer">%s</a>' % (esc(safe_url(a['url'])), esc(a['source'])) for a in st['also']]
    return '<div class="also">Also covered by %s.</div>' % ', '.join(parts)


def form(day, sid, action, label, cls='', extra=''):
    return ('<form method="post" action="/act"><input type="hidden" name="date" value="%s">'
            '<input type="hidden" name="sid" value="%d"><input type="hidden" name="action" value="%s">%s'
            '<button%s>%s</button></form>') % (day, sid, action, extra, ' class="%s"' % cls if cls else '', label)


def actions(st, day, back=''):
    """More / Less / Block. back: the page to return to (the story page a paper QR code opens), else the edition."""
    v = st.get('vote', 0)
    bk = '<input type="hidden" name="back" value="%s">' % esc(back) if back else ''
    up = form(day, st['id'], 'clear' if v > 0 else 'up', 'More like this' + (' ✓' if v > 0 else ''), 'on' if v > 0 else '', bk)
    down = form(day, st['id'], 'clear' if v < 0 else 'down', 'Less like this' + (' ✓' if v < 0 else ''), 'on' if v < 0 else '', bk)
    block = ('<details><summary>Block…</summary><form method="post" action="/act">'
             '<input type="hidden" name="date" value="%s"><input type="hidden" name="sid" value="%d">'
             '<input type="hidden" name="action" value="block">%s'
             '<label for="r%d">Why? With a reason, stories like it stay hidden from now on. Without one, only this '
             'story is hidden.</label>'
             '<textarea id="r%d" name="text" rows="2" maxlength="%d" placeholder="For example: I don\'t like Sonic the Hedgehog"></textarea>'
             '<div class="row"><button class="go">Block this story</button></div></form></details>') % (
        day, st['id'], bk, st['id'], st['id'], MAX_TEXT)
    return '<div class="acts">%s%s%s</div>' % (up, down, block)


def story(st, day, summary='first'):
    s = st.get('summary', '')
    text = s if summary == 'full' else first_sentence(s) if summary == 'first' else ''
    return ('<div class="story" id="s%d">%s<div class="meta">%s</div>%s%s%s</div>' % (
        st['id'], link(st, day), meta_line(st, day), '<p class="sum">%s</p>' % esc(text) if text else '',
        also(st), actions(st, day)))


def film_details(f, repeat=False):
    """'Dir. Frank Capra · James Stewart, Donna Reed · Rotten Tomatoes 94%' and a short description.
    repeat: the film was already described under another theater, so only say that."""
    if repeat:
        return '<div class="det">Details above.</div>'
    bits = []
    if f.get('directors'):
        bits.append('Dir. ' + ', '.join(f['directors']))
    if f.get('cast'):
        bits.append('With ' + ', '.join(f['cast']))
    if f.get('rt') is not None:
        bits.append('Rotten Tomatoes %d%%' % f['rt'])
    out = '<div class="det">%s</div>' % esc(' · '.join(bits)) if bits else ''
    if f.get('overview'):
        out += '<div class="desc">%s</div>' % esc(f['overview'])
    return out


def recipe_block(recipes):
    """The Chef bot's picks (chef.py): the first in full, the rest as a link and a line."""
    if not recipes:
        return ''
    meta = lambda r: ' · '.join(x for x in ('From ' + r['from'] if r.get('from') else '',
                                            'serves %s' % r['serves'] if r.get('serves') else '', r.get('time')) if x)
    r = recipes[0]
    out = ['<section class="recipe"><h2>Recipe of the day</h2>',
           '<p class="hint">Picked by the Chef bot from Serious Eats, in your Apple News when it is there.</p>',
           '<a class="hl" href="%s" rel="noopener noreferrer">%s</a><div class="meta">%s</div>' % (
               esc(safe_url(r['url'])), esc(r['title']), esc(meta(r))),
           ('<p class="why">%s</p>' % esc(r['why'])) if r.get('why') else '',
           ('<p class="sum">%s</p>' % esc(r['summary'])) if r.get('summary') else '',
           '<h3 class="sub">Ingredients</h3><ul>%s</ul>' % ''.join('<li>%s</li>' % esc(i) for i in r['ingredients']),
           '<h3 class="sub">Steps</h3><ol>%s</ol>' % ''.join('<li>%s</li>' % esc(x) for x in r['steps'])]
    for r in recipes[1:]:
        out.append('<h3 class="sub">Also from the Chef</h3><a class="hl" href="%s" rel="noopener noreferrer">%s</a>'
                   '<div class="meta">%s</div>%s' % (esc(safe_url(r['url'])), esc(r['title']), esc(meta(r)),
                                                     ('<p class="sum">%s</p>' % esc(r['summary'])) if r.get('summary') else ''))
    out.append('</section>')
    return ''.join(out)


def movies_block(movies):
    if not any(movies.values()):
        return ''
    out = ['<h3 class="sub">At the movies</h3>']
    described = set()
    for theater, films in movies.items():
        if not films:
            continue
        rows = []
        for f in films:
            extra = ' · '.join(x for x in (f.get('year') if theater == 'The Little' and f.get('year', '9') < str(date.today().year - 1) else '',
                                             f.get('rating'), f.get('runtime')) if x)
            times = ', '.join(f.get('times', []))
            note = f.get('note', '')
            rows.append('<div class="film"><b>%s</b>%s%s%s</div>' % (
                esc(f['title']), (' <span class="meta">%s</span>' % esc(extra)) if extra else '',
                ('<div class="meta">%s</div>' % esc(times or note)) if (times or note) else '',
                film_details(f, f['title'].lower() in described)))
            if f.get('overview'):
                described.add(f['title'].lower())
        label = ('in US theaters, check Cinemark for times' if theater == 'Opening this week'
                 else 'today\'s showtimes' if any(f.get('times') for f in films) else 'now playing')
        out.append('<div class="theater"><div class="tname">%s <span class="meta">%s</span></div>%s</div>' % (
            esc(theater), label, ''.join(rows)))
    return ''.join(out)


def comic_block(st, day):
    """One comic: series and title, the image, its hover text, and the usual buttons."""
    title = esc(st['source']) + ((': ' + esc(st['headline'])) if st['headline'] != st['source'] else '')
    kind = ' <span class="meta">(from the archive)</span>' if st.get('comic_kind') == 'archive' else ''
    return ('<div class="comic" id="s%d"><a class="hl" href="%s" rel="noopener noreferrer">%s</a>%s'
            '<img src="/comics/%s" width="%d" height="%d" alt="%s" loading="lazy">%s%s</div>') % (
        st['id'], esc(safe_url(st['url'])), title, kind, esc(st['img']), st.get('w') or 0, st.get('h') or 0,
        esc(st['source'] + ' comic'), ('<p class="alt">%s</p>' % esc(st['summary']))
        if st.get('summary') and st['summary'].strip().lower() != st['headline'].strip().lower() else '',
        actions(st, day))


def page(title, body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light dark"><title>%s</title><style>%s</style></head>'
            '<body><main>%s</main></body></html>') % (esc(title), CSS, body)


def learned_section(con):
    rules = active_rules(con)
    pending = con.execute("SELECT * FROM notes WHERE status='pending' ORDER BY id").fetchall()
    out = ['<h2 id="learned">What I\'ve learned <span class="n">%d</span></h2>' % len(rules),
           '<p class="hint">Rules from what you told me. "Hide" rules apply right away. '
           'Your votes and the other rules shape tomorrow\'s ranking. '
           'To say what you want more or less of, or to edit rules, your reader profile or the printed paper, use the '
           '<a href="/admin">admin page</a>.</p>']
    if not rules:
        out.append('<p class="notes">No rules yet.</p>')
    for r in rules:
        out.append('<div class="rule"><div>%s</div><div class="from">%s</div>'
                   '<div class="acts"><form method="post" action="/act"><input type="hidden" name="action" value="ruleoff">'
                   '<input type="hidden" name="rule" value="%d"><button>Remove this rule</button></form></div></div>'
                   % (esc(r['text']), esc(r['origin']), r['id']))
    if pending:
        out.append('<p class="hint" style="margin-top:16px">Waiting to be learned (within about 20 minutes):</p>')
        for n in pending:
            out.append('<div class="rule"><div>"%s"</div><div class="from">%s</div></div>' % (
                esc(n['text']), esc('About: ' + n['headline']) if n['headline'] else 'Told directly'))
    out.append('<form method="post" action="/act" style="margin-top:16px"><input type="hidden" name="action" value="note">'
               '<label for="tell">Tell me something about what you want (optional)</label>'
               '<input type="text" id="tell" name="text" maxlength="%d" placeholder="For example: more retro hardware news">'
               '<div class="row"><button>Save</button></div></form>' % MAX_TEXT)
    return ''.join(out)


def render_story(day, sid, con):
    """One story on its own page: what each QR code on the printed paper opens (his ask 2026-12-26). The whole
    summary, why it ran, other outlets, a link to the full article, and More / Less / Block."""
    v = view(day, con)
    pool = v['live'] + v['rochester'] + v['hood'] + v['blocked'] + v['hidden']
    st = next((s for s in pool if s['id'] == sid), None)
    if st is None:
        st = next((s for s in v['edition']['stories'] if s['id'] == sid), None)
        if st is None:
            return None
        if st.get('dup_of'):  # a merged duplicate: show the story it was folded into
            lead = next((s for s in pool if s['id'] == st['dup_of']), None)
            st = lead or st
    href = safe_url(st.get('url'))
    go = '/go/%s/%d' % (day, st['id']) if href != '#' else ''
    note = ''
    if st.get('reason') is not None and st in v['blocked']:
        note = '<div class="notice">You blocked this story%s.</div>' % (': "%s"' % esc(st['reason']) if st['reason'] else '')
    elif st.get('rule'):
        note = '<div class="notice">Hidden by your rule "%s".</div>' % esc(st['rule'])
    body = ('<header class="mast"><h1>Today</h1><div class="date">%s</div></header>%s'
            '<article class="story one">%s<div class="meta">%s</div><p class="sum">%s</p>%s%s%s%s</article>'
            '<p><a href="/d/%s#s%d">The whole paper for %s</a></p>') % (
        esc(nice_day(day)), note, link(st, day), meta_line(st, day), esc(st.get('summary')),
        ('<p class="readon"><a class="hl" href="%s" rel="noopener noreferrer">Read the full story at %s</a></p>' % (
            esc(go), esc(st.get('source') or 'the source'))) if go else '',
        why_here(st), also(st), actions(st, day, '/s/%s/%d' % (day, st['id'])),
        day, st['id'], esc(short_day(day)))
    return page(st.get('headline') or 'Story', body)


def render(day, con, latest_note=''):
    v = view(day, con)
    ed, live, top, cfg = v['edition'], v['live'], v['top'], v['settings']
    news = [s for s in live if s.get('topic') not in NOT_NEWS]
    sources = sorted({s['source'] for s in ed['stories'] if s.get('topic') not in NOT_NEWS})
    out = ['<header class="mast"><h1>Today</h1><div class="date">%s</div>' % esc(nice_day(day)),
           '<p class="lede">%d stories from %d sources. The top 5 come first, then your neighborhood, Rochester, '
           'everything by topic, and the comics.</p></header>' % (len(news), len(sources))]
    if latest_note:
        out.append('<div class="notice">%s</div>' % esc(latest_note))
    if not ed.get('model_ok', True):
        out.append('<div class="notice">The sorting step failed this morning, so stories are not ranked today.</div>')
    if v.get('nature'):  # the Naturalist bot's note: the natural world around Cobbs Hill today
        out.append('<section class="nature"><h2>The world around you</h2><p>%s</p></section>' % esc(v['nature']))
    out.append('<h2>Top 5</h2><ol class="top">')
    for st in top:
        out.append('<li id="s%d">%s<div class="meta">%s</div><p class="sum">%s</p>%s%s%s</li>' % (
            st['id'], link(st, day), meta_line(st, day), esc(st.get('summary')), why_here(st), also(st), actions(st, day)))
    out.append('</ol>')
    if v['hood']:
        out.append('<section><h2>Your neighborhood <span class="n">%d</span></h2>' % len(v['hood']))
        out.append('<p class="hint">Local politics, businesses, meetings and things to check out around 14620, '
                   'picked by the Rochester bot from local news and public calendars.</p>')
        for s in v['hood']:
            out.append(story(s, day, summary='full').replace(
                '</p>', '</p>%s' % ('<p class="why">%s</p>' % esc(s['why']) if s.get('why') else ''), 1))
        out.append('</section>')
    roc, movies = v['rochester'], v['movies']
    if roc or any(movies.values()):
        week = sorted([s for s in roc if s.get('local') not in ('later', 'new')][:8], key=lambda s: s.get('start') or '9')
        shown = (week + [s for s in roc if s.get('local') == 'later'][:3]  # this week by date, then coming up,
                 + [s for s in roc if s.get('local') == 'new'][:2])        # then new places in town
        rest = [s for s in roc if s not in shown]
        out.append('<section><h2>Around Rochester <span class="n">%d</span></h2>' % len(roc))
        out.append('<p class="hint">Picked for you by the Rochester bot from local listings. Dates come from the listing.</p>')
        out.extend(story(s, day, summary='full') for s in shown)
        if rest:
            out.append('<details><summary>%d more around Rochester</summary>%s</details>' % (
                len(rest), ''.join(story(s, day, summary='full') for s in rest)))
        out.append(movies_block(movies))
        out.append('</section>')
    topset = {s['id'] for s in top}
    sections = []  # topic-section stories shown unfolded, in page order (record_shown)
    for topic in ed.get('topics', []):
        if topic in NOT_NEWS:
            continue
        items = sorted([s for s in live if s.get('topic') == topic and s['id'] not in topset],
                       key=lambda s: (-s.get('score', 5), s['id']))
        if not items:
            continue
        shown = items if topic == 'Satire' else [s for s in items if s.get('score', 5) >= cfg['shown_min_score']][:cfg['shown_per_topic']]
        sections += shown
        rest = [s for s in items if s not in shown]
        out.append('<section><h2>%s <span class="n">%d</span></h2>' % (esc(topic), len(items)))
        out.extend(story(s, day) for s in shown)
        if rest:
            out.append('<details><summary>%d more in %s</summary>%s</details>' % (
                len(rest), esc(topic), ''.join(story(s, day, summary='none') for s in rest)))
        out.append('</section>')
    record_shown(con, day, {'top': top, 'hood': v['hood'], 'section': sections})
    out.append(recipe_block(v.get('recipes')))
    if v['comics'] or v['calvin']:
        out.append('<section><h2>Comics <span class="n">%d</span></h2>' % (len(v['comics']) + (1 if v['calvin'] else 0)))
        out.append('<p class="hint">"More like this" and "Less like this" change how often each comic shows up. '
                   'Block one with a reason to stop it.</p>')
        out.extend(comic_block(s, day) for s in v['comics'])
        c = v['calvin']
        if c and c.get('img'):
            out.append('<div class="comic"><a class="hl" href="%s" rel="noopener noreferrer">Calvin and Hobbes</a>'
                       '<img src="/comics/%s" width="%d" height="%d" alt="Calvin and Hobbes comic" loading="lazy">'
                       '<p class="alt">Every day, by Bill Watterson (GoComics).</p></div>' % (
                           esc(safe_url(c.get('link'))), esc(c['img']), c.get('w') or 0, c.get('h') or 0))
        out.append('</section>')
    if v['blocked'] or v['hidden']:
        out.append('<h2>Not shown today <span class="n">%d</span></h2>' % (len(v['blocked']) + len(v['hidden'])))
    if v['blocked']:
        rows = ''.join('<div class="story" id="s%d">%s<div class="meta">%s%s</div><div class="acts">%s</div></div>' % (
            s['id'], link(s, day), meta_line(s, day), (' · your reason: "%s"' % esc(s['reason'])) if s.get('reason') else '',
            form(day, s['id'], 'unblock', 'Unblock')) for s in v['blocked'])
        out.append('<details><summary>You blocked %d</summary>%s</details>' % (len(v['blocked']), rows))
    if v['hidden']:
        rows = ''.join('<div class="story">%s<div class="meta">%s · rule: %s</div></div>' % (
            link(s, day), meta_line(s, day), esc(s['rule'])) for s in v['hidden'])
        out.append('<details><summary>Hidden by your rules: %d</summary>%s</details>' % (len(v['hidden']), rows))
    out.append(learned_section(con))
    if ed.get('notes'):
        out.append('<h2>Source notes</h2>')
        out.extend('<p class="notes"><b>%s:</b> %s</p>' % (esc(n['source']), esc(n['text'])) for n in ed['notes'])
    days = editions()
    i = days.index(day)
    prev = '<a href="/d/%s">&larr; %s</a>' % (days[i - 1], esc(nice_day(days[i - 1]))) if i > 0 else '<span></span>'
    nxt = '<a href="/d/%s">%s &rarr;</a>' % (days[i + 1], esc(nice_day(days[i + 1]))) if i + 1 < len(days) else '<a href="/archive">Archive</a>'
    out.append('<nav class="days">%s%s</nav>' % (prev, nxt))
    out.append('<footer>Built %s from the 05:00 news brief.</footer>' % esc(ed.get('built_at', '')))
    out.append('<footer><a href="/admin">Admin: settings, your reader profile, blocks and metrics</a></footer>')
    return page('Today · ' + nice_day(day), ''.join(out))


def render_archive():
    items = ''.join('<li><a href="/d/%s">%s</a></li>' % (d, esc(nice_day(d))) for d in reversed(editions()))
    return page('Today · Archive', '<header class="mast"><h1>Today</h1><div class="date">Archive</div></header>'
                '<ul class="arch">%s</ul><nav class="days"><a href="/">Latest edition</a><a href="/admin">Admin</a></nav>' % items)


# ------------------------------------------------------------------ feedback writes
def snapshot(day, sid):
    for s in load(day)['stories']:
        if s['id'] == sid:
            return s
    raise KeyError('no story %s in %s' % (sid, day))


def act(con, f, by='today page'):
    """Apply one browser action. Returns the URL to send him back to."""
    a = f.get('action', '')
    now = time.time()
    if a in ('ruleoff',):
        r = con.execute("SELECT text FROM rules WHERE id=? AND active=1", (int(f['rule']),)).fetchone()
        con.execute("UPDATE rules SET active=0 WHERE id=?", (int(f['rule']),))
        if r:
            log(con, by, 'Turned off rule #%s: %s' % (f['rule'], r['text']), 'rule', str(f['rule']))
        return '/#learned'
    if a == 'note':
        text = (f.get('text') or '').strip()[:MAX_TEXT]
        if text:
            con.execute("INSERT INTO notes(text, ts) VALUES(?, ?)", (text, now))
            if by != 'today page':  # his own notes show under "Notes"; log the ones a bot sent
                log(con, by, 'Sent a note to the learning loop: "%s"' % text, 'note')
        return '/#learned'
    day, sid = f['date'], int(f['sid'])
    if day not in editions():
        raise KeyError('unknown edition')
    back = '/d/%s#s%d' % (day, sid)
    if re.fullmatch(r'/s/%s/%d' % (re.escape(day), sid), f.get('back') or ''):  # voted on the story page (paper QR code)
        back = f['back']
    if a in ('up', 'down'):
        s = snapshot(day, sid)
        con.execute("INSERT OR REPLACE INTO votes VALUES(?,?,?,?,?,?,?,?)", (
            day, sid, 1 if a == 'up' else -1, s['headline'], s['source'], s.get('topic'), s.get('summary'), now))
    elif a == 'clear':
        con.execute("DELETE FROM votes WHERE date=? AND sid=?", (day, sid))
    elif a == 'block':
        s = snapshot(day, sid)
        reason = (f.get('text') or '').strip()[:MAX_TEXT]
        con.execute("INSERT OR REPLACE INTO blocks VALUES(?,?,?,?,?,?,?,?)", (
            day, sid, reason, s['headline'], s['source'], s.get('topic'), s.get('summary'), now))
        if reason:
            con.execute("INSERT INTO notes(text, date, sid, headline, ts) VALUES(?,?,?,?,?)",
                        (reason, day, sid, s['headline'], now))
        if back.startswith('/s/'):
            return back
        return '/d/%s#learned' % day if reason else '/d/%s' % day
    elif a == 'unblock':
        con.execute("DELETE FROM blocks WHERE date=? AND sid=?", (day, sid))
    else:
        raise KeyError('unknown action')
    return back


def feedback_json(con, days=60):
    since = time.time() - days * 86400
    rows = lambda q: [dict(r) for r in con.execute(q, (since,))]
    return {'votes': rows("SELECT * FROM votes WHERE ts > ? ORDER BY ts"),
            'blocks': rows("SELECT * FROM blocks WHERE ts > ? ORDER BY ts"),
            'clicks': rows("SELECT * FROM clicks WHERE ts > ? ORDER BY ts"),
            'rules': active_rules(con),
            'interests': interest_rows(con),
            'shown': rows("SELECT date, sid, place, rank FROM shown WHERE ts > ? ORDER BY date, place, rank"),
            'pending': [dict(r) for r in con.execute("SELECT * FROM notes WHERE status='pending' ORDER BY id")]}


def record_shown(con, day, places):
    """The first place each story was shown on the page: {'top': [stories in order], 'hood': [...], 'section': [...]}."""
    now = time.time()
    con.executemany("INSERT OR IGNORE INTO shown(date, sid, place, rank, ts) VALUES(?,?,?,?,?)",
                    [(day, s['id'], place, n, now) for place, xs in places.items() for n, s in enumerate(xs, 1)])


def apply_rules(con, body):
    """From the Mac: {"rules": [{note_id, text, kind, keywords, sources, topics}], "ignored": [note_id]}."""
    now = time.time()
    for r in body.get('rules', []):
        kind = r.get('kind') if r.get('kind') in ('hide', 'less', 'more') else 'less'
        note = con.execute("SELECT * FROM notes WHERE id=?", (r.get('note_id'),)).fetchone()
        when = datetime.fromtimestamp(note['ts']) if note else None
        origin = 'From your note on %s %d: "%s"' % (when.strftime('%b'), when.day, note['text']) if note else 'Learned'
        clean = lambda xs: json.dumps([str(x)[:60] for x in (xs or []) if str(x).strip()][:12])
        cur = con.execute("INSERT INTO rules(text, kind, keywords, sources, topics, origin, created) VALUES(?,?,?,?,?,?,?)",
                          (str(r.get('text', ''))[:200], kind, clean(r.get('keywords')), clean(r.get('sources')),
                           clean(r.get('topics')), origin, now))
        log(con, 'learn job', 'Learned rule #%d: %s' % (cur.lastrowid, str(r.get('text', ''))[:200]), 'rule', str(cur.lastrowid))
        if note:
            con.execute("UPDATE notes SET status='learned', rule_id=? WHERE id=?", (cur.lastrowid, note['id']))
    for nid in body.get('ignored', []):
        con.execute("UPDATE notes SET status='ignored' WHERE id=?", (nid,))


# ------------------------------------------------------------------ admin writes (forms and POST /api/admin)
def words_list(s):
    """'Sonic, Mega Man' or ['Sonic', 'Mega Man'] -> ['Sonic', 'Mega Man'] (trimmed, at most 12, 60 chars each)."""
    xs = s if isinstance(s, list) else re.split(r'\s*,\s*', str(s or ''))
    return [str(x).strip()[:60] for x in xs if str(x).strip()][:12]


def add_rule(con, kind, keywords, sources, topics, text, by, amount=0):
    if not (keywords or sources or topics):
        raise ValueError('say what to match: words, a source or a topic')
    if not text:
        what = ', '.join(keywords + sources + topics)
        text = {'hide': 'Hide stories about %s.', 'boost': 'Lead with stories about %s.'}[kind] % what
        if kind == 'hide' and sources and not keywords and not topics:
            text = 'Hide everything from %s.' % ', '.join(sources)
        if kind == 'hide' and topics and not keywords and not sources:
            text = 'Hide the %s topic.' % ', '.join(topics)
    cur = con.execute("INSERT INTO rules(text, kind, keywords, sources, topics, origin, created, amount) VALUES(?,?,?,?,?,?,?,?)",
                      (text[:200], kind, json.dumps(keywords), json.dumps(sources), json.dumps(topics),
                       'Added by %s on %s' % (by, short_day(date.today().isoformat())), time.time(), amount))
    log(con, by, 'Added rule #%d: %s' % (cur.lastrowid, text[:200]), 'rule', str(cur.lastrowid))
    return cur.lastrowid


SUGGESTION_OPS = ('block_add', 'boost_add', 'weight', 'guide_add', 'guide_renew', 'set', 'note_retry', 'interest_add')


def admin_act(con, f, by):
    """One admin change, from the page's forms (strings) or POST /api/admin (JSON). Returns a short 'done' line."""
    op = f.get('op', '')
    num = lambda k: int(f[k])
    if op == 'set':  # {"values": {key: value}} (API) or one form with every setting as a field
        vals = f['values'] if isinstance(f.get('values'), dict) else form_settings(con, f)
        lines = set_settings(con, vals, by, str(f.get('why') or '')[:120])
        return ('Saved: ' + '; '.join(lines)) if lines else 'Nothing changed.'
    if op == 'weight':  # one topic (API, suggestion) or the whole weights form
        cur = dict(get_settings(con)['topic_weights'])
        if f.get('topic'):
            cur[str(f['topic'])] = int(f.get('value', 0))
        else:
            for k, v in f.items():
                if k.startswith('w_'):
                    cur[k[2:]] = int(v)
        lines = set_settings(con, {'topic_weights': cur}, by)
        return 'Saved: ' + '; '.join(lines) if lines else 'Nothing changed.'
    if op == 'undo':
        row = undo_change(con, f.get('id'), by)
        return 'Undid change #%d: %s' % (row['id'], row['what'])
    if op == 'guide_add':
        text = str(f.get('text') or '').strip()[:300]
        if not text:
            raise ValueError('write the guidance first')
        # read-32: the long-term guidance is now the reader profile, so a guidance line becomes one of his lines
        return admin_act(con, {'op': 'profile_add', 'text': text,
                               'way': -1 if f.get('priority') in ('low', 'avoid') else 1}, by)
    if op == 'guide_edit':
        g = con.execute("SELECT * FROM guidance WHERE id=?", (num('id'),)).fetchone()
        if not g:
            raise KeyError('no such guidance')
        text = str(f.get('text') or g['text']).strip()[:300]
        pr = f.get('priority') if f.get('priority') in PRIORITIES else g['priority']
        until = clean_date(f.get('until')) if 'until' in f else g['until']
        con.execute("UPDATE guidance SET text=?, priority=?, until=?, updated=? WHERE id=?", (text, pr, until, time.time(), g['id']))
        log(con, by, 'Edited guidance #%d: %s' % (g['id'], text), 'guidance', str(g['id']),
            {'text': g['text'], 'priority': g['priority'], 'until': g['until']}, {'text': text, 'priority': pr, 'until': until})
        return 'Saved.'
    if op == 'guide_renew':
        until = clean_date(f.get('until')) or (date.today() + timedelta(days=30)).isoformat()
        con.execute("UPDATE guidance SET until=?, active=1, updated=? WHERE id=?", (until, time.time(), num('id')))
        log(con, by, 'Renewed guidance #%d until %s' % (num('id'), until), 'guidance', str(num('id')))
        return 'Renewed until %s.' % until
    if op in ('guide_off', 'guide_on'):
        g = con.execute("SELECT * FROM guidance WHERE id=?", (num('id'),)).fetchone()
        if not g:
            raise KeyError('no such guidance')
        con.execute("UPDATE guidance SET active=?, updated=? WHERE id=?", (1 if op == 'guide_on' else 0, time.time(), g['id']))
        log(con, by, '%s guidance #%d: %s' % ('Turned back on' if op == 'guide_on' else 'Turned off', g['id'], g['text']),
            'guidance', str(g['id']))
        return 'Done.'
    if op == 'block_add':
        rid = add_rule(con, 'hide', words_list(f.get('words')), words_list(f.get('source')), words_list(f.get('topic')),
                       str(f.get('text') or '').strip(), by)
        return 'Blocked (rule #%d). It applies to the site and the paper right away.' % rid
    if op == 'boost_add':
        amount = max(1, min(int(f.get('amount') or 3), 5))
        rid = add_rule(con, 'boost', words_list(f.get('words')), words_list(f.get('source')), [],
                       str(f.get('text') or '').strip(), by, amount)
        return 'Boost added (rule #%d, +%d). The top 5 changes right away.' % (rid, amount)
    if op == 'rule_edit':
        r = con.execute("SELECT * FROM rules WHERE id=?", (num('id'),)).fetchone()
        if not r:
            raise KeyError('no such rule')
        old = rule_dict(r)
        new = {'text': str(f.get('text') or r['text']).strip()[:200], 'keywords': words_list(f.get('keywords', old['keywords'])),
               'sources': words_list(f.get('sources', old['sources'])), 'topics': words_list(f.get('topics', old['topics'])),
               'amount': max(0, min(int(f.get('amount') or old['amount'] or 0), 5))}
        if r['kind'] in ('hide', 'boost') and not (new['keywords'] or new['sources'] or new['topics']):
            raise ValueError('a %s rule needs words, a source or a topic' % r['kind'])
        con.execute("UPDATE rules SET text=?, keywords=?, sources=?, topics=?, amount=? WHERE id=?",
                    (new['text'], json.dumps(new['keywords']), json.dumps(new['sources']), json.dumps(new['topics']),
                     new['amount'], r['id']))
        log(con, by, 'Edited rule #%d: %s' % (r['id'], new['text']), 'rule', str(r['id']),
            {k: old[k] for k in new}, new)
        return 'Saved rule #%d.' % r['id']
    if op in ('rule_off', 'rule_on'):
        r = con.execute("SELECT * FROM rules WHERE id=?", (num('id'),)).fetchone()
        if not r:
            raise KeyError('no such rule')
        con.execute("UPDATE rules SET active=? WHERE id=?", (1 if op == 'rule_on' else 0, r['id']))
        log(con, by, '%s rule #%d: %s' % ('Turned back on' if op == 'rule_on' else 'Turned off', r['id'], r['text']),
            'rule', str(r['id']))
        return 'Done.'
    if op == 'note_retry':
        n = con.execute("SELECT * FROM notes WHERE id=?", (num('id'),)).fetchone()
        if not n:
            raise KeyError('no such note')
        con.execute("UPDATE notes SET status='pending', rule_id=NULL WHERE id=?", (n['id'],))
        log(con, by, 'Sent note #%d back to the learning loop: "%s"' % (n['id'], n['text']), 'note', str(n['id']))
        return 'Sent back. The learn job looks again within about 20 minutes.'
    if op == 'suggest':  # Paperboy: a suggestion only appears here; nothing changes until he accepts it
        text = str(f.get('text') or '').strip()[:300]
        if not text:
            raise ValueError('a suggestion needs text')
        action = f.get('action') or None
        if action and (not isinstance(action, dict) or action.get('op') not in SUGGESTION_OPS):
            raise ValueError('a suggestion action must be one of: %s' % ', '.join(SUGGESTION_OPS))
        key = '%s:%s' % (by.lower(), hashlib.sha1(text.lower().encode()).hexdigest()[:12])
        con.execute("INSERT OR IGNORE INTO suggestions(key, text, why, action, by, created) VALUES(?,?,?,?,?,?)",
                    (key, text, str(f.get('why') or '')[:500], json.dumps(action) if action else None, by, time.time()))
        return 'Suggestion saved on the admin page.'
    if op in ('accept', 'dismiss'):
        s = con.execute("SELECT * FROM suggestions WHERE id=? AND status='open'", (num('id'),)).fetchone()
        if not s:
            raise KeyError('no open suggestion with that number')
        done = ''
        if op == 'accept' and s['action']:
            action = f['instead'] if isinstance(f.get('instead'), dict) else json.loads(s['action'])
            if action.get('op') not in SUGGESTION_OPS:
                raise ValueError('that suggestion has no action this page can run')
            done = admin_act(con, action, by)
        con.execute("UPDATE suggestions SET status=?, decided=? WHERE id=?",
                    ('accepted' if op == 'accept' else 'dismissed', time.time(), s['id']))
        log(con, by, '%s suggestion #%d: %s%s' % ('Accepted' if op == 'accept' else 'Dismissed', s['id'], s['text'],
                                                  ' (%s)' % str(f['how'])[:200] if f.get('how') else ''), 'suggestion', str(s['id']))
        return done or ('Accepted.' if op == 'accept' else 'Dismissed. It will not come back.')
    if op == 'paper_run':  # today-paper.py after it prints: pages and what the paper carried
        day = str(f['date'])
        date.fromisoformat(day)
        counts = {str(k)[:30]: int(v) for k, v in (f.get('counts') or {}).items()}
        con.execute("INSERT OR REPLACE INTO paper_runs(date, ts, pages, scale, printed, counts, source, settings_from) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (day, time.time(), int(f.get('pages') or 0), float(f.get('scale') or 1), 1 if f.get('printed') else 0,
                     json.dumps(counts), str(f.get('source') or '')[:40], str(f.get('settings_from') or '')[:20] or None))
        return 'Recorded.'
    if op == 'interests_set':  # the two boxes at the top of the page
        lines = [x for x in (set_interest_list(con, 1, f.get('more', ''), by), set_interest_list(con, -1, f.get('less', ''), by)) if x]
        return ('Saved. ' + '; '.join(lines) + '. The site and the next paper use it now; the reporter looks into '
                'your "more of" list tomorrow morning.') if lines else 'Nothing changed.'
    if op == 'interest_add':  # Paperboy (owner Paperboy), or his own word passed on by Paperboy in chat (owner you)
        way = -1 if str(f.get('way')) in ('-1', 'less') else 1
        if f.get('owner') == 'you':
            have = [i['phrase'] for i in interest_rows(con) if i['owner'] == 'you' and i['way'] == way]
            line = set_interest_list(con, way, have + phrase_list(f.get('phrase')), by)
            return ('Saved. ' + line) if line else 'It is already on the list.'
        return add_paperboy_interest(con, f.get('phrase'), way, str(f.get('why') or ''), by, f.get('until'))
    if op == 'interest_off':
        i = con.execute("SELECT * FROM interests WHERE id=?", (num('id'),)).fetchone()
        if not i:
            raise KeyError('no such interest')
        mine = not by.startswith('Paperboy') or bool(f.get('refuse'))  # he removed one of Paperboy's: it never comes back
        con.execute("UPDATE interests SET active=0, refused=? WHERE id=?", (1 if mine and i['owner'] == 'Paperboy' else i['refused'], i['id']))
        log(con, by, 'Removed "%s" (%s, %s)' % (i['phrase'], 'more' if i['way'] > 0 else 'less',
                                               'your list' if i['owner'] == 'you' else "Paperboy's list"), 'interest', str(i['id']))
        return ('Removed. Paperboy will not add "%s" again.' % i['phrase']) if mine and i['owner'] == 'Paperboy' else 'Removed.'
    if op == 'profile_add':  # his own line (the admin page, or passed on by Paperboy in chat)
        text = str(f.get('text') or '').strip()[:300]
        if not text:
            raise ValueError('write what kind of story it is first')
        now = time.time()
        cur = con.execute("INSERT INTO profile(text, not_this, queries, evidence, way, owner, strength, counts, created, "
                          "updated, origin) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (text, str(f.get('not_this') or '').strip()[:300], json.dumps(query_list(f.get('queries'))),
                           '[]', -1 if str(f.get('way')) in ('-1', 'less') else 1, 'you', None, '{}', now, now, by))
        log(con, by, 'Added to the reader profile: %s' % text, 'profile', str(cur.lastrowid))
        return 'Added. The next morning build ranks with it, and the reporter searches it.'
    if op == 'profile_edit':  # an edit makes the line his, so Paperboy can no longer change it
        p = con.execute("SELECT * FROM profile WHERE id=?", (num('id'),)).fetchone()
        if not p:
            raise KeyError('no such profile line')
        if by.startswith('Paperboy') and p['owner'] == 'you':
            raise ValueError('that line is his; Paperboy can only point out a conflict')
        text = str(f.get('text') or p['text']).strip()[:300]
        not_this = str(f['not_this']).strip()[:300] if 'not_this' in f else p['not_this']
        queries = json.dumps(query_list(f['queries'])) if 'queries' in f else p['queries']
        way = (-1 if str(f.get('way')) in ('-1', 'less') else 1) if 'way' in f else p['way']
        owner = p['owner'] if by.startswith('Paperboy') else 'you'
        con.execute("UPDATE profile SET text=?, not_this=?, queries=?, way=?, owner=?, conflict=NULL, updated=? WHERE id=?",
                    (text, not_this, queries, way, owner, time.time(), p['id']))
        log(con, by, 'Edited reader profile line #%d: %s' % (p['id'], text), 'profile', str(p['id']),
            {'text': p['text'], 'not_this': p['not_this']}, {'text': text, 'not_this': not_this})
        return 'Saved. This line is yours now: Paperboy will not change it.' if owner == 'you' else 'Saved.'
    if op in ('profile_off', 'profile_on'):
        p = con.execute("SELECT * FROM profile WHERE id=?", (num('id'),)).fetchone()
        if not p:
            raise KeyError('no such profile line')
        mine = not by.startswith('Paperboy')
        if op == 'profile_off' and by.startswith('Paperboy') and p['owner'] == 'you':
            raise ValueError('that line is his; only he can remove it')
        con.execute("UPDATE profile SET active=?, refused=?, updated=? WHERE id=?",
                    (1 if op == 'profile_on' else 0,
                     0 if op == 'profile_on' else (1 if mine and p['owner'] == 'Paperboy' else p['refused']),
                     time.time(), p['id']))
        log(con, by, '%s reader profile line #%d: %s' % ('Turned back on' if op == 'profile_on' else 'Removed', p['id'],
                                                         p['text']), 'profile', str(p['id']))
        if op == 'profile_off' and mine and p['owner'] == 'Paperboy':
            return 'Removed. Paperboy will not add it again.'
        return 'Done.'
    if op == 'profile_put':  # Paperboy's nightly draft (taste.py), lines as JSON
        done = profile_put(con, f.get('lines') or [], by)
        return '; '.join(done) or 'Nothing changed.'
    if op == 'editor_run':  # Paperboy's nightly report: one plain line per thing it did
        lines = [str(x)[:300] for x in (f.get('lines') or [])][:40]
        con.execute("INSERT INTO editor_runs(ts, by, lines) VALUES(?,?,?)", (time.time(), by, json.dumps(lines)))
        con.execute("DELETE FROM editor_runs WHERE id NOT IN (SELECT id FROM editor_runs ORDER BY id DESC LIMIT 60)")
        return 'Recorded.'
    if op == 'scorecard':  # paper_score.py, nightly: how well the ranking put his stories on top
        lines = [str(x)[:300] for x in (f.get('lines') or [])][:12]
        con.execute("INSERT INTO scorecards(ts, by, lines, numbers) VALUES(?,?,?,?)",
                    (time.time(), by, json.dumps(lines), json.dumps(f.get('numbers') or {})[:20000]))
        con.execute("DELETE FROM scorecards WHERE id NOT IN (SELECT id FROM scorecards ORDER BY id DESC LIMIT 120)")
        return 'Recorded.'
    raise KeyError('unknown op %r' % op)


def form_settings(con, f):
    """The printed-paper and front-page forms post every field; turn them back into setting values."""
    cur = get_settings(con)
    vals = {}
    for k in ('max_pages', 'repeat_days', 'more_headlines', 'comics', 'top_per_topic', 'shown_per_topic', 'shown_min_score',
              'reporter_max', 'local_weight'):
        if k in f:
            vals[k] = f[k]
    for k in ('color', 'apple_news'):
        if k in f:
            vals[k] = f[k]
    for k in ('movie_details', 'engine', 'model'):
        if k in f:
            vals[k] = f[k]
    if f.get('form') == 'paper':  # checkboxes only send the ticked ones
        vals['skip_sections'] = [s for s in SECTIONS if f.get('skip_' + s)]
        desks = dict(cur['desks'])
        for k, v in f.items():
            m = re.fullmatch(r'deskmax_(\d+)', k)
            if m and f.get('deskname_' + m.group(1)):
                desks[f['deskname_' + m.group(1)]] = {'max': v, 'top': bool(f.get('desktop_' + m.group(1)))}
        vals['desks'] = desks
    return vals


# ------------------------------------------------------------------ suggestions the site works out by itself
def auto_suggest(con):
    """Look at the last 30 days of feedback and leave suggestions on the admin page. Each one has a fixed key, so a
    dismissed suggestion never comes back and an accepted one is not offered twice.
    It never suggests hiding anything (his call, 2026-12-20): "Less like this" is about that one story, and a block
    without a reason hides only that story. A block WITH a reason becomes a hide rule through the learning loop."""
    since = time.time() - 30 * 86400
    month = date.today().strftime('%Y-%m')
    downs = [dict(r) for r in con.execute("SELECT topic FROM votes WHERE value<0 AND ts>?", (since,))]
    downs += [dict(r) for r in con.execute("SELECT topic FROM blocks WHERE ts>?", (since,))]
    ups = [dict(r) for r in con.execute("SELECT topic FROM votes WHERE value>0 AND ts>?", (since,))]
    out = []
    weights = get_settings(con)['topic_weights']
    net = Counter()
    for u in ups:
        net[u['topic']] += 1
    for d in downs:
        net[d['topic']] -= 1
    for topic, n in net.items():
        if topic not in NEWS_TOPICS:
            continue
        w = weights.get(topic, 0)
        if n >= 4 and w < 3:
            out.append(('weight:%s:up:%s' % (topic, month), 'Give %s a little more weight (%+d)?' % (topic, w + 1),
                        'Your votes on %s stories this month add up to %+d.' % (topic, n), {'op': 'weight', 'topic': topic, 'value': w + 1}))
        if n <= -4 and w > -3:
            out.append(('weight:%s:down:%s' % (topic, month), 'Give %s a little less weight (%+d)?' % (topic, w - 1),
                        'Your votes on %s stories this month add up to %+d.' % (topic, n), {'op': 'weight', 'topic': topic, 'value': w - 1}))
    for n in con.execute("SELECT * FROM notes WHERE status='ignored' AND ts>?", (since,)):
        out.append(('note:%d' % n['id'], 'Keep your note "%s" as long-term guidance?' % n['text'][:120],
                    'The learning loop did not turn it into a rule, so nothing uses it yet.',
                    {'op': 'guide_add', 'text': n['text'][:300], 'priority': 'normal'}))
    soon = (date.today() - timedelta(days=14)).isoformat()
    for g in guidance_rows(con, active_only=False):
        if g['active'] and g['expired'] and g['until'] >= soon:
            out.append(('renew:%d:%s' % (g['id'], g['until']), 'Keep "%s" for another 30 days?' % g['text'][:120],
                        'This guidance ended on %s.' % short_day(g['until']), {'op': 'guide_renew', 'id': g['id']}))
    for key, text, why, action in out:
        con.execute("INSERT OR IGNORE INTO suggestions(key, text, why, action, by, created) VALUES(?,?,?,?,?,?)",
                    (key, text, why, json.dumps(action), 'the site', time.time()))


def open_suggestions(con):
    return [dict(r, action=json.loads(r['action']) if r['action'] else None)
            for r in con.execute("SELECT * FROM suggestions WHERE status='open' ORDER BY id")]


# ------------------------------------------------------------------ metrics
def metrics(con, days=14):
    """Plain numbers for the admin page and Paperboy (`paperboy.py metrics`)."""
    cfg = get_settings(con)
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    since = datetime.fromisoformat(start).timestamp()
    runs = {r['date']: dict(r, counts=json.loads(r['counts'] or '{}')) for r in con.execute("SELECT * FROM paper_runs WHERE date>=?", (start,))}
    per_day, top_topics, src = [], Counter(), {}
    for d in [d for d in editions() if d >= start]:
        try:
            v = view(d, con, cfg)
        except Exception:
            continue
        ed = v['edition']
        news = [s for s in ed['stories'] if s.get('topic') not in NOT_NEWS and s.get('local') != 'desk']
        top_topics.update(s.get('topic') for s in v['top'])
        for s in news:
            if s.get('dup_of'):
                continue
            x = src.setdefault(s['source'], {'stories': 0, 'score': 0, 'top': 0, 'up': 0, 'down': 0, 'blocked': 0})
            x['stories'] += 1
            x['score'] += s.get('model_score', s.get('score', 5))
        for s in v['top']:
            if s['source'] in src:
                src[s['source']]['top'] += 1
        run = runs.get(d)
        per_day.append({'date': d, 'stories': len(news), 'sources': len({s['source'] for s in news}),
                        'model_ok': ed.get('model_ok', True), 'built_at': ed.get('built_at', ''), 'build_secs': ed.get('build_secs'),
                        'dupes': sum(1 for s in news if s.get('dup_of')), 'repeats': sum(1 for s in news if s.get('ran')),
                        'hidden': len(v['hidden']), 'blocked': len(v['blocked']),
                        'desks': sorted(ed.get('desks') or []), 'comics': len(v['comics']) + (1 if v['calvin'] else 0),
                        'paper': run})
    q = lambda sql: con.execute(sql, (since,)).fetchall()
    for r in q("SELECT source, value FROM votes WHERE ts>?"):
        x = src.get(r['source'])
        if x:
            x['up' if r['value'] > 0 else 'down'] += 1
    for r in q("SELECT source FROM blocks WHERE ts>?"):
        if r['source'] in src:
            src[r['source']]['blocked'] += 1
    for x in src.values():
        x['avg_score'] = round(x.pop('score') / x['stories'], 1) if x['stories'] else 0
    comics = {}
    for r in q("SELECT source, value FROM votes WHERE topic='Comics' AND ts>?"):
        c = comics.setdefault(r['source'], {'up': 0, 'down': 0})
        c['up' if r['value'] > 0 else 'down'] += 1
    clicks = q("SELECT topic, source FROM clicks WHERE ts>?")
    notes = Counter(r['status'] for r in q("SELECT status FROM notes WHERE ts>?"))
    sugg = Counter(r['status'] for r in con.execute("SELECT status FROM suggestions"))
    return {'days': days, 'since': start, 'per_day': per_day,
            'votes_up': sum(1 for _ in q("SELECT 1 FROM votes WHERE value>0 AND ts>?")),
            'votes_down': sum(1 for _ in q("SELECT 1 FROM votes WHERE value<0 AND ts>?")),
            'blocks': len(q("SELECT 1 FROM blocks WHERE ts>?")),
            'notes': dict(notes), 'rules_active': len(active_rules(con)), 'guidance_active': len(profile_rows(con)),
            'suggestions': dict(sugg), 'top_topics': dict(top_topics.most_common()),
            'sources': dict(sorted(src.items(), key=lambda kv: -kv[1]['stories'])), 'comics': comics,
            'changes': len(q("SELECT 1 FROM changes WHERE ts>?")),
            'clicks': len(clicks), 'clicks_by_topic': dict(Counter(r['topic'] for r in clicks).most_common()),
            'clicks_by_source': dict(Counter(r['source'] for r in clicks).most_common(15))}


def settings_json(con):
    """GET /api/settings: everything the Mac scripts and Paperboy read."""
    auto_suggest(con)
    cfg = get_settings(con)
    return {'settings': cfg, 'defaults': DEFAULTS, 'limits': LIMITS, 'choices': CHOICES, 'sections': SECTIONS,
            'news_topics': NEWS_TOPICS, 'say': SAY, 'taste': taste_text(con),
            'guidance': guidance_rows(con, active_only=False), 'rules': active_rules(con),
            'profile': profile_rows(con, active_only=False),
            'suggestions': open_suggestions(con), 'interests': interest_rows(con, active_only=False),
            'editor_run': last_editor_run(con),
            'scorecard': next((dict(r, lines=json.loads(r['lines']), numbers=json.loads(r['numbers']))
                               for r in con.execute("SELECT * FROM scorecards ORDER BY id DESC LIMIT 1")), None),
            'changes': [dict(r) for r in con.execute("SELECT id, ts, by, what, kind, undone FROM changes ORDER BY id DESC LIMIT 30")]}


# ------------------------------------------------------------------ the admin page
def opt(value, label, cur):
    return '<option value="%s"%s>%s</option>' % (esc(str(value)), ' selected' if str(value) == str(cur) else '', esc(label))


def admin_form(op, inner, button, cls='', anchor=''):
    return ('<form method="post" action="/admin/act"><input type="hidden" name="op" value="%s">%s%s'
            '<div class="row"><button%s>%s</button></div></form>') % (
        op, '<input type="hidden" name="back" value="%s">' % anchor if anchor else '', inner,
        ' class="%s"' % cls if cls else '', esc(button))


def small_form(op, hidden, button, anchor, cls=''):
    fields = ''.join('<input type="hidden" name="%s" value="%s">' % (k, esc(str(v))) for k, v in hidden.items())
    return ('<form method="post" action="/admin/act"><input type="hidden" name="op" value="%s">'
            '<input type="hidden" name="back" value="%s">%s<button%s>%s</button></form>') % (
        op, anchor, fields, ' class="%s"' % cls if cls else '', esc(button))


def num_field(key, cur):
    lo, hi = LIMITS[key]
    return ('<div class="field"><label for="f_%s">%s</label><div class="hint">From %d to %d. Default %d.</div>'
            '<input type="number" id="f_%s" name="%s" min="%d" max="%d" value="%d"></div>') % (
        key, esc(SAY[key]), lo, hi, DEFAULTS[key], key, key, lo, hi, cur[key])


def recent_sources(days=14):
    start = (date.today() - timedelta(days=days)).isoformat()
    out = set()
    for d in [d for d in editions() if d >= start]:
        try:
            out |= {s['source'] for s in load(d)['stories'] if s.get('topic') != 'Rochester'}
        except Exception:
            pass
    return sorted(out, key=str.lower)


def render_admin(con, done='', err=''):
    auto_suggest(con)
    cfg = get_settings(con)
    days = editions()
    today = date.today().isoformat()
    out = ['<header class="mast"><h1>Today</h1><div class="date">Admin</div>'
           '<p class="lede">The paper\'s settings in one place. Changes here apply to the site right away and to the '
           'next printed paper. Paperboy tunes the ranking by itself every night and when you ask it in chat. '
           'Everything it does is listed below, and you can undo or remove it.</p></header>']
    if done:
        out.append('<div class="notice">%s</div>' % esc(done))
    if err:
        out.append('<div class="notice">Not saved: %s</div>' % esc(err))
    out.append('<p class="hint">On this page, in order: what you want more and less of, right now, suggestions, long-term '
               'your reader profile, blocked, boosts and topic weights, the printed paper, the front page, metrics, your notes, the '
               'change log, and the links scripts use. <a href="/">Back to today\'s paper</a>.</p>')

    # 0. more of / less of
    ints = interest_rows(con)
    mine = lambda way: ', '.join(i['phrase'] for i in ints if i['owner'] == 'you' and i['way'] == way)
    out.append('<h2 id="want">What you want</h2>')
    out.append('<p class="hint">Type things, separated by commas. Stories that mention a "more of" thing move up and '
               'stories that mention a "less of" thing move down, on the site and the paper. Nothing is hidden. Every '
               'morning the reporter also searches the web for the last day\'s news on your "more of" list. At most '
               '%d of its stories make the top 5.</p>' % REPORTER_TOP)
    out.append('<div class="box">' + admin_form('interests_set',
               '<div class="field"><label for="i_more">More of</label>'
               '<textarea id="i_more" name="more" rows="3" maxlength="2000" placeholder="For example: Zelda, retro handhelds, '
               'Rochester history">%s</textarea></div>'
               '<div class="field"><label for="i_less">Less of</label>'
               '<textarea id="i_less" name="less" rows="3" maxlength="2000" placeholder="For example: sports, crypto, '
               'celebrity gossip">%s</textarea></div>' % (esc(mine(1)), esc(mine(-1))), 'Save', anchor='want') + '</div>')

    # 1. right now
    out.append('<h2 id="now">Right now</h2>')
    lines = []
    if days:
        ed = load(days[-1])
        built = ed.get('built_at', '')
        lines.append('The newest edition is for %s%s. It was built at %s%s.' % (
            nice_day(days[-1]), '' if days[-1] == today else ' (today\'s is not in yet)',
            esc(datetime.fromisoformat(built).strftime('%-I:%M %p')) if built else 'an unknown time',
            '' if ed.get('model_ok', True) else ', but the ranking step failed, so stories are unranked'))
        lines.append('It has %d stories.' % len([s for s in ed['stories'] if s.get('topic') not in NOT_NEWS]))
        extra = Counter(s['extra'] for s in ed['stories'] if s.get('extra'))
        if extra:
            lines.append('Of those, %s.' % ' and '.join('%d came from %s' % (n, v) for v, n in sorted(extra.items())))
        frm = ed.get('settings_from')
        if frm and frm != 'site':
            lines.append('Warning: the morning build could not read this page, so it used %s.' % (
                'the copy it saved earlier' if frm == 'cache' else 'the default settings'))
        elif frm:
            lines.append('The morning build read its settings from this page.')
    else:
        lines.append('There are no editions yet.')
    run = con.execute("SELECT * FROM paper_runs WHERE date=?", (today,)).fetchone()
    pdf = EDITIONS / 'paper' / ('%s.pdf' % today)
    if run:
        lines.append('Today\'s paper printed at %s: %d pages%s.' % (
            datetime.fromtimestamp(run['ts']).strftime('%-I:%M %p'), run['pages'],
            '' if run['scale'] >= 1 else ', with the type shrunk to %d%%' % (run['scale'] * 100)))
        if run['settings_from'] and run['settings_from'] != 'site':
            lines.append('Warning: the printer could not read this page, so it used %s.' % (
                'the copy it saved earlier' if run['settings_from'] == 'cache' else 'the default settings'))
    else:
        lines.append('Today\'s paper has not reported in yet. It prints at 7:40 AM.')
    pend = con.execute("SELECT COUNT(*) FROM notes WHERE status='pending'").fetchone()[0]
    lines.append('%d of your notes are waiting to be learned.' % pend if pend else 'No notes are waiting to be learned.')
    out.extend('<p class="say">%s</p>' % esc(x) for x in lines)
    if pdf.is_file():
        out.append('<p class="say"><a href="/paper/%s.pdf">Open today\'s printed paper (PDF)</a></p>' % today)
    er = last_editor_run(con)
    if er:
        out.append('<h3 class="sub">What Paperboy did on its own, %s</h3>' % esc(when_ts(er['ts'])))
        out.extend('<p class="say">%s</p>' % esc(x) for x in er['lines'] or ['Nothing needed changing.'])
    else:
        out.append('<p class="say">Paperboy has not run on its own yet. It runs every night at 3:58 AM.</p>')
    sc = con.execute("SELECT * FROM scorecards ORDER BY id DESC LIMIT 1").fetchone()
    out.append('<h3 class="sub">How well the paper picks your stories%s</h3>' % (
        ', %s' % esc(when_ts(sc['ts'])) if sc else ''))
    out.extend('<p class="say">%s</p>' % esc(x) for x in (json.loads(sc['lines']) if sc else [
        'No scorecard yet. Paperboy works it out every night at 3:58 AM.']))

    # 2. suggestions
    sugg = open_suggestions(con)
    out.append('<h2 id="suggestions">Suggestions <span class="n">%d</span></h2>' % len(sugg))
    out.append('<p class="hint">Ideas the site works out from your votes and blocks. Paperboy acts on them every night. '
               'They only move stories up or down: hiding only happens when you block a story and say why, or block '
               'something below. A dismissed suggestion does not come back.</p>')
    if not sugg:
        out.append('<p class="notes">No suggestions right now.</p>')
    for s in sugg:
        out.append('<div class="rule"><div>%s</div><div class="from">%s · from %s</div><div class="acts">%s%s</div></div>' % (
            esc(s['text']), esc(s['why']), esc(s['by']),
            small_form('accept', {'id': s['id']}, 'Accept' if s['action'] else 'Mark done', 'suggestions', 'on'),
            small_form('dismiss', {'id': s['id']}, 'Dismiss', 'suggestions')))

    # 3. the reader profile (read-32): replaced the long-term guidance on 2026-12-23
    prof = profile_rows(con, active_only=False)
    live = [p for p in prof if p['live']]
    out.append('<h2 id="profile">Your reader profile <span class="n">%d</span></h2>' % len(live))
    out.append('<p class="hint">The kinds of stories you like, in plain words. The morning ranking reads every line '
               'and asks, for each story, which line it fits. The reporter searches each line\'s questions, and the '
               'Rochester bot reads the lines too. Your own lines (your old long-term guidance, and any line you add or '
               'edit) are yours: Paperboy cannot change or remove them, but it tells you when your votes disagree. '
               'Paperboy writes and updates its own lines every night from your votes and clicks. Remove one of its '
               'lines and it does not come back. A "less of" line only moves stories down. It never hides anything.</p>')

    def strength_say(p):
        c = p['counts'] or {}
        bits = []
        for k, one, many in (('likes', 'like', 'likes'), ('clicks', 'opened', 'opened'),
                             ('dislikes', '"less like this"', '"less like this"')):
            if c.get(k):
                bits.append('%d %s' % (c[k], one if c[k] == 1 else many))
        ev = 'Evidence: %s.' % ', '.join(bits) if bits else 'No votes or clicks on it yet.'
        if p['strength'] is not None:
            ev += ' Strength %d of 100.' % round(p['strength'] * 100)
        return ev

    for p in live:
        who = 'Your line' if p['owner'] == 'you' else "Paperboy's line"
        out.append('<div class="rule"><div><b>%s</b> %s</div>%s%s<div class="from">%s · %s%s</div>%s'
                   '<div class="acts"><details><summary>Edit</summary>%s</details>%s</div></div>' % (
            'Less of:' if p['way'] < 0 else 'You like:', esc(p['text']),
            '<div class="from">Not this: %s</div>' % esc(p['not_this']) if p['not_this'] else '',
            '<div class="from">The reporter searches: %s</div>' % esc('; '.join(p['queries'])) if p['queries'] else '',
            who, esc(strength_say(p)), ' · from %s' % esc(p['origin']) if p['origin'] else '',
            '<p class="say"><b>Paperboy noticed:</b> %s</p>' % esc(p['conflict']) if p['conflict'] else '',
            admin_form('profile_edit', '<input type="hidden" name="id" value="%d">'
                       '<label>What kind of story it is</label><input type="text" name="text" maxlength="300" value="%s">'
                       '<label style="margin-top:8px">Not this (optional)</label>'
                       '<input type="text" name="not_this" maxlength="300" value="%s">'
                       '<label style="margin-top:8px">What the reporter searches, separated by semicolons</label>'
                       '<input type="text" name="queries" maxlength="400" value="%s">'
                       '<label style="margin-top:8px">Which way</label><select name="way" class="short">%s%s</select>' % (
                           p['id'], esc(p['text']), esc(p['not_this'] or ''), esc('; '.join(p['queries'])),
                           opt('1', 'More of', str(p['way'])), opt('-1', 'Less of', str(p['way']))),
                       'Save', anchor='profile'),
            small_form('profile_off', {'id': p['id']}, 'Remove', 'profile')))
    if not live:
        out.append('<p class="notes">No lines yet. Paperboy drafts them every night at 3:58 AM.</p>')
    out.append('<div class="box">' + admin_form('profile_add',
               '<div class="field"><label for="p_text">Add a line: a kind of story</label>'
               '<input type="text" id="p_text" name="text" maxlength="300" placeholder="For example: Xenoblade X news, '
               'because I am playing it"></div>'
               '<div class="field"><label for="p_not">Not this (optional)</label>'
               '<input type="text" id="p_not" name="not_this" maxlength="300" placeholder="For example: other Xenoblade games"></div>'
               '<label for="p_way">Which way</label><select id="p_way" name="way" class="short">%s%s</select>' % (
                   opt('1', 'More of', '1'), opt('-1', 'Less of', '1')), 'Add line', anchor='profile') + '</div>')
    off = [p for p in prof if not p['live']]
    if off:
        out.append('<details><summary>Removed or ended: %d</summary>%s</details>' % (len(off), ''.join(
            '<div class="rule"><div>%s</div><div class="from">%s%s</div><div class="acts">%s</div></div>' % (
                esc(p['text']), 'Your line' if p['owner'] == 'you' else "Paperboy's line",
                ', removed by you' if p['refused'] else '',
                small_form('profile_on', {'id': p['id']}, 'Turn back on', 'profile')) for p in off[-30:])))

    # 4. blocked
    all_rules = [rule_dict(r) for r in con.execute("SELECT * FROM rules ORDER BY id")]
    act_on = {r['id'] for r in active_rules(con)}
    hides = [r for r in all_rules if r['kind'] == 'hide' and r['id'] in act_on]
    out.append('<h2 id="blocked">Blocked <span class="n">%d</span></h2>' % len(hides))
    out.append('<p class="hint">Stories that match a block never show on the site or the paper. A block matches whole '
               'words in the headline or summary, a whole source, or a whole topic.</p>')
    sources = recent_sources()

    def rule_row(r):
        fields = ('<input type="hidden" name="id" value="%d"><label>Rule text</label>'
                  '<input type="text" name="text" maxlength="200" value="%s">'
                  '<label style="margin-top:8px">Words or names, separated by commas</label>'
                  '<input type="text" name="keywords" value="%s">'
                  '<label style="margin-top:8px">Sources, separated by commas</label><input type="text" name="sources" value="%s">'
                  '<label style="margin-top:8px">Topics, separated by commas</label><input type="text" name="topics" value="%s">') % (
            r['id'], esc(r['text']), esc(', '.join(r['keywords'])), esc(', '.join(r['sources'])), esc(', '.join(r['topics'])))
        if r['kind'] == 'boost':
            fields += '<label style="margin-top:8px">Points added</label><select name="amount" class="short">%s</select>' % ''.join(
                opt(n, '+%d' % n, r['amount'] or 3) for n in range(1, 6))
        match = ', '.join(['words: ' + ', '.join(r['keywords'])] * bool(r['keywords']) + ['sources: ' + ', '.join(r['sources'])] * bool(r['sources'])
                          + ['topics: ' + ', '.join(r['topics'])] * bool(r['topics']))
        if not match:
            match = 'No words, sources or topics yet, so this rule only guides the morning ranking. Press Edit and add words to make it move stories'
        elif r['kind'] in ('more', 'less'):
            match += ' (%s2)' % ('+' if r['kind'] == 'more' else '-')
        return ('<div class="rule"><div>%s <span class="tag">#%d</span></div><div class="from">%s%s</div><div class="acts">'
                '<details><summary>Edit</summary>%s</details>%s</div></div>') % (
            esc(r['text']), r['id'], esc(match + ' · ' if match else ''), esc(r['origin']),
            admin_form('rule_edit', fields, 'Save', anchor='blocked' if r['kind'] == 'hide' else 'boosts'),
            small_form('rule_off', {'id': r['id']}, 'Remove', 'blocked' if r['kind'] == 'hide' else 'boosts'))
    out.extend(rule_row(r) for r in hides)
    if not hides:
        out.append('<p class="notes">Nothing is blocked.</p>')
    out.append('<div class="box">' + admin_form('block_add',
               '<p class="say"><b>Block something new.</b> Fill in one of the three.</p>'
               '<div class="field"><label for="b_w">Words or names, separated by commas</label>'
               '<input type="text" id="b_w" name="words" placeholder="For example: Sonic the Hedgehog, Sonic"></div>'
               '<div class="field"><label for="b_s">Or a whole source</label><select id="b_s" name="source"><option value="">(none)</option>%s</select></div>'
               '<div class="field"><label for="b_t">Or a whole topic</label><select id="b_t" name="topic"><option value="">(none)</option>%s</select></div>'
               % (''.join(opt(s, s, '') for s in sources), ''.join(opt(t, t, '') for t in NEWS_TOPICS)),
               'Block', 'go', anchor='blocked') + '</div>')
    offr = [r for r in all_rules if r['id'] not in act_on]
    if offr:
        out.append('<details><summary>Removed rules: %d</summary>%s</details>' % (len(offr), ''.join(
            '<div class="rule"><div>%s <span class="tag">#%d</span></div><div class="acts">%s</div></div>' % (
                esc(r['text']), r['id'], small_form('rule_on', {'id': r['id']}, 'Turn back on', 'blocked')) for r in offr[-30:])))

    # 5. boosts and topic weights
    boosts = [r for r in all_rules if r['kind'] in ('boost', 'more', 'less') and r['id'] in act_on]
    out.append('<h2 id="boosts">Boosts and topic weights</h2>')
    out.append('<p class="hint">A topic weight adds to (or takes from) the score of every story in that topic. A boost '
               'adds points to stories that mention a word or name. Both change the top 5 right away. Scores run from 1 to 10, '
               'so +3 is a big push.</p>')
    w = cfg['topic_weights']
    out.append('<div class="box">' + admin_form('weight', ''.join(
        '<div class="field"><label for="w_%d">%s</label><select id="w_%d" name="w_%s" class="short">%s</select></div>' % (
            i, esc(t), i, esc(t), ''.join(opt(n, '%+d (%s)' % (n, WEIGHT_SAY[n]) if n else '0 (normal)', w.get(t, 0)) for n in range(-3, 4)))
        for i, t in enumerate(NEWS_TOPICS)), 'Save topic weights', anchor='boosts') + '</div>')
    out.append('<h3 class="sub">Boosts and "more" or "fewer" rules <span class="n">%d</span></h3>' % len(boosts))
    out.append('<p class="hint">Boosts add points. "More" and "fewer" rules add or take 2 points from stories that match '
               'their words, and the morning ranking reads them too.</p>')
    out.extend(rule_row(r) for r in boosts)
    out.append('<div class="box">' + admin_form('boost_add',
               '<div class="field"><label for="x_w">Boost stories that mention (words or names, separated by commas)</label>'
               '<input type="text" id="x_w" name="words" placeholder="For example: Xenoblade, Monolith Soft"></div>'
               '<label for="x_a">Points added</label><select id="x_a" name="amount" class="short">%s</select>'
               % ''.join(opt(n, '+%d' % n, 3) for n in range(1, 6)), 'Add boost', anchor='boosts') + '</div>')

    # 6. printed paper
    out.append('<h2 id="paper">The printed paper</h2>')
    out.append('<p class="hint">These apply to the next 7:40 AM paper. The site keeps every section either way.</p>')
    desk_names = sorted(set(cfg['desks']) | {n for d in days[-14:] for n in (load(d).get('desks') or [])})
    deskf = ''.join(('<div class="field"><input type="hidden" name="deskname_%d" value="%s"><label for="dm_%d">%s: items on paper</label>'
                     '<input type="number" id="dm_%d" name="deskmax_%d" min="0" max="20" value="%d">'
                     '<label class="check"><input type="checkbox" name="desktop_%d"%s> May reach the top 5</label></div>') % (
        i, esc(n), i, esc(n), i, i, cfg['desks'].get(n, {}).get('max', 5), i, ' checked' if cfg['desks'].get(n, {}).get('top') else '')
        for i, n in enumerate(desk_names))
    out.append('<div class="box">' + admin_form('set', '<input type="hidden" name="form" value="paper">' +
        num_field('max_pages', cfg) + num_field('more_headlines', cfg) + num_field('comics', cfg) + num_field('repeat_days', cfg) +
        '<div class="field"><label for="f_color">%s</label><select id="f_color" name="color" class="short">%s%s</select></div>' % (
            SAY['color'], opt('yes', 'Yes', 'yes' if cfg['color'] else 'no'), opt('no', 'No, black and white', 'yes' if cfg['color'] else 'no')) +
        '<div class="field"><label for="f_md">%s</label><select id="f_md" name="movie_details">%s</select></div>' % (
            SAY['movie_details'], ''.join(opt(k, MOVIE_SAY[k], cfg['movie_details']) for k in CHOICES['movie_details'])) +
        '<div class="field"><label>Leave these sections off the paper</label>%s</div>' % ''.join(
            '<label class="check"><input type="checkbox" name="skip_%s"%s> %s</label>' % (
                s, ' checked' if s in cfg['skip_sections'] else '', esc(SECTION_NAMES[s])) for s in SECTIONS) +
        ('<p class="say"><b>Reporter desks</b></p>' + deskf if deskf else
         '<p class="hint">No reporter desk has sent anything in yet. Desk settings show up here once one does.</p>'),
        'Save paper settings', anchor='paper') + '</div>')

    # 7. front page
    out.append('<h2 id="front">The front page</h2>')
    out.append('<p class="hint">How the site picks and folds stories, and where extra stories come from. The top 5 also '
               'prints on the paper.</p>')
    out.append('<div class="box">' + admin_form('set', '<input type="hidden" name="form" value="front">' +
        num_field('top_per_topic', cfg) + num_field('shown_per_topic', cfg) + num_field('shown_min_score', cfg) +
        num_field('reporter_max', cfg) + num_field('local_weight', cfg) +
        '<div class="field"><label for="f_an">%s</label><select id="f_an" name="apple_news" class="short">%s%s</select></div>' % (
            SAY['apple_news'], opt('yes', 'Yes', 'yes' if cfg['apple_news'] else 'no'), opt('no', 'No', 'yes' if cfg['apple_news'] else 'no')) +
        '<div class="field"><label for="f_en">%s</label><select id="f_en" name="engine">%s</select></div>' % (
            SAY['engine'], ''.join(opt(k, ENGINE_SAY[k], cfg['engine']) for k in CHOICES['engine'])) +
        '<div class="field"><label for="f_mo">%s</label><select id="f_mo" name="model">%s</select></div>' % (
            SAY['model'], ''.join(opt(k, MODEL_SAY[k], cfg['model']) for k in CHOICES['model'])),
        'Save front page settings', anchor='front') + '</div>')

    # 8. metrics
    m = metrics(con)
    out.append('<h2 id="metrics">Metrics <span class="n">last %d days</span></h2>' % m['days'])
    notes = m['notes']
    out.append('<p class="say">You voted %d times: %d "more like this" and %d "less like this". You blocked %d stories. '
               'You wrote %d notes: %d became rules, %d were not used and %d are waiting.</p>' % (
                   m['votes_up'] + m['votes_down'], m['votes_up'], m['votes_down'], m['blocks'], sum(notes.values()),
                   notes.get('learned', 0), notes.get('ignored', 0), notes.get('pending', 0)))
    out.append('<p class="say">%d rules and %d reader profile lines are in use. %d settings changes were made. '
               'Suggestions so far: %d accepted, %d dismissed, %d open.</p>' % (
                   m['rules_active'], m['guidance_active'], m['changes'], m['suggestions'].get('accepted', 0),
                   m['suggestions'].get('dismissed', 0), m['suggestions'].get('open', 0)))
    if m['top_topics']:
        out.append('<p class="say">Top 5 stories by topic: %s.</p>' % esc(', '.join('%s %d' % kv for kv in m['top_topics'].items())))
    out.append('<p class="say">You opened %d stories%s.</p>' % (m['clicks'], ': ' + esc(', '.join(
        '%s %d' % kv for kv in m['clicks_by_topic'].items())) if m['clicks'] else ''))
    out.append('<h3 class="sub">Day by day</h3>')
    for d in reversed(m['per_day']):
        p = d['paper']
        bits = ['%d stories from %d sources' % (d['stories'], d['sources']),
                'ranked' if d['model_ok'] else 'NOT ranked (model failed)']
        if d['built_at']:
            bits.append('built %s' % datetime.fromisoformat(d['built_at']).strftime('%-I:%M %p') +
                        (' in %d s' % d['build_secs'] if d.get('build_secs') else ''))
        bits.append('%d duplicates merged, %d repeats held back, %d hidden by rules, %d blocked' % (
            d['dupes'], d['repeats'], d['hidden'], d['blocked']))
        if p:
            bits.append('paper %d pages%s' % (p['pages'], '' if p['printed'] else ' (not printed)'))
        if d['desks']:
            bits.append('desks: ' + ', '.join(d['desks']))
        out.append('<div class="stat"><b>%s:</b> %s.</div>' % (esc(short_day(d['date'])), esc('; '.join(bits))))
    out.append('<details><summary>By source</summary>%s</details>' % ''.join(
        '<div class="stat"><b>%s:</b> %d stories, average score %.1f, %d in the top 5, %d more, %d less, %d blocked.</div>' % (
            esc(n), x['stories'], x['avg_score'], x['top'], x['up'], x['down'], x['blocked']) for n, x in m['sources'].items()))
    if m['comics']:
        out.append('<details><summary>Comics votes</summary>%s</details>' % ''.join(
            '<div class="stat"><b>%s:</b> %d more, %d less.</div>' % (esc(n), c['up'], c['down']) for n, c in sorted(m['comics'].items())))

    # 9. notes
    nl = con.execute("SELECT n.*, r.text AS rule_text FROM notes n LEFT JOIN rules r ON r.id=n.rule_id ORDER BY n.id DESC LIMIT 40").fetchall()
    out.append('<h2 id="notes">Your notes <span class="n">%d</span></h2>' % len(nl))
    out.append('<p class="hint">Everything you typed into a block reason or the note box, and what became of it.</p>')
    for n in nl:
        fate = {'pending': 'Waiting to be learned.', 'learned': 'Became the rule: %s' % (n['rule_text'] or 'a rule'),
                'ignored': 'Not used: the learning loop did not see a preference in it.'}.get(n['status'], n['status'])
        out.append('<div class="rule"><div>"%s"</div><div class="from">%s · %s%s</div>%s</div>' % (
            esc(n['text']), esc(when_ts(n['ts'])), esc(fate), esc(' · about: ' + n['headline']) if n['headline'] else '',
            '<div class="acts">%s</div>' % small_form('note_retry', {'id': n['id']}, 'Try again', 'notes') if n['status'] == 'ignored' else ''))

    # 10. change log
    ch = con.execute("SELECT * FROM changes ORDER BY id DESC LIMIT 80").fetchall()
    out.append('<h2 id="log">Change log</h2>')
    out.append('<p class="hint">Every change to settings, guidance, rules and suggestions, newest first, and who made it: '
               'you on this page, Paperboy (in chat or on its own at night), or the learn job. Settings changes can be '
               'undone. Paperboy\'s interests are removed in "What you want" at the top.</p>')
    if not ch:
        out.append('<p class="notes">No changes yet.</p>')
    rows = []
    for c in ch:
        undo = (small_form('undo', {'id': c['id']}, 'Undo', 'log') if c['kind'] == 'setting' and not c['undone'] else
                '<span class="tag">undone</span>' if c['undone'] else '')
        rows.append('<div class="rule"><div>%s</div><div class="from">#%d · %s · %s</div>%s</div>' % (
            esc(c['what']), c['id'], esc(when_ts(c['ts'])), esc(c['by']), '<div class="acts">%s</div>' % undo if undo else ''))
    out.extend(rows[:10])
    if rows[10:]:
        out.append('<details><summary>%d older changes</summary>%s</details>' % (len(rows) - 10, ''.join(rows[10:])))

    # 11. for scripts
    out.append('<h2 id="api">For Paperboy and scripts</h2>')
    out.append('<p class="hint">The same settings as JSON. The morning build and the printer read '
               '<a href="/api/settings">/api/settings</a> (and keep a copy for when this site is down). '
               '<a href="/api/metrics">/api/metrics</a> has the numbers above. '
               '<a href="/api/feedback">/api/feedback</a> has your votes and rules. '
               'Writes go to POST /api/admin with the bearer token. Paperboy tunes the ranking on its own; it still asks '
               'you in chat before it blocks anything or changes how the paper prints.</p>')
    out.append('<nav class="days"><a href="/">Today\'s paper</a><a href="/archive">Archive</a></nav>')
    return page('Today · Admin', ''.join(out))


# ------------------------------------------------------------------ http
class H(BaseHTTPRequestHandler):
    server_version = 'today/3'

    def send(self, code, body, ctype='text/html; charset=utf-8', location=None):
        data = body.encode()
        self.send_response(code)
        if location:
            self.send_header('Location', location)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        self.end_headers()
        self.wfile.write(data)

    def send_bytes(self, data, ctype, cache='public, max-age=86400'):
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):  # uptime monitors probe with HEAD
        path = urlparse(self.path).path
        m = re.fullmatch(r'/paper/(\d{4}-\d\d-\d\d)\.pdf', path)
        if m:
            ok = (EDITIONS / 'paper' / ('%s.pdf' % m.group(1))).is_file()
        else:
            m = re.fullmatch(r'/d/(\d{4}-\d\d-\d\d)', path)
            ok = path in ('/', '/healthz', '/archive', '/admin') or bool(m and m.group(1) in editions())
        self.send_response(200 if ok else 404)
        self.send_header('Content-Type', 'application/pdf' if m and ok and path.endswith('.pdf') else 'text/html; charset=utf-8')
        self.end_headers()

    def body(self):
        n = min(int(self.headers.get('Content-Length') or 0), 64 * 1024)
        return self.rfile.read(n).decode('utf-8', 'replace')

    def same_origin(self):
        """Browsers send Origin on every form POST; refuse anything not from this site."""
        o = self.headers.get('Origin')
        if o:
            return o == ORIGIN
        ref = self.headers.get('Referer', '')
        return ref.startswith(ORIGIN + '/')

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        days = editions()
        try:
            if path == '/healthz':
                latest = days[-1] if days else None
                n = len(load(latest)['stories']) if latest else 0
                with opendb() as con:
                    pend = con.execute("SELECT COUNT(*) FROM notes WHERE status='pending'").fetchone()[0]
                return self.send(200, json.dumps({'ok': True, 'latest': latest, 'stories': n,
                                                  'today': date.today().isoformat(), 'pending_notes': pend}),
                                 'application/json')
            if path == '/api/feedback':
                with opendb() as con:
                    return self.send(200, json.dumps(feedback_json(con)), 'application/json')
            if path == '/api/settings':
                with opendb() as con:
                    return self.send(200, json.dumps(settings_json(con)), 'application/json')
            if path == '/api/metrics':
                q = parse_qs(u.query)
                with opendb() as con:
                    return self.send(200, json.dumps(metrics(con, max(1, min(int(q.get('days', ['14'])[0]), 90)))), 'application/json')
            m = re.fullmatch(r'/api/edition/(\d{4}-\d\d-\d\d)', path)
            if m and m.group(1) in days:
                with opendb() as con:
                    v = view(m.group(1), con)
                return self.send(200, json.dumps({'date': v['date'], 'top': v['top'], 'live': v['live'],
                                                  'rochester': v['rochester'], 'hood': v['hood'], 'comics': v['comics'],
                                                  'calvin': v['calvin'], 'movies': v['movies'], 'nature': v['nature'],
                                                  'recipes': v['recipes'],
                                                  'blocked': v['blocked'], 'hidden': v['hidden'],
                                                  'title': v['edition'].get('title')}), 'application/json')
            m = re.fullmatch(r'/go/(\d{4}-\d\d-\d\d)/(\d{1,9})', path)
            if m and m.group(1) in days:  # count the click (Paperboy learns from it), then go to the story
                s = next((x for x in load(m.group(1))['stories'] if x['id'] == int(m.group(2))), None)
                if not s or safe_url(s.get('url')) == '#':
                    return self.send(404, page('Not found', '<p>No such story. <a href="/">Latest edition</a></p>'))
                with opendb() as con:
                    if not con.execute("SELECT 1 FROM clicks WHERE date=? AND sid=? AND ts>?",
                                       (m.group(1), s['id'], time.time() - 600)).fetchone():
                        con.execute("INSERT INTO clicks VALUES(?,?,?,?,?,?)", (m.group(1), s['id'], s.get('headline'),
                                                                                s.get('source'), s.get('topic'), time.time()))
                return self.send(302, '', location=re.sub(r'[\x00-\x20]', '', s['url']))
            m = re.fullmatch(r'/comics/(\d{4}-\d\d-\d\d)/([a-z0-9-]{1,60})\.(png|jpg|gif|webp)', path)
            if m:
                f = EDITIONS / 'comics' / m.group(1) / ('%s.%s' % (m.group(2), m.group(3)))
                if f.is_file():
                    return self.send_bytes(f.read_bytes(), IMG_TYPES[m.group(3)])
                return self.send(404, page('Not found', '<p>No such comic.</p>'))
            m = re.fullmatch(r'/paper/(\d{4}-\d\d-\d\d)\.pdf', path)
            if m:  # today-paper.py pushes each printed paper here
                f = EDITIONS / 'paper' / ('%s.pdf' % m.group(1))
                if f.is_file():
                    return self.send_bytes(f.read_bytes(), 'application/pdf', 'no-cache')
                return self.send(404, page('Not found', '<p>No printed paper for that day.</p>'))
            if path == '/archive':
                return self.send(200, render_archive())
            with opendb() as con:
                if path == '/admin':
                    q = parse_qs(u.query)
                    return self.send(200, render_admin(con, q.get('done', [''])[0][:300], q.get('err', [''])[0][:300]))
                if path in ('/', '/index.html'):
                    if not days:
                        return self.send(200, page('Today', '<header class="mast"><h1>Today</h1></header><p>No editions yet.</p>'
                                                   '<p><a href="/admin">Admin</a></p>'))
                    note = '' if days[-1] == date.today().isoformat() else "Today's edition isn't ready yet. This is the most recent one."
                    return self.send(200, render(days[-1], con, note))
                m = re.fullmatch(r'/s/(\d{4}-\d\d-\d\d)/(\d{1,9})', path)
                if m and m.group(1) in days:  # one story: the printed paper's QR codes open these
                    html_text = render_story(m.group(1), int(m.group(2)), con)
                    if html_text:
                        return self.send(200, html_text)
                m = re.fullmatch(r'/d/(\d{4}-\d\d-\d\d)', path)
                if m and m.group(1) in days:
                    return self.send(200, render(m.group(1), con))
            return self.send(404, page('Not found', '<p>Nothing here. <a href="/">Latest edition</a></p>'))
        except Exception as e:
            self.log_error('GET failed: %r', e)
            return self.send(500, page('Error', '<p>This page could not be shown. <a href="/archive">Archive</a></p>'))

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == '/act':
                if not self.same_origin():
                    return self.send(403, page('Refused', '<p>That form did not come from this site.</p>'))
                f = {k: v[0] for k, v in parse_qs(self.body(), keep_blank_values=True).items()}
                with opendb() as con:
                    back = act(con, f)
                return self.send(303, '', location=back)
            if path == '/admin/act':
                if not self.same_origin():
                    return self.send(403, page('Refused', '<p>That form did not come from this site.</p>'))
                f = {k: v[0] for k, v in parse_qs(self.body(), keep_blank_values=True).items()}
                back = '#' + f.pop('back', '') if f.get('back', '').isalnum() else ''
                try:
                    with opendb() as con:
                        done = admin_act(con, f, 'you on the admin page')
                    return self.send(303, '', location='/admin?done=%s%s' % (quote(done[:300]), back))
                except (KeyError, ValueError, TypeError) as e:  # say why on the page; nothing was saved
                    msg = e.args[0] if e.args and isinstance(e.args[0], str) else 'that could not be saved'
                    return self.send(303, '', location='/admin?err=%s%s' % (quote(msg[:300]), back))
            if path in ('/api/rules', '/api/note', '/api/ruleoff', '/api/admin'):
                if not TOKEN or self.headers.get('Authorization') != 'Bearer ' + TOKEN:
                    return self.send(401, '{"ok": false}', 'application/json')
                body = json.loads(self.body())
                with opendb() as con:
                    if path == '/api/rules':
                        apply_rules(con, body)
                    elif path == '/api/admin':
                        try:
                            done = admin_act(con, body, str(body.get('by') or 'a script')[:40])
                        except (KeyError, ValueError, TypeError) as e:
                            return self.send(400, json.dumps({'ok': False, 'error': e.args[0] if e.args else repr(e)}), 'application/json')
                        return self.send(200, json.dumps({'ok': True, 'done': done}), 'application/json')
                    else:  # the same as the page's note box and "Stop using this rule" button
                        act(con, {'action': 'note', 'text': str(body.get('text', ''))} if path == '/api/note'
                            else {'action': 'ruleoff', 'rule': int(body['rule'])}, by='Paperboy')
                return self.send(200, '{"ok": true}', 'application/json')
            return self.send(404, page('Not found', '<p>Nothing here.</p>'))
        except (KeyError, ValueError) as e:
            self.log_error('POST rejected: %r', e)
            return self.send(400, page('Not saved', '<p>That could not be saved. <a href="/">Back to today</a></p>'))
        except Exception as e:
            self.log_error('POST failed: %r', e)
            return self.send(500, page('Error', '<p>Something went wrong. <a href="/">Back to today</a></p>'))

    def log_message(self, fmt, *args):
        if not self.path.startswith('/healthz'):
            super().log_message(fmt, *args)


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '8080'))), H).serve_forever()
