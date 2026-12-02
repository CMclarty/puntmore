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
row's "x", the preset toggles and the navigation bar's "Update data" link are
never pressed.

SEEN ON THE REAL PAGE, 1 Dec 2026 (the `bb-coupon-look` job's saved pages,
data/dumps/bb-coupon-look-20261201-*; cut into tests/fixtures/bb_saves_coupon/,
each file's first line naming its dump: the tool's own part and the data dot,
never the page's head, which holds the account's details):
- The tool is drawn inside `div.dashboard` with `h1.title` "Betbuilder
  Coupon". Step "1: Build Coupon Market": a field "Select Coupon" (a static
  button and a select: "Create New", then the saved coupons by name; "Keeper
  saves" last, after an earlier test coupon "Home 3 Saves") and "Delete
  Coupon"; then "Select Preset" and "Add"; then the coupon's panel: one row
  per preset (a static button with the preset's name, "All Players/Teams",
  "Teams", "Home", "Away", "Players", "Remove Preset") and "Save".
- Step "2: Select Games", drawn once a coupon is chosen. Option 1 "Load
  Saved Game List" (select "Add New", a "Game List Name" box, "Save Current
  Game List (19 Games)"). Option 2 "Add from Preset Leagues" (From/To dates,
  "Add All Games, All Leagues", "Add Top Leagues", "Add Second Tier Leagues";
  Option 2a "Create League List", "Save & Add Games"). Option 3 "Add Games": a
  field of a static "Add Games", the competition select (first option
  "Select Competition", disabled; a "Featured" group then the rest, options
  like "English Premier League (19/19)", "Spanish La Liga (16/17)", "Italian
  Serie A (13/13)"), a "Search" box, a static "Select Date/Game" and its
  select ("all (17)", "tomorrow (2)", "Sat (4)", "Sun (4)", "13 Dec (4)",
  then each game), and "Add Game(s)", not drawn until a competition is
  chosen.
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
- Kickoff: "20:00" for a game that day, "19:30 tomorrow", and a bare weekday
  for later in the week: "20:00 Thu", "20:00 Fri", "13:00 Sat" (seen on
  Tuesday 1 Dec), London time.
- Games more than about three days out are not in the table: "10 games
  hidden (no odds)" of 19 (the Premier League's next round, the weekend).
- At 16:58 there were 20 Premier League games; at 21:14 "English Premier
  League (19/19)", Coventry v Ipswich (20:00 that day) gone from the list.
- A SECOND COMPETITION. After the coupon was saved (21:14), choosing
  "English Premier League" and pressing "Add Game(s)" added 19 games: Select
  Date/Game showed "all (19)" by itself, as "all (20)" had at 16:58. Choosing
  "Spanish La Liga (16/17)" next showed Select Date/Game EMPTY, though its
  list held "all (17)" and the rest (22:13, la_liga_chosen.html), and "Add
  Game(s)" pressed then added nothing (21:14, and Serie A after it). With
  Select Date/Game set to "all (17)" and "Add Game(s)" pressed, La Liga was
  added: "36 Games", "22 games hidden (no odds)", 224 table rows, 14 priced
  games (22:18, two_leagues.html). So after each competition is chosen this
  parser sets Select Date/Game to its "all (N)", and checks that the game
  count rose after "Add Game(s)".
- A RELOAD LOSES EVERYTHING. After a reload (22:07, after_reload.html)
  Select Coupon is back on "Create New", step 2 is not drawn and there are
  no games; choosing `Keeper saves` then draws step 2 with no games (22:13).
- THE DATA DOT. The tool's navigation bar has a link "Update data" with a
  dot, `span.dg-update-dot--<colour>`. Pressing the coupon's own "Update
  Data" (22:30:18, update_before.html, the dot red) left the dot red a
  second later (update_1s_after.html) and made it green, the link reading
  "Up to date", 11 seconds later (update_11s_after.html); the table did not
  empty or change its count (224 rows each time). The dot was amber on a
  page a minute or three after a load (21:09, 22:15, 22:17) and red a dozen
  minutes or more after one (21:13, 21:18, 22:07). So green is the page's
  data just pulled, and a just-loaded page is NOT green: amber, then red.
  The capture held no response for the press (only the page load's own
  requests: config, user config, coupons, presets, goals config), so what
  the press fetches is not known.
- Without a parser setting the page's activity, the `bb-coupon-look` job's
  page was reloaded as stale about every 23 minutes (21:27, 21:50, 22:14),
  losing the coupon and games each time.

ASSUMED BUT NOT YET SEEN (check each live, with `python -m scraper look
<job>` and a dump, before the job is switched over):
- whether "Update Data" alone re-prices the table on screen: at 22:30 not
  one fair in the 224 rows moved between update_before.html and
  update_11s_after.html, so nothing shows it does, nor that clearing and
  adding the games alone fetch new data rather than recompute from what the
  page loaded. So a refresh does both (REFRESH). A live check (a fair seen
  to move on a press alone) could later cut a refresh to the press;
- how long the dot stays green, and whether a press with the dot already
  green turns it not green first (a press is proof only when the dot is
  seen not green after it and then green);
- that a third competition adds the same way (Serie A after La Liga), or any
  of the others: only the Premier League and La Liga have been seen added.
  COMPETITIONS (2 Dec 2026) is bb_saves's ten, the names of the bet builder's
  Competition select; on 1 Dec 2026 this tool's Option 3 list held five of
  them (English Premier League (19/19), English Sky Bet Championship
  (11/12), Spanish La Liga (16/17), Italian Serie A (13/13), German
  Bundesliga (16/18)) and German Bundesliga 2, which is not taken for the
  Bundesliga (la_liga_chosen.html). The League Cup, the three UEFA
  competitions and Ligue 1 were not on it: what their options read when
  listed is not seen;
- that a competition listed with no games shows "all (0)" under Select
  Date/Game (taken as no games: not added), or is left off the list;
- what "Update Data" fetches, and whether choosing a competition or "Add
  Game(s)" sends requests;
- whether "Clear Games" asks for a confirmation (a browser dialog is
  dismissed by Playwright, so the games would stay: the parser says so and
  adds nothing on top of them);
- whether choosing the coupon keeps or drops the games already added;
- whether games that have kicked off leave the table (they are left out by
  the window either way);
- kickoff wording further out than a weekday: a date ("13 Dec", as the
  Select Date/Game groups are named), an ordinal ("28th", as the bet builder
  writes them) or "dd/mm" are read; anything else is skipped;
- whether "tomorrow", a bare time and a weekday are reworded when midnight
  passes with the table left drawn (DAYS, below);
- what a lost login looks like with the tool still drawn (a password box
  anywhere on the page is taken as logged out; a refresh that never sees
  the dot go green stops the rows within FRESH's limit either way).

ORDER OF A CALL (the runner calls every minute; the whole call is held to
about CALL_BUDGET_S, every Playwright call to STEP_TIMEOUT_MS, and what is not
done is carried to the next call):
1. Another open page that called this parser in the last OTHER_PAGE_S (a
   second job, or a second tab on the coupon): this one refuses, raising
   CouponNotReady, and does nothing. The parser is handed no job name, so
   one page at a time is the rule.
2. The tool is drawn: `div.dashboard h1.title` "Betbuilder Coupon" and the
   Select Coupon field, waited for up to DRAW_WAIT_S. A visible password box
   raises CouponNotReady ("logged out"), as does a page that is not the
   coupon tool: never read as "no games".
3. The coupon: Select Coupon must hold exactly one COUPON (waited for up to
   COUPONS_WAIT_S); none (or two) raises CouponNotReady. Only when another
   shows is COUPON selected; a selection that does not take is tried again
   no sooner than COUPON_RETRY_S later (per job).
4. The refresh, when due (REFRESH), carried across calls step by step.
5. The table read from the page's HTML (`page.content()`, the `dom.py`
   parse; no request), and its rows handed over only while the fairs are
   fresh (FRESH), each carrying the fairs' `fresh_at`.
Every call that does not fail marks the page active (`capture.last_activity`),
so it is never reloaded as stale (each reload costs a rebuild). A failing
call marks it too, until the page's calls have failed for FAIL_RELOAD_S
running: then the page is let go and the runner's stale reload
(`stale_min`) recovers it. A new page starts its own FAIL_RELOAD_S, so a
stuck page costs at most one reload in FAIL_RELOAD_S plus `stale_min`.

REFRESH. Due when this page has no fresh fairs, they are
`bb.coupon_update_every_s` old (3600 s by default), or the games were added
on an earlier London day. In order, each step carried to the next call when
the budget is short:
a. With no games on the coupon there is no "Update Data" button (a fresh
   page, fact a): the competitions are added, in order, until there are
   games (the bootstrap; at most once in ADD_RETRY_S per job, or the
   EMPTY rest).
b. "Update Data" pressed, no sooner than PRESS_MIN_GAP_S after the job's
   last press (PRESS_RETRY_S after a refresh that failed).
c. The data dot watched (UPDATE_WAIT_S, then again on later calls up to
   CONFIRM_S after the press): it must be seen NOT green after the press,
   then green. A dot green before the press and staying green is no proof.
   Not seen: the refresh fails, is said, and sets nothing.
d. "Clear Games" (not clearing: the refresh fails, said; nothing is added on
   top of the old games).
e. Every competition added again, in COMPETITIONS' order (chosen, Select
   Date/Game set to its "all (N)", "Add Game(s)", the count checked to
   rise). One not on Option 3's list is said and costs nothing; one whose
   "all" is "all (0)" costs its select and is said; neither fails the
   refresh, and the coupon rests (EMPTY) only when none added any game.
   About two competitions a call fit CALL_BUDGET_S (ADD_NEEDS_S each), so
   adding the ten runs over a few calls, each call handing over the rows
   of what is added so far with the last press's `fresh_at`. If midnight
   passes while adding, all of them are cleared and added again on the new
   day. A competition whose adding raises stays queued, and is left out,
   said, after its second failure.
f. The table drawn (TABLE_WAIT_S). Then, and only then, `fresh_at` = the time
   of the press in b, and the games' time = now. No games at all: EMPTY.

FRESH. Old fairs are never posted as new. Rows are handed over only while
the page's `fresh_at` is at most FAIR_LIMIT_S - FAIR_MARGIN_S (6600 s) old;
otherwise none, and "fairs not refreshed since HH:MM" is said. `said` gives
the fairs' age every call. Each row carries `fresh_at` (UTC ISO), and
Render's /api/paddy/saves-fair ages the fair from it, not from the post
(render/api/app/cards/saves.py, FRESHNESS): the rows are re-sent every
minute between refreshes, and a fair leaves Render's board FAIR_MAX_AGE_S (2
hours) after the press that made it, however often it is re-sent. A row
without `fresh_at` (from `bb_saves`) is aged from its post, as before. The
setting's upper bound (5400 s) leaves a refresh 20 minutes to land before
the rows stop.

DAYS. A kickoff written relative to the day ("20:00", "tomorrow", a
weekday, an ordinal) is read against the London day the games were last
added in full (else when the parser first saw the page). A table added on
an earlier London day than now is refreshed (REFRESH is due), and until
then its relative kickoffs are skipped and said; dates ("13 Dec", "05/12")
are read as they are.

EMPTY. Games that leave the coupon empty (the bootstrap, or a refresh's
adding) raise rest.Rest for EMPTY_REST_S, doubling with each in a row (per
job), up to `games.look_again_s`; the next bootstrap waits that long too, and
the count goes back to 0 when games are added. A coupon whose games are all
hidden for want of odds is NOT rested: the page is kept and refreshed at its
interval. A table whose readable games all kick off beyond the window rests
as `bb_saves` does: until `games.within_h` hours before the earliest, or
`games.look_again_s`, whichever is sooner.

THE JOB'S CLOCKS (the last bootstrap, the last press and whether the last
refresh failed, the coupon retry, the empty count) are module-wide, not per
page, and kept in `<data>/bb_saves_coupon.json` (written atomically, never
raising), so a reload, a recycle or a restart starts none of them from zero.
A value of the wrong type in the file is taken as absent; a clock in the
future blocks nothing.

LOAD ON BOOKIE BASHING (Callum's prime target, above). An "action" is a
press or a select; a page load is counted apart.
- A refresh: "Update Data" (1), "Clear Games" (1), and per competition
  listed with games the competition, its "all" and "Add Game(s)" (3; one
  listed with no games 1, one not listed 0): up to 2 + 3 x 10 = 32. With
  the five listed on 1 Dec 2026: 17. (With the three of 1 Dec: 11.)
- Steady state: no action between refreshes; one refresh every
  `bb.coupon_update_every_s` (3600 s): up to 32 an hour.
- A fresh page (a recycle, every `recycle.hours`, 4 h live and 0.5 h by
  default; a restart, every `restart.hours`, 8-12 h live): the load, the
  coupon (1), the bootstrap (the first competition with games, about 3),
  then a refresh (up to 32): up to about 36 and the load, in place of that
  hour's refresh. Live: up to about 33 an hour. With the code's default
  recycle.hours of 0.5: up to about 72 an hour and 2 loads.
- `bb_saves`, for comparison, spends about 70 seconds of every pass
  clicking, selecting and typing in the bet builder: per game a competition
  and a game chosen and, per keeper, the keeper and Over chosen and eight
  lines typed (each a click, a select-all, the typing and a Tab): hundreds
  of actions an hour, and an "Update Data" of about 60 MB every
  `bb.update_every_s` (30 minutes).
WORST CASE AN HOUR, per failure (each held by a per-job clock):
- the dot never seen to go green (the data not pulling, a lost login, a dot
  that stays green): one press per PRESS_RETRY_S, 6, and no rows once the
  fairs are 6600 s old;
- "Clear Games" not clearing: a press and a clear per PRESS_RETRY_S, 12;
- "Add Game(s)" adding nothing: the bootstrap (every competition listed, up
  to 10 x 3 = 30) once, then a rest of EMPTY_REST_S, doubling: at most 31
  with the coupon;
- the coupon not taking when chosen: 1 per COUPON_RETRY_S, 6;
- logged out, not the coupon tool, the coupon missing, the table not drawn,
  a second page: 0 (reads only), and after FAIL_RELOAD_S of failing one
  stale reload (a load) per FAIL_RELOAD_S plus `stale_min`;
- every game hidden for want of odds: the refresh, up to 32.
tests/test_bb_saves_coupon.py runs an hour of calls on each and holds these.

A ROW is what `bb_saves` posts, one keeper's "N or more saves": {"home",
"away" (the Event split at " v "), "kickoff" (UTC ISO, "...Z", from the
London time shown), "team" (the keeper's team: the home or away name as the
Event has it), "side" ("home" | "away", the Bet's last word), "line" (N -
0.5), "over" (the fair, to 3 places), "fresh_at" (the refresh's press, UTC
ISO: Render ages the fair from it)}. A row is skipped, never guessed, when
its Bet is not `Home <N> Saves Home|Away` with N in 3..10 (a "match" row is
left out without a word), its fair is not a number above 1 and at most
bb_saves.MAX_FAIR, or its Event or Kickoff cannot be read. Two rows for the
same game, side and N give no row for it, and `said` names the first. Only
games kicking off within `games.within_h` hours are rows (the "Games"
setting, as `bb_saves` and `bb_2up` read it: a parser is handed its page and
capture only; 0 is no limit; a game under way is out).
"""
import json
import math
import os
import pathlib
import re
import tempfile
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .. import behaviour, browser, config
from ..rest import Rest, when
from .bb_saves import AT_LEAST, COMPETITIONS, MAX_FAIR, _options, _select_prefix, _state as _page_state
from .dom import Node, parse
from .rows import Rows

LONDON = ZoneInfo("Europe/London")
UTC = ZoneInfo("UTC")

COUPON = "Keeper saves"
PRESETS = tuple(f"Home {n} Saves" for n in AT_LEAST)
# COMPETITIONS (bb_saves's, the one list: the ten the bet builder walked, in
# its order) are added in that order, each found under Option 3's select by
# its name, alone or followed by its counts ("English Premier League (19/19)").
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
ADD_RETRY_S = 600               # per job: a fresh page's bootstrap adding at most once in this long
ADD_WAIT_S = 5.0                # the game count rising after "Add Game(s)"
LIST_WAIT_S = 3.0               # Select Date/Game filled after a competition is chosen
CLEAR_WAIT_S = 3.0              # the count gone after "Clear Games"
ADD_NEEDS_S = 8.0               # budget left to start adding a competition
UPDATE_WAIT_S = 15.0            # the dot green after "Update Data" (seen: red at 1 s, green at 11 s)
CONFIRM_S = 120                 # a press's green seen on a later call still counts, this long after it
TABLE_WAIT_S = 5.0              # the table drawn once every competition is added
PRESS_MIN_GAP_S = 300           # per job: presses at least this far apart
PRESS_RETRY_S = 600             # per job: after a press that did not turn the dot green
COUPON_RETRY_S = 600            # per job: choosing the coupon again after it did not take
EMPTY_REST_S = 3600             # the first rest of a coupon left with no games; doubles
FAIR_LIMIT_S = 7200             # Render's FAIR_MAX_AGE_S (render/api/app/cards/saves.py)
FAIR_MARGIN_S = 600             # the fairs handed over stay this far inside it
FAIL_RELOAD_S = 1800            # a page failing this long is no longer marked active (a stale reload)
OTHER_PAGE_S = 300              # another page called this recently is a second job: this one refuses
JOB_FILE = "bb_saves_coupon.json"

_FIELD = "div.field:has(> div.control > button:text-is({label}))"
_GAMES_RE = re.compile(r"^(\d+) Games?$")
_HIDDEN_RE = re.compile(r"^(\d+) games? hidden\b")
_BET_RE = re.compile(r"^Home (\d{1,2}) Saves (Home|Away|match)$")
_KICKOFF_RE = re.compile(r"^(\d{1,2}):(\d{2})(?:\s+(.+))?$")
_DOT_RE = re.compile(r"\bdg-update-dot--(\w+)\b")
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


def _clock() -> float:
    """The clock the job's and the page's times are kept in (a seam for the tests)."""
    return time.time()


def _hhmm(ts: float) -> str:
    return datetime.fromtimestamp(ts, LONDON).strftime("%H:%M")


def _london_day(ts: float) -> date:
    return datetime.fromtimestamp(ts, LONDON).date()


# --- the table (pure: from the page's HTML) ---------------------------------
def parse_kickoff(text: str, drawn: datetime) -> str | None:
    """"19:30 tomorrow" -> "2026-12-02T19:30:00Z". London time, read against
    `drawn` (the moment the table was drawn: DAYS). The day after the time:
    none or "today" (that day), "tomorrow", a weekday ("Thu", the next one
    1..7 days on), and, not yet seen, a date ("12 Dec", the next on or after
    that day), an ordinal ("28th", the next date with that day of the month)
    or "dd/mm" ("dd/mm/yyyy"). None for anything else."""
    m = _KICKOFF_RE.match(" ".join((text or "").split()))
    if not m:
        return None
    hour, minute = int(m[1]), int(m[2])
    if hour > 23 or minute > 59:
        return None
    day = _day(m[3].strip().lower() if m[3] else "", drawn.astimezone(LONDON).date())
    if day is None:
        return None
    kickoff = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LONDON)
    return kickoff.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def relative(text: str) -> bool:
    """Whether a kickoff's day is written relative to the day it was drawn
    (a bare time, "today", "tomorrow", a weekday, an ordinal)."""
    m = _KICKOFF_RE.match(" ".join((text or "").split()))
    word = (m[3] or "").strip().lower() if m else ""
    return (word in ("", "today", "tomorrow") or word in _WEEKDAYS
            or re.fullmatch(r"\d{1,2}(st|nd|rd|th)", word) is not None)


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
    `password` (a password box: a sign-in form), `dot` (the data dot's colour,
    None when there is none), `presets` (the coupon's preset names, in its
    panel), `games` and `hidden` (the counts, None when not shown), `table`
    (the Selections table's body rows, None when there is no such table)."""
    root = parse(html or "")
    dash = root.find(lambda n: n.tag == "div" and n.has_class("dashboard"))
    tool = dash is not None and dash.find(
        lambda n: n.tag == "h1" and n.has_class("title") and _text(n) == "Betbuilder Coupon") is not None
    password = root.find(lambda n: n.tag == "input" and n.get("type", "").lower() == "password") is not None
    dot = root.find(lambda n: n.tag == "span" and n.has_class("dg-update-dot")
                    and n.parent is not None and n.parent.tag == "a")
    colour = _DOT_RE.search(dot.get("class", "")) if dot is not None else None
    out = {"tool": tool, "password": password, "dot": colour[1] if colour else None, "presets": [],
           "games": None, "hidden": None, "table": None}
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


def table_rows(trs: list[Node], now: datetime, within_h: float,
               drawn: datetime | None = None) -> tuple[list[dict], dict]:
    """The rows from the table's body rows (kickoffs read against `drawn`,
    else `now`; DAYS), and what was left out: `skipped` (reason -> count),
    `first_unknown` (the first Bet not read), `duplicates` (game, side and N
    named twice), `outside` (readable, beyond the window or under way),
    `later` (the earliest (kickoff epoch, "Home v Away") beyond the window),
    `readable` (rows that could be read, in the window or not), `inside`
    (readable rows in the window, duplicates among them)."""
    drawn = drawn or now
    stale_day = drawn.astimezone(LONDON).date() != now.astimezone(LONDON).date()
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
        if stale_day and relative(cells[COL["Kickoff"]]):
            skip("with a kickoff relative to a table drawn on an earlier day")
            continue
        kickoff = parse_kickoff(cells[COL["Kickoff"]], drawn)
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
         look_again_s: float | None = None, drawn: datetime | None = None) -> Rows:
    """The rows from the page's HTML (freshness is not judged here: _fresh).
    Raises CouponNotReady when the page is logged out, not the coupon tool,
    or its table is not drawn though games are priced; with `may_rest` (the
    coupon right and its games added in full), Rest when nothing on it is in
    the window (the module's docstring)."""
    f = facts(html)
    if f["password"]:
        raise CouponNotReady("logged out of Bookie Bashing: a sign-in form is showing")
    if not f["tool"]:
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
            return Rows([], "; ".join(said + [f"every game on the coupon is hidden (no odds): {games}; "
                                              "the page is kept for the next Update Data"]))
        raise CouponNotReady(f"the Selections table is not drawn: {games} games on the coupon, "
                             f"{hidden} hidden (no odds)")
    rows, info = table_rows(f["table"], now, within_h, drawn)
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
        raise _rest(now, info["later"], within_h, look_again_s)
    if info["outside"] and within_h:
        said.append(f"{info['outside']} rows kicking off outside the next {within_h:g} hours left out")
    return Rows(rows, "; ".join(said) or None)


def _rest(now: datetime, later: tuple[float, str] | None, within_h: float, look_again_s: float | None) -> Rest:
    """Nothing in the window: until within_h hours before the earliest game
    beyond it, or games.look_again_s, whichever is sooner (bb_saves._rest);
    with no game ahead at all, games.look_again_s."""
    t = now.timestamp()
    look_again = t + (behaviour.get("games.look_again_s") if look_again_s is None else look_again_s)
    if later is None:
        return Rest(look_again, "no game on the coupon is ahead")
    kickoff, teams = later
    return Rest(min(kickoff - within_h * 3600, look_again),
                f"no game on the coupon within {within_h:g} hours - next is {teams}, {when(kickoff)}")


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
    for attempt in (1, 2):
        el = next((loc.nth(i) for i in range(min(loc.count(), 5)) if loc.nth(i).is_visible()), None)
        if el is None:
            return False
        try:
            browser.click(page, el)
            return True
        except Exception:
            # The page redrew the button before the press (browser.click
            # presses nothing then): found once more, then given up.
            if attempt == 2:
                raise
            page.wait_for_timeout(300)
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

_DOT_JS = """() => {
  const d = document.querySelector('a > .dg-update-dot');
  const m = d && d.className.match(/\\bdg-update-dot--(\\w+)/);
  return m ? m[1] : null;
}"""


def _counts(page) -> tuple[int, int]:
    """(the coupon's game count, the table's rows) as drawn now."""
    games, rows = page.evaluate(_COUNT_JS)
    return int(games), int(rows)


def _dot(page) -> str | None:
    """The data dot's colour as drawn now ("green", "amber", "red"), or None."""
    return page.evaluate(_DOT_JS)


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
    """The coupon tool drawn and signed in, or CouponNotReady saying what the
    page is."""
    if page.locator("input[type=password]:visible").count():
        raise CouponNotReady("logged out of Bookie Bashing: a sign-in form is showing")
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


def _ensure_coupon(page, job: dict, said: list, deadline: float, t: float) -> None:
    """COUPON selected under Select Coupon, chosen only when another shows;
    CouponNotReady when it is not there (it is made by hand, never here) or
    will not take (tried again no sooner than COUPON_RETRY_S, per job)."""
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
        job["coupon_failed"] = False
        return
    last = _at(job, "coupon_at", t)
    if job.get("coupon_failed") and last is not None and t - last < COUPON_RETRY_S:
        raise CouponNotReady(f'the coupon shows "{shown}", and choosing "{COUPON}" at {_hhmm(last)} '
                             f"did not take; tried again after {_hhmm(last + COUPON_RETRY_S)}")
    job["coupon_at"] = t
    sel.select_option(index=opts.index(COUPON))
    page.wait_for_timeout(800)
    if _selected(sel) != COUPON:
        job["coupon_failed"] = True
        raise CouponNotReady(f'selecting the coupon "{COUPON}" did not take (it shows "{_selected(sel)}")')
    job["coupon_failed"] = False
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
    "all (N)" (it shows empty after a second competition is chosen: fact b),
    "Add Game(s)", and the game count checked to have risen."""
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
    if any(o == "all (0)" for o in _options(day)):
        said.append(f"{label}: no games (all (0)) - not added")     # the select only
        return
    if not _selected(day).startswith("all ("):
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


def max_fair_age() -> float:
    """How old the fairs may be and still be handed over (FRESH): inside
    Render's FAIR_MAX_AGE_S, which ages them from the same time."""
    return FAIR_LIMIT_S - FAIR_MARGIN_S


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fresh(rows: list, fresh_at: float | None, t: float, said: list) -> list:
    """The rows, each carrying `fresh_at` (when its fair was made), when the
    fairs are fresh (FRESH); else none. Says the fairs' age either way."""
    if fresh_at is None:
        said.append("fairs not refreshed on this page yet: no rows handed over")
        return []
    age = t - fresh_at
    if age > max_fair_age():
        said.append(f"fairs not refreshed since {_hhmm(fresh_at)}: no rows handed over")
        return []
    said.append(f"fairs from {_hhmm(fresh_at)}, {int(age // 60)} min old")
    made = _iso(fresh_at)
    return [{**r, "fresh_at": made} for r in rows]


# --- the job's clocks (module-wide, kept on disk) ----------------------------
_JOB: dict = {}
_CLOCKS = ("refresh_at", "pressed_at", "coupon_at")
_FLAGS = ("press_failed", "coupon_failed")


def _job_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("SCRAPER_DATA_DIR", config.HERE / "data")) / JOB_FILE


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _clean_job(raw) -> dict:
    """The job's clocks from the file, each of its own type; anything else
    (a null, a string, a wrong type) is left out, as if never written."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for k in _CLOCKS:
        if _number(raw.get(k)):
            out[k] = float(raw[k])
    for k in _FLAGS:
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    if isinstance(raw.get("empty"), int) and not isinstance(raw.get("empty"), bool) and raw["empty"] >= 0:
        out["empty"] = raw["empty"]
    return out


def _job() -> dict:
    """The job's clocks, read from disk the first time (an unreadable file is
    an empty one)."""
    if not _JOB.get("_read"):
        try:
            _JOB.update(_clean_job(json.loads(_job_path().read_text())))
        except (OSError, ValueError, RecursionError):
            pass
        _JOB["_read"] = True
    return _JOB


def _at(job: dict, key: str, t: float) -> float | None:
    """A clock of the job's, or None when it is not there, not a number, or
    after `t` (a clock in the future, from a clock change or a bad file,
    blocks nothing)."""
    v = job.get(key)
    return float(v) if _number(v) and v <= t else None


def _save_job() -> None:
    """Atomic (temp file + rename). Never raises."""
    try:
        p = _job_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as fh:
                json.dump(_clean_job(_JOB), fh)
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    except Exception:
        pass


def _empty_rest_s(job: dict) -> float:
    """The rest after the job's last games left the coupon empty (EMPTY)."""
    return min(EMPTY_REST_S * 2 ** (max(job.get("empty", 1), 1) - 1), behaviour.get("games.look_again_s"))


def _gap_ok(job: dict, key: str, gap: float, t: float) -> float | None:
    """None when the job's `key` clock is at least `gap` behind `t` (or not
    there); else when it will be."""
    last = _at(job, key, t)
    return None if last is None or t - last >= gap else last + gap


# --- the refresh -------------------------------------------------------------
def _add_queue(page, queue: list, errors: dict, said: list, deadline: float) -> bool:
    """Add the queued competitions while the budget allows; a competition
    leaves the queue only once _add has run through (one that raises stays,
    and is dropped, said, after its second failure). True when one was
    tried."""
    tried = False
    while queue and _left(deadline) >= ADD_NEEDS_S:
        name = queue[0]
        tried = True
        try:
            _add(page, name, said)
        except Exception as exc:
            errors[name] = errors.get(name, 0) + 1
            if errors[name] >= 2:
                queue.pop(0)
                said.append(f"adding {name} failed twice ({exc.__class__.__name__}): left out this time")
                continue
            raise
        queue.pop(0)
    return tried


def _drawn(page) -> bool:
    """The table drawn for the games on the coupon (or every game hidden)."""
    games, rows = _counts(page)
    if rows:
        return True
    hidden = page.evaluate("""() => { for (const b of document.querySelectorAll('.dashboard button')) {
        const m = b.textContent.trim().match(/^(\\d+) games? hidden/); if (m) return +m[1]; } return 0; }""")
    return games > 0 and hidden >= games


def _empty(job: dict, state: dict, said: list, t: float):
    job["empty"] = job.get("empty", 0) + 1
    state.pop("refresh", None)
    state.pop("boot", None)
    raise Rest(t + _empty_rest_s(job), f"no games on the coupon after adding its {len(COMPETITIONS)} competitions "
                                       f"({job['empty']} time{'s' if job['empty'] != 1 else ''} running"
                                       + (f"; {said[-1]}" if said else "") + ")")


def _refresh(page, state: dict, job: dict, said: list, deadline: float, t: float, now: datetime) -> bool:
    """The refresh (REFRESH in the docstring), one step after another across
    calls: games on the page for the "Update Data" button (a fresh page's
    bootstrap), the press, the dot seen not green then green, "Clear Games",
    every competition added, the table drawn; then `fresh_at` = the press.
    True when the page was touched."""
    r = state.get("refresh")
    today = now.astimezone(LONDON).date().isoformat()
    touched = False
    if r is None:
        at, games_at = state.get("fresh_at"), state.get("games_at")
        due = (at is None or t - at >= behaviour.get("bb.coupon_update_every_s")
               or (games_at is not None and _london_day(games_at).isoformat() != today))
        if not due:
            return False
        if _counts(page)[0] == 0:
            # No games, so no "Update Data" button: the bootstrap adds
            # competitions, in order, until there are some.
            if "boot" not in state:
                gap = _empty_rest_s(job) if job.get("empty") else ADD_RETRY_S
                after = _gap_ok(job, "refresh_at", gap, t)
                if after is not None:
                    said.append(f"no games on the coupon; the next adding is after {_hhmm(after)}")
                    return False
                job["refresh_at"] = t
                state["boot"] = list(COMPETITIONS)
            touched = True
            while state["boot"] and _counts(page)[0] == 0 and _left(deadline) >= ADD_NEEDS_S:
                _add_queue(page, state["boot"][:1], state.setdefault("add_errors", {}), said, deadline)
                state["boot"].pop(0)
            if _counts(page)[0] == 0:
                if not state["boot"]:
                    _empty(job, state, said, t)
                return touched
            state.pop("boot")
            job["empty"] = 0
        gap = PRESS_RETRY_S if job.get("press_failed") else PRESS_MIN_GAP_S
        after = _gap_ok(job, "pressed_at", gap, t)
        if after is not None or _left(deadline) < UPDATE_WAIT_S + 1:
            return touched
        if not _press(page, "Update Data"):
            said.append('no "Update Data" button showing')
            return touched
        job["pressed_at"] = t
        r = state["refresh"] = {"stage": "confirm", "pressed_at": t, "not_green": False}
        touched = True
    if r["stage"] == "confirm":
        def seen() -> bool:
            if _dot(page) != "green":
                r["not_green"] = True
                return False
            return r["not_green"]
        if not _until(page, seen, min(UPDATE_WAIT_S, max(0.0, _left(deadline)))):
            if t - r["pressed_at"] > CONFIRM_S:
                state.pop("refresh")
                job["press_failed"] = True
                said.append(f'"Update Data" pressed at {_hhmm(r["pressed_at"])}: the data dot was not seen '
                            f"to go from not green to green (it is {_dot(page) or 'not shown'}); "
                            "nothing refreshed")
            else:
                said.append('"Update Data" pressed: waiting for the data dot to go green')
            return touched
        job["press_failed"] = False
        r["stage"] = "clear"
    if r["stage"] == "clear":
        if _left(deadline) < CLEAR_WAIT_S + 2:
            return touched
        if _counts(page)[0]:
            touched = True
            if not _press(page, "Clear Games"):
                said.append('no "Clear Games" button showing: nothing refreshed')
                state.pop("refresh")
                job["press_failed"] = True
                return touched
            if not _until(page, lambda: _counts(page)[0] == 0, CLEAR_WAIT_S):
                said.append(f'"Clear Games" did not clear the games ({_counts(page)[0]} still listed): '
                            "nothing added on top of them, nothing refreshed")
                state.pop("refresh")
                job["press_failed"] = True       # the next try waits PRESS_RETRY_S
                return touched
        r.update(stage="add", to_add=list(COMPETITIONS), day=today, errors={})
    if r["stage"] == "add":
        if r["day"] != today:
            # Midnight passed while adding: the competitions added before it
            # carry the old day's words. All of them again, on this day.
            said.append("midnight passed while the games were being added: adding them all again")
            r.update(stage="clear", day=today)
            return _refresh(page, state, job, said, deadline, t, now) or touched
        touched = _add_queue(page, r["to_add"], r["errors"], said, deadline) or touched
        if r["to_add"]:
            return touched
        r["stage"] = "drawn"
    if r["stage"] == "drawn":
        if _counts(page)[0] == 0:
            _empty(job, state, said, t)
        if not _until(page, lambda: _drawn(page), min(TABLE_WAIT_S, max(0.0, _left(deadline)))):
            if t - r["pressed_at"] > CONFIRM_S + 600:
                state.pop("refresh")
                said.append("the table was not drawn after the games were added: nothing refreshed")
            return touched
        job["empty"] = 0
        state["fresh_at"] = r["pressed_at"]
        state["games_at"] = t
        state.pop("refresh")
    return touched


# Per page, by id(page): when it was first seen and last called, when its
# games were added, a refresh under way, its fairs' fresh_at, and since when
# its calls have failed. bb_saves._state's rules (an entry holds its page; a
# closed page's entry is dropped). The job's own clocks are _JOB.
_STATE: dict[int, dict] = {}


def _other_page(page, t: float) -> bool:
    """Another open page has run this parser in the last OTHER_PAGE_S: a
    second job (or tab) on the coupon."""
    return any(st["page"] is not page and not st["page"].is_closed() and st.get("last_call") is not None
               and 0 <= t - st["last_call"] < OTHER_PAGE_S for st in _STATE.values())


def bb_saves_coupon(page, capture) -> Rows:
    """The Keeper saves coupon kept right, refreshed and read, in about
    CALL_BUDGET_S; the module's docstring has the order. Raises CouponNotReady
    when the page cannot be read as the coupon, Rest when nothing on it is in
    the window or no games could be added."""
    state = _page_state(page, _STATE)
    job = _job()
    started = time.time()
    deadline = started + CALL_BUDGET_S
    t = _clock()
    now = _now()
    state.setdefault("seen_at", t)
    if _other_page(page, t):
        raise CouponNotReady("another page is already running bb_saves_coupon (a second job or tab on the "
                             "coupon): this one does nothing")
    state["last_call"] = t
    page.set_default_timeout(STEP_TIMEOUT_MS)
    said: list[str] = []
    ok = False
    try:
        _on_tool(page, deadline)
        _ensure_coupon(page, job, said, deadline, t)
        touched = _refresh(page, state, job, said, deadline, t, now)
        drawn = datetime.fromtimestamp(state.get("games_at") or state["seen_at"], LONDON)
        may_rest = state.get("refresh") is None and state.get("games_at") is not None
        try:
            rows = read(page.content(), now, behaviour.get("games.within_h"), may_rest=may_rest, drawn=drawn)
        except CouponNotReady as exc:
            if not (touched or state.get("refresh")) or "logged out" in str(exc):
                raise
            rows = Rows([], f"{exc} - the games are being refreshed")
        ok = True
    except Rest:
        _STATE.pop(id(page), None)          # the runner closes the page
        raise
    finally:
        # Activity, so the page is not reloaded as stale (each reload costs a
        # rebuild); but a page whose calls have failed for FAIL_RELOAD_S running
        # is let go, so the runner's stale reload can recover it. A new page
        # starts its own FAIL_RELOAD_S: at most one such reload in that long.
        if ok:
            state.pop("fail_since", None)
        else:
            state.setdefault("fail_since", t)
        if ok or t - state["fail_since"] < FAIL_RELOAD_S:
            capture.last_activity = time.time()
        _save_job()
    if rows.said:
        said.append(rows.said)
    handed = fresh(rows, state.get("fresh_at"), t, said)
    return Rows(handed, "; ".join(said) or None)
