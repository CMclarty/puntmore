"""A click round's page is read in the same tick (14 Dec 2026): the team SOT
prices a click on Shots brings are the only fresh ones until the next round,
so the page is parsed in the tick of the round, once, and its minute parse
moves on from there. Stand-in browser (test_within_hours.py's): the real
click round runs, its browser calls stood in for; no page is loaded."""
import dataclasses
import random
import time

from scraper import browser, config, runner, schedule
from scraper.tests.test_within_hours import PP, _Ctx, _defaults, _m, _runner, read  # noqa: F401

H = 3600
ROUND_S = 610        # the next round, off the minute parses' 60 s grid


def test_a_click_round_is_parsed_once_in_its_tick_and_the_minute_parse_moves(tmp_path, read, monkeypatch):
    random.seed(7)
    rounds, parses = [], []
    monkeypatch.setattr(browser, "find_tab", lambda p, name: None)    # nothing to press
    monkeypatch.setattr(browser, "visible_tabs", lambda p: [])
    monkeypatch.setattr(schedule, "next_clicks_at", lambda now: now + ROUND_S)
    real = runner.Runner._click_market_tabs

    def counted(self, t, tab, now):
        rounds.append(now)
        real(self, t, tab, now)
    monkeypatch.setattr(runner.Runner, "_click_market_tabs", counted)
    monkeypatch.setitem(runner.PARSERS, "counted", lambda page, cap: parses.append((page.at, clock[0])) or [])
    t0 = time.time()
    clock = [t0]
    ctx = _Ctx()
    ctx.listings[PP + "/epl"] = [(_m(1), "A1 v B1", t0 + 10 * H)]
    job = config.Target(name="pp", site="paddypower", url=PP + "/epl", stale_min=10_000, parser="counted",
                        matches=config.Matches(max_tabs=1, market_tabs=("Shots",), open_gap_min=2,
                                               tab_max_hours=24))
    r = _runner(tmp_path, [job], ctx)
    for i in range(int(14 * 60 / 15)):              # 15 s ticks for 14 minutes
        clock[0] = t0 + 15 * i
        r.tick(clock[0])
    match = [at for url, at in parses if url == _m(1)]    # the match page's parses, not the listing's
    assert len(rounds) == 2
    first, second = rounds
    assert second - first >= ROUND_S
    in_round_tick = [p for p in match if p == second]
    assert len(in_round_tick) == 1                   # parsed once in the round's tick
    before = max(p for p in match if p < second)
    after = sorted(p for p in match if p > second)
    assert second - before < 60                      # not a minute parse that fell due anyway
    assert after[0] - second >= runner.PARSE_EVERY_S  # the minute parse moved on from the round
