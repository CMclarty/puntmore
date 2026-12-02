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

## Rules

- **Nothing that could place a bet.** It clicks nothing but the sign-in form's "Log In" and
  types nothing but the login into the form's two fields. No price cell, no betslip, no tab, no
  cookie banner, no scrolling or pointer. `tests/test_no_bets.py` reads the source and fails on
  any other page action, and on a price cell or the betslip named outside the parser.
- **Never a signed-out price as live.** Betfair shows old (delayed) odds to a visitor who is not
  signed in (Callum, 1 Dec 2026). The race page is opened only once signed in, and `live.json`
  carries traps only for a race read signed in this second with nothing unseen on its page. The
  Hub's source refuses a file that is old (over 3 s), signed out, not live, or about another race.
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
- `reader.py` - the loop (`Reader.tick`, once a second), the stop file, `run`.
- `signin.py` - the sign-in and its limits (`data/signin.json`).
- `handoff.py` - `live.json` (the Hub's contract, `tests/test_contract.py`) and `status.json`.
- `config.py` - settings from `dogsreader/.env` and the environment.
- `__main__.py` - `run`, `status`, `resume`, `check FILE [--card]` (a saved page, offline).

## Switching it on (Callum)

1. `cp dogsreader/.env.example dogsreader/.env`; set `BETFAIR_USERNAME`, `BETFAIR_PASSWORD`,
   `PUNTMORE_DOGSREADER=1`.
2. `cp dogsreader/deploy/puntmore-dogsreader.service ~/.config/systemd/user/ && systemctl --user
   daemon-reload && systemctl --user enable --now puntmore-dogsreader` (the Scraper's screen,
   `puntmore-screen`, must be installed; it is started with it).
3. `python -m dogsreader status` until it says signed in and LIVE (watch the screen over VNC,
   `127.0.0.1:5910`, the first time).
4. In `hub/.env`: `PUNTMORE_DOGSLIVE_SOURCE=betfair`, then `systemctl --user restart
   puntmore-dogslive`. The page's "Dummy prices" label goes with the dummy.

The Hub updater restarts the unit, where it is enabled, only when a pull changes `dogsreader/` or
the Scraper modules it imports (`update.READER_PATHS`).

## Checks

```
PYTHONPATH=hub:. ~/.venvs/puntmore/bin/python -m pytest dogsreader/tests -q
~/.venvs/puntmore/bin/python -m dogsreader status
~/.venvs/puntmore/bin/python -m dogsreader check <saved race page>      # what the parser reads; loads nothing
journalctl --user -u puntmore-dogsreader -f
```
