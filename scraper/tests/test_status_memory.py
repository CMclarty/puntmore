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
