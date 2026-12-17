# Decisions register

The standing decisions for Puntmore, each with its date and who made it. This
is the first thing an agent reads, before `PLAN.md`, any `AGENTS.md`, README or
spec: **when any other file in this repo disagrees with a line here, this file
is right and the other file is stale.** A decision changes only by Callum
saying so, in a dated edit to this file in the same pull request as the code.

## Names and structure (6 Nov 2026, Callum)

Settled in conversation on 6 Nov 2026. Every document and comment uses these
names and no other; older names appear only in `docs/retired.md`.

- **Puntmore** is the project. **Render** is the cloud service, one deploy.
  **Hub** is Callum's box and the one program that runs on it; nothing on the
  box sits outside it. **Callum**, never "Cal", in writing.
- **Render serves boards.** A **board** is a tool page with a one-way HTTP
  **feed** of value rows: **Paddy** (corners, cards, goals, saves against
  Paddy Power), **2-Up** (bet365's early-payout value, inside the **365
  tool**), **Finder** (Callum's tips, judged on the Hub). Plus the coupon
  tracker, Hills and Callum's personal tools, which are not boards. No
  ledger, no account, no Hub endpoint on Render. `2up`, `twoup`, `cards`,
  `accabonus` and `finder` are identifiers only, never prose.
- **One product host and `me`.** Puntmore is the product: the main domain
  serves every public tool (the coupon tracker, Paddy, Hills, 365 with 2-Up
  inside it), the login and the API. `me` serves Callum's personal tools:
  Finder, dogs, Virtuals, P&L, Kelly, the shop, AW 26. Shalgo is retired as a site
  and a brand: no separate name, icon, login or tool list;
  `shalgo.puntmore.com` redirects to the same path on the main domain so old
  links and home-screen icons keep working (its `/sw.js` is a worker that
  unregisters itself, so an app installed from there follows). The `2up`
  host is dropped. (6 Nov 2026, Callum)
  - **`me` is switched on by `ME_HOST`.** Blank (the default) there is no
    `me`: its tools are served, and their accounts sign in, on the main
    domain. The deployment step: add the `me.puntmore.com` DNS record and
    the Render custom domain, check the host resolves to the service, then
    set `ME_HOST=me.puntmore.com`. (6 Nov 2026, the branch's final review)
  - **`me` has its own login.** The session cookie is per host, so Callum
    signs in once per host; a known cost of `me`. (6 Nov 2026, the branch's
    final review)
- **The Hub has five sub-components.** **Scraper service**: the one real
  Chrome, on its own virtual screen, reads pages, hands rows up. **Scraper control**: the
  layer above it: rules, routing and switches for every source's rows (pages
  and the tipster mailbox), driven from the Console's control page; rows go
  from the Scraper service to Scraper control and from there to a board or to
  HubAI, never from the service straight to a board (Paddy's prices go through
  Scraper control since 11 Nov 2026: the Scraper service writes them as drop
  files and the Hub posts them to Render).
  **HubAI**: the Hub's AI, the whole Hermes layer (the chief of staff on
  Telegram and its specialist profiles, one Qwen model under llama-server);
  it judges tips for Finder and may drive Scraper control. **Bet Placer**:
  reads the three feeds, sizes, places on the phones through DeviceFarmer
  (bet365 through the phone's browser), keeps the only book, posts
  `placed` / `gone` to Finder; a black box for now, with a **phone
  interface** and a **staking logic** inside it. **Console**: the page that
  shows every sub-component and carries the control page.
  - **HubAI's Finder role is one Hermes skill**: read the new tips
    (`puntmore finder new`), judge each from its price and fair, ask Callum
    when unsure, post the verdict (`puntmore finder post`), and take a tip
    Callum types to it. A tip Callum requests by hand comes in on Telegram to
    HubAI. That skill is the next HubAI work. (6 Nov 2026, Callum)
- **AW 26 is back as one of Callum's personal tools: a page, with HubAI
  doing the work.** Callum, 9 Nov 2026: "remove all the worker shit. This
  should just be a front end with qwen doing the work." Render keeps the
  slips Callum places by hand at the Paddy terminal and shows them on `me`.
  It runs nothing in the background for AW 26: no photo reading, no
  matching, no result lookup, no scheduled job, no Discord post. HubAI, on
  the Hub, reads the slip photos, finds the fair prices and checks the
  results, and records them with an API client key granted `aw26`, on the
  same routes the page uses. It is Callum's own record, like P&L: not the
  Bet Placer's book, and nothing the Bet Placer places goes into it. What
  stays retired is in `docs/retired.md`. **The page and the photos (Callum, 9
  Nov 2026).** The page is "summaries, individual slips on a sub screen",
  with "the selections listed in aggregate with win or lose" and "an all time
  profit" as its headline: "I need to keep motivated." "Carry the styling
  from the paddy tool." "Photo upload. Can you add an upload button on the
  page which goes to Qwen": Render stores the photo and hands it over when
  the Hub asks; it still reads nothing and runs nothing in the background.
  Fairs come from the Paddy board, and a bet that is not on it is "neutral
  EV. Better to be overly cautious": its fair is its odds, and it is marked.
  "Start fresh": slips placed before 9 Nov 2026 stay stored and count
  nowhere. The design is
  `docs/superpowers/specs/2026-11-09-aw26-qwen-design.md`. **The one
  scheduled job (Callum, 10 Nov 2026):** "empty the files out at 4am daily -
  i'll never be uploading then". At 04:00 London the upload folder loses
  every file no row points at (a coupon, a slip or a queued photo), so an
  upload cut off halfway leaves nothing behind for long
  (`app/orphan_files.py`). Rows are never touched and a file written in the
  last hour stays. It reads no photo; it is the only background job that
  touches AW 26's files. **One cash ecosystem (Callum, 10 Nov 2026):**
  AW 26's figures are real cash. A refund's bonus is a free bet, and free
  bets come only from AW 26's refunds. A refunded slip returns £0 cash and is
  valued as the cash bet it is, with nothing for the bonus ("free bet is B").
  The free bet is recorded as its own slip when it is placed, offer `free`:
  it puts no cash down, its EV is counted on the day it is placed, and it
  pays its winnings only, never the stake. Its EV errs cautious ("i'd prefer
  to err on the cautious side of value recording"): the lower of its full EV
  and its value at its own odds as if fair, `stake × (odds − 1) / odds`. Its legs take their fairs
  from the Paddy board like any slip's, a leg not on it its own odds.
  (`aw26/offers.py`.) **Paddy's board, kept (Callum, 10 Nov 2026):** "we need a rolling list of
  selections". A slip's photo may be read hours after it was placed, when its
  game or line has left the live board, so the Paddy sweep keeps every line
  it prices: a row when a line's price or fair moves, before kick-off only,
  kept 14 days after kick-off (`paddy_lines`, `app/cards/history.py`).
  HubAI values a slip off the board as it stood at the slip's printed time
  (`GET /api/paddy/board-at?at=`), not the live board; a leg not on it then
  is still neutral, its fair its odds. This is Paddy's sweep writing rows,
  the one background write AW 26 relies on; no message, no page. **The
  slips HubAI reads (Callum, 11 Nov 2026):** "you should ignore doubles
  they're not in the project scope": AW 26 records Paddy Power accumulators
  only; a slip not printed as an accumulator (a double, a multiway) or from
  another bookmaker is failed with a reason, not recorded. "paddy make
  mistakes on payout calcs. always calc your own": the total odds, max
  return and bonus printed on a slip are never sent to Render, which does
  its own sums. "free bets will always say BONUS at the top of the slip":
  such a slip is a free bet, offer `free`. The slip photos "can't be made
  public": no photo goes into git, and nothing in the repo carries a
  slip's receipt number, barcode or QR code. **The Hub's AW 26 loop (9 Nov
  2026, the spec):** the Hub daemon gains an AW 26 loop that talks to
  Render. While the Hub has Render's address and key, once a minute it
  takes the oldest waiting photo and starts HubAI on it, one at a time
  (`hub/puntmore_hub/aw26_loop.py`, the runbook
  `hub/deploy/hermes-skills/puntmore-aw26/`). The loop is off until the
  reading has been proved on real slips (the spec, "Prove first"):
  `PUNTMORE_AW26_READ=1` in the Hub's `.env` turns it on.
- **The vocabulary.** A **bet** is a selection and a price. A **value bet** is
  a bet an internal tool found (Paddy or 2-Up pricing a market against a fair
  line). A **tip** is a bet from an external source (a tipster's email, a
  page, WhatsApp, or Callum asking for one by hand), which may carry its own
  fair price, the one HubAI judges it on. A **price** is a raw row the Scraper
  service reads for the Paddy board, which turns prices into value bets: a
  Paddy Power line off a Paddy page, or a fair price the Scraper reads from
  Bookie Bashing for Paddy's saves (`bb-saves`, posted to
  `/api/paddy/saves-fair`). The Scraper service hands up two kinds of row,
  prices and tips, and Scraper control routes them. Finder is the tips board: the tips HubAI has judged,
  its feed the ones it offered; a row there is "a tip on Finder". The Bet
  Placer places bets from all three feeds whatever their kind. (6 Nov 2026,
  Callum)
- **The Console is the one control surface**, reachable from anywhere
  through a private tunnel; `me` links to it. Render holds no Hub config and
  no Hub commands (the 5 Nov rule stands).
- **A phone holds one or more bookmaker accounts**, in the bookmaker's app
  and in the phone's browser.
- **Third-party clients run the same Bet Placer on 2-Up only.** Paddy and
  Finder are Callum's. The Bet Placer's key on the Hub carries `accabonus`,
  `cards`, `finder` and `ingest`; a third party's carries `accabonus`.
- Dropped names: Worker, betting agent, client engine, placement bot,
  placement service, bet-placing service, private engine, local AI, local
  model (except for llama-server itself), sub-client, Bet Finder
  orchestrator, candidate (tip or bet), Finder row, link daemon, the `2up`
  host, shalgo.

## The two boxes

- **Hub** is Callum's Strix Halo box on a residential connection; **Render** is
  the cloud service. (5 Nov 2026, Callum)
- **HubAI is the Hub's AI**, a peer of the Hub's other four sub-components.
  It is the Hermes layer: profiles chief of staff (default),
  betting-supervisor, scraper-manager, betting-client-manager and
  software-supervisor, all on one model, Qwen3.5-122B under llama-server
  (alias `qwen`); no second, cheaper model. (4–5 Nov 2026, Callum)
- **Render is one Docker web service**; a push to `main` that changes `render/` or
  `render.yaml` deploys it, and no other push does (12 Nov 2026, Callum: a deploy empties the
  boards held in memory, so a Scraper or Hub merge must not cause one; before that, every push). It
  serves the main domain and `me` from that one deploy, and is **not expected to scale beyond this**; do not design
  for scale. (5 Nov 2026, Callum; hosts 6 Nov 2026)
- **One repository for both boxes** (`CMclarty/puntmore`); the directory says
  which box. Nothing reaches `main` except through a pull request; agents work
  on branches in their own worktrees. (5 Nov 2026, Callum)
- **The repo is the single source.** The specs, the architecture and this
  register live here and nowhere else. (5 Nov 2026, Callum)

## Where the logic lives

- **Pricing and the boards live on Render; sizing, placing and the only book
  live in the Bet Placer; every page load lives in the Scraper service**
  (`scraper/`). Render never loads a bookmaker page and never places a bet.
  (5 Nov 2026, Callum; sizing moved to the Bet Placer 6 Nov 2026) The one exception is the live
  dogs Betfair reader, `dogsreader/` (Callum, 1 Dec 2026: "It's a different use case"; below,
  2 Dec 2026).
- **Finder is judged on the Hub by HubAI** (`docs/finder-spec.md`). A tip
  (email, page, WhatsApp) has no fair line of ours: HubAI judges it from the
  tip's own price and fair price, advises a stake or asks Callum, and posts the
  verdict to Render as a tip on Finder; the Bet Placer sizes it. The old line
  "the model never prices a bet" is struck. Tips on Finder are Callum's only,
  through the `finder`
  grant and the `me` host. (6 Nov 2026, Callum)
- **OddsPapi prices what it covers; the Scraper service reads every page any
  tool needs and fills what OddsPapi lacks**, so the sites see a residential
  IP and a real browser. (6 Nov 2026, Callum)
- **Three boards, one Bet Placer.** Paddy, 2-Up and Finder are the sources of
  bet value; the Bet Placer reads their three feeds, sizes across all of them,
  runs the phones and keeps the records. Its Console page gets a sizing page.
  (6 Nov 2026, Callum)
- **OddsPapi prices Paddy, 2-Up's Pinnacle side and the coupon tracker;
  odds-api.net prices Hills** (2-Up's bet365 price comes from Bookie Bashing's
  tracker since 18 Nov 2026, below). Callum, 11 Nov 2026: "now we have a provider for william hill odds
  lets build that out"; "update the planning documents with the 2nd
  providor"; "Oddspapi is a subscription". odds-api.net is the second odds
  provider; OddsPapi stays. TheOddsApi stays removed. Goalscorers is parked;
  if it returns it uses OddsPapi. (5 Nov 2026, Callum; Hills 11 Nov 2026,
  Callum)
- **Hills has no saves.** Callum, 11 Nov 2026: "Remove saves on hills".
  (11 Nov 2026, Callum)
- **Hills shows William Hill's 11.5 corners line**; the 11.5 exclusion is
  Paddy Power's rule only. Callum, 11 Nov 2026: "add the 11.5 corner lines".
  (11 Nov 2026, Callum)
- **Hills takes the Scottish Premiership; no other tool does.** Callum,
  2 Dec 2026: "Can you add Scottish premier league in for the hills tracker
  only". Its fixtures can be picked as the target on any day, priced on
  odds-api.net ("Scotland Premiership" there). Paddy, 2-Up and the coupon
  tracker are unchanged. (2 Dec 2026, Callum)
- **Paddy and Hills take the FA Cup and the EFL Cup.** Callum, 15 Dec 2026:
  "Can we add both cups to the paddy and hills tools please". The Paddy tool
  sweeps both cups on OddsPapi on top of the shared list, in the same three
  requests a book. On Hills a fixture of either cup can be picked as the
  target in any round, on any day (before, only its final could); the
  Champions League stays final only. 2-Up and the coupon tracker are
  unchanged. The builder's calls, not Callum's: which two cups "both cups"
  names; any round and any day on Hills; the Paddy saves, fouls, SOT and WOP
  prices stay Premier League only, as the Scraper reads them. (15 Dec 2026,
  Callum)
- **Paddy's saves and team fouls are Callum's alone.** Callum, 17 Dec 2026:
  "Remove saves and team fouls from everyone apart from me". The Paddy feed,
  the kept board (`/paddy/board-at`) and the value feed serve goalkeeper
  saves and team fouls only to the grant "*", which only Callum holds; the
  Paddy page offers those two markets to no one else. Team shots on target
  stay with everyone who has Paddy. The builder's calls, not Callum's: "me"
  is the grant "*"; an API key without it (the Hub's included) gets neither
  market; `/state` and `/paddy/diagnostics` are unchanged. (17 Dec 2026,
  Callum)
- **365 is one tool**: AccaBonus + 2-Up (+ goalscorers when unparked). The
  `accabonus` grant keeps its name because renaming a grant revokes accounts'
  access. (5 Nov 2026, Callum)
- **Render holds no Scraper configuration and receives no Scraper status.**
  The Scraper's configuration is `targets.toml` on the Hub, changed only
  through `scraper/targets.py` (the Console's Scraper tab, the `targets` CLI,
  HubAI's scraper-manager), never by hand while the Scraper service runs.
  (5 Nov 2026, Callum)
- **Finder's sources are Scraper targets** (`site = "generic"`) and the
  tipster mailbox; `hub/` has no browser and no budget of its own. (5 Nov 2026,
  Callum)
- **Live dogs fair prices** (1 Dec 2026, Callum). A personal tool on `me`:
  live fair prices for a greyhound race's odd v even and inside v outside trap
  groups, worked from Betfair's exchange win market by Callum's method (his
  skill `trap-group-fair-odds`), shown on his iPhone about 2 seconds behind at
  most. Dummy prices first: "that's fine, can use dummy prices for now". The
  Betfair reader, when it is built, is a service of its own, separate from the
  Scraper: "Yeah the scraper needs to be separate. It's. A different use case".
  Betfair shows old odds to a visitor who is not signed in, so that reader
  must be signed in (Callum told us this, 1 Dec 2026). The sums are done on the
  Hub; Render only relays the result, keeps the newest in memory, stores
  nothing and never loads Betfair. How the reader sits with "every page load
  lives in the Scraper service" is settled when the reader is designed (it is the one
  exception: "Live dogs reads Betfair through a reader of its own", 2 Dec 2026); slice 1
  loads no page. The builder's calls, not Callum's: the page reads a
  Server-Sent Events stream and polls JSON every 2 s while it fails; the Hub
  posts on the `ingest` grant its key already holds, because a new key grant
  needs Callum to run a command on Render; the names (`/dogs-live`,
  `/api/dogs-live/*`, grant `dogslive`, unit `puntmore-dogslive`, flag
  `PUNTMORE_DOGSLIVE`), kept apart from the Dogs P&L ledger; one race at a
  time; prices shown as old when nothing has arrived for 5 s, they are over
  5 s old, or the connection is down; the Hub sends the same state again every
  3 s, backing off to every 10 s while posts keep failing; the service is off
  until `PUNTMORE_DOGSLIVE=1`. **Decimals only** (Callum, 1 Dec 2026): "give
  numbers in decimel on the dog tool". The fair prices are worked, sent and
  shown as decimals; no fractions anywhere.
  (`hub/puntmore_hub/dogslive/`, `render/api/app/dogslive/`, `docs/dataflow.md`)
- **Live dogs lists the day's races; the race in focus is always the next to
  go off** (1 Dec 2026, Callum). Callum: "dog tool will also need to list the
  races on the betfair page as well" and "so for example, tuesday will have 3
  tracks with 8 races per". A choice of race from the phone was offered and
  turned down: "that won't work. The lag will compound". Callum: "it CAN look
  at the upcoming races, but it should only pull live prices for the race in
  focus at that time". Agreed with him: the race in focus is always the next
  race to go off, switching automatically at each off, and the phone chooses
  nothing; no tapping, no control. The page lists the upcoming races in
  off-time order (track, off time), the one in focus marked, and live prices
  are read for that one race only; the later Betfair reader watches one race
  page at a time. When the focus moves, the page never shows the last race's
  prices under the new race's name: it shows the new race as waiting until
  its state arrives. The builder's calls, not Callum's: a race has gone off at
  its scheduled off time to the second (the exchange's own "off" is not read
  yet), on the Hub and on the page alike; the whole list of upcoming races is
  sent with every post (a few kilobytes) rather than every 30 s; the list
  shows every upcoming race on the card, at most 200; the dummy's day is
  three invented tracks of eight races, 4 minutes apart, with the next day's
  card added once fewer than six races are left.
  (`hub/puntmore_hub/dogslive/source.py`, `docs/dataflow.md`)
- **Live dogs reads Betfair through a reader of its own** (2 Dec 2026). Callum's words, all of
  1 Dec 2026: the reader is separate from the Scraper, "It's a different use case"; the Exchange
  API is not the route (Betfair restricts API usage), so it reads the signed-in web page; Betfair
  shows old odds to a visitor who is not signed in, so a signed-out price is never shown as live;
  "it CAN look at the upcoming races, but it should only pull live prices for the race in focus
  at that time"; the login: "it's a dummy account", kept in an env file on the Hub, never in git.
  So the Betfair reader is the one page loader outside the Scraper service: `dogsreader/`, its
  own systemd user service `puntmore-dogsreader`, off until `PUNTMORE_DOGSREADER=1` in
  `dogsreader/.env`; `hub/` still loads no page. Its Chrome is started as the Scraper's is
  (`scraper.browser.launch_options`), with its own profile and data dir, on the Scraper's
  virtual screen; no stealth or fingerprint tooling, proxies, overrides or solvers. It keeps two
  pages at most, the greyhound card and ONE race page, the race in focus; it clicks nothing but
  the sign-in's "Log In" and has no code path that clicks a price or types a stake. It signs in
  with plain fill and click, once per logout, at most 3 in 6 hours, never a two-factor code; a
  challenge, a failed sign-in or the limit stops it until `python -m dogsreader resume`. It hands
  the Hub's live dogs service one file a second (`dogsreader/handoff.py`), read by
  `hub/puntmore_hub/dogslive/betfair.py` when `PUNTMORE_DOGSLIVE_SOURCE=betfair` (the dummy stays
  the default); a file over 3 s old, signed out, not live or about another race gives no price,
  so the page shows the prices as old or waiting. The price fed to the sums is Callum's rule
  (his skill `trap-group-fair-odds`, already `sums.py`): each trap's best back and best lay as
  the page shows them, the chance the average of 1/back and 1/lay, 1/back with no lay; a trap
  not in the market is left out. Its parsers come from real pages saved signed out on 1 Dec 2026;
  what was not seen there (a signed-in page, a suspended or in-play race, a non-runner, how the
  page updates) is listed in `dogsreader/pages.py` and read as "unreadable, say so" until a live
  run shows it. The builder's calls, not Callum's: a new top-level package and unit rather than
  a part of `hub/` or the Scraper; one file a second as the hand-off; the race in focus moves at
  its scheduled off, to the second, not at the page's own suspended or in-play mark (unseen, and
  the Hub and the page move then too); the card reloaded every 15 minutes and on a new London
  day, its DOM read every 30 s; at most 40 loads an hour and 5 s between loads; the 3 s age
  limit; 30 s for a sign-in to take; only race statuses seen (none, PARADING, APPROACHING) are
  read, any other is unreadable; signed in means the page's header drawn with none of the
  signed-out marks seen on 1 Dec; a `removed-runner` row (the page's own template class) is a
  non-runner, left out; the cookie banner is left alone; the login read from `dogsreader/.env`
  into the reader alone, never its environment; the Hub updater restarts the reader only when a
  pull changes `dogsreader/` or the Scraper modules it imports (a restart reloads its pages and
  may cost a sign-in). After review the same day, because Callum bets off these prices and
  everything fails closed: it runs in OBSERVE mode (signs in, keeps and saves its two pages, never
  live) until a mark only a signed-in page carries has been read off a saved page; LIVE mode
  (`PUNTMORE_DOGSREADER_LIVE=1`) refuses to start until then. Live then needs, every second, the
  race page's own signed-in mark (never the card's older word), the race read whole (every row
  drawn, at least 5 runners with a back price, each price on Betfair's ladder and agreeing with its
  button's fractional title, a lay above its back) and the price cells seen moving within 20 s near
  the off (10 minutes), 60 s further out, a still page reloaded at most once a minute. A card is
  dated by the day it was loaded, so a failed reload after midnight leaves no card. It starts only
  on the Scraper's screen, gives every page call a time limit, opens a closed page again, exits for
  systemd on a hung pass or 30 failed passes in a row, and has 3 GB of memory. These numbers are
  the builder's calls. (`dogsreader/AGENTS.md`, `docs/dataflow.md`)

## Scraping conduct

- **Real, live Chrome on the Hub itself**: the real binary, the real GPU,
  the real fonts, one persistent profile; its screen is its own virtual one
  on that GPU (below). The point is to
  minimise the risk of countermeasures, so a container on a virtual display
  does not satisfy it (measured 5 Nov 2026: no WebGL at all inside the
  container). The Docker image is a fallback for a box with no screen only.
  (26 Oct 2026, reaffirmed 5 Nov 2026, Callum)
- **No stealth or fingerprint tooling, no solvers, no proxies, no fake input,
  no user-agent or navigator overrides.** The one deliberate departure from
  Playwright's defaults is that Chrome's `--enable-automation` flag is not
  passed and AutomationControlled is off. (26 Oct 2026, Callum)
- **The Scraper's Chrome has its own screen.** It runs on a virtual
  1920x1080 screen (`puntmore-screen.service`: a headless sway on the box's
  real GPU), not on Callum's desktop, so nothing it does can take his screen;
  it runs whether or not he is logged in. The screen is viewed over VNC on
  this machine only (`127.0.0.1:5910`), which is how a person signs in by
  hand. It is still one real Chrome with the box's graphics and fonts;
  nothing about the browser is overridden. This replaces the own-workspace
  rule of the same day, which made Chrome drag the desktop to its workspace.
  (11 Nov 2026, Callum)
- **The Scraper's behaviour is one catalogue, changed live.** Its limits,
  timings and clicks are declared in `scraper/behaviour.py`, each with its
  default; Callum changes any of them while it runs, from the Console's
  Behaviour pane or `python -m scraper behaviour`, within 60 seconds and
  without a restart, and every change is logged (`data/logs/behaviour.log`).
  HubAI does not change them. What a block means (a 24 h cool-off and a human
  `resume`; nothing retries), never answering a challenge, and which hosts a
  job may load stay code. The defaults are the budgets this rule replaced:
  Paddy Power 15 loads/h with quiet hours 01-07, Bookie Bashing 8/h, generic
  sources 60/h and 400/day. (12 Nov 2026, Callum; replaces "Budgets are
  code", Oct 2026)
- **The Scraper never adds to a betslip.** On a bookmaker's pages it clicks only a cookie banner and a game's market
  tabs, and a click is not pressed when the page has moved under the pointer; a site's betslip
  seen holding a selection is alerted (`sites.py` `betslip`). A selection nobody chose was
  found in Paddy's betslip on 12 Nov 2026. (12 Nov 2026, Callum)
  A page is learned with `python -m scraper look` (a few named clicks and selections on a
  job's open page, then saved), which is refused for Paddy Power pages. (12 Nov 2026,
  Callum: "build all those then")
- **The Scraper says when it is not working.** One alert, and one when it clears, for a
  stalled loop (3 minutes; the watchdog restarts it at 10), a job failing the same way
  (15 minutes), and a running job with pages open that has handed over no rows (60 minutes);
  the thresholds are behaviour settings, 0 turns one off. They go where a block's alert goes:
  `data/alerts.log`, the Console, and the webhook when one is set. (12 Nov 2026, Callum)
- **Bookie Bashing is not a Finder source and the 2-Up rescue model is tuned
  against BB's 2-up tracker by hand.** (5 Nov 2026) **The Scraper may run
  Bookie Bashing jobs**: `bb-saves` (Paddy's saves fair odds) and others as
  Callum asks for them, each a job on the Console inside Bookie Bashing's
  load budget. The rule that `bb-saves` was the single named exception to
  "Bookie Bashing is never automated" is removed. (12 Nov 2026, Callum:
  "remove that rule"; before that, 11 Nov 2026: "reenable the bb scraper")
- **The Scraper signs in to the sites its jobs need.** Each with Callum's own
  login from the Scraper's `.env`, one `Form` per site in `scraper/login.py`:
  Bookie Bashing (`BB_USERNAME`, `BB_PASSWORD`) and Team Casino (`TC_USERNAME`,
  `TC_PASSWORD`; the site `teamcasino`). The limits are the same for every
  site: one attempt per logout, at most `login.max_signins` sign-ins in
  `login.window_h` hours for each site, a failed attempt (or a logout with no
  login in `.env`) backs off with the page left open and waits for a person
  or `resume <site>`, which gives one more try at once, and the password is
  never written. It never types a
  two-factor code and never answers a challenge. (13 Nov 2026, Callum: "the
  scraper needs to know how to login to the needed sites"; replaces "the
  Scraper signs in to Bookie Bashing itself", 11 Nov 2026: "bb will need to be
  able to login")
- **The Scraper reads only games kicking off within 48 hours.** One live setting
  (`games.within_h`; a listing job may carry its own `within_h`, 0 for no limit; `bb-saves` follows the main setting only) covers every job
  that reads games: `bb-saves`, and a listing job, which opens a match only inside that
  window, reading kick-off times off the listing. With none that near a job rests: its pages
  are closed and nothing loads until 48 hours before the next game it saw, or a day,
  whichever is sooner (`python -m scraper wake <job>` ends a rest by hand). (12 Nov 2026,
  Callum: "I wouldn't want to waste budget on scraping games more than 48 hours out";
  bb-saves since 11 Nov 2026) A request (below) is not a job: it may read games further
  out. (Callum, 26 Nov 2026) The live setting is 72 hours since 1 Dec 2026 (see "Saves are
  priced per goalkeeper", under Pricing); the code's default stays 48.
- **The Scraper reads Paddy Power on request, outside Paddy's budget.** `python -m scraper
  ask` (`scraper/ask.py`; Claude Code on the Hub) has the running Scraper read Paddy Power
  match pages now, one at a time, each in a tab of its own, clicking nothing but the cookie
  banner, the result in `data/requests/done/`. One request runs at a time. A request's loads
  are recorded apart, shown on their own line in `status`, and spend none of Paddy's hourly
  and daily budget. (Callum, 26 Nov 2026: "Paddy budget should be disregarded for requests
  made.") A request also skips Paddy's quiet hours and may read games more than 48 hours
  out; it keeps the gap between loads (`paddypower.load_gap_s` and the spacing across sites)
  and stops at once on a cool-off, and a challenge on a requested load is a block like any
  other (every Paddy page closed, the cool-off, `resume`); nothing answers it. (Callum,
  26 Nov 2026)
- **The saves jobs are never stopped by the budget.** Callum, 1 Dec 2026, about the
  goalkeeper saves scraping: "Do not stop this ever because of budget. But do make sure the
  tool is reusing the same tab where possible". A Paddy Power or Bookie Bashing job may be set
  `no_budget = true`, only through the targets CLI (`python -m scraper targets set <job>
  --no-budget true`; the Console refuses it); it is meant for the two jobs that feed saves, the
  Paddy sweep (`pp-epl-most`) and `bb-saves`. Such a job's page loads and market-tab clicks are
  never refused for its site's hourly or daily load count. Its loads are still recorded and
  still count in the site's totals, so `status` may show a site over its limit and every other
  job of that site stays held by the count. For such a job the ceiling is the spacing between
  loads (`<site>.load_gap_s`, `load.any_gap_s`, and its own `stale_min`, `every_min` and
  relist; a load that fails waits these like any reload). What still stops it: a site's
  cool-off after a block (a challenge is never answered, and the cool-off still needs its hours
  and a `resume`), the site's quiet hours, the job's window, days and `until`, and disabling the
  job; the hosts rule and the sign-in limits hold too. Tab reuse: a reload or a recycle
  (`recycle.hours`) opens a fresh page in place of the old one in the same tab slot and costs
  one load; what this decision stops is tabs being thrown away earlier than their settings say.
  Old code silently drops the field, so the Scraper and the Hub (which imports the targets
  library) are restarted on the new code before it is set. (1 Dec 2026, Callum)
- **The Paddy sweep may hold watch pages for the saves** (2 Dec 2026). Callum: "there are 8
  prem games tomorrow that will all have saves at least". The sweep's six clicked match pages
  (`max_tabs`, clamped 0..6, unchanged) are shared by three competitions, so only two or three
  of a day's Premier League games had Paddy saves prices. A matches job may now also hold
  `watch_tabs` further match pages, opened like any match page and then no market tab is
  clicked: nothing beyond what the runner does to any page it loads (every load settles with
  a wheel scroll down and back). Such a page
  stays on Paddy's first tab, Popular, where the goalkeeper saves markets keep refreshing
  (seen live), and `pp_most` reads them as it reads any match page; it has no corners or cards
  rows, and their absence deletes nothing, fails nothing and raises no alert. How many is not
  tuned: Callum, 2 Dec 2026, "the limit should just be the same as the league list, so IIRC
  it's like 6 or 7 leagues". The job covers every game in the window from every league it
  lists (its `url` and `matches.listings`, the league list); `watch_tabs` (0..60, default 0)
  set to 60, the ceiling in code, lets the list decide, and every page taken with games still
  without one is said in the job's log and status, never silently. Listing urls come from
  Paddy's real pages and are set by a person through the targets CLI. Watch pages keep every
  existing limit: the same load path through the guard and the pacer, `open_gap_min` between
  any two openings, `tab_max_hours`, the recycle, the stale reload, the budget or
  `no_budget`, quiet hours and the window. `watch_tabs = 0` is the sweep as it was. The
  Scraper's memory is watched as it is set (MemoryMax 16G; 6.3G at its peak with six clicked
  pages and the other jobs), a lower number the brake. The builder's calls, not Callum's: an
  int with a ceiling of 60 rather than an on/off switch (it was built, and a lower number
  serves as the brake); watch pages take the links the clicked pages do not, in the opener's
  own order (each listing in page order, the competitions in turn); a clicked page that
  closes frees its slot for the first link in that order with no clicked page, and when that
  link is open as a watch page it is promoted in place (clicked from then on, no reload)
  rather than a further game opened beside it; a game never holds two pages; `watch_tabs`
  changes in place (a lower number closes the newest watch pages, unretired); a `watch_tabs`
  of 0 is not written to `targets.toml`; no shorter gap for watch pages. Old code drops the
  field when it rewrites `targets.toml`, so the Scraper and the Hub run the new code before it
  is set. A match page closed at `tab_max_hours` whose game is still inside the window is no
  longer retired: the opener may open it again, under the same pacing (before, it stayed off
  until the job changed or the Scraper restarted); the builder's call, found in the same
  work. Callum on 11 Nov 2026, in the design brief for the Paddy saves job
  (`docs/superpowers/specs/2026-11-11-scraper-jobs-paddy-saves-design.md`, not this
  register): "One page is more than enough to rotate around 50 matches and get accurate
  prices. That's one page open." That one-page rotation was never built; his words of 2 Dec
  2026 above set how many pages the sweep holds now. About 50 matches is the scale he named
  then, which the ceiling of 60 watch pages (66 match pages with the six clicked) covers.
- **The sweep opens games on their own day, and says why it opens nothing** (2 Dec 2026).
  On the morning of 2 Dec the sweep, with nine leagues and room for 14 watch pages, opened its
  six clicked pages and then nothing for an hour, saying nothing. Paddy's listings put the
  day's games under a "Today" header (seen on the listing saved on 1 Dec 2026), and the
  listing reader read no kick-off under it, so no game was ever opened on its own day: that
  morning the eight Premier League games of the evening were all under "Today", and the
  only Premier League link the job could open was Thursday's one. The reader now takes
  "Today" as today. When the opener has room for a match page and opens none, the job says
  why in its status and once in its log (no game left to open, with how many links have no
  kick-off read; the guard's reason; the open gap or the pacer once they have held ten
  minutes). A clicked page whose click round finds neither Corners nor Cards offered becomes
  a watch page while there is watch room, freeing its clicked slot for the next game; it may
  take one again once its page is fresh. `matches.listings` holds up to 9 further leagues, so
  a job holds ten (Callum, 2 Dec 2026: "yeah all ten is good"). `tab_max_hours` is at least
  an hour. The builder's calls, not Callum's: that rule for a page with no market tab to
  click; the ten minutes before the open gap or the pacer is written to the log; the floor of
  an hour.
- **The saves fairs' coupon adds ten competitions** (2 Dec 2026): `bb_saves_coupon` adds the
  same ten the bet builder reader walked (`bb_saves.COMPETITIONS`, one list, in its order:
  English Premier League, English Football League Cup, the three UEFA competitions, English Sky
  Bet Championship, Spanish La Liga, Italian Serie A, German Bundesliga, French Ligue 1), in
  place of the three of 1 Dec. A refresh is then up to 32 actions on Bookie Bashing (the
  press, the clear, and three for each competition listed with games); one not on the coupon
  tool's list costs nothing and one listed with no games costs its select, each said, neither
  failing the refresh nor resting the coupon while others have games. On 1 Dec 2026 the
  tool's list held five of the ten (the Premier League, the Championship, La Liga, Serie A,
  the Bundesliga); only the Premier League and La Liga have been seen added.
- **The capture hears a page through a CDP session of its own** (2 Dec 2026; the builder's
  finding). Callum, on the Scraper's memory: "no, that's way to much memory". Live on 2 Dec,
  two hours after a restart with 12 pages open, the Playwright driver held 4.9 GB and Chrome
  5.1 GB of the service's 10.4 GB. The cause, reproduced on a local page that polls a local
  feed: Playwright's driver keeps the newest 10,000 Response objects of its connection alive
  (its dispatcher limit; nothing the client can change), and a Response whose body was read
  keeps the body; the capture read every textual XHR, fetch and document body with
  `resp.text()`, so the driver held about the last 10,000 responses' bodies, ~5 GB at Paddy's
  polls (`getMarketPrices` about 465 KB on average, up to 1 MB), more on a busier day.
  Measured: with 50 KB polls the driver grew 650 MB over 10,000 responses and then held
  there; a response listener that reads no body, 120 MB; no listener, 5 MB. No handle,
  route, tracing or other listener in the Scraper adds to it. The capture now reads HTTP
  through a CDP session of the page's own (`Network` events, each body read with
  `Network.getResponseBody` once it has arrived); the driver passes the events on and keeps
  nothing (1,200 polls of 200 KB: 378 MB before, 0 to 2 MB after, `test_capture_memory.py`;
  ten pages, 12,000 polls of 100 KB: 1.3 GB before, 75 MB after, Chrome 14 MB a page more).
  Its ring, pins, `keep_first`, `last_activity`, refusals, disk samples and what every parser
  reads are as before: a response is judged at its headers as Playwright's event judged it (a
  403 or 429 counted, the sign-in's own response dropped, a main document counted, whether or
  not its load then finishes) and read once all of it has arrived. A POST whose post data
  cannot be had is taken for a sign-in and dropped, as one Playwright could not decode was. A
  body that arrived but that Chrome no longer holds (pushed out of the session's buffer, too
  big for it, gone with a navigation) is counted, shown in the job's status, and still counts
  as the page receiving, so a busy page is not reloaded as quiet. The browser, its launch and
  what a page sees are unchanged, and no limit or default moved. `status` gains a line: the driver's, Chrome's and the Scraper's
  own memory. The builder's calls, not Callum's: the CDP session (no Playwright setting bounds
  what it keeps); Chrome's buffer for that session, 16 MB a page and 8 MB a body (a busy
  page's renderer holds that much more; enough, since a body is read as soon as it has
  arrived, but a backlog of more than that on one page loses its oldest bodies); websocket
  frames left on Playwright's event, which keeps nothing; Playwright's response event kept
  only where a session cannot be opened, said in the job's log and status (a session half set
  up is detached first). What the session does not see, where Playwright's event did: a
  page's workers' and cross-site iframes' requests; that every job still reads is to be
  checked live, as are the driver's memory and Chrome's over a full run.
- **Corners and cards are no longer clicked** (2 Dec 2026). Callum: "We don't need corners and
  cards anymore". The Paddy sweep no longer clicks Corners or Cards. The live job's
  `market_tabs` was empty (`[]`) from then, so its match pages stayed on Paddy's first tab,
  Popular, where the saves and team fouls are; since 10 Dec 2026 it is `["Shots"]` (team shots
  on target, below), so its clicked pages click Shots and its watch pages stay on Popular. The code that reads Paddy's "most corners / most cards" three-ways
  (`pp_most`'s most rows, Render's `cards/most.py` and its fair-only rows) and the clicked-page
  machinery for them are still in the tree; their removal is owed, in a pull request of its own.
- **Never guess a tip.** Parsers are written from real pages only; a parser
  that cannot read the page returns nothing and `min_rows` raises the alarm.

## 2-Up and the Bet Placer

- **2-Up is a one-way feed of current value bets and nothing else.** It judges
  bet365's early-payout match-result prices (in two modes since 18 Nov 2026,
  below) and serves the rows that are value, over HTTP, to two readers: the Bet Placer
  and the 2-Up tab as the manual backup. No account and no ledger on Render:
  nothing is reported back and Render keeps no log of bets. The global
  `TWOUP_KILL_SWITCH` empties the feed. (6 Nov 2026, Callum;
  `docs/2up-engine-spec.md`)
- **The 2-Up edge is proven. Do not spend effort questioning it.** The rescue
  table is tuned by hand against BB's tracker as part of testing. (5 Nov 2026,
  Callum)
- **2-Up feeds two modes, one of them Bookie Bashing's Early Payout Tracker.**
  Callum: "the 2up feeds two modes, with one being a passive scrape of the
  bookie bashing feed https://www.bookiebashing.net/trackers/early-payout-tracker/#/"
  and "the dynamic will be that bookie bashing is a 'trusted' source, but
  pinnacle feeds will sometimes capture much more rapid movement, which will
  show value. both are valid". The two modes are Bookie Bashing's and
  Pinnacle's, and bet365's price comes from the tracker. (18 Nov 2026,
  Callum; how it is built, and the defaults Callum has not decided,
  `docs/2up-engine-spec.md`)
- **The Bet Placer is a black box for now.** Its outside is fixed: it reads the
  three feeds, sizes, places, keeps the only book and posts `placed` / `gone`
  to Finder. Inside it are a **phone interface** and a **staking logic**,
  designed when the box is opened (`docs/placer-spec.md`). (6 Nov 2026, Callum)
- **Phones are driven through DeviceFarmer** at a local port on the Hub; bet365
  bets go through the phone's browser, not the app; Callum can take manual
  control of any phone the same way. (6 Nov 2026, Callum)
- **How a Finder tip is staked: HubAI advises, the Bet Placer decides.** HubAI
  judges from the tip's own price and fair price and puts its advised stake on
  the tip on Finder; the Bet Placer sizes every bet itself. (6 Nov 2026, Callum)
- **Dry-run is the default** in every Bet Placer; Callum switches it off after
  two weeks of clean dry-run, nobody else. **The kill switch is a file**
  (`hub/data/KILL`); anyone may turn it on, only Callum turns it off. (spec)
- **No auto-retry and no re-routing of a failed bet.** `failed` is recorded and
  escalated to HubAI, full stop. A changed price re-runs the sizing at the new
  price (that is the spec, not a retry). Every placement is idempotent on its
  bet id. (spec)
- **The Scraper's drop files are `hub/PROTOCOL.md` + `hub/schemas/`**: the
  `scraper_tips`, `scraper_event` and `scraper_prices` envelopes; a change
  touches the Scraper and the Hub in one pull request. (6 Nov 2026; prices
  11 Nov 2026)
- **The Hub checks the Scraper's prices folder every 10 seconds** and posts
  what it finds to Render on the ingest key. Callum, 11 Nov 2026: "Ten
  seconds". (11 Nov 2026, Callum)

## Operating the Hub

- **The Hub updates itself** from `main` every 10 minutes
  (`puntmore-update.timer`, `hub/deploy/update.sh`); nothing is pulled by
  hand after the first install. (5 Nov 2026)
- **The Console** (`puntmore web`, `http://127.0.0.1:8090`) is how a person
  sees what every Hub sub-component is doing; its actions need a token.
  (5 Nov 2026, Callum)
- **The Scraper's jobs are a list on the Console's Scraper tab**: one tile per
  job (a row of `targets.toml`) with its target, its schedule (how often,
  which days, until when) and its own log. A person on the Console and
  HubAI's scraper-manager can add, change, pause and remove any of them.
  (Callum, 11 Nov 2026: "each job is a separate, you know, tile or separate
  entry with a target, a duration, logs, and then Hermes can manually change
  or add any of these") Each job shows as one row saying what it is doing
  now; its target, schedule, log and actions open from the row, and the form
  that adds a job opens from a button. (Callum, 12 Nov 2026: "simplify the
  scraper console page to make this easier to see")
- **The Scraper service runs as the user service `puntmore-scraper` on its
  own virtual screen** (`puntmore-screen`), data in `/opt/puntmore-scraper/data`, updated by the same
  timer. (5 Nov 2026, Callum)
- **Secrets live in `.env` files only**; a gitleaks pre-commit hook guards
  commits. Databases and build metadata are never committed.

## Agents

- **Claude Code agents** work in isolated worktrees on branches, open pull
  requests, and are reviewed before merge; they read this file first. HubAI's
  profiles follow the runbook skills under `hub/deploy/hermes-skills/`.
  (5 Nov 2026)

## Product, pricing and design (July–Oct 2026, Callum)

The older product decisions, settled while the coupon tracker was built.

### Coupons and accounts

- **Keep the coupons/legs model.** Do not reintroduce sets/versions/matches or
  the Mon–Wed/Sat/Sun set navigation.
- **Syndicate model**: 4 members, shared data, all equal. No roles, no per-user
  partitioning. Auth is in-app sessions (bcrypt + signed cookie); no JWT, no
  registration, no password reset. (Edited 25 Nov 2026, Callum: the one
  exception to "no roles" is the Users page below, held only by a `*` account.)
- **Accounts live in the database and are managed on the Users page on `me`**
  (`/users`, the `admin` tool; API `/api/admin/users`). The page adds a user
  (username, password, tools), changes a user's tools and removes a user, and
  nothing else. It is held ONLY by an account whose grant is exactly `*`:
  `admin` is never granted by name, the page never offers it, and an API key
  (even one holding `*`) cannot use it. A `*` account can be neither changed
  nor removed there, and nothing there sets `*`. `AUTH_USERS` only bootstraps
  an empty database (it creates accounts only when the users table is empty
  and never regrants one); `app/users.py` is gone, and the accounts it created
  stay as rows. Removing a user ends their sessions at once, and a session
  is tied to its account, so one made again under a removed name does not
  revive an old sign-in. Sessions from before this change are not accepted:
  everyone signs in once after the deploy. (25 Nov 2026, Callum)
- **Image OCR upload, not CSV/XLSX.** OCR is auto-confirm: rows save and price
  immediately, with inline edit and re-scan.
- **The coupon cleanup window is 8 days**, and deletes both database rows and
  the stored image files, never one without the other.
- **Coupon kick-off times are GMT.** The time printed on a coupon is stored
  naive and read back as UTC everywhere (countdown, kicked-off sweep); no
  local-time conversion, which would shift every kick-off by an hour through
  BST. (July 2026)
- **Coupons are structure, not inference.** OCR transcribes the whole grid,
  every market block keyed by its printed heading, each pair positional, and
  the app matches headings and assigns sides in code. The model is never asked
  which block to read or which team a price belongs to; one photo of a sheet
  fills every market printed on it. (July 2026)
- **One issue per (type, period); the newest upload is the coupon.** A new
  upload replaces the previous one of the same type and period, row and image
  both, but only once it has read rows, so a failed or empty scan never takes
  a working coupon with it. Different periods of one type coexist. (July 2026)
- **An issue is addressable, and the newest one is the default.**
  `/t/<code>/<coupon_id>` is one issue; the ladder combination, the fixture list
  and the counts are per issue. Opening a type resolves to its most recent
  window; `/t/<code>/all` spans every issue.

### Pricing

- **Fair odds are computed in-house by de-vigging raw prices** with the power
  method (`odds/utils.py`): solve k where `Σ(1/price)^k = 1`, `fair =
  price^k`. Vendor-supplied de-vigged fields are cross-check only. `margin`
  stays the raw overround. Applies to every tool. (June 2026)
- **Incomplete markets go unpriced.** De-vigging needs the full outcome set; a
  vigged price mislabelled as fair is worse than no price.
- **Win-and-Over is derived** from a calibrated score grid, never priced as
  moneyline × over: result and total goals are correlated.
- **Derived-market thresholds come from measured backtest calibration**, not
  assumption. Until measured: provisional 8% with the uncertainty band shown.
- **OddsPapi bills per request, not per response**; the fixture list is
  billable. Budget and refresh tiers are in `render/api/AGENTS.md`. No provider
  picker in the UI.
- **Never call external APIs from core logic**: everything goes through the
  seams (`OCRProvider`, `OddsProvider`, `NotificationProvider`).

- **Props: player props, Paddy Power against Pinnacle, Callum's alone** (17 Nov 2026).
  Callum: "I've added player props to the paddy power oddspapi feed. Go through and catalogue
  what pinnacle offer, then match it to Paddy and create a new personal value tracker just for
  me", "Match only", "Just do a bet tool similar to the main paddy", "Don't worry about
  results", "Have it on render but only for me". Both books come from OddsPapi, off the boards
  the Paddy sweep already fetches. The fair is Pinnacle's two sides for the same player, the
  same statistic and the same number, de-vigged; a Paddy line Pinnacle does not price at that
  number is left out, never estimated from a neighbouring line. No results, settling or bet
  log. A `me` tool behind the `props` grant, held by Callum's account and by no API client.
  Built before Pinnacle's props reached the feed (Callum: "assume they will and carry on"), so
  its diagnostics say so in one line while that lasts.
- **Saves are priced per goalkeeper** (1 Dec 2026), because that is how Paddy sells them:
  "Goalkeeper To Make N Or More Saves" (N = 3..10 on Paddy's page, 26 Nov 2026), and no
  match-total saves market. The fair
  is Bookie Bashing's for that keeper (`bb-saves`, one team at a time in the bet builder,
  never the two combined), stored per game, side and line; a match-total row is no longer
  used. Paddy's saves prices are scraped from Paddy's page, never OddsPapi. Callum,
  11 Nov 2026: "The saves prices come from paddy and bookiebashing, oddspapi has nothing to
  deal with it". The window is the Games setting: Callum, 1 Dec 2026, "It should only scrape
  for games in the next 72 hours" (`games.within_h` set to 72 that day).
  Callum, 1 Dec 2026: "set a limit of 10 odds as the upper limit and 1.1 as the lowest".
- **The saves fairs are read off Bookie Bashing's Betbuilder Coupon** (1 Dec 2026), parser
  `bb_saves_coupon`, on `https://www.bookiebashing.net/tools/daily/#/coupon`: one table prices
  every keeper's "N or more saves" for every game added, where `bb_saves` drives the bet
  builder one keeper and one line at a time (about 70 seconds of clicking, selecting and
  typing in every pass of the Scraper's loop, and it does not get round every game). Callum,
  1 Dec 2026: "Actually I think the betbuilder coupon tool might be a faster way of pulling the
  whole coupon in one request", and, once it was shown working, "ok great, lets use that in the
  tool". Its first aim is the load on Bookie Bashing, ahead of freshness. Callum, 1 Dec 2026:
  "technically the prime target is reducing scraping load on BB", and "the fair odds very
  rarely change, it's the paddy odds that get cut and change". So between refreshes a call
  touches nothing and reads the table already drawn. A refresh comes every
  `bb.coupon_update_every_s` (its own setting, 3600 s by default, 600 to 5400), on a new
  London day, and on a fresh page: "Update Data" pressed, the tool's data dot seen not green
  and then green (a dot that stays green is no proof), "Clear Games", each competition added
  again, the table drawn; only then are the fairs fresh, from the time of the press. That is
  11 actions with three competitions (up to 32 with the ten since 2 Dec 2026: "The saves
  fairs' coupon adds ten competitions", under Scraping conduct). Nothing seen on 1 Dec 2026
  shows that "Update Data" alone re-prices the table
  (not one fair moved across a press), nor that clearing and adding alone fetch new data, so a
  refresh does both; a live check, a fair seen to move on a press alone, could cut it to the
  press. A reload loses the coupon and its games (seen 1 Dec 2026), so a fresh page first
  chooses the coupon and adds one competition for the "Update Data" button: about 15
  actions and the load. The parser marks the page active on calls that work, and on failing
  ones for their first 30 minutes, then lets it go for the runner's stale reload; fresh pages
  otherwise come from the recycle and restarts, and the job's `every_min` is cleared when it
  is switched over. Steady state is about 11 actions an hour on Bookie Bashing (up to 32 with
  the ten); each failure
  path is held by a per-job clock that a reload or restart does not reset, its worst hour
  stated in the parser's docstring. Old fairs are never posted as fresh: rows are handed over
  only while the fairs are under 6600 seconds old, and each carries `fresh_at`, the press's
  time; Render's `/api/paddy/saves-fair` ages the fair from it instead of from each minute's
  re-send, so no saves fair is priced more than 2 hours (`FAIR_MAX_AGE_S`) after the refresh
  that made it. A row without `fresh_at` (`bb_saves`, an older Scraper) is aged from its post,
  as before, so the Scraper, the Hub and Render can be updated in any order. Its rows are
  otherwise `bb_saves`' rows, posted to the same route. It depends on what is in
  Callum's Bookie Bashing account, made by hand: the eight presets `Home 3 Saves` ...
  `Home 10 Saves` (the keeper's N or more saves, saved under the bookmaker "Paddy Power") and
  the saved coupon `Keeper saves` holding them. The Scraper never writes to the account from
  this parser: it presses only "Clear Games", "Add Game(s)" and "Update Data", selects only
  that coupon, a competition and "all" games, and types nothing; a missing coupon is said,
  never made. One job runs it: a second page running it is refused. `bb_saves` stays as the
  fallback, and the `bb-saves` job keeps it, until the new parser has run live and the job's
  `parser` is changed by a `targets` edit (Callum's, after a live check of what its docstring
  lists as not yet seen); the `bb-coupon-look` job is removed first, as two tabs on one coupon
  would undo each other. The builder's calls, not Callum's: the competitions it adds (the
  three the Paddy sweep covers: English Premier League, Spanish La Liga, Italian Serie A;
  since 2 Dec 2026 the ten of "The saves fairs' coupon adds ten competitions", above); a
  refresh being the press and the games added again; the one-competition bootstrap on a fresh
  page; fairs handed over until 6600 seconds old; the retry clocks (10 minutes for a
  bootstrap, a failed refresh and a coupon that did not take; 5 minutes between presses); 30
  minutes of failing before a page is let go; a coupon left empty resting an hour, doubling;
  a coupon whose games are all hidden kept open, not rested; adding started again when
  midnight passes mid-way; a call held to about 20 seconds; a keeper's line shown twice gives
  no row; Render's ingest taking `fresh_at`, rather than the parser posting only once a
  refresh (which would trip the no-rows alert and lose an hour's fairs to one failed post).
- **Team fouls, the saves' process** (2 Dec 2026). Callum: "in addition to the saves bets, same
  process but for team fouls", and, to the plan, "ok, build it". Paddy sells "Team To Commit N
  Or More Fouls" per team (TEAM_TO_COMMIT_<N>_OR_MORE_FOULS, two runners named by team, N = 9..16
  on the Popular tab and 8..16 on Cards & Fouls, seen 2 Dec 2026) on the same arrival event-page
  as the goalkeeper saves. The Paddy sweep's parser (`pp_most`) reads them from that payload with
  no further load or click, by the saves' rules (one row per team and N, `team_fouls`, sent only
  while fresh, a watch page included), posted with the saves to `/api/paddy/most-prices`. The fair
  is Bookie Bashing's for that team and N, to come from the same Betbuilder Coupon reader with nine
  presets `Home 8 Fouls` ... `Home 16 Fouls` in Callum's account; their table rows had not been
  seen on 2 Dec 2026, so that reader is not changed yet. Render takes the fairs on
  `POST /api/paddy/fouls-fair` (`ingest`): one team's "N or more" per row, `line` N − 0.5 as the
  saves fairs, `fresh_at` aged as theirs. Render prices them with the saves' code, generalised
  over a market (`cards/saves.py`, `cards/fouls.py`), on stores of their own; the feed's `market`
  is `fouls`, the pick "Liverpool 10+ fouls", the diagnostics a `fouls` block; the Paddy page
  shows them where and as it shows the saves rows. Paddy's fouls prices come from Paddy's page,
  never OddsPapi, as the saves'. The builder's calls, not Callum's: the saves' limits for fouls
  (Paddy's price from 1.1 to 10, the 15-minute and 2-hour ages, +100% a misread, the minimum
  edge); one alert per team per game, as per keeper; `n` accepted from 1 to 30; a fair row with no
  `side` refused ("no side"); the names (`team_fouls`, `team_fouls_<side>`, `fouls`); a whistle
  for its market glyph on the page; a remembered market filter turning on a market it never knew
  (so the fouls show without a tap).
- **Team shots on target, the fouls' process** (10 Dec 2026). Callum, 2 Dec 2026: "Add team
  shots and team shots on targets to the paddy tracker as before"; 10 Dec 2026: "Go live with
  team sot and team Fouls". Paddy sells "Team To Have N Or More Shots On Target" per team
  (TEAM_TO_HAVE_<N>_OR_MORE_SHOTS_ON_TARGET, N = 3..15 listed on 9 Dec 2026). Unlike the saves
  and fouls they are not on the Popular tab nor in the arrival event-page: Paddy lists them on
  the Shots tab, so `pp_most` reads them from the event-page a click on Shots brings (pinned by
  the capture), and only a clicked page whose job's `market_tabs` has "Shots" sends them; a watch
  page never does. One row per team and N, `team_sot`, by the fouls' rules, posted with the saves
  and fouls to `/api/paddy/most-prices`. The fair is Bookie Bashing's for that team and N, to
  `POST /api/paddy/sot-fair` (`ingest`), the fouls fairs' body and rules (the reader came on
  14 Dec 2026, below). Render prices them as a third `PerTeamMarket` (`cards/sot.py`) on stores of their own; the
  feed's `market` is `sot`, the pick "Tottenham 5+ shots on target", the diagnostics a `sot`
  block; the Paddy page shows them where and as it shows the fouls rows. A team's plain shots
  (TEAM_TO_HAVE_<N>_OR_MORE_SHOTS), the match's shots and the each-half markets are not read.
  The builder's calls, not Callum's: the fouls' limits and alert rule for SOT (as the fouls took
  the saves'); `n` 1 to 30; the names (`team_sot`, `team_sot_<side>`, `sot`, `/api/paddy/sot-fair`);
  the pill's label "Shots on target" and a goal frame with a ball for its glyph. The live job's
  `market_tabs` has been `["Shots"]` since 10 Dec 2026. Not yet done: the parser's test runs the rule on a real fouls
  market relabelled, since the 2 Dec 2026 Shots payload it was to be cut from had been rotated out
  of the samples: a fixture from a real Shots payload is owed.
- **WOPs, the saves' path** (12 Dec 2026, Callum). A WOP ("What Odds Paddy") is a prebuilt bet
  builder Paddy Power prices. Callum wants three per team checked for value: the team 1+ goals
  and 5+ corners; the team 2+ goals and 6+ corners; the team 1+ goals, 5+ corners and the other
  team 2+ cards. They go through the same Scraper-to-Render path as the goalkeeper saves, team
  fouls and team shots on target, not through a separate on-demand tool. Callum: "I like that
  approach", and "I want it to be sort of one sort of hub or portal for the scraper". Paddy's
  prices are read off the match pages the Scraper job `pp-epl-most` already holds; the fairs
  will come from a Bookie Bashing Betbuilder Coupon; Render pairs the two; the WOPs show on the
  Paddy page. The one-game-at-a-time builder pricing (PR #89, the `price` request of
  `docs/superpowers/specs/2026-11-26-check-on-demand-design.md`) was closed, and that design is
  replaced by this entry. Built first (slice 1), Paddy's side only: `pp_most` reads the five
  `#WhatOddsPaddy - ...` markets (`PRE_MATCH_COMBO_-_...`) of the arrival event-page and the
  page's price polls, listed on the Popular tab, so with no further load or click and on a
  watch page too, and posts one row per team and WOP, `market: "wop"`, `wop` `1g5c`, `2g6c` or
  `1g5c2k`, with the saves to `/api/paddy/most-prices`; Render holds them in memory
  (`cards/wop.py`, the saves' 15-minute age) and reports them in `GET /api/paddy/diagnostics` →
  `wop`. Still to come: the fair's reader and its route (`/api/paddy/wop-fair`), the pairing on
  (event, side, WOP), the feed rows and the page. The builder's calls, not Callum's: the names
  (`wop`, `1g5c`, `2g6c`, `1g5c2k`, `/api/paddy/wop-fair`); a WOP read only by Paddy's own wording
  of it, matched whole (any case), with the event's own team names, as Paddy wrote every team on
  the nine games of 11 Dec 2026; a market taken as a WOP market only by both its name and its
  type; the same WOP in two markets one row when the prices agree and none when they differ.
- **Team fouls and team SOT fairs come from the bet builder** (14 Dec 2026). Callum's
  instruction is "Go live with team sot and team Fouls" (10 Dec 2026, above); how they go live
  is the builder's choice made to carry it out, not Callum's own design. Bookie Bashing's fair
  for a team's "N or more fouls" and "N or more shots on target" is read off its bet builder
  (`/tools/betbuilder/`), one team and line at a time, not off the Betbuilder Coupon: the
  coupon does not generalise these presets. Nothing is created in Callum's Bookie Bashing
  account: no preset, coupon, saved bet or tracker entry; the reader presses only "Update
  Data" and types only in the line box. The parser is `bb_team_stats` (BB Player/Team Stats,
  then BB xFouls or BB xSOT, English Premier League, Player the team, Over, Period Match); the
  Scraper job `bb-team-stats` that runs it is added and enabled after the deploy. It posts
  both markets to one route, `POST /api/paddy/team-fair` (`ingest`), each row carrying
  `market` (`fouls` | `sot`) and stored by that market's rules; `/api/paddy/fouls-fair` and
  `/api/paddy/sot-fair` stay. A price is kept only when the bet text names the game, the team,
  "Over <line>" and the stat, and Total Odds has settled; a game whose Player list does not
  name the team gives no row (no match total, no summed players). The builder's calls, not
  Callum's: the bet builder as the source; one route with `market` rather than two jobs;
  English Premier League games inside the job's window only; fouls N = 9..16 and SOT N = 3..15
  (Paddy's listed lines); one team and stat a call, nearest kick-off first, each read again
  after an hour, so about 45 ladders an hour and, past that, the furthest games lapse; "Update
  Data" pressed only when there is a read due and the page's data is an hour old, watched a
  minute for landing, a failed pull held 10 minutes; `fresh_at` the time of that pull, so a
  fair is aged from the data; a total not moved off the line before's taken only once it has
  held 3 s; a ladder ending at a fair over 50 or two lines in a row unpriced; rows held and
  sent each minute until their fair is 6600 s old.
- **Team SOT prices are re-read every click round, and a Paddy price is aged from its read**
  (14 Dec 2026). A fault, not a new decision of Callum's: on Render the team SOT rows showed
  for about 15 minutes after a match page was opened and then went (Hull v Tottenham, 14 Dec
  2026: every SOT price 1161 s old, the fouls 42 s). The Scraper's samples showed why, on that
  one game (three page loads); what follows about Paddy's page was seen there, not proven as
  Paddy's rule. Paddy's page fetches the Shots market list (the event-page naming the SOT markets) on the first click
  on Shots only; on every click on Shots, the later ones included, it polls the Shots prices
  within 2 s (getMarketPrices, about every 5 s while Shots is on screen; the prices had moved
  by the 07:30 round), and back on Popular it polls Popular's markets alone. At about 1 MB
  every 5 s the capture's ring and pins let the Shots market list go within two minutes (64
  rows handed at 07:02:14, 38 and no SOT at 07:03:45), so every later Shots poll was read as
  prices of unknown markets, and Render, which aged a price from its post, kept the last ones
  15 minutes more. "Shots clicked, nothing new" meant no new market list, not no new prices.
  Now a match page keeps, for each market tab clicked, its newest market list and its two
  newest price polls for the page's life (`scraper/capture.py`, `clicked`), so each round's
  Shots poll re-reads the SOT; every Paddy saves, fouls, SOT and WOP row carries `fresh_at`,
  when the payload its price came in arrived, and Render ages Paddy's price from it, never
  from a later post, so a price resent each minute is never shown newer than its read; and a
  click round is read in the same tick. The clicks, their pace, the behaviour settings and
  `targets.toml` are unchanged. With `click.every_s` at its default (600 s times 0.8 to 1.4,
  8 to 14 minutes between rounds; up to 841 s seen on 14 Dec 2026) a SOT price is 0 to about
  14 minutes old on Render, inside the 15; a round later than that lets it go until the next
  one, at its true age. The loop clicks one page's round at a time, so with several clicked
  pages (and watch pages to load) a round can run late, and that page's SOT rows then drop
  until its next round. 14+ and 15+, on the market list but never polled on that game, go
  15 minutes after a page's first round. The fixture from a real Shots payload owed since 10 Dec 2026 is cut
  (`scraper/tests/fixtures/pp_most/12-*` to `16-*`). The builder's calls, not Callum's:
  keeping each tab's payloads rather than changing the round (ending a round on Shots, or
  alternating, would leave the saves, fouls and WOPs unpolled for up to 14 minutes, and the
  page already polls Shots during the 15 to 20 s the round stays there); two polls and eight
  tabs kept per page; `fresh_at` on every Paddy per-team and WOP row, not on SOT alone (the
  others are polled every 5 s, so it changes little for them); an unreadable `fresh_at`
  refusing its row; the round read in the same tick. Hardened the same day after review, also
  the builder's calls: the polls a page keeps are at most 6 MB (`PIN_BYTES`), the oldest
  poll of the tab holding the most going first, and a tab's only poll only when every tab is
  down to one; a market list is never dropped for that cap (Paddy sends it once), bounded on
  its own, one a tab of at most 6 MB; the newest poll of each market set is kept (up to four
  sets a tab), not the newest two, so a cycle's other calls cannot push the Shots poll out; a
  market list is replaced only by one whose events include the held one's and that names at
  least as many markets; a click round that leaves a job's market tab with no market list
  held says "clicked, no market list kept" in the job's status and log; and Render keeps,
  for each line, the price read last, so a post sent late never replaces a fresher price,
  unless the held price is already past 15 minutes by Render's clock (a step back of the
  Scraper's clock would otherwise lock the line).

### Design

- **Paper theme.** `--paper #FCFBF8`, `--zebra #F4F2EC`, `--ink #1A1A18`,
  `--muted #6B6862`, `--faint #9C988F`, `--line #D8D5CD`,
  `--line-strong #BBB7AD`, `--accent #2F7D55`, `--accent-soft #E1EFE7`.
  System sans for UI, mono for all numbers. Caveat is flow-diagram annotation
  only, never in the app.
- **Mobile-first PWA.** Single column, safe-area insets, capped width on
  tablet, bottom tab bar, touch targets ≥44px.
- **The Paddy board is a homage to Paddy Power (8 Nov 2026, Callum).** White
  ground, black text, a band in paddypower.com's own green (`#004833`)
  holding the name, the prices' age and the filters on one line, Paddy's
  yellow for a changed filter. Value is filled green at 110%+ and purple at
  120%+. KO is its own column. The min-value filter and the Top 5 line are
  gone. Hills, the same page, takes its own band colour. Whether every tool
  gets a homage to its own bookmaker is open. Details:
  `render/frontend/AGENTS.md`, "The Paddy board's look".
- **The paper theme is not pinned (8 Nov 2026, Callum).** It is the incumbent
  look, kept by refinements, but open to replacement by a later redesign.
  Product truth for design work is `PRODUCT.md` at the repo root (written
  with the impeccable plugin's `init`): puntmore.com is for Callum and a few
  invited people, used on a phone near kickoff; it is not sold.
