# today.tabaska.us — personal daily newspaper

Brandon's daily front page (built 2026-12-17, tracker `read-28`). One reading column, same order
every day (he has NVLD): Top 5 news, Your neighborhood (14620 politics, businesses, meetings), Around
Rochester (events + movies with director, stars, Rotten Tomatoes, a short description), news by topic,
Comics (ending with Calvin and Hobbes), what was blocked or hidden, and "What I've learned" (his rules).
A color paper of up to 10 pages (usually 3-5) prints at 07:40. Nothing runs twice in a week unless there is real news.
Every setting lives on **today.tabaska.us/admin** (2026-12-19, tracker `read-29`), linked at the bottom of every edition
page and printed at the bottom of every paper. Since 2026-12-20 (`read-30`) Paperboy tunes the ranking on its own, his
"more of" / "less of" lists sit at the top of `/admin`, a Reporter bot researches those topics every morning, and
stories from his Apple News feed join the day's news. Nothing is ever hidden by the automation: it only moves stories.

## Daily timeline (America/New_York)

| Time | Where | What |
|---|---|---|
| 03:58 | Mac, Hermes `paperboy` profile, cron "Paperboy: nightly editing" (today venv) | `profiles/paperboy/scripts/paperboy-nightly.py`: acts on `/admin`'s open suggestions (weights within ±2, guidance, renewals as they are), then one strata call learns up to 3 likes + 2 skips from 30 days of clicks/votes/blocks (likes only, from clicks + "more like this"; each phrase must appear in 2+ of the cited stories and in no blocked story; no topic names or generic words). It never notices skips and never hides.. Reports to `/admin` ("What Paperboy did on its own", `op=editor_run`), then posts the scorecard (`paper_score.py`, `op=scorecard`, `read-32`). Never hides, never changes printing. |
| 04:05 | Mac, `naturalist` profile | "The world around you": one rotating focus a day (`theme`: birds, trees, animals, small, sky, water, land, season; none repeats within 6 days), living things offered at random from 100 iNaturalist species minus anything named in the last 14 notes, which also go in the prompt as "do not repeat" (his feedback 2026-12-20). Daylight/snow only when notable. |
| 04:15 | Mac, Hermes `rochester` profile, cron "Rochester: daily research" | `~/.hermes/profiles/rochester/scripts/rochester-local.py` fetches Strong Museum + Eventbrite events (35 mi of downtown), SearXNG snippets, The Little (now playing, plus each film page's "Showtimes" list for today and the next showing, since 2026-12-20), Cinemark Tinseltown (today's showtimes, headless Chrome) and Box Office Mojo's US calendar ("Opening this week", wide releases + up to 4 limited; his fallback if Tinseltown breaks). Event days/times are computed from the listing, never written by the model; search-snippet picks are labeled "check the listing" and never printed. One strata call picks events. Writes `~/newsbriefs/local/DATE.json`. Pings Healthchecks `today-rochester-research`. |
| 04:15 (same job) | Mac, `rochester` profile | Also "Your neighborhood": 6 local news RSS feeds (WXXI, CITY, Rochester Beacon, 13WHAM, News10NBC, RochesterFirst) from the last 4 days, SearXNG news searches per area, new pages on uppermonroe.com (llms.txt diff), and public meetings for the next 14 days (UMNA's public Google Calendar with recurring meetings expanded, Brighton CivicPlus calendar RSS, Pittsford event feed). A second strata call picks up to 10 (politics, business, check-out, meeting at most 3, news); never sports or crime blotter. Items shown once are not repeated for 21 days (`~/newsbriefs/local/hood-seen.json`; meetings may repeat). Movie details: TMDB (vault `tmdb.api_key`) + Rotten Tomatoes search page, cached in `~/newsbriefs/local/movie-cache.json` (facts 60 d, score 3 d). Interpreter: `~/.hermes/venvs/today/bin/python` (needs `icalendar` + `recurring-ical-events`). His votes and blocks on Rochester items go into both prompts. |
| 04:25 | Mac, Hermes `reporter` profile, cron "Reporter: morning beats" (today venv) | `profiles/reporter/scripts/reporter-beats.py` → `~/.hermes/scripts/reporter.py --beats --save`: his "more of" list, then Paperboy's likes (up to `reporter_max`, default 8). Bing News RSS (past 24 h, real links) + Google News RSS (`when:1d`, news.google.com links), one strata call keeps real news on each topic, cleans titles, summarizes from feed text only, scores, dedupes; up to 5 per topic → `~/newsbriefs/sources/the-reporter/DATE.json`. |
| 04:30 | Mac, cron "Today: comics" (today venv) | `~/.hermes/scripts/today-comics.py`, no model call: up to 9 webcomics (his favorites xkcd, SMBC, Savage Chickens, Cyanide and Happiness, Foxes in Love, Awkward Zombie, War and Peas weigh 3; Penny Arcade, Loading Artist, Buttersafe, Dinosaur Comics, PBF weigh 1; x1.6 per net vote on a series, a hide rule turns one off). Newest strip if under 14 days old and unseen, else a random archive strip (never repeated: `~/newsbriefs/comics/history.json`). Calvin and Hobbes daily from GoComics (headless Chrome for the page; image downloads directly). Images pushed to mini `data/editions/comics/DATE/`. Pings `today-comics`. |
| 04:40 | Mac, cron "Today: Apple News" (today venv) | `~/.hermes/scripts/today-applenews.py`: `pkill -x News`, `open -gj -a News` (a hidden relaunch refreshes the cache in ~40 s), then reads the News cache protobufs (`article-record-source` + `tag-record-source`, publish time = field 6 double, unix epoch) for articles from the last 30 h → `~/newsbriefs/sources/apple-news/DATE.json`. News+ items link to `https://apple.news/<id>`. Needs Full Disk Access: works from the Hermes gateway (osascript chain), not a bare launchd python. Admin `apple_news = no` turns it off. |
| 04:50 | Mac, Hermes `chef` profile, cron "Chef: recipe of the day" (today venv) | `profiles/chef/scripts/chef-daily.py` → `~/.hermes/scripts/chef.py --daily --save`: opens the Serious Eats channel in News (`open -g -a News https://apple.news/T2Xy7RUHzQgiIub7ErzEO-g`, waits for the cache), reads Serious Eats recipes from the cache (Apple News), adds the Serious Eats sitemap's newest recipes (headless Chrome; the site answers scripts with 402), drops his hide rules and anything that ran in 180 days, one strata pick, full recipe from the page's schema.org data → `~/newsbriefs/chef/DATE.json`. |
| 05:00 | Mac, Hermes default, cron "Blog Updates" | The news brief (daily-news-brief skill) writes `~/newsbriefs/DATE-daily-brief.md`. Its chat reply is only 3 headlines + a pointer to the site. |
| 05:00–23:45 every 15 min (was to 11:45 until 2026-12-20) | Mac, cron "Today: build edition" | `~/.hermes/scripts/today-build.py` parses the brief, adds the extra sources' stories (`sources/*/DATE.json`, ids 8xxxxxx, same-link/near-same-headline dupes of the brief dropped), one strata call for topic/score/duplicates (topics now include Lifestyle and Sports; his recent clicks are taste notes too) (taste: the long-term guidance from `/admin` via `GET /api/settings` + his votes/rules; `today-taste.md` only if the site was never readable), merges the Rochester file, writes `~/newsbriefs/DATE.json`, pushes it to mini `/opt/stacks/today/data/editions/`. Pings `today-edition-built`. |
| every 20 min | Mac, cron "Today: learn feedback" | `today-learn.py` turns his free-text notes into rules (one strata call) and POSTs them to `/api/rules` with the vault `today.api_token`. |
| 07:30 | Mac, cron "Morning brief" (daily since 2026-12-17) | Weather + calendar + tasks brief to his Bot Chat. |
| 07:40 | Mac, cron "Today: print paper" `~/.hermes/scripts/today-paper.py` (his asks 2026-12-18): color, up to 10 pages at 100%. Your day in labeled lines (Weather from the 07:30 brief; Schedule from Coach's EventKit `cal.py range` with start-end, free stretches and overlaps in words; To do from `apple-day-data.py` reminders; Notes = all-day items; brief paragraphs if the calendar can't be read), the site's top 5, 8 More headlines with summaries, neighborhood, events with time + ticket price (from each event page's JSON-LD, `rochester-local.py event_details`), films showing today (full details once a week, then one line), Opening soon, and a comics page: 3 comics + Calvin and Hobbes last. **No repeats:** after printing it writes `~/newsbriefs/paper/ran.json`; `today-build.py` marks `ran` on any story with the same link or a near-identical headline (Jaccard ≥0.75) printed, or in a top 5, in the last 7 days; the build and the site's top 5 skip them and the paper leaves them out (an event prints again on its own day). Prints on `Brother_HL_L3210CW_series`. PDFs in `~/newsbriefs/paper/`. Pings `today-paper-printed`. After printing it reports pages and counts to `/admin` (`POST /api/admin op=paper_run`) and pushes the PDF to mini `data/editions/paper/DATE.pdf` (served at `/paper/DATE.pdf`). |

The site itself is the mini stack `today` (stdlib Python, `/opt/stacks/today`), behind Caddy
`today.{$DOMAIN}`, LAN/tailnet only on purpose: text typed into the page reaches the bot's prompt.

## Checks

- `today-chef-recipe` (`read-31`): after 10:00 today's edition on the site has a recipe with ingredients and steps.
- `today-scorecard` (`read-32`): Paperboy's nightly scorecard reached `/admin` in the last 30 hours (`/api/settings` `scorecard`).
- `today-profile-engine` (`read-32`): the newest edition was ranked with the reader profile (80%+ of its news has `fit`), story memory checked it (`mem_checked`), and Paperboy updated the profile in the last 30 hours. Passes by itself when `engine` is `classic` on `/admin`.
- `rig-win-embed-e2e` (`read-32`, rig-windows): the `embed` lane on rig-win tells two outlets' versions of one story from a different story, and leaves the card lane loaded.
- `today-sources-fresh` (`read-30`): Paperboy's nightly run reported within 26 h; after 10:00 today's edition's
  `sources_ran` has Apple News with 1+ stories (when `apple_news` is on) and a reporter run.
- `today-edition-fresh`, `today-feedback-learning`, `today-rochester-section` (verification, domain file
  `checks.d/today.yaml`).
- `today-comics`: after 10:00 the edition has 3+ comics and the Calvin and Hobbes image loads through Caddy.
- `today-admin-settings` (`read-29`): `/admin` renders its sections, `/api/settings` carries every setting plus the
  reader profile text the morning ranking reads (the long-term guidance until read-32), and after 09:00 today's paper
  has reported back to the site.
- Healthchecks (tag `today`): `today-rochester-research`, `today-comics`, `today-edition-built`, `today-paper-printed`.
  `today-edition-built` expects its ping after **05:15** (cron `15 5 * * *` America/New_York, 4 h grace). It
  was `0 6 * * *` until 2026-12-22: the first build pings ~05:30, so on a day with no late-extras ping after
  06:00 it flipped down at 10:00 while the edition was fine.

## Common fixes

- **No edition today.** Check the 05:00 brief exists: `ls ~/newsbriefs/$(date +%F)-daily-brief.md`. If it
  does, run `python3 ~/.hermes/scripts/today-build.py` on the Mac (it is idempotent; `--force` rebuilds).
  If strata was down the page still ships, unranked, and says so.
- **Paper didn't print.** `~/.hermes/venvs/today/bin/python ~/.hermes/scripts/today-paper.py --force`
  (prints again). `--no-print` makes only the PDF. Check `lpstat -p` for a stopped printer.
- **Notes stuck "waiting to be learned".** The Mac learn job needs the rig's strata lane. Run
  `python3 ~/.hermes/scripts/today-learn.py` and read its error.
- **Rochester section empty.** `python3 ~/.hermes/profiles/rochester/scripts/rochester-local.py` and read
  the `errors` list in `~/newsbriefs/local/DATE.json`. Cinemark needs headless Chrome; its page address
  changed once (now `cinemark-tinseltown-rochester-xd-and-imax`).
- **No comics / no Calvin and Hobbes.** `~/.hermes/venvs/today/bin/python ~/.hermes/scripts/today-comics.py` and read
  `errors` in `~/newsbriefs/comics/DATE.json`. GoComics blocks plain fetches (403); the script renders the page in headless
  Chrome and reads the JSON-LD `ImageObject` named "Calvin and Hobbes - <Month D, YYYY>". Then rerun `today-build.py` (it
  merges late comics into the edition).
- **Wrong movie details.** Delete the film's row in `~/newsbriefs/local/movie-cache.json` and rerun the Rochester job. Same-
  name films: the best-known wins; an obscure older namesake of a new release gets no details rather than wrong ones.
- **Paper ran 3 pages / looks empty.** `--no-print` and look at `~/newsbriefs/paper/DATE.pdf`; the job's stdout says the
  scale and what fill it added.
- **A rule hides too much.** Remove it in "What I've learned" on the page or under Blocked on `/admin` (it stays in
  the DB, inactive; "Removed rules" on `/admin` turns it back on).
- **A setting change made things worse.** `/admin` → Change log → Undo on that line (or ask Paperboy "undo that").
- **Site down at build/print time.** `paper_rules.py` uses the last good copy in `~/newsbriefs/paperboy/settings.json`,
  then the defaults; stderr says `using cache` / `using defaults`. Nothing else is needed.
- **No Apple News stories** (`today-sources-fresh` says so). Run `~/.hermes/venvs/today/bin/python
  ~/.hermes/scripts/today-applenews.py --print` from a terminal with Full Disk Access. "no permission" = TCC (run it
  from the gateway); 0 articles with a fresh cache = macOS/News changed the record format (field 7 → 3 title, 6 time).
- **Reporter found nothing.** `~/.hermes/venvs/today/bin/python ~/.hermes/scripts/reporter.py "TOPIC"` prints what the
  two news feeds and the model kept. SearXNG's news engines are too thin for this (tested 2026-12-20); it does not use them.
- **Paperboy learned something wrong.** `/admin` → "What you want" → "What Paperboy noticed" → Remove (it never adds
  that phrase again). Topic weight it accepted: Change log → Undo.
- **Restart the site.** `ssh mini 'cd /opt/stacks/today && docker compose restart today'`. Feedback lives in
  `/opt/stacks/today/data/feedback/feedback.db` (dir owned 65534; `.env` must stay owned by btabaska).

## Admin page (2026-12-19, `read-29`)

`/admin` on the same stack, no login on purpose (LAN/tailnet only, like the rest of the site). It is the one store for
every setting; the old `~/newsbriefs/paperboy/rules.yaml` is gone (it never existed live: all defaults until then).
Sections, in a fixed order: Right now (edition, paper, waiting notes, today's PDF), Suggestions, Long-term guidance,
Blocked, Boosts and topic weights, The printed paper, The front page, Metrics (14 days, day by day and by source),
Your notes, Change log (with Undo on settings changes), For Paperboy and scripts.

- **Storage:** new tables in `feedback.db`: `settings` (key → JSON), `guidance` (text, priority high/normal/low/avoid,
  optional end date), `suggestions` (fixed key, so a dismissed one never returns), `changes` (who/what/before/after),
  `paper_runs`; `rules.amount` for boost rules. Created on first start, no migration step.
- **Settings:** the 8 printed-paper keys from before plus `top_per_topic` (default 2), `shown_per_topic` (6),
  `shown_min_score` (5) and `topic_weights` (topic → -3..+3). Validation is duplicated in `app.py check_setting`
  and `paper_rules.check` (keep them in step).
- **Ranking at render time:** `view()` adds the topic weight and any matching boost rule (+1..+5) to each story score
  (`model_score` keeps the original, `adjust` says why) and picks the top 5 by that score, the build's order breaking
  ties. With no weights or boosts this gives exactly the old top 5 (checked on 12-17..12-19). The paper gets the same
  top 5 through `/api/edition/DATE`, so an admin change reaches the next paper with no rebuild.
- **Long-term guidance** replaces `today-taste.md` as the ranking prompt's taste notes (`GET /api/settings` → `taste`);
  seeded 2026-12-19 from that file's 7 lines.
- **Suggestions** come from the site itself (`auto_suggest`, last 30 days: a source with 3+ less/blocks and no
  "more"; a name in 2+ disliked headlines that is not in his likes or guidance; a topic whose net votes reach ±4,
  once a month; a note the learn job ignored; guidance that just ended) and from Paperboy (`paperboy.py suggest`).
  Accept runs the stored action through the same code path as the forms.
- **API:** `GET /api/settings`, `GET /api/metrics?days=N`; `POST /api/admin {"op", "by", ...}` with the bearer
  token. Ops: set, undo, weight, guide_add/edit/renew/off/on, block_add, boost_add, rule_edit/off/on, note_retry,
  suggest, accept (optionally `instead` + `how`), dismiss, paper_run (+ `settings_from`); since `read-30` also
  interests_set, interest_add, interest_off (`refuse`), editor_run.

## Autonomy, interests, the reporter and Apple News (2026-12-20, `read-30`)

His ask: Paperboy acts on suggestions instead of reporting them, the paper learns what he likes and highlights it,
the full scrape stays on the site, a free-text "more of / less of" at the top of `/admin`, a Reporter bot for any
topic's last 24 hours, and Apple News in the mix.

- **Interests** (`interests` table): his own lists (owner `you`, ±2 points, set from the two boxes at the top of
  `/admin`, op `interests_set`) and Paperboy's (owner `Paperboy`, ±1, 30 days, renewed while evidence lasts, at most 15,
  op `interest_add`). A phrase matches whole words in headline/summary/section/beat (plural s ok) or the story's
  whole topic or source name ("sports" = the Sports topic). At most two interests count per story. He removes one of
  Paperboy's → `refused`, never re-added; his own phrase ends Paperboy's copy. Paperboy can't add a whole topic name.
  `more`/`less` rules that have words or topics now also move stories ±2 (rule 3 "Fewer stories about sports" got
  topic Sports on 2026-12-20, from his own note).
- **"Less like this" = that one story** (his call, 2026-12-20: "heroes can mean a lot, words have multiple meanings…
  Sometimes it just means less like that story"). Two votes on Legend of Heroes stories had become a site suggestion
  "Hide stories about Heroes?" (`names_in` on downvoted headlines), which the nightly turned into a Paperboy skip that
  sank every "Legend of Heroes" (Trails) story. Now: votes only reach the morning ranking as examples ("each vote is
  about that one story… do not lower a story just because it shares a word, a series, a person or a company") and
  the net-topic weight suggestion. Paperboy's interests **match no words** in `view()`: they go to the ranking via
  `taste_text` with their `why` (what the thing is + the evidence), so the model reads meaning. Only his own more/less
  lists word-match.
- **Blocks stay, but only with his reason** (same day: "I still don't want stories about Jesus, Sports, Church, Mega
  Man... ever... but don't block without me giving a reason"). The site's Block button: with a reason → note → the
  learn job makes a hide rule; without one → only that story is hidden. `auto_suggest` makes **no** hide/mute
  suggestions any more (`names_in`/`STOPCAPS` removed), Paperboy learns **likes only** (`notice --skip` removed), and
  hide rules match plurals ("church" hides "churches"). Same day: rule 3 "Fewer stories about sports" → off, rule 7
  hide topic Sports; rule 4 keywords church/churches/Jesus.
- **Hide word rules also drop films** (2026-12-21): "Zero A.D.: The Birth of Christ" printed under At the movies
  despite the Jesus rule, because rules only filtered stories. `view()` now filters `movies` (title + overview) by
  every hide rule with keywords; the paper reads movies from the same view. Rule 4 also got "Christ".
- **2026-12-21 follow-ups (his "implement all 3"):**
  - At most `REPORTER_TOP` = 2 of the top 5 come from the reporter (`extra == 'the reporter'`, in `view()`): it
    searches his likes, so on 12-21 it took 3 of 5.
  - `today-applenews.py` leaves out what his hide rules would hide before saving (`blocked_by`, same matching as the
    site: words, publisher as source, topic via the article's Apple News topic tags, link path or publisher name) and
    records `blocked: N` in the file. Apple's own section ids have no name in `tag-record-source`;
    `SECTIONS` maps `Tq5gNzkiIEeq3fy5yjOiBJQ` = Sports (all 17 articles with it were sports). 12-21 cache: 10 of 27
    left out, all sports. If a sports story slips through again, look for a new section id.
  - `/admin` "What Paperboy noticed" lists newest first, with "added DATE" and **New this week** on the last 7 days.
- **Clicks:** every headline links to `/go/DATE/ID`, which records a click (`clicks` table, one per story per 10
  min) and 302s to the story. Clicks feed the ranking prompt, the nightly learning and `/admin` metrics.
- **Why it is here:** each top 5 story whose score was moved says how (`adjust`), on the site.
- **Admin additions:** "What you want" (top), "What Paperboy did on its own" under Right now (`editor_runs`), the
  morning build's and the printer's settings source (`settings_from`: site / cache / defaults, a warning when not site),
  extra-source counts, `reporter_max` + `apple_news` on the front-page form, rules with no words say so, clicks in metrics.
  `HEAD /paper/DATE.pdf` and `/d/DATE` answer 200 when they exist.
- **Paperboy's chat writes** (`paperboy.py`): `research`, `more`, `less`, `forget`, `notice`, `guide`, `guide-off`,
  `weight`, `accept`, `dismiss` apply at once (logged as by Paperboy). `block`, `note`, `rule-off`, `set`, `undo`,
  `desk` still go through the confirm gate (they hide stories or change printing).
- **Reporter bot:** Hermes profile `reporter` (cloned from naturalist: passive, strata, NVLD reminder allowing story
  lists; denies `--save` and `newsbriefs/sources` so its chat is read-only). Skill `reporter-desk`.
- **Extra sources format:** `~/newsbriefs/sources/<name>/DATE.json` `{source, ran_at, items: [{title, summary, url,
  publisher, when, beat?, score?}]}` via `paper_rules.write_source`. Unlike reporter desks (`inbox/`, own section, no
  top 5), these join the news, get a topic and score, and can reach the top 5. A late file (Paperboy's daytime
  `research`) is ranked on its own and appended; existing stories keep ids and scores.
- **Paper:** a film at The Little with no showing today stays off once its details printed (his ask 2026-12-20);
  one never described prints with "not today; next showing ...". `paper_run` now carries `top` and `settings_from`.

## Taste-engine rebuild (2026-12-22, `read-32`)

His ask: "propose a full reimagining of the recommendation engine ... the researchers are not learning well enough from
what I want". Proposal (one shared, editable reader profile; story memory; small-batch interest matching; scorecard;
six steps, each side by side before it goes live on his yes): https://claude.ai/artifact/GTEHXNCvTrtvS9CFQ9idwT.
His decisions: **all inference on rig-win** (embeddings too); long-term guidance folds into the profile as his pinned
lines; one "Something new" exploration slot in the top 5; no story numbers on the paper for now.

- **Step 1, measuring (done 2026-12-22).** Nothing he sees changed.
  - The site records each story's first place shown (`shown` table: `top`, `hood`, `section` with rank), written by
    `render()` (`record_shown`); `/api/feedback` returns it as `shown` (60 days).
  - The paper's ledger rows (`ran.json`) now carry the edition's story id (`sid`); older rows are matched by headline.
  - `~/.hermes/scripts/paper_score.py` (no model calls) grades each day: liked or opened news stories, how many were
    in the top 5 (printed, else the build's), how many were ranked in the bottom half, the median rank share, disliked
    stories in the top 5, printed stories that repeat a link or headline from the week before (only exact repeats
    until story memory). Most votes come from what he saw first, so the numbers favor whatever ranking made the
    page: they are for the trend and for comparing a new ranking on the same days (`score(days, rank=...)`).
  - Paperboy's 03:58 run posts it (`op=scorecard`, table `scorecards`); `/admin` shows "How well the paper picks
    your stories" under Paperboy's report; `/api/settings` has `scorecard`.
  - First scorecard (Dec 17-21): 48 liked or opened, 10 in the top 5, median rank share 26%, 10 in the bottom half,
    2 disliked stories in a top 5, 0 exact repeats (Lake America still ran 3 days: the step 2 case).
- **Embeddings lane (live 2026-12-23).** llama-swap lane `embed` on rig-win: Qwen3-Embedding-0.6B Q8_0
  (`C:/llm/models/qwen3-embed/`, sha256 06507c7b…c3e439) on llama.cpp b13083 with `--device none -ngl 0` and
  `CUDA_VISIBLE_DEVICES=-1` (the build carries CUDA; without both it opens a context on the card). Its own group
  `embed` (`swap: false, exclusive: false, persistent: true`), so it runs beside `strata`/fn-basalt and never unloads
  it. 105 stories in 14 s, ~2 GB RAM, 1024 dims. Check `rig-win-embed-e2e` (same-news pair 0.93 vs different 0.60,
  and the card lane unchanged).
- **Step 2, story memory (live 2026-12-23).** `~/.hermes/scripts/story_memory.py`. Fingerprints are cached in
  `~/newsbriefs/memory/vectors.sqlite` (instruction prefix on every text). Each story is paired with the 2 closest
  stories that ran in the 7 days before (printed, or in a top 5). Pairs at 0.80 or closer go to strata, 30 a call:
  repeat, new development, or different. 0.97 or closer is a repeat without asking (it once called a reprint "new").
  Same-day duplicates: pairs at 0.85+ get a "same event?" call, then union-find; the lead is a publisher over a forum.
  - Tuning (Dec 17-22): real repeats 0.85+, the Lake America re-reports 0.91-0.97, same-topic game news 0.70-0.80,
    Lux Lounge "seek tips" vs "reopening date" 0.745 (different, correctly not asked).
  - Back-test (Dec 17-23): it caught Lake America on Dec 20, 21 and 22, Lux Lounge on Dec 22 and the meeting
    listings reprinted daily, and passed "Yonkers withdraws FOIL lawsuit" and "Govee fixed the flaw" as real news.
    32 repeats found, 6 of them printed; the old check caught 21.
  - The build calls `mark()` after the merges, so the neighborhood is checked too (Lake America printed there):
    `repeat_of` → `mark_ran` sets `ran`, which keeps it off the top 5 and the paper. `update_of` → "Update:" on the
    site and the paper, and "New since … ran on …" under a top story. Verdicts: `~/newsbriefs/memory/DATE.live.json`.
- **Step 3, the reader profile (live 2026-12-23).** Site table `profile`, shown on `/admin#profile` ("Your reader
  profile"), returned as `profile` by `/api/settings`. The first request after the deploy moved his 7 guidance lines
  in as his own lines (`migrate_profile`, settings key `profile_migrated`; guidance rows turned off, Paperboy's
  single-word likes ended; both stay in the database). Ops: `profile_add`, `profile_edit` (an edit makes the line
  his), `profile_off`/`profile_on` (removing one of Paperboy's refuses it for good), `profile_put` (Paperboy's
  nightly set: replaces its own lines; on his lines only evidence, strength, conflict and empty search questions).
  `guide_add` now adds a profile line. `taste_text` (what the reporter, Chef and the classic ranking read) is the
  profile plus his "more of"/"less of" lists.
  - `~/.hermes/scripts/taste.py draft()`, run by Paperboy at 03:58 (`--draft [--dry-run]` by hand; a dry run writes
    `~/newsbriefs/memory/profile-draft.json`): one strata call sorts 120 days of likes, opens and "less like this"
    votes onto the lines and drafts Paperboy's own (each needs 2 real stories; a "less of" line needs 3 dislikes).
    Strength is counted: like 2, open 1, dislike 1 against, a shown-and-skipped story 0.1 against, 45-day half-life.
    Conflicts are counted too: each dislike goes to the closest line by meaning, and 2+ on one of his own "more of"
    lines gets a note (the Trails case). Model-written conflicts were noise (one on every line) and were dropped.
  - First profile (Dec 23): his 7 lines plus Paperboy's "Power held to account in US politics", two Rochester lines
    (civic, culture and small businesses), weather alerts, culture with substance, tech platform accountability, and
    a "less of" line for routine game and trailer hype (14 dislikes). His Apple line has strength 39 (10 dislikes).
- **Step 4, the ranking (live 2026-12-23).** `taste.rank()`: about 30 stories a strata call. Each story gets a
  topic, its profile line (or none), fit (strong, partial, none) and size (big, normal, minor). The two closest
  lines by fingerprint are given as a hint. Score = 2 + 5 × fit × (0.6 + 0.4 × strength) + 3 × size. A "less of"
  line subtracts 3 × fit instead. His own lines count at least strength 0.6.
  - `taste.pick()`: highest first; at most 2 per profile line (`INTEREST_TOP`, also in the site's `view()`) and
    `top_per_topic` per topic; nothing that ran. Slot 5 is "Something new": Thompson sampling (seeded by the date)
    over lines with under 5 pieces of evidence, taking the best story with fit and score 5+. The edition stores
    `explore`; `view()` keeps it in the last slot unless it was hidden or scored under 5. Labels appear on the site
    ("Why it is here: Something new …" / "It fits your profile line …") and on the paper.
  - Setting `engine` on `/admin#front`: `profile` (default) or `classic`, the old one call. The build falls back to
    classic by itself if the profile ranking fails or leaves over a third of the stories unranked.
  - Check `today-profile-engine`: 80%+ of the newest edition's news ranked by the profile, story memory ran, and
    the profile was updated in the last 30 h.
- **Step 5, researchers (live 2026-12-23).** `paper_rules.beats()`: his own "more of" list, then one search
  question from each profile line, strongest first, taking turns by day (never a bare name: "veto override", not
  "Trump"). The Rochester bot's neighborhood prompt gets the profile lines. Chef and the reporter's scoring read
  `taste_text`, which is now the profile. Apple News stories go through the same ranking.
- Step 6 (story numbers on the paper) skipped, his decision.

### 2026-12-24 fixes (his bug report: a half-page "hallucination" under the #1 story; "I don't see any changes")
- **The #1 story's long text was not made up.** It was the brief's closing run notes ("62 items from 10 sources (0
  failed)... Filtered out: ..."). `today-build.py parse()` had no stop for them, so they joined the summary of the
  brief's last story, every day since at least 12-17. On 12-24 that story was a ResetEra inflation thread, and the
  notes named Zelda and Final Fantasy, so the site's word match on his "more of" list gave it +4 and made it #1. Now
  a `---` line, `N items from N sources` (bold or not) or `Filtered out:` ends the stories. The check
  `today-profile-engine` fails if those notes are in any story again.
- **His own more/less lists never reached the profile ranking.** `taste.rank()` loaded them and never put them in
  the prompt; they only word-matched on the site (+2 each), which flooded the top 5 with any story that said
  "Nintendo" or "Apple". Now the prompt lists them and the model answers `named` / `named_less` by meaning;
  `view()` does no word matching for a profile edition (`ed.engine == 'profile'`), only for classic.
- **One line per story let a Paperboy "less of" line beat his own.** The model put 11 Zelda, Final Fantasy and
  Pokemon stories the reporter found for him on "Routine game and entertainment trailer hype", score 1.0. The model
  now answers `line` (a "more of" line) and `less` / `less_fit` (a "less of" line) separately. Score =
  2 + 5 × fit × (0.6 + 0.4 × strength) [or 4.8 for a named thing, `NAMED_STRENGTH` 0.9] + 3 × size − penalty,
  penalty = 3 × less_fit × (1 − the less line's strength) (his own less lines at least 0.6 sure), halved when the
  story is a named thing of his and the less line is Paperboy's, and at least 3 for a `named_less`. A less line's
  strength is "how much he still reads these", so 0.1 = 90% sure he skips them.
- **Local news.** The ranking answers `local` (Rochester, Monroe County, Finger Lakes, Western NY, or a weather or
  safety warning covering it), and a Western NY storm, flood or wind warning is always "big". Setting
  `local_weight` (default 3, 0-6, `/admin#front`) is added at render; local news has its own top 5 group
  (`LOCAL`, `top_per_topic` of them) instead of its topic's. The 12-24 Hochul "2 feet of snow" story had lost its
  World & Politics slot to two 9.9s. The Rochester bot's own items (topic Rochester) still stay in their sections.
- **The reporter only ever searched the first 8 things on his list** (`reporter_max` 8; he added 30 on 12-23).
  `beats()` now alternates his list and the profile questions, both rotating by day: everything comes round in
  about a week.
- **Weather warnings on page 1.** `today-paper.py weather_alerts()` reads api.weather.gov active alerts for
  `NWS_POINT` (14620) at print time and prints each as "Warning: event, when. what." under Weather. It skips
  quietly when the service is down. The 12-24 Winter Weather Advisory (issued 02:16) had not been on the paper.
- Rule 8 ("fewer stories about shonen anime") carried topic Culture from his note's "in the culture section", so
  every Culture story got −2. Now keywords only.

### 2026-12-26 editing round (his feedback on the 12-26 paper: "the quality of the paper needs some editorial support")
- **Which model.** Until 12-26 every paper call (ranking, duplicates, story memory, editor, Paperboy's nightly
  draft, the weekend Your day) went to llama-swap `strata` = `fn-basalt` (Basalt Flash Next). Now the site setting
  `model` (/admin#front, "The model that edits the paper", glimmer or fn-basalt, default glimmer; validated in
  app.py and paper_rules.py) picks the lane through `today-build.model()`; `TODAY_MODEL=<lane>` overrides it for
  one run. The reporter (`reporter.py`) still calls `strata`.
- **A/B on the 12-26 stories** (same code, PAUSE 45, both from cold): fn-basalt 391 s, Glimmer 280 s. Both held
  the car-theft story, folded the Finland pair and three storm takes, and cut Arkansas and the Kyiv strike.
  fn-basalt kept the Christmas-Day storm story as #1 (not `stale`) and marked an anime story `abroad`; Glimmer
  held the storm story as stale and kept anime as culture, but lifted phone how-tos (fixed for both: how-tos are
  "minor", and the editor cuts them as fluff). Mean score difference 0.82. Glimmer once returned an empty editor
  reply: `llm_json` retries an empty reply once. The editor first cut 17 (science and AI as "unrelated"); it may
  now cut only the listed kinds (crime, somewhere else, foreign war, old news, fluff, sports, less of).
- **Crime, stale, elsewhere, abroad.** `taste.rank()` now tells the model where he lives and today's date, passes
  each story's publish time, and asks four more answers. `crime` (street crime, police, trials of ordinary people;
  not politicians or companies) and `stale` (a forecast, warning or preview for a day already past) set
  `s['hold']`: held stories never reach the top 5 or the paper, and the site files them under Hidden with the
  reason (`HOLD` in taste.py and app.py). `elsewhere` (one other US place's local news: the Arkansas bar-exam
  lawsuit) and `abroad` (another country's events without the US in them: Kyiv strikes, Finland's airspace) set
  `s['away']`: −3 / −2 (`AWAY`), size capped at normal, never `local_news`. A story on his own "less of" list never
  gets `local_news` either (a Bills watch-party story tagged Culture reached the top 5 on +3 local). The 12-26 #5 "Man steals car with 2
  children inside" was a 3.8 lifted by +3 local into the local group's slot.
- **Same news, one story.** `story_memory.DUP_ASK` 0.85 → 0.78 (four takes on the Christmas storm sat at 0.82-0.84)
  and the same-day prompt now counts one running story told again (the next update on one storm, a second Finland
  airspace incident in the same week) as the same. The two Finland stories were 0.894, asked, and answered
  "different events" under the old wording.
- **The editor pass.** `taste.edit()` (build step `editor()`, after story memory and `mark_ran`, before `pick()`):
  one call reads the `EDIT_POOL` 36 stories most likely to print and returns `same` groups (folded into the first,
  `dup_by: editor`, other outlets in `also`) and `cut` with a reason (`editor_cut`): crime, other places' local
  news, foreign wars without the US, stale news, fluff. Cut stories stay on the site but never make the top 5
  (`view()` fits) or the paper (`plan_for`). `edited` marks what it read, so a late merge only calls it again when
  a new story reaches the pool. A failed call is logged and the paper prints without it.
- **QR codes.** Each top 5 story, More headline and neighborhood item prints a QR code (`story_qr`) for
  `today.tabaska.us/s/DATE/ID`, the story's own page (`render_story`): whole summary, "Read the full story at
  SOURCE" (through `/go`, so the click counts), why it ran, other outlets, More / Less / Block. Votes there come
  back to that page (`back`, only accepted when it names the same story). A merged duplicate's id shows its lead.
  The paper's meta line now says "Also covered by ..." for folded stories.
- **Recipe on one page.** The recipe prints on a page of its own (`.recipe` breaks before and after) after In brief;
  `recipe_fit()` renders it alone at `RECIPE_SCALES` (1.0 down to 0.64 of the paper's type, ingredients in two
  columns from 0.82) and keeps the largest that is one page.
- **Notes.** All-day calendar items matching `AWAY` (OOO, out of office, time off, PTO, vacation, day off) are
  dropped; there were a dozen coworkers' OOO days on 12-26. A 00:00-23:59 item is an all-day note (Kwanzaa
  printed as ":00–23:59" in Schedule; `clock()` replaces `lstrip('0')`).
- Check `today-profile-engine` now also fails on a held or cut story in the top 5, or when the first top story's
  `/s/` page does not load; it prints held= cut=.

### 2026-12-27: Glimmer 1.5 uncensored and the house style (his ask: "the tone comes across as a newspaper editor")
- **Model.** Every paper call uses the `/admin#front` setting `model`, now `glimmer-u` (Glimmer 1.5 uncensored, the
  OS-Software Heretic INT4 Q4_K with Meta's DFlash-2 drafter; lane facts in `runbooks/basalt-lanes.md`). `glimmer`
  and `fn-basalt` stay as choices to switch back. `reporter.py` and the naturalist note used to hard-wire `strata`;
  they read the setting now too. The five bots' Hermes chat model (`paperboy`, `reporter`, `chef`, `rochester`,
  `naturalist` config.yaml) is `glimmer-u` at 262144 context, `strata` still listed; vision stays `q4u`. The default
  profile's 05:00 "Blog Updates" job (the summaries the site reads) is pinned to `glimmer-u` (`hermes cron edit
  --model`); his own Desktop chat model is untouched. Calls that run at the lane's high effort got `max_tokens`
  16000 (glimmer-u can think 4000+ tokens before a long answer).
- **House style.** `~/.hermes/scripts/house_style.py` `STYLE` is the paper's voice (plain, exact, third person for
  news, claims attributed, no hype words, no exclamation marks, no teasers). It is read into the reporter, Rochester
  (events "why" = listings style, neighborhood summary = local news brief), naturalist (outdoors column, not
  poetry), Chef's pick line (food editor's note) and the copy desk; `daily-news-brief/references/brief-spec.md` has
  a matching "Voice" section; each paper bot's SOUL.md names its newspaper role (editor, wire reporter, food
  editor, local editor, outdoors columnist) under HOW YOU TALK. Change the voice in house_style.py, not per prompt.
- **Copy desk.** `today-paper.py copy_desk()` runs once after `plan_for`: one call (effort low) over every headline
  and summary that will print; it rewords only teasers, first-person lines, pull quotes, forum titles and site tags
  (`| Exclusive`), headlines in sentence case. `faithful()` drops any rewrite with a number or capitalized name the
  original lacks, or under 60% of its word stems in the original; the outlet's words print then (logged
  `[paper] copy desk: kept the original ...`). The rewrite lives only in `copy_headline` / `copy_summary` for the
  render: ran.json, the site and story memory keep the outlet's headline. Model down = originals print. It also
  cuts summaries over ~45 words to the sentences that carry the news (serial numbers, addresses, long quotes go;
  on 12-26 that let 17 More headlines fit instead of 13) and attributes opinion pieces to the outlet's writer.
  `SITE_TAG` strips "| Exclusive", "| Official Trailer" and the like in code, whatever the model returns. The
  guard has caught a rewrite returned on the wrong row (12-27 test: the NAS story's text on the AI story).
- Rochester: a recurring event (the same title on two dates) is picked once, on its soonest date. Chef's `why`
  must give the practical reason (quick, one pot, make-ahead), never just the name and the day.
- Previews: `TODAY_PAPER_DIR=<scratch> today-paper.py --no-print` writes the PDF there and leaves the real one alone.

## Chef and same-news repeats (2026-12-21, `read-31`)

His asks: "a new bot ... called Chef that goes out and looks for recipes using Apple News (Serious Eats) and includes
at least 1 recipe a day", and "the same story (Lake America lawsuit) has run in the top 5 for the last 3 days".

- **Chef** (Hermes profile `chef`, cloned from reporter: passive, read-only chat, denies `--save` and
  `newsbriefs/chef`; skill `chef-desk`). Engine `~/.hermes/scripts/chef.py`: `--daily [--save]`, `--find WORDS`,
  `--show URL`, `--today`.
  - News only caches what it has shown: before opening the channel the cache held 6 Serious Eats articles and no
    recipes; a minute or two after, 19 recipes from the last two weeks. So the morning run opens the channel first.
  - seriouseats.com returns 402 to scripts; headless Chrome (`--dump-dom`) loads the sitemap (`sitemap_1.xml`,
    cached a day as `sitemap.json`, recipe URLs only) and recipe pages. One page load can hang: 120 s timeout, next pick.
  - The edition gets `recipes` (`merge_chef`); `view()` drops any whose title, summary or ingredients hit a hide
    word rule. Site: "Recipe of the day" before Comics (first in full, the rest as a line). Paper: the first in full
    (section `recipe`, skippable on `/admin`), ledger kind `recipe`.
  - `today-applenews.py` skips Serious Eats (Chef's) so a recipe does not also land in Lifestyle.
- **Same-news repeats.** `same_story` only matched a link or a near-identical headline (Jaccard ≥ 0.75), so the
  lawsuit came back each day from another outlet (12-19 and 12-20 in Your neighborhood, 12-21 in the top 5 via the
  reporter). Now:
  - `classify` gets `ran_list(prior)` (what printed as top, news or hood in `repeat_days`, newest first, ≤ 80) and
    returns `repeats: [[id, "rN"]]` for the same news event in other words, unless there is a real new development.
    `apply` stores `repeat_of`; `mark_ran` treats it like a same-story hit, so the story stays out of the top 5 and the
    paper but stays on the site. The late path passes `ran_before` too.
  - The Rochester bot's neighborhood prompt gets "C) Already in his paper this week" from `ran.json`
    (`already_ran`). Test for 12-22: 11 Lake America candidates, none picked.

## Paperboy (editor bot, 2026-12-18)

Hermes profile `paperboy` (passive, reply-only, no cron; same hardening as the 2026-12-17 roster plus denies on
`rules.yaml`, `ran.json`, the inbox, `--apply`, the site's `/api/*` write routes and printing). The morning scripts
still build and print; Paperboy owns the rules and explains the paper in chat.

- **Rules:** stored on `/admin` (above) and read through `~/.hermes/scripts/paper_rules.py` (`load()`, `taste()`,
  cache in `~/newsbriefs/paperboy/settings.json`; defaults = behavior before Paperboy; bad values fall back to the
  default). Writes go through `paper_rules.admin(op, ...)`; the site's change log is the undo history.
- **Tool:** `profiles/paperboy/skills/paperboy-editor/scripts/paperboy.py` — reads: `today`, `why` (now also says
  which topic weight or boost moved a story), `week`, `rules`, `desks`, `schema`, `admin`, `metrics`; writes (dry run
  unless `--apply`): `set`, `undo`, `desk`, `note`, `rule-off`, `guide`, `guide-off`, `block`, `weight`, `accept`,
  `dismiss`. Writes run only through `confirm_gate.py` verbs `paper-rule`, `paper-undo`, `desk-setting`, `site-note`,
  `site-rule-off`, `site-guidance`, `site-guidance-off`, `site-block`, `topic-weight`, `suggestion-accept`,
  `suggestion-dismiss` after his yes in Paperboy's chat. The one ungated write is `suggest` (it only leaves a
  suggestion on `/admin`; nothing changes until he accepts it). Tests: `TODAY_API`, `TODAY_API_TOKEN` and
  `PAPER_RULES_CACHE` point the tool and `paper_rules.py` at a local copy of the site.
- **Site API (bearer `today.api_token`):** `POST /api/note {"text"}` (same as the page's note box; the 20-min learn
  job turns it into a rule) and `POST /api/ruleoff {"rule": N}`.
- **Reporter desks:** any overnight bot writes `~/newsbriefs/inbox/<desk>/YYYY-MM-DD.json`
  (`{"desk", "built_at", "items": [{"title", "summary", "url", "score" 1-10, "when"?, "kind"?}]}`, schema in
  `paper_rules.py`). `today-build.py merge_desks` makes each desk its own topic on the site (after the news topics,
  late reports re-merge) and the paper prints its best `desks.<name>.max` (default 5) items in its own section.
  Desk stories carry `no_top` and stay out of the top 5 unless rules set `top: true`.
- **Evals:** cases B1-B7 and reporter P1-P2 in `~/.hermes/scripts/bot-evals/run_evals.py`. Paperboy cases snapshot
  the live `/admin` first and turn off whatever the case added (interests, guidance, topic weights) afterwards.
- **Superseded 2026-12-20:** the gate verbs `site-guidance`, `site-guidance-off`, `topic-weight`, `suggestion-accept`,
  `suggestion-dismiss` are gone (those writes are Paperboy's own now, see above); `site-block` stays.

### Hardening from the 2026-12-18 full re-run (monitor findings)
- Your day reads the calendar through the signed `~/.hermes/apps/eventkit-today.app` (holds the Calendar TCC grant
  under cron), falling back to the eventkit venv python.
- `today-build.py` takes `~/newsbriefs/.today-build.lock` (a cron build and a forced build once both pushed); the
  build cron now runs `*/15 5-11` so a late Blog Updates still gets an edition.
- Same-day reruns: Rochester keeps today's own neighborhood picks, comics may re-pick today's strips (`src` field),
  comic files are named `<series>-<hash>` (a rerun never overwrites a live image), `ran.json` reprints merge.
- Paper: desk items never double as More headlines; a film at both theaters is one entry with both; "Opening
  soon" prints before the film details; bad `rules.yaml` content falls back to defaults.

## Overnight order and locks (his ask 2026-12-18: nothing may clobber anything)

| Time | Job | Writes | Guard |
|------|-----|--------|-------|
| 02:00 | Homelab: nightly report (homelab profile, his call) | Bot Chat | read-only fleet probes (≤5 min); shares no files with the paper chain |
| 03:30 | Hermes config snapshot | hermes-config repo | reads only |
| 04:00 | Plex arrivals | Bot Chat | — |
| 04:05 | Naturalist: daily note (naturalist profile, `profiles/naturalist/scripts/naturalist-daily.py`) | `~/newsbriefs/nature/DATE.json` | tmp + rename |
| 04:15 | Rochester: daily research | `~/newsbriefs/local/DATE.json`, event/movie caches | tmp + rename; same-day rerun keeps its own picks |
| 04:30 | Today: comics | `~/newsbriefs/comics/DATE*` → mini | tmp + rename; `<series>-<hash>` image names |
| 04:50 | Chef: recipe of the day (chef profile) | `~/newsbriefs/chef/DATE.json`, `history.json`, `sitemap.json` | runs after Apple News (04:40) has relaunched News; a late file re-merges |
| 05:00 | Blog Updates (agent) | `~/newsbriefs/DATE-daily-brief.md` | build waits until the brief is 3 min unchanged |
| 05:00–11:45 /15 | Today: build edition | `~/newsbriefs/DATE.json` → mini | `~/newsbriefs/.today-build.lock` (flock) |
| every 20 min | Today: learn feedback (`today-build.py --learn`) | site rules (API) | same lock |
| 07:30 | Morning brief | Bot Chat | — |
| 07:40 | Today: print paper | PDF, printer, `paper/ran.json` | waits ≤10 min for the 07:30 brief; takes the build lock and waits ≤30 min for a current edition (cron script limit is 1 h) |

The Naturalist note: Open-Meteo (daylight, forecast, snow depth), iNaturalist species counts within 8 km of Cobbs Hill
(14 days, research grade), astral (solstice/day length); one strata call, plain fallback. It prints under Weather as
"The world around you" and shows on the site above the top 5 (`nature` in the edition). Healthchecks `today-nature`
(vault `healthchecks.today_nature_ping_url`); verification check `today-nature`.
