# frontend/ — rules for the React app

`docs/decisions.md` is read first and wins over this file; the repo's
`CLAUDE.md` applies everywhere and wins on any other conflict.

## Two sites, one app
The main domain shows every public tool, `me` shows Callum's personal tools
(`src/site.js`, mirroring `render/api/app/site.py`: `ME_TOOLS` is the list).
`me` exists only when the API's `ME_HOST` names it: the app reads it at boot
(`GET /api/auth/site`, `setMeHost`) before it renders; blank, there is one site
and it shows every tool. Each site shows only its own tools; a link to the
other site's tool goes there, same path. On the main domain an account without the coupon tracker lands on
its first granted tool. A tool's home-screen identity (title, icon, manifest)
is in `src/identity.js`, mirrored by `render/api/app/identity.py`.

## UI rules — these are TOOLS, build only what is asked
Callum has had to strip unrequested additions out repeatedly (Oct 2026). A
screen is for finding a bet and placing it in seconds.
- **Add NOTHING to a page that was not asked for.** No clocks or "updated at"
  times, no page titles or subtitles, no explanatory notes or captions, no
  section headings ("Other legs, best fit first"), no helper text, tooltips,
  badges, legends, summary stats or extra colours. If you think one would
  help, ASK — never ship it and mention it afterwards.
- **No new pages, panels or calculators unless asked.** A pasted spec or
  worked example is the maths to implement, not a request for a page that
  shows it (the acca calculator was built that way and removed).
- **Labels only where a control or column would be unreadable without one**
  — a column header, a button's own text. Never a sentence describing what
  the screen does.
- **Monochrome by default.** Colour only for meaning that was asked for.
- **Don't recommend; list.** Rank the options and let the user pick — no
  "best acca", "suggested" or "pick of the day" blocks unless asked.
- **Every live-price screen refreshes itself** (`hooks/useAutoRefresh.js`):
  every 2 min while on screen, and at once when the app is reopened after
  30 s away — silently, in place. Paddy, the coupon tracker and the 2-Up
  tab use it; a new tool showing prices must too. A failed refresh must
  never leave old prices looking current. The feeds read the server's
  caches, so refreshing costs no vendor quota.
- When asked to change one thing, change that thing. Don't tidy, restyle or
  "improve" the rest of the page alongside it.

## The Paddy board's look (`pages/CardsPage.jsx`, Callum, 8 Nov 2026)
Paddy (and Hills, which is the same page) moved off the paper theme to a
homage to the bookmaker. What Callum asked for, piece by piece; keep it:
- **White ground, black text.** A band in the book's colour across the top
  (`THEME` in the page: Paddy `#004833`, paddypower.com's own; Hills
  `#1F3A5F`) holds the book's name in capitals, **"Updated 3m"** under it (the
  oldest fetch behind the board, the feed's oldest `priced_at`: OddsPapi's on
  Paddy, odds-api.net's per match on Hills; Callum asked
  for this, so it overrides the older "no updated time" rule below), and one
  pill per filter on the same line: markets, kick-off window, max odds, and
  "per match" on Refund/Boost. A pill shows its setting; a changed one is
  Paddy's bright green `#009e51` (Callum dropped the yellow, 8 Nov 2026); a pill opens its own choices under the band.
- **No min-value filter** (Callum: unused) — the Value tab is every bet at or
  above fair. A row with no Paddy price (the fair-only "most corners / cards"
  rows) is treated as negative and hidden there and on Free bet (Callum, 8 Nov
  2026: clutter). **No Top 5 line** (Callum: useless); on
  Refund/Boost its % of fair sits in the header row beside "Bet" instead,
  coloured and bolded like Value, moving nothing (Callum, 8 Nov 2026). Sort is a tap on the Odds
  or Value heading. **Free bet is a fourth offer** beside Value / Refund /
  Boost: the Value list ranked by what a free bet keeps,
  `(1 + value) × (odds − 1) / odds` (`freeBetScore`).
- **Columns: Bet · KO · Odds · Value · Fair.** KO is its own column in the
  match line's size and grey, the day above the time when not today.
  Selections are written short (O / U) so each fits its line.
- **Value is coloured like an EV sheet**, the text not a box: green
  `#0aa818` at 110%+, purple `#cc59fe` at 120%+ (`GOOD`, `GREAT`); bold
  above 100%, regular at 100% and below.
- The tool switcher takes the book's colour while the page is open
  (`--tool-band`, `--dock-bg` set by the page).
- **Team fouls rows are shown as the saves rows are** (2 Dec 2026, Callum: "in
  addition to the saves bets, same process but for team fouls"): the feed's
  `market` `fouls`, one more market on Paddy's markets pill (on by default,
  its glyph a whistle, like the saves' glove), the pick as the feed writes it
  ("Liverpool 10+ fouls"). Nothing else was added for them, and Hills is as it
  was: fouls are not on its pill, and each book's pill is measured against its
  own defaults (`paddy.js`: `BOOK_MARKETS`, `marketsLabel`). A remembered
  filter keeps the markets offered when it was saved (`known`), and a market
  on by default that it never knew is turned on when it is read back
  (`paddy.js::savedMarkets`), so fouls show without a tap while a market
  turned off stays off. The glyph and that rule are the builder's calls.
- **Team shots on target rows are shown as the fouls rows are** (10 Dec 2026,
  Callum: "Add team shots and team shots on targets to the paddy tracker as
  before", "Go live with team sot and team Fouls"): the feed's `market` `sot`,
  one more market on Paddy's markets pill ("Shots on target", on by default,
  its glyph a goal frame with a ball in it), the pick as the feed writes it
  ("Tottenham 5+ shots on target"); Paddy's alone, not on Hills' pill. A
  remembered filter that never knew `sot` turns it on (`savedMarkets`). A
  team's lines drop down from one row like a keeper's saves and a team's fouls
  (`paddy.js`: `selKey`, `lineLabel`, the " N+ " in the pick). Nothing else
  was added for them. The label and glyph are the builder's calls.

## Props (`pages/PropsPage.jsx`, Callum, 17 Nov 2026)
"A bet tool similar to the main paddy": the Paddy board's band, pills and columns by importing
`CardsPage.module.css`, band name `PROPS`. One list, every bet at 103% of fair or better
(`props.js::VALUE_FLOOR`), with pills for the statistic, the kick-off window and max odds. No
offer switch, no bet log, no results: none was asked for.

## Live dogs (`pages/DogsLivePage.jsx`, 1 Dec 2026)
At `/dogs-live` on `me`, apart from the Dogs P&L ledger (`/pnl/dogs`). What was asked for and
nothing else: the race in focus (track, off; always the next to go off), the four fair prices (Inside, Outside, Odds, Evens) in
decimal only (Callum, 1 Dec 2026: "give numbers in decimel on the dog tool"), large enough to
read on an iPhone, the six traps' back and lay, how old the
prices are, a "Dummy prices" label whenever the state's `source` is `dummy`, and old prices
greyed and marked "Old" when nothing has arrived for more than 5 s, the prices are over 5 s old
or the connection is down, and at once when the app comes back on screen (visibilitychange,
pageshow) until a new message arrives; and a read-only list of the upcoming races in off-time
order (track, off time), the one in focus marked, gone-off races dropped (1 Dec 2026). No
controls: the phone chooses nothing (the register). The page works the focus out by Render's
clock; when it moves, the new race shows "Waiting" with no prices until a state for it arrives,
never the last race's prices under its name (`view()` in `dogsLive.js`). It reads `EventSource('/api/dogs-live/stream')` and polls
`/api/dogs-live/state` every 2 s while the stream fails, in place of `useAutoRefresh`; the age
is measured on Render's clock: the offset (`server_time` less the phone's clock) is the largest
seen since the connection opened, never one message's own, so a message delivered late reads as
old rather than fresh. Helpers in `dogsLive.js`, pinned by
`dogsLive.test.js`. The service worker leaves the stream to the browser (`public/sw.js`). The
5 s rule, the layout and the stream are the builder's calls (1 Dec 2026), not Callum's.

## AW 26's look (`pages/Aw26Page.jsx`, Callum, 9 Nov 2026)
- It carries the Paddy board's styling by importing `CardsPage.module.css`.
- The headline is profit, not EV: "an all time profit", because "I need to
  keep motivated."
- What each screen holds, the Summary and the Slips sub screen, is in the
  design (`docs/superpowers/specs/2026-11-09-aw26-qwen-design.md`). Nothing
  is added to either screen that the design does not name.

## The 2-Up tab (`pages/TwoUpPage.jsx`, 6 Nov 2026)
The Feed alone: every value side on the server's scheduled board
(`/api/2up/feed?value_only=true`), best edge down, price and edge as % of
fair, with the board's **updated** time beside the refresh button and each
row's **priced** time. A line in the error style says when the board is stale
(an older board kept while OddsPapi is not answering), stopped by the kill
switch (`TWOUP_KILL_SWITCH`, global, `.env`) or not yet refreshed since boot.
An older API mid-deploy may send no `generated_at`, `priced_at` or `status`
keys: the page shows "—" and never throws. A row only Bookie Bashing's tracker
priced (18 Nov 2026) has no `rescue`: the page shows "—" for it and adds
nothing for the new `sources`, `bb_rating` and `bb_fair` fields. Nothing on it places a bet, keeps
an account or configures the feed: the dials are `.env` on Render. Helpers in
`twoup.js`, pinned by `twoup.test.js`.

## The acca maths (client-side, pinned by vitest)
- **Acca insurance** (`frontend/src/accaInsurance.js`, Oct 2026): the Acca Min
  tab value a 5-fold (every leg 1.20+) with the stake
  refunded as a bonus (`refund_value` 0.75, `refund_cap`) if exactly one leg
  loses. Client-side maths, pinned by `accaInsurance.test.js` to the offer's
  own worked cases — keep them passing. The builder takes ONE leg per match:
  the product rule assumes independent legs.
- **Acca views rank by Kelly growth** (Oct 2026): every offer's view scores a
  leg by the expected log-growth of an acca with it at that acca's OWN
  optimal stake (`accaInsurance.js::growthOf`) — bankroll-free, no risk dial;
  short legs that keep an acca paying back rise without an odds cap. The
  page is THREE TABS — Value (singles at fair or better), Refund (the
  insurance offer), Boost — each ONE list, best down (Callum, Oct 2026:
  "this is a tool — keep it clean"; open, tap one of three, bet in seconds).
  Filters (market, kick-off, max odds; per match on Refund/Boost) are pills
  in the band, one line (8 Nov 2026, above); sort is the column headings.
  Refund and Boost show a SCORE column: the leg's Kelly growth against a
  FIXED yardstick — 100 = a fair 1.25 leg (`refOdds`, the neutral partner it
  is scored beside), so a number means the same thing every day. Tiers (Callum):
  100+ GREEN = smash it, 80-99 ORANGE = filler, below 80 GREY = leave it. It was relative (best on the list = 100) until Oct 2026, which said
  nothing about whether a leg was any good.
  The Top 5 line above the list (and Boost's stake on it) was removed by
  Callum on 8 Nov 2026.
  Both have a floating "1 per match" button bottom-right (keeps each match's
  top-scoring leg — an acca takes one leg per game). NO clock / "updated"
  time or other decoration in the header: Callum has asked twice. (Superseded
  for Paddy and Hills on 8 Nov 2026: he asked for "Updated 3m" in the band.)
  Refund = the insurance offer; **Acca Boost** (`accaBoost.js`) = winnings +10/20/30%
  on 4/5/6 legs, win-or-lose, each leg scored in its best fold. On Hills the
  Boost tab is William Hill's own Football Acca Boost (`HILLS_BOOST`, Callum,
  18 Nov 2026, from help.williamhill.com: 3% on 2 legs up to 200% on 20+, each
  leg 1/5+, on 90 Mins, 2 Up, BTTS or O/U Goals only, ends 30 May 2027), so of
  the Hills board's markets it lists match goals alone. Both are a
  plain list of qualifying legs, best down — NO recommended acca on the page
  (Callum: "this is a tool"); `bestAcca`/`bestBoostAcca` stay, tested. There is
  NO calculator page (removed Oct 2026, never asked for); the offer's terms
  are `DEFAULTS` in code. Tested by vitest.

## Commands
```
npm run dev          # dev server
npm run lint && npm test && npm run build
```
