# Checks — today

`foss-setup/verification/checks.d/today.yaml` — 10 check(s). Run hourly/daily by the verification harness; page via ntfy. See [Verification runbook](../../runbooks/verification.md).

## `today-edition-fresh`

today.tabaska.us serves today's edition with a Top 5 (read-28 consumer end)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-28` · **enabled:** True
- **expects:** `^TODAY_OK `

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); t=n.date(); ok={t.isoformat()} if n.hour>=10 else {t.isoformat(),(t-D.timedelta(days=1)).isoformat()}; h=json.load(u.urlopen('https://today.tabaska.us/healthz',timeout=20)); p=u.urlopen('https://today.tabaska.us/',timeout=20).read().decode(); good=h.get('latest') in ok and h.get('stories',0)>=30 and '<h2>Top 5</h2>' in p and p.count('class=\"hl\"')>=10; print(('TODAY_OK' if good else 'TODAY_BAD')+' latest=%s stories=%s'%(h.get('latest'),h.get('stories')))"
```

## `today-feedback-learning`

today.tabaska.us: his notes become rules within 2 h (read-28)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-28` · **enabled:** True
- **expects:** `^LEARN_OK `

```bash
python3 -c "import json,time,urllib.request as u; d=json.load(u.urlopen('https://today.tabaska.us/api/feedback',timeout=20)); old=[n for n in d.get('pending',[]) if time.time()-n['ts']>7200]; print(('LEARN_OK' if not old else 'LEARN_STUCK')+' pending=%d stuck=%d rules=%d'%(len(d.get('pending',[])),len(old),len(d.get('rules',[]))))"
```

## `today-rochester-section`

today.tabaska.us edition carries Around Rochester picks or movies (read-28)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-28` · **enabled:** True
- **expects:** `^ROC_OK`

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); e=json.load(u.urlopen('https://today.tabaska.us/api/edition/'+d,timeout=20)) if n.hour>=10 else None; ok=e is None or bool(e.get('rochester')) or any((e.get('movies') or {}).values()); print(('ROC_OK' if ok else 'ROC_EMPTY')+(' before-10' if e is None else ' picks=%d theaters=%d'%(len(e.get('rochester',[])),sum(1 for v in (e.get('movies') or {}).values() if v))))"
```

## `today-comics`

today.tabaska.us edition has comics and a Calvin and Hobbes strip that loads (read-28)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-28` · **enabled:** True
- **expects:** `^COMICS_OK`

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); e=json.load(u.urlopen('https://today.tabaska.us/api/edition/'+d,timeout=20)) if n.hour>=10 else None; c=(e or {}).get('calvin') or {}; img=u.urlopen('https://today.tabaska.us/comics/'+c['img'],timeout=20) if c.get('img') else None; ok=e is None or (len(e.get('comics',[]))>=3 and img is not None and img.headers.get('Content-Type','').startswith('image/') and len(img.read())>5000); print(('COMICS_OK' if ok else 'COMICS_BAD')+(' before-10' if e is None else ' comics=%d calvin=%s hood=%d'%(len(e.get('comics',[])),bool(c.get('img')),len(e.get('hood',[])))))"
```

## `today-nature`

today.tabaska.us edition carries the Naturalist's 'world around you' note (read-28)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-28` · **enabled:** True
- **expects:** `^NATURE_OK`

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); e=json.load(u.urlopen('https://today.tabaska.us/api/edition/'+d,timeout=20)) if n.hour>=10 else None; t=((e or {}).get('nature') or '').strip(); ok=e is None or (40<=len(t)<=900); print(('NATURE_OK' if ok else 'NATURE_BAD')+(' before-10' if e is None else ' chars=%d'%len(t)))"
```

## `today-admin-settings`

today.tabaska.us/admin: settings + the reader profile the build reads are valid, and today's paper reported in (read-29; profile since read-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-29` · **enabled:** True
- **expects:** `^ADMIN_OK `

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); s=json.load(u.urlopen('https://today.tabaska.us/api/settings',timeout=20)); a=u.urlopen('https://today.tabaska.us/admin',timeout=20).read().decode(); m=json.load(u.urlopen('https://today.tabaska.us/api/metrics?days=1',timeout=30)); keys=set(s.get('defaults',{})); day=[x for x in m.get('per_day',[]) if x['date']==d]; printed=bool(day and day[0].get('paper')); ok=keys and keys<=set(s.get('settings',{})) and 'reader profile' in s.get('taste','') and all(h in a for h in ('id=\"profile\"','id=\"blocked\"','id=\"paper\"','id=\"metrics\"','id=\"log\"')) and (printed or n.hour<9); print(('ADMIN_OK' if ok else 'ADMIN_BAD')+' keys=%d profile=%d open_suggestions=%d paper_today=%s'%(len(keys),len([g for g in s.get('profile',[]) if g.get('live')]),len(s.get('suggestions',[])),printed))"
```

## `today-sources-fresh`

today.tabaska.us: Paperboy edited overnight, Apple News and the reporter fed today's edition (read-30)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-30` · **enabled:** True
- **expects:** `^SOURCES_OK `

```bash
python3 -c "import json,time,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); st=json.load(u.urlopen('https://today.tabaska.us/api/settings',timeout=20)); er=st.get('editor_run') or {}; age=(time.time()-er.get('ts',0))/3600; late=n.hour>=10; ran={}; ran=json.load(open('/opt/stacks/today/data/editions/%s.json'%d)).get('sources_ran') or {} if late else {}; an=ran.get('Apple News',{}).get('items',0); rep='the reporter' in ran; want_an=st['settings'].get('apple_news',True); bad=[x for x,b in (('paperboy %.0fh ago'%age,age>26),('no Apple News stories',late and want_an and an==0),('no reporter run',late and not rep)) if b]; print(('SOURCES_OK' if not bad else 'SOURCES_BAD')+' editor=%.0fh apple_news=%d reporter=%s %s'%(age,an,rep,'; '.join(bad)))"
```

## `today-chef-recipe`

today.tabaska.us: the Chef bot's recipe of the day is on today's site, whole (read-31)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-31` · **enabled:** True
- **expects:** `^CHEF_OK`

```bash
python3 -c "import json,urllib.request as u,datetime as D; n=D.datetime.now(); d=D.date.today().isoformat(); ed=json.load(u.urlopen('https://today.tabaska.us/api/edition/%s'%d,timeout=20)) if n.hour>=10 else {}; rs=ed.get('recipes') or []; r=rs[0] if rs else {}; ok=n.hour<10 or bool(r.get('ingredients') and r.get('steps')); print(('CHEF_OK' if ok else 'CHEF_BAD')+' recipes=%d first=%r from=%s'%(len(rs),(r.get('title') or '')[:40],r.get('from','')) if n.hour>=10 else 'CHEF_OK before 10:00, not checked yet')"
```

## `today-profile-engine`

today.tabaska.us: the newest edition was ranked with the reader profile and checked by story memory; Paperboy updated the profile in the last 30 hours (read-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-32` · **enabled:** True
- **expects:** `^PROFILE_OK`

```bash
python3 /opt/verification/bin/today-profile-engine.py
```

## `today-scorecard`

today.tabaska.us: Paperboy's nightly scorecard reached /admin in the last 30 hours (read-32)

- **host:** `mini` · **severity:** `warn` · **guards task:** `read-32` · **enabled:** True
- **expects:** `^SCORE_OK`

```bash
python3 -c "import json,time,urllib.request as u; s=json.load(u.urlopen('https://today.tabaska.us/api/settings',timeout=20)).get('scorecard') or {}; age=(time.time()-s.get('ts',0))/3600; t=(s.get('numbers') or {}).get('total') or {}; ok=age<30 and bool(s.get('lines')) and 'liked' in t; print(('SCORE_OK' if ok else 'SCORE_BAD')+' age=%.1fh days=%s liked=%s in_top=%s duds=%s'%(age,t.get('days'),t.get('liked'),t.get('in_top'),t.get('duds')))"
```

[← All checks](index.md) · [Verification runbook](../../runbooks/verification.md)
