"""Bookie Bashing fair saves prices, read off the Bet Builder, for
POST /api/paddy/saves-fair.

The target's page is https://www.bookiebashing.net/tools/betbuilder/ (the
`bb-saves` target in targets.toml). There is no saves page: the
fair is the builder's "BB xSaves" stat, and it is read by DRIVING the builder
- selecting the game and typing each line - not by scraping a table. Learned
by hand on 26 Oct 2026:

- The builder is a Vue app that renders only after its "Update Data" button
  has pulled its model data (~60 MB: goals/config, goals/list, simulators).
  "Standard View" appearing is the sign it is up. The data goes stale after a
  minute by its own reckoning; it is refreshed at most every
  `bb.update_every_s`.
- Stat chain: "BB Player/Team Stats" -> "BB xSaves". Then Competition,
  Game(s) ("Home v Away - HH:MM [day] [flags]"; the list starts with group rows
  like "all (8) - ..." and "Wed (5) - ..."), and Player, which lists the two
  TEAMS (the keeper's side). Player is EMPTY when no bookmaker has posted a
  saves line for that game - the builder has no model for it then. The Premier
  League is often empty until a day or two before kickoff.
- "Combine Players/Games" adds a second block; its mode "Total Over Players"
  sums the two teams: match-total saves. It is NOT used any more (1 Dec 2026):
  Paddy Power sells saves PER GOALKEEPER ("Goalkeeper To Make N Or More
  Saves"; its page offered N = 3..10 on 26 Nov 2026) and has no match-total
  saves market, so each keeper is read on his own, one block with Player =
  his team.
- The line input has step=1 and the builder reads the INTEGER part: for a typed
  N or N.5, Over = more than N (at least N+1), the standard Over N.5 - but
  Under = fewer than N (at most N-1), NOT the standard Under N.5. So only Over
  is read; the server completes Under as its complement (saves.complete).
  "N or more saves" is therefore typed as N - 0.5 (integer part N - 1), the
  half-line form the job has always typed. Each row's `line` is that N - 0.5.
- The fair lands in the "Total Odds" field within a second, with no request:
  the model runs in the page. "Infinity" means no price.

UNSEEN ON THE REAL BUILDER (written 1 Dec 2026 without a look at the page;
check each live, with `python -m scraper look bb-saves` and a dump, before a
row is trusted):
- that with ONE block and Player = one team, "Total Odds" is that team's
  keeper alone, and the saves field still shows its Over/Under select (it was
  only ever set after "Total Over Players");
- that typing N - 0.5 with one block prices "N or more" for that keeper, as it
  did for the combined total;
- that the Player list names the teams as the game label does (the side is
  matched on the name), and how soon it is redrawn after the game changes;
- how late a price lands after a change, and whether "Infinity" is ever
  passing (a no-price N is typed once more before it counts).

ONLY GAMES WITHIN `games.within_h` HOURS: 72 live since 1 Dec 2026 (Callum:
"It should only scrape for games in the next 72 hours"), the code's default
48 (Callum, 11 Nov 2026: "It should only be doing this for games within the
next 48 hours."). A pass reads only the games under
COMPETITIONS kicking off within `games.within_h` hours (0: no limit); the
queue is rebuilt at the start of every pass, so the window moves with the
clock and a game that has kicked off drops out. With none that near the
parser raises rest.Rest: the runner closes the page and loads nothing until
`games.within_h` hours before the next game it saw, or `games.look_again_s`,
whichever is sooner (`python -m scraper wake bb-saves` ends a rest by hand).
The pair is the "Games" settings every job that reads games follows (Callum,
12 Nov 2026); this parser reads the catalogue's values, not a job's own
`within_h` (a parser is handed its page and capture only).

BB xSAVES IS NOT ALWAYS LISTED. Seen on 11 Nov 2026: at 17:57, after one data
pull, "BB Player/Team Stats" listed 12 stats (BB xSOT ... BB xScoreOrAssist)
and no BB xSaves - the page said "304s since data update", the Update Data
button carried a red dot, and the parser waited on the option every minute
until its timeout. At 20:05, after another pull, it listed 13, BB xSaves
between BB Player xCards and BB xScoreOrAssist. So it is there only when the
pull brought the saves model. Now nothing waits on it: a missing BB xSaves
marks the data for a fresh pull on the next call (BuilderNotReady says what
is listed), at most `bb.xsaves_retries` (~60 MB each) until it is found or
`bb.update_every_s` has passed since the last of them, the normal
`bb.update_every_s` applying meanwhile. The count is module-wide, not per page, so a timed
reload's new page does not start it again.

The window, like the rest, is absolute time: across a clock change
London wall-clock arithmetic would be an hour out.

ORDER of a call: bring the builder up (Update Data -> Standard View, at most
every `bb.update_every_s`); choose BB Player/Team Stats (once per data update);
with no queue, build it from the Game(s) lists (the game list can be read
before BB xSaves is chosen) - empty means a rest; choose BB xSaves (once per
data update); read the queued games: for each, Competition and Game(s), the
Player list read until two reads agree, then each team in Player in turn,
Over, and N = AT_LEAST (3..10) typed one at a time.

READING A PRICE. The display can show the last state's price for a while
after a change, so a price is only taken once "Total Odds" has moved off what
showed before the change and read the same twice (`_read_total`): after a
game or keeper change (`_choose_keeper`) and after each typed line
(`_read_line`). When the box already holds the line to type, AWAY_LINE is
typed first so the display has to move.

A ROW is one keeper's "N or more saves": {"home", "away", "kickoff", "team"
(the keeper's team as the builder's Player list names it), "side" ("home" |
"away"), "line" (N - 0.5), "over" (the fair)}. The side comes from the team's
NAME against the game label's two teams (the builder does not list them home
first), never from its place in the list; a list that names neither team is
not guessed at and gives no rows, and nor does a list identical to the game
before's (not yet redrawn) unless the two games share both teams: that game
is read again next pass. No price ("Infinity", nothing settled) at an N is
typed once more; still none, it is no row, and a fair over MAX_FAIR (which
Render's ingest would refuse with the whole post) is no row. Two Ns in a row
with no row end that keeper's ladder.

PACING. Nothing here loads a page: every step is an in-page selection, so the
Bookie Bashing load budget (sites.py) is untouched. Each call (every
PARSE_EVERY_S) works through games for at most `bb.call_budget_s`, then
returns what it has; a pass over COMPETITIONS takes a few calls. The page is marked
active after every call so the runner never reloads it as stale; a reload
only happens if this parser keeps failing, which is the right self-heal.

Every `bb.*` number is a setting in scraper/behaviour.py ("Bookie Bashing bet
builder"), and the window `games.*` ("Games"), read when it is used.
"""
import math
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .. import behaviour, browser
from ..rest import Rest, when

LONDON = ZoneInfo("Europe/London")
UTC = ZoneInfo("UTC")

# Option-label prefixes in the builder's Competition select, in the order they
# are walked. Editable here; what Paddy quotes saves on decides the list.
COMPETITIONS = (
    "English Premier League",
    "English Football League Cup",
    "UEFA Champions League",
    "UEFA Europa League",
    "UEFA Conference League",
    "English Sky Bet Championship",
    "Spanish La Liga",
    "Italian Serie A",
    "German Bundesliga",
    "French Ligue 1",
)
# "Goalkeeper To Make N Or More Saves": the N Paddy Power sells, per keeper.
# Seen on Paddy's real page on 26 Nov 2026: GOALKEEPER_TO_MAKE_3_OR_MORE_SAVES
# .. GOALKEEPER_TO_MAKE_10_OR_MORE_SAVES. Two keepers x 8 lines a game.
AT_LEAST = tuple(range(3, 11))
# Typed to move the box off a line it already holds ("1 or more"): never a
# ladder line, so the display has to move before and after it.
AWAY_LINE = 0.5
# The longest fair sent: render/api routers/saves_ingest.py FairSavesIn takes
# up to this, and one row past it would fail the whole post.
MAX_FAIR = 1000.0
READY_TIMEOUT_MS = 60_000     # the builder rendering after Update Data, per try

_GAME_RE = re.compile(r"^(?P<home>.+?) v (?P<away>.+?) - (?P<time>\d{1,2}:\d{2})\s*(?P<day>[^\[]*)")
_GROUP_RE = re.compile(r"^[\w ]+ \(\d+\)")


class BuilderNotReady(Exception):
    pass


def _now() -> datetime:
    """The clock the games.within_h window is read against (a seam for the tests)."""
    return datetime.now(LONDON)


def parse_game_label(label: str, now: datetime | None = None) -> dict | None:
    """"Bradford v Peterborough - 19:45 tomorrow [C] [S]" -> home, away and the
    kickoff as UTC ISO. None for the group rows ("all (8) - 19:45 tomorrow").

    The day is "" (today), "tomorrow", or an ordinal ("28th", "1st"): the next
    date from today with that day of the month. London time."""
    label = label.strip()
    m = _GAME_RE.match(label)
    if not m or _GROUP_RE.match(label):
        return None
    now = (now or datetime.now(LONDON)).astimezone(LONDON)
    hour, minute = (int(x) for x in m["time"].split(":"))
    day = m["day"].strip().lower()
    date = now.date()
    if day == "tomorrow":
        date += timedelta(days=1)
    elif day and day != "today":
        n = re.match(r"(\d{1,2})(st|nd|rd|th)$", day)
        if not n:
            return None
        want = int(n.group(1))
        for ahead in range(0, 62):
            d = now.date() + timedelta(days=ahead)
            if d.day == want:
                date = d
                break
        else:
            return None
    kickoff = datetime(date.year, date.month, date.day, hour, minute, tzinfo=LONDON)
    return {"home": m["home"].strip(), "away": m["away"].strip(),
            "kickoff": kickoff.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


# --- the page -------------------------------------------------------------------

def _field_select(page, label, nth=0):
    """The <select> in the builder field whose button is `label` (the builder's
    "button + select" rows). nth picks the block: 0 the first, 1 a combined
    one (look.py's steps can reach it; this job reads block 0 only)."""
    return page.locator(f"div.field:has(> div.control > button:has-text('{label}')) select").nth(nth)


def _options(sel) -> list[str]:
    return [o.strip() for o in sel.locator("option").all_inner_texts()]


def _select_label(sel, label: str) -> bool:
    opts = _options(sel)
    if label not in opts:
        return False
    sel.select_option(index=opts.index(label))
    return True


def _select_prefix(sel, prefix: str) -> str | None:
    for i, o in enumerate(_options(sel)):
        if o.startswith(prefix):
            sel.select_option(index=i)
            return o
    return None


def _stat_select(page, label: str):
    """The stat chain's selects carry no button; find the one holding `label`."""
    page.locator(f"select:has(option:text-is('{label}'))").first.select_option(label=label)


def _total_odds(page) -> float | None:
    box = page.locator("div.field:has(> div.control > button:text-is('Total Odds')) button").nth(1)
    try:
        v = float(box.inner_text().strip())
    except ValueError:
        return None
    return v if v > 1.0 else None


def _read_total(page, previous: float | None) -> float | None:
    """Total Odds after it has settled: the same value twice bb.settle_s apart,
    and not the previous line's (consecutive lines never price the same)."""
    settle = behaviour.get("bb.settle_s")
    deadline = time.time() + max(3.0, 4 * settle)      # always room for the two matching reads
    last = None
    while time.time() < deadline:
        v = _total_odds(page)
        if v is not None and v == last and v != previous:
            return v
        last = v
        time.sleep(settle)
    return last if last != previous else None


def _type_line(page, line: float):
    inp = page.locator("div.field:has(> div.control > button:text-is('saves')) input[type=number]").first
    inp.click()
    page.keyboard.press("Control+A")
    page.keyboard.type(f"{line:g}")
    page.keyboard.press("Tab")


def bring_up(page, state: dict, now: float, every_s: float | None = None) -> bool:
    """The builder up: "Update Data" until "Standard View" shows, again every
    `every_s` (bb.update_every_s when None; state["updated"]: when it last
    was), and a page that is not the builder at all said at once. True when
    the data was pulled on this call. Shared by every Bookie Bashing builder
    job (bb_saves, bb_builder, bb_team_stats). "Update Data" is pressed the
    way every click is, through browser.click."""
    standard = page.get_by_text("Standard View", exact=True).first
    if page.get_by_text("Update Data", exact=True).count() == 0:
        # Not the builder at all: logged out, Bookie Bashing sends the tool's
        # url to its "How it works" page. Said at once, not after a timeout.
        raise BuilderNotReady("not the bet builder page - logged out of Bookie Bashing?")
    every = behaviour.get("bb.update_every_s") if every_s is None else every_s
    if standard.is_visible() and now - state.get("updated", 0) < every:
        return False
    # One click does not always bring it up (a data pull that failed shows
    # as a red count by the title); a second usually does.
    tries = behaviour.get("bb.update_tries")
    for attempt in range(tries):
        try:
            browser.click(page, page.get_by_text("Update Data", exact=True).first)
            standard.wait_for(timeout=READY_TIMEOUT_MS)
            break
        except Exception:
            if attempt == tries - 1:
                raise BuilderNotReady("the builder did not render after Update Data")
    state["updated"] = now
    return True


def _ensure_ready(page, state: dict, now: float):
    """Bring the builder up (bring_up) and onto the BB Player/Team Stats
    section. BB xSaves is chosen later (_ensure_xsaves), only when there is a
    game to read."""
    if bring_up(page, state, now):
        state["queue"] = []                 # the games may have changed
        state["section_set"] = False
        state["stat_set"] = False
    if not state.get("section_set"):
        _stat_select(page, "BB Player/Team Stats")
        page.wait_for_timeout(600)
        state["section_set"] = True


def _ensure_xsaves(page, state: dict, now: float):
    """BB xSaves in the stats list, once per data update. It is only listed
    when the data pull brought the saves model (11 Nov 2026): when it is not
    there, nothing waits on it - the data is marked for a fresh pull on the
    next call, at most bb.xsaves_retries times until BB xSaves is found or
    bb.update_every_s has passed since the last of them; meanwhile the normal
    bb.update_every_s applies. The count is kept in _XSAVES, not per page: the
    runner gives the job a new page on every timed reload."""
    if state.get("stat_set"):
        return
    if page.locator("select:has(option:text-is('BB xSaves'))").count() == 0:
        listed = page.locator("select:has(option:text-is('BB xSOT'))")
        names = _options(listed.first) if listed.count() else []
        what = f" (listed: {', '.join(names)})" if names else ""
        if now - _XSAVES["last"] >= behaviour.get("bb.update_every_s"):
            _XSAVES["pulls"] = 0
        if _XSAVES["pulls"] < behaviour.get("bb.xsaves_retries"):
            _XSAVES["pulls"] += 1
            _XSAVES["last"] = now
            state["updated"] = 0            # the next call clicks Update Data again
            then = "updating the data again"
        else:
            then = "waiting for the next data update"
        raise BuilderNotReady(f"BB xSaves is not listed under BB Player/Team Stats{what} - {then}")
    _XSAVES["pulls"] = 0
    _stat_select(page, "BB xSaves")
    page.wait_for_timeout(600)
    state["stat_set"] = True


def _kickoff(game: dict) -> datetime:
    return datetime.fromisoformat(game["kickoff"].replace("Z", "+00:00"))


def _build_queue(page, now: datetime) -> tuple[list[tuple[str, str]], tuple[datetime, str] | None]:
    """(competition option, game option) for every game under COMPETITIONS
    kicking off within games.within_h hours of `now` (0: every game ahead);
    and the earliest game after that (its kickoff and "Home v Away"), None
    when there is none. The window is absolute time (UTC), as the rest is:
    London wall-clock arithmetic would be an hour out across a clock change."""
    comp = _field_select(page, "Competition")
    now = now.astimezone(UTC)
    within_h = behaviour.get("games.within_h")
    horizon = now + timedelta(hours=within_h) if within_h else datetime.max.replace(tzinfo=UTC)
    queue, later = [], None
    for prefix in COMPETITIONS:
        label = _select_prefix(comp, prefix)
        if label is None:
            continue
        page.wait_for_timeout(500)
        for g in _options(_field_select(page, "Game(s)")):
            game = parse_game_label(g, now)
            if game is None:
                continue
            kickoff = _kickoff(game)
            if now < kickoff <= horizon:
                queue.append((label, g))
            elif kickoff > horizon and (later is None or kickoff < later[0]):
                later = (kickoff, f"{game['home']} v {game['away']}")
    return queue, later


def _rest(now: datetime, later: tuple[datetime, str] | None) -> Rest:
    """Nothing within games.within_h hours: rest until games.within_h hours
    before the next game seen, or games.look_again_s, whichever is sooner."""
    within_h = behaviour.get("games.within_h")
    look_again = now.timestamp() + behaviour.get("games.look_again_s")
    if later is None:
        return Rest(look_again, "no games listed under the configured competitions")
    kickoff, teams = later
    return Rest(min(kickoff.timestamp() - within_h * 3600, look_again),
                f"no games within {within_h} hours - next is {teams}, {when(kickoff.timestamp())}")


def _select_game(page, comp_label: str, game_label: str) -> list[str]:
    """Point the (one) player block at the game; the teams its Player select
    lists once two reads bb.settle_s apart agree (the list is redrawn after
    the game changes), [] when the builder has no saves model for the game
    (an empty Player list) or the game is not there."""
    comp = _field_select(page, "Competition")
    if comp.count() == 0 or not _select_label(comp, comp_label):
        return []
    page.wait_for_timeout(400)
    if not _select_label(_field_select(page, "Game(s)"), game_label):
        return []
    page.wait_for_timeout(600)
    players = _field_select(page, "Player")
    teams = _options(players)
    for _ in range(4):
        time.sleep(behaviour.get("bb.settle_s"))
        again = _options(players)
        if again == teams:
            break
        teams = again
    return teams


def _norm(name: str) -> str:
    return " ".join(name.lower().split())


def _sides(teams: list[str], game: dict, before: tuple[dict, list[str]] | None = None) -> dict[str, str]:
    """Each listed team's side, by NAME against the game's home and away: the
    same name, else one name inside the other ("Hull City" for "Hull"). A
    team that fits neither (or both) takes the side the other one left, when
    there are two - but only once the list is known to be this game's: a list
    the same as the game before's (`before`: that game and its list) is a list
    not yet redrawn, unless the two games have the same two teams, and gives
    {} (no rows this pass; the game is read again next pass). Anything still
    unsure is left out, never guessed."""
    home, away = _norm(game["home"]), _norm(game["away"])
    teams = [t for t in teams if t]
    if before is not None:
        last_game, last_teams = before
        same_pair = {_norm(last_game["home"]), _norm(last_game["away"])} == {home, away}
        if [t for t in last_teams if t] == teams and not same_pair:
            return {}

    def fits(team: str, name: str) -> bool:
        t = _norm(team)
        return t == name or (bool(t) and bool(name) and (t in name or name in t))

    found = {}
    for team in teams:
        exact = [s for s, n in (("home", home), ("away", away)) if _norm(team) == n]
        loose = [s for s, n in (("home", home), ("away", away)) if fits(team, n)]
        sides = exact or loose
        if len(sides) == 1:
            found[team] = sides[0]
    if len(teams) == 2 and len(found) == 1:
        (known, side), = found.items()
        other = next(t for t in teams if t != known)
        found[other] = "away" if side == "home" else "home"
    if sorted(found.values()) != sorted(set(found.values())):
        return {}                           # two teams on one side: not guessed
    return found


_SAVES_FIELD = "div.field:has(> div.control > button:text-is('saves'))"


def _choose_keeper(page, index: int, before: float | None):
    """Player = that team, and Over on the saves field; then wait until the
    display has moved off `before` (what showed before the change) and
    settled, so the next read is this keeper's and not the last one's. A
    display that never moves (the same price, or an empty box) costs the
    wait's bound and no more."""
    _field_select(page, "Player").select_option(index=index)
    page.locator(f"{_SAVES_FIELD} select").first.select_option(value="over")
    page.wait_for_timeout(300)
    if _typed(page):
        _read_total(page, before)


def _typed(page) -> str:
    return page.locator(f"{_SAVES_FIELD} input[type=number]").first.input_value()


def _read_line(page, line: float) -> float | None:
    """Type `line` and read its price: the value showing before the typing is
    the one to move away from. When the box already holds `line`, typing it
    would change nothing, so AWAY_LINE is typed (and read) first."""
    if _typed(page) == f"{line:g}":
        before = _total_odds(page)
        _type_line(page, AWAY_LINE)
        _read_total(page, before)
    previous = _total_odds(page)
    _type_line(page, line)
    return _read_total(page, previous)


def _priced(fair: float | None) -> bool:
    return fair is not None and math.isfinite(fair) and fair <= MAX_FAIR


def _read_keeper(page, game: dict, team: str, side: str) -> list[dict]:
    """One keeper's ladder, N = AT_LEAST, typed as N - 0.5. An N with no
    price ("Infinity", nothing settled, or past MAX_FAIR) is typed once more
    and read again (a fair past MAX_FAIR is not); still none, it is no row.
    Two Ns in a row with no price end the ladder (rarer counts are no more
    likely to be priced)."""
    rows, misses = [], 0
    for n in AT_LEAST:
        line = n - 0.5
        fair = _read_line(page, line)
        if fair is None or not math.isfinite(fair):
            fair = _read_line(page, line)
        if not _priced(fair):
            misses += 1
            if misses >= 2:
                break
            continue
        misses = 0
        rows.append({**game, "team": team, "side": side, "line": line, "over": round(fair, 3)})
    return rows


def _read_game(page, comp_label: str, game_label: str, now: datetime,
               state: dict | None = None) -> list[dict]:
    """The block on this game, then each team's keeper in turn, every N. []
    when the builder has no saves model for the game (empty Player list), its
    teams cannot be told apart by name, or its Player list is still the game
    before's (state["last_list"]; read again next pass)."""
    state = {} if state is None else state
    game = parse_game_label(game_label, now)
    if game is None:
        return []
    before = _total_odds(page)
    teams = _select_game(page, comp_label, game_label)
    sides = _sides(teams, game, state.get("last_list"))
    state["last_list"] = (game, teams)
    rows = []
    for index, team in enumerate(teams):        # the select's own order
        if team not in sides:
            continue
        _choose_keeper(page, index, before)
        rows.extend(_read_keeper(page, game, team, sides[team]))
        before = _total_odds(page)
    return rows


# Per page (the game queue, when the data was last refreshed), by id(page).
# Each entry holds its page, so the id is not reused while the entry lives,
# and an entry whose page has closed is dropped on the next call.
_STATE: dict[int, dict] = {}
# The extra data pulls for a missing BB xSaves (_ensure_xsaves): how many since
# it was last found, and when the last was asked for. Not per page: a timed
# reload gives the job a new page, and the cap must hold across it.
_XSAVES = {"pulls": 0, "last": 0.0}


def _state(page, store: dict | None = None) -> dict:
    """The page's entry in `store` (default _STATE); closed pages' dropped."""
    store = _STATE if store is None else store
    for key in [k for k, st in store.items() if st["page"] is not page and st["page"].is_closed()]:
        del store[key]
    return store.setdefault(id(page), {"page": page})


def bb_saves(page, capture) -> list[dict]:
    """Drive the builder for up to bb.call_budget_s and return the saves fairs read.
    State (the game queue, when the data was last refreshed) lives per page.
    Raises Rest when no game kicks off within games.within_h hours."""
    state = _state(page)
    started = time.time()
    now = _now()
    page.set_default_timeout(8_000)         # a control that is not there is a skip, not a stall
    _ensure_ready(page, state, started)
    if not state.get("queue"):
        state["queue"], later = _build_queue(page, now)
        state["cursor"] = 0
        if not state["queue"]:
            _STATE.pop(id(page), None)      # the runner closes the page
            raise _rest(now, later)
    _ensure_xsaves(page, state, started)
    rows = []
    budget_s = behaviour.get("bb.call_budget_s")
    while state["cursor"] < len(state["queue"]) and time.time() - started < budget_s:
        comp_label, game_label = state["queue"][state["cursor"]]
        state["cursor"] += 1
        rows.extend(_read_game(page, comp_label, game_label, now, state))
    if state["cursor"] >= len(state["queue"]):
        state["queue"] = []                 # next call rebuilds (and refreshes when due)
    capture.last_activity = time.time()     # driven, not idle: never reload as stale
    return rows
