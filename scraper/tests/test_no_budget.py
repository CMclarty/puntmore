"""A job not held by its site's budget (`no_budget`; Callum, 1 Dec 2026, about
the goalkeeper saves: "Do not stop this ever because of budget."). Its loads
and market-tab clicks are never refused for the site's hourly or daily count;
the cool-off, quiet hours, the spacing between loads and the hosts rule still
hold. Its loads are recorded in `loads` as any other and count in the site's
totals, so the other jobs stay limited and `status` tells the truth. Set only
through the targets CLI, applied to the running service in place. No browser:
the stand-in pages of test_pacing.py."""
import dataclasses
import json
import time
from datetime import datetime

import pytest

from scraper import config
from scraper import targets as T
from scraper.__main__ import main
from scraper.alerts import Alerts
from scraper.guard import Guard
from scraper.runner import RESCHEDULE_FIELDS, Runner, reschedule_only
from scraper.status import site_status

from scraper.tests.test_pacing import _Ctx, _Page  # the stand-in browser

PP = "https://www.paddypower.com/football/english-premier-league"
NOON = datetime(2026, 12, 1, 12).timestamp()
LIMITS = {"paddypower": (2, 3), "bookiebashing": (8, 120), "teamcasino": (6, 30), "generic": (60, 400)}


def _guard(tmp_path):
    return Guard(tmp_path / "g.sqlite3", dict(LIMITS), quiet=(1, 7), cooloff_hours=24)


def _spend(g, site, now, n=3):
    for i in range(n):
        g.record_load(site, f"spent{i}", now - 60 - i)


# --- the guard -----------------------------------------------------------------
def test_the_guard_skips_only_the_counts_for_a_job_not_held_by_the_budget(tmp_path):
    g = _guard(tmp_path)
    _spend(g, "paddypower", NOON)
    assert g.can_load("paddypower", NOON) == (False, "hourly budget (2) spent")
    assert g.can_load("paddypower", NOON, budget_applies=False) == (True, "")
    g.record_load("paddypower", "u", NOON - 2 * 3600)                     # today's 3 are spent too
    assert g.can_load("paddypower", NOON + 3600 - 30, budget_applies=False) == (True, "")
    three_am = datetime(2026, 12, 1, 3).timestamp()
    assert g.can_load("paddypower", three_am, budget_applies=False) == (False, "quiet hours")
    g.start_cooloff("paddypower", "HTTP 429", NOON - 10)
    assert g.can_load("paddypower", NOON, budget_applies=False) == (False, "cooling off")


# --- the setting -----------------------------------------------------------------
def test_no_budget_is_off_by_default_and_only_true_or_false():
    t = config._target({"name": "pp", "site": "paddypower", "url": PP})
    assert t.no_budget is False
    assert config._target({"name": "pp", "site": "paddypower", "url": PP, "no_budget": True}).no_budget
    for bad in ("yes", 1, "true", 0):
        with pytest.raises(ValueError, match="no_budget must be true or false"):
            config._target({"name": "pp", "site": "paddypower", "url": PP, "no_budget": bad})


@pytest.mark.parametrize("site,url", [("teamcasino", "https://www.teamcasino.com/x"),
                                      ("generic", "https://tips.example.org/x")])
def test_no_budget_is_only_for_paddy_power_and_bookie_bashing(tmp_path, site, url):
    with pytest.raises(ValueError, match="no_budget is only for paddypower and bookiebashing jobs"):
        config._target({"name": "x", "site": site, "url": url, "no_budget": True})
    assert config._target({"name": "x", "site": site, "url": url, "no_budget": False}).no_budget is False
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="x", site=site, url=url)])
    with pytest.raises(T.TargetsError, match="only for paddypower and bookiebashing"):
        T.set(path, "x", no_budget=True)
    assert config._target({"name": "b", "site": "bookiebashing", "url": "https://www.bookiebashing.net/a",
                           "no_budget": True}).no_budget


def test_the_budget_settings_say_a_no_budget_job_is_not_held_by_them():
    from scraper import behaviour
    for key in ("paddypower.per_hour", "paddypower.per_day", "bookiebashing.per_day"):
        says = behaviour.setting(key).says
        assert "0: none, except a no_budget job, which this never stops" in says


def test_no_budget_round_trips_through_the_file_and_is_written_only_when_on(tmp_path):
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp", site="paddypower", url=PP)])
    assert "no_budget" not in path.read_text()
    T.set(path, "pp", no_budget=True)
    assert "no_budget = true" in path.read_text()
    assert T.get(path, "pp").no_budget is True
    with pytest.raises(T.TargetsError, match="no_budget must be true or false"):
        T.set(path, "pp", no_budget="yes")
    T.set(path, "pp", no_budget=False)
    assert "no_budget" not in path.read_text() and T.get(path, "pp").no_budget is False


@pytest.fixture
def cli(tmp_path, monkeypatch, capsys):
    path = tmp_path / "targets.toml"
    T.save(path, [config.Target(name="pp-epl-most", site="paddypower", url=PP),
                  config.Target(name="bb-saves", site="bookiebashing",
                                url="https://www.bookiebashing.net/tools/betbuilder/", every_min=10)])
    monkeypatch.setenv("SCRAPER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SCRAPER_TARGETS", raising=False)

    def run(*argv):
        code = 0
        try:
            main(["targets", *argv])
        except SystemExit as exc:
            code = exc.code
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_the_cli_turns_it_on_and_off_and_shows_it(cli):
    code, out, _ = cli("set", "pp-epl-most", "--no-budget", "true", "--json")
    assert code == 0 and json.loads(out)["no_budget"] is True
    code, out, _ = cli("set", "bb-saves", "--no-budget", "true")
    assert code == 0 and "no budget" in out.splitlines()[0]
    code, out, _ = cli("show", "pp-epl-most")
    assert code == 0 and any(line.split() == ["no_budget", "True"] for line in out.splitlines())
    code, out, _ = cli("list")
    lines = {line.split()[0]: line for line in out.splitlines()[1:-1]}
    assert "no budget" in lines["pp-epl-most"] and "no budget" in lines["bb-saves"]
    code, out, _ = cli("set", "bb-saves", "--no-budget", "false", "--json")
    assert code == 0 and json.loads(out)["no_budget"] is False
    code, out, _ = cli("list")
    assert "no budget" not in next(x for x in out.splitlines() if x.startswith("bb-saves"))
    code, _, err = cli("set", "bb-saves", "--no-budget", "maybe")
    assert code == 2
    code, out, _ = cli("add", "--name", "pp2", "--site", "paddypower", "--url", PP + "/x",
                       "--no-budget", "true", "--json")
    assert code == 0 and json.loads(out)["no_budget"] is True


def test_an_edit_to_it_is_applied_in_place():
    t = config.Target(name="pp", site="paddypower", url=PP)
    assert "no_budget" in RESCHEDULE_FIELDS
    assert reschedule_only(t, dataclasses.replace(t, no_budget=True))


# --- the runner ------------------------------------------------------------------
class _BBCtx(_Ctx):
    def new_page(self):
        self.n += 1
        return _Page([f"https://www.bookiebashing.net/match/a{i}-v-b{i}" for i in range(3)])


def _runner(tmp_path, targets, ctx=None):
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "profile", channel=None,
                        alert_webhook=None, healthcheck_url=None, capture_mb=1, targets=targets)
    return Runner(s, ctx or _Ctx(), _guard(tmp_path), Alerts(tmp_path / "alerts.log", None),
                  tmp_path / "samples")


def _page(name, no_budget, site="paddypower"):
    url = PP + "/" + name if site == "paddypower" else f"https://www.bookiebashing.net/{name}"
    return config.Target(name=name, site=site, url=url, stale_min=10_000, no_budget=no_budget)


def test_a_job_not_held_by_the_budget_loads_when_the_count_is_spent(tmp_path):
    held, free = _page("held", False), _page("free", True)
    r = _runner(tmp_path, [held, free])
    _spend(r.guard, "paddypower", NOON)
    for i in range(20):                                   # 5 minutes of ticks
        r.tick(NOON + 15 * i)
    assert "free" in r.tabs and "held" not in r.tabs
    assert r.guard.spent("paddypower", NOON + 300) == (4, 4)   # in `loads`, over the 2 an hour
    assert r.guard.requested("paddypower", NOON + 300) == (0, 0)
    pp = next(s for s in site_status(r.guard, NOON + 300) if s["site"] == "paddypower")
    assert (pp["loads_hour"], pp["per_hour"]) == (4, 2)


def test_it_still_keeps_the_spacing_between_loads(tmp_path):
    a, b = _page("a", True), _page("b", True)
    r = _runner(tmp_path, [a, b])
    r.tick(NOON)
    r.tick(NOON + 1)
    assert len(r.tabs) == 1                              # one load; the pacer holds the next
    loads = r.guard.db.execute("SELECT ts FROM loads").fetchall()
    assert len(loads) == 1


def test_it_still_keeps_quiet_hours_and_the_cool_off(tmp_path):
    r = _runner(tmp_path, [_page("free", True)])
    three_am = datetime(2026, 12, 1, 3).timestamp()
    for i in range(10):
        r.tick(three_am + 15 * i)
    assert not r.tabs and r.guard.spent("paddypower", three_am + 200) == (0, 0)
    r.guard.start_cooloff("paddypower", "HTTP 429", NOON - 60)
    for i in range(10):
        r.tick(NOON + 15 * i)
    assert not r.tabs and r.guard.spent("paddypower", NOON + 200) == (0, 0)


def test_a_fetch_job_not_held_by_the_budget_runs(tmp_path, monkeypatch):
    fetch = config.Target(name="bbf", site="bookiebashing", url="https://www.bookiebashing.net/x",
                          mode="fetch", no_budget=True)
    r = _runner(tmp_path, [fetch])
    for i in range(120):
        r.guard.record_load("bookiebashing", "spent", NOON - 60 - i)
    r.tick(NOON)
    assert r.guard.spent("bookiebashing", NOON) == (121, 121)


def _clicker(monkeypatch):
    from scraper import runner as runner_mod
    clicked = []
    monkeypatch.setattr(runner_mod.browser, "find_tab", lambda page, name: (object(), name))
    monkeypatch.setattr(runner_mod.browser, "click", lambda page, loc: clicked.append(page))
    def loaded(page, capture, since, feed, **k):
        # the tab's market list arrives, as a loaded click's does on Paddy's page
        capture._keep("http", "https://apisms.paddypower.com/smspp/event-page/v5?tab=1",
                      '{"attachments": {"events": {"1": {}}, "markets": {}}}')
        return True
    monkeypatch.setattr(runner_mod.browser, "wait_for_feed", loaded)
    monkeypatch.setattr(runner_mod.browser, "read_down", lambda page: None)
    return clicked


def _match_job(name, no_budget, site="paddypower"):
    url = PP if site == "paddypower" else "https://www.bookiebashing.net/list"
    return config.Target(name=name, site=site, url=url, stale_min=10_000, no_budget=no_budget,
                         matches=config.Matches(max_tabs=1, market_tabs=("Saves",)), within_h=0)


def test_market_tabs_are_clicked_when_the_count_is_spent(tmp_path, monkeypatch):
    clicked = _clicker(monkeypatch)
    for no_budget, want in ((True, "loaded"), (False, "not clicked (budget)")):
        d = tmp_path / str(no_budget)
        d.mkdir()
        t = _match_job("pp", no_budget)
        r = _runner(d, [t])
        r.tick(NOON)                                          # the listing
        for i in range(1, 20):
            r.tick(NOON + 15 * i)                             # the first match
        tab = next(tab for k, tab in r.tabs.items() if ":m:" in k)
        _spend(r.guard, "paddypower", NOON + 400, n=5)
        clicked.clear()
        r._open_market_tabs(t, tab, NOON + 400)
        assert tab.market_tabs == {"Saves": want, "Popular": want}
        assert bool(clicked) is no_budget


def test_market_tabs_on_a_site_without_quiet_hours_are_clicked_in_quiet_hours(tmp_path, monkeypatch):
    """Bookie Bashing keeps no quiet hours (bookiebashing.quiet_hours false):
    its market tabs are clicked at 3 am as its pages load then."""
    clicked = _clicker(monkeypatch)
    t = _match_job("bb", False, site="bookiebashing")
    r = _runner(tmp_path, [t], _BBCtx())
    three_am = datetime(2026, 12, 1, 3).timestamp()
    r.tick(three_am)
    for i in range(1, 20):
        r.tick(three_am + 15 * i)
    tab = next(tab for k, tab in r.tabs.items() if ":m:" in k)
    clicked.clear()
    r._open_market_tabs(t, tab, three_am + 400)
    assert tab.market_tabs == {"Saves": "loaded"} and clicked


def test_turning_it_on_keeps_the_open_pages_and_says_so(tmp_path):
    t = _page("pp", False)
    r = _runner(tmp_path, [t])
    r.tick(NOON)
    page = r.tabs["pp"].page
    r.apply_targets([dataclasses.replace(t, no_budget=True)])
    assert r.tabs["pp"].page is page and r.tabs["pp"].target.no_budget is True
    from scraper import joblog
    assert joblog.read(tmp_path, "pp", 1)[0]["msg"] == "not held by the budget now"
    r.apply_targets([t])
    assert r.tabs["pp"].page is page
    assert joblog.read(tmp_path, "pp", 1)[0]["msg"] == "held by the budget again"


def test_status_says_the_job_is_not_held_by_the_budget(tmp_path, monkeypatch, capsys):
    r = _runner(tmp_path, [_page("free", True), _page("held", False)])
    _spend(r.guard, "paddypower", NOON)
    r.tick(NOON)
    body = r.status(NOON)
    entries = {t["name"]: t for t in body["targets"]}
    assert entries["free"]["no_budget"] is True and entries["held"]["no_budget"] is False
    assert "not held by the budget" in entries["free"]["detail"]
    assert "not held by the budget" not in (entries["held"]["detail"] or "")
    (tmp_path / "status.json").write_text(json.dumps(body))
    (tmp_path / "heartbeat").write_text(str(int(time.time())))
    from scraper import __main__ as cli
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "p", channel=None, alert_webhook=None,
                        healthcheck_url=None, capture_mb=1, targets=[])
    monkeypatch.setattr(cli, "_guard", lambda s: r.guard)
    monkeypatch.setattr(cli.time, "time", lambda: NOON + 1)
    cli.status(s)
    out = capsys.readouterr().out
    pp = next(line for line in out.splitlines() if line.startswith("paddypower "))
    assert "loads 4/2 this hour" in pp and "not held by the budget: free" in pp
    assert not any("not held" in line for line in out.splitlines() if line.startswith("bookiebashing"))


class _Timeout(Exception):
    pass


class _DeadCtx(_Ctx):
    """Every page's goto times out (the site down, the network gone)."""
    def new_page(self):
        self.n += 1
        page = _Page([])

        def goto(*a, **k):
            raise _Timeout("Timeout 60000ms exceeded")
        page.goto = goto
        return page


@pytest.mark.parametrize("no_budget", [True, False])
def test_a_failing_load_waits_its_stale_min_before_it_is_tried_again(tmp_path, no_budget):
    """With no count to stop it, a load that fails (a timeout) must not be
    retried at the pacer's rate: it waits the job's stale_min like any reload."""
    import random
    random.seed(7)
    t = config.Target(name="pp", site="paddypower", url=PP, stale_min=20, no_budget=no_budget)
    r = _runner(tmp_path, [t], _DeadCtx())
    r.guard.use({**LIMITS, "paddypower": (600, 14400)}, (0, 0), 24)
    t0 = time.time()
    hours = 4
    for i in range(int(hours * 3600 / 15)):
        r.tick(t0 + 15 * i)
    ts = [x for (x,) in r.guard.db.execute("SELECT ts FROM loads ORDER BY ts")]
    assert len(ts) <= hours * 3 + 1
    assert min(b - a for a, b in zip(ts, ts[1:])) >= 20 * 60


def test_a_block_while_not_held_by_the_budget_cools_off_and_loads_nothing_more(tmp_path, monkeypatch):
    from scraper import runner as runner_mod
    monkeypatch.setattr(runner_mod.browser, "blocked", lambda page, status=None: "HTTP 429")
    r = _runner(tmp_path, [_page("free", True)])
    _spend(r.guard, "paddypower", NOON)
    r.tick(NOON)
    assert r.guard.cooloff_active("paddypower", NOON + 1)
    assert not r.tabs
    n = r.guard.spent("paddypower", NOON + 1)[1]
    assert n == 4                                         # the 3 spent and the one that was refused
    for i in range(1, 4 * 60 * 3):                        # three hours of ticks
        r.tick(NOON + 15 * i)
    assert r.guard.spent("paddypower", NOON + 3 * 3600)[1] <= n
    assert r.guard.db.execute("SELECT COUNT(*) FROM loads WHERE ts > ?", (NOON,)).fetchone()[0] == 0


def test_status_prints_the_site_lines_when_status_json_is_half_written(tmp_path, capsys):
    from scraper import __main__ as cli
    g = Guard(tmp_path / "guard.sqlite3")
    g.record_load("paddypower", "u", time.time())
    (tmp_path / "status.json").write_text('{"at": 1, "targets": [{"name": "pp", "no_bu')
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "p", channel=None, alert_webhook=None,
                        healthcheck_url=None, capture_mb=1, targets=[])
    cli.status(s)
    out = capsys.readouterr().out
    assert any(line.startswith("paddypower ") and "loads 1/" in line for line in out.splitlines())
    assert "status.json" in out and "heartbeat" in out
