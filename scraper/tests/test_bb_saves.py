"""The Bookie Bashing bet-builder driver against a fake builder page: the same
control structure (button + select fields, Update Data -> Standard View,
Combine Players/Games, Total Odds), a toy model in place of BB's.
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import importlib

from scraper import behaviour

# The package re-exports the FUNCTION bb_saves, which shadows the module name.
mod = importlib.import_module("scraper.parsers.bb_saves")
parse_game_label = mod.parse_game_label

LONDON = ZoneInfo("Europe/London")
NOW = datetime(2026, 10, 26, 17, 0, tzinfo=LONDON)       # a Sunday, BST over (UTC+0)


def test_game_labels_resolve_to_teams_and_a_utc_kickoff():
    g = parse_game_label("Bradford v Peterborough - 19:45 tomorrow [C] [S]", NOW)
    assert g == {"home": "Bradford", "away": "Peterborough", "kickoff": "2026-10-27T19:45:00Z"}
    g = parse_game_label("Chelsea v Man Utd - 12:30 31st  ", NOW)
    assert g["kickoff"] == "2026-10-31T12:30:00Z"
    g = parse_game_label("Liverpool v Arsenal - 16:30 1st", NOW)
    assert g["kickoff"] == "2026-11-01T16:30:00Z"               # next month's 1st
    g = parse_game_label("Paris St-G v Lyon - 19:30 [C] [S]", NOW)
    assert g["kickoff"] == "2026-10-26T19:30:00Z"               # today


def test_group_rows_are_not_games():
    assert parse_game_label("all (8) - 19:45 tomorrow", NOW) is None
    assert parse_game_label("Wed (5) - 19:30 28th", NOW) is None
    assert parse_game_label("7 Nov (4) - 12:30 7th", NOW) is None


# A field is "button + select", as the builder draws them. Two blocks after
# "Combine Players/Games". Total Odds = a toy model of the chosen line, read as
# the builder reads it (the docstring): the INTEGER part M of what is typed,
# Over = at least M+1 saves, so typing 2.5 or 2 prices "3 or more". One block:
# that team's keeper, Over at 1 + n * slope for "n or more" (SLOPE[team], else a
# slope from the team's name, so no two teams price alike), Under at
# 1 + 1 / (n * slope); "Infinity" past MAXN[team], at an n in NOPRICE[team],
# and at an n in FLAKY[team] for as many times as it says (a line typed and
# left: its "change"); two blocks in "Total Over Players": the sum. The
# Over/Under select starts on UNDER: the job must choose Over. LATE (ms): the
# price of a change lands that long after it and the old one shows until then,
# as a slow builder would (0: at once).
# Knobs, set through page.evaluate before the first call: GAMES and PLAYERS
# (the games listed, labelled relative to the test's `now`), XSAVES_AFTER (the
# Update Data click from which BB xSaves is in the stats list, as on 11 Nov
# 2026 when one data pull brought it and another did not), SLOPE, MAXN,
# NOPRICE, FLAKY and LATE. It records UPDATES (Update Data clicks), VISITED
# (games chosen), SUB_SET (a stat chosen in the stats list), CHOSEN (teams
# chosen in a Player select) and LOOKED ([team, n] for every line typed).
FAKE = """<html><body>
<button id=upd>Update Data</button>
<div id=app style="display:none">
<button>Standard View</button>
<select id=stat><option>BB xG</option><option>BB Player/Team Stats</option></select>
<select id=sub></select>
<div id=blocks></div>
<button id=combine>Combine Players/Games</button>
<div class=field><div class=control><select id=ou><option value=over>Over</option><option value=under selected>Under</option></select></div>
<div class=control><input type=number step=1 id=line></div><div class=control><button>saves</button></div></div>
<span id=modebox></span>
<div class=field><div class=control><button>Total Odds</button></div><div class=control><button id=total>Infinity</button></div></div>
</div>
<script>
var UPDATES = 0, XSAVES_AFTER = 1, VISITED = [], SUB_SET = null, CHOSEN = [], LOOKED = [];
var SLOPE = {}, MAXN = {}, NOPRICE = {}, FLAKY = {}, LATE = 0, FLAKY_NOW = false;
const STATS = ["BB xSOT", "BB xShots", "BB xAssists", "BB xTackles", "BB xFouls", "BB xFouls Won",
               "BB xOffsides", "BB xThrow Ins", "BB xPenalties Awarded", "BB xPenalties Scored",
               "BB Player xCards", "BB xScoreOrAssist"];
var GAMES = {"English Football League Cup (8/8)": ["all (2) - 19:45 tomorrow", "Bradford v Peterborough - 19:45 tomorrow [C] [S]", "Fleetwood Town v Arsenal - 20:00 tomorrow"],
               "English Premier League (21/21)": ["all (2) - 20:00 27th", "Everton v Leeds - 20:00 27th", "Chelsea v Man Utd - 12:30 31st"]};
var PLAYERS = {"Bradford v Peterborough - 19:45 tomorrow [C] [S]": ["Bradford", "Peterborough"],
                 "Fleetwood Town v Arsenal - 20:00 tomorrow": ["Arsenal", "Fleetwood Town"],
                 "Everton v Leeds - 20:00 27th": [],
                 "Chelsea v Man Utd - 12:30 31st": ["Chelsea", "Man Utd"]};
function block(i) {
  const d = document.createElement('div'); d.className = 'block';
  d.innerHTML = `<div class=field><div class=control><button>Competition</button></div><div class=control><select class=comp><option>Select Competition</option>${Object.keys(GAMES).map(c => '<option>' + c + '</option>').join('')}</select></div></div>
  <div class=field><div class=control><button><span>Game(s)</span></button></div><div class=control><select class=game></select></div></div>
  <div class=field><div class=control><button>Player</button></div><div class=control><select class=player></select></div></div>`;
  const comp = d.querySelector('.comp'), game = d.querySelector('.game'), player = d.querySelector('.player');
  comp.onchange = () => { game.innerHTML = (GAMES[comp.value] || []).map(g => '<option>' + g + '</option>').join(''); game.onchange(); };
  game.onchange = () => { if (game.value) VISITED.push(game.value); player.innerHTML = (PLAYERS[game.value] || []).map(p => '<option>' + p + '</option>').join(''); recalc(); };
  player.onchange = () => { CHOSEN.push(player.value); recalc(); };
  document.getElementById('blocks').appendChild(d);
}
function slope(p) {
  return p in SLOPE ? SLOPE[p] : 0.2 + ([...p].reduce((a, c) => a + c.charCodeAt(0), 0) % 17) / 40;
}
function priceOf(p, n) {
  if (n > (p in MAXN ? MAXN[p] : 99) || (NOPRICE[p] || []).includes(n) || FLAKY_NOW) return Infinity;
  return document.getElementById('ou').value === 'over' ? n * slope(p) : 1 / (n * slope(p));
}
function show(text) {
  const box = document.getElementById('total');
  if (LATE) setTimeout(() => { box.textContent = text; }, LATE); else box.textContent = text;
}
function lineN() { return Math.floor(parseFloat(document.getElementById('line').value)) + 1; }
function recalc() {
  const blocks = [...document.querySelectorAll('.block')];
  const players = blocks.map(b => b.querySelector('.player').value).filter(Boolean);
  const line = parseFloat(document.getElementById('line').value);
  const modeSel = document.getElementById('mode');
  const mode = modeSel ? modeSel.value : 'Each Player';
  const ok = players.length === blocks.length && players.length > 0 && !isNaN(line);
  const n = lineN();                              // Over = more than the integer part
  const counted = mode === 'Total Over Players' ? players : players.slice(0, 1);
  const price = 1 + counted.map(p => priceOf(p, n)).reduce((a, b) => a + b, 0);
  show(ok && isFinite(price) ? price.toFixed(2) : 'Infinity');
}
document.getElementById('upd').onclick = () => {
  UPDATES += 1;
  setTimeout(() => {
    const stats = STATS.slice();
    if (UPDATES >= XSAVES_AFTER) stats.splice(stats.indexOf("BB xScoreOrAssist"), 0, "BB xSaves");
    document.getElementById('sub').innerHTML = stats.map(x => '<option>' + x + '</option>').join('');
    document.getElementById('app').style.display = '';
    if (!document.querySelector('.block')) block(0);
  }, 300);
};
document.getElementById('sub').onchange = () => { SUB_SET = document.getElementById('sub').value; };
// As the real builder: a second block, and the mode control, only once the
// first block has a team chosen.
document.getElementById('combine').onclick = () => {
  if (!document.querySelector('.block .player').value || document.querySelectorAll('.block').length > 1) return;
  block(1);
  document.getElementById('modebox').innerHTML = '<select id=mode><option>Each Player</option><option>Total Over Players</option></select>';
  document.getElementById('mode').onchange = recalc;
};
document.getElementById('line').oninput = () => { FLAKY_NOW = false; recalc(); };
document.getElementById('line').onchange = () => {
  const p = document.querySelector('.block .player').value, n = lineN();
  LOOKED.push([p, n]);
  const f = FLAKY[p] || {};
  FLAKY_NOW = f[n] > 0;
  if (FLAKY_NOW) f[n] -= 1;
  recalc();
};
document.getElementById('ou').onchange = recalc;
</script></body></html>"""


class _Capture:
    last_activity = 0.0


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    """The parser's clock is NOW (labels like "19:45 tomorrow" resolve from it);
    no page's state is left over from another test."""
    monkeypatch.setattr(mod, "_now", lambda: NOW)
    mod._STATE.clear()
    mod._XSAVES.update(pulls=0, last=0.0)
    yield
    mod._STATE.clear()
    mod._XSAVES.update(pulls=0, last=0.0)


@pytest.fixture
def page():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        kw = {"headless": True}
        if os.environ.get("SCRAPER_CHROME_PATH"):
            kw["executable_path"] = os.environ["SCRAPER_CHROME_PATH"]
        browser = p.chromium.launch(**kw)
        pg = browser.new_page()
        pg.set_content(FAKE)
        yield pg
        browser.close()


def _knobs(page, **knobs):
    """SLOPE, MAXN, NOPRICE, FLAKY, LATE (lower-case keywords) on the fake."""
    for name, value in knobs.items():
        page.evaluate(f"v => {{ {name.upper()} = v; }}", value)


def _looked(page, team: str) -> list[int]:
    """The n of every ladder line typed for `team` (the 1 of a move-off left out)."""
    return [n for t, n in page.evaluate("LOOKED") if t == team and n != 1]


def test_drives_the_builder_and_reads_each_keepers_fairs(page, monkeypatch):
    """One block, Player = one team, Over: that keeper's "N or more saves",
    typed as N - 0.5 (the builder reads the integer part, Over = at least N).
    No "Combine Players/Games", no match total."""
    monkeypatch.setattr(mod, "COMPETITIONS", ("English Football League Cup", "English Premier League"))
    monkeypatch.setattr(mod, "AT_LEAST", (3, 4))
    _knobs(page, slope={"Bradford": 0.3, "Peterborough": 0.5, "Arsenal": 0.2, "Fleetwood Town": 0.7})
    cap = _Capture()
    rows = mod.bb_saves(page, cap)
    assert cap.last_activity > 0
    by = {(r["team"], r["line"]): r for r in rows}
    assert by[("Bradford", 2.5)] == {"home": "Bradford", "away": "Peterborough",
                                     "kickoff": "2026-10-27T19:45:00Z", "team": "Bradford",
                                     "side": "home", "line": 2.5, "over": 1.9}
    assert by[("Bradford", 3.5)]["over"] == pytest.approx(2.2)            # 4 or more
    assert by[("Peterborough", 2.5)]["side"] == "away"
    assert by[("Peterborough", 2.5)]["over"] == pytest.approx(2.5)
    assert by[("Peterborough", 3.5)]["over"] == pytest.approx(3.0)
    # The builder lists Arsenal first for Fleetwood Town v Arsenal: the side
    # comes from the team's name, never from its place in the list.
    assert by[("Arsenal", 2.5)]["side"] == "away" and by[("Arsenal", 2.5)]["home"] == "Fleetwood Town"
    assert by[("Arsenal", 2.5)]["over"] == pytest.approx(1.6)
    assert by[("Fleetwood Town", 3.5)]["side"] == "home"
    assert by[("Fleetwood Town", 3.5)]["over"] == pytest.approx(3.8)
    assert all(r["kickoff"].endswith("Z") for r in rows)
    assert page.evaluate("document.querySelectorAll('.block').length") == 1   # never combined
    # Everton v Leeds has no saves model (empty Player list): no rows, no error.
    assert not any(r["home"] == "Everton" for r in rows)
    # Chelsea v Man Utd (31 Oct) is more than 48 hours off: never chosen.
    assert not any(r["home"] == "Chelsea" for r in rows)
    assert not [g for g in page.evaluate("VISITED") if g.startswith("Chelsea")]
    assert len(rows) == 8                                 # 2 games x 2 keepers x 2 lines
    # The pass is complete; the next call starts a new one without re-updating.
    assert mod._STATE[id(page)]["queue"] == []
    rows2 = mod.bb_saves(page, cap)
    assert sorted(rows2, key=str) == sorted(rows, key=str)


def test_the_ladder_is_what_paddy_sells():
    """GOALKEEPER_TO_MAKE_3..10_OR_MORE_SAVES on Paddy's page (26 Nov 2026)."""
    assert tuple(mod.AT_LEAST) == tuple(range(3, 11))


_TWO_SOON = {"English Premier League (2/2)": ["all (2) - 19:45 tomorrow", "Bradford v Hull - 19:45 tomorrow",
                                              "Leeds v Wolves - 20:00 tomorrow"]}
_TWO_SOON_PLAYERS = {"Bradford v Hull - 19:45 tomorrow": ["Bradford", "Hull"],
                     "Leeds v Wolves - 20:00 tomorrow": ["Leeds", "Wolves"]}
_SLOPES = {"Bradford": 0.3, "Hull": 0.5, "Leeds": 0.7, "Wolves": 0.9}


@pytest.mark.parametrize("ladder", [(3,), (3, 4)])
def test_a_price_that_lands_late_is_never_read_off_the_last_keeper(page, monkeypatch, tmp_path, ladder):
    """The builder shows the old price until the new one lands (600 ms here).
    Each row is its own keeper's, after a keeper switch, a game switch, and
    when the box already holds the line to type (a one-line ladder). Read
    every 50 ms (bb.settle_s), so a price that shows for a moment between
    two changes - the new keeper at the old line - is seen, as it can be."""
    _only_epl(monkeypatch)
    monkeypatch.setattr(mod, "AT_LEAST", ladder)
    _games(page, _TWO_SOON, _TWO_SOON_PLAYERS)
    _knobs(page, slope=_SLOPES, late=600)
    behaviour.set_(tmp_path, "bb.settle_s", 0.05)
    behaviour.load(tmp_path)
    try:
        rows = mod.bb_saves(page, _Capture())
    finally:
        behaviour.load(tmp_path / "none")
    got = {(r["team"], r["line"]): r["over"] for r in rows}
    assert got == {(team, n - 0.5): pytest.approx(1 + n * s) for team, s in _SLOPES.items() for n in ladder}


def test_one_unpriced_n_is_skipped_and_the_ladder_goes_on(page, monkeypatch):
    _only_epl(monkeypatch)
    monkeypatch.setattr(mod, "AT_LEAST", (3, 4, 5, 6))
    _games(page, _SOON, _SOON_PLAYERS)
    _knobs(page, noprice={"Bradford": [4]})
    rows = mod.bb_saves(page, _Capture())
    assert sorted(r["line"] for r in rows if r["team"] == "Bradford") == [2.5, 4.5, 5.5]
    assert _looked(page, "Bradford") == [3, 4, 4, 5, 6]          # 4 typed twice, then on


def test_an_infinity_that_clears_on_a_second_typing_is_read(page, monkeypatch):
    _only_epl(monkeypatch)
    monkeypatch.setattr(mod, "AT_LEAST", (3, 4, 5))
    _games(page, _SOON, _SOON_PLAYERS)
    _knobs(page, slope={"Bradford": 0.3}, flaky={"Bradford": {"4": 1}})
    rows = mod.bb_saves(page, _Capture())
    assert {r["line"]: r["over"] for r in rows if r["team"] == "Bradford"} == {
        2.5: pytest.approx(1.9), 3.5: pytest.approx(2.2), 4.5: pytest.approx(2.5)}


def test_no_price_from_some_n_up_ends_that_keepers_ladder_after_two(page, monkeypatch):
    _only_epl(monkeypatch)
    monkeypatch.setattr(mod, "AT_LEAST", (3, 4, 5, 6, 7, 8))
    _games(page, _SOON, _SOON_PLAYERS)
    _knobs(page, maxn={"Bradford": 4})                    # 5 or more: "Infinity"
    rows = mod.bb_saves(page, _Capture())
    assert sorted(r["line"] for r in rows if r["team"] == "Bradford") == [2.5, 3.5]
    assert _looked(page, "Bradford") == [3, 4, 5, 5, 6, 6]       # each tried twice; 7 and 8 never
    assert len([r for r in rows if r["team"] == "Hull"]) == 6


def test_a_fair_past_what_render_takes_is_no_row(page, monkeypatch):
    """Render's FairSavesIn takes a fair up to MAX_FAIR; a longer one would
    fail the whole post, so it is not sent."""
    _only_epl(monkeypatch)
    monkeypatch.setattr(mod, "AT_LEAST", (3, 4, 5, 6))
    _games(page, _SOON, _SOON_PLAYERS)
    _knobs(page, slope={"Bradford": 300})                 # 901, then 1201, 1501
    rows = mod.bb_saves(page, _Capture())
    assert [(r["line"], r["over"]) for r in rows if r["team"] == "Bradford"] == [(2.5, 901.0)]
    assert len([r for r in rows if r["team"] == "Hull"]) == 4


def test_a_team_named_more_fully_in_the_player_list_still_gets_its_side(page, monkeypatch):
    _only_epl(monkeypatch)
    game = "Bradford v Hull - 19:45 tomorrow"
    _games(page, _SOON, {game: ["Hull City", "Bradford"]})
    rows = mod.bb_saves(page, _Capture())
    assert sorted((r["team"], r["side"]) for r in rows) == [("Bradford", "home"), ("Hull City", "away")]


def test_a_player_list_that_names_neither_team_is_not_guessed(page, monkeypatch):
    _only_epl(monkeypatch)
    game = "Bradford v Hull - 19:45 tomorrow"
    _games(page, _SOON, {game: ["Leeds", "Wolves"]})
    assert mod.bb_saves(page, _Capture()) == []
    assert page.evaluate("CHOSEN") == []


# --- whose keeper is whose (_sides) ---------------------------------------------
def _g(home, away):
    return {"home": home, "away": away, "kickoff": "2026-10-27T19:45:00Z"}


def test_sides_manchester_city_v_manchester_united():
    game = _g("Manchester City", "Manchester United")
    assert mod._sides(["Manchester United", "Manchester City"], game) == {
        "Manchester United": "away", "Manchester City": "home"}


def test_sides_real_madrid_v_real_sociedad():
    game = _g("Real Madrid", "Real Sociedad")
    assert mod._sides(["Real Sociedad", "Real Madrid"], game) == {
        "Real Sociedad": "away", "Real Madrid": "home"}


def test_sides_a_name_inside_the_other_teams_name():
    """"Inter" is inside "Inter Miami": the exact name wins over containment."""
    assert mod._sides(["Inter Miami", "Inter"], _g("Inter", "Inter Miami")) == {
        "Inter Miami": "away", "Inter": "home"}
    assert mod._sides(["Hull City", "Bradford"], _g("Bradford", "Hull")) == {
        "Hull City": "away", "Bradford": "home"}


def test_sides_a_stale_list_from_the_game_before_is_not_used():
    """Leeds v Hull, then Hull v Wolves with the Player list not yet redrawn:
    "Hull" fits, and the complement would make "Leeds" Wolves' keeper."""
    before = (_g("Leeds", "Hull"), ["Leeds", "Hull"])
    assert mod._sides(["Leeds", "Hull"], _g("Hull", "Wolves"), before) == {}
    # The same two teams again (a replay): the same list is this game's.
    assert mod._sides(["Leeds", "Hull"], _g("Hull", "Leeds"), before) == {"Leeds": "away", "Hull": "home"}
    # A new list is this game's, and the complement applies.
    assert mod._sides(["Hull City", "Wolverhampton"], _g("Hull", "Wolves"), before) == {
        "Hull City": "home", "Wolverhampton": "away"}


def test_a_stale_player_list_gives_no_rows_for_that_game(page, monkeypatch):
    """Hull v Wolves after Leeds v Hull, its Player list still Leeds v Hull's:
    no rows for it this pass, rather than Leeds' keeper as Wolves'."""
    _only_epl(monkeypatch)
    games = ["all (2) - 19:45 tomorrow", "Leeds v Hull - 19:45 tomorrow", "Hull v Wolves - 20:00 tomorrow"]
    _games(page, {"English Premier League (2/2)": games},
           {games[1]: ["Leeds", "Hull"], games[2]: ["Leeds", "Hull"]})
    rows = mod.bb_saves(page, _Capture())
    assert {(r["home"], r["team"]) for r in rows} == {("Leeds", "Leeds"), ("Leeds", "Hull")}


def test_a_builder_that_never_renders_raises(page, monkeypatch):
    page.evaluate("document.getElementById('upd').onclick = null")
    monkeypatch.setattr(mod, "READY_TIMEOUT_MS", 800)
    mod._STATE.pop(id(page), None)
    with pytest.raises(Exception):
        mod.bb_saves(page, _Capture())


# --- the 48-hour rule and a missing BB xSaves (11 Nov 2026) -------------------
def _games(page, games: dict, players: dict | None = None, xsaves_after: int = 1):
    page.evaluate("([g, p, x]) => { GAMES = g; PLAYERS = p; XSAVES_AFTER = x; }",
                  [games, players or {}, xsaves_after])


def _teams(label: str) -> list[str]:
    """The Player list for a game label: its two teams, as the builder lists them."""
    return label.split(" - ")[0].split(" v ")


def _only_epl(monkeypatch):
    monkeypatch.setattr(mod, "COMPETITIONS", ("English Premier League",))
    monkeypatch.setattr(mod, "AT_LEAST", (3,))


def test_only_games_kicking_off_within_48_hours_are_read(page, monkeypatch):
    _only_epl(monkeypatch)
    games = ["all (4) - 16:00",
             "Spurs v Wolves - 16:00",                  # kicked off an hour ago
             "Paris v Lyon - 19:30",                    # today, 2.5 h
             "Leeds v Hull - 16:30 28th",               # 47.5 h
             "Bath v Wells - 17:30 28th"]               # 48.5 h
    _games(page, {"English Premier League (4/4)": games},
           {g: _teams(g) for g in games if " v " in g})
    rows = mod.bb_saves(page, _Capture())
    assert sorted({r["home"] for r in rows}) == ["Leeds", "Paris"]
    visited = set(page.evaluate("VISITED"))
    assert not any(g.startswith(("Spurs", "Bath")) for g in visited)


@pytest.mark.parametrize("within_h, read", [(0, ["Bath", "Leeds", "Paris"]),     # no limit
                                             (24, ["Paris"])])
def test_the_window_is_the_games_setting(page, monkeypatch, tmp_path, within_h, read):
    """`games.within_h` (behaviour.py), the one window every job that reads
    games follows; 0 is no limit."""
    _only_epl(monkeypatch)
    games = ["all (4) - 16:00", "Spurs v Wolves - 16:00", "Paris v Lyon - 19:30",
             "Leeds v Hull - 16:30 28th", "Bath v Wells - 17:30 28th"]
    _games(page, {"English Premier League (4/4)": games}, {g: _teams(g) for g in games if " v " in g})
    behaviour.set_(tmp_path, "games.within_h", within_h)
    behaviour.load(tmp_path)
    try:
        rows = mod.bb_saves(page, _Capture())
    finally:
        behaviour.load(tmp_path / "none")
    assert sorted({r["home"] for r in rows}) == read


def test_no_game_within_48_hours_rests_until_48_hours_before_the_next(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, {"English Premier League (1/1)": ["all (1) - 12:30 29th", "Chelsea v Man Utd - 12:30 29th"]},
           {"Chelsea v Man Utd - 12:30 29th": ["Chelsea", "Man Utd"]}, xsaves_after=99)
    with pytest.raises(mod.Rest) as e:
        mod.bb_saves(page, _Capture())
    kickoff = datetime(2026, 10, 29, 12, 30, tzinfo=LONDON).timestamp()
    assert e.value.until == kickoff - 48 * 3600
    assert e.value.why == "no games within 48 hours - next is Chelsea v Man Utd, Thu 29 Oct 12:30"
    assert page.evaluate("SUB_SET") is None              # BB xSaves never asked for
    assert [g for g in page.evaluate("VISITED") if " v " in g] == []   # no game chosen
    assert id(page) not in mod._STATE                     # the page is closed next


def test_a_next_game_more_than_three_days_off_rests_a_day(page, monkeypatch):
    now = datetime(2026, 11, 11, 17, 57, tzinfo=LONDON)
    monkeypatch.setattr(mod, "_now", lambda: now)
    _only_epl(monkeypatch)
    _games(page, {"English Premier League (10/10)": ["all (10) - 12:30 21st", "21 Nov (7) - 12:30 21st",
                                                     "Man City v Fulham - 12:30 21st",
                                                     "Arsenal v Spurs - 17:30 21st"]}, xsaves_after=99)
    with pytest.raises(mod.Rest) as e:
        mod.bb_saves(page, _Capture())
    assert e.value.until == now.timestamp() + 24 * 3600
    assert e.value.why == "no games within 48 hours - next is Man City v Fulham, Sat 21 Nov 12:30"


def test_nothing_listed_rests_a_day(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, {"English Premier League (0/0)": []})
    with pytest.raises(mod.Rest) as e:
        mod.bb_saves(page, _Capture())
    assert e.value.until == NOW.timestamp() + 24 * 3600
    assert e.value.why == "no games listed under the configured competitions"


_SOON = {"English Premier League (1/1)": ["all (1) - 19:45 tomorrow", "Bradford v Hull - 19:45 tomorrow"]}
_SOON_PLAYERS = {"Bradford v Hull - 19:45 tomorrow": ["Bradford", "Hull"]}


def test_a_missing_xsaves_says_what_is_listed_and_pulls_the_data_again(page, monkeypatch):
    import time
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS, xsaves_after=99)
    t0 = time.time()
    with pytest.raises(mod.BuilderNotReady) as e:
        mod.bb_saves(page, _Capture())
    assert time.time() - t0 < 5                           # no 8 s wait on a locator
    assert str(e.value) == (
        "BB xSaves is not listed under BB Player/Team Stats (listed: BB xSOT, BB xShots, "
        "BB xAssists, BB xTackles, BB xFouls, BB xFouls Won, BB xOffsides, BB xThrow Ins, "
        "BB xPenalties Awarded, BB xPenalties Scored, BB Player xCards, BB xScoreOrAssist)"
        " - updating the data again")
    assert page.evaluate("UPDATES") == 1
    with pytest.raises(mod.BuilderNotReady):
        mod.bb_saves(page, _Capture())
    assert page.evaluate("UPDATES") == 2                  # the next call clicked Update Data


def test_xsaves_that_comes_with_the_second_pull_is_read(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS, xsaves_after=2)
    with pytest.raises(mod.BuilderNotReady):
        mod.bb_saves(page, _Capture())
    rows = mod.bb_saves(page, _Capture())
    assert [(r["team"], r["side"], r["line"]) for r in rows] == [("Bradford", "home", 2.5),
                                                                 ("Hull", "away", 2.5)]
    assert page.evaluate("SUB_SET") == "BB xSaves"
    assert mod._XSAVES["pulls"] == 0                      # found: the count starts again


def test_after_three_extra_pulls_it_waits_for_the_next_data_update(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS, xsaves_after=99)
    said = []
    for _ in range(6):
        with pytest.raises(mod.BuilderNotReady) as e:
            mod.bb_saves(page, _Capture())
        said.append(str(e.value).rsplit(" - ", 1)[1])
    assert said == ["updating the data again"] * 3 + ["waiting for the next data update"] * 3
    assert page.evaluate("UPDATES") == 1 + behaviour.get("bb.xsaves_retries")


def _fresh_page(page):
    """Another page in the same browser with the fake builder, as the runner's
    timed reload gives the job."""
    other = page.context.browser.new_page()
    other.set_content(FAKE)
    return other


def test_the_extra_pull_count_survives_a_new_page(page, monkeypatch):
    """The runner gives the job a new page on every timed reload; the extra
    pulls spent on the old one still count (11 Nov 2026 review)."""
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS, xsaves_after=99)
    for _ in range(behaviour.get("bb.xsaves_retries")):
        with pytest.raises(mod.BuilderNotReady) as e:
            mod.bb_saves(page, _Capture())
        assert str(e.value).endswith("updating the data again")
    page.close()
    fresh = _fresh_page(page)
    _games(fresh, _SOON, _SOON_PLAYERS, xsaves_after=99)
    for _ in range(2):
        with pytest.raises(mod.BuilderNotReady) as e:
            mod.bb_saves(fresh, _Capture())
        assert str(e.value).endswith("waiting for the next data update")
    assert fresh.evaluate("UPDATES") == 1                 # its own first pull, no fourth extra


def test_extra_pulls_are_allowed_again_once_an_update_interval_has_passed(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS, xsaves_after=99)
    for _ in range(behaviour.get("bb.xsaves_retries") + 1):
        with pytest.raises(mod.BuilderNotReady):
            mod.bb_saves(page, _Capture())
    mod._XSAVES["last"] -= behaviour.get("bb.update_every_s")           # the last extra pull, 30 min ago
    with pytest.raises(mod.BuilderNotReady) as e:
        mod.bb_saves(page, _Capture())
    assert str(e.value).endswith("updating the data again")


def test_a_closed_pages_state_is_dropped(page, monkeypatch):
    _only_epl(monkeypatch)
    _games(page, _SOON, _SOON_PLAYERS)
    other = _fresh_page(page)
    _games(other, _SOON, _SOON_PLAYERS)
    mod.bb_saves(other, _Capture())
    assert id(other) in mod._STATE
    other.close()
    mod.bb_saves(page, _Capture())
    assert id(other) not in mod._STATE                    # a later page cannot inherit it


# --- the 48-hour window is absolute time (11 Nov 2026 review) -----------------
CLOCKS_GO_FORWARD = datetime(2026, 3, 28, 12, 0, tzinfo=LONDON)   # Sat; BST from 01:00 Sun 29 Mar


def test_across_a_clock_change_a_game_47_and_a_half_hours_ahead_is_read(page, monkeypatch):
    monkeypatch.setattr(mod, "_now", lambda: CLOCKS_GO_FORWARD)
    _only_epl(monkeypatch)
    games = ["all (1) - 12:30 30th", "Leeds v Hull - 12:30 30th"]    # 11:30 UTC Mon: 47.5 h
    _games(page, {"English Premier League (1/1)": games}, {games[1]: ["Leeds", "Hull"]})
    rows = mod.bb_saves(page, _Capture())
    assert sorted(r["team"] for r in rows) == ["Hull", "Leeds"]


def test_across_a_clock_change_a_game_48_and_a_half_hours_ahead_rests_half_an_hour(page, monkeypatch):
    monkeypatch.setattr(mod, "_now", lambda: CLOCKS_GO_FORWARD)
    _only_epl(monkeypatch)
    games = ["all (1) - 13:30 30th", "Bath v Wells - 13:30 30th"]    # 12:30 UTC Mon: 48.5 h
    _games(page, {"English Premier League (1/1)": games}, {games[1]: ["Bath", "Wells"]})
    with pytest.raises(mod.Rest) as e:
        mod.bb_saves(page, _Capture())
    assert e.value.until == CLOCKS_GO_FORWARD.timestamp() + 30 * 60
    assert e.value.why == "no games within 48 hours - next is Bath v Wells, Mon 30 Mar 13:30"


def test_a_game_at_now_is_out_and_one_exactly_48_hours_ahead_is_in(page, monkeypatch):
    _only_epl(monkeypatch)
    games = ["all (2) - 17:00",
             "Spurs v Wolves - 17:00",                  # kicks off now
             "Leeds v Hull - 17:00 28th"]               # exactly now + 48 h
    _games(page, {"English Premier League (2/2)": games}, {g: _teams(g) for g in games[1:]})
    rows = mod.bb_saves(page, _Capture())
    assert sorted(r["team"] for r in rows) == ["Hull", "Leeds"]
    assert not [g for g in page.evaluate("VISITED") if g.startswith("Spurs")]


def test_an_ordinal_that_rolls_into_next_month_is_within_the_window(page, monkeypatch):
    now = datetime(2026, 11, 30, 12, 0, tzinfo=LONDON)
    monkeypatch.setattr(mod, "_now", lambda: now)
    _only_epl(monkeypatch)
    games = ["all (1) - 12:30 1st", "Leeds v Hull - 12:30 1st"]      # 1 Dec: 24.5 h
    _games(page, {"English Premier League (1/1)": games}, {games[1]: ["Leeds", "Hull"]})
    rows = mod.bb_saves(page, _Capture())
    assert {(r["home"], r["kickoff"]) for r in rows} == {("Leeds", "2026-12-01T12:30:00Z")}
