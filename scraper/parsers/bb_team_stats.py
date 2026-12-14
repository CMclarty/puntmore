"""Bookie Bashing's fair team fouls and team shots on target, read off its bet
builder one team and one stat at a time, for POST /api/paddy/team-fair.

Paddy Power sells "Team To Commit N Or More Fouls" (N = 9..16 on its Popular
tab) and "Team To Have N Or More Shots On Target" (N = 3..15 on its Shots
tab) per team; the Paddy sweep (`pp_most`) already sends those prices. This
reads the fairs. Callum asked for both to go live (10 Dec 2026: "Go live with
team sot and team Fouls"). The Betbuilder Coupon (`bb_saves_coupon`'s route)
does not serve them: it draws no Home/Away switch for a fouls preset, so a
preset prices only the team it was made with. So this drives the bet
builder, the page `bb_saves` drives for the keepers, and shares its code
(`bring_up`, `_field_select`, `_options`, `parse_game_label`).

The page is https://www.bookiebashing.net/tools/betbuilder/, signed in.

SEEN ON THE REAL PAGE, 14 Dec 2026 (the `bb-look` job's saved pages,
data/dumps/bb-look-20261214-{134858,134945,135026,135058}; cut into
tests/fixtures/bb_team_stats/, each file's first line the day it was saved:
the tool's own part, its Save Bet panel and the help link's address left out,
never the page's head, which holds the account's details;
fouls_players_only.html is a real page with the two team options taken out
by hand):
- The stat chain: "Bookiebashing Lines", "Soccer", "BB Player/Team Stats",
  then one select holding "BB xSOT", "BB xShots", ..., "BB xFouls", "BB
  xFouls Won", ..., "BB xSaves", ... (one select: switching stat is one
  choice in it).
- Then "Competition" ("English Premier League (21/21)", a "Featured" group
  then A-Z; the list also holds "English Premier League 2 - Div 1 (9/9)", so
  only a label starting "English Premier League (" is taken), "Search", "Game(s)" ("all (21) - 20:00", day groups like "Sat
  (5) - 12:30 19th", then each game: "Hull v Tottenham - 20:00 [C] [S]",
  "Brentford v Newcastle - 12:30 19th"), "Player" and a "Team" select
  (empty). Player lists "match", then the players and the two TEAMS by name,
  in one alphabetical list ("Hull" between "Hidemasa Morita" and "Ilyas
  Ansah", "Tottenham" last): 55 entries under BB xFouls, 46 under BB xSOT.
- Under them "Combine Players/Games" (never pressed here), then one field:
  an Over/Under/Most select, the line box (`input[type=number]`, step 1) and
  a static button naming the unit: "fouls" under BB xFouls, "shots" under BB
  xSOT. Then "Period" (1st Half, 2nd Half, Match, Each Half; Match shown).
- "Total Odds" and its value; "Reset", "Update Data" and a counter "164s
  since data update (please update for highest accuracy)"; then the bet in
  words, in a message box of its own: "Hull v Tottenham - Tottenham (Over 9.5
  fouls)", "Hull v Tottenham - Hull (Over 3.5 shots on target)".
- With no team chosen the bet reads "Hull v Tottenham - undefined (Over 0.5
  fouls)" and Total Odds "—". On first choosing a team the line box is 0.5:
  Tottenham Over 0.5 fouls 1.00, Over 0.5 shots on target 1.01.
- Real fairs: Tottenham Over 9.5 fouls 1.43, Over 12.5 fouls 2.84; Hull Over
  12.5 fouls 2.77 (the team changed, the line kept), Over 9.5 fouls 1.42; Hull
  Over 3.5 shots on target 1.95; Tottenham Over 4.5 shots on target 1.86.
- After switching stat the line can persist: BB xSOT chosen straight after
  Hull Over 9.5 fouls showed "Hull v Tottenham - Hull (Over 9.5 shots on
  target)" and 192.91. The bet text says what is priced, so it is the proof.
- The selects' choices and the line typed are not in the page's HTML (Vue
  holds them); the bet text and Total Odds are.
- Seen on 10 Dec 2026, not saved: for a game days away (Ipswich v Newcastle)
  the BB xFouls Player list held players only, no team names. Such a game has
  no team price; it is skipped, said in the job's status, and tried again
  NO_TEAMS_RETRY_S later. Never "match", never a sum of players.

ASSUMED, NOT SEEN (check live with `python -m scraper look` and a dump):
- that the builder recomputes on the line box's change (each saved page had
  the line typed as `look` types it: a click, select-all, the text, Tab;
  this types the same way, then Shift+Tab back into the box, and clicks it
  again only when the focus is not there);
- that "Update Data" on a drawn builder resets the counter to a few seconds
  once the data has landed, within PULL_WAIT_S (60 s) of the press (the
  pull is taken as landed only then; a page with no counter at all is taken
  on "Standard View", as bb_saves takes it);
- that Total Odds catches up with the bet text within SAME_HOLD_S (3 s): a
  total still unmoved after that is taken as this line's price (two lines
  can price alike), and one slower than READ_WAIT_S (5 s) is no price, the
  line typed once more;
- that a call reads about LADDERS_PER_HOUR (45) ladders an hour: an
  estimate (a call a minute, less the pulls and the ladders carried over),
  not measured on the live page;
- that a Period other than Match would change the bet's words (Period is set
  to Match anyway, only when it shows something else);
- how a game further out writes its day ("19th" seen; parse_game_label also
  reads "tomorrow").

A PRICE IS TAKEN ONLY WITH PROOF it is this item's (`fair_shown`): the bet
text reads exactly "<Home> v <Away> - <Team> (Over <line> <words>)", words
"fouls" or "shots on target", the game and team as the builder writes them;
and Total Odds has settled: the same text twice `bb.settle_s` apart with
that bet text, and either moved off what showed before the line was typed or,
not moved, held SAME_HOLD_S under that bet text (two lines can price alike;
a slow recompute must not hand this line the line before's price). The fair must be a number above 1
and at most bb_saves.MAX_FAIR (1000). Otherwise no row. A line with no price
is typed once more; two lines in a row with none end the ladder, and so does
a fair past LADDER_STOP_FAIR (each higher line is longer still, and no Paddy
price, at most 10 on Render, is value against it).

A ROW is one team's "N or more": {"market": "fouls" | "sot", "home", "away"
(from the game label "Home v Away"), "kickoff" (UTC ISO, from the label's
London time), "team" (as the builder's Player list writes it, which is the
label's own name: Render matches Bookie Bashing's names to Paddy's as it does
for the saves), "side" ("home" | "away", the label's side whose name the
team is), "line" (N - 0.5), "over" (the fair, to 3 places), "fresh_at" (UTC
ISO: the data pull the fair was read from; Render ages the fair from it)}.
Fouls N = 9..16 (Paddy's Popular tab, 2 Dec 2026); shots on target N = 3..15
(TEAM_TO_HAVE_<N>_OR_MORE_SHOTS_ON_TARGET listed on 9 Dec 2026,
tests/fixtures/pp_most/9-*). Only the English Premier League, only games
kicking off within `games.within_h` hours (the "Games" setting; a parser is
handed its page and capture only).

LOAD ON BOOKIE BASHING IS THE FIRST CONCERN. Callum, 1 Dec 2026:
"technically the prime target is reducing scraping load on BB", and "the fair
odds very rarely change". Only "Update Data" makes a request (the builder's
model, about 60 MB); choosing and typing are worked in the page.
- An ITEM is one game, one stat, one team: one ladder. A call reads at most
  ONE item (about 5 to 10 seconds of the single loop; a ladder cut short by
  CALL_BUDGET_S is carried on next call), nearest kick-off first. A call
  that pulls first watches the pull land for up to PULL_WAIT_S (60 s).
- CAPACITY: about LADDERS_PER_HOUR (45) ladders an hour. With more due than
  that, the queue being nearest kick-off first, the nearest games are read
  again each hour and the furthest lapse (no fair sent), never the nearest;
  the status says how many ladders are left unread for lack of time.
- An item is read again only once the pull it was read from is REREAD_S old.
- The data is pulled only when an item is due (or the game list is REREAD_S
  old) and this page's own pull is REREAD_S old, or the page is fresh: about
  once an hour while there are games, none when every fair is fresh. A pull
  that does not land is not tried again for PULL_RETRY_S.
- Between reads a call touches nothing: it checks the page is the builder,
  and hands over the rows it holds.
- Steady state for 6 games: 1 pull and 24 ladders an hour. Each ladder:
  the stat (one select, when it changes), the game (one select, when it
  changes), the team (one select), Over and Match (a select each only when
  not already so), a click into the line box, and a typed line per N (8 for
  fouls; for shots on target up to 13, fewer once a fair passes
  LADDER_STOP_FAIR). tests/test_bb_team_stats.py runs that hour and counts.
- It presses nothing but "Update Data" (through bring_up) and the line box
  (to put the cursor in it), both through browser.click; it types only in
  the line box. Never Save, Save Preset, a tracker button, Reset, "Combine
  Players/Games", AND/OR/NOT/MOST/LEAST: it never writes to the account.

THE ROWS HELD. Every item's rows are kept with their `fresh_at`, per job in
`<data>/bb_team_stats.json` (written atomically, never raising), with the
game list, the holds and the pull clock, so a reload or a restart re-reads
nothing still fresh. Each call hands over every held row whose fair is at
most FAIR_LIMIT_S - FAIR_MARGIN_S (6600 s) old and whose game is ahead and in
the window; the runner sends them each minute and Render ages each fair from
its `fresh_at` (FAIR_MAX_AGE_S, 2 hours). An item that has gone stale and is
not yet read again sends nothing: old fairs are never sent as fresh.

With no game in the window the job rests as `bb_saves` does: until
`games.within_h` hours before the next game listed, or
`games.look_again_s`, whichever is sooner. A second page running this parser
is refused (two tabs would undo each other's choices). Every call that works
marks the page active, so the runner never reloads it as stale (a reload
costs a pull); a page failing FAIL_RELOAD_S running is let go for one stale
reload.
"""
import json
import math
import os
import pathlib
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .. import behaviour, browser, config
from ..rest import Rest, when
from .bb_saves import (MAX_FAIR, BuilderNotReady, _field_select, _options, _select_prefix,
                       _state as _page_state, bring_up, parse_game_label)
from .dom import Node, parse
from .rows import Rows

LONDON = ZoneInfo("Europe/London")
UTC = ZoneInfo("UTC")


@dataclass(frozen=True)
class Stat:
    market: str          # the row's market, and Render's: "fouls" | "sot"
    option: str          # the stat select's option
    unit: str            # the static button beside the line box
    words: str           # the bet text's last words
    at_least: tuple      # the N read: "N or more", typed as N - 0.5


STATS = (
    Stat("fouls", "BB xFouls", "fouls", "fouls", tuple(range(9, 17))),
    Stat("sot", "BB xSOT", "shots", "shots on target", tuple(range(3, 16))),
)
BY_MARKET = {s.market: s for s in STATS}
SECTION = "BB Player/Team Stats"
COMPETITION = "English Premier League"
COMPETITION_LABEL = COMPETITION + " ("      # "English Premier League (21/21)"; never "... League 2 - Div 1 (9/9)"

REREAD_S = 3600             # an item is read again once the pull it came from is this old; pulls this far apart
PULL_RETRY_S = 600          # per job: after a pull that did not land
PULL_PROOF_S = 60           # the counter at most this after a pull: it landed
PULL_WAIT_S = 60.0          # how long a pull (about 60 MB) is watched for landing; a late one is not pressed again
NO_TEAMS_RETRY_S = 3600     # a game whose Player list names no team is tried again this much later
NOT_LISTED_RETRY_S = 3600   # a game, or a stat, the builder does not list: tried again this much later
LADDER_STOP_FAIR = 50.0     # a fair past this ends the ladder (higher lines only longer)
AWAY_LINE = 0.5             # typed first when the box already holds the line: never a ladder line
CALL_BUDGET_S = 20.0        # a call, about; a ladder not done is carried to the next
LINE_NEEDS_S = 6.0          # budget left to type another line (READ_WAIT_S and the typing)
STEP_TIMEOUT_MS = 5000      # every Playwright call
READ_WAIT_S = 5.0           # a typed line's price settling
STABLE_S = 1.2              # a no-price that moved off the total before the typing counts once held this long
SAME_HOLD_S = 3.0           # a total NOT moved off the one before the typing counts only once held this long
LADDERS_PER_HOUR = 45       # about what an hour of calls reads (a call a minute, less pulls and carried ladders)
FAIR_LIMIT_S = 7200         # Render's FAIR_MAX_AGE_S (render/api/app/cards/saves.py)
FAIR_MARGIN_S = 600         # the fairs handed over stay this far inside it
FAIL_RELOAD_S = 1800        # a page failing this long is no longer marked active (a stale reload)
OTHER_PAGE_S = 300          # another page called this recently is a second job: this one refuses
JOB_FILE = "bb_team_stats.json"

_AGE_RE = re.compile(r"(\d+)\s*s since data update")


def _now() -> datetime:
    """The clock game labels and the window are read against (a seam for the tests)."""
    return datetime.now(LONDON)


def _clock() -> float:
    """The clock the job's and the page's times are kept in (a seam for the tests)."""
    return time.time()


def _hhmm(ts: float) -> str:
    return datetime.fromtimestamp(ts, LONDON).strftime("%H:%M")


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm(s: str | None) -> str:
    return " ".join((s or "").split())


# --- the proof (pure) ----------------------------------------------------------
def bet_text(game: dict, team: str, line: float, stat: Stat) -> str:
    """The bet as the builder writes it when this item is what is priced."""
    return f"{game['home']} v {game['away']} - {team} (Over {line:g} {stat.words})"


def _fair(text: str | None) -> float | None:
    try:
        v = float(_norm(text))
    except ValueError:
        return None
    return v if math.isfinite(v) and 1.0 < v <= MAX_FAIR else None


def fair_shown(shown: dict, game: dict, team: str, line: float, stat: Stat) -> float | None:
    """The fair the page shows for this item, or None: the bet text must be
    exactly this game, team, "Over <line>" and the stat's words, and Total
    Odds a number above 1 and at most MAX_FAIR. Settling is _settled's."""
    if _norm(shown.get("bet")) != _norm(bet_text(game, team, line, stat)):
        return None
    return _fair(shown.get("total"))


def team_sides(players: list[str], game: dict) -> dict[str, str]:
    """side -> the Player option that is that side's team: an option whose
    name is the game label's home or away name, exactly (any case, spaces
    evened). The list mixes the players in, so nothing looser: a side with no
    such option, or two, is left out, never guessed."""
    out = {}
    for side in ("home", "away"):
        name = _norm(game[side]).casefold()
        hits = [p for p in players if _norm(p).casefold() == name]
        if len(hits) == 1:
            out[side] = _norm(hits[0])
    if len(out) == 2 and out["home"].casefold() == out["away"].casefold():
        return {}
    return out


def _text(node: Node) -> str:
    out = []

    def walk(n: Node):
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
            elif c.tag not in ("script", "style"):
                walk(c)
    walk(node)
    return _norm("".join(out))


def _field_node(root: Node, label: str) -> Node | None:
    """The div.field one of whose div.control children holds a button reading `label`."""
    for f in root.find_all(lambda n: n.tag == "div" and n.has_class("field")):
        for c in f.children:
            if isinstance(c, Node) and c.tag == "div" and c.has_class("control"):
                if any(isinstance(b, Node) and b.tag == "button" and _text(b) == label for b in c.children):
                    return f
    return None


def _field_buttons(field: Node) -> list[Node]:
    return [b for c in field.children if isinstance(c, Node) and c.tag == "div" and c.has_class("control")
            for b in c.children if isinstance(b, Node) and b.tag == "button"]


def read_html(html: str) -> dict:
    """What the page's HTML shows (the pure twin of _SHOWN_JS, for the tests
    and a saved page): `bet` (the one message box holding text alone, None
    unless exactly one), `total` (Total Odds' value), `unit` (the static
    button beside the line box: "fouls", "shots", "saves"), `age` (the data
    counter's seconds), `players` (the Player list) and `games` (Game(s))."""
    root = parse(html or "")
    bets = [n for n in root.find_all(lambda n: n.tag == "div" and n.has_class("message-body")
                                     and n.parent is not None and n.parent.has_class("message")
                                     and n.parent.has_class("is-info"))
            if not any(isinstance(c, Node) for c in n.children)]
    out = {"bet": _text(bets[0]) if len(bets) == 1 else None, "total": None, "unit": None,
           "age": None, "players": [], "games": []}
    total = _field_node(root, "Total Odds")
    if total is not None:
        buttons = _field_buttons(total)
        out["total"] = _text(buttons[1]) if len(buttons) > 1 else None
    for unit in ("fouls", "shots", "saves"):
        if _field_node(root, unit) is not None:
            out["unit"] = unit
    m = _AGE_RE.search(_text(root))
    out["age"] = int(m[1]) if m else None
    for label, key in (("Player", "players"), ("Game(s)", "games")):
        f = _field_node(root, label)
        sel = f.find(lambda n: n.tag == "select") if f is not None else None
        if sel is not None:
            out[key] = [_text(o) for o in sel.find_all(lambda n: n.tag == "option")]
    return out


# --- the page (Playwright) -------------------------------------------------------
# What read_html reads, in the page: one round trip, no request.
_SHOWN_JS = """() => {
  const norm = s => (s || '').split(/\\s+/).filter(Boolean).join(' ');
  const field = label => [...document.querySelectorAll('div.field')].find(f => [...f.children].some(
      c => c.matches('div.control') && [...c.children].some(b => b.tagName === 'BUTTON' && norm(b.textContent) === label)));
  const bets = [...document.querySelectorAll('div.message.is-info > div.message-body')].filter(b => b.children.length === 0);
  const tf = field('Total Odds');
  const tb = tf ? [...tf.children].filter(c => c.matches('div.control')).flatMap(c => [...c.children].filter(b => b.tagName === 'BUTTON')) : [];
  const age = (document.body.innerText || '').match(/(\\d+)\\s*s since data update/);
  return {bet: bets.length === 1 ? norm(bets[0].textContent) : null,
          total: tb.length > 1 ? norm(tb[1].textContent) : null,
          age: age ? +age[1] : null};
}"""
_SELECTED_JS = "s => s.selectedIndex < 0 ? '' : s.options[s.selectedIndex].text.trim()"
_FOCUSED_JS = "e => e === document.activeElement"


def _shown(page) -> dict:
    return page.evaluate(_SHOWN_JS)


def is_competition(label: str) -> bool:
    """The Premier League's own label, "English Premier League (21/21)": never
    "English Premier League 2 - Div 1 (9/9)", which the list also holds."""
    return _norm(label).startswith(COMPETITION_LABEL)


def _selected(sel) -> str:
    return _norm(sel.evaluate(_SELECTED_JS))


def _quote(s: str) -> str:
    return json.dumps(s)


def _unit_field(stat: Stat) -> str:
    return f"div.field:has(> div.control > button:text-is({_quote(stat.unit)}))"


def _choose(sel, text: str, say: list | None = None) -> bool:
    """`sel` on the option reading `text` (spaces evened); chosen only when
    another shows. False when there is no such option."""
    want = _norm(text)
    if _selected(sel) == want:
        return True
    opts = [_norm(o) for o in _options(sel)]
    if want not in opts:
        return False
    sel.select_option(index=opts.index(want))
    if say is not None:
        say.append(want)
    return True


def _stat_select(page, label: str):
    return page.locator(f"select:has(option:text-is({_quote(label)}))").first


def _on_builder(page) -> None:
    """The builder page, signed in, or BuilderNotReady saying what it is."""
    if page.locator("input[type=password]:visible").count():
        raise BuilderNotReady("logged out of Bookie Bashing: a sign-in form is showing")
    if page.get_by_text("Update Data", exact=True).count() == 0:
        raise BuilderNotReady("not the bet builder page - logged out of Bookie Bashing?")


def _pull(page, state: dict, job: dict, t: float, said: list) -> bool | None:
    """The data pulled when this page's own pull is REREAD_S old (or the
    builder is not drawn): bring_up, then the counter seen at most
    PULL_PROOF_S. True when pulled on this call, False when not needed. A
    pull that does not land raises, and holds the next for PULL_RETRY_S (per
    job): None, said, while held."""
    drawn = page.get_by_text("Standard View", exact=True).first.is_visible()
    if drawn and t - state.get("updated", 0) < REREAD_S:
        return False
    failed = _at(job, "pull_failed_at", t)
    if failed is not None and t - failed < PULL_RETRY_S:
        said.append(f"the data pull at {_hhmm(failed)} did not land; tried again after "
                    f"{_hhmm(failed + PULL_RETRY_S)}")
        return None
    try:
        bring_up(page, state, t, every_s=REREAD_S)
    except BuilderNotReady:
        job["pull_failed_at"] = t
        raise
    end = time.time() + PULL_WAIT_S
    while True:
        age = _shown(page).get("age")
        if age is None and drawn is False:
            break                        # a fresh page: "Standard View" is the proof (bring_up)
        if age is not None and age <= PULL_PROOF_S:
            break
        if time.time() >= end:
            job["pull_failed_at"] = t
            state["updated"] = 0
            raise BuilderNotReady("Update Data pressed and the data counter did not reset "
                                  f"({'none shown' if age is None else f'{age}s since data update'})")
        time.sleep(0.5)
    job.pop("pull_failed_at", None)
    state["unlisted"] = {}
    said.append(f"data pulled at {_hhmm(t)}")
    return True


def _read_games(page, job: dict, now: datetime, t: float, said: list) -> None:
    """The Premier League's games off Game(s), kept as the job's list."""
    section = _stat_select(page, SECTION)
    if section.count() == 0 or not _choose(section, SECTION):
        raise BuilderNotReady(f"no {SECTION!r} in the stat chain")
    page.wait_for_timeout(300)
    comp = _field_select(page, "Competition")
    if comp.count() == 0:
        raise BuilderNotReady("no Competition select on the builder")
    if not is_competition(_selected(comp)):
        if _select_prefix(comp, COMPETITION_LABEL) is None:
            job["games"], job["games_at"] = [], t
            said.append(f"no {COMPETITION} under Competition")
            return
        page.wait_for_timeout(500)
    games = []
    for label in _options(_field_select(page, "Game(s)")):
        g = parse_game_label(label, now)
        if g is not None:
            games.append({**g, "label": _norm(label)})
    job["games"], job["games_at"] = games, t


def _kickoff(game: dict) -> datetime:
    return datetime.fromisoformat(game["kickoff"].replace("Z", "+00:00"))


def _window(now: datetime) -> tuple[datetime, datetime | None]:
    within_h = behaviour.get("games.within_h")
    now = now.astimezone(UTC)
    return now, (now + timedelta(hours=within_h) if within_h else None)


def _in_window(game: dict, now: datetime) -> bool:
    start, end = _window(now)
    k = _kickoff(game)
    return start < k and (end is None or k <= end)


def _rest(now: datetime, games: list[dict]) -> Rest:
    within_h = behaviour.get("games.within_h")
    look_again = now.timestamp() + behaviour.get("games.look_again_s")
    later = [g for g in games if _kickoff(g) > now.astimezone(UTC)]
    if not later:
        return Rest(look_again, f"no {COMPETITION} game listed on the bet builder")
    g = min(later, key=_kickoff)
    k = _kickoff(g).timestamp()
    return Rest(min(k - within_h * 3600, look_again),
                f"no {COMPETITION} game within {within_h:g} hours - next is {g['home']} v {g['away']}, {when(k)}")


def item_key(game: dict, stat: Stat, side: str) -> str:
    return f"{game['home']} v {game['away']}|{game['kickoff']}|{stat.market}|{side}"


def due(job: dict, now: datetime, t: float, unlisted: dict | None = None) -> list[tuple]:
    """(game, stat, side, key) for every item due, nearest kick-off first:
    never read, or read from a pull REREAD_S old; not held. Within a game the
    sides go home, away for fouls and away, home for shots on target, so the
    team chosen carries over the stat switch."""
    out = []
    unlisted = unlisted or {}
    games = sorted((g for g in job.get("games", []) if _in_window(g, now)),
                   key=lambda g: (g["kickoff"], g["label"]))
    for g in games:
        for i, stat in enumerate(STATS):
            if unlisted.get(stat.market, 0) > t:
                continue
            for side in (("home", "away") if i % 2 == 0 else ("away", "home")):
                key = item_key(g, stat, side)
                if _held_until(job, key) > t:
                    continue
                it = job.get("items", {}).get(key)
                if it is not None and t - it["fresh_at"] < REREAD_S:
                    continue
                out.append((g, stat, side, key))
    return out


def _players(page) -> list[str]:
    """The Player list once two reads bb.settle_s apart agree (it is redrawn
    after the game or the stat changes)."""
    sel = _field_select(page, "Player")
    teams = _options(sel)
    for _ in range(4):
        time.sleep(behaviour.get("bb.settle_s"))
        again = _options(sel)
        if again == teams:
            break
        teams = again
    return teams


def _hold(job: dict, key: str, until: float, why: str) -> None:
    job.setdefault("holds", {})[key] = {"until": until, "why": why}


def _held_until(job: dict, key: str) -> float:
    h = job.get("holds", {}).get(key)
    return h["until"] if h else 0.0


def _point(page, state: dict, job: dict, game: dict, stat: Stat, side: str, key: str,
           t: float, said: list, acts: list) -> str | None:
    """The builder on this stat, game and team, Over, Match: the team's name,
    or None (said; the item held)."""
    sel = _stat_select(page, stat.option)
    if sel.count() == 0:
        listed = _options(_stat_select(page, "BB xSOT").first) if _stat_select(page, "BB xSOT").count() else []
        state.setdefault("unlisted", {})[stat.market] = t + NOT_LISTED_RETRY_S
        said.append(f"{stat.option} is not listed under {SECTION}"
                    + (f" (listed: {', '.join(listed)})" if listed else "") + ": waiting for the next data pull")
        return None
    if not _choose(sel, stat.option, acts):
        return None
    page.wait_for_timeout(300)
    comp = _field_select(page, "Competition")
    if not is_competition(_selected(comp)):
        if _select_prefix(comp, COMPETITION_LABEL) is None:
            return None
        acts.append(COMPETITION)
        page.wait_for_timeout(400)
    if not _choose(_field_select(page, "Game(s)"), game["label"], acts):
        for s in ("home", "away"):
            _hold(job, item_key(game, stat, s), t + NOT_LISTED_RETRY_S, "the game is not under Game(s)")
        job["games_at"] = None                      # labels change with the day: listed again
        said.append(f"{game['label']!r} is no longer under Game(s): the game list is read again")
        return None
    page.wait_for_timeout(500)
    sides = team_sides(_players(page), game)
    team = sides.get(side)
    if team is None:
        for s in ("home", "away"):
            if s not in sides:
                _hold(job, item_key(game, stat, s), t + NO_TEAMS_RETRY_S,
                      f"the {stat.option} Player list does not name the team: no team price")
        return None
    if not _choose(_field_select(page, "Player"), team, acts):
        return None
    ou = page.locator(f"{_unit_field(stat)} select").first
    if ou.count() == 0:
        raise BuilderNotReady(f"no line field reading {stat.unit!r} under {stat.option}")
    if ou.input_value() != "over":
        ou.select_option(value="over")
        acts.append("Over")
    period = _field_select(page, "Period")
    if period.count() and period.input_value() != "match":
        period.select_option(value="match")
        acts.append("Match")
    page.wait_for_timeout(300)
    return team


def _settled(page, game: dict, team: str, line: float, stat: Stat, before: str | None) -> float | None:
    """This item's fair once it has settled (the docstring's proof), or None:
    the bet never read as this item, or no price at it (a dash, "Infinity",
    past MAX_FAIR), within READ_WAIT_S. Under the right bet text a total that
    moved off `before` is taken once two reads agree (a no-price once held
    STABLE_S); one that has NOT moved only once held SAME_HOLD_S, so a slow
    recompute never hands this line the line before's price."""
    settle = behaviour.get("bb.settle_s")
    end = time.time() + READ_WAIT_S
    want = _norm(bet_text(game, team, line, stat))
    last, since = None, time.time()
    while True:
        s = _shown(page)
        seen = (_norm(s.get("bet")), _norm(s.get("total")))
        if seen != last:
            last, since = seen, time.time()
        elif seen[0] == want:
            fair = fair_shown(s, game, team, line, stat)
            moved = seen[1] != _norm(before)
            held = time.time() - since >= (STABLE_S if moved else SAME_HOLD_S)
            if fair is not None and (moved or held):
                return fair
            if fair is None and held:
                return None
        if time.time() >= end:
            return None
        time.sleep(settle)


def _type(page, stat: Stat, line: float, acts: list) -> None:
    """The line typed in the box as `look` types it (select-all, the text,
    Tab), then Shift+Tab back into it; the box is clicked (browser.click)
    only when the cursor is not in it."""
    box = page.locator(f"{_unit_field(stat)} input[type=number]").first
    if not box.evaluate(_FOCUSED_JS):
        browser.click(page, box)
        acts.append("click")
    page.keyboard.press("Control+A")
    page.keyboard.type(f"{line:g}")
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    acts.append(f"type {line:g}")


def _read_line(page, game, team, line, stat, acts) -> float | None:
    """Type `line` and read its price. When the box already holds `line`
    (a line kept over a switch, or one typed again after no price), typing it
    would change nothing, so AWAY_LINE is typed first (bb_saves' rule)."""
    box = page.locator(f"{_unit_field(stat)} input[type=number]").first
    if box.input_value() == f"{line:g}":
        _type(page, stat, AWAY_LINE, acts)
    before = _shown(page).get("total")
    _type(page, stat, line, acts)
    return _settled(page, game, team, line, stat, before)


def _ladder(page, state: dict, game: dict, stat: Stat, side: str, team: str, key: str,
            deadline: float, acts: list) -> list[dict] | None:
    """One team's ladder for one stat, carried in state["ladder"] across calls
    while the budget runs short; the rows, or None when not done yet."""
    lad = state.get("ladder")
    if not lad or lad["key"] != key or lad["pull"] != state.get("updated"):
        lad = state["ladder"] = {"key": key, "pull": state.get("updated"), "i": 0, "misses": 0, "rows": []}
    ns = stat.at_least
    while lad["i"] < len(ns):
        if deadline - time.time() < LINE_NEEDS_S:
            return None
        n = ns[lad["i"]]
        line = n - 0.5
        fair = _read_line(page, game, team, line, stat, acts)
        if fair is None:
            fair = _read_line(page, game, team, line, stat, acts)
        lad["i"] += 1
        if fair is None:
            lad["misses"] += 1
            if lad["misses"] >= 2:
                break
            continue
        lad["misses"] = 0
        lad["rows"].append({"market": stat.market, "home": game["home"], "away": game["away"],
                            "kickoff": game["kickoff"], "team": team, "side": side, "line": line,
                            "over": round(fair, 3)})
        if fair > LADDER_STOP_FAIR:
            break
    state.pop("ladder", None)
    return lad["rows"]


def held(job: dict, now: datetime, t: float) -> tuple[list[dict], dict]:
    """The rows to hand over (the docstring's THE ROWS HELD), each with its
    `fresh_at`, and a count of what is held."""
    rows, info = [], {"items": 0, "stale": 0, "oldest": None}
    for key, it in list(job.get("items", {}).items()):
        game = {"kickoff": it["kickoff"]}
        if _kickoff(game) <= now.astimezone(UTC):
            del job["items"][key]                   # kicked off: gone
            continue
        if not _in_window(game, now):
            continue
        if t - it["fresh_at"] > FAIR_LIMIT_S - FAIR_MARGIN_S:
            info["stale"] += 1
            continue
        info["items"] += 1
        info["oldest"] = it["fresh_at"] if info["oldest"] is None else min(info["oldest"], it["fresh_at"])
        made = _iso(it["fresh_at"])
        rows.extend({**r, "fresh_at": made} for r in it["rows"])
    return rows, info


def _waiting_said(job: dict, now: datetime, t: float, unlisted: dict, said: list) -> None:
    """The ladders due and not read, said plainly: one is read a call, nearest
    kick-off first, so past about LADDERS_PER_HOUR the furthest games' fairs
    lapse while the nearest stay fresh."""
    n = len(due(job, now, t, unlisted))
    if not n:
        return
    line = (f"{n} ladder{'' if n == 1 else 's'} left unread for lack of time "
            f"(one read a call, nearest kick-off first)")
    if n > LADDERS_PER_HOUR:
        line += f"; more than an hour reads (about {LADDERS_PER_HOUR}): the furthest games' fairs lapse"
    said.append(line)


def _held_said(job: dict, t: float, said: list, info: dict, n: int) -> None:
    if info["items"]:
        said.append(f"{n} rows held from {info['items']} ladders, the oldest from {_hhmm(info['oldest'])}")
    else:
        said.append("no fresh fairs held")
    if info["stale"]:
        said.append(f"{info['stale']} ladders past {int((FAIR_LIMIT_S - FAIR_MARGIN_S) // 60)} min, not sent")
    by_why: dict[str, list] = {}
    for k, h in sorted(job.get("holds", {}).items(), key=lambda kv: kv[1]["until"]):
        if h["until"] > t:
            match, _, market, side = k.split("|")
            by_why.setdefault(h["why"], []).append(f"{match} {market} {side}")
    for why, names in by_why.items():
        last = max(h["until"] for h in job["holds"].values() if h["why"] == why and h["until"] > t)
        said.append(f"skipped {len(names)} ({', '.join(names[:4])}"
                    + (f" and {len(names) - 4} more" if len(names) > 4 else "")
                    + f"): {why}; tried again by {_hhmm(last)}")


# --- the job's state (module-wide, kept on disk) ---------------------------------
_JOB: dict = {}


def _job_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("SCRAPER_DATA_DIR", config.HERE / "data")) / JOB_FILE


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


_ROW_STR = ("market", "home", "away", "kickoff", "team", "side")


def _clean_row(r) -> dict | None:
    if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r.get(k) for k in _ROW_STR):
        return None
    if r["market"] not in BY_MARKET or r["side"] not in ("home", "away"):
        return None
    if not (_number(r.get("line")) and _number(r.get("over")) and 1.0 < r["over"] <= MAX_FAIR):
        return None
    return {k: r[k] for k in (*_ROW_STR, "line", "over")}


def _clean_game(g) -> dict | None:
    if not isinstance(g, dict) or not all(isinstance(g.get(k), str) and g.get(k)
                                           for k in ("home", "away", "kickoff", "label")):
        return None
    try:
        _kickoff(g)
    except ValueError:
        return None
    return {k: g[k] for k in ("home", "away", "kickoff", "label")}


def _clean_job(raw) -> dict:
    """The job's state from the file, each part of its own type; anything
    else is left out, as if never written."""
    out = {"items": {}, "holds": {}, "games": []}
    if not isinstance(raw, dict):
        return out
    for k in ("games_at", "pull_failed_at"):
        if _number(raw.get(k)):
            out[k] = float(raw[k])
    for g in raw.get("games") if isinstance(raw.get("games"), list) else []:
        if (c := _clean_game(g)) is not None:
            out["games"].append(c)
    if isinstance(raw.get("holds"), dict):
        out["holds"] = {k: {"until": float(h["until"]), "why": h["why"]} for k, h in raw["holds"].items()
                        if isinstance(k, str) and k.count("|") == 3 and isinstance(h, dict)
                        and _number(h.get("until")) and isinstance(h.get("why"), str)}
    if isinstance(raw.get("items"), dict):
        for k, it in raw["items"].items():
            if not (isinstance(k, str) and isinstance(it, dict) and _number(it.get("fresh_at"))
                    and isinstance(it.get("kickoff"), str) and isinstance(it.get("rows"), list)):
                continue
            try:
                _kickoff(it)
            except ValueError:
                continue
            rows = [c for c in (_clean_row(r) for r in it["rows"]) if c is not None]
            out["items"][k] = {"fresh_at": float(it["fresh_at"]), "kickoff": it["kickoff"], "rows": rows}
    return out


def _job() -> dict:
    """The job's state, read from disk the first time (an unreadable file is an empty one)."""
    if not _JOB.get("_read"):
        try:
            _JOB.update(_clean_job(json.loads(_job_path().read_text())))
        except (OSError, ValueError, RecursionError):
            _JOB.update(_clean_job(None))
        _JOB["_read"] = True
    return _JOB


def _at(job: dict, key: str, t: float) -> float | None:
    """A clock of the job's, or None when absent or after `t` (a clock in the
    future, from a clock change or a bad file, blocks nothing)."""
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


# Per page, by id(page): its pull ("updated", bring_up's), the stats it does
# not list, a ladder under way, its last call, since when its calls fail.
# bb_saves._state's rules (an entry holds its page; a closed page's entry goes).
_STATE: dict[int, dict] = {}


def _other_page(page, t: float) -> bool:
    return any(st["page"] is not page and not st["page"].is_closed() and st.get("last_call") is not None
               and 0 <= t - st["last_call"] < OTHER_PAGE_S for st in _STATE.values())


def _work(page, state: dict, job: dict, now: datetime, t: float, deadline: float, said: list) -> None:
    """At most one item read (the docstring's LOAD)."""
    for k in [k for k, h in job.get("holds", {}).items() if h["until"] <= t]:
        del job["holds"][k]
    unlisted = state.get("unlisted", {})
    work = due(job, now, t, unlisted)
    list_old = _at(job, "games_at", t) is None or t - job["games_at"] >= REREAD_S
    if not work and not list_old:
        nxt = min((it["fresh_at"] + REREAD_S for it in job.get("items", {}).values()
                   if it["fresh_at"] + REREAD_S > t), default=None)
        if nxt is not None:
            said.append(f"next read after {_hhmm(nxt)}")
        if not any(_in_window(g, now) for g in job.get("games", [])):
            raise _rest(now, job.get("games", []))
        return
    pulled = _pull(page, state, job, t, said)
    if pulled is None:
        return
    if pulled or list_old:
        _read_games(page, job, now, t, said)
        if not any(_in_window(g, now) for g in job["games"]):
            raise _rest(now, job["games"])
        work = due(job, now, t, state.get("unlisted", {}))
    began, acts = time.time(), []
    for game, stat, side, key in work:
        if _held_until(job, key) > t or state.get("unlisted", {}).get(stat.market, 0) > t:
            continue                                # held by an item tried before it this call
        if deadline - time.time() < 2 * LINE_NEEDS_S:
            return
        team = _point(page, state, job, game, stat, side, key, t, said, acts)
        if team is not None:
            break
    else:
        return
    rows = _ladder(page, state, game, stat, side, team, key, deadline, acts)
    what = f"{game['home']} v {game['away']}, {team} {stat.market}"
    if rows is None:
        said.append(f"read {what}: carried to the next call")
        return
    job.setdefault("items", {})[key] = {"fresh_at": float(state.get("updated") or t),
                                        "kickoff": game["kickoff"], "rows": rows}
    lines = sum(1 for a in acts if a.startswith("type "))
    said.append(f"read {what}: {len(rows)} lines priced, {lines} typed, in {time.time() - began:.1f} s")


def bb_team_stats(page, capture) -> Rows:
    """At most one team-and-stat ladder read, then every fresh fair held
    handed over; the module's docstring has the rules. Raises
    BuilderNotReady when the page cannot be read as the builder, Rest when
    no Premier League game is in the window."""
    state = _page_state(page, _STATE)
    job = _job()
    t = _clock()
    now = _now()
    deadline = time.time() + CALL_BUDGET_S
    if _other_page(page, t):
        raise BuilderNotReady("another page is already running bb_team_stats (a second job or tab on the "
                              "builder): this one does nothing")
    state["last_call"] = t
    page.set_default_timeout(STEP_TIMEOUT_MS)
    said: list[str] = []
    ok = False
    try:
        _on_builder(page)
        _work(page, state, job, now, t, deadline, said)
        ok = True
    except Rest:
        _STATE.pop(id(page), None)          # the runner closes the page
        raise
    finally:
        if ok:
            state.pop("fail_since", None)
        else:
            state.setdefault("fail_since", t)
        if ok or t - state["fail_since"] < FAIL_RELOAD_S:
            capture.last_activity = time.time()
        _save_job()
    rows, info = held(job, now, t)
    _held_said(job, t, said, info, len(rows))
    _waiting_said(job, now, t, state.get("unlisted", {}), said)
    return Rows(rows, "; ".join(said) or None)
