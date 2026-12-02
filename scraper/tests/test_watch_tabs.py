"""Watch pages (`matches.watch_tabs`, 2 Dec 2026): match pages a matches job
holds open beyond its `max_tabs`, opened like any match page and then never
clicked, so each stays on Paddy's first tab, where the goalkeeper saves keep
refreshing. With a stand-in browser (test_within_hours.py's) and the market-tab
clicks recorded in place of browser.find_tab and the mouse; no page is loaded."""
import dataclasses
import json
import random
import time

import pytest

from scraper import behaviour, config, runner, schedule
from scraper import targets as T
from scraper.tests.test_within_hours import PP, _Ctx, _defaults, _m, _run, _runner, read  # noqa: F401

H = 3600


@pytest.fixture
def clicks(monkeypatch):
    """url -> how many market-tab rounds its page was given. The round is
    what the runner would do (its outcome kept on the tab, the next round
    drawn); nothing is clicked."""
    got: dict[str, int] = {}

    def fake(self, t, tab, now):
        got[tab.url] = got.get(tab.url, 0) + 1
        tab.market_tabs = {name: "loaded" for name in t.matches.market_tabs}
        tab.next_clicks = schedule.next_clicks_at(now)
    monkeypatch.setattr(runner.Runner, "_click_market_tabs", fake)
    return got


def _job(max_tabs=2, watch_tabs=3, listings=(), **kw):
    return config.Target(name="pp", site="paddypower", url=PP + "/epl", stale_min=10_000,
                         parser=None,
                         matches=config.Matches(max_tabs=max_tabs, watch_tabs=watch_tabs,
                                                market_tabs=("Corners", "Cards", "Popular"),
                                                open_gap_min=2, tab_max_hours=24,
                                                listings=listings), **kw)


def _games(ctx, t0, n, first_h=10, url=PP + "/epl", make=_m):
    ctx.listings[url] = [(make(i), f"A{i} v B{i}", t0 + (first_h + i) * H) for i in range(1, n + 1)]


def _kinds(r):
    """(clicked urls, watch urls) open for the job, each in link order."""
    mine = [(k.split(":m:")[1], tab) for k, tab in r.tabs.items() if ":m:" in k]
    return (sorted(u for u, tab in mine if not tab.watch), sorted(u for u, tab in mine if tab.watch))


def _match_loads(r):
    return [u for (u,) in r.guard.db.execute("SELECT url FROM loads ORDER BY ts") if "-v-" in u]


# --- the setting ------------------------------------------------------------
def test_watch_tabs_defaults_to_0_and_is_clamped_0_to_60(tmp_path):
    assert config.Matches().watch_tabs == 0
    f = tmp_path / "t.toml"
    assert config.MAX_WATCH_TABS == 60
    for asked, got in ((None, 0), (0, 0), (25, 25), (60, 60), (61, 60), (-3, 0)):
        line = "" if asked is None else f"watch_tabs = {asked}\n"
        f.write_text('[[target]]\nname="a"\nsite="paddypower"\nurl="https://www.paddypower.com/football/x"\n'
                     f'  [target.matches]\n  max_tabs = 6\n{line}')
        (t,) = config.load_targets(f)
        assert t.matches.watch_tabs == got and t.matches.max_tabs == 6


def test_targets_set_takes_watch_tabs_in_the_matches_table_and_refuses_a_clamped_one(tmp_path):
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp-epl-most", site="paddypower", url=PP + "/epl",
                                matches=config.Matches(max_tabs=6))])
    live = {"link_re": "-v-", "max_tabs": 6, "market_tabs": ["Corners", "Cards", "Popular"],
            "open_gap_min": 4.0, "tab_max_hours": 8.0, "relist_min": 60.0,
            "listings": ["https://www.paddypower.com/football/spanish-la-liga",
                         "https://www.paddypower.com/football/italian-serie-a"]}
    t = T.set(path, "pp-epl-most", matches={**live, "watch_tabs": 10})
    assert t.matches.watch_tabs == 10 and t.matches.max_tabs == 6
    assert t.matches.listings == tuple(live["listings"])
    assert "  watch_tabs = 10\n" in path.read_text()
    assert T.load(path)[0].matches.watch_tabs == 10
    for bad in (61, 2.5, -1):
        with pytest.raises(T.TargetsError, match="matches.watch_tabs"):
            T.set(path, "pp-epl-most", matches={**live, "watch_tabs": bad})
    assert T.load(path)[0].matches.watch_tabs == 10          # nothing written


def test_a_file_with_no_watch_pages_is_written_as_before(tmp_path):
    """watch_tabs = 0 is not written: the file stays what older code wrote and
    reads (the rest of [target.matches] is written in full, as before)."""
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp", site="paddypower", url=PP + "/epl",
                                matches=config.Matches(max_tabs=6))])
    text = path.read_text()
    assert "watch_tabs" not in text and "  max_tabs = 6\n" in text


def test_the_cli_sets_it_with_the_jobs_whole_matches_table(tmp_path, capsys):
    from scraper.__main__ import main
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp-epl-most", site="paddypower", url=PP + "/epl",
                                matches=config.Matches(max_tabs=6))])
    main(["targets", "set", "pp-epl-most", "--file", str(path), "--json", "--matches",
          '{"link_re": "-v-", "max_tabs": 6, "market_tabs": ["Corners", "Cards", "Popular"], '
          '"open_gap_min": 4.0, "tab_max_hours": 8.0, "relist_min": 60.0, "listings": '
          '["https://www.paddypower.com/football/spanish-la-liga", '
          '"https://www.paddypower.com/football/italian-serie-a"], "watch_tabs": 4}'])
    m = json.loads(capsys.readouterr().out)["matches"]
    assert m["watch_tabs"] == 4 and m["max_tabs"] == 6 and len(m["listings"]) == 2


# --- which games get which page -----------------------------------------------
def test_clicked_pages_take_the_first_games_and_watch_pages_the_next(tmp_path, read, clicks):
    random.seed(1)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 7)
    r = _runner(tmp_path, [_job(max_tabs=2, watch_tabs=3)], ctx)
    _run(r, t0, 90)
    clicked, watching = _kinds(r)
    assert clicked == [_m(1), _m(2)]
    assert watching == [_m(3), _m(4), _m(5)]                  # the 6th and 7th wait
    assert set(clicks) == {_m(1), _m(2)}                      # a watch page is never clicked ...
    assert all(clicks[u] >= 3 for u in clicked)               # ... while the clicked ones get their rounds
    assert all(not r.tabs[f"pp:m:{u}"].market_tabs for u in watching)
    # one page per game, each game loaded once to open it (and again only by its recycle)
    loads = _match_loads(r)
    assert set(loads) == {_m(i) for i in range(1, 6)}


def test_watch_pages_follow_the_openers_round_robin_over_competitions(tmp_path, read, clicks):
    random.seed(2)
    t0 = time.time()
    ctx = _Ctx()
    liga = PP + "/liga"
    _games(ctx, t0, 3)
    _games(ctx, t0, 3, url=liga, make=lambda i: f"{liga}/c{i}-v-d{i}")
    r = _runner(tmp_path, [_job(max_tabs=2, watch_tabs=3, listings=(liga,))], ctx)
    end = _run(r, t0, 90)
    clicked, watching = _kinds(r)
    assert clicked == sorted([_m(1), f"{liga}/c1-v-d1"])
    assert watching == sorted([_m(2), f"{liga}/c2-v-d2", _m(3)])
    order = list(dict.fromkeys(_match_loads(r)))
    assert order[:5] == [_m(1), f"{liga}/c1-v-d1", _m(2), f"{liga}/c2-v-d2", _m(3)]
    assert r.status(end)["targets"][0]["detail"].startswith("7 tabs open; match pages: 2 clicked, 3 watch")


def test_watch_pages_keep_the_openers_gap(tmp_path, read, clicks):
    random.seed(3)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 8)
    job = _job(max_tabs=1, watch_tabs=6)
    r = _runner(tmp_path, [job], ctx)
    _run(r, t0, 120)
    firsts, seen = [], set()                                  # each game's first load: its opening
    for ts, u in r.guard.db.execute("SELECT ts, url FROM loads ORDER BY ts"):
        if "-v-" in u and u not in seen:
            seen.add(u)
            firsts.append(ts)
    assert len(firsts) == 7
    gaps = [b - a for a, b in zip(firsts, firsts[1:])]
    assert min(gaps) >= job.matches.open_gap_min * 60      # open_gap_min, whichever kind


def test_with_no_watch_pages_nothing_past_max_tabs_opens(tmp_path, read, clicks):
    random.seed(4)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 6)
    r = _runner(tmp_path, [_job(max_tabs=2, watch_tabs=0)], ctx)
    end = _run(r, t0, 60)
    assert _kinds(r) == ([_m(1), _m(2)], [])
    assert "match pages" not in r.status(end)["targets"][0]["detail"]


def test_a_freed_clicked_slot_promotes_the_next_watch_page_in_place(tmp_path, read, clicks):
    """A clicked page retires (its game kicked off): the next game in the
    opener's order is already open as a watch page, so that page starts being
    clicked where it is - no load - and the freed watch slot opens the next
    game after the gap."""
    random.seed(5)
    t0 = time.time()
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(1), "A1 v B1", t0 + 20 * 60),
                                 *((_m(i), f"A{i} v B{i}", t0 + (10 + i) * H) for i in range(2, 6))]
    r = _runner(tmp_path, [_job(max_tabs=2, watch_tabs=2)], ctx)
    now = _run(r, t0, 15)
    assert _kinds(r) == ([_m(1), _m(2)], [_m(3), _m(4)])
    tab = r.tabs[f"pp:m:{_m(3)}"]
    page, loads = tab.page, len(_match_loads(r))
    while f"pp:m:{_m(1)}" in r.tabs:
        r.tick(now)
        now += 15
    assert not tab.watch and tab.page is page and r.tabs[f"pp:m:{_m(3)}"] is tab
    assert len(_match_loads(r)) == loads                     # promoted without a load
    assert clicks.get(_m(3)) == 1 and tab.next_clicks is not None
    _run(r, now, 10)
    assert _kinds(r) == ([_m(2), _m(3)], [_m(4), _m(5)])
    assert _m(1) not in _match_loads(r)[loads:]               # a retired game is not opened again


def test_a_watch_pages_recycle_reloads_it_without_a_click(tmp_path, read, clicks):
    random.seed(6)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 3)
    r = _runner(tmp_path, [_job(max_tabs=1, watch_tabs=2)], ctx)
    end = _run(r, t0, 15)
    tab = r.tabs[f"pp:m:{_m(3)}"]
    assert tab.watch
    tab.recycle_at = end                                      # worn: due a fresh page
    page = tab.page
    _run(r, end, 5)
    assert tab.page is not page and tab.watch and _m(3) not in clicks


def test_watch_pages_count_as_room_to_load(tmp_path, read, clicks):
    """_wants (who gets a short budget's next load) sees a watch slot as room."""
    random.seed(7)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 5)
    job = _job(max_tabs=1, watch_tabs=1)
    r = _runner(tmp_path, [job], ctx)
    end = t0
    while not _kinds(r)[0]:                                   # until the clicked page is open
        r.tick(end)
        end += 15
    assert _kinds(r) == ([_m(1)], [])
    r.next_open["pp"] = 0.0
    for tab in r.tabs.values():
        tab.recycle_at = tab.due_at = end + 99_999
    assert r._wants(job, end)
    no_watch = dataclasses.replace(job, matches=dataclasses.replace(job.matches, watch_tabs=0))
    assert not r._wants(no_watch, end)


# --- changing the number --------------------------------------------------------
def test_watch_tabs_changes_in_place_and_a_lower_number_closes_the_newest(tmp_path, read, clicks):
    random.seed(8)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 6)
    job = _job(max_tabs=1, watch_tabs=3)
    r = _runner(tmp_path, [job], ctx)
    end = _run(r, t0, 30)
    assert _kinds(r) == ([_m(1)], [_m(2), _m(3), _m(4)])
    pages = {k: tab.page for k, tab in r.tabs.items()}
    fewer = dataclasses.replace(job, matches=dataclasses.replace(job.matches, watch_tabs=1))
    assert runner.reschedule_only(job, fewer)
    loads = len(_match_loads(r))
    r.apply_targets([fewer])
    r.tick(end)
    assert _kinds(r) == ([_m(1)], [_m(2)])                    # the newest two closed, not retired
    assert all(r.tabs[k].page is p for k, p in pages.items() if k in r.tabs)
    assert len(_match_loads(r)) == loads
    more = dataclasses.replace(job, matches=dataclasses.replace(job.matches, watch_tabs=4))
    r.apply_targets([more])
    _run(r, end + 15, 30)
    assert _kinds(r) == ([_m(1)], [_m(2), _m(3), _m(4), _m(5)])


# --- what a watch page reads ------------------------------------------------------
def test_a_watch_page_hands_over_its_saves_and_nothing_is_missed(tmp_path, read, clicks):
    """A watch page never brings in the Corners or Cards markets: pp_most reads
    the saves off its arrival event-page and the polls (the 26 Nov 2026 `ask`
    capture, nothing clicked) and hands those over. No three-way row, no failed
    parse, no alert, and the job's status is a running one."""
    from scraper.tests.test_pp_most import EP, PRICES, SAVES_EP, SAVES_PRICES
    random.seed(9)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 2)
    job = dataclasses.replace(_job(max_tabs=1, watch_tabs=1), parser="pp_most",
                              post="/api/paddy/most-prices")
    r = _runner(tmp_path, [job], ctx)
    end = _run(r, t0, 10)
    tab = r.tabs[f"pp:m:{_m(2)}"]
    assert tab.watch
    for k in [k for k in r.tabs if k != f"pp:m:{_m(2)}"]:
        r.tabs[k].next_parse = end + 99_999                   # only the watch page is read here
    real = time.time()
    tab.capture.first.append((real, "http", EP, SAVES_EP, "first"))
    tab.capture.recent.append((real + 1, "http", PRICES, SAVES_PRICES))
    tab.next_parse = 0.0
    r.tick(end)
    drops = sorted((tmp_path / "hub" / "prices").glob("*.json"))
    assert drops
    rows = json.loads(drops[-1].read_text())["body"]["rows"]
    assert rows and {x["market"] for x in rows} == {"keeper_saves"}
    st = r.status(end)["targets"][0]
    assert st["state"] == "running" and st["alert"] is None and "parser failed" not in st["detail"]
    assert r.rows_posted["pp"] == len(rows)


def test_watch_pages_all_taken_with_games_waiting_is_said_never_silent(tmp_path, read, clicks):
    """Set to the ceiling, the league list decides; whatever the number, a
    game in the window left with no page because every page is taken is said
    in the job's log once and shown in its status, and forgotten when room
    comes back."""
    from scraper import joblog
    random.seed(10)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 5)
    job = _job(max_tabs=1, watch_tabs=2)
    r = _runner(tmp_path, [job], ctx)
    end = _run(r, t0, 30)
    full = "watch_tabs 2 reached: 2 games in the window with no page"
    assert _kinds(r) == ([_m(1)], [_m(2), _m(3)])
    assert full in r.status(end)["targets"][0]["detail"]
    msgs = [x["msg"] for x in joblog.read(tmp_path, "pp", n=500)]
    assert msgs.count(full) == 1
    r.apply_targets([dataclasses.replace(job, matches=dataclasses.replace(job.matches, watch_tabs=60))])
    end = _run(r, end, 30)
    assert _kinds(r) == ([_m(1)], [_m(2), _m(3), _m(4), _m(5)])
    assert "reached" not in r.status(end)["targets"][0]["detail"]


def test_adding_a_league_with_listings_keeps_watch_tabs_and_the_rest(tmp_path):
    """The README's way to add a league: --listings replaces only the
    listings; watch_tabs and the rest of [target.matches] stay."""
    path = tmp_path / "targets.toml"
    liga = "https://www.paddypower.com/football/spanish-la-liga"
    T.save(path, [config.Target(name="pp-epl-most", site="paddypower", url=PP + "/epl",
                                matches=config.Matches(max_tabs=6, watch_tabs=60, listings=(liga,),
                                                       market_tabs=("Corners", "Cards", "Popular")))])
    t = T.set(path, "pp-epl-most", listings=[liga, "https://www.paddypower.com/football/italian-serie-a"])
    assert t.matches.watch_tabs == 60 and t.matches.max_tabs == 6 and len(t.matches.listings) == 2
    assert t.matches.market_tabs == ("Corners", "Cards", "Popular")


# --- a page closed at tab_max_hours (2 Dec 2026) ---------------------------------------
def test_a_page_closed_at_tab_max_hours_opens_again_while_its_game_is_in_the_window(tmp_path, read, clicks):
    """Its game still inside the window, a page closed for its age is not
    retired: the opener opens it again (as the clicked page it was), after
    open_gap_min, through the pacer. Before, it stayed off until the job
    changed or the Scraper restarted."""
    from scraper.tests.test_within_hours import _msgs
    random.seed(11)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 2)
    job = _job(max_tabs=1, watch_tabs=1)
    job = dataclasses.replace(job, matches=dataclasses.replace(job.matches, tab_max_hours=1))
    r = _runner(tmp_path, [job], ctx)
    end = _run(r, t0, 20)
    assert _kinds(r) == ([_m(1)], [_m(2)])
    first = r.tabs[f"pp:m:{_m(1)}"]
    end = _run(r, end, 60)
    assert f"pp:m:{_m(1)}: closed after tab_max_hours, game still in the window" in _msgs(tmp_path)
    assert f"pp:m:{_m(1)}: retired" not in _msgs(tmp_path)
    again = r.tabs.get(f"pp:m:{_m(1)}")
    assert again is not None and again is not first and not again.watch      # a clicked page again
    assert clicks[_m(1)] >= 2 and _m(2) not in clicks
    opens = [ts for ts, u in r.guard.db.execute("SELECT ts, url FROM loads ORDER BY ts")]
    gaps = [b - a for a, b in zip(opens, opens[1:])]
    assert min(gaps) >= behaviour.get("paddypower.load_gap_s")               # the pacer held throughout


def test_with_no_window_a_page_closed_at_tab_max_hours_stays_retired(tmp_path, read, clicks):
    """A job with no window (within_h 0) knows no kick-off, so cannot tell its
    game is still ahead: retired at its age, as before."""
    from scraper.tests.test_within_hours import _msgs
    random.seed(12)
    t0 = time.time()
    ctx = _Ctx()
    _games(ctx, t0, 1)
    job = _job(max_tabs=1, watch_tabs=0, within_h=0)
    job = dataclasses.replace(job, matches=dataclasses.replace(job.matches, tab_max_hours=1))
    r = _runner(tmp_path, [job], ctx)
    _run(r, t0, 90)
    assert f"pp:m:{_m(1)}: retired" in _msgs(tmp_path) and _kinds(r) == ([], [])
