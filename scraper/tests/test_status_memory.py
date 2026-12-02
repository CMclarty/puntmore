"""The memory line: the Scraper's, its Playwright driver's and its Chrome's
anonymous memory in status.json and `python -m scraper status` (2 Dec 2026).
The real driver and Chrome are read in test_capture_memory.py."""
import json
import os
import subprocess
import sys
import time

from scraper import config, status
from scraper.guard import Guard


def test_the_line_says_each_part_in_gb():
    line = status.memory_line({"driver_mb": 5120, "chrome_mb": 5222, "chrome_procs": 15,
                               "scraper_mb": 625})
    assert line == ("memory         driver 5.0 GB, Chrome 5.1 GB (15 processes), "
                    "Scraper 0.6 GB (RssAnon)")
    assert status.memory_line(None) == "memory         not reported"      # an older service
    assert status.memory_line({"driver_mb": "x"}) == "memory         not reported"


def test_no_driver_is_none_and_nothing_raises(monkeypatch):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert status.memory(child.pid) is None             # it started no driver
    finally:
        child.kill()
        child.wait()
    assert status.memory(2 ** 30) is None                    # no such process

    def boom(_path):
        raise PermissionError("no /proc")
    monkeypatch.setattr(status.os, "listdir", boom)
    assert status.memory() is None


def test_a_driver_and_what_it_started_are_counted(tmp_path):
    """A stand-in for the driver (its command line names playwright) with a
    child of its own, the stand-in for Chrome."""
    fake = tmp_path / "playwright-driver.py"
    fake.write_text("import subprocess, sys, time\n"
                    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                    "time.sleep(30)\n")
    driver = subprocess.Popen([sys.executable, str(fake)])
    try:
        for _ in range(50):
            mem = status.memory(os.getpid())
            if mem and mem["chrome_procs"]:
                break
            time.sleep(0.1)
        assert mem["chrome_procs"] == 1 and mem["driver_mb"] >= 0 and mem["chrome_mb"] >= 0
        assert mem["scraper_mb"] > 0
    finally:
        subprocess.run(["pkill", "-P", str(driver.pid)])
        driver.kill()
        driver.wait()


def test_the_status_command_prints_the_line(tmp_path, capsys):
    from scraper import __main__ as cli
    Guard(tmp_path / "guard.sqlite3")
    (tmp_path / "status.json").write_text(json.dumps({
        "at": time.time(), "targets_file": None, "targets": [], "sites": [],
        "memory": {"driver_mb": 70, "chrome_mb": 2048, "chrome_procs": 9, "scraper_mb": 300}}))
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "p", channel=None, alert_webhook=None,
                        healthcheck_url=None, capture_mb=1, targets=[])
    cli.status(s)
    out = capsys.readouterr().out
    assert "memory         driver 0.1 GB, Chrome 2.0 GB (9 processes), Scraper 0.3 GB" in out


def test_the_runner_reports_it(tmp_path, monkeypatch):
    from scraper import runner
    from scraper.tests.test_no_budget import NOON, _page, _runner
    monkeypatch.setattr(runner, "memory", lambda: {"driver_mb": 1, "chrome_mb": 2,
                                                   "chrome_procs": 3, "scraper_mb": 4})
    r = _runner(tmp_path, [_page("pp", False)])
    assert r.status(NOON)["memory"] == {"driver_mb": 1, "chrome_mb": 2, "chrome_procs": 3,
                                        "scraper_mb": 4}


# --- what the captures could not do (status.capture_said, Runner._say_capture) ---------------

class _Cap:
    def __init__(self, lost=0, mode="cdp"):
        self.lost, self.mode, self.fallback_why = lost, mode, "AttributeError"


class _Tab:
    def __init__(self, cap):
        self.capture = cap


def test_capture_said_names_lost_bodies_and_the_fallback():
    assert status.capture_said([_Tab(_Cap()), _Tab(_Cap())]) == ""
    assert status.capture_said([_Tab(_Cap(lost=1))]) == "1 response body arrived but not read"
    assert status.capture_said([_Tab(_Cap(lost=2)), _Tab(_Cap(lost=3, mode="playwright"))]) == (
        "5 response bodies arrived but not read; "
        "capture: Playwright's response event on 1 page (no CDP session)")


def test_a_page_heard_through_the_fallback_is_said_in_the_log_and_the_status(tmp_path):
    """A browser with no CDP session: each page it opens is heard through
    Playwright's response event, and the job says so."""
    from scraper import joblog
    from scraper.tests.test_no_budget import NOON, _page, _runner
    from scraper.tests.test_pacing import _Ctx, _Page

    class _NoCdp(_Page):
        @property
        def context(self):
            raise RuntimeError("no CDP here")   # (an AttributeError would reach _Nothing.__getattr__)

    class _Ctx2(_Ctx):
        def new_page(self):
            return _NoCdp(super().new_page().links)

    r = _runner(tmp_path, [_page("pp", False)])
    r.ctx = _Ctx2()
    r.tick(NOON)
    assert r.tabs and all(tab.capture.mode == "playwright" for tab in r.tabs.values())
    said = [e["msg"] for e in joblog.read(tmp_path, "pp", 50)]
    assert any("capture: no CDP session" in m and "Playwright's response event instead" in m
               for m in said)
    detail = {t["name"]: t for t in r.status(NOON)["targets"]}["pp"]["detail"]
    assert "capture: Playwright's response event on 1 page (no CDP session)" in detail
    next(iter(r.tabs.values())).capture.lost = 4
    detail = {t["name"]: t for t in r.status(NOON)["targets"]}["pp"]["detail"]
    assert "4 response bodies arrived but not read" in detail
