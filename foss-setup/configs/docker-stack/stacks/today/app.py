#!/usr/bin/env python3
"""today.tabaska.us: Brandon's daily news front page (2026-12-17).

Step 1: serves editions built on the Mac by ~/.hermes/scripts/today-build.py and pushed to
/data/editions/YYYY-MM-DD.json. Step 2: feedback. Every story has "More like this",
"Less like this" and "Block" (with an optional "what didn't you like?"); free-text notes become
plain rules on the Mac (today-build.py --learn) and come back through /api/rules. Hide rules apply
to the page at once; votes and rules shape tomorrow's ranking.

Stdlib only. One reading column in a fixed order (top 5, topics, folded "more", what I've learned),
because he has NVLD: linear text, no grids, same shape every day. No scripts: plain HTML forms.

Routes: GET / /d/DATE /archive /healthz /api/feedback /api/edition/DATE /comics/DATE/FILE
        POST /act (browser forms; same-origin only)   POST /api/rules (Mac; bearer token)
        POST /api/note {"text"} and /api/ruleoff {"rule"} (the Paperboy bot, after his yes in chat; bearer token)
Everything from the feeds and from feedback is escaped. Form posts from other sites are refused
(free text here ends up in the bot's prompt).
"""
import html
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DATA = Path(os.environ.get('TODAY_DATA', '/data'))
EDITIONS = DATA / 'editions'
DB = DATA / 'feedback' / 'feedback.db'
TOKEN = os.environ.get('TODAY_API_TOKEN', '')
ORIGIN = os.environ.get('TODAY_ORIGIN', 'https://today.tabaska.us')
SHOWN_PER_TOPIC = 6
SHOWN_MIN_SCORE = 5
MAX_TEXT = 400
NOT_NEWS = ('Rochester', 'Comics')  # sections of their own, never in the top 5 or the topic list
IMG_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}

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
textarea,input[type=text]{width:100%;font:inherit;font-size:.95rem;color:var(--fg);background:var(--card);
border:1px solid var(--rule);border-radius:6px;padding:8px}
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
.comic{padding:14px 0;border-bottom:1px solid var(--rule)}
.comic img{display:block;max-width:100%;height:auto;margin:8px auto;background:#fff;border-radius:2px}
.comic .alt{color:var(--muted);font-size:.9rem;font-style:italic;margin:4px 0 0}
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
    """)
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
            'origin': r['origin'], 'created': r['created']}


def active_rules(con):
    return [rule_dict(r) for r in con.execute("SELECT * FROM rules WHERE active=1 ORDER BY id")]


def rule_hits(rule, st):
    """A hide rule matches on whole-word keywords (headline+summary), exact source, or exact topic."""
    if rule['kind'] != 'hide':
        return False
    text = '%s %s' % (st.get('headline', ''), st.get('summary', ''))
    for k in rule['keywords']:
        if k and re.search(r'(?<!\w)%s(?!\w)' % re.escape(k), text, re.I):
            return True
    if st.get('source') in rule['sources'] or st.get('topic') in rule['topics']:
        return True
    return False


# ------------------------------------------------------------------ editions
def editions():
    return sorted(p.stem for p in EDITIONS.glob('*.json') if re.fullmatch(r'\d{4}-\d\d-\d\d', p.stem))


def load(day):
    return json.loads((EDITIONS / ('%s.json' % day)).read_text())


def view(day, con):
    """The edition with feedback applied: what the page (and later the printer) shows."""
    ed = load(day)
    stories = [s for s in ed['stories'] if not s.get('dup_of')]
    votes = {r['sid']: r['value'] for r in con.execute("SELECT sid, value FROM votes WHERE date=?", (day,))}
    blocks = {r['sid']: r['reason'] for r in con.execute("SELECT sid, reason FROM blocks WHERE date=?", (day,))}
    rules = active_rules(con)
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
        live.append(s)
    # top 5: the build's picks first (still live), then fill by score; at most 2 per topic, no satire
    byid = {s['id']: s for s in live}
    order = [byid[i] for i in ed.get('top', []) if i in byid]
    order += sorted([s for s in live if s not in order], key=lambda s: (-s.get('score', 5), s['id']))
    top, per = [], {}
    for s in order:
        if s.get('topic') in ('Satire',) + NOT_NEWS or s.get('ran') or s.get('no_top') or per.get(s.get('topic'), 0) >= 2:  # ran = already ran this week; no_top = a reporter desk
            continue
        top.append(s)
        per[s.get('topic')] = per.get(s.get('topic'), 0) + 1
        if len(top) == 5:
            break
    roc = sorted([s for s in live if s.get('topic') == 'Rochester' and s.get('local') != 'hood'],
                 key=lambda s: (s.get('local') == 'later', -s.get('score', 5), s['id']))
    hood = [s for s in live if s.get('topic') == 'Rochester' and s.get('local') == 'hood']  # the bot's order, best first
    comics = [s for s in live if s.get('topic') == 'Comics']
    return {'date': day, 'edition': ed, 'live': live, 'top': top, 'blocked': blocked, 'hidden': hidden,
            'rochester': roc, 'hood': hood, 'comics': comics, 'calvin': ed.get('calvin'), 'movies': ed.get('movies') or {},
            'nature': ed.get('nature')}


# ------------------------------------------------------------------ rendering
def esc(s):
    return html.escape(s or '', quote=True)


def nice_day(day):
    d = date.fromisoformat(day)
    return d.strftime('%A, %B ') + str(d.day) + d.strftime(', %Y')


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


def link(st):
    label = esc(st['headline']) + (' <span class="meta">(satire)</span>' if st.get('satire') else '')
    return '<a class="hl" href="%s" rel="noopener noreferrer">%s</a>' % (esc(safe_url(st['url'])), label)


def also(st):
    if not st.get('also'):
        return ''
    parts = ['<a href="%s" rel="noopener noreferrer">%s</a>' % (esc(safe_url(a['url'])), esc(a['source'])) for a in st['also']]
    return '<div class="also">Also covered by %s.</div>' % ', '.join(parts)


def form(day, sid, action, label, cls='', extra=''):
    return ('<form method="post" action="/act"><input type="hidden" name="date" value="%s">'
            '<input type="hidden" name="sid" value="%d"><input type="hidden" name="action" value="%s">%s'
            '<button%s>%s</button></form>') % (day, sid, action, extra, ' class="%s"' % cls if cls else '', label)


def actions(st, day):
    v = st.get('vote', 0)
    up = form(day, st['id'], 'clear' if v > 0 else 'up', 'More like this' + (' ✓' if v > 0 else ''), 'on' if v > 0 else '')
    down = form(day, st['id'], 'clear' if v < 0 else 'down', 'Less like this' + (' ✓' if v < 0 else ''), 'on' if v < 0 else '')
    block = ('<details><summary>Block…</summary><form method="post" action="/act">'
             '<input type="hidden" name="date" value="%s"><input type="hidden" name="sid" value="%d">'
             '<input type="hidden" name="action" value="block">'
             '<label for="r%d">What didn\'t you like? (optional)</label>'
             '<textarea id="r%d" name="text" rows="2" maxlength="%d" placeholder="For example: I don\'t like Sonic the Hedgehog"></textarea>'
             '<div class="row"><button class="go">Block this story</button></div></form></details>') % (
        day, st['id'], st['id'], st['id'], MAX_TEXT)
    return '<div class="acts">%s%s%s</div>' % (up, down, block)


def story(st, day, summary='first'):
    s = st.get('summary', '')
    text = s if summary == 'full' else first_sentence(s) if summary == 'first' else ''
    return ('<div class="story" id="s%d">%s<div class="meta">%s</div>%s%s%s</div>' % (
        st['id'], link(st), meta_line(st, day), '<p class="sum">%s</p>' % esc(text) if text else '',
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
        bits.append('Rotten\u00a0Tomatoes\u00a0%d%%' % f['rt'])
    out = '<div class="det">%s</div>' % esc(' · '.join(bits)) if bits else ''
    if f.get('overview'):
        out += '<div class="desc">%s</div>' % esc(f['overview'])
    return out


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
           'Your votes and the other rules shape tomorrow\'s ranking.</p>']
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


def render(day, con, latest_note=''):
    v = view(day, con)
    ed, live, top = v['edition'], v['live'], v['top']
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
        out.append('<li id="s%d">%s<div class="meta">%s</div><p class="sum">%s</p>%s%s</li>' % (
            st['id'], link(st), meta_line(st, day), esc(st.get('summary')), also(st), actions(st, day)))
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
    for topic in ed.get('topics', []):
        if topic in NOT_NEWS:
            continue
        items = sorted([s for s in live if s.get('topic') == topic and s['id'] not in topset],
                       key=lambda s: (-s.get('score', 5), s['id']))
        if not items:
            continue
        shown = items if topic == 'Satire' else [s for s in items if s.get('score', 5) >= SHOWN_MIN_SCORE][:SHOWN_PER_TOPIC]
        rest = [s for s in items if s not in shown]
        out.append('<section><h2>%s <span class="n">%d</span></h2>' % (esc(topic), len(items)))
        out.extend(story(s, day) for s in shown)
        if rest:
            out.append('<details><summary>%d more in %s</summary>%s</details>' % (
                len(rest), esc(topic), ''.join(story(s, day, summary='none') for s in rest)))
        out.append('</section>')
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
            s['id'], link(s), meta_line(s, day), (' · your reason: "%s"' % esc(s['reason'])) if s.get('reason') else '',
            form(day, s['id'], 'unblock', 'Unblock')) for s in v['blocked'])
        out.append('<details><summary>You blocked %d</summary>%s</details>' % (len(v['blocked']), rows))
    if v['hidden']:
        rows = ''.join('<div class="story">%s<div class="meta">%s · rule: %s</div></div>' % (
            link(s), meta_line(s, day), esc(s['rule'])) for s in v['hidden'])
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
    return page('Today · ' + nice_day(day), ''.join(out))


def render_archive():
    items = ''.join('<li><a href="/d/%s">%s</a></li>' % (d, esc(nice_day(d))) for d in reversed(editions()))
    return page('Today · Archive', '<header class="mast"><h1>Today</h1><div class="date">Archive</div></header>'
                '<ul class="arch">%s</ul><nav class="days"><a href="/">Latest edition</a></nav>' % items)


# ------------------------------------------------------------------ feedback writes
def snapshot(day, sid):
    for s in load(day)['stories']:
        if s['id'] == sid:
            return s
    raise KeyError('no story %s in %s' % (sid, day))


def act(con, f):
    """Apply one browser action. Returns the URL to send him back to."""
    a = f.get('action', '')
    now = time.time()
    if a in ('ruleoff',):
        con.execute("UPDATE rules SET active=0 WHERE id=?", (int(f['rule']),))
        return '/#learned'
    if a == 'note':
        text = (f.get('text') or '').strip()[:MAX_TEXT]
        if text:
            con.execute("INSERT INTO notes(text, ts) VALUES(?, ?)", (text, now))
        return '/#learned'
    day, sid = f['date'], int(f['sid'])
    if day not in editions():
        raise KeyError('unknown edition')
    back = '/d/%s#s%d' % (day, sid)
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
            'rules': active_rules(con),
            'pending': [dict(r) for r in con.execute("SELECT * FROM notes WHERE status='pending' ORDER BY id")]}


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
        if note:
            con.execute("UPDATE notes SET status='learned', rule_id=? WHERE id=?", (cur.lastrowid, note['id']))
    for nid in body.get('ignored', []):
        con.execute("UPDATE notes SET status='ignored' WHERE id=?", (nid,))


# ------------------------------------------------------------------ http
class H(BaseHTTPRequestHandler):
    server_version = 'today/2'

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

    def send_bytes(self, data, ctype):
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'public, max-age=86400')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):  # uptime monitors probe with HEAD
        self.send_response(200 if urlparse(self.path).path in ('/', '/healthz', '/archive') else 404)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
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
        path = urlparse(self.path).path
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
            m = re.fullmatch(r'/api/edition/(\d{4}-\d\d-\d\d)', path)
            if m and m.group(1) in days:
                with opendb() as con:
                    v = view(m.group(1), con)
                return self.send(200, json.dumps({'date': v['date'], 'top': v['top'], 'live': v['live'],
                                                  'rochester': v['rochester'], 'hood': v['hood'], 'comics': v['comics'],
                                                  'calvin': v['calvin'], 'movies': v['movies'], 'nature': v['nature'],
                                                  'title': v['edition'].get('title')}), 'application/json')
            m = re.fullmatch(r'/comics/(\d{4}-\d\d-\d\d)/([a-z0-9-]{1,60})\.(png|jpg|gif|webp)', path)
            if m:
                f = EDITIONS / 'comics' / m.group(1) / ('%s.%s' % (m.group(2), m.group(3)))
                if f.is_file():
                    return self.send_bytes(f.read_bytes(), IMG_TYPES[m.group(3)])
                return self.send(404, page('Not found', '<p>No such comic.</p>'))
            if path == '/archive':
                return self.send(200, render_archive())
            with opendb() as con:
                if path in ('/', '/index.html'):
                    if not days:
                        return self.send(200, page('Today', '<header class="mast"><h1>Today</h1></header><p>No editions yet.</p>'))
                    note = '' if days[-1] == date.today().isoformat() else "Today's edition isn't ready yet. This is the most recent one."
                    return self.send(200, render(days[-1], con, note))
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
            if path in ('/api/rules', '/api/note', '/api/ruleoff'):
                if not TOKEN or self.headers.get('Authorization') != 'Bearer ' + TOKEN:
                    return self.send(401, '{"ok": false}', 'application/json')
                body = json.loads(self.body())
                with opendb() as con:
                    if path == '/api/rules':
                        apply_rules(con, body)
                    else:  # the same as the page's note box and "Stop using this rule" button
                        act(con, {'action': 'note', 'text': str(body.get('text', ''))} if path == '/api/note'
                            else {'action': 'ruleoff', 'rule': int(body['rule'])})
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
