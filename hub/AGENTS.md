# Working in hub/

`hub/` is the Hub's program apart from the Scraper service (`scraper/`): Scraper control's
intake (the daemon's inbox of the Scraper's drop files, which posts the Scraper's Paddy prices
on to Render, and its tipster-mailbox poll), HubAI's side (escalations, the Finder CLI and the
reading of AW 26's slip photos), the placement engine the Bet Placer starts from with its first
stage (the 2-Up reader, dry-run), the live dogs service, and the Console. It runs on Callum's box, never on Render,
and is not part of the Render deploy (`.github/workflows/hub-tests.yml` only tests it).
`docs/decisions.md` is read first and wins; the repo's `CLAUDE.md` applies here too. Read this
directory's `README.md` before changing anything, and `PROTOCOL.md` before touching the drop
files.

## Rules

- **`hub/` never loads a page.** Every page load is the Scraper service's (Betfair for live dogs
  excepted: the Betfair reader, `dogsreader/`, a service of its own; the register, 2 Dec 2026); Finder's sources are
  Scraper targets (`site = "generic"`) and reach `hub/` as drop files under `<scraper data>/hub/`.
  `hub/` has no browser and no budget. Bookie Bashing is not a Finder source; the Scraper's
  Bookie Bashing jobs (`bb-saves` and any Callum adds) are jobs like any other.
- **Email tipsters are polled here** (`mail.py`: one IMAP mailbox, `PUNTMORE_IMAP_*`; senders and
  parsers in `data/tipsters.toml`), never by Render and never by the Scraper. A parser never
  guesses: one that cannot read an email returns nothing and the tipster is escalated.
- **Tips go to Finder over HTTP only**: HubAI posts them with `puntmore finder post` on the
  ingest key; tips on Finder are Callum's only, never offered to a third party.
- **The drop files are `PROTOCOL.md` + `schemas/protocol.schema.json`**: three types,
  `scraper_tips`, `scraper_event` and `scraper_prices`. A change touches the Scraper's sink and
  the Hub's inbox in ONE pull request; `tests/test_protocol.py` and
  `scraper/tests/test_sinks_schema.py` are the referees.
- **Paddy's prices, and 2-Up's Bookie Bashing rows (`/api/2up/bb`), go to Render through the
  inbox only** (`inbox.post_prices`, `PUNTMORE_RENDER_API_KEY`); no retry loop: a file waits for
  the next pass, and is dropped once 15 min old.
- **The daemon talks to Render for AW 26** (`aw26_loop.py`; the register's AW 26 entry). Its
  third loop, beside the inbox and the mailbox poll, starts only when switched on
  (`PUNTMORE_AW26_READ=1`, off until the reading has been proved) and `PUNTMORE_RENDER_HTTP` and
  `PUNTMORE_RENDER_API_KEY` are set (the key granted `aw26` and `cards` as well as `ingest`);
  the `puntmore aw26` commands work either way. Every `PUNTMORE_AW26_EVERY_S` (60 s) it takes
  the oldest waiting slip photo on Render's queue (`POST /api/aw26/photos/{id}/take`), downloads
  it to `data/aw26/` and starts HubAI on it (`PUNTMORE_HERMES_AW26_PROFILE`, default
  `betting-client-manager`, skill `puntmore-aw26`) with `PUNTMORE_AW26_PHOTO_ID=<id>` in its
  environment, one photo at a time; with no hermes binary it takes nothing. A run has
  `PUNTMORE_AW26_RUN_BUDGET_S` (600 s); 60 s past that its whole process group is killed. A
  photo HubAI neither recorded nor failed is failed "Qwen did not finish", and one the Hub could
  not download "the Hub could not fetch the photo". The photo is deleted after the run; HubAI's
  output stays in `data/aw26/<id>.txt` and the last pass is under `aw26` in
  `daemon-status.json`.
- **HubAI reads a slip by its runbook**, `deploy/hermes-skills/puntmore-aw26/SKILL.md`, which
  `puntmore update` installs in the reader's profile and in the chief of staff's skills
  (`<hermes home>/skills`; `update.py`, `skill_targets`). It works through `puntmore aw26`:
  `photos`, `take <id>`, `fail <id> --reason "..."`, `upload <file> --source page|telegram`,
  `board --at "<printed, or ISO with its offset>" [--match "<Home v Away>"]` (Paddy's board as
  it stood then) and `record <file or -> [--dry-run]`. With `PUNTMORE_AW26_PHOTO_ID` set,
  `upload` is refused and `record` fills in that `photo_id` or refuses another; `record` always
  refuses a slip with no receipt, and sends offer `other` when the slip names none. The chief of
  staff puts a slip photo sent on Telegram on the queue with `puntmore aw26 upload <file>
  --source telegram` and does not read it. The rules are the register's: Paddy Power
  accumulators only; the total odds, max return and bonus Paddy prints are never sent, Render
  does the sums; BONUS at the top of a slip is a free bet (offer `free`); a printed time (month
  first, London) becomes UTC on the Hub (`aw26.parse_printed`) and is never sent as printed.
- **Slip photos are private.** Never commit one; nothing in the repo carries a real receipt
  number, barcode or QR code, and an example uses the invented receipt
  `B0000000000000-000000-0`.
- **The placement engine is the Bet Placer's** (`docs/placer-spec.md`). Its rules stand while it
  lives here: dry-run is on by default (`PUNTMORE_DRY_RUN`) and only Callum switches it off,
  after two weeks of clean dry-run; the kill switch is the file `data/KILL` (`puntmore kill on`;
  anyone may turn it on, only Callum turns it off); no auto-retry and no re-routing of a failed
  bet, which is recorded and escalated to HubAI; every bet is idempotent on `bet_id`. A `bets`
  row's `dry_run` column is 1 when the dry-run adapter handled it.
- **The Bet Placer's 2-Up reader is stage 1, dry-run only** (`placement/twoup.py`;
  `docs/placer-spec.md`, "What exists"). `puntmore placer 2up [--show]` runs one pass; the
  daemon runs one every `PUNTMORE_PLACER_2UP_EVERY_S` (120 s) only when `PUNTMORE_PLACER_2UP=1`
  and `PUNTMORE_RENDER_HTTP` and `PUNTMORE_RENDER_API_KEY` are set (the key granted
  `accabonus`), its last pass under `placer_2up` in `daemon-status.json`. It reads
  `GET /api/2up/feed?value_only=true`, bets on no row of a board that is unavailable, killed,
  not yet refreshed, stale or cannot price (a partly priced board keeps its priced rows; an
  unreadable rescue table leaves only the rows whose `sources` name `bb`), skips
  a row that is not value, priced over `PUNTMORE_PLACER_2UP_MAX_AGE_S` (5700 s: Render's slowest
  price tier, Pinnacle's 30-minute delay and the feed's 5 min) ago, with a bet365 price over
  `PUNTMORE_PLACER_2UP_BET365_MAX_AGE_S` (900 s), past kick-off or a selection already recorded
  under another bet id, and hands the rest to the engine one at
  a time as singles (`2up:<event_id>:<side>`) at the flat test stake
  `PUNTMORE_PLACER_FLAT_STAKE` on the account `PUNTMORE_PLACER_2UP_ACCOUNT`. It gives
  the engine no adapter, so nothing is placed whatever `PUNTMORE_DRY_RUN` says. With no usable
  account or the kill switch on, a pass does nothing and says so; it never escalates per row,
  and a pass stops between bets if either goes while it runs.
  What it recorded is on the Console's Placement tab.
- **The live dogs service is its own service** (`dogslive/`, `puntmore dogslive`, unit
  `puntmore-dogslive.service`; the register, 1 Dec 2026), not part of the daemon and never part
  of the Scraper. Off unless `PUNTMORE_DOGSLIVE=1`, and it needs `PUNTMORE_RENDER_HTTP` and
  `PUNTMORE_RENDER_API_KEY` (the key's `ingest` grant); without them it logs why and exits 0.
  Once a second it reads the day's card from its price source (`dogslive/source.py`:
  `card(now)`, then `read(race_id, now)` for one race only) and takes the race in focus, always
  the next to go off; at its off time, to the second, it moves to the following race (`focus`;
  the phone chooses nothing, the register, 1 Dec 2026). The only source so far is the dummy,
  which invents a day of three tracks of eight races, rolling so there are always races ahead,
  and loads no page. It works the four fair prices (`dogslive/sums.py`, Callum's method from
  his skill `trap-group-fair-odds`, the skill's code followed exactly) and posts the upcoming
  races, the race in focus and its prices to `POST /api/dogs-live/state` when anything changed,
  the same state again every 3 s (`HEARTBEAT_S`; the page calls prices old after 5 s). The fair
  prices are decimal only (Callum, 1 Dec 2026). A failed post is not retried in a loop: the
  next pass sends whatever is newest, and while posts keep failing the passes back off
  (`BACKOFF_S`: 1, 2, 5, then 10 s) until one goes through. A refusal is logged with Render's
  `detail` (the key struck out if it were ever in it); a failing source or post never ends the
  service, and the key is never logged. A Render still on the version before the race list
  (mid-deploy) refuses the new keys; the service then posts the old shape for 60 s
  (`OLD_RENDER_S`) and tries the new again. The price source is `PUNTMORE_DOGSLIVE_SOURCE`: the
  dummy (default) or `betfair`, the Betfair reader's hand-off file (`dogslive/betfair.py`,
  stdlib, `PUNTMORE_DOGSREADER_FILE`, default `dogsreader/data/live.json`; the register, 2 Dec
  2026). That source gives a snapshot only from a file under 3 s old, signed in, marked live and
  about the Hub's own race in focus, and its posts say `source: "betfair"`, which takes the
  page's "Dummy prices" label off. The reader itself is `dogsreader/` (`dogsreader/AGENTS.md`),
  its own service and the one page loader outside the Scraper: `hub/` still loads no page and
  imports nothing from it. An unknown source name posts nothing and says so.
- Secrets go in `.env` (git-ignored). Never commit tokens, account details or `sub_clients.yaml`.

## Where to change what

| Want to... | Change |
|---|---|
| Add or pause a Scraper job (days, end date; a Finder source is `site = "generic"`) | the Console's Scraper tab, or `python -m scraper targets …` (`scraper/README.md`, "Changing targets"); never `targets.toml` by hand |
| Change how the Scraper behaves (a site's loads an hour or a day, quiet hours, the cool-off, gaps, jitter, clicks; Callum only, never HubAI) | the Console's Scraper tab, "Behaviour", or `python -m scraper behaviour set …` (`scraper/README.md`, "Changing how it behaves"); every setting is declared in `scraper/behaviour.py`; never `behaviour.toml` by hand |
| Fix a broken parser | `scraper/parsers/<name>.py` + a fixture under `scraper/tests/fixtures/` |
| Add an email tipster | an entry in `data/tipsters.toml` (see `tipsters.example.toml`) + a parser in `puntmore_hub/tipsters/<name>.py` registered in `PARSERS`, written from a real email; `puntmore mail --dry-run` shows what it reads |
| Change how HubAI reads a slip photo | the runbook `deploy/hermes-skills/puntmore-aw26/SKILL.md` (on the box after the next `puntmore update`); what is sent to Render, `puntmore_hub/aw26.py` |
| Change where the drop files are read from | `.env` (`PUNTMORE_SCRAPER_DATA`; the old `PUNTMORE_WORKER_DATA` is still read) |
| Change the drop files | `PROTOCOL.md`, the schema, an example, `scraper/sinks.py`, `puntmore_hub/inbox.py`, in one pull request |
| Add a bookmaker account | `sub_clients.yaml` (see `sub_clients.example.yaml`); the Bet Placer's phone interface will replace it |
| Change what the 2-Up reader bets on | `puntmore_hub/placement/twoup.py` and `docs/placer-spec.md` in one pull request; its settings in `.env` (`PUNTMORE_PLACER_*`) |
| Implement real placement | the Bet Placer's phone interface through DeviceFarmer (`docs/placer-spec.md`); today's stub is `puntmore_hub/placement/adapters/phone.py` |
| Read live dogs prices from Betfair | `dogsreader/` (its own service; `dogsreader/AGENTS.md`, "Switching it on"), then `PUNTMORE_DOGSLIVE_SOURCE=betfair` in `.env` and restart `puntmore-dogslive`; the file it reads is `puntmore_hub/dogslive/betfair.py`, the contract `dogsreader/tests/test_contract.py` |
| Change the live dogs sums or what is posted | `puntmore_hub/dogslive/sums.py` (the sums) or `service.py` (the post), with `docs/api.md` and Render's `app/dogslive/` in one pull request when the payload changes; switch it on with `PUNTMORE_DOGSLIVE=1` in `.env` and the unit enabled |
| See what the Hub is doing | the Console at http://127.0.0.1:8090 (`puntmore web`, unit `puntmore-web`; code in `puntmore_hub/web/`) |
| Get a merged change onto the box | nothing: it arrives within 10 minutes via `puntmore-update.timer`; `hub/deploy/update.sh` by hand (README, "Updating the Hub") |

## Checks

```
cd hub && ~/.venvs/puntmore/bin/pytest -q   # must pass before any commit
puntmore health                             # exit 1 = Scraper down, a source blocked/unhealthy, or an open escalation
puntmore inbox                              # one pass over the drop files, then posts waiting price drops (the daemon: every 30 s, prices every 10 s)
puntmore mail --dry-run                     # what the tipster parsers would read; stores nothing
puntmore aw26 photos                        # AW 26's photo queue on Render: each photo's state, tries and reason
puntmore placer 2up --show                  # one 2-Up reader pass: the board's verdict, each row and what became of it
```

Directory ownership when several agents work at once: `render/` (Render) and `hub/` + `scraper/`
(the Hub) are edited by different branches; the Hub shares nothing with Render but the HTTP
routes in `docs/api.md`.
