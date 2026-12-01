"""The Betbuilder Coupon reader (parsers/bb_saves_coupon.py).

The table is read from real saved pages (fixtures/bb_saves_coupon/, cut from
the `bb-coupon-look` job's dumps of 1 Dec 2026; each file's first line says
which) with no browser. The clicking is driven in the suite's real Chrome
against FAKE, a small local page shaped like the real one: the same fields
(static button + select), the same buttons and the same table, a toy model
for the fairs.
"""
import ast
import importlib
import inspect
import os
import pathlib
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from scraper import behaviour
from scraper.parsers import PARSERS
from scraper.rest import Rest

# The package re-exports the FUNCTION, which shadows the module name.
mod = importlib.import_module("scraper.parsers.bb_saves_coupon")
saves = importlib.import_module("scraper.parsers.bb_saves")

FIX = pathlib.Path(__file__).parent / "fixtures" / "bb_saves_coupon"
LONDON = ZoneInfo("Europe/London")
AT_2118 = datetime(2026, 12, 1, 21, 18, tzinfo=LONDON)    # keeper_saves.html was saved then (a Tuesday)
AT_1658 = datetime(2026, 12, 1, 16, 58, tzinfo=LONDON)    # two_presets.html


def _html(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def _by(rows):
    return {(r["home"], r["side"], r["line"]): r for r in rows}


@pytest.fixture(autouse=True)
def _defaults(tmp_path_factory):
    """Every test on the default settings; no page's state left over."""
    behaviour.load(tmp_path_factory.mktemp("no-overrides"))
    mod._STATE.clear()
    yield
    mod._STATE.clear()
    behaviour.load(tmp_path_factory.mktemp("no-overrides"))


def test_it_is_a_parser():
    assert PARSERS["bb_saves_coupon"] is mod.bb_saves_coupon
    assert PARSERS["bb_saves"] is saves.bb_saves            # the fallback stays


# --- the table, from the real page ---------------------------------------------
def test_the_real_table_gives_each_keepers_line_in_bb_saves_shape():
    rows = mod.read(_html("keeper_saves.html"), AT_2118, 72)
    by = _by(rows)
    # The first row of the page: "Hull v Nottm Forest | Home 3 Saves Away | 19:30 tomorrow | 2.20".
    assert by[("Hull", "away", 2.5)] == {"home": "Hull", "away": "Nottm Forest",
                                        "kickoff": "2026-12-02T19:30:00Z", "team": "Nottm Forest",
                                        "side": "away", "line": 2.5, "over": 2.2}
    assert list(by[("Hull", "away", 2.5)]) == ["home", "away", "kickoff", "team", "side", "line", "over"]
    assert by[("Hull", "home", 2.5)]["over"] == 1.64 and by[("Hull", "home", 2.5)]["team"] == "Hull"
    assert by[("Hull", "away", 3.5)]["over"] == 4.14            # Home 4 Saves Away
    assert by[("Hull", "home", 3.5)]["over"] == 2.6
    assert by[("Hull", "away", 6.5)]["over"] == 71.04           # Home 7 Saves Away
    assert by[("Hull", "home", 9.5)]["over"] == 644.84          # Home 10 Saves Home
    # The same fairs bb_saves read off the builder that minute (the docstring).
    assert by[("Chelsea", "home", 2.5)]["over"] == 2.14
    assert by[("Chelsea", "away", 2.5)]["over"] == 1.27
    assert by[("Chelsea", "home", 3.5)]["over"] == 3.96
    assert by[("Chelsea", "away", 3.5)]["over"] == 1.67
    assert by[("Chelsea", "away", 2.5)]["team"] == "Crystal Palace"
    # 20:15 tomorrow, and a bare weekday: "20:00 Thu" on Tuesday 1 Dec is Thursday 3 Dec.
    assert by[("Brentford", "home", 2.5)]["kickoff"] == "2026-12-02T20:15:00Z"
    assert by[("Tottenham", "away", 2.5)]["kickoff"] == "2026-12-03T20:00:00Z"
    assert all(r["kickoff"].endswith("Z") for r in rows)
    # 9 games x 8 N x 2 keepers, less the 11 fairs past 1000 (5293.17, 3650.68, ...).
    assert len(rows) == 144 - 11
    assert {r["line"] for r in rows} == {n - 0.5 for n in range(3, 11)}
    assert "11 of 144 table rows skipped: 11 with a fair that is not a number above 1" in rows.said


def test_a_fair_past_render_s_limit_is_no_row():
    rows = mod.read(_html("keeper_saves.html"), AT_2118, 72)
    assert ("Man City", "home", 9.5) not in _by(rows)            # 5293.17 on the page
    assert all(1 < r["over"] <= saves.MAX_FAIR for r in rows)


def test_match_rows_and_other_presets_are_left_out():
    rows = mod.read(_html("two_presets.html"), AT_1658, 72)
    by = _by(rows)
    # Checked against the builder by hand on 1 Dec 2026: Coventry's keeper 1.77, Ipswich's 1.72.
    assert by[("Coventry", "home", 2.5)]["over"] == 1.77
    assert by[("Coventry", "away", 2.5)]["over"] == 1.72
    assert by[("Coventry", "home", 2.5)]["kickoff"] == "2026-12-01T20:00:00Z"     # "20:00": that day
    assert {r["line"] for r in rows} == {2.5}
    assert len(rows) == 20                                      # 10 games x 2 keepers, Home 3 Saves only
    # "Away 3 Saves ..." is not one of the presets read; "... match" is the match's own row.
    assert "21 with a Bet that is not Home <N> Saves Home/Away (first Bet: 'Away 3 Saves Away')" in rows.said
    assert "the coupon lacks Home 4 Saves" in rows.said


def test_no_games_is_said():
    rows = mod.read(_html("no_games.html"), AT_2118, 72)
    assert rows == [] and rows.said == "no games on the coupon"
    f = mod.facts(_html("no_games.html"))
    assert f["tool"] and f["games"] is None and f["table"] is None
    assert f["presets"] == list(mod.PRESETS)


def test_the_page_facts():
    f = mod.facts(_html("keeper_saves.html"))
    assert (f["games"], f["hidden"], len(f["table"])) == (19, 10, 144)
    assert f["presets"] == [f"Home {n} Saves" for n in range(3, 11)] and not f["password"]


def _table(*rows) -> str:
    """A page with the tool and a table of (event, bet, kickoff, fair) rows."""
    body = "".join(f"<tr><td><button>x</button></td><td>{e}</td><td>{b}</td><td>{k}</td><td><input></td>"
                   f"<td>{f}</td><td>—</td><td><select></select></td><td><select></select></td>"
                   f"<td><button>Send to tracker</button></td></tr>" for e, b, k, f in rows)
    head = "".join(f"<th>{h}</th>" for h in mod.HEADER)
    panel = "".join(f'<button class="button is-static is-fullwidth is-small">{p}</button>' for p in mod.PRESETS)
    return (f'<div class="dashboard"><h1 class="title">Betbuilder Coupon</h1><div class="panel">{panel}</div>'
            f'<button class="button is-static">{len(rows)} Games</button>'
            f'<button class="button is-static">0 games hidden (no odds)</button>'
            f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


@pytest.mark.parametrize("fair", ["1", "1.00", "0.5", "abc", "", "—", "Infinity", "NaN", "1000.01", "1,234.56"])
def test_a_fair_that_is_not_a_price_is_skipped(fair):
    rows = mod.read(_table(("A v B", "Home 3 Saves Home", "19:30 tomorrow", fair),
                           ("A v B", "Home 3 Saves Away", "19:30 tomorrow", "2.50")), AT_2118, 72)
    assert [(r["side"], r["over"]) for r in rows] == [("away", 2.5)]
    assert "1 with a fair that is not a number above 1 and at most 1000" in rows.said


def test_a_fair_of_exactly_the_limit_is_kept():
    rows = mod.read(_table(("A v B", "Home 3 Saves Home", "19:30 tomorrow", "1000.00")), AT_2118, 72)
    assert rows[0]["over"] == 1000.0


@pytest.mark.parametrize("bet", ["Home 3 Saves match", "Away 3 Saves Home", "Home 2 Saves Home",
                                 "Home 11 Saves Away", "Home 3 Saves", "Home 3 Corners Home", "home 3 saves home"])
def test_bets_not_read(bet):
    rows = mod.read(_table(("A v B", bet, "19:30 tomorrow", "2.00")), AT_2118, 72)
    assert rows == []


def test_an_unreadable_event_or_kickoff_is_skipped():
    rows = mod.read(_table(("A vs B", "Home 3 Saves Home", "19:30 tomorrow", "2.00"),
                           ("A v B v C", "Home 3 Saves Home", "19:30 tomorrow", "2.00"),
                           ("A v B", "Home 3 Saves Home", "soon", "2.00"),
                           ("A v B", "Home 3 Saves Home", "25:30", "2.00"),
                           ("C v D", "Home 3 Saves Home", "19:30 tomorrow", "2.00")), AT_2118, 72)
    assert [r["home"] for r in rows] == ["C"]
    assert "2 with an Event that is not 'Home v Away'" in rows.said
    assert "2 with a Kickoff that cannot be read" in rows.said


def test_a_keeper_line_shown_twice_keeps_neither_and_says_so():
    rows = mod.read(_table(("A v B", "Home 3 Saves Home", "19:30 tomorrow", "2.00"),
                           ("A v B", "Home 3 Saves Home", "19:30 tomorrow", "2.10"),
                           ("A v B", "Home 3 Saves Away", "19:30 tomorrow", "3.00")), AT_2118, 72)
    assert [(r["side"], r["over"]) for r in rows] == [("away", 3.0)]
    assert "1 keeper lines shown twice, none kept (first: A v B, home keeper, 3 or more saves)" in rows.said


@pytest.mark.parametrize("text, iso", [
    ("20:00", "2026-12-01T20:00:00Z"),
    ("20:00 today", "2026-12-01T20:00:00Z"),
    ("19:30 tomorrow", "2026-12-02T19:30:00Z"),
    ("20:00 Thu", "2026-12-03T20:00:00Z"),
    ("12:30 Sat", "2026-12-05T12:30:00Z"),
    ("12:30 Tue", "2026-12-08T12:30:00Z"),          # today's weekday: a week on
    ("15:00 12 Dec", "2026-12-12T15:00:00Z"),
    ("15:00 3rd", "2026-12-03T15:00:00Z"),
    ("15:00 2 Jan", "2027-01-02T15:00:00Z"),
    ("15:00 05/12", "2026-12-05T15:00:00Z"),
    ("15:00 05/12/2026", "2026-12-05T15:00:00Z"),
    ("13:00 1 Jul", "2027-07-01T12:00:00Z"),        # London summer time
    ("tomorrow", None), ("19:30 later", None), ("19:30 32nd", None), ("", None),
])
def test_kickoff_wording(text, iso):
    assert mod.parse_kickoff(text, datetime(2026, 12, 1, 12, 0, tzinfo=LONDON)) == iso


# --- the window and the rest ----------------------------------------------------
def test_only_games_within_the_window_are_rows():
    # From 21:18 on Tuesday, 24 hours takes Wednesday's 19:30 and 20:15 and not Thursday's 20:00.
    rows = mod.read(_html("keeper_saves.html"), AT_2118, 24)
    assert rows and not any(r["home"] == "Tottenham" for r in rows)
    assert "rows kicking off outside the next 24 hours left out" in rows.said
    within_none = mod.read(_html("keeper_saves.html"), AT_2118, 0)       # 0: no limit
    assert any(r["home"] == "Tottenham" for r in within_none)


def test_a_game_under_way_is_out():
    at_1945 = datetime(2026, 12, 1, 19, 45, tzinfo=LONDON)
    rows = mod.read(_table(("A v B", "Home 3 Saves Home", "19:30", "2.00"),
                           ("C v D", "Home 3 Saves Home", "20:15", "2.00")), at_1945, 72)
    assert [r["home"] for r in rows] == ["C"]


def test_nothing_in_the_window_rests_until_within_h_before_the_next():
    with pytest.raises(Rest) as e:
        mod.read(_html("keeper_saves.html"), AT_2118, 12, may_rest=True)
    nxt = datetime(2026, 12, 2, 19, 30, tzinfo=LONDON).timestamp()
    # 12 hours before Hull v Nottm Forest, but 10 games are hidden (no odds): at most EMPTY_REST_S.
    assert e.value.until == min(nxt - 12 * 3600, AT_2118.timestamp() + mod.EMPTY_REST_S)
    assert "no game on the coupon within 12 hours - next is Hull v Nottm Forest" in e.value.why


def test_with_none_hidden_the_rest_runs_to_within_h_before_the_next():
    page = _table(("A v B", "Home 3 Saves Home", "20:00 Thu", "2.00"))
    kickoff = datetime(2026, 12, 3, 20, 0, tzinfo=LONDON).timestamp()
    with pytest.raises(Rest) as e:
        mod.read(page, AT_2118, 30, may_rest=True)
    assert e.value.until == kickoff - 30 * 3600                  # sooner than a day
    with pytest.raises(Rest) as e:
        mod.read(page, AT_2118, 12, may_rest=True)
    assert e.value.until == AT_2118.timestamp() + behaviour.get("games.look_again_s")


def test_no_rest_while_the_games_are_not_all_added():
    rows = mod.read(_html("keeper_saves.html"), AT_2118, 12, may_rest=False)
    assert rows == [] and "outside the next 12 hours" in rows.said


def test_every_game_hidden_rests_an_hour():
    page = _table().replace("0 Games", "5 Games").replace("0 games hidden", "5 games hidden")
    with pytest.raises(Rest) as e:
        mod.read(page, AT_2118, 72, may_rest=True)
    assert e.value.until == AT_2118.timestamp() + mod.EMPTY_REST_S
    assert "every game on the coupon is hidden (no odds)" in e.value.why


def test_a_table_not_drawn_with_games_priced_is_said_not_read_as_no_games():
    page = _table().replace("0 Games", "5 Games").replace("0 games hidden", "2 games hidden")
    with pytest.raises(mod.CouponNotReady, match="the Selections table is not drawn: 5 games on the coupon, "
                                                 "2 hidden"):
        mod.read(page, AT_2118, 72)


def test_a_logged_out_or_other_page_is_said():
    with pytest.raises(mod.CouponNotReady, match="logged out of Bookie Bashing: a sign-in form is showing"):
        mod.read('<form><input type="text"><input type="password"></form>', AT_2118, 72)
    with pytest.raises(mod.CouponNotReady, match="not the Betbuilder Coupon page"):
        mod.read("<h1>How it works</h1>", AT_2118, 72)


# --- nothing that writes to the account ------------------------------------------
def test_the_module_presses_only_its_three_buttons():
    """Every click goes through _press, which takes only PRESSED; no label
    that writes to the account is in the module's code; nothing is typed."""
    src = inspect.getsource(mod)
    tree = ast.parse(src)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    clicks = [n for n in calls if n.func.attr in ("click", "dblclick", "tap", "press", "check", "fill", "type",
                                                  "press_sequentially", "dispatch_event", "set_input_files")]
    assert [ast.unparse(c.func) for c in clicks] == ["browser.click"]
    press = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_press")
    assert any(isinstance(n, ast.Call) and ast.unparse(n.func) == "browser.click" for n in ast.walk(press))
    pressed = [n.args[1].value for n in ast.walk(tree)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_press"]
    assert set(pressed) == set(mod.PRESSED) == {"Clear Games", "Add Game(s)", "Update Data"}
    # The code without its docstrings and comments (which name what is never pressed).
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(node):
            node.body = node.body[1:] or [ast.Pass()]
    code = ast.unparse(tree)
    for word in ("Delete Coupon", "Remove Preset", "Send to tracker", "Save Current", "Save full",
                 "Save & Add", "Create League", "Load Saved", "Add Top", "Add All", "keyboard"):
        assert word not in code, word
    for word in mod.NEVER:
        assert not any(word.lower() in p.lower() for p in mod.PRESSED)


def test_press_refuses_anything_else():
    for label in ("Delete Coupon", "Save", "Remove Preset", "Send to tracker", "x", "Add"):
        with pytest.raises(ValueError, match="never presses"):
            mod._press(None, label)


# --- driving the page, in the suite's real Chrome --------------------------------
# FAKE: the real page's controls, a toy model. Knobs, through page.evaluate:
# COUPONS (Select Coupon's list) and START (selected at first), GAMES (per
# competition: [home, away, kickoff text, hidden]), CONFIRM_CLEAR (Clear Games
# asks a confirm(), which Playwright dismisses), DAY_FIRST_ONLY (true, as seen
# on 1 Dec 2026: Select Date/Game picks "all" by itself only for the first
# competition chosen). It records CLICKS (the text of every button pressed),
# UPDATES (Update Data presses), ADDED (competitions added), and ACTIONS (every
# change, input, key and mouse press on the page: what a select, typing or a
# click does).
FAKE = r"""<html><head><title>Betbuilder Coupon</title></head><body>
<nav><a class="button is-small">Update data</a></nav>
<div class="dashboard">
<h1 class="title">Betbuilder Coupon</h1>
<div class="message"><div class="message-header">1: Build Coupon Market</div><div class="message-body">
<div class="field has-addons"><div class="control"><button class="button is-static">Select Coupon</button></div>
<div class="control"><div class="select"><select id="coupon"></select></div></div>
<div class="control"><button class="button is-danger">Delete Coupon</button></div></div>
<div class="field has-addons"><div class="control"><button class="button is-static">Select Preset</button></div>
<div class="control"><div class="select"><select><option>Home 3 Saves</option></select></div></div>
<div class="control"><button class="button is-primary">Add</button></div></div>
<div class="panel" id="panel"></div>
</div></div>
<div class="message"><div class="message-header">2: Select Games</div><div class="message-body">
<div class="field has-addons"><div class="control"><button class="button is-static">Load Saved Game List</button></div>
<div class="control"><div class="select"><select><option>Add New</option></select></div></div>
<div class="control"><button class="button is-warning is-fullwidth" id="savelist">Save Current Game List</button></div></div>
<button class="button is-info is-fullwidth">Add All Games, All Leagues</button>
<button class="button is-link is-fullwidth">Add Top Leagues</button>
<button class="button is-primary">Save &amp; Add Games</button>
<div class="field has-addons"><div class="control"><button class="button is-static">Add Games</button></div>
<div class="control"><div class="select"><select id="comp"></select></div></div>
<div class="control"><input class="input" type="text" placeholder="Search"></div>
<div class="control"><button class="button is-static">Select Date/Game</button></div>
<div class="control is-expanded"><div class="select"><select id="day"></select></div></div>
<span id="addbox"></span></div>
</div></div>
<div id="games"></div>
</div>
<script>
var COUPONS = ["Create New", "GG No Draw", "Home 3 Saves", "Keeper saves"], START = 0;
var GAMES = {
  "English Premier League": [["Hull", "Nottm Forest", "19:30 tomorrow", false], ["Brentford", "Arsenal", "20:15 tomorrow", false],
                             ["Spurs", "Fulham", "20:00 Thu", false], ["Leeds", "Wolves", "15:00 Sat", true]],
  "Spanish La Liga": [["Getafe", "Elche", "20:00 tomorrow", false], ["Betis", "Girona", "15:00 Sun", true]],
  "Italian Serie A": [["Lecce", "Como", "19:45 Thu", false]],
  "German Bundesliga": [["Mainz", "Koln", "19:30 tomorrow", false]]};
var CONFIRM_CLEAR = false, DAY_FIRST_ONLY = true, UPDATE_MS = 300;
var CLICKS = [], UPDATES = 0, ADDED = [], CHOSEN = 0, ON = [], BUMP = 0;
document.addEventListener('click', e => { const b = e.target.closest('button, a'); if (b) CLICKS.push(b.textContent.trim()); }, true);
var ACTIONS = [];
for (const kind of ['change', 'input', 'keydown', 'mousedown'])
  document.addEventListener(kind, e => ACTIONS.push(kind + ':' + (e.target.id || e.target.tagName)), true);
const PRESETS = {"Keeper saves": [3,4,5,6,7,8,9,10].map(n => "Home " + n + " Saves"),
                 "Home 3 Saves": ["Home 3 Saves", "Away 3 Saves"], "GG No Draw": ["GG", "No Draw"]};
function setup() {
  const c = document.getElementById('coupon');
  c.innerHTML = COUPONS.map(x => '<option>' + x + '</option>').join('');
  c.selectedIndex = START;
  c.onchange = panel; panel();
  const comp = document.getElementById('comp');
  comp.innerHTML = '<option disabled value="" selected>Select Competition</option><optgroup label="Featured">' +
    Object.keys(GAMES).map(k => '<option>' + k + ' (' + GAMES[k].filter(g => !g[3]).length + '/' + GAMES[k].length + ')</option>').join('') +
    '</optgroup>';
  comp.onchange = () => {
    CHOSEN += 1;
    const games = GAMES[comp.value.replace(/ \(.*$/, '')] || [];
    const day = document.getElementById('day');
    day.innerHTML = ['all (' + games.length + ')', 'Thu (1)'].concat(games.map(g => g[0] + ' v ' + g[1]))
      .map(x => '<option>' + x + '</option>').join('');
    day.selectedIndex = (CHOSEN === 1 || !DAY_FIRST_ONLY) ? 0 : -1;
    document.getElementById('addbox').innerHTML = '<div class="control"><button class="button is-primary is-fullwidth" id="add">Add Game(s)</button></div>';
    document.getElementById('add').onclick = add;
  };
}
function panel() {
  const name = document.getElementById('coupon').value;
  document.getElementById('panel').innerHTML = (PRESETS[name] || []).map(p =>
    '<div class="field has-addons"><div class="control"><button class="button is-info is-small">*</button></div>' +
    '<div class="control is-expanded"><button class="button is-static is-fullwidth is-small">' + p + '</button></div>' +
    '<div class="control"><button class="button is-small">Home</button></div>' +
    '<div class="control"><button class="button is-danger is-small">Remove Preset</button></div></div>').join('') +
    '<div class="panel-block"><button class="button is-primary is-fullwidth">Save</button></div>';
  draw();
}
function add() {
  const day = document.getElementById('day'), comp = document.getElementById('comp');
  if (day.selectedIndex < 0) return;                   // nothing chosen: nothing added (as seen)
  const name = comp.value.replace(/ \(.*$/, '');
  if (!day.value.startsWith('all (')) return;
  ADDED.push(name);
  for (const g of GAMES[name]) if (!ON.some(o => o[0] === g[0])) ON.push(g);
  draw();
}
function fair(n, side, g) {
  const s = ([...g[0] + g[1]].reduce((a, c) => a + c.charCodeAt(0), 0) % 13) / 20 + 0.3 + (side === 'Home' ? 0.1 : 0);
  return (1 + Math.pow(n - 2, 2) * s + BUMP).toFixed(2);
}
function draw() {
  const box = document.getElementById('games');
  if (!ON.length) { box.innerHTML = ''; return; }
  const coupon = document.getElementById('coupon').value;
  const hidden = ON.filter(g => g[3]).length;
  let rows = '';
  for (const g of ON.filter(g => !g[3])) for (const p of (PRESETS[coupon] || [])) for (const side of ['Away', 'Home']) {
    const n = parseInt(p.split(' ')[1]);
    rows += '<tr><td><button class="button is-danger is-small">x</button></td><td>' + g[0] + ' v ' + g[1] + '</td><td>' +
      p + ' ' + side + '</td><td>' + g[2] + '</td><td><input value="1"></td><td>' + fair(n, side, g) +
      '</td><td>—</td><td><select><option>Betfred</option></select></td><td><select><option>Private</option></select></td>' +
      '<td><button class="button is-small is-primary">Send to tracker</button></td></tr>';
  }
  box.innerHTML = '<div class="field has-addons"><div class="control"><button class="button is-static">' + ON.length + ' Games</button></div>' +
    '<div class="control"><button class="button is-warning is-fullwidth" id="clear">Clear Games</button></div>' +
    '<div class="control"><button class="button is-info is-fullwidth">Copy Csv</button></div></div>' +
    '<div class="field has-addons"><div class="control"><button class="button is-static">' + hidden + ' games hidden (no odds)</button></div>' +
    '<div class="control"><button class="button is-excellent" id="upd">Update Data</button></div></div>' +
    '<button class="button is-small is-success">Save full session</button>' +
    '<table class="table"><thead><tr><th>x</th><th>Event</th><th>Bet</th><th>Kickoff</th><th>Back Odds</th><th>Fair</th>' +
    '<th>EV %</th><th>Bookmaker</th><th>Group</th><th>Tracker</th></tr></thead><tbody>' + rows + '</tbody></table>';
  document.getElementById('clear').onclick = () => { if (CONFIRM_CLEAR && !confirm('Clear the games?')) return; ON = []; draw(); };
  document.getElementById('upd').onclick = () => {
    UPDATES += 1;
    document.querySelector('#games tbody').innerHTML = '';
    setTimeout(() => { BUMP += 0.01; draw(); }, UPDATE_MS);
  };
}
setup();
</script></body></html>"""


class _Capture:
    last_activity = 0.0


@pytest.fixture
def fast(tmp_path):
    """Quick clicks (the pacing is browser.click's own, tested elsewhere)."""
    for key, value in (("click.before_move_ms", (0, 10)), ("click.before_press_ms", (0, 10)),
                       ("click.move_steps", (1, 2)), ("click.press_ms", (0, 10))):
        behaviour.set_(tmp_path, key, value)
    behaviour.load(tmp_path)
    yield tmp_path


@pytest.fixture
def page(fast):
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


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    monkeypatch.setattr(mod, "_now", lambda: AT_2118)


def _knobs(page, **knobs):
    for name, value in knobs.items():
        page.evaluate(f"v => {{ {name.upper()} = v; }}", value)


def _start(page, **knobs):
    """Set the knobs and draw the page again from them."""
    _knobs(page, **knobs)
    page.evaluate("setup()")


def _forbidden(page) -> list[str]:
    return [c for c in page.evaluate("CLICKS") if c not in mod.PRESSED]


def _run(page, cap=None):
    return mod.bb_saves_coupon(page, cap or _Capture())


def test_from_a_fresh_page_it_selects_the_coupon_adds_the_games_and_reads_them(page):
    cap = _Capture()
    rows = _run(page, cap)
    assert page.locator("#coupon").input_value() == "Keeper saves"
    assert 'selected the coupon "Keeper saves" (it showed "Create New")' in rows.said
    # Each competition added, the second and third with Select Date/Game set to "all" by the parser.
    assert page.evaluate("ADDED") == ["English Premier League", "Spanish La Liga", "Italian Serie A"]
    assert "did not raise" not in (rows.said or "")
    assert cap.last_activity > 0
    by = {(r["home"], r["side"], r["line"]): r for r in rows}
    assert by[("Hull", "away", 2.5)]["kickoff"] == "2026-12-02T19:30:00Z"
    assert by[("Hull", "away", 2.5)]["team"] == "Nottm Forest"
    assert by[("Getafe", "home", 9.5)]["team"] == "Getafe"
    assert by[("Lecce", "away", 4.5)]["kickoff"] == "2026-12-03T19:45:00Z"
    assert not any(r["home"] == "Mainz" for r in rows)                  # not in COMPETITIONS
    # 5 priced games x 8 N x 2 keepers (Leeds and Betis hidden, no odds).
    assert len(rows) == 5 * 8 * 2
    assert page.evaluate("UPDATES") == 0          # a page just loaded has just pulled its data
    assert _forbidden(page) == []


def test_a_second_call_reads_without_clearing_or_updating_again(page):
    _run(page)
    clicks = len(page.evaluate("CLICKS"))
    rows = _run(page)
    assert len(rows) == 80 and len(page.evaluate("CLICKS")) == clicks       # nothing pressed
    assert rows.said is None


def test_the_right_coupon_already_selected_is_left_alone(page):
    _start(page, start=3)
    rows = _run(page)
    assert "selected the coupon" not in (rows.said or "")
    assert len(rows) == 80


def test_a_wrong_coupon_selected_gets_the_keeper_saves_coupon(page):
    _start(page, start=2)                                  # the old two-preset coupon "Home 3 Saves"
    rows = _run(page)
    assert page.locator("#coupon").input_value() == "Keeper saves"
    assert 'selected the coupon "Keeper saves" (it showed "Home 3 Saves")' in rows.said
    assert {r["line"] for r in rows} == {n - 0.5 for n in range(3, 11)}


def test_the_coupon_missing_raises_and_nothing_is_made(page):
    _start(page, coupons=["Create New", "GG No Draw", "Home 3 Saves"])
    with pytest.raises(mod.CouponNotReady, match='no coupon "Keeper saves" under Select Coupon '
                                                 r'\(saved coupons: GG No Draw, Home 3 Saves\)'):
        _run(page)
    assert page.locator("#coupon").input_value() == "Create New"           # nothing selected, nothing made
    assert page.evaluate("CLICKS") == []


def test_two_coupons_of_that_name_are_not_guessed_at(page):
    _start(page, coupons=["Create New", "Keeper saves", "Keeper saves"])
    with pytest.raises(mod.CouponNotReady, match='2 coupons named "Keeper saves"'):
        _run(page)


def test_old_games_are_cleared_and_added_again(page, monkeypatch):
    rows = _run(page)
    assert len(rows) == 80
    st = mod._STATE[id(page)]
    st["games_at"] -= mod.GAMES_MAX_AGE_S + 1
    st["refresh_at"] -= mod.ADD_RETRY_S + 1
    _knobs(page, games={"English Premier League": [["Hull", "Nottm Forest", "19:30 tomorrow", False]],
                        "Spanish La Liga": [], "Italian Serie A": []})
    rows = _run(page)
    assert "Clear Games" in page.evaluate("CLICKS")
    assert {r["home"] for r in rows} == {"Hull"}
    # The select still names La Liga as the page first listed it.
    assert "adding Spanish La Liga (1/2) did not raise the game count (1 before, 1 after)" in rows.said
    assert _forbidden(page) == []


def test_games_loaded_by_someone_else_are_refreshed_once(page):
    page.evaluate("ON = [GAMES['German Bundesliga'][0]]; draw()")       # on the page before the parser
    rows = _run(page)
    assert "Clear Games" in page.evaluate("CLICKS")
    assert not any(r["home"] == "Mainz" for r in rows) and len(rows) == 80


def test_a_competition_that_adds_nothing_is_said(page):
    page.evaluate("add = () => {}")        # "Add Game(s)" does nothing at all
    rows = _run(page)
    assert "adding English Premier League (3/4) did not raise the game count (0 before, 0 after)" in rows.said
    assert "no games were added from English Premier League, Spanish La Liga, Italian Serie A" in rows.said
    assert rows == []


def test_a_clear_that_asks_first_is_dismissed_and_nothing_is_added_on_top(page):
    _run(page)
    st = mod._STATE[id(page)]
    st["games_at"] -= mod.GAMES_MAX_AGE_S + 1
    st["refresh_at"] -= mod.ADD_RETRY_S + 1
    _knobs(page, confirm_clear=True)
    added = len(page.evaluate("ADDED"))
    rows = _run(page)
    assert '"Clear Games" did not clear the games (7 still listed): nothing added on top of them' in rows.said
    assert len(page.evaluate("ADDED")) == added and len(rows) == 80


def test_update_data_is_pressed_no_more_often_than_its_own_setting(page, fast):
    assert behaviour.get("bb.coupon_update_every_s") == 1800       # Callum: the fairs rarely change
    assert behaviour.setting("bb.coupon_update_every_s").hi < 2 * 3600   # Render's FAIR_MAX_AGE_S
    _run(page)
    _run(page)
    assert page.evaluate("UPDATES") == 0
    mod._STATE[id(page)]["updated"] -= behaviour.get("bb.coupon_update_every_s") - 60
    _run(page)
    assert page.evaluate("UPDATES") == 0                          # a minute short
    mod._STATE[id(page)]["updated"] -= 61
    rows = _run(page)
    assert page.evaluate("UPDATES") == 1 and len(rows) == 80
    _run(page)
    assert page.evaluate("UPDATES") == 1
    behaviour.set_(fast, "bb.coupon_update_every_s", 300)
    behaviour.load(fast)
    mod._STATE[id(page)]["updated"] -= 301
    _run(page)
    assert page.evaluate("UPDATES") == 2


def test_calls_inside_the_update_interval_touch_nothing_and_still_hand_over_the_rows(page):
    """Callum's prime target, the load on Bookie Bashing: once the coupon and
    its games are set, a call presses, selects and types nothing, and still
    returns every row (so Render's copy never ages out between updates)."""
    first = _run(page)
    clicks, actions = len(page.evaluate("CLICKS")), len(page.evaluate("ACTIONS"))
    for _ in range(10):
        rows = _run(page)
        assert sorted(rows, key=str) == sorted(first, key=str)
    assert len(page.evaluate("CLICKS")) == clicks
    assert len(page.evaluate("ACTIONS")) == actions
    assert page.evaluate("UPDATES") == 0


def test_the_call_keeps_to_its_budget_and_carries_the_rest(page, monkeypatch):
    monkeypatch.setattr(mod, "CALL_BUDGET_S", 6.0)       # room for one competition, each taking 2 s more
    monkeypatch.setattr(mod, "ADD_NEEDS_S", 4.5)
    add = mod._add
    monkeypatch.setattr(mod, "_add", lambda *a: (add(*a), time.sleep(2)))
    started = time.time()
    rows = _run(page)
    assert time.time() - started < mod.CALL_BUDGET_S + mod.ADD_WAIT_S + 3
    assert page.evaluate("ADDED") == ["English Premier League"]
    assert mod._STATE[id(page)]["to_add"] == ["Spanish La Liga", "Italian Serie A"]
    assert rows and {r["home"] for r in rows} <= {"Hull", "Brentford", "Spurs"}
    while mod._STATE[id(page)].get("to_add"):
        _run(page)
    assert page.evaluate("ADDED") == ["English Premier League", "Spanish La Liga", "Italian Serie A"]


def test_no_game_in_the_window_rests_and_drops_the_page_state(page, monkeypatch, fast):
    behaviour.set_(fast, "games.within_h", 12)
    behaviour.load(fast)
    with pytest.raises(Rest) as e:
        _run(page)
    assert "no game on the coupon within 12 hours" in e.value.why
    assert id(page) not in mod._STATE


def test_a_logged_out_page_is_said(page, monkeypatch):
    monkeypatch.setattr(mod, "DRAW_WAIT_S", 0.5)
    page.set_content('<form><input name="log"><input type="password" name="pwd"><button>Log In</button></form>')
    with pytest.raises(mod.CouponNotReady, match="logged out of Bookie Bashing: a sign-in form is showing"):
        _run(page)


def test_a_page_that_is_not_the_coupon_tool_is_said(page, monkeypatch):
    monkeypatch.setattr(mod, "DRAW_WAIT_S", 0.5)
    page.set_content("<h1>How it works</h1>")
    with pytest.raises(mod.CouponNotReady, match="not the Betbuilder Coupon page"):
        _run(page)


def test_nothing_that_writes_is_pressed_on_any_path(page, monkeypatch):
    """Through every path above on one page: only PRESSED, never Delete,
    Save, Remove, Send to tracker, a row's x, Add or the preset toggles."""
    _start(page, start=1)
    _run(page)
    st = mod._STATE[id(page)]
    st["games_at"] -= mod.GAMES_MAX_AGE_S + 1
    st["refresh_at"] -= mod.ADD_RETRY_S + 1
    st["updated"] = 0.0
    _run(page)
    page.locator("#coupon").select_option(index=2)
    _run(page)
    clicks = page.evaluate("CLICKS")
    assert set(clicks) <= set(mod.PRESSED) and "Clear Games" in clicks and "Update Data" in clicks
