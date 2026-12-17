# today.tabaska.us — personal daily newspaper

Brandon's daily front page (built 2026-12-17, tracker `read-28`). One reading column, same order
every day (he has NVLD): Top 5 news, Around Rochester (events + movies), news by topic, what was
blocked or hidden, and "What I've learned" (his rules). A one or two page paper prints at 07:40.

## Daily timeline (America/New_York)

| Time | Where | What |
|---|---|---|
| 04:15 | Mac, Hermes `rochester` profile, cron "Rochester: daily research" | `~/.hermes/profiles/rochester/scripts/rochester-local.py` fetches Strong Museum + Eventbrite events (35 mi of downtown), SearXNG snippets, The Little (now playing), Cinemark Tinseltown (today's showtimes, headless Chrome) and Box Office Mojo's US calendar ("Opening this week", wide releases + up to 4 limited; his fallback if Tinseltown breaks). Event days/times are computed from the listing, never written by the model; search-snippet picks are labeled "check the listing" and never printed. One strata call picks events. Writes `~/newsbriefs/local/DATE.json`. Pings Healthchecks `today-rochester-research`. |
| 05:00 | Mac, Hermes default, cron "Blog Updates" | The news brief (daily-news-brief skill) writes `~/newsbriefs/DATE-daily-brief.md`. Its chat reply is only 3 headlines + a pointer to the site. |
| 05:15–09:45 every 15 min | Mac, cron "Today: build edition" | `~/.hermes/scripts/today-build.py` parses the brief, one strata call for topic/score/duplicates (taste: `today-taste.md` + his votes/rules), merges the Rochester file, writes `~/newsbriefs/DATE.json`, pushes it to mini `/opt/stacks/today/data/editions/`. Pings `today-edition-built`. |
| every 20 min | Mac, cron "Today: learn feedback" | `today-learn.py` turns his free-text notes into rules (one strata call) and POSTs them to `/api/rules` with the vault `today.api_token`. |
| 07:30 | Mac, cron "Morning brief" (daily since 2026-12-17) | Weather + calendar + tasks brief to his Bot Chat. |
| 07:40 | Mac, cron "Today: print paper" (interpreter `~/.hermes/venvs/today/bin/python`) | `~/.hermes/scripts/today-paper.py`: the 07:30 brief + the site's feedback-applied top 5 + Around Rochester + QR. One page if it fits at ≥90% size, never more than two. Prints black-only on `Brother_HL_L3210CW_series`. PDFs in `~/newsbriefs/paper/`. Pings `today-paper-printed`. |

The site itself is the mini stack `today` (stdlib Python, `/opt/stacks/today`), behind Caddy
`today.{$DOMAIN}`, LAN/tailnet only on purpose: text typed into the page reaches the bot's prompt.

## Checks

- `today-edition-fresh`, `today-feedback-learning`, `today-rochester-section` (verification, domain file
  `checks.d/today.yaml`).
- Healthchecks (tag `today`): `today-rochester-research`, `today-edition-built`, `today-paper-printed`.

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
- **A rule hides too much.** Remove it in "What I've learned" on the page (it stays in the DB, inactive).
- **Restart the site.** `ssh mini 'cd /opt/stacks/today && docker compose restart today'`. Feedback lives in
  `/opt/stacks/today/data/feedback/feedback.db` (dir owned 65534; `.env` must stay owned by btabaska).
