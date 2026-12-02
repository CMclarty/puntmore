# dogsreader/ — rules for the Betfair reader

`docs/decisions.md` is read first and wins ("Live dogs reads Betfair through a reader of its
own", 2 Dec 2026); the repo's `CLAUDE.md` applies here too. This is the Betfair reader for the
live dogs tool: the one thing that loads Betfair, and nothing else.

## What it is

Its own service, `python -m dogsreader run`, the systemd user unit `puntmore-dogsreader`
(`deploy/puntmore-dogsreader.service`). Separate from the Scraper (Callum, 1 Dec 2026: "It's a
different use case") and from `hub/`, which never loads a page. One Chrome, started as the
Scraper starts its Chrome (`scraper.browser.launch_options`: the installed Chrome, no
`--enable-automation`, AutomationControlled off, nothing else changed), with its OWN profile and
data dir (`dogsreader/data/`, git-ignored), on the Scraper's virtual screen (`puntmore-screen`),
never on Callum's desktop. Signed in to Betfair with the dummy account in `dogsreader/.env`.

It keeps at most two pages: the greyhound card (`pages.CARD_URL`; loaded at start, every 15 min
and on a new London day, its DOM read every 30 s) and ONE race page, the race in focus: always the
next race on the card to go off, by its scheduled off time to the second (the Hub's and the page's
rule). Its DOM is read once a second (no request); at the off the same tab goes to the next race.
Callum: "it CAN look at the upcoming races, but it should only pull live prices for the race in
focus at that time". It hands over `data/live.json` once a second (`handoff.py`), which the Hub's
live dogs service reads (`hub/puntmore_hub/dogslive/betfair.py`) when
`PUNTMORE_DOGSLIVE_SOURCE=betfair`; the Hub does the sums and posts to Render.

## Two modes: OBSERVE first

Callum bets off these prices, so everything fails closed, and a signed-in page has never been
seen. **OBSERVE** is the default and, until a signed-in mark is known, the only mode: it signs in,
keeps its two pages, reads them, and saves them (`data/saved/<London time>-<why>/`: `card.html`,
`race.html`, their `.url`, `screen.png`) once signed in, 5 s after each race page loads,
whenever the race status changes and at the off, just before the tab leaves the race, at most 40 saves a London day, the 120 newest kept.
`live.json` never says live in OBSERVE. **Saved pages are of the signed-in account and may show
its name and balance: they stay in the data dir, git-ignored, never copied into the repo or a
fixture without being checked and cut.** They are how a signed-in page, a suspended or in-play
race and a non-runner get seen before anything is trusted.

**LIVE** (`PUNTMORE_DOGSREADER_LIVE=1`) refuses to start while `pages.SIGNED_IN_MARK` is None:
fill it in from a saved signed-in page (a selector only a signed-in page carries; `#ssc-hw` is
not one, it is an empty div before the header is drawn) with a fixture cut from that page, in a
pull request. Then a race is live only while, every second, the race page's OWN read shows the
mark and no signed-out mark (the card's older answer never counts), the race was read whole
(`pages.parse_race`: every row drawn, at least 5 runners with a back price, every price on the
ladder and agreeing with its title, a lay above its back), and its price cells (prices or money)
moved within 20 s when the off is within 10 minutes, 60 s further out (or the page loaded that
recently). A page still for longer is not live and is reloaded at most once a minute, under the
load cap.

## Rules

- **Nothing that could place a bet.** It clicks nothing but the sign-in form's "Log In" and
  types nothing but the login into the form's two fields. No price cell, no betslip, no tab, no
  cookie banner, no scrolling or pointer. `tests/test_no_bets.py` reads the source and fails on
  any other page action, and on a price cell or the betslip named outside the parser.
- **Never a signed-out price as live.** Betfair shows old (delayed) odds to a visitor who is not
  signed in (Callum, 1 Dec 2026). The race page is opened only once the page shows no sign-in
  form, and `live.json` carries traps only in LIVE mode, for a race read whole this second whose
  own page shows the signed-in mark and whose prices are moving. The Hub's source refuses a file
  that is old (over 3 s), signed out, not live, about another race, or with fewer than 5 runners
  or any price off the ladder.
- **Sign-in** (`signin.py`): plain fill and click with `BETFAIR_USERNAME` / `BETFAIR_PASSWORD`
  from `dogsreader/.env` (read into a dict when a sign-in is due, never into the environment,
  never logged or written), once per logout, at most 3 in 6 hours, each written down before it is
  sent. Never a two-factor code.
- **It stops rather than answer.** A challenge or refusal (`scraper.browser.blocked`: HTTP 403 or
  429, a Cloudflare check), a sign-in that does not take within 30 s, the sign-in limit, or no
  login in .env: it writes `data/stopped.json`, loads and presses nothing more, keeps nothing
  live, leaves its pages for a person to look at over VNC, and says why in its status. `python -m
  dogsreader resume` starts it again and forgets the sign-ins sent (one more try at once).
- **Loads are few and spaced**: 5 s between any two, at most 40 an hour (a brake; a busy evening
  needs about 20), a failed load waits 60 s. Only `https://www.betfair.com/exchange/plus/` pages.
- **It recovers or exits.** Every page call has a time limit (15 s; a load 30 s); a page that has
  closed is opened again under the load cap; a pass that hangs past 90 s is ended by a watchdog
  that exits the process, and 30 failed passes in a row exit it with 3, so systemd restarts it
  (5 starts in 10 minutes, then the unit stays failed). `MemoryMax=3G`: two pages at the
  Scraper's measured 0.35-0.9 GB a page, and the browser.
- **Only on the Scraper's screen.** `run` refuses to start (exit 1) unless its DISPLAY is the one
  `puntmore-screen` wrote to `$XDG_RUNTIME_DIR/puntmore-screen.env` and no Wayland display is set,
  so running it by hand in a desktop terminal cannot open a window on Callum's desktop.
- **Chrome's "save password?" offer is left alone.** The Scraper's launch has no setting for it
  and adding one would change the browser; nothing clicks the offer, so nothing is saved.
- **Parsers come from real pages only** (`pages.py`, whose docstring lists what was seen and what
  is NOT yet seen). An unseen state (a race status other than none / PARADING / APPROACHING, a
  suspended cell, a row it cannot read, a page it cannot tell is signed in) is unreadable and
  said, never guessed. Fixtures in `tests/fixtures/` are cut from the pages saved on 1 Dec 2026
  (signed out, no account data); a test that needs an unseen state derives it from them and says
  so.
- **The price rule is Callum's**, his skill `trap-group-fair-odds`: the reader hands over each
  trap's best back and best lay as the page shows them (a trap with no lay offer has lay null; a
  non-runner's row is left out), and the Hub's `sums.py` works each trap's chance as the average
  of 1/back and 1/lay, or 1/back with no lay.
- **The Scraper never depends on it.** It imports `scraper.browser` (launch options, the display
  check, the challenge check) and nothing from the Scraper imports it. `dom.py` is a copy of
  `scraper/parsers/dom.py` (`tests/test_dom_copy.py` keeps them equal): importing
  `scraper.parsers` would load every Scraper parser.
- **No test loads a page or starts a browser**; `playwright` is imported only inside `run`.

## Module map

- `pages.py` - the parsers (card, race, signed in or not), the selectors, `EXTRACT_JS` (copies
  only the parts read, in the same markup, out of a page: read-only).
- `reader.py` - the loop (`Reader.tick`, once a second), OBSERVE's saves, the stop file, the
  screen check, the watchdog, `run`.
- `signin.py` - the sign-in and its limits (`data/signin.json`).
- `handoff.py` - `live.json` (the Hub's contract, `tests/test_contract.py`) and `status.json`.
- `config.py` - settings from `dogsreader/.env` and the environment.
- `__main__.py` - `run`, `status`, `resume`, `check FILE [--card]` (a saved page, offline).

## The first OBSERVE run (Callum)

1. `cp dogsreader/.env.example dogsreader/.env`; set `BETFAIR_USERNAME`, `BETFAIR_PASSWORD`,
   `PUNTMORE_DOGSREADER=1`; leave `PUNTMORE_DOGSREADER_LIVE=0`.
2. `cp dogsreader/deploy/puntmore-dogsreader.service ~/.config/systemd/user/ && systemctl --user
   daemon-reload && systemctl --user enable --now puntmore-dogsreader` (the Scraper's screen,
   `puntmore-screen`, must be installed; it is started with it). Best begun 20 minutes or more
   before a race, so a race page is seen parading, approaching and as it stands at its off.
3. Watch it over VNC (`127.0.0.1:5910`) and with `python -m dogsreader status`: "mode observe",
   "looks signed in", the race in focus, "saved pages N today".
4. The saved pages land in `dogsreader/data/saved/` (on the box's checkout, `~/Projects/puntmore/`).
   Hand them to an agent to read on the box (never commit them): the signed-in mark, what a
   suspended / in-play / finished race shows, a non-runner, whether the prices move by themselves.
   Leave the PUNTMORE_DOGSLIVE source on the dummy meanwhile.

## Going live, later

Once `pages.SIGNED_IN_MARK` and anything else the saved pages teach are in, in a reviewed pull
request: `PUNTMORE_DOGSREADER_LIVE=1` in `dogsreader/.env`, restart `puntmore-dogsreader`, wait for
"LIVE" in its status, then `PUNTMORE_DOGSLIVE_SOURCE=betfair` in `hub/.env` and restart
`puntmore-dogslive`. The page's "Dummy prices" label goes with the dummy. If the reader dies, the
page keeps the last prices, greyed and marked old (Render keeps the last state it was sent).

The Hub updater restarts the unit, where it is enabled, only when a pull changes `dogsreader/` or
the Scraper modules it imports (`update.READER_PATHS`).

## Checks

```
PYTHONPATH=hub:. ~/.venvs/puntmore/bin/python -m pytest dogsreader/tests -q
~/.venvs/puntmore/bin/python -m dogsreader status
~/.venvs/puntmore/bin/python -m dogsreader check dogsreader/data/saved/<dir>/race.html   # what the parser reads; loads nothing
journalctl --user -u puntmore-dogsreader -f
```
