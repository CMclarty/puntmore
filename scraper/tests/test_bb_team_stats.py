"""Bookie Bashing's fair team fouls and team shots on target off its bet
builder (parsers/bb_team_stats.py).

Two kinds of test. The proof, from the real pages saved on 14 Dec 2026
(tests/fixtures/bb_team_stats/, each file's first line naming its dump): what
a page shows is read the same in Python and in Chrome, the six real fairs
come out, and nothing that is not this item's is taken. The driving, against
one of those real pages loaded in Chrome with a small script standing in for
the builder's model (FAKE_JS): the same controls, classes and lists Bookie
Bashing drew, a toy price where no real one was read.
"""
import importlib
import json
import os
import pathlib
import time
import types
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from scraper import behaviour
from scraper.parsers import PARSERS

mod = importlib.import_module("scraper.parsers.bb_team_stats")
saves = importlib.import_module("scraper.parsers.bb_saves")

FIX = pathlib.Path(__file__).parent / "fixtures" / "bb_team_stats"
LONDON = ZoneInfo("Europe/London")
NOW = datetime(2026, 12, 14, 13, 50, tzinfo=LONDON)          # the Monday the pages were saved
HULL_TOT = {"home": "Hull", "away": "Tottenham", "kickoff": "2026-12-14T20:00:00Z",
            "label": "Hull v Tottenham - 20:00 [C] [S]"}
FOULS, SOT = mod.BY_MARKET["fouls"], mod.BY_MARKET["sot"]
PULL_WAIT_S = mod.PULL_WAIT_S           # the module's own, before the tests' fast setting


def _page(name: str) -> str:
    return (FIX / name).read_text()


# --- the proof, off the real pages ----------------------------------------------
REAL = [
    ("fouls_tottenham_9_5.html", FOULS, "Tottenham", 9.5, 1.43),
    ("fouls_tottenham_12_5.html", FOULS, "Tottenham", 12.5, 2.84),
    ("fouls_hull_12_5.html", FOULS, "Hull", 12.5, 2.77),
    ("fouls_hull_9_5.html", FOULS, "Hull", 9.5, 1.42),
    ("sot_hull_3_5.html", SOT, "Hull", 3.5, 1.95),
    ("sot_tottenham_4_5.html", SOT, "Tottenham", 4.5, 1.86),
]


@pytest.mark.parametrize("name,stat,team,line,fair", REAL)
def test_the_six_real_fairs_come_out(name, stat, team, line, fair):
    shown = mod.read_html(_page(name))
    assert mod.fair_shown(shown, HULL_TOT, team, line, stat) == fair
    assert shown["unit"] == stat.unit


@pytest.mark.parametrize("name,stat,team,line,fair", REAL)
def test_each_real_page_proves_only_its_own_item(name, stat, team, line, fair):
    shown = mod.read_html(_page(name))
    other_team = "Hull" if team == "Tottenham" else "Tottenham"
    other_stat = SOT if stat is FOULS else FOULS
    assert mod.fair_shown(shown, HULL_TOT, other_team, line, stat) is None
    assert mod.fair_shown(shown, HULL_TOT, team, line + 1, stat) is None
    assert mod.fair_shown(shown, HULL_TOT, team, line, other_stat) is None
    swapped = {**HULL_TOT, "home": "Tottenham", "away": "Hull"}
    assert mod.fair_shown(shown, swapped, team, line, stat) is None


def test_the_line_kept_over_a_stat_switch_is_no_row_for_the_line_typed():
    """BB xSOT chosen straight after Hull Over 9.5 fouls: the page shows
    "Hull (Over 9.5 shots on target)" 192.91. That is no fair for any other
    line, for the fouls, or for Tottenham."""
    shown = mod.read_html(_page("sot_after_switch.html"))
    assert shown["bet"] == "Hull v Tottenham - Hull (Over 9.5 shots on target)" and shown["total"] == "192.91"
    for n in SOT.at_least:
        if n - 0.5 != 9.5:
            assert mod.fair_shown(shown, HULL_TOT, "Hull", n - 0.5, SOT) is None
    assert mod.fair_shown(shown, HULL_TOT, "Hull", 9.5, FOULS) is None
    assert mod.fair_shown(shown, HULL_TOT, "Tottenham", 9.5, SOT) is None


def test_no_team_chosen_and_the_first_line_are_no_fair():
    shown = mod.read_html(_page("fouls_no_team.html"))
    assert shown["bet"] == "Hull v Tottenham - undefined (Over 0.5 fouls)" and shown["total"] == "—"
    assert mod.fair_shown(shown, HULL_TOT, "Hull", 0.5, FOULS) is None
    assert mod.fair_shown(mod.read_html(_page("fouls_tottenham_0_5.html")), HULL_TOT, "Tottenham", 0.5,
                          FOULS) is None                          # 1.00: not above 1
    assert mod.fair_shown(mod.read_html(_page("sot_tottenham_0_5.html")), HULL_TOT, "Tottenham", 0.5,
                          SOT) == 1.01                            # proved, though never on a ladder


def test_a_fair_must_be_a_number_above_1_and_at_most_1000():
    bet = mod.bet_text(HULL_TOT, "Hull", 9.5, FOULS)
    for total, want in (("1.42", 1.42), ("1000", 1000.0), ("1000.01", None), ("1", None), ("Infinity", None),
                        ("—", None), ("", None), (None, None), ("NaN", None)):
        assert mod.fair_shown({"bet": bet, "total": total}, HULL_TOT, "Hull", 9.5, FOULS) == want


def test_the_teams_are_found_by_name_in_the_mixed_player_list():
    players = mod.read_html(_page("fouls_hull_9_5.html"))["players"]
    assert players[0] == "match" and len(players) == 55
    assert mod.team_sides(players, HULL_TOT) == {"home": "Hull", "away": "Tottenham"}
    sot_players = mod.read_html(_page("sot_hull_3_5.html"))["players"]
    assert len(sot_players) == 46
    assert mod.team_sides(sot_players, HULL_TOT) == {"home": "Hull", "away": "Tottenham"}
    # Nothing looser than the name: a player is never taken for his team.
    assert mod.team_sides(["match", "Jordan Hull", "Tottenham Hotspur"], HULL_TOT) == {}
    assert mod.team_sides(["match", "hull", "Tottenham"], HULL_TOT) == {"home": "hull", "away": "Tottenham"}


def test_a_player_list_with_no_team_names_names_no_side():
    players = mod.read_html(_page("fouls_players_only.html"))["players"]
    assert "match" in players and len(players) == 53
    assert mod.team_sides(players, HULL_TOT) == {}


def test_the_games_are_read_off_the_real_list():
    games = mod.read_html(_page("fouls_hull_9_5.html"))["games"]
    got = [saves.parse_game_label(g, NOW) for g in games]
    real = [g for g in got if g is not None]
    assert len(real) == 21                                      # "all (21)"
    assert real[0] == {k: HULL_TOT[k] for k in ("home", "away", "kickoff")}
    assert real[1] == {"home": "Brentford", "away": "Newcastle", "kickoff": "2026-12-19T12:30:00Z"}


@pytest.fixture
def chrome():
    pytest.importorskip("playwright")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        kw = {"headless": True}
        if os.environ.get("SCRAPER_CHROME_PATH"):
            kw["executable_path"] = os.environ["SCRAPER_CHROME_PATH"]
        browser = p.chromium.launch(**kw)
        yield browser.new_page()
        browser.close()


def test_the_page_is_read_in_chrome_as_in_python(chrome):
    for f in sorted(FIX.glob("*.html")):
        chrome.set_content(f.read_text())
        shown = chrome.evaluate(mod._SHOWN_JS)
        want = mod.read_html(f.read_text())
        assert (shown["bet"], shown["total"], shown["age"]) == (want["bet"], want["total"], want["age"]), f.name


# --- the driving: a real page with a stand-in for the builder's model -------------
# The real page (fouls_no_team.html: no team chosen; nothing selected, as a
# saved page has no selection, so the stat chain shows its first options and
# Period "1st Half") with this script. It keeps the page's own controls and
# redraws what Bookie Bashing redraws: the bet text at once; Total Odds LATE
# ms after a change (0: at once); the unit and the Player list on a stat
# switch (the real lists: FOULS_LIST, SOT_LIST for Hull v Tottenham; for other
# games "match", two players and the teams); the line box's value kept across
# switches and the team over a stat switch, as seen. The price of "Over <line>" for a team with Period Match is
# REAL["<stat>|<team>|<line>"] if read on 14 Dec, else a toy rising with N.
# Knobs: LATE, DEAF (line changes ignored, counted down), NO_TEAMS ({game:
# [stats]} whose Player list names no team), NOPRICE ({"<stat>|<team>": [n]}),
# NO_LAND (an Update Data that never lands). Records: UPDATES (Update Data
# presses), SELECTS ([what, value] per select changed), TYPED ([stat, team,
# line] per line box change), PRESSED (every button or link clicked).
FAKE_JS = r"""
var LATE = 0, DEAF = 0, NO_TEAMS = {}, NOPRICE = {}, NO_LAND = false, LAND_MS = 200, AGE = 900;
var UPDATES = 0, SELECTS = [], TYPED = [], PRESSED = [];
var REAL = {"fouls|Tottenham|9.5": 1.43, "fouls|Tottenham|12.5": 2.84, "fouls|Hull|12.5": 2.77,
            "fouls|Hull|9.5": 1.42, "sot|Hull|3.5": 1.95, "sot|Tottenham|4.5": 1.86,
            "sot|Hull|9.5": 192.91};
const norm = s => (s || '').split(/\s+/).filter(Boolean).join(' ');
const fieldOf = label => [...document.querySelectorAll('div.field')].find(f => [...f.children].some(
    c => c.matches('div.control') && [...c.children].some(b => b.tagName === 'BUTTON' && norm(b.textContent) === label)));
const selOf = label => fieldOf(label).querySelector('select');
const section = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.text === 'BB Player/Team Stats'));
const stat = [...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.text === 'BB xFouls'));
const comp = selOf('Competition'), game = selOf('Game(s)'), player = selOf('Player'), period = selOf('Period');
const box = document.querySelector('.dashboard input[type=number]');
const lineField = box.closest('div.field');
const ou = lineField.querySelector('select'), unit = lineField.querySelector('button.is-static');
const total = fieldOf('Total Odds').querySelectorAll(':scope > div.control > button')[1];
const bet = [...document.querySelectorAll('div.message.is-info > div.message-body')].find(b => b.children.length === 0);
const ages = [...document.querySelectorAll('button')].filter(b => /since data update/.test(b.textContent));
const statKey = () => stat.value === 'shots' ? 'sot' : stat.value === 'fouls' ? 'fouls' : stat.value;
const words = () => statKey() === 'sot' ? 'shots on target' : statKey();
const gameName = () => norm(game.options[game.selectedIndex].text).split(' - ')[0];
function teamsOf(name) { const m = name.match(/^(.+?) v (.+)$/); return m ? [m[1], m[2]] : []; }
function list() {
  const g = gameName();
  if ((NO_TEAMS[g] || []).includes(statKey())) return ['match', 'Abdulkadir Omur', 'Andy Robertson'];
  if (g === 'Hull v Tottenham') return statKey() === 'sot' ? SOT_LIST : FOULS_LIST;
  return ['match', 'Aaron Player', ...teamsOf(g), 'Zed Player'].sort((a, b) => a === 'match' ? -1 : b === 'match' ? 1 : a.localeCompare(b));
}
function redrawPlayers() {           // the team chosen is kept over a stat switch (seen 14 Dec)
  const was = player.value;
  player.innerHTML = list().map(p => `<option value="${p}">${p}</option>`).join('');
  if (list().includes(was)) player.value = was;
}
var lastLine = '0.5';
function price(team, n) {
  const k = `${statKey()}|${team}|${n - 0.5}`;
  if (k in REAL) return REAL[k];
  if ((NOPRICE[`${statKey()}|${team}`] || []).includes(n)) return Infinity;
  const tilt = 1 + ([...team].reduce((a, c) => a + c.charCodeAt(0), 0) % 7) / 20;
  return statKey() === 'sot' ? Math.exp((n - 2) * 0.55 * tilt) : Math.exp((n - 8) * 0.25 * tilt);
}
function recalc() {
  const who = player.value === 'match' ? 'match' : (player.value || 'undefined');
  const ouText = ou.options[ou.selectedIndex].text;
  bet.textContent = `${gameName()} - ${who} (${ouText} ${lastLine} ${words()})`;
  const teams = teamsOf(gameName());
  const n = Math.floor(parseFloat(lastLine)) + 1;
  let p = '—';
  if (teams.includes(player.value) && ou.value === 'over' && period.value === 'match' && !isNaN(n)) {
    const v = price(player.value, n);
    p = isFinite(v) ? v.toFixed(2) : 'Infinity';
  }
  if (LATE) setTimeout(() => { total.textContent = p; }, LATE); else total.textContent = p;
}
function changed(what, sel) { SELECTS.push([what, sel.options[sel.selectedIndex].text.trim()]); }
stat.addEventListener('change', () => {
  changed('stat', stat);
  unit.textContent = statKey() === 'sot' ? 'shots' : statKey();
  redrawPlayers(); recalc();
});
section.addEventListener('change', () => changed('section', section));
comp.addEventListener('change', () => changed('competition', comp));
game.addEventListener('change', () => { changed('game', game); redrawPlayers(); recalc(); });
player.addEventListener('change', () => { changed('player', player); recalc(); });
ou.addEventListener('change', () => { changed('over', ou); recalc(); });
period.addEventListener('change', () => { changed('period', period); recalc(); });
box.addEventListener('change', () => {
  TYPED.push([statKey(), player.value, box.value]);
  if (DEAF > 0) { DEAF -= 1; return; }
  lastLine = box.value; recalc();
});
document.addEventListener('click', e => {
  const b = e.target.closest('button, a, input');
  if (b) PRESSED.push(b.tagName === 'INPUT' ? 'line box' : norm(b.textContent));
}, true);
const update = [...document.querySelectorAll('a.button')].find(a => norm(a.textContent) === 'Update Data');
const standard = [...document.querySelectorAll('button')].find(b => norm(b.textContent) === 'Standard View').closest('div.field');
const showAge = a => ages.forEach(b => { b.firstChild.textContent = `${a}s since data update `; });
update.addEventListener('click', () => {
  UPDATES += 1;
  showAge(3700);                                    // the old data's age until the pull lands
  if (!NO_LAND) setTimeout(() => { showAge(2); standard.style.display = ''; }, LAND_MS);
});
showAge(AGE);
redrawPlayers(); recalc();
"""


def _lists():
    out = {}
    for name, key in (("fouls_hull_9_5.html", "FOULS_LIST"), ("sot_hull_3_5.html", "SOT_LIST")):
        out[key] = mod.read_html(_page(name))["players"]
    return out


def _fake_html(drawn: bool = True) -> str:
    html = _page("fouls_no_team.html")
    lists = "".join(f"var {k} = {json.dumps(v)};\n" for k, v in _lists().items())
    hide = "" if drawn else "standard.style.display = 'none';\n"
    # The real page drew no line box value: the builder starts on 0.5 once a
    # team is chosen (seen); the stand-in holds "0.5" from the start.
    return html.replace("</body>", f"<script>{lists}{FAKE_JS}\n{hide}</script></body>")


class _Capture:
    last_activity = 0.0


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path_factory):
    """Its own data dir (the job's file), NOW for the clocks, fast clicks and
    settling (behaviour), and no job or page state left from another test."""
    data = tmp_path_factory.mktemp("data")
    monkeypatch.setenv("SCRAPER_DATA_DIR", str(data))
    clock = {"t": NOW.timestamp()}
    monkeypatch.setattr(mod, "_now", lambda: datetime.fromtimestamp(clock["t"], LONDON))
    monkeypatch.setattr(mod, "_clock", lambda: clock["t"])
    for key, value in (("bb.settle_s", 0.05), ("click.before_move_ms", "0-0"), ("click.before_press_ms", "0-0"),
                       ("click.move_steps", "1-1"), ("click.press_ms", "0-0")):
        behaviour.set_(data, key, value)
    behaviour.load(data)
    monkeypatch.setattr(mod, "STABLE_S", 0.4)
    monkeypatch.setattr(mod, "PULL_WAIT_S", 1.0)
    mod._JOB.clear()
    mod._STATE.clear()
    yield clock
    mod._JOB.clear()
    mod._STATE.clear()
    behaviour.load(data / "none")


def _within(h: float):
    """games.within_h for the test (behaviour, as the Scraper reads it)."""
    data = pathlib.Path(os.environ["SCRAPER_DATA_DIR"])
    behaviour.set_(data, "games.within_h", h)
    behaviour.load(data)


@pytest.fixture
def page(chrome):
    chrome.set_content(_fake_html())
    return chrome


def _knobs(page, **knobs):
    for name, value in knobs.items():
        page.evaluate(f"v => {{ {name.upper()} = v; }}", value)


def _ladder_rows(rows, stat, team):
    return {r["line"]: r["over"] for r in rows if r["market"] == stat and r["team"] == team}


def _call(page, clock, minutes=1.0):
    rows = mod.bb_team_stats(page, _Capture())
    clock["t"] += 60 * minutes
    return rows


def test_it_is_a_parser():
    assert PARSERS["bb_team_stats"] is mod.bb_team_stats
    assert mod.bring_up is saves.bring_up                       # shared, not copied


def test_one_call_reads_one_teams_fouls_ladder_with_its_real_fairs(page, _isolated):
    """The first call pulls the data, reads the game list, and reads ONE
    ladder: the nearest game, fouls, the home team. Its rows carry the pull
    as fresh_at; the real 9.5 and 12.5 fairs come out where Bookie Bashing
    gave them."""
    cap = _Capture()
    rows = mod.bb_team_stats(page, cap)
    assert cap.last_activity > 0
    assert page.evaluate("UPDATES") == 1
    assert {(r["market"], r["team"]) for r in rows} == {("fouls", "Hull")}
    hull = _ladder_rows(rows, "fouls", "Hull")
    assert sorted(hull) == [n - 0.5 for n in FOULS.at_least]
    assert hull[9.5] == 1.42 and hull[12.5] == 2.77
    r = next(r for r in rows if r["line"] == 9.5)
    assert r == {"market": "fouls", "home": "Hull", "away": "Tottenham", "kickoff": "2026-12-14T20:00:00Z",
                 "team": "Hull", "side": "home", "line": 9.5, "over": 1.42, "fresh_at": "2026-12-14T13:50:00Z"}
    # Over and Match were set (the page showed 1st Half), the team chosen by name.
    selects = page.evaluate("SELECTS")
    assert ["period", "Match"] in selects and ["player", "Hull"] in selects
    assert ["stat", "BB xFouls"] in selects and ["section", "BB Player/Team Stats"] in selects
    assert "read Hull v Tottenham, Hull fouls: 8 lines priced" in rows.said


def test_the_calls_go_round_both_teams_and_both_stats_then_stop(page, _isolated):
    clock = _isolated
    rows = []
    for _ in range(4):
        rows = _call(page, clock)
    assert {(r["market"], r["team"], r["side"]) for r in rows} == {
        ("fouls", "Hull", "home"), ("fouls", "Tottenham", "away"),
        ("sot", "Tottenham", "away"), ("sot", "Hull", "home")}
    assert _ladder_rows(rows, "fouls", "Tottenham")[9.5] == 1.43
    assert _ladder_rows(rows, "fouls", "Tottenham")[12.5] == 2.84
    assert _ladder_rows(rows, "sot", "Hull")[3.5] == 1.95
    assert _ladder_rows(rows, "sot", "Tottenham")[4.5] == 1.86
    # Shots on target stop once a fair passes LADDER_STOP_FAIR.
    sot_hull = _ladder_rows(rows, "sot", "Hull")
    assert max(sot_hull.values()) > mod.LADDER_STOP_FAIR
    assert sorted(v for v in sot_hull.values() if v > mod.LADDER_STOP_FAIR) == [max(sot_hull.values())]
    assert len(sot_hull) < len(SOT.at_least)
    typed = len(page.evaluate("TYPED"))
    selects = len(page.evaluate("SELECTS"))
    # Then nothing is touched until the pull is an hour old; the rows go on.
    again = _call(page, clock)
    assert sorted(map(str, again)) == sorted(map(str, rows))
    assert (len(page.evaluate("TYPED")), len(page.evaluate("SELECTS"))) == (typed, selects)
    assert page.evaluate("UPDATES") == 1
    assert "next read after 14:50" in again.said


def test_it_presses_nothing_but_update_data_and_the_line_box(page, _isolated):
    for _ in range(4):
        _call(page, _isolated)
    pressed = set(page.evaluate("PRESSED"))
    assert pressed == {"Update Data", "line box"}
    assert page.evaluate("UPDATES") == 1


def test_a_line_kept_over_the_stat_switch_never_prices_another_line(page, _isolated):
    """The real case: after Hull's fouls the builder showed "Hull (Over 9.5
    shots on target)" 192.91. Here the box ignores the first typings after
    the switch (DEAF), so that page stays up while 2.5, 3.5 ... are typed:
    none of them takes 192.91."""
    clock = _isolated
    _call(page, clock)                                          # Hull's fouls
    _call(page, clock)                                          # Tottenham's fouls
    # Next, Tottenham's SOT (the team carries over the switch). The builder
    # holds Over 9.5 and ignores the first two typings after the switch.
    page.evaluate("stat.value = 'shots'; stat.dispatchEvent(new Event('change')); lastLine = '9.5'; recalc()")
    stale = float(page.evaluate("total.textContent"))           # Tottenham's Over 9.5 shots on target
    _knobs(page, deaf=2)
    rows = _call(page, clock)
    tot = _ladder_rows(rows, "sot", "Tottenham")
    # 2.5 was typed, ignored, typed again (0.5 between, so the box changes),
    # ignored, and typed a third time: only then is its row taken, its own.
    assert [t[2] for t in page.evaluate("TYPED") if t[0] == "sot"][:3] == ["2.5", "0.5", "2.5"]
    assert 2.5 in tot and tot[2.5] != stale
    assert all(v != stale for line, v in tot.items() if line != 9.5)
    assert tot[4.5] == 1.86


def test_a_price_that_lands_late_is_never_the_last_lines(page, _isolated):
    """Total Odds a beat behind the bet text (LATE): each row is still its
    own line's price."""
    _knobs(page, late=150)
    rows = []
    for _ in range(2):
        rows = _call(page, _isolated)
    assert _ladder_rows(rows, "fouls", "Hull")[9.5] == 1.42
    assert _ladder_rows(rows, "fouls", "Tottenham")[9.5] == 1.43
    assert _ladder_rows(rows, "fouls", "Tottenham")[12.5] == 2.84
    for team in ("Hull", "Tottenham"):
        lad = _ladder_rows(rows, "fouls", team)
        fairs = [lad[k] for k in sorted(lad)]
        assert len(set(fairs)) == len(fairs)                    # no line took its neighbour's price


def test_a_game_whose_player_list_names_no_team_gives_no_rows_and_says_so(page, _isolated):
    """10 Dec 2026, Ipswich v Newcastle: players only under BB xFouls. No
    team price, no "match", no sum: skipped, said, tried again later."""
    clock = _isolated
    _knobs(page, no_teams={"Hull v Tottenham": ["fouls"]})
    rows = _call(page, clock)
    assert not [r for r in rows if r["market"] == "fouls"]
    assert "Hull v Tottenham fouls home" in rows.said and "Hull v Tottenham fouls away" in rows.said
    assert "does not name the team" in rows.said
    # The same call went on to the shots on target, which name both teams.
    assert {r["team"] for r in rows if r["market"] == "sot"} == {"Tottenham"}
    assert not any(t[1] == "match" for t in page.evaluate("TYPED"))
    # Held for NO_TEAMS_RETRY_S, then tried again.
    _knobs(page, no_teams={})
    for _ in range(3):
        rows = _call(page, clock)
    assert not [r for r in rows if r["market"] == "fouls"]
    clock["t"] += mod.NO_TEAMS_RETRY_S
    rows = _call(page, clock)
    assert {r["team"] for r in rows if r["market"] == "fouls"} == {"Hull"}


def test_an_unpriced_line_is_skipped_and_two_in_a_row_end_the_ladder(page, _isolated):
    _knobs(page, noprice={"fouls|Hull": [11, 14, 15]})
    rows = _call(page, _isolated)
    hull = _ladder_rows(rows, "fouls", "Hull")
    assert sorted(hull) == [8.5, 9.5, 11.5, 12.5]               # 11 skipped; 14 and 15 end it
    assert [t[2] for t in page.evaluate("TYPED")].count("10.5") == 2     # an unpriced line typed twice


def test_rows_stop_once_the_fairs_are_6600_seconds_old_and_come_back_when_read_again(page, _isolated):
    clock = _isolated
    for _ in range(4):
        _call(page, clock)
    clock["t"] = NOW.timestamp() + mod.FAIR_LIMIT_S - mod.FAIR_MARGIN_S + 1
    page.evaluate("NO_LAND = true")                             # the pull does not land: nothing re-read
    with pytest.raises(saves.BuilderNotReady, match="did not reset"):
        mod.bb_team_stats(page, _Capture())
    rows = _call(page, clock)                                   # the pull is held: rows go, none fresh
    assert rows == [] and "did not land" in rows.said and "not sent" in rows.said
    page.evaluate("NO_LAND = false")
    clock["t"] += mod.PULL_RETRY_S
    rows = _call(page, clock)
    assert {(r["market"], r["team"]) for r in rows} == {("fouls", "Hull")}
    assert rows[0]["fresh_at"] == datetime.fromtimestamp(clock["t"] - 60, LONDON).astimezone(
        ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_a_pull_that_does_not_land_is_tried_again_only_after_the_retry(page, _isolated):
    clock = _isolated
    page.evaluate("NO_LAND = true")
    with pytest.raises(saves.BuilderNotReady):
        mod.bb_team_stats(page, _Capture())
    for _ in range(int(mod.PULL_RETRY_S // 60) - 1):
        clock["t"] += 60
        mod.bb_team_stats(page, _Capture())
    assert page.evaluate("UPDATES") == 1
    clock["t"] += 60
    with pytest.raises(saves.BuilderNotReady):
        mod.bb_team_stats(page, _Capture())
    assert page.evaluate("UPDATES") == 2


def test_a_pull_is_watched_for_a_minute():
    """About 60 MB: a pull can land late, and a late landing taken for a
    failure would be pressed again (a second pull) after PULL_RETRY_S."""
    assert PULL_WAIT_S >= 60


def _fake_time(page, land_after_s=None):
    """The parser's clock and sleep, run fast: each sleep moves the clock on by
    its length. With land_after_s, Update Data's pull lands (the counter reset)
    that long after it was pressed, by this clock."""
    clock = {"t": time.time(), "pressed": None, "landed": False}

    def sleep(s):
        clock["t"] += s
        time.sleep(min(s, 0.01))
        if land_after_s is None or clock["landed"]:
            return
        if clock["pressed"] is None and page.evaluate("UPDATES"):
            clock["pressed"] = clock["t"]
        if clock["pressed"] is not None and clock["t"] - clock["pressed"] >= land_after_s:
            page.evaluate("showAge(2)")
            clock["landed"] = True
    return types.SimpleNamespace(time=lambda: clock["t"], sleep=sleep), clock


def test_a_pull_that_lands_after_40_seconds_is_taken_and_not_pressed_again(page, _isolated, monkeypatch):
    clock = _isolated
    monkeypatch.setattr(mod, "PULL_WAIT_S", PULL_WAIT_S)
    _knobs(page, no_land=True)                                  # only the fake clock lands it
    fake, seen = _fake_time(page, land_after_s=40)
    monkeypatch.setattr(mod, "time", fake)
    rows = _call(page, clock)
    assert seen["landed"] and "data pulled" in rows.said and "did not land" not in rows.said
    assert page.evaluate("UPDATES") == 1
    rows = _call(page, clock)                                   # the next call reads, and does not pull
    assert page.evaluate("UPDATES") == 1
    assert {(r["market"], r["team"]) for r in rows} == {("fouls", "Hull")}


def test_a_total_two_seconds_behind_the_bet_text_is_never_taken_for_the_new_line(page, _isolated, monkeypatch):
    """The bet text names the new line at once; Total Odds still shows the
    previous line's price for 2 s. Unmoved, it is not taken until it has held
    SAME_HOLD_S (3 s), so it is never the previous line's price."""
    clock = _isolated
    monkeypatch.setattr(mod, "STABLE_S", 1.2)
    assert mod.SAME_HOLD_S >= 3
    _knobs(page, late=2000)
    hull = {}
    for _ in range(4):
        hull = _ladder_rows(_call(page, clock), "fouls", "Hull")
        if hull:
            break
    assert sorted(hull) == [n - 0.5 for n in FOULS.at_least]
    assert hull[9.5] == 1.42 and hull[12.5] == 2.77
    page.evaluate("stat.value = 'fouls'")                       # the fake's own price for each line
    own = {n - 0.5: float(page.evaluate(f"price('Hull', {n}).toFixed(2)")) for n in FOULS.at_least}
    assert hull == own


def test_only_the_premier_league_itself_is_chosen_never_premier_league_2():
    assert mod.is_competition("English Premier League (21/21)")
    for label in ("English Premier League 2 - Div 1 (9/9)", "English Premier League", "English Championship (12/12)"):
        assert not mod.is_competition(label)


def test_a_page_left_on_premier_league_2_is_moved_to_the_premier_league(page, _isolated):
    page.evaluate("""() => {
        const o = new Option('English Premier League 2 - Div 9 (3/3)', 'epl2-test');
        comp.insertBefore(o, comp.firstChild); comp.value = 'epl2-test'; }""")
    rows = _call(page, _isolated)
    chosen = [v for what, v in page.evaluate("SELECTS") if what == "competition"]
    assert chosen and all(mod.is_competition(v) for v in chosen)
    assert rows


def test_ten_games_slower_than_an_hour_can_read_lapse_the_furthest_never_the_nearest(page, _isolated):
    """Ten games, 40 ladders, and a call only every 2 minutes (30 an hour):
    the nearest games are read, and read again each hour; the furthest wait,
    said in the status with their count."""
    clock = _isolated
    _within(147)                     # Hull v Tottenham, 19 Dec's five games, 20 Dec's four to 16:30
    rows = _call(page, clock, minutes=2)
    assert "39 ladders left unread for lack of time" in rows.said
    for _ in range(89):                                         # three hours at a call every 2 minutes
        rows = _call(page, clock, minutes=2)
    homes = {r["home"] for r in rows}
    nearest = ["Hull", "Brentford", "Bournemouth", "Leeds", "Man City", "Liverpool"]
    assert set(nearest) <= homes                                # held fresh, read every hour
    assert "Arsenal" not in homes                               # the furthest lapse
    assert "ladders left unread for lack of time" in rows.said


def test_more_ladders_than_an_hour_reads_is_said(page, _isolated):
    _within(0)                                                  # every game listed: 21, 84 ladders
    rows = _call(page, _isolated)
    assert "83 ladders left unread for lack of time" in rows.said
    assert f"more than an hour reads (about {mod.LADDERS_PER_HOUR})" in rows.said


def test_a_builder_not_drawn_is_brought_up_first(chrome, _isolated):
    chrome.set_content(_fake_html(drawn=False))
    rows = mod.bb_team_stats(chrome, _Capture())
    assert chrome.evaluate("UPDATES") == 1 and rows


def test_the_held_rows_survive_a_restart_and_nothing_is_read_again(page, _isolated):
    clock = _isolated
    for _ in range(4):
        before = _call(page, clock)
    mod._JOB.clear()                                            # a restart: read back from the file
    mod._STATE.clear()
    fresh = page.context.browser.new_page()                     # a fresh page
    fresh.set_content(_fake_html())
    rows = _call(fresh, clock)
    assert sorted(map(str, rows)) == sorted(map(str, before))
    assert fresh.evaluate("UPDATES") == 0 and fresh.evaluate("TYPED") == []


def test_a_second_page_is_refused(chrome, page, _isolated):
    mod.bb_team_stats(page, _Capture())
    other = chrome.context.browser.new_page()
    other.set_content(_fake_html())
    with pytest.raises(saves.BuilderNotReady, match="another page"):
        mod.bb_team_stats(other, _Capture())


def test_a_logged_out_page_says_so(chrome, _isolated):
    chrome.set_content("<html><body><h1>How it works</h1></body></html>")
    with pytest.raises(saves.BuilderNotReady, match="logged out"):
        mod.bb_team_stats(chrome, _Capture())
    chrome.set_content("<html><body><input type=password></body></html>")
    with pytest.raises(saves.BuilderNotReady, match="sign-in form"):
        mod.bb_team_stats(chrome, _Capture())


def test_no_game_in_the_window_rests(page, _isolated):
    from scraper.rest import Rest
    clock = _isolated
    clock["t"] = datetime(2026, 12, 14, 20, 30, tzinfo=LONDON).timestamp()   # Hull v Tottenham under way
    with pytest.raises(Rest) as rest:
        mod.bb_team_stats(page, _Capture())
    assert "Brentford v Newcastle" in rest.value.why
    assert rest.value.until == min(datetime(2026, 12, 19, 12, 30, tzinfo=LONDON).timestamp() - 48 * 3600,
                                   clock["t"] + behaviour.get("games.look_again_s"))


def test_an_hour_of_six_games(page, _isolated):
    """LOAD: six games in the window, a call a minute for an hour. Every
    item is read once, nearest kick-off first; one pull; then nothing
    touched. Counted: the actions on Bookie Bashing's page."""
    clock = _isolated
    _within(124)                     # Hull v Tottenham and the five games of 19 Dec up to 17:30
    seen, rows = [], []
    for _ in range(60):
        rows = _call(page, clock)
        seen.append({(r["home"], r["market"], r["side"]) for r in rows})
    games = {r["home"] for r in rows}
    assert len(games) == 6 and len({(r["home"], r["market"], r["side"]) for r in rows}) == 24
    # One ladder a call: the 24th call holds all 24.
    assert [len(s) for s in seen[:24]] == list(range(1, 25)) and all(len(s) == 24 for s in seen[24:])
    # Nearest kick-off first.
    order = [next(iter(b - a)) for a, b in zip([set()] + seen[:23], seen[:24])]
    assert [o[0] for o in order[:4]] == ["Hull"] * 4 and [o[0] for o in order[4:8]] == ["Brentford"] * 4
    updates, selects, typed = page.evaluate("UPDATES"), page.evaluate("SELECTS"), page.evaluate("TYPED")
    clicks = [p for p in page.evaluate("PRESSED") if p == "line box"]
    assert updates == 1
    assert len(selects) <= 24 * 3 + 6                           # team each ladder; stat and game when they change
    assert len(typed) <= 24 * 13 * 2
    assert len(clicks) <= 24                                    # the line box, once a ladder at most
    print(f"\nan hour, six games: {updates} pull, {len(selects)} selects, {len(typed)} lines typed, "
          f"{len(clicks)} clicks into the line box")
    # The next hour starts with one pull and reads them all again.
    rows = _call(page, clock)
    assert page.evaluate("UPDATES") == 2


def test_the_job_file_is_cleaned_on_read(_isolated, tmp_path):
    raw = {"games_at": "x", "pull_failed_at": 5, "games": [HULL_TOT, {"home": 1}],
           "holds": {"a|b|c|d": {"until": 9, "why": "w"}, "bad": 3},
           "items": {"k": {"fresh_at": 1.0, "kickoff": "2026-12-14T20:00:00Z",
                           "rows": [{"market": "fouls", "home": "Hull", "away": "Tottenham",
                                     "kickoff": "2026-12-14T20:00:00Z", "team": "Hull", "side": "home",
                                     "line": 9.5, "over": 1.42},
                                    {"market": "corners", "home": "Hull"}]},
                     "bad": {"fresh_at": "x"}}}
    got = mod._clean_job(raw)
    assert got["games"] == [HULL_TOT] and "games_at" not in got and got["pull_failed_at"] == 5.0
    assert list(got["holds"]) == ["a|b|c|d"]
    assert list(got["items"]) == ["k"] and len(got["items"]["k"]["rows"]) == 1
    assert mod._clean_job("nonsense") == {"items": {}, "holds": {}, "games": []}
