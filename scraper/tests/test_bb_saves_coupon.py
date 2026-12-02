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
def _defaults(tmp_path_factory, monkeypatch):
    """Every test on the default settings, with its own data dir for the
    job's clocks; no page's or job's state left over."""
    behaviour.load(tmp_path_factory.mktemp("no-overrides"))
    monkeypatch.setenv("SCRAPER_DATA_DIR", str(tmp_path_factory.mktemp("data")))
    mod._STATE.clear()
    mod._JOB.clear()
    yield
    mod._STATE.clear()
    mod._JOB.clear()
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
    assert e.value.until == nxt - 12 * 3600                     # 12 hours before Hull v Nottm Forest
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


def test_every_game_hidden_keeps_the_page_and_does_not_rest():
    page = _table().replace("0 Games", "5 Games").replace("0 games hidden", "5 games hidden")
    rows = mod.read(page, AT_2118, 72, may_rest=True)
    assert rows == []
    assert "every game on the coupon is hidden (no odds): 5; the page is kept for the next Update Data" \
        in rows.said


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
    # Signed out with the tool and its table still drawn: a password box anywhere is a logout.
    with pytest.raises(mod.CouponNotReady, match="logged out of Bookie Bashing"):
        mod.read(_html("keeper_saves.html").replace("</body>", '<input type="password"></body>'), AT_2118, 72)


# --- the later real pages (1 Dec 2026, 22:07 to 22:30) ----------------------------
def test_a_reloaded_page_has_lost_the_coupon_and_its_games():
    f = mod.facts(_html("after_reload.html"))
    assert f["tool"] and f["games"] is None and f["table"] is None and f["presets"] == []
    assert f["dot"] == "red"
    assert "2: Select Games" not in _html("after_reload.html")
    assert mod.read(_html("after_reload.html"), AT_2118, 72).said.startswith("the coupon lacks Home 3 Saves")


def test_a_second_competition_added_once_its_all_is_chosen():
    f = mod.facts(_html("two_leagues.html"))
    assert (f["games"], f["hidden"], len(f["table"])) == (36, 22, 224)
    at = datetime(2026, 12, 1, 22, 18, tzinfo=LONDON)
    by = _by(mod.read(_html("two_leagues.html"), at, 72))
    assert by[("Real Sociedad", "away", 2.5)]["kickoff"] == "2026-12-02T18:00:00Z"
    assert by[("Real Sociedad", "away", 2.5)]["team"] == "Real Madrid"
    assert ("Barcelona", "home", 2.5) in by and ("Alaves", "home", 2.5) in by       # "20:00 Fri", inside 72 h
    assert ("Hull", "home", 2.5) in by
    assert not any(home == "Racing Santander" for home, _s, _l in by)                # "13:00 Sat": outside


def test_the_data_dot_goes_green_after_update_data_and_the_table_stays():
    before, one, eleven = (mod.facts(_html(n)) for n in
                           ("update_before.html", "update_1s_after.html", "update_11s_after.html"))
    assert (before["dot"], one["dot"], eleven["dot"]) == ("red", "red", "green")
    assert len(before["table"]) == len(one["table"]) == len(eleven["table"]) == 224
    assert "Up to date" in _html("update_11s_after.html")
    assert mod.facts(_html("two_leagues.html"))["dot"] == "amber"                    # 4 minutes after a load


# --- the day a relative kickoff is read against -------------------------------------
def test_a_table_drawn_before_midnight_and_read_after_skips_its_relative_kickoffs():
    drawn = datetime(2026, 12, 1, 23, 50, tzinfo=LONDON)
    read_at = datetime(2026, 12, 2, 0, 10, tzinfo=LONDON)
    page = _table(("A v B", "Home 3 Saves Home", "19:30 tomorrow", "2.00"),
                  ("C v D", "Home 3 Saves Home", "20:00 Thu", "2.00"),
                  ("E v F", "Home 3 Saves Home", "15:00 3 Dec", "2.00"))
    rows = mod.read(page, read_at, 72, drawn=drawn)
    assert [(r["home"], r["kickoff"]) for r in rows] == [("E", "2026-12-03T15:00:00Z")]
    assert "2 with a kickoff relative to a table drawn on an earlier day" in rows.said
    # Read the same night it was drawn, "tomorrow" is the 2nd, as the page meant it.
    rows = mod.read(page, datetime(2026, 12, 1, 23, 55, tzinfo=LONDON), 72, drawn=drawn)
    assert {(r["home"], r["kickoff"]) for r in rows} == {("A", "2026-12-02T19:30:00Z"),
                                                       ("C", "2026-12-03T20:00:00Z"),
                                                       ("E", "2026-12-03T15:00:00Z")}
    assert mod.parse_kickoff("19:30 tomorrow", drawn) == "2026-12-02T19:30:00Z"
    assert mod.relative("20:00") and mod.relative("20:00 Thu") and not mod.relative("15:00 3 Dec")


# --- fresh fairs only --------------------------------------------------------------
def test_fairs_are_handed_over_only_while_fresh_each_with_when_it_was_made():
    t = AT_2118.timestamp()
    said = []
    assert mod.fresh([{"home": "A"}], None, t, said) == []
    assert said[-1] == "fairs not refreshed on this page yet: no rows handed over"
    made = t - 6600
    assert mod.fresh([{"home": "A"}], made, t, said) == [{"home": "A", "fresh_at": "2026-12-01T19:28:00Z"}]
    assert said[-1] == "fairs from 19:28, 110 min old"
    assert mod.fresh([{"home": "A"}], made - 1, t, said) == []
    assert said[-1] == "fairs not refreshed since 19:27: no rows handed over"
    assert mod.max_fair_age() == 6600 < 2 * 3600                  # inside Render's FAIR_MAX_AGE_S
    top = behaviour.setting("bb.coupon_update_every_s").hi
    assert top + 20 * 60 <= mod.max_fair_age()                     # a refresh has time to land
    assert behaviour.get("bb.coupon_update_every_s") == 3600


def test_a_job_file_of_the_wrong_types_is_taken_as_absent():
    assert mod._clean_job({"pressed_at": None, "refresh_at": "yesterday", "coupon_at": True,
                           "press_failed": "no", "coupon_failed": 1, "empty": -1}) == {}
    assert mod._clean_job({"pressed_at": 5, "press_failed": False, "empty": 2}) == \
        {"pressed_at": 5.0, "press_failed": False, "empty": 2}
    assert mod._clean_job(["not", "a", "dict"]) == {}
    job = {"pressed_at": 2_000_000_000.0, "refresh_at": float("nan")}
    assert mod._at(job, "pressed_at", 1_900_000_000.0) is None      # in the future: blocks nothing
    assert mod._at(job, "refresh_at", 1_900_000_000.0) is None
    assert mod._gap_ok(job, "pressed_at", 300, 1_900_000_000.0) is None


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
# competition chosen, and shows empty after the next), COUPON_STICKS
# (choosing a coupon does not take). The data dot starts amber, as on a page
# just loaded. Update Data turns it amber at once and green after UPDATE_MS,
# and leaves the table as it is (as seen at 22:30); NEVER_GREEN: it never goes
# green; DOT_STAYS: the press leaves the dot as it was. It records CLICKS (the
# text of every button pressed), UPDATES (Update Data presses), ADDED
# (competitions added), and ACTIONS (every change, input, key and mouse press
# on the page: what a select, typing or a click does).
FAKE = r"""<html><head><title>Betbuilder Coupon</title></head><body>
<nav class="navbar-brand"><div class="navbar-item"><a class="button is-small"><span id="dot" class="dg-update-dot dg-update-dot--amber"></span><span id="dotsays">Update data</span></a></div></nav>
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
  "German Bundesliga 2": [["Mainz", "Koln", "19:30 tomorrow", false]]};
var CONFIRM_CLEAR = false, DAY_FIRST_ONLY = true, UPDATE_MS = 300, NEVER_GREEN = false, COUPON_STICKS = false;
var DOT_STAYS = false;
var CLICKS = [], UPDATES = 0, ADDED = [], CHOSEN = 0, ON = [], BUMP = 0, ACTIONS = [];
document.addEventListener('click', e => { const b = e.target.closest('button, a'); if (b) CLICKS.push(b.textContent.trim()); }, true);
for (const kind of ['change', 'input', 'keydown', 'mousedown'])
  document.addEventListener(kind, e => ACTIONS.push(kind + ':' + (e.target.id || e.target.tagName)), true);
var PRESETS = {"Keeper saves": [3,4,5,6,7,8,9,10].map(n => "Home " + n + " Saves"),
                 "Home 3 Saves": ["Home 3 Saves", "Away 3 Saves"], "GG No Draw": ["GG", "No Draw"]};
function setup() {
  const c = document.getElementById('coupon');
  c.innerHTML = COUPONS.map(x => '<option>' + x + '</option>').join('');
  c.selectedIndex = START;
  c.onchange = () => { if (COUPON_STICKS) c.selectedIndex = START; panel(); };
  panel();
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
    document.getElementById('add').onclick = () => add();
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
var add = function () {
  const day = document.getElementById('day'), comp = document.getElementById('comp');
  if (day.selectedIndex < 0) return;                   // nothing chosen: nothing added (as seen)
  const name = comp.value.replace(/ \(.*$/, '');
  if (!day.value.startsWith('all (')) return;
  ADDED.push(name);
  for (const g of GAMES[name]) if (!ON.some(o => o[0] === g[0])) ON.push(g);
  draw();
};
function fair(n, side, g) {
  const s = ([...g[0] + g[1]].reduce((a, c) => a + c.charCodeAt(0), 0) % 13) / 20 + 0.3 + (side === 'Home' ? 0.1 : 0);
  return (1 + Math.pow(n - 2, 2) * s + BUMP).toFixed(2);
}
function dot(colour) {
  document.getElementById('dot').className = 'dg-update-dot dg-update-dot--' + colour;
  document.getElementById('dotsays').textContent = colour === 'green' ? 'Up to date' : 'Update data';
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
    (rows ? '<table class="table"><thead><tr><th>x</th><th>Event</th><th>Bet</th><th>Kickoff</th><th>Back Odds</th><th>Fair</th>' +
    '<th>EV %</th><th>Bookmaker</th><th>Group</th><th>Tracker</th></tr></thead><tbody>' + rows + '</tbody></table>' : '');
  document.getElementById('clear').onclick = () => { if (CONFIRM_CLEAR && !confirm('Clear the games?')) return; ON = []; draw(); };
  document.getElementById('upd').onclick = () => {
    UPDATES += 1;
    if (DOT_STAYS) return;                             // the dot as it was: no proof either way
    dot('amber');                                      // pulling (seen red a second after the press)
    if (!NEVER_GREEN) setTimeout(() => { BUMP += 0.01; dot('green'); }, UPDATE_MS);
  };
}
setup();
</script></body></html>"""




class _Capture:
    last_activity = 0.0


@pytest.fixture
def fast(tmp_path, monkeypatch):
    """Quick clicks (the pacing is browser.click's own, tested elsewhere) and
    short waits."""
    for key, value in (("click.before_move_ms", (0, 10)), ("click.before_press_ms", (0, 10)),
                       ("click.move_steps", (1, 2)), ("click.press_ms", (0, 10))):
        behaviour.set_(tmp_path, key, value)
    behaviour.load(tmp_path)
    for name, s in (("UPDATE_WAIT_S", 3.0), ("COUPONS_WAIT_S", 0.5), ("ADD_WAIT_S", 1.0),
                    ("CLEAR_WAIT_S", 1.0), ("LIST_WAIT_S", 1.0), ("TABLE_WAIT_S", 1.0)):
        monkeypatch.setattr(mod, name, s)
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


class _Clock:
    """The parser's clock (the job's and the page's times, the kickoffs and
    the window), moved by hand: a test's hour takes seconds."""
    def __init__(self, at: datetime):
        self.t = at.timestamp()

    def __call__(self) -> float:
        return self.t

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.t, LONDON)

    def tick(self, s: float = 60):
        self.t += s


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    c = _Clock(AT_2118)
    monkeypatch.setattr(mod, "_clock", c)
    monkeypatch.setattr(mod, "_now", c.now)
    return c


def _knobs(page, **knobs):
    for name, value in knobs.items():
        page.evaluate(f"v => {{ {name.upper()} = v; }}", value)


def _start(page, **knobs):
    """Set the knobs and draw the page again from them."""
    _knobs(page, **knobs)
    page.evaluate("setup()")


def _forbidden(page) -> list[str]:
    return [c for c in page.evaluate("CLICKS") if c not in mod.PRESSED]


def _acts(page) -> int:
    """What has been done to the page: every button pressed and every change
    to a select or box."""
    return len(page.evaluate("CLICKS")) + len([a for a in page.evaluate("ACTIONS") if a.startswith("change")])


def _run(page, cap=None):
    return mod.bb_saves_coupon(page, cap or _Capture())


def _new_page(page):
    """What a reload, a recycle or a restart leaves: the page drawn afresh
    (no coupon, no games, the dot amber) and, as for a new page object, no
    page state."""
    page.set_content(FAKE)
    mod._STATE.clear()


def _due(clock):
    """On to the next refresh."""
    clock.tick(behaviour.get("bb.coupon_update_every_s"))


def test_a_fresh_page_is_built_and_refreshed_before_any_row(page):
    """The coupon; a competition, for the Update Data button; the press, the
    dot seen not green then green; Clear Games; every competition again; the
    table drawn: only then are the fairs fresh, from the press."""
    cap = _Capture()
    rows = _run(page, cap)
    assert page.locator("#coupon").input_value() == "Keeper saves"
    assert 'selected the coupon "Keeper saves" (it showed "Create New")' in rows.said
    assert page.evaluate("ADDED") == ["English Premier League", "English Premier League", "Spanish La Liga",
                                      "Italian Serie A"]
    clicks = page.evaluate("CLICKS")
    assert clicks.index("Update Data") < clicks.index("Clear Games") < len(clicks) - 1
    assert page.evaluate("UPDATES") == 1 and "did not raise" not in rows.said
    assert "fairs from 21:18, 0 min old" in rows.said and cap.last_activity > 0
    by = _by(rows)
    assert by[("Hull", "away", 2.5)] == {"home": "Hull", "away": "Nottm Forest", "kickoff": "2026-12-02T19:30:00Z",
                                        "team": "Nottm Forest", "side": "away", "line": 2.5,
                                        "over": by[("Hull", "away", 2.5)]["over"],
                                        "fresh_at": "2026-12-01T21:18:00Z"}
    assert by[("Getafe", "home", 9.5)]["team"] == "Getafe"
    assert by[("Lecce", "away", 4.5)]["kickoff"] == "2026-12-03T19:45:00Z"
    # Bundesliga 2 (listed on the real page, 1 Dec 2026) is not "German Bundesliga"
    assert not any(r["home"] == "Mainz" for r in rows)                  # not in COMPETITIONS
    assert len(rows) == 5 * 8 * 2              # 5 priced games x 8 N x 2 keepers; Leeds and Betis hidden
    assert _forbidden(page) == []


def test_calls_between_refreshes_touch_nothing_and_hand_over_the_rows(page, clock):
    """Callum's prime target, the load on Bookie Bashing: between refreshes a
    call presses, selects and types nothing, and still hands over every row,
    with the same fresh_at."""
    first = _run(page)
    acts, all_actions = _acts(page), len(page.evaluate("ACTIONS"))
    for _ in range(59):                          # to 22:17, inside the hour
        clock.tick(60)
        rows = _run(page)
        assert sorted(rows, key=str) == sorted(first, key=str)
    assert _acts(page) == acts and len(page.evaluate("ACTIONS")) == all_actions
    assert page.evaluate("UPDATES") == 1 and "fairs from 21:18, 59 min old" in rows.said


def test_a_refresh_every_interval_presses_clears_and_adds_again(page, clock, fast):
    _run(page)
    _due(clock)
    before = _acts(page)
    rows = _run(page)
    assert page.evaluate("UPDATES") == 2 and "fairs from 22:18, 0 min old" in rows.said
    assert rows[0]["fresh_at"] == "2026-12-01T22:18:00Z"
    assert _acts(page) - before <= 11                     # press, clear, 3 x (competition, all, add)
    behaviour.set_(fast, "bb.coupon_update_every_s", 600)
    behaviour.load(fast)
    clock.tick(600)
    _run(page)
    assert page.evaluate("UPDATES") == 3


def test_a_press_that_never_turns_the_dot_green_refreshes_nothing(page, clock):
    _knobs(page, never_green=True)
    rows = _run(page)
    assert page.evaluate("UPDATES") == 1 and rows == []
    assert '"Update Data" pressed: waiting for the data dot to go green' in rows.said
    assert "fairs not refreshed on this page yet" in rows.said
    assert "Clear Games" not in page.evaluate("CLICKS")             # nothing cleared on no proof
    clock.tick(mod.CONFIRM_S + 60)
    rows = _run(page)
    assert '"Update Data" pressed at 21:18: the data dot was not seen to go from not green to green ' \
           '(it is amber); nothing refreshed' in rows.said
    assert rows == [] and page.evaluate("UPDATES") == 1
    clock.tick(mod.PRESS_RETRY_S - mod.CONFIRM_S - 60)
    _run(page)
    assert page.evaluate("UPDATES") == 2


def test_a_dot_green_before_the_press_that_stays_green_is_no_proof(page, clock):
    assert len(_run(page)) == 80                  # the dot green after this refresh
    _knobs(page, dot_stays=True)
    _due(clock)
    rows = _run(page)
    assert page.evaluate("UPDATES") == 2 and len(rows) == 80        # the old fairs, still fresh enough
    assert "fairs from 21:18, 60 min old" in rows.said
    clock.tick(mod.CONFIRM_S + 60)
    rows = _run(page)
    assert "was not seen to go from not green to green (it is green)" in rows.said
    clock.tick(mod.max_fair_age() - 3600 - mod.CONFIRM_S - 60 + 1)
    rows = _run(page)
    assert rows == [] and "fairs not refreshed since 21:18: no rows handed over" in rows.said


def test_a_green_seen_on_the_next_call_still_counts_from_the_press(page, clock, monkeypatch):
    monkeypatch.setattr(mod, "UPDATE_WAIT_S", 0.0)                # the dot not watched long enough
    rows = _run(page)
    assert rows == [] and "waiting for the data dot to go green" in rows.said
    page.wait_for_timeout(400)
    clock.tick(60)
    rows = _run(page)
    assert len(rows) == 80 and "fairs from 21:18, 1 min old" in rows.said


def test_a_lost_login_with_the_table_still_drawn_is_said(page):
    assert len(_run(page)) == 80
    page.evaluate("document.body.insertAdjacentHTML('beforeend', '<form><input type=password></form>')")
    cap = _Capture()
    with pytest.raises(mod.CouponNotReady, match="logged out of Bookie Bashing: a sign-in form is showing"):
        _run(page, cap)
    assert cap.last_activity > 0                    # kept, for now: FAIL_RELOAD_S


def test_the_right_coupon_already_selected_is_left_alone(page):
    _start(page, start=3)
    rows = _run(page)
    assert "selected the coupon" not in rows.said and len(rows) == 80
    assert "change:coupon" not in page.evaluate("ACTIONS")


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


def test_games_loaded_by_someone_else_are_refreshed_with_no_bootstrap(page):
    page.evaluate("ON = [GAMES['German Bundesliga 2'][0]]; draw()")       # on the page before the parser
    rows = _run(page)
    assert page.evaluate("CLICKS")[0] == "Update Data"                 # the button is there: no bootstrap
    assert not any(r["home"] == "Mainz" for r in rows) and len(rows) == 80


def test_a_second_competition_is_chosen_with_its_all_on_the_real_page(page):
    """Fact b on the real markup (22:13, La Liga chosen after the Premier
    League, Select Date/Game showing nothing): the parser finds both
    selects, the competition by name and its "all (17)"."""
    page.set_content(_html("la_liga_chosen.html"))
    selects = mod._field(page, "Add Games").locator("select")
    assert selects.count() == 2
    page.evaluate("() => { const s = document.querySelectorAll('select'); "
                  "for (const x of s) if (x.options[0] && x.options[0].text === 'all (17)') x.selectedIndex = -1; }")
    assert mod._selected(selects.nth(1)) == ""
    assert mod._competition(selects.nth(0), "Spanish La Liga") == "Spanish La Liga (16/17)"
    assert mod._select_prefix(selects.nth(1), "all (") == "all (17)"
    assert mod._selected(selects.nth(1)) == "all (17)"
    assert mod._field(page, "Select Coupon").locator("select").count() == 1


def test_a_reload_costs_a_bounded_rebuild_and_the_job_clocks_survive_it(page, clock):
    """A reload (or recycle, or a restart: the job's clocks are read back
    from disk) loses the coupon and the games (fact a). The rebuild is the
    coupon, a bootstrap competition and a refresh; the bootstrap is not
    repeated within ADD_RETRY_S however often the page is lost."""
    _run(page)
    clock.tick(120)
    _new_page(page)
    mod._JOB.clear()                                 # a restart: read back from the file
    rows = _run(page)
    assert rows == [] and "no games on the coupon; the next adding is after 21:28" in rows.said
    assert page.evaluate("ADDED") == []
    clock.tick(mod.ADD_RETRY_S)
    before = _acts(page)
    rows = _run(page)
    assert len(rows) == 80 and page.evaluate("UPDATES") == 1 and "fairs from 21:30" in rows.said
    # The coupon (1), the bootstrap (2: the first competition shows its "all"), the refresh (11).
    assert _acts(page) - before <= 1 + 3 + 11


def test_after_midnight_the_games_are_refreshed_and_read_as_today(page, clock):
    clock.t = datetime(2026, 12, 1, 23, 50, tzinfo=LONDON).timestamp()
    rows = _run(page)
    assert _by(rows)[("Hull", "home", 2.5)]["kickoff"] == "2026-12-02T19:30:00Z"     # "19:30 tomorrow"
    clock.t = datetime(2026, 12, 2, 0, 10, tzinfo=LONDON).timestamp()
    _knobs(page, games={"English Premier League": [["Hull", "Nottm Forest", "19:30", False]],
                        "Spanish La Liga": [], "Italian Serie A": []})
    rows = _run(page)
    assert page.evaluate("UPDATES") == 2                              # a new day: refreshed
    assert {r["kickoff"] for r in rows} == {"2026-12-02T19:30:00Z"}


def test_adding_across_midnight_starts_the_adding_again_on_the_new_day(page, clock, monkeypatch):
    clock.t = datetime(2026, 12, 1, 23, 58, tzinfo=LONDON).timestamp()
    assert _run(page)                                                 # built and fresh at 23:58
    # A refresh at 23:59 whose adding runs one competition a call, into the new day.
    monkeypatch.setattr(mod, "ADD_NEEDS_S", mod.CALL_BUDGET_S - 2)
    add = mod._add
    monkeypatch.setattr(mod, "_add", lambda *a: (add(*a), time.sleep(2)))
    clock.t = datetime(2026, 12, 1, 23, 59, tzinfo=LONDON).timestamp()
    st = mod._STATE[id(page)]
    st["fresh_at"] -= 3600                                           # due now, on the old day
    mod._JOB["pressed_at"] -= 3600
    added = len(page.evaluate("ADDED"))
    _run(page)                                                       # pressed, cleared, Premier League added
    assert st["refresh"]["stage"] == "add" and st["refresh"]["day"] == "2026-12-01"
    clock.t = datetime(2026, 12, 2, 0, 0, 30, tzinfo=LONDON).timestamp()
    rows = _run(page)
    assert "midnight passed while the games were being added: adding them all again" in rows.said
    for _ in range(len(mod.COMPETITIONS) + 2):                       # one competition a call
        if not mod._STATE[id(page)].get("refresh"):
            break
        clock.tick(30)
        _run(page)
    assert page.evaluate("ADDED")[added:][-3:] == ["English Premier League", "Spanish La Liga", "Italian Serie A"]
    assert mod._STATE[id(page)]["games_at"] >= datetime(2026, 12, 2, tzinfo=LONDON).timestamp()


def test_a_competition_whose_adding_raises_stays_queued_then_is_left_out(page, clock, monkeypatch):
    real, fails = mod._add, {"n": 0}

    def flaky(page_, name, said):
        if name == "Spanish La Liga" and fails["n"] < fails.get("limit", 1):
            fails["n"] += 1
            raise RuntimeError("the page moved under the pointer - not clicked")
        return real(page_, name, said)
    monkeypatch.setattr(mod, "_add", flaky)
    with pytest.raises(RuntimeError):
        _run(page)
    assert mod._STATE[id(page)]["refresh"]["to_add"][0] == "Spanish La Liga"      # still queued
    clock.tick(60)
    rows = _run(page)
    assert "Getafe" in {r["home"] for r in rows}                     # added on the next call
    _due(clock)
    fails.update(n=0, limit=2)
    with pytest.raises(RuntimeError):
        _run(page)
    clock.tick(60)
    rows = _run(page)
    assert "adding Spanish La Liga failed twice (RuntimeError): left out this time" in rows.said
    assert "Getafe" not in {r["home"] for r in rows} and "Lecce" in {r["home"] for r in rows}


def test_a_coupon_left_empty_rests_and_backs_off(page, clock):
    page.evaluate("add = () => {}")        # "Add Game(s)" adds nothing at all
    with pytest.raises(Rest) as e:
        _run(page)
    assert e.value.until == clock.t + mod.EMPTY_REST_S
    assert e.value.why.startswith("no games on the coupon after adding its 10 competitions (1 time running")
    assert id(page) not in mod._STATE
    clock.tick(mod.EMPTY_REST_S)
    _new_page(page)
    page.evaluate("add = () => {}")
    mod._JOB.clear()                                 # read back from disk
    with pytest.raises(Rest) as e:
        _run(page)
    assert e.value.until == clock.t + 2 * mod.EMPTY_REST_S and "(2 times running" in e.value.why


def test_a_clear_that_asks_first_is_dismissed_and_nothing_is_added_on_top(page, clock):
    _run(page)
    _knobs(page, confirm_clear=True)
    _due(clock)
    added = len(page.evaluate("ADDED"))
    rows = _run(page)
    assert '"Clear Games" did not clear the games (7 still listed): nothing added on top of them, ' \
           'nothing refreshed' in rows.said
    assert len(page.evaluate("ADDED")) == added and "fairs from 21:18, 60 min old" in rows.said


def test_the_call_keeps_to_its_budget_and_carries_the_rest(page, clock, monkeypatch):
    monkeypatch.setattr(mod, "CALL_BUDGET_S", 6.0)       # room for one competition, each taking 2 s more
    monkeypatch.setattr(mod, "ADD_NEEDS_S", 4.5)
    add = mod._add
    monkeypatch.setattr(mod, "_add", lambda *a: (add(*a), time.sleep(2)))
    started = time.time()
    rows = _run(page)
    assert time.time() - started < mod.CALL_BUDGET_S + mod.ADD_WAIT_S + 3
    assert page.evaluate("ADDED") == ["English Premier League"] and rows == []
    for _ in range(10):
        clock.tick(30)
        rows = _run(page)
        if rows:
            break
    assert len(rows) == 80
    assert page.evaluate("ADDED") == ["English Premier League", "English Premier League", "Spanish La Liga",
                                      "Italian Serie A"]


def test_no_game_in_the_window_rests_and_drops_the_page_state(page, fast):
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


def test_a_page_failing_half_an_hour_is_let_go_for_a_stale_reload_once_in_that_long(page, clock, monkeypatch):
    monkeypatch.setattr(mod, "DRAW_WAIT_S", 0.0)
    page.set_content("<h1>How it works</h1>")
    marked = []
    for _ in range(40):
        cap = _Capture()
        with pytest.raises(mod.CouponNotReady):
            _run(page, cap)
        marked.append(cap.last_activity > 0)
        clock.tick(60)
    assert marked[:30] == [True] * 30 and marked[30:] == [False] * 10
    _new_page(page)                                     # the runner's stale reload: a new page
    page.set_content("<h1>How it works</h1>")
    for _ in range(30):                                 # its own half hour before it is let go again
        cap = _Capture()
        with pytest.raises(mod.CouponNotReady):
            _run(page, cap)
        assert cap.last_activity > 0
        clock.tick(60)
    # A call that works again marks it and clears the count.
    page.set_content(FAKE)
    cap = _Capture()
    _run(page, cap)
    assert cap.last_activity > 0 and "fail_since" not in mod._STATE[id(page)]


def test_a_second_page_running_the_parser_refuses_and_does_nothing(page, clock):
    _run(page)
    other = page.context.browser.new_page()
    other.set_content(FAKE)
    with pytest.raises(mod.CouponNotReady, match="another page is already running bb_saves_coupon"):
        _run(other)
    assert other.evaluate("CLICKS") == [] and other.evaluate("ACTIONS") == []
    clock.tick(60)
    assert len(_run(page)) == 80                       # the first carries on
    other.close()


def test_a_job_file_of_the_wrong_types_or_a_future_clock_blocks_nothing(page, clock):
    path = mod._job_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"pressed_at": null, "refresh_at": "x", "press_failed": "yes", "empty": -1, '
                    f'"coupon_at": {clock.t + 86400}}}')
    rows = _run(page)
    assert len(rows) == 80
    import json
    saved = json.loads(path.read_text())
    assert saved["pressed_at"] == clock.t and saved["refresh_at"] == clock.t and saved["press_failed"] is False
    assert all(isinstance(v, (int, float, bool)) for v in saved.values())
    path.write_text(json.dumps({"pressed_at": clock.t + 86400}))      # a clock in the future
    mod._JOB.clear()
    _new_page(page)
    clock.tick(mod.ADD_RETRY_S)
    assert len(_run(page)) == 80


def test_every_game_hidden_keeps_the_page_open_and_refreshes_hourly(page, clock):
    _knobs(page, games={"English Premier League": [["Leeds", "Wolves", "15:00 Sat", True]],
                        "Spanish La Liga": [["Betis", "Girona", "15:00 Sun", True]], "Italian Serie A": []})
    for _ in range(60):
        rows = _run(page)
        clock.tick(60)
    assert rows == [] and "every game on the coupon is hidden (no odds): 2" in rows.said
    assert page.evaluate("UPDATES") == 1


# --- the worst an hour can cost, path by path --------------------------------------
def _hour(page, clock, after_first=True):
    """An hour of calls a minute apart; the actions taken in it (after the
    first call, which sets the page up, when `after_first`)."""
    def call():
        try:
            _run(page)
        except Exception:                # the runner takes any failure and calls again a minute on
            pass
    start = _acts(page)
    call()
    if after_first:
        start = _acts(page)
    for _ in range(59):
        clock.tick(60)
        call()
    return _acts(page) - start


def test_worst_hour_steady_state(page, clock):
    assert _hour(page, clock) == 0                          # the first hour after a refresh
    clock.tick(60)
    assert _hour(page, clock, after_first=False) <= 11      # the next, with its refresh


def test_worst_hour_a_press_that_never_turns_green(page, clock):
    _knobs(page, never_green=True)
    assert _hour(page, clock) <= 6


def test_worst_hour_a_clear_that_never_clears(page, clock):
    _run(page)
    _knobs(page, confirm_clear=True)
    _due(clock)
    assert _hour(page, clock, after_first=False) <= 12


def test_worst_hour_a_coupon_that_does_not_take(page, clock):
    _start(page, coupon_sticks=True)
    assert _hour(page, clock, after_first=False) <= 6


def test_worst_hour_the_coupon_missing(page, clock):
    _start(page, coupons=["Create New", "GG No Draw"])
    assert _hour(page, clock, after_first=False) == 0


def test_worst_hour_add_game_adding_nothing(page, clock):
    """Called on through its rest (as a `wake` would): one bootstrap, then
    none until the rest's length has passed."""
    page.evaluate("add = () => {}")
    assert _hour(page, clock, after_first=False) <= 1 + 9


def test_worst_hour_every_game_hidden(page, clock):
    _knobs(page, games={"English Premier League": [["Leeds", "Wolves", "15:00 Sat", True]],
                        "Spanish La Liga": [], "Italian Serie A": []})
    _run(page)
    clock.tick(60)
    assert _hour(page, clock, after_first=False) <= 11


def test_nothing_that_writes_is_pressed_on_any_path(page, clock):
    """Through every path above on one page: only PRESSED, never Delete,
    Save, Remove, Send to tracker, a row's x, Add or the preset toggles."""
    _start(page, start=1)
    _run(page)
    _due(clock)
    _run(page)
    page.locator("#coupon").select_option(index=2)
    clock.tick(mod.COUPON_RETRY_S)
    _run(page)
    clicks = page.evaluate("CLICKS")
    assert set(clicks) <= set(mod.PRESSED) and "Clear Games" in clicks and "Update Data" in clicks


# --- the ten competitions (2 Dec 2026): bb_saves's list, the one definition ------------
TEN = ("English Premier League", "English Football League Cup", "UEFA Champions League", "UEFA Europa League",
       "UEFA Conference League", "English Sky Bet Championship", "Spanish La Liga", "Italian Serie A",
       "German Bundesliga", "French Ligue 1")
# The five of them Option 3's list held on 1 Dec 2026 (la_liga_chosen.html), each with a game
# (made up for the toy model), German Bundesliga 2 beside them as on that list, and an empty one.
FIVE = {"English Premier League": [["Hull", "Nottm Forest", "19:30 tomorrow", False]],
        "English Sky Bet Championship": [["Derby", "Hull City", "19:45 tomorrow", False]],
        "Spanish La Liga": [["Getafe", "Elche", "20:00 tomorrow", False]],
        "Italian Serie A": [["Lecce", "Como", "19:45 Thu", False]],
        "German Bundesliga": [["Mainz", "Koln", "19:30 tomorrow", False]],
        "German Bundesliga 2": [["Paderborn", "Kiel", "18:30 tomorrow", False]],
        "French Ligue 1": []}


def test_the_coupon_adds_bb_saves_ten_competitions_in_its_order_from_one_list():
    import importlib
    bb_saves = importlib.import_module("scraper.parsers.bb_saves")       # the module, not the parser
    assert mod.COMPETITIONS is bb_saves.COMPETITIONS and mod.COMPETITIONS == TEN


def test_the_real_list_names_five_of_the_ten_and_no_other_is_taken_for_one():
    """la_liga_chosen.html (1 Dec 2026): Option 3's list held the Premier League,
    the Championship, La Liga, Serie A and the Bundesliga of the ten, and
    Bundesliga 2, which is not taken for the Bundesliga."""
    labels = {"English Premier League": "English Premier League (19/19)",
              "English Sky Bet Championship": "English Sky Bet Championship (11/12)",
              "Spanish La Liga": "Spanish La Liga (16/17)", "Italian Serie A": "Italian Serie A (13/13)",
              "German Bundesliga": "German Bundesliga (16/18)"}
    p = pytest.importorskip("playwright.sync_api")
    with p.sync_playwright() as pw:
        kw = {"headless": True}
        if os.environ.get("SCRAPER_CHROME_PATH"):
            kw["executable_path"] = os.environ["SCRAPER_CHROME_PATH"]
        b = pw.chromium.launch(**kw)
        pg = b.new_page()
        pg.set_content(_html("la_liga_chosen.html"))
        comp = mod._field(pg, "Add Games").locator("select").nth(0)
        for name in TEN:
            assert mod._competition(comp, name) == labels.get(name), name
        b.close()


def test_a_refresh_over_the_ten_adds_what_is_listed_and_says_the_rest(page, clock):
    """Absent from the list: said, nothing touched. Listed with no games
    ("all (0)"): the competition's select only, said. Neither fails the
    refresh nor rests the coupon while others have games."""
    _start(page, games=FIVE)
    rows = _run(page)
    for _ in range(5):
        if not mod._STATE[id(page)].get("refresh"):
            break
        clock.tick(60)
        rows = _run(page)
    assert page.evaluate("ADDED")[1:] == ["English Premier League", "English Sky Bet Championship",
                                          "Spanish La Liga", "Italian Serie A", "German Bundesliga"]
    assert {r["home"] for r in rows} == {"Hull", "Derby", "Getafe", "Lecce", "Mainz"}   # not Paderborn
    _due(clock)
    before, changes = _acts(page), len([a for a in page.evaluate("ACTIONS") if a == "change:comp"])
    said = []
    for _ in range(6):
        rows = _run(page)
        said.append(rows.said)
        if not mod._STATE[id(page)].get("refresh"):
            break
        clock.tick(60)
    said = " ".join(said)
    for name in ("English Football League Cup", "UEFA Champions League", "UEFA Europa League",
                 "UEFA Conference League"):
        assert f'no competition "{name}" under Add Games' in said
    assert "French Ligue 1 (0/0): no games (all (0)) - not added" in said
    # press, clear, 5 x (competition, all, add), and Ligue 1's select alone
    assert _acts(page) - before <= 2 + 3 * 5 + 1
    assert len([a for a in page.evaluate("ACTIONS") if a == "change:comp"]) - changes == 6
    assert len(rows) == 5 * 8 * 2 and "fairs from 22:" in rows.said


def test_a_first_competition_with_no_games_does_not_rest_the_coupon(page, clock):
    """The bootstrap walks on past a competition listed with no games."""
    _start(page, games={"English Premier League": [], "Spanish La Liga": [["Getafe", "Elche", "20:00 tomorrow",
                                                                           False]]})
    rows = []
    for _ in range(6):
        rows = _run(page)
        if rows:
            break
        clock.tick(60)
    assert {r["home"] for r in rows} == {"Getafe"} and mod._JOB.get("empty", 0) == 0


def test_worst_hour_with_all_ten_listed(page, clock):
    """Every one of the ten listed with games: a refresh is 2 + 3 x 10 actions,
    and an "Add Game(s)" that adds nothing costs one bootstrap over the ten."""
    games = {name: [[f"H{i}", f"A{i}", "19:30 tomorrow", False]] for i, name in enumerate(TEN)}
    _start(page, games=games)
    assert _hour(page, clock) <= 32                  # the first refresh's tail, carried into the hour
    clock.tick(60)
    assert _hour(page, clock, after_first=False) <= 2 + 3 * 10


def test_worst_hour_add_game_adding_nothing_over_the_ten(page, clock):
    games = {name: [[f"H{i}", f"A{i}", "19:30 tomorrow", False]] for i, name in enumerate(TEN)}
    _start(page, games=games)
    page.evaluate("add = () => {}")
    assert _hour(page, clock, after_first=False) <= 1 + 3 * 10
