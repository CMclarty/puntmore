# Puntmore architecture

Two boxes. **Render** prices markets and serves the boards; it never loads a bookmaker page and
never places a bet. The **Hub**, Callum's box on a residential connection, runs one program in
five parts: it reads every page, judges tips, and is where bets are placed from. The names are
the register's (`docs/decisions.md`, "Names and structure"); the register wins over this file.
Update this file in the same pull request as the change it describes.

*As of 11 Nov 2026. State: **live** built and running · **built** built and tested, not yet in
daily use · **to build** specified, not started · **parked** code kept, switched off.*

## The picture

```mermaid
flowchart TB
  subgraph RENDER["RENDER — one Docker web service; two hosts"]
    direction TB
    subgraph MAIN["main domain — every public tool, the login, the API"]
      PADDY["Paddy board<br/>corners, cards, goals, saves vs Paddy Power<br/><i>live</i>"]
      T365["365 tool<br/>with the 2-Up board inside<br/><i>live</i>"]
      PUB["Coupon tracker · Hills<br/><i>live</i>"]
    end
    subgraph ME["me — Callum's personal tools; on the main domain until ME_HOST is set"]
      FINDER["Finder board<br/>Callum's tips, judged on the Hub<br/><i>live on the main domain until ME_HOST is set</i>"]
      PERS["Dogs · Virtuals · P&amp;L · Kelly · shop<br/><i>live on the main domain until ME_HOST is set</i>"]
      AW26["AW 26<br/>Callum's Paddy slips and their photo queue<br/><i>live on the main domain until ME_HOST is set</i>"]
      DOGSLIVE["Live dogs<br/>fair prices relayed from the Hub, in memory<br/><i>built, dummy prices</i>"]
    end
  end

  ODDS["OddsPapi<br/>Paddy, 2-Up (Pinnacle), coupons"] -- "prices (HTTPS)" --> PADDY
  ODDS -- "prices (HTTPS)" --> T365
  ODDS -- "prices (HTTPS): coupons; Hills only without ODDSAPINET_API_KEY" --> PUB
  OAN["odds-api.net<br/>Hills' prices"] -- "prices (HTTPS)" --> PUB

  subgraph HUB["HUB — Callum's box, one program"]
    direction TB
    SVC["Scraper service<br/>one real Chrome on its own virtual screen; every page any tool needs<br/><i>live</i>"]
    CTRL["Scraper control<br/>rules, routing, switches for every source's rows<br/><i>part built: targets library, inbox (tips, events, Paddy's prices), mailbox poll</i>"]
    HUBAI["HubAI<br/>the Hermes layer: chief of staff + specialists, one Qwen model<br/><i>live; AW 26 slip reading built; Finder skill to build</i>"]
    subgraph PLACER["Bet Placer — a black box for now"]
      STAKE["staking logic<br/><i>to build</i>"]
      PHONEIF["phone interface<br/><i>to build</i>"]
    end
    CONSOLE["Console<br/>every part, live; the control page<br/><i>built</i>"]
    DOGSVC["Live dogs service<br/>fair prices worked on the Hub, its own service<br/><i>built, dummy prices, off until PUNTMORE_DOGSLIVE=1</i>"]
  end

  SITES["Sites<br/>Paddy Power, tip sources; Bookie Bashing (saves, the Early Payout Tracker)"] -- "pages" --> SVC
  MAILBOX["Tipster mailbox"] -- "IMAP" --> CTRL
  SVC -- "tips and prices: drop files (scraper_tips, scraper_prices, scraper_event)" --> CTRL
  CTRL -- "prices: POST /api/paddy/saves-fair, /most-prices" --> PADDY
  CTRL -- "bet365's 2-Up prices: POST /api/2up/bb (Bookie Bashing's tracker)" --> T365
  CTRL -- "new tips (hub.sqlite); escalations" --> HUBAI
  HUBAI -- "POST /api/finder/rows" --> FINDER
  AW26 -- "slip photos: the Hub daemon takes one a minute" --> HUBAI
  PADDY -- "GET /api/paddy/board-at" --> HUBAI
  HUBAI -- "POST /api/aw26/slips/record" --> AW26
  DOGSVC -- "POST /api/dogs-live/state, about once a second" --> DOGSLIVE
  HUBAI <-->|"Telegram: questions, tips asked for by hand"| CALLUM["Callum"]
  PADDY -- "GET /api/paddy/feed" --> STAKE
  T365 -- "GET /api/2up/feed" --> STAKE
  FINDER -- "GET /api/finder/feed" --> STAKE
  STAKE --> PHONEIF
  PHONEIF -- "DeviceFarmer (local port)" --> PHONES["Phones<br/>bookmaker accounts in the app and the browser"]
  PLACER -- "POST /api/finder/rows/{tip_id}/status (placed | gone)" --> FINDER
  CONSOLE -. "reads" .- SVC
  CONSOLE -. "reads" .- CTRL
  CONSOLE -. "reads" .- HUBAI
  TUNNEL["private tunnel"] --- CONSOLE
  ME -. "links to" .- TUNNEL

  THIRD["Third-party client<br/>its own Bet Placer, 2-Up only"] -- "GET /api/2up/feed" --> T365
```

## Components

| Component | What it is | Where | State |
|---|---|---|---|
| Render service | FastAPI + React, one origin, SQLite on the disk; the main domain and `me` (`app/site.py`; `me` only once `ME_HOST` is set) | Render | live |
| Paddy | Corners, cards, goals and saves against Paddy Power (`app/cards/`); OddsPapi plus the Scraper's prices, posted by Scraper control | Render · main | live |
| 365 tool, 2-Up | bet365's offers; 2-Up (`app/twoup/`) is a served board refreshed by `twoup_refresh` and by each tracker post, read at `GET /api/2up/feed` and on the 2-Up tab: bet365's price from Bookie Bashing's Early Payout Tracker (posted by Scraper control to `POST /api/2up/bb`), Pinnacle's 1X2 from OddsPapi, two modes (`bb`, `pinnacle`); acca boost returns on OddsPapi; goalscorers parked | Render · main | live |
| Coupon tracker, Hills | photographed coupons priced off the score grid (OddsPapi); William Hill boosted bet builders, priced from odds-api.net (`app/cards/oddsapinet.py`, `app/hills/`; OddsPapi without `ODDSAPINET_API_KEY`) | Render · main | live |
| Finder | `finder_rows`, its status machine, `/api/finder/*` (`app/finder/`, `docs/finder-spec.md`) | Render · me | live, Callum only; on the main domain until `ME_HOST` is set |
| Personal tools | dogs, Virtuals, P&L, Kelly, shop | Render · me | live on the main domain until `ME_HOST` is set |
| Props | Callum's player props list: Paddy Power's player lines against Pinnacle's, computed per request from the Paddy sweep's OddsPapi boards (`app/props/`), stored nowhere | Render · me | live on the main domain until `ME_HOST` is set; empty until Pinnacle's player props reach the feed |
| Live dogs | Callum's live greyhound fair prices, odd v even and inside v outside: the Hub's latest state (the race in focus, always the next to go off, and the upcoming races) held in memory and relayed to the page as Server-Sent Events (`app/dogslive/`, `/api/dogs-live/*`); stores nothing, prices nothing, never loads Betfair | Render · me | built with dummy prices (1 Dec 2026); on the main domain until `ME_HOST` is set |
| Users | the accounts, in the database: add a user, pick their tools, remove a user (`app/accounts.py`, `/api/admin/users`); a session whose grant is `*` only, never a key; `AUTH_USERS` only bootstraps an empty database | Render · me | live on the main domain until `ME_HOST` is set |
| AW 26 | Callum's Paddy terminal slips (`app/aw26/`): the page, the slips HubAI records and the photo queue `aw_photos` the Hub takes from; Render reads no photo | Render · me | live on the main domain until `ME_HOST` is set |
| Scraper service | `scraper/`, user service `puntmore-scraper`: one real Chrome on its own virtual screen (`puntmore-screen`), its limits and timings one catalogue Callum changes live (`scraper/behaviour.py`) (Docker is the fallback for a box with no screen) | Hub | live |
| Scraper control | `targets.toml` changed only through `scraper/targets.py` (Console, CLI, HubAI); the Hub daemon's inbox of the drop files and its tipster-mailbox poll (`hub/`); posts the Scraper's Paddy prices to Render (`inbox.post_prices`) | Hub | part built |
| HubAI | the Hermes layer: chief of staff on Telegram, specialist profiles, Qwen3.5-122B under llama-server; takes every escalation; judges tips for Finder (`puntmore finder`) and takes a tip Callum asks for on Telegram; reads AW 26's slip photos, which the Hub daemon's AW 26 loop hands it one at a time, and records the slips (`puntmore aw26`, the runbook `hub/deploy/hermes-skills/puntmore-aw26/`) | Hub | live; AW 26 slip reading built, the loop off (`PUNTMORE_AW26_READ`) until proved on real slips; the Finder skill to build |
| Bet Placer | reads the three feeds, sizes, places through DeviceFarmer, keeps the only book, posts `placed` / `gone` to Finder (`docs/placer-spec.md`); starts from the placement engine in `hub/puntmore_hub/placement/` (dry-run adapter only) | Hub; third parties, 2-Up only | to build |
| Console | `puntmore web`: a card per part, the kill switch, the Scraper tab; actions behind a token | Hub | built (localhost; the tunnel is to build) |
| Live dogs service | `puntmore dogslive` (`hub/puntmore_hub/dogslive/`, unit `puntmore-dogslive.service`): its own service, apart from the Scraper; reads the day's card from a price source and the win market of one race, the next to go off, works the four fair prices on the Hub and posts them with the upcoming races to Render. Its source is the dummy (an invented day of three tracks of eight races; the default) or the Betfair reader's hand-off file (`PUNTMORE_DOGSLIVE_SOURCE=betfair`) | Hub | built; off until `PUNTMORE_DOGSLIVE=1` |
| Betfair reader | `python -m dogsreader run` (`dogsreader/`, unit `puntmore-dogsreader`): its own service, apart from the Scraper and `hub/`; one signed-in Chrome with its own profile on the Scraper's screen, the greyhound card and one race page (the race in focus), each trap's best back and lay handed to the live dogs service in a file once a second | Hub | built 2 Dec 2026, not yet run live; off until `PUNTMORE_DOGSREADER=1` |

## What crosses between the boxes

Seven HTTP flows and nothing else; no socket, no Hub endpoint on Render.

| Flow | Route | Who | Key |
|---|---|---|---|
| Paddy prices up | `POST /api/paddy/saves-fair`, `/api/paddy/most-prices` | Scraper control (the Hub's inbox) for the Scraper service | ingest key (`PUNTMORE_RENDER_API_KEY`) |
| 2-Up's tracker up | `POST /api/2up/bb` | Scraper control (the Hub's inbox) for the Scraper service | ingest key |
| Tips up to Finder | `POST /api/finder/rows` | HubAI, through `puntmore finder post` | ingest key |
| Feeds down | `GET /api/paddy/feed`, `/api/2up/feed`, `/api/finder/feed` | Bet Placer | its key: `accabonus`, `cards`, `finder`, `ingest` (a third party's: `accabonus`) |
| Placed / gone up | `POST /api/finder/rows/{tip_id}/status` | Bet Placer, through `puntmore finder status` | ingest key |
| AW 26 slips | `GET /api/aw26/photos`, `POST /api/aw26/photos/{id}/take`, `GET /api/aw26/photos/{id}/image`, `POST /api/aw26/photos/{id}/fail`, `POST /api/aw26/photos` (a photo sent on Telegram), `GET /api/paddy/board-at`, `POST /api/aw26/slips/record` | the Hub daemon's AW 26 loop takes and downloads a photo; HubAI, through `puntmore aw26`, reads the board and records the slip or fails the photo | the ingest key (`PUNTMORE_RENDER_API_KEY`), also granted `aw26` and `cards` |

| Live dogs prices up | `POST /api/dogs-live/state` | the Hub's live dogs service, about once a second (and the same state again every 3 s) | ingest key (`PUNTMORE_RENDER_API_KEY`) |

The Console also reads Render's `/api/ready`. Render holds no Hub configuration and sends no Hub
command.

## Fixed

1. **Dry-run by default** in every Bet Placer; two weeks of clean dry-run before real money.
2. **The kill switch is a file**, `hub/data/KILL`; Render's `TWOUP_KILL_SWITCH` empties the 2-Up feed.
3. **No retry, no re-route** of a failed bet; it goes to HubAI.
4. **Real Chrome, no stealth.** Limits and timings in one catalogue Callum changes live (`scraper/behaviour.py`, every change logged); a block is a 24 h cool-off, in code.
5. **Tips on Finder are Callum's only**, behind the `finder` grant and on `me` (the main domain until `ME_HOST` is set); never in the combined value feed, never offered to a third party.
6. **OddsPapi prices Paddy, the coupon tracker and 2-Up's Pinnacle side; Bookie Bashing's Early Payout Tracker gives 2-Up bet365's price; odds-api.net prices Hills.** Render keeps no record of anyone's bets.
7. **One deploy**, not designed to scale.

## Open

1. **HubAI's Finder skill** (to build): one Hermes skill that reads the new tips (`puntmore finder new`), judges each from its price and fair, asks Callum when unsure, posts the verdict (`puntmore finder post`), and takes a tip Callum types to it on Telegram. The next HubAI work.
2. **The tunnel** that makes the Console reachable from anywhere, and the link to it from `me`.
3. **The Bet Placer box**: the phone interface through DeviceFarmer and the staking logic (`docs/placer-spec.md`). It should run as its own Linux user, so no agent can read account credentials whatever a scraped page says.
4. **Set `ME_HOST` once the DNS points at Render.** Until then `me` is off and its tools (Finder, dogs, Virtuals, P&L, Kelly, the shop) are served on the main domain. The step: add the `me.puntmore.com` DNS record and the Render custom domain, check the host resolves to the service, then set `ME_HOST=me.puntmore.com` on Render.
5. **Goalscorers** returns only via OddsPapi (`PLAN.md`, Parked).
