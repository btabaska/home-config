#!/usr/bin/env python3
"""read-32 (2026-12-23): the paper's taste engine really ran. Pass = the site's engine is "classic" by his choice, or
all of: at least 5 live reader profile lines that Paperboy updated in the last 30 hours; the newest edition (today,
else yesterday) has a profile-ranking answer (`fit`) on at least 80% of its news stories (a build that fell back to
the old ranking has none); story memory checked its stories (`mem_checked`); and no story carries the brief's
closing run notes ("62 items from 10 sources... Filtered out: ...", which the parser glued onto the last story
until 2026-12-24, when it printed as the #1 story). named= and local= count the stories the ranking tied to his own
more-of list and to local news (12-24), for information.
Prints exactly one PROFILE_OK|PROFILE_BAD line."""
import datetime as dt
import json
import re
import sys
import time
import urllib.request

SITE = 'https://today.tabaska.us'


def get(path):
    with urllib.request.urlopen(SITE + path, timeout=30) as r:
        return json.load(r)


try:
    st = get('/api/settings')
except Exception as e:
    print('PROFILE_BAD settings unreadable: %s' % e)
    sys.exit(1)
eng = st['settings'].get('engine')
if eng == 'classic':
    print('PROFILE_OK engine=classic (his choice on /admin)')
    sys.exit(0)
prof = [p for p in st.get('profile') or [] if p.get('live')]
age = (time.time() - max([p.get('updated') or 0 for p in prof] or [0])) / 3600
ed = None
for i in (0, 1):
    try:
        ed = get('/api/edition/%s' % (dt.date.today() - dt.timedelta(days=i)).isoformat())
        break
    except Exception:
        continue
live = (ed or {}).get('live') or []
news = [s for s in live if s.get('topic') not in ('Rochester', 'Comics', 'Satire') and s.get('local') != 'desk']
ranked = sum(1 for s in news if s.get('fit'))
mem = sum(1 for s in live if s.get('mem_checked'))
leak = [s['headline'][:60] for s in live
        if re.search(r'\b\d+ items? from \d+ sources?\b|\bFiltered out:', s.get('summary') or '')]
named = sum(1 for s in live if s.get('named'))
local = sum(1 for s in live if s.get('local_news'))
ok = len(prof) >= 5 and age < 30 and news and ranked >= 0.8 * len(news) and mem > 0 and not leak
print('%s engine=%s lines=%d profile_age=%.1fh edition=%s ranked=%d/%d memory=%d named=%d local=%d%s' % (
    'PROFILE_OK' if ok else 'PROFILE_BAD', eng, len(prof), age, (ed or {}).get('date'), ranked, len(news), mem,
    named, local, (' run notes leaked into "%s"' % leak[0]) if leak else ''))
sys.exit(0 if ok else 1)
