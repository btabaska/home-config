#!/usr/bin/env python3
"""today.tabaska.us: Brandon's daily news front page (2026-12-17, step 1: read-only).

Serves editions built on the Mac by ~/.hermes/scripts/today-build.py and pushed to
/data/editions/YYYY-MM-DD.json. Stdlib only. One reading column in a fixed order (top 5, then
topics, folded "more"), because he has NVLD: linear text, no grids, same shape every day.

Routes: /  (latest edition)  /d/YYYY-MM-DD  /archive  /healthz
Everything from the feeds is escaped; the page sends no scripts (strict CSP).
"""
import html
import json
import os
import re
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(os.environ.get('TODAY_DATA', '/data'))
EDITIONS = DATA / 'editions'
SHOWN_PER_TOPIC = 6
SHOWN_MIN_SCORE = 5

CSS = """
:root{--bg:#fbfaf7;--fg:#1d1c1a;--muted:#6a665e;--rule:#e3dfd6;--accent:#8a3b12;--card:#fffefb;--note:#f3efe6}
@media (prefers-color-scheme: dark){:root{--bg:#161514;--fg:#ece8e1;--muted:#a39d92;--rule:#34312c;
--accent:#f0a36b;--card:#1d1c1a;--note:#24221f}}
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
details{margin:10px 0 0}
summary{cursor:pointer;color:var(--accent);font-weight:600;padding:6px 0}
details .story{padding:8px 0}
.notes{color:var(--muted);font-size:.9rem}
nav.days{display:flex;justify-content:space-between;gap:12px;margin-top:40px;padding-top:12px;border-top:3px double var(--fg)}
footer{color:var(--muted);font-size:.8rem;margin-top:16px}
ul.arch{padding-left:1.2rem}
"""


def esc(s):
    return html.escape(s or '', quote=True)


def editions():
    return sorted(p.stem for p in EDITIONS.glob('*.json') if re.fullmatch(r'\d{4}-\d\d-\d\d', p.stem))


def load(day):
    return json.loads((EDITIONS / ('%s.json' % day)).read_text())


def nice_day(day):
    d = date.fromisoformat(day)
    return d.strftime('%A, %B ') + str(d.day) + d.strftime(', %Y')


def short_when(when, day):
    """'Dec 17, 2026 7:00 AM ET' -> '7:00 AM' on the edition's own day, else 'Dec 16, 6:24 PM'."""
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


def link(st, cls='hl'):
    label = esc(st['headline']) + (' <span class="meta">(satire)</span>' if st.get('satire') else '')
    return '<a class="%s" href="%s" rel="noopener noreferrer">%s</a>' % (cls, esc(st['url']), label)


def also(st):
    if not st.get('also'):
        return ''
    parts = ['<a href="%s" rel="noopener noreferrer">%s</a>' % (esc(a['url']), esc(a['source'])) for a in st['also']]
    return '<div class="also">Also covered by %s.</div>' % ', '.join(parts)


def story(st, day, summary='first'):
    s = st.get('summary', '')
    text = s if summary == 'full' else first_sentence(s) if summary == 'first' else ''
    return ('<div class="story">%s<div class="meta">%s</div>%s%s</div>' % (
        link(st), meta_line(st, day), '<p class="sum">%s</p>' % esc(text) if text else '', also(st)))


def page(title, body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light dark"><title>%s</title><style>%s</style></head>'
            '<body><main>%s</main></body></html>') % (esc(title), CSS, body)


def render(day, latest_note=''):
    ed = load(day)
    stories = [s for s in ed['stories'] if not s.get('dup_of')]
    byid = {s['id']: s for s in stories}
    top = [byid[i] for i in ed.get('top', []) if i in byid]
    sources = sorted({s['source'] for s in ed['stories']})
    out = ['<header class="mast"><h1>Today</h1><div class="date">%s</div>' % esc(nice_day(day)),
           '<p class="lede">%d stories from %d sources. The top 5 come first, then everything by topic.</p></header>'
           % (len(stories), len(sources))]
    if latest_note:
        out.append('<div class="notice">%s</div>' % esc(latest_note))
    if not ed.get('model_ok', True):
        out.append('<div class="notice">The sorting step failed this morning, so stories are not ranked today.</div>')
    out.append('<h2>Top 5</h2><ol class="top">')
    for st in top:
        out.append('<li>%s<div class="meta">%s</div><p class="sum">%s</p>%s</li>' % (
            link(st), meta_line(st, day), esc(st.get('summary')), also(st)))
    out.append('</ol>')
    topset = {s['id'] for s in top}
    for topic in ed.get('topics', []):
        items = sorted([s for s in stories if s.get('topic') == topic and s['id'] not in topset],
                       key=lambda s: (-s.get('score', 5), s['id']))
        if not items:
            continue
        shown = [s for s in items if s.get('score', 5) >= SHOWN_MIN_SCORE][:SHOWN_PER_TOPIC]
        if topic == 'Satire':
            shown = items
        rest = [s for s in items if s not in shown]
        out.append('<section><h2>%s <span class="n">%d</span></h2>' % (esc(topic), len(items)))
        out.extend(story(s, day) for s in shown)
        if rest:
            out.append('<details><summary>%d more in %s</summary>%s</details>' % (
                len(rest), esc(topic), ''.join(story(s, day, summary='none') for s in rest)))
        out.append('</section>')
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


class H(BaseHTTPRequestHandler):
    server_version = 'today/1'

    def send(self, code, body, ctype='text/html; charset=utf-8'):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?')[0]
        days = editions()
        try:
            if path == '/healthz':
                latest = days[-1] if days else None
                n = len(load(latest)['stories']) if latest else 0
                return self.send(200, json.dumps({'ok': True, 'latest': latest, 'stories': n,
                                                  'today': date.today().isoformat()}), 'application/json')
            if path == '/archive':
                return self.send(200, render_archive())
            if path in ('/', '/index.html'):
                if not days:
                    return self.send(200, page('Today', '<header class="mast"><h1>Today</h1></header>'
                                               '<p>No editions yet.</p>'))
                today = date.today().isoformat()
                note = '' if days[-1] == today else (
                    "Today's edition isn't ready yet. This is the most recent one.")
                return self.send(200, render(days[-1], note))
            m = re.fullmatch(r'/d/(\d{4}-\d\d-\d\d)', path)
            if m and m.group(1) in days:
                return self.send(200, render(m.group(1)))
            return self.send(404, page('Not found', '<p>Nothing here. <a href="/">Latest edition</a></p>'))
        except Exception as e:  # a bad edition file must not take the site down
            self.log_error('render failed: %r', e)
            return self.send(500, page('Error', '<p>This edition could not be shown. <a href="/archive">Archive</a></p>'))

    def log_message(self, fmt, *args):
        if not self.path.startswith('/healthz'):
            super().log_message(fmt, *args)


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '8080'))), H).serve_forever()
