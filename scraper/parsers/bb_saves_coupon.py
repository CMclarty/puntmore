"""Bookie Bashing fair saves prices, read off the Betbuilder Coupon, for
POST /api/paddy/saves-fair: the reader to use in place of `bb_saves`.

The page is https://www.bookiebashing.net/tools/daily/#/coupon, signed in.
`bb_saves` drives the bet builder one keeper and one line at a time, about 70
seconds of every pass of the Scraper's single loop, and does not get round
every game. The Betbuilder Coupon prices a whole coupon of presets for many
games in one table. Callum, 1 Dec 2026: "Actually I think the betbuilder
coupon tool might be a faster way of pulling the whole coupon in one
request", and, once it was shown working, "ok great, lets use that in the
tool". And the point of it, Callum, 1 Dec 2026: "technically the prime
target is reducing scraping load on BB". So the first aim here is the fewest
actions and requests on Bookie Bashing, ahead of freshness: most calls touch
nothing on the page and only read the table already drawn (LOAD, below).
And the fairs need little refreshing, Callum, 1 Dec 2026: "the fair odds very
rarely change, it's the paddy odds that get cut and change".

WHAT IT DEPENDS ON IN CALLUM'S BOOKIE BASHING ACCOUNT, made by hand through
`look` on 1 Dec 2026 and never by this parser: eight presets, `Home 3 Saves`
... `Home 10 Saves` (the keeper's "N or more saves", Over N - 0.5, saved under
the bookmaker "Paddy Power"), and a saved coupon named `Keeper saves` holding
those eight. Without the coupon the parser stops and says so; it never
creates or saves a coupon, a preset or a game list.

IT NEVER WRITES TO THE ACCOUNT. The only buttons it presses are PRESSED:
"Clear Games", "Add Game(s)" and "Update Data", through `_press`, the one place
it clicks (browser.click). The only selects it sets are the coupon (to
COUPON only), the competition and "Select Date/Game" (to its "all (N)"). It
types nothing. Delete Coupon, Save, Remove Preset, Add (a preset), Save
Current Game List, Save & Add Games, Save full session, Send to tracker, a
row's "x" and the preset toggles are never pressed.

SEEN ON THE REAL PAGE, 1 Dec 2026 (the `bb-coupon-look` job's saved pages,
data/dumps/bb-coupon-look-20261201-*; cut into tests/fixtures/bb_saves_coupon/:
keeper_saves.html from -211803/1-end, two_presets.html from -165735/2-end,
no_games.html from -211420/2-end):
- The tool is drawn inside `div.dashboard` with `h1.title` "Betbuilder
  Coupon". Step "1: Build Coupon Market": a field "Select Coupon" (a static
  button and a select: "Create New", then the saved coupons by name; "Keeper
  saves" last, after an earlier test coupon "Home 3 Saves") and "Delete
  Coupon"; then "Select Preset" and "Add"; then the coupon's panel: one row
  per preset (a static button with the preset's name, "All Players/Teams",
  "Teams", "Home", "Away", "Players", "Remove Preset") and "Save".
- Step "2: Select Games". Option 1 "Load Saved Game List" (select "Add New",
  a "Game List Name" box, "Save Current Game List (19 Games)"). Option 2 "Add
  from Preset Leagues" (From/To dates, "Add All Games, All Leagues", "Add Top
  Leagues", "Add Second Tier Leagues"; Option 2a "Create League List", "Save &
  Add Games"). Option 3 "Add Games": a field of a static "Add Games", the
  competition select (first option "Select Competition", disabled; a
  "Featured" group then the rest, options like "English Premier League
  (19/19)", "Spanish La Liga (16/17)", "Italian Serie A (13/13)"), a "Search"
  box, a static "Select Date/Game" and its select ("all (13)", "Sat (3)",
  "Sun (4)", "Mon (2)", "12 Dec (2)", then each game), and "Add Game(s)",
  which is not drawn until a competition is chosen.
- With games added: a row "19 Games" (static), "Clear Games", "Copy Csv",
  "Download Csv"; "Show Odds Between" with two boxes, "10 games hidden (no
  odds)" and "Update Data" (class is-excellent); then "Selections" and the
  table, columns x, Event, Bet, Kickoff, Back Odds (a box, "1"), Fair, EV %
  ("—"), Bookmaker (a select, "Betfred"), Group (a select, "Private"),
  Tracker ("Send to tracker"). With none: no count row, no table.
- Each preset is priced for both teams: Bet is the preset's name and a last
  word, "Home" (the home team's keeper) or "Away" (the away team's). With
  the Keeper saves coupon: 144 rows, 9 games x 8 presets x 2 sides, and no
  other word. With a two-preset coupon (Home 3 Saves, Away 3 Saves) each
  preset also had a row ending "match", and the "Away 3 Saves" rows priced
  the same as the "Home 3 Saves" rows; this parser takes only `Home <N>
  Saves Home|Away`, N = 3..10.
- The fair matches the builder's: at 21:18 the coupon gave Chelsea v Crystal
  Palace "Home 3 Saves Home" 2.14 and "Home 3 Saves Away" 1.27, "Home 4 Saves
  Home" 3.96 and "Home 4 Saves Away" 1.67, and `bb_saves`, reading the bet
  builder that same minute, gave Chelsea's keeper Over 2.5 2.14 and 3.5 3.96,
  Crystal Palace's Over 2.5 1.27 and 3.5 1.67. Fairs run past 1000 at the
  top of the ladder (5293.17 for Man City v Leeds "Home 10 Saves Home"),
  written plainly with two decimals and no thousands comma.
- Kickoff: "20:00" for a game that day, "19:30 tomorrow", and "20:00 Thu"
  (Tottenham v Fulham, Thursday 3 Dec, seen on Tuesday 1 Dec), London time.
- Games more than about three days out are not in the table: "10 games
  hidden (no odds)" of 19 (the Premier League's next round, the weekend).
- At 16:58 there were 20 Premier League games; at 21:14 "English Premier
  League (19/19)", Coventry v Ipswich (20:00 that day) gone from the list.
- After the coupon was saved (21:14), choosing "English Premier League" and
  pressing "Add Game(s)" added 19 games (Select Date/Game showed "all (19)"
  by itself, as "all (20)" did at 16:58). Choosing "Spanish La Liga (16/17)"
  next and pressing "Add Game(s)", and then "Italian Serie A (13/13)" and
  pressing it, added NOTHING: still "19 Games", the table only the Premier
  League's 9 priced games. In both of those pages Select Date/Game showed
  empty, though its list held "all (13)" and the rest. So after a
  competition is chosen this parser sets Select Date/Game to its "all (N)"
  option itself, and checks that the game count rose after each "Add
  Game(s)"; when it did not, it says so.
- There is a second "Update data" (small d) in the tool's own navigation bar,
  a link with a red dot. It is never pressed: the coupon's "Update Data" is.

ASSUMED BUT NOT YET SEEN (check each live, with `python -m scraper look
<job>` and a dump, before the job is switched over):
- that choosing "all (N)" in Select Date/Game after a second competition
  makes "Add Game(s)" add that competition's games (how to add a second
  competition has not been seen working at all);
- what "Update Data" does to the table: whether it empties and redraws it,
  how long that takes, whether the fairs move, and what it fetches (if it
  is the bet builder's own pull, about 60 MB, two presses an hour are what
  `bb_saves` pulls); the parser presses it at most every
  `bb.coupon_update_every_s` and waits up to UPDATE_WAIT_S for rows;
- whether the page keeps the fairs current without "Update Data" (a page
  just loaded is taken as fresh: the first press is one interval after it);
- whether choosing a competition or "Add Game(s)" sends requests (the games
  are added at most every GAMES_MAX_AGE_S);
- whether "Clear Games" asks for a confirmation (a browser dialog is
  dismissed by Playwright, so the games would stay: the parser says so and
  adds nothing on top of them);
- what the page shows right after a reload: whether the selected coupon and
  its games survive it, and whether "Select Coupon" then shows "Create New";
- whether choosing the coupon keeps or drops the games already added;
- whether games that have kicked off leave the table (they are left out by
  the window either way);
- kickoff wording for games further out than a weekday: a date ("12 Dec",
  as the Select Date/Game groups are named), an ordinal ("28th", as the bet
  builder writes them) or "dd/mm" are read; anything else is skipped;
- whether "tomorrow" and a weekday are reworded when the clock passes
  midnight with the table left drawn (a table drawn at 23:59 and read at
  00:01 would put "tomorrow" a day late);
- whether Bookie Bashing's logged-out page for this url shows a password
  box (the parser's sign of a logout) or another page (said as not the
  coupon tool).

ORDER OF A CALL (the runner calls every minute; the whole call is held to
about CALL_BUDGET_S, every Playwright call to STEP_TIMEOUT_MS, and what is not
done is carried to the next call):
1. The tool is drawn: `div.dashboard h1.title` "Betbuilder Coupon" and the
   Select Coupon field, waited for up to DRAW_WAIT_S. A password box, or a
   page that is not the coupon tool, raises CouponNotReady, as `bb_saves`
   raises BuilderNotReady: never read as "no games".
2. The coupon: Select Coupon must hold exactly one COUPON (waited for up to
   COUPONS_WAIT_S); none (or two) raises CouponNotReady. When another is
   selected, COUPON is selected.
3. The games: none loaded, or loaded more than GAMES_MAX_AGE_S ago (or by
   someone else: the parser does not know when), and no refresh started in
   the last ADD_RETRY_S: "Clear Games" when there are any (and nothing more if
   they do not clear), then for each of COMPETITIONS in turn: the competition
   (by name, the option's text being the name and its "(n/m)" counts),
   Select Date/Game set to its "all (N)", "Add Game(s)", the count read until
   it rises (ADD_WAIT_S). Competitions not reached in this call's budget are
   added on the next.
4. "Update Data", at most every `bb.coupon_update_every_s` (1800 s by
   default, its own setting), counted from when the parser first saw the
   page (a page just loaded has just pulled its data), once games are
   loaded; the table waited for.
5. The table read from the page's HTML (`page.content()`, the `dom.py`
   parse; no request).
Steps 1-3 only read the page unless something is wrong or missing: the
coupon is selected only when another shows, the games touched only when
there are none or they are over GAMES_MAX_AGE_S old.

LOAD ON BOOKIE BASHING (Callum's prime target, above). In steady state, with
the coupon selected and its games added, a call presses, selects and types
nothing: it reads what the page has drawn. The runner calls every minute, so
in an hour 58 calls touch nothing and 2 press "Update Data" (with the default
1800 s): about 2 actions an hour. On top of that, at most once every
GAMES_MAX_AGE_S (6 hours), the games are refreshed: "Clear Games" and, per
competition, a competition chosen, "all" chosen and "Add Game(s)" pressed, 10
actions, under 2 an hour averaged. Nothing else scrolls, reads down or
waits beyond what a click needs (browser.click's own aim). Against that,
`bb_saves` spends about 70 seconds of every pass clicking, selecting and
typing in the bet builder: per game a competition and a game chosen and, per
keeper, the keeper and Over chosen and eight lines typed (each a click, a
select-all, the typing and a Tab), hundreds of actions an hour, and an
"Update Data" of about 60 MB every `bb.update_every_s` (30 minutes).

FRESH ON RENDER. Render prices a fair only while the post that last carried
it is under FAIR_MAX_AGE_S old (2 hours, render/api/app/cards/saves.py). The
rows read off the drawn table are returned on EVERY call, pressed or not, so
the runner posts them every minute and Render's copy never ages out between
presses; the fair itself is at most `bb.coupon_update_every_s` old, which is
why that setting is kept under 2 hours (its upper bound is 7000 s).

A ROW is what `bb_saves` posts, one keeper's "N or more saves": {"home",
"away" (the Event split at " v "), "kickoff" (UTC ISO, "...Z", from the
London time shown), "team" (the keeper's team: the home or away name as the
Event has it), "side" ("home" | "away", the Bet's last word), "line" (N -
0.5), "over" (the fair, to 3 places)}. A row is skipped, never guessed, when
its Bet is not `Home <N> Saves Home|Away` with N in 3..10 (a "match" row is
left out without a word), its fair is not a number above 1 and at most
bb_saves.MAX_FAIR, or its Event or Kickoff cannot be read. Two rows for the
same game, side and N give no row for it, and `said` names the first. Only
games kicking off within `games.within_h` hours are rows (the "Games"
setting, as `bb_saves` and `bb_2up` read it: a parser is handed its page and
capture only; 0 is no limit; a game under way is out).

THE REST, as `bb_saves` rests. On a read with the coupon right and the games
added in full: a table whose readable rows all kick off beyond the window
raises rest.Rest until `games.within_h` hours before the earliest of them, or
`games.look_again_s`, whichever is sooner; with every game hidden (no odds),
or none ahead at all, EMPTY_REST_S. With games still hidden the rest is at
most EMPTY_REST_S (a hidden game may be priced, and inside the window, sooner
than the next priced one). The runner closes the page until then; `python -m
scraper wake <job>` ends it.

The page is marked active after every call that got as far as the table, so
the runner never reloads it as stale; a reload only happens when this parser
keeps failing.
"""
import json
import math
import re
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .. import behaviour, browser
from ..rest import Rest, when
from .bb_saves import AT_LEAST, MAX_FAIR, _options, _select_prefix, _state as _page_state
from .dom import Node, parse
from .rows import Rows

LONDON = ZoneInfo("Europe/London")
UTC = ZoneInfo("UTC")

COUPON = "Keeper saves"
PRESETS = tuple(f"Home {n} Saves" for n in AT_LEAST)
# Competition names as Option 3's select lists them (each option ends with
# its counts, "(19/19)"), added in this order. The three Paddy's sweep covers;
# editable here.
COMPETITIONS = ("English Premier League", "Spanish La Liga", "Italian Serie A")
HEADER = ("x", "Event", "Bet", "Kickoff", "Back Odds", "Fair", "EV %", "Bookmaker", "Group", "Tracker")
COL = {name: i for i, name in enumerate(HEADER)}

# The only buttons this parser presses (_press refuses any other), and words
# none of them may hold: each control that writes to the account carries one.
PRESSED = ("Clear Games", "Add Game(s)", "Update Data")
NEVER = ("Delete", "Save", "Remove", "Send", "Tracker", "Create", "Load", "Copy", "Download")
assert not any(w.lower() in p.lower() for p in PRESSED for w in NEVER)

CALL_BUDGET_S = 20.0            # the whole call, about; then what it has is returned
STEP_TIMEOUT_MS = 5000          # every Playwright call
DRAW_WAIT_S = 6.0               # the tool drawn after a (re)load
COUPONS_WAIT_S = 3.0            # the saved coupons listed under Select Coupon
GAMES_MAX_AGE_S = 6 * 3600      # games added longer ago than this are cleared and added again
ADD_RETRY_S = 600               # at most one refresh of the games started in this long
ADD_WAIT_S = 5.0                # the game count rising after "Add Game(s)"
LIST_WAIT_S = 3.0               # Select Date/Game filled after a competition is chosen
CLEAR_WAIT_S = 3.0              # the count gone after "Clear Games"
UPDATE_WAIT_S = 8.0             # the table back after "Update Data"
ADD_NEEDS_S = 8.0               # budget left to start adding a competition
EMPTY_REST_S = 3600             # a rest when nothing on the coupon is priced

_FIELD = "div.field:has(> div.control > button:text-is({label}))"
_GAMES_RE = re.compile(r"^(\d+) Games?$")
_HIDDEN_RE = re.compile(r"^(\d+) games? hidden\b")
_BET_RE = re.compile(r"^Home (\d{1,2}) Saves (Home|Away|match)$")
_KICKOFF_RE = re.compile(r"^(\d{1,2}):(\d{2})(?:\s+(.+))?$")
_WEEKDAYS = {d: i for i, ds in enumerate((("mon", "monday"), ("tue", "tues", "tuesday"),
                                          ("wed", "wednesday"), ("thu", "thur", "thurs", "thursday"),
                                          ("fri", "friday"), ("sat", "saturday"), ("sun", "sunday")))
             for d in ds}
_MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun",
                                           "jul", "aug", "sep", "oct", "nov", "dec"))}
NOT_TEXT = frozenset(("script", "style", "noscript", "template"))


class CouponNotReady(Exception):
    """The page cannot be read as the Keeper saves coupon: logged out, not the
    coupon tool, the coupon missing, the table not drawn. As bb_saves's
    BuilderNotReady: the runner shows it as the job's failure."""


def _now() -> datetime:
    """The clock kickoffs and the window are read against (a seam for the tests)."""
    return datetime.now(LONDON)


# --- the table (pure: from the page's HTML) ---------------------------------
def parse_kickoff(text: str, now: datetime) -> str | None:
    """"19:30 tomorrow" -> "2026-12-02T19:30:00Z". London time. The day after
    the time: none or "today" (that day), "tomorrow", a weekday ("Thu", the
    next one 1..7 days on), and, not yet seen, a date ("12 Dec", the next on
    or after today), an ordinal ("28th", the next date with that day of the
    month) or "dd/mm" ("dd/mm/yyyy"). None for anything else."""
    m = _KICKOFF_RE.match(" ".join((text or "").split()))
    if not m:
        return None
    hour, minute = int(m[1]), int(m[2])
    if hour > 23 or minute > 59:
        return None
    today = now.astimezone(LONDON).date()
    day = _day(m[3].strip().lower() if m[3] else "", today)
    if day is None:
        return None
    kickoff = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LONDON)
    return kickoff.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(word: str, today: date) -> date | None:
    if word in ("", "today"):
        return today
    if word == "tomorrow":
        return today + timedelta(days=1)
    if word in _WEEKDAYS:
        ahead = (_WEEKDAYS[word] - today.weekday()) % 7 or 7
        return today + timedelta(days=ahead)
    n = re.fullmatch(r"(\d{1,2})(st|nd|rd|th)", word)
    if n:
        return next((d for d in (today + timedelta(days=k) for k in range(62)) if d.day == int(n[1])), None)
    n = re.fullmatch(r"(\d{1,2}) ([a-z]{3})[a-z]*", word)
    if n and n[2] in _MONTHS:
        return _next_date(today, int(n[1]), _MONTHS[n[2]])
    n = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", word)
    if n:
        if n[3]:
            try:
                return date(int(n[3]), int(n[2]), int(n[1]))
            except ValueError:
                return None
        return _next_date(today, int(n[1]), int(n[2]))
    return None


def _next_date(today: date, day: int, month: int) -> date | None:
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def _text(node: Node) -> str:
    out = []

    def walk(n: Node):
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
            elif c.tag not in NOT_TEXT:
                walk(c)
    walk(node)
    return " ".join("".join(out).split())


def _cells(tr: Node) -> list[Node]:
    return [c for c in tr.children if isinstance(c, Node) and c.tag in ("td", "th")]


def _header(table: Node) -> tuple[str, ...]:
    thead = table.find(lambda n: n.tag == "thead")
    tr = thead.find(lambda n: n.tag == "tr") if thead is not None else None
    return tuple(_text(c) for c in _cells(tr)) if tr is not None else ()


def _body_rows(table: Node) -> list[Node]:
    out = []
    for body in (c for c in table.children if isinstance(c, Node) and c.tag == "tbody"):
        out.extend(c for c in body.children if isinstance(c, Node) and c.tag == "tr")
    return out


def facts(html: str) -> dict:
    """What the page shows, from its HTML: `tool` (the coupon tool is drawn),
    `password` (a password box: a sign-in form), `presets` (the coupon's
    preset names, in its panel), `games` and `hidden` (the counts, None when
    not shown), `table` (the Selections table's body rows, None when there is
    no such table)."""
    root = parse(html or "")
    dash = root.find(lambda n: n.tag == "div" and n.has_class("dashboard"))
    tool = dash is not None and dash.find(
        lambda n: n.tag == "h1" and n.has_class("title") and _text(n) == "Betbuilder Coupon") is not None
    password = root.find(lambda n: n.tag == "input" and n.get("type", "").lower() == "password") is not None
    out = {"tool": tool, "password": password, "presets": [], "games": None, "hidden": None, "table": None}
    if not tool:
        return out
    for b in dash.find_all(lambda n: n.tag == "button"):
        t = _text(b)
        if b.has_class("is-static") and b.has_class("is-fullwidth") and any(
                a.has_class("panel") for a in b.ancestors()):
            out["presets"].append(t)
        elif b.has_class("is-static") and (m := _GAMES_RE.match(t)):
            out["games"] = int(m[1])
        elif b.has_class("is-static") and (m := _HIDDEN_RE.match(t)):
            out["hidden"] = int(m[1])
    for table in dash.find_all(lambda n: n.tag == "table"):
        rows = [tr for tr in _body_rows(table) if len(_cells(tr)) == len(HEADER)]
        if rows and _header(table) == HEADER:    # not the sticky copy of the header
            out["table"] = rows
            break
    return out


def _fair(text: str) -> float | None:
    try:
        v = float(text)
    except ValueError:
        return None
    return v if math.isfinite(v) and 1.0 < v <= MAX_FAIR else None


def _teams(event: str) -> tuple[str, str] | None:
    parts = event.split(" v ")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        return None
    return parts[0].strip(), parts[1].strip()


def table_rows(trs: list[Node], now: datetime, within_h: float) -> tuple[list[dict], dict]:
    """The rows from the table's body rows, and what was left out: `skipped`
    (reason -> count), `first_unknown` (the first Bet not read), `duplicates`
    (game, side and N named twice), `outside` (readable, beyond the window or
    under way), `later` (the earliest (kickoff epoch, "Home v Away") beyond the
    window), `readable` (rows that could be read, in the window or not),
    `inside` (readable rows in the window, duplicates among them)."""
    now_utc = now.astimezone(UTC)
    horizon = now_utc + timedelta(hours=within_h) if within_h else None
    seen: dict[tuple, dict] = {}
    dup: list[tuple] = []
    info = {"skipped": {}, "first_unknown": None, "duplicates": [], "outside": 0, "later": None,
            "readable": 0, "inside": 0}

    def skip(why):
        info["skipped"][why] = info["skipped"].get(why, 0) + 1

    for tr in trs:
        cells = [_text(c) for c in _cells(tr)]
        bet = _BET_RE.match(cells[COL["Bet"]])
        if bet is None:
            skip("with a Bet that is not Home <N> Saves Home/Away")
            if info["first_unknown"] is None:
                info["first_unknown"] = cells[COL["Bet"]]
            continue
        if bet[2] == "match":
            continue                             # the match's own row: not a keeper's
        n = int(bet[1])
        if n not in AT_LEAST:
            skip(f"with N outside {AT_LEAST[0]}..{AT_LEAST[-1]}")
            continue
        teams = _teams(cells[COL["Event"]])
        if teams is None:
            skip("with an Event that is not 'Home v Away'")
            continue
        kickoff = parse_kickoff(cells[COL["Kickoff"]], now)
        if kickoff is None:
            skip("with a Kickoff that cannot be read")
            continue
        fair = _fair(cells[COL["Fair"]])
        if fair is None:
            skip(f"with a fair that is not a number above 1 and at most {MAX_FAIR:g}")
            continue
        info["readable"] += 1
        home, away = teams
        side = bet[2].lower()
        ko = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        if not (now_utc < ko and (horizon is None or ko <= horizon)):
            info["outside"] += 1
            if horizon is not None and ko > horizon and (info["later"] is None or ko.timestamp() < info["later"][0]):
                info["later"] = (ko.timestamp(), f"{home} v {away}")
            continue
        info["inside"] += 1
        key = (home, away, side, n)
        if key in seen:
            dup.append(key)
            continue
        seen[key] = {"home": home, "away": away, "kickoff": kickoff, "team": home if side == "home" else away,
                     "side": side, "line": n - 0.5, "over": round(fair, 3)}
    for key in dict.fromkeys(dup):
        seen.pop(key, None)
        info["duplicates"].append(key)
    return list(seen.values()), info


def read(html: str, now: datetime, within_h: float, may_rest: bool = False,
         look_again_s: float | None = None) -> Rows:
    """The rows from the page's HTML. Raises CouponNotReady when the page is
    not the coupon tool or its table is not drawn though games are priced;
    with `may_rest` (the coupon right and its games added in full), Rest when
    nothing on it is in the window (the module's docstring)."""
    f = facts(html)
    if not f["tool"]:
        if f["password"]:
            raise CouponNotReady("logged out of Bookie Bashing: a sign-in form is showing")
        raise CouponNotReady("not the Betbuilder Coupon page - logged out of Bookie Bashing?")
    said = []
    missing = [p for p in PRESETS if p not in f["presets"]]
    if missing:
        said.append(f"the coupon lacks {', '.join(missing)}: no rows for "
                    + ("that N" if len(missing) == 1 else "those N"))
    games, hidden = f["games"] or 0, f["hidden"] or 0
    if not f["table"]:
        if games == 0:
            return Rows([], "; ".join(said + ["no games on the coupon"]))
        if hidden >= games:
            if may_rest:
                raise Rest(now.timestamp() + EMPTY_REST_S,
                           f"every game on the coupon is hidden (no odds): {games} games")
            return Rows([], "; ".join(said + [f"every game on the coupon is hidden (no odds): {games}"]))
        raise CouponNotReady(f"the Selections table is not drawn: {games} games on the coupon, "
                             f"{hidden} hidden (no odds)")
    rows, info = table_rows(f["table"], now, within_h)
    if info["skipped"]:
        n = sum(info["skipped"].values())
        parts = [f"{k} {why}" for why, k in sorted(info["skipped"].items())]
        line = f"{n} of {len(f['table'])} table rows skipped: " + ", ".join(parts)
        if info["first_unknown"] is not None:
            line += f" (first Bet: {info['first_unknown']!r})"
        said.append(line)
    if info["duplicates"]:
        home, away, side, n = info["duplicates"][0]
        said.append(f"{len(info['duplicates'])} keeper lines shown twice, none kept (first: {home} v {away}, "
                    f"{side} keeper, {n} or more saves)")
    if may_rest and info["readable"] and not info["inside"]:
        raise _rest(now, info["later"], within_h, look_again_s, hidden)
    if info["outside"] and within_h:
        said.append(f"{info['outside']} rows kicking off outside the next {within_h:g} hours left out")
    return Rows(rows, "; ".join(said) or None)


def _rest(now: datetime, later: tuple[float, str] | None, within_h: float, look_again_s: float | None,
          hidden: int) -> Rest:
    """Nothing in the window: until within_h hours before the earliest game
    beyond it, or games.look_again_s, whichever is sooner (bb_saves._rest);
    with games hidden (no odds), at most EMPTY_REST_S; with no game ahead,
    EMPTY_REST_S."""
    t = now.timestamp()
    look_again = t + (behaviour.get("games.look_again_s") if look_again_s is None else look_again_s)
    if later is None:
        return Rest(t + EMPTY_REST_S, "no game on the coupon is ahead")
    kickoff, teams = later
    until = min(kickoff - within_h * 3600, look_again)
    if hidden:
        until = min(until, t + EMPTY_REST_S)
    return Rest(until, f"no game on the coupon within {within_h:g} hours - next is {teams}, {when(kickoff)}")


# --- the page (Playwright) ---------------------------------------------------
def _quote(s: str) -> str:
    return json.dumps(s)


def _field(page, label: str):
    """The field (static button + controls) whose button reads exactly `label`."""
    return page.locator(_FIELD.format(label=_quote(label)))


def _left(deadline: float) -> float:
    return deadline - time.time()


def _press(page, label: str) -> bool:
    """Press the visible button reading exactly `label`, one of PRESSED (any
    other is refused before the page is touched). The one place this parser
    clicks. False when there is no such button showing."""
    if label not in PRESSED:
        raise ValueError(f"bb_saves_coupon never presses {label!r}")
    loc = page.locator(f"button:text-is({_quote(label)})")
    for i in range(min(loc.count(), 5)):
        el = loc.nth(i)
        if el.is_visible():
            browser.click(page, el)
            return True
    return False


_COUNT_JS = """() => {
  let games = 0, rows = 0;
  for (const b of document.querySelectorAll('.dashboard button')) {
    const m = b.textContent.trim().match(/^(\\d+) Games?$/);
    if (m) { games = +m[1]; break; }
  }
  for (const t of document.querySelectorAll('.dashboard table')) {
    rows = Math.max(rows, [...t.querySelectorAll('tbody > tr')].filter(r => r.children.length >= 10).length);
  }
  return [games, rows];
}"""


def _counts(page) -> tuple[int, int]:
    """(the coupon's game count, the table's rows) as drawn now."""
    games, rows = page.evaluate(_COUNT_JS)
    return int(games), int(rows)


def _until(page, test, wait_s: float, step_ms: int = 250) -> bool:
    """test() until it is true, for up to wait_s."""
    end = time.time() + max(0.0, wait_s)
    while True:
        if test():
            return True
        if time.time() >= end:
            return False
        page.wait_for_timeout(step_ms)


_SELECTED_JS = "s => s.selectedIndex < 0 ? '' : s.options[s.selectedIndex].text.trim()"


def _selected(sel) -> str:
    return sel.evaluate(_SELECTED_JS)


def _on_tool(page, deadline: float) -> None:
    """The coupon tool drawn, or CouponNotReady saying what the page is."""
    drawn = page.locator(".dashboard h1.title:text-is('Betbuilder Coupon')")
    coupon = _field(page, "Select Coupon").locator("select")
    if _until(page, lambda: drawn.count() > 0 and coupon.count() > 0, min(DRAW_WAIT_S, _left(deadline))):
        return
    if page.locator("input[type=password]:visible").count():
        raise CouponNotReady("logged out of Bookie Bashing: a sign-in form is showing")
    parts = urlsplit(page.url or "")
    if parts.path.rstrip("/") != "/tools/daily" or parts.fragment.split("?")[0] != "/coupon":
        where = parts.path + (f"#{parts.fragment.split('?')[0]}" if parts.fragment else "")
        raise CouponNotReady(f"not the Betbuilder Coupon page (the page is at {where}) - "
                             "logged out of Bookie Bashing?")
    raise CouponNotReady(f"the Betbuilder Coupon tool did not draw within {DRAW_WAIT_S:g} s")


def _ensure_coupon(page, said: list, deadline: float) -> None:
    """COUPON selected under Select Coupon; CouponNotReady when it is not
    there (it is made by hand, never here) or will not take."""
    sel = _field(page, "Select Coupon").locator("select").first
    # The saved coupons may still be arriving on a page just drawn.
    _until(page, lambda: COUPON in _options(sel), min(COUPONS_WAIT_S, max(0.0, _left(deadline))))
    opts = _options(sel)
    k = opts.count(COUPON)
    if k == 0:
        listed = ", ".join(o for o in opts if o != "Create New") or "none"
        raise CouponNotReady(f'no coupon "{COUPON}" under Select Coupon (saved coupons: {listed}) - '
                             "it is made by hand in Callum's Bookie Bashing account; this parser never "
                             "creates one")
    if k > 1:
        raise CouponNotReady(f'{k} coupons named "{COUPON}" under Select Coupon: not guessed at')
    shown = _selected(sel)
    if shown == COUPON:
        return
    sel.select_option(index=opts.index(COUPON))
    page.wait_for_timeout(800)
    if _selected(sel) != COUPON:
        raise CouponNotReady(f'selecting the coupon "{COUPON}" did not take (it shows "{_selected(sel)}")')
    said.append(f'selected the coupon "{COUPON}" (it showed "{shown or "nothing"}")')


def _competition(sel, name: str) -> str | None:
    """Select the option for `name` ("English Premier League (19/19)"): its
    text the name, or the name and its counts. Its text, or None."""
    for i, o in enumerate(_options(sel)):
        if o == name or o.startswith(name + " ("):
            sel.select_option(index=i)
            return o
    return None


def _add(page, name: str, said: list) -> None:
    """One competition onto the coupon: chosen, Select Date/Game set to its
    "all (N)", "Add Game(s)", and the game count checked to have risen."""
    selects = _field(page, "Add Games").locator("select")
    if selects.count() < 2:
        said.append("Option 3 (Add Games) is not on the page: no games added")
        return
    label = _competition(selects.nth(0), name)
    if label is None:
        said.append(f'no competition "{name}" under Add Games')
        return
    day = selects.nth(1)
    if not _until(page, lambda: any(o.startswith("all (") for o in _options(day)), LIST_WAIT_S):
        said.append(f'{label}: Select Date/Game has no "all" ({", ".join(_options(day)) or "empty"}) - not added')
        return
    _select_prefix(day, "all (")
    page.wait_for_timeout(300)
    before = _counts(page)[0]
    if not _press(page, "Add Game(s)"):
        said.append(f'{label}: no "Add Game(s)" button showing - not added')
        return
    _until(page, lambda: _counts(page)[0] > before, ADD_WAIT_S)
    after = _counts(page)[0]
    if after <= before:
        said.append(f"adding {label} did not raise the game count ({before} before, {after} after)")


def _keep_games(page, state: dict, said: list, deadline: float) -> None:
    """Games on the coupon, added by this parser within GAMES_MAX_AGE_S; a
    refresh (clear, then COMPETITIONS one by one) carried across calls in
    state["to_add"]."""
    now = time.time()
    if not state.get("to_add"):
        games = _counts(page)[0]
        fresh = state.get("games_at") is not None and now - state["games_at"] <= GAMES_MAX_AGE_S
        if games and fresh:
            return
        if now - state.get("refresh_at", 0.0) < ADD_RETRY_S:
            return
        state["refresh_at"] = now
        if games:
            if not _press(page, "Clear Games"):
                said.append('no "Clear Games" button showing: the games were not refreshed')
                return
            if not _until(page, lambda: _counts(page)[0] == 0, CLEAR_WAIT_S):
                said.append(f'"Clear Games" did not clear the games ({_counts(page)[0]} still listed): '
                            "nothing added on top of them")
                return
        state["to_add"] = list(COMPETITIONS)
    while state["to_add"] and _left(deadline) >= ADD_NEEDS_S:
        _add(page, state["to_add"].pop(0), said)
    if not state["to_add"]:
        state.pop("to_add")
        state["games_at"] = time.time()
        games = _counts(page)[0]
        if not games:
            said.append(f"no games were added from {', '.join(COMPETITIONS)}")


def _update(page, state: dict, said: list, deadline: float) -> bool:
    """"Update Data" when bb.coupon_update_every_s has passed since the last
    press (or since the parser first saw the page, which had just pulled its
    data), the games loaded and the budget allowing; then the table waited
    for. True when pressed."""
    if time.time() - state.get("updated", 0.0) < behaviour.get("bb.coupon_update_every_s"):
        return False
    if _counts(page)[0] == 0 or _left(deadline) < 4.0:
        return False
    if not _press(page, "Update Data"):
        said.append('no "Update Data" button showing')
        return False
    state["updated"] = time.time()
    page.wait_for_timeout(1000)
    _until(page, lambda: _counts(page)[1] > 0, min(UPDATE_WAIT_S, max(0.0, _left(deadline))))
    return True


# Per page, by id(page): when its games were added, a refresh under way, when
# "Update Data" was last pressed. bb_saves._state's rules (an entry holds its
# page; a closed page's entry is dropped).
_STATE: dict[int, dict] = {}


def bb_saves_coupon(page, capture) -> Rows:
    """The Keeper saves coupon kept right and its table read, in about
    CALL_BUDGET_S; the module's docstring has the order. Raises CouponNotReady
    when the page cannot be read as the coupon, Rest when nothing on it is in
    the window."""
    state = _page_state(page, _STATE)
    started = time.time()
    state.setdefault("updated", started)    # a page just loaded has just pulled its data
    deadline = started + CALL_BUDGET_S
    now = _now()
    page.set_default_timeout(STEP_TIMEOUT_MS)
    said: list[str] = []
    _on_tool(page, deadline)
    _ensure_coupon(page, said, deadline)
    _keep_games(page, state, said, deadline)
    pressed = _update(page, state, said, deadline)
    may_rest = not state.get("to_add") and state.get("games_at") is not None
    try:
        rows = read(page.content(), now, behaviour.get("games.within_h"), may_rest=may_rest)
    except Rest:
        _STATE.pop(id(page), None)          # the runner closes the page
        raise
    except CouponNotReady as exc:
        added = state.get("games_at", 0.0) >= started
        if not (pressed or added or state.get("to_add")):
            raise
        rows = Rows([], f"{exc} - " + ("redrawing after Update Data" if pressed else
                                       "games just added" if added else "games still being added"))
    if rows.said:
        said.append(rows.said)
    capture.last_activity = time.time()     # driven, not idle: never reload as stale
    return Rows(rows, "; ".join(said) or None)
