# How information flows

One page for the whole chain, read after `docs/decisions.md`. Each stage says what record it
produces, who owns it, where it lives, the id it carries and the status words it may use. The
four rules at the end keep the chain standard; a change that breaks one of them is a design
change, not a bug fix, and needs a line in the register.

## The chain

| # | Stage | Record produced | Owner, where it lives | Id | Status words |
|---|---|---|---|---|---|
| 1 | A page is loaded | nothing durable: a page load, counted against the site's budget | Scraper service, `guard.sqlite3` | — | per target: `running`, `paused`, `blocked`, `retired`, `finished` (past its `until`) (`status.json`) |
| 2 | A parser reads rows | **prices** (raw rows the Paddy board turns into value bets: Paddy Power's lines off a Paddy page, and the fair saves prices read from Bookie Bashing, one goalkeeper's "N or more" per row, by the `bb-saves` job: `bb_saves_coupon` off the Betbuilder Coupon's one table is the reader to use (it needs the eight `Home N Saves` presets and the `Keeper saves` coupon in Callum's Bookie Bashing account and never writes to it), `bb_saves` off the bet builder the fallback until the coupon reader has run live; same rows, same route, the coupon reader's rows also carrying `fresh_at`, when the fair was made, which Render ages the fair from instead of from each re-send; team fouls the same way since 2 Dec 2026: Paddy's per team and N off the same pages, `team_fouls`, and their fairs, one team's "N or more" per row; team shots on target the same way since 10 Dec 2026, `team_sot`, but off Paddy's Shots tab, so only from a page whose job clicks "Shots" (since 14 Dec 2026 the tab keeps the Shots market list and the newest Shots price polls for its life, so each click round's poll re-reads them; Paddy's per-team and WOP rows carry `fresh_at`, when the price was read, which Render ages Paddy's price from instead of from each re-send); the fouls and SOT fairs since 14 Dec 2026 from the `bb-team-stats` job (`bb_team_stats`), which drives Bookie Bashing's bet builder one team, stat and line at a time (English Premier League only, writes nothing to Callum's account) and posts both to `/api/paddy/team-fair`, each row with its `market` and `fresh_at`, the time of the data pull the fair came from (`/api/paddy/fouls-fair` and `/api/paddy/sot-fair` still take each alone); Paddy's WOPs since 12 Dec 2026, `wop`, three per team (`1g5c`, `2g6c`, `1g5c2k`) off the same pages' `#WhatOddsPaddy - ...` markets, no click needed, posted with the saves; their fairs, from a Bookie Bashing Betbuilder Coupon, have no route yet) or **tips** (an external source's bets): event, market, selection, optional advised price, stake units, tip time, expiry, origin. A tipster's email is parsed the same way on the Hub (`hub/puntmore_hub/mail.py`, one parser per tipster in `tipsters/`) | Scraper service, `latest/<target>.json`; an email: the Hub, in memory (the message recorded in `mail_seen`) | **`tip_id`**, minted here: sha1 of source, normalised event, market, selection, day (`scraper/ids.py` = `hub/puntmore_hub/ids.py`) | — |
| 3 | Rows leave the Scraper service | a **drop file** per run under `<data>/hub/tips/` (`scraper_tips`), problems as **event** files under `<data>/hub/events/` (`scraper_event`), and Paddy's **prices** as `scraper_prices` files under `<data>/hub/prices/`, one per parse of a price target's tab: `hub/PROTOCOL.md`. The Scraper service sends nothing to Render | Scraper service writes; the Hub reads and moves each file to `done/` (prices: `done/prices/`) | `tip_id` on every row; `msg_id` per file | event kinds: `unhealthy_source`, `blocked_source` |
| 4 | Scraper control takes them in | a **tip** row in the Hub store, deduplicated on `tip_id` (`inbox.ingest_rows`, the one storage path, also for an email's rows); an event becomes an **escalation** for HubAI; prices: posted to Render as `{"prices": rows}` on the file's route (`inbox.post_prices`), oldest first, within about 10 s of the drop; a file older than 15 min is moved aside unsent; each handled file goes to `done/prices/` | the Hub daemon (`hub/puntmore_hub/inbox.py`, `mail.py`), `hub.sqlite` (`tips`, `escalations`); prices: Render's Paddy store (`/api/paddy/*`) and the 2-Up tracker snapshot (`/api/2up/bb`) | `tip_id` | escalation: open, resolved |
| 5 | HubAI judges the tip | a **tip on Finder**: the tip's event, market, selection, the price and fair price it quotes, origin, advised stake, a one-line reason and a verdict, posted by `puntmore finder post` to `POST /api/finder/rows`; the tip is marked in `finder_posted` with the status Render stored. `puntmore finder skip` marks a tip HubAI cannot post | HubAI (`hub/puntmore_hub/finder.py`); Callum asked on Telegram when HubAI is unsure | `tip_id` | `asked`, `offered`, `rejected` |
| 6 | The board keeps it | Finder: one row in `finder_rows`, upserted on `tip_id`; a second row for a bet already `asked`, `offered` or `placed` is stored `rejected` (`duplicate of <tip_id>`), matched on the canonical `event_id`; `expired` at the earlier of kick-off and the tip's expiry; kept 30 days. Props (Callum's player props, `app/props/`) is computed per request from the Paddy sweep's boards and stored nowhere. Paddy builds its rows on Render from OddsPapi. 2-Up builds its rows on Render from Bookie Bashing's Early Payout Tracker (bet365's price; the Scraper reads it, the Hub posts the whole table to `POST /api/2up/bb`, held in memory and lost on a restart until the next post) and Pinnacle's 1X2 from OddsPapi (`twoup_refresh` fetches Pinnacle every `twoup_feed_ttl`; the board is composed whole by that job and again by each tracker post; with `TWOUP_BET365_SOURCE=oddspapi` both books from OddsPapi, and on a failed pass the last good board stays with `status.stale: true`) | Render: `finder_rows` (`app/finder/rows.py`); `twoup/feed.py:TwoUpFeed.served`; `cards/feed.py` | Finder: `tip_id`; 2-Up: `event_id` + `side` | Finder: `asked → offered \| rejected \| expired`; `offered → placed \| gone \| rejected \| expired`; 2-Up `status`: `stale`, `not_yet_refreshed`, `killed`, `degraded` |
| 7 | The Bet Placer reads the feeds | `GET /api/paddy/feed`, `/api/2up/feed`, `/api/finder/feed`; sizing and placing are inside the Bet Placer, through DeviceFarmer to the phones; its book is its own | the Bet Placer (`docs/placer-spec.md`) | the feed's own id | its own |
| 8 | Placed or gone | for a tip on Finder, `POST /api/finder/rows/{tip_id}/status` (`puntmore finder status`): the one thing that flows back; no stake, price or record | the Bet Placer → Render | `tip_id` | `placed`, `gone` |
| 9 | People watch | the Console reads the Scraper service's files, the Hub store and Render's `/api/ready`; the boards' pages read the same feeds as the API | nothing new is written | — | the words above, never new ones |

## AW 26's photos (beside the chain)

A slip photo goes its own short way, not through the chain. The page uploads a photo
(`POST /api/aw26/photos`; a photo sent to HubAI on Telegram comes in the same way, through
`puntmore aw26 upload --source telegram`) → Render keeps it in `aw_photos`, `waiting` → the
Hub daemon's AW 26 loop, when switched on (`PUNTMORE_AW26_READ=1`) and Render's address and
key are set, takes the oldest once a minute (`reading`), downloads it and starts
HubAI on it, one at a time (`hub/puntmore_hub/aw26_loop.py`) → HubAI reads it by its runbook
and records the slip with `photo_id` (`done`; a receipt already in: `duplicate`), or fails it
with a reason (back to `waiting`, `failed` after 3 tries, resent from the page). A run that
ends without either, or is stopped 60 s past its 600 s budget, is failed by the Hub, "Qwen did
not finish".
Id: the photo's `id`, then the slip's `receipt`. Status words `waiting | reading | failed |
duplicate | done`, defined in `render/api/app/aw26/photos.py`. The Hub sends Render the
slip's own fields only, never Paddy's printed total odds, max return or bonus, and every time
in UTC, turned from the terminal's printed London time on the Hub (`aw26.py`).
Each leg's fair comes from Paddy's board as it stood at the slip's printed time
(`GET /api/paddy/board-at`, kept by the Paddy sweep in `paddy_lines` for 14 days after
kick-off, `render/api/app/cards/history.py`); a leg not on it is neutral. Paddy's board
carries a goalkeeper's saves line ("Brentford keeper 4+ saves") only where both Paddy's
price and Bookie Bashing's fair for that keeper and N had arrived (`cards/saves.py`); a
saves leg not on it is recorded with an assumed fair. A team's fouls line ("Liverpool 10+
fouls", `cards/fouls.py`, 2 Dec 2026) is the same, and so is a team's shots on target line
("Tottenham 5+ shots on target", `cards/sot.py`, 10 Dec 2026).

## Live dogs fair prices (beside the chain)

Live dogs prices go their own short way, not through the chain: they are no value bet and no tip,
and nothing places them. The Hub's live dogs service (`puntmore dogslive`,
`hub/puntmore_hub/dogslive/`, its own unit, off until `PUNTMORE_DOGSLIVE=1`) reads the day's card
from its price source once a second and takes the race in focus, always the next to go off (at
its off time, to the second, the following race; the phone chooses nothing) → reads that one
race's win market → works the four fair prices on the Hub
(`dogslive/sums.py`, Callum's method: each trap's chance the average of 1/back and 1/lay, scaled
to 100%; Inside 1-3, Outside 4-6, Odds 1, 3, 5, Evens 2, 4, 6; decimal only) → posts the upcoming races, the race in
focus, its traps and the prices to `POST /api/dogs-live/state` on the ingest key when anything changed, and the same
state every 3 s (backing off to every 10 s while posts keep failing) → Render keeps the newest in memory with `received_at` (`app/dogslive/store.py`;
lost on a restart, refilled by the next post) and sends it at once to every open page over
`GET /api/dogs-live/stream` (Server-Sent Events; `GET /api/dogs-live/state` is the same as JSON,
polled every 2 s while the stream fails) → the page on `me` shows the race in focus and a
read-only list of the upcoming races, greyed and marked old when nothing has arrived for 5 s, the
prices are over 5 s old or the connection is down. The page works the focus out by Render's clock
too: once the race in focus goes off, the next is shown as waiting until its state arrives.
The price source is `PUNTMORE_DOGSLIVE_SOURCE`. The default is the dummy (`source: "dummy"`; a
day of three invented tracks, Dummy Park, Pretend Lane and Madeup Meadows, eight races each):
invented prices, no page loaded, labelled "Dummy prices" on the page. With `betfair` (2 Dec 2026)
it is the Betfair reader, once it runs in LIVE mode (it ships in OBSERVE mode, which hands nothing
over as live, until a signed-in page has been seen; `dogsreader/AGENTS.md`) (`dogsreader/`, unit `puntmore-dogsreader`, its own service, off until
`PUNTMORE_DOGSREADER=1`): one signed-in Chrome on the Scraper's screen with its own profile →
the greyhound page's schedule (loaded every 15 min, its DOM read every 30 s: today's races, track,
off and Betfair market id) and ONE race page, the race in focus (the same rule: the next to go
off, moving at its scheduled off), its DOM read once a second (no request) → each trap's best back
and best lay, only when the race page's own signed-in mark shows, the race was read whole and its
prices were seen moving within 20 s (60 s more than 10 minutes before the off) → `dogsreader/data/live.json`,
written atomically once a second (the card, the race in focus, `live`, `why`, the traps, the read
time, `signed_in`; `dogsreader/handoff.py`) → the Hub's source (`dogslive/betfair.py`, stdlib)
gives the service a snapshot only from a file under 3 s old, signed in, live, about the Hub's own
race in focus; anything less gives none, nothing is posted, and the page shows the prices as old
(then waiting once the focus moves). Its posts carry `source: "betfair"`, so the "Dummy prices"
label is off. The record is the whole state, the race carrying the source's own race id (the
Betfair market id, `1.266268675`); it has no status words, and nothing is stored on either box
but the reader's hand-off and status files. Render never loads Betfair.

Where to look when the page says old: the unit (`systemctl --user status puntmore-dogslive`,
`journalctl --user -u puntmore-dogslive`: a post Render refused, with Render's `detail`, or
could not reach is logged the first time, whenever the answer changes, and every 60th after),
then, with the Betfair source, the reader (`python -m dogsreader status`: signed in or not, the
race in focus, the age of the last read and why it is not reading; `journalctl --user -u
puntmore-dogsreader`; a stop, after a challenge or a failed sign-in, waits for `python -m
dogsreader resume`), then `GET /api/dogs-live/state` on Render (`received_at` and `priced_at`).

## The four rules

1. **Everything that moves between parts is one record shape per hop.** The Scraper service's
   drop files are envelopes of `hub/schemas/protocol.schema.json` (`type`, `client_id`,
   `msg_id`, `ts`, `body`; types `scraper_tips`, `scraper_event` and `scraper_prices`), checked
   by the Scraper's tests (what the sinks write) and the Hub's (what the inbox reads); a file on
   disk is only a transport. Rows to and from Render are the shapes in `docs/api.md`.
2. **One id, minted at first sight, never re-minted.** `tip_id` is made by the Scraper service
   when the row is parsed (by the Hub's `mail.py` for an email, with the same function) and
   travels unchanged to the Hub store, to HubAI and on to the **tip on Finder** on Render
   (`finder_rows.tip_id`, the key every post and status report is idempotent on). A 2-Up row's
   id is `event_id` + `side`, stable across refreshes: with bet365's price from Bookie
   Bashing's tracker, `event_id` is made from the tracker row itself
   (`bb:<home>|<away>|<yyyy-mm-dd>`), never from the OddsPapi fixture it may or may not be
   joined to in a pass. `msg_id` belongs to one drop file only.
   Nobody down the chain recomputes any of them.
3. **One lifecycle per object, defined once.** The status words above are the whole vocabulary:
   a feed's in `twoup/feed.py:TwoUpFeed.status`, a target's in `scraper/status.py`, a tip on
   Finder's in `app/finder/rows.py` (from `docs/finder-spec.md`), an AW 26 photo's in
   `app/aw26/photos.py`. The Console, the CLI, the docs and
   the tests use those words; a new state is a change to this page.
4. **Config flows down, data flows up, never on the same path.** Decisions in the register,
   targets through `scraper/targets.py`, Render settings in its config: all of that moves down
   and is read, never sent. Rows, tips and feed rows move up.

## Where to look when something is lost

- **A tip that never reached Finder:** its `tip_id` in the Scraper service's drop file (for an
  email, `puntmore mail --dry-run` shows the rows and ids a parser reads; `data/mail-status.json`
  the last poll); then the Hub's `tips` table; then `puntmore finder new` (not yet posted by
  HubAI) or its `finder_posted` row (posted, with the status Render stored); then
  `GET /api/finder/board` on Render (its status, and `reason` for a rejected or duplicate row).
- **A Paddy price that never reached the board:**
  0. whether the sweep holds a page for that game at all: `python -m scraper status` gives
     `pp-epl-most`'s pages ("match pages: 6 clicked, 4 watch" once it may hold watch pages,
     `matches.watch_tabs`), and when it has room for a page and opens none its status says why
     ("no game left to open: ... N match links have no kick-off read", the guard's reason, the
     open gap, the pacer); its log names each match page retired and each watch page
     promoted, closed or given up from clicking. A game with no page has no Paddy price; a watch page has saves and team
     fouls and WOPs but never corners, cards or team shots on target (those come with a click on
     Shots, which a watch page never makes);
  1. the Scraper's journal (`journalctl --user -u puntmore-scraper`, "price row(s) handed to
     the Hub");
  2. `<scraper data>/hub/prices/` (waiting) and `done/prices/` (handled);
  3. the daemon's journal (`journalctl --user -u puntmore-link`, `prices …` lines: sent, wait
     for the next pass, refused, past the cut-off);
  4. the Console's Daemon card (price drops waiting to go to Render, or moved aside, with the
     reason);
  5. on Render, by route. `/api/paddy/most-prices`: a bet in the match's `bets` on
     `GET /api/paddy/feed` with `market` `most_corners` or `most_cards` (its `odds` is Paddy's
     price) proves the price arrived. A fair-only entry in the match's `fairs` does not: it shows
     whenever no outcome clears the minimum edge, whether or not the price arrived
     (`cards/most.py::most_value`, `cards/feed.py::build_feed`). Paddy's goalkeeper saves
     prices ride in the same posts (`market` `keeper_saves`); one that fails validation, or
     whose `team` is not its `side`, is named in `rejected`, as is a row of any other market.
     `/api/paddy/saves-fair`: Bookie Bashing's fairs, one goalkeeper's line each, aged from the row's
     `fresh_at` when it has one, else from the post (a row with no
     `side`, the old match total, is answered in `rejected`, "match total: no longer used", and
     so is one whose `team` is not its `side`). A saves bet on the feed (`market` `saves`, pick
     "Brentford keeper 4+ saves", `odds` Paddy's, `fair` Bookie Bashing's) proves both halves
     arrived, are fresh (Paddy's under 15 minutes old, the fair under 2 hours) and joined;
     there is no fair-only saves entry, so no bet does not say which half is missing.
     Team fouls (2 Dec 2026) are the same in every step: Paddy's prices ride in the same posts
     (`market` `team_fouls`), the fairs come to `/api/paddy/team-fair` with `market` `fouls`
     (or alone to `/api/paddy/fouls-fair`; same shape, same `fresh_at`), a fouls bet on the feed is `market` `fouls`, pick "Liverpool 10+ fouls", and
     `GET /api/paddy/diagnostics` → `fouls` has the same counts (`cards/fouls.py`). Team shots
     on target (10 Dec 2026) likewise: `market` `team_sot` in the same posts (from a clicked page
     whose job clicks "Shots" only), fairs to `/api/paddy/team-fair` with `market` `sot` (or
     alone to `/api/paddy/sot-fair`), a bet `market` `sot`, pick
     "Tottenham 5+ shots on target", diagnostics → `sot` (`cards/sot.py`). On the one game
     looked at (Hull v Tottenham, 14 Dec 2026; not proven as Paddy's rule) Paddy re-priced a
     team's SOT only in the polls that follow a click on Shots, so a SOT price is re-read once
     a click round (`click.every_s`, 600 s by default, times 0.8 to 1.4) and is between 0 and
     about 14 minutes old on Render. The loop clicks one page's round at a time: with several
     clicked pages a round can run late, and that page's SOT rows then drop until its next
     round; `sot` → `paddy_age_s` is that age (Paddy's rows carry
     `fresh_at` since 14 Dec 2026). Every SOT price past 15 minutes (`stale_paddy` equal to
     `paddy_prices_held`) means no round's poll has arrived: the job's status ("Shots clicked,
     nothing new" is normal after a page's first round: no new market list, the prices still
     come; "Shots clicked, no market list kept" means the tab holds no Shots market list, so its
     Shots prices name nothing until a fresh page's first click brings one) and
     `latest/<job>.json` (`team_sot` rows) say whether the Scraper read one. 14+ and 15+ were
     on Paddy's market list but never polled on that game, so they go 15 minutes after a page's
     first round. WOPs (12 Dec
     2026): `market` `wop` in the same posts (a watch page sends them too), one per team and
     WOP, held in memory on Render (`cards/wop.py`); no fair and no bet yet, so
     `GET /api/paddy/diagnostics` → `wop` is the proof they arrived: `paddy_prices_held`,
     `paddy_age_s`, `stale_paddy` (past 15 minutes), and `fairs_held`, `rows`, `value_rows`,
     all 0 until the fair comes.
     `GET /api/paddy/diagnostics` → `saves` does: each store's size and the age of its oldest
     and newest entry, then the Paddy sweep's last pass: entries skipped as stale, `matched`
     (a Paddy price joined to a sweep fixture), `paired` (with a fair for that keeper at that
     line), `outside_odds_limits` (Paddy's price below 1.1 or above 10: stored, never
     shown), `implausible` (an edge above +100%, taken for a misread), `rows`, `value_rows`
     and up to five `unmatched` games, usually a team name spelt differently or a derby
     posted the wrong way round (`cards/saves.py`). The proof of
     a post is the 2xx in the daemon's journal ("sent N row(s), Render answered …"); a file in
     `done/prices/` was handled, and the journal says how.
- **What one Scraper job did (paused, failed, delivered, went quiet):** its own log,
  `<scraper data>/logs/<name>.log`: `python -m scraper targets log NAME`, or the newest lines on
  its tile in the Console's Scraper tab.
- **A photo that never became a slip:** `GET /api/aw26/photos` or `puntmore aw26 photos` (its
  state, tries and reason); on the Hub, HubAI's output for it in `hub/data/aw26/<id>.txt` and
  the daemon's last AW 26 pass under `aw26` in `hub/data/daemon-status.json`.
- **A drop file that is not being read:** the Console's Daemon card (the last inbox pass, the
  drop files waiting) and `systemctl --user status puntmore-link`.
- **A fixture missing from the 2-Up feed:** `GET /api/2up/diagnostics` (what the last pass saw
  and could not price; `tracker`: the snapshot's age, rows received, bet365 rows, matched,
  unmatched, ambiguous and dropped by reason), then `status` on the feed (`stale`,
  `not_yet_refreshed`, `killed`, `degraded`) and each row's `priced_at` and `sources`. A
  tracker post that never arrived: the Hub's side as for a Paddy price above, then `tracker`
  on the diagnostics.
- **A match missing from Hills:** `GET /api/hills/diagnostics` (`sweep.pending`,
  `sweep.stale_williamhill`, `sweep.errors`, `sweep.budget_spent`: today's odds-api.net credits
  spent down to the settling floor), then each match's `priced_at` on `/api/hills/feed`.
