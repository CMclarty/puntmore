"""The unit, the env template, the Hub updater and the status command."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from dogsreader import __main__ as cli
from dogsreader import config, reader

PKG = Path(config.__file__).resolve().parent
UNIT = PKG / "deploy" / "puntmore-dogsreader.service"


def test_the_unit_runs_the_reader_on_the_scrapers_screen_not_the_desktop():
    text = UNIT.read_text()
    assert "ExecStart=%h/.venvs/puntmore/bin/python -m dogsreader run" in text
    assert "After=puntmore-screen.service" in text and "Requires=puntmore-screen.service" in text
    assert "EnvironmentFile=%t/puntmore-screen.env" in text
    assert "UnsetEnvironment=WAYLAND_DISPLAY XAUTHORITY" in text
    assert "dogsreader/.env" not in [l.split("=", 1)[-1] for l in text.splitlines() if l.startswith("EnvironmentFile")]
    assert "Restart=on-failure" in text      # off exits 0 and stays down; 1 or 3 restart it
    assert "StartLimitBurst=5" in text and "MemoryMax=3G" in text


def test_the_env_template_has_blank_logins_and_is_off():
    lines = dict(l.split("=", 1) for l in (PKG / ".env.example").read_text().splitlines()
                 if l and not l.startswith("#"))
    assert lines["BETFAIR_USERNAME"] == "" and lines["BETFAIR_PASSWORD"] == ""
    assert lines["PUNTMORE_DOGSREADER"] == "0" and lines["PUNTMORE_DOGSREADER_LIVE"] == "0"


def test_the_hub_updater_knows_the_unit_and_what_it_runs():
    from puntmore_hub import update
    assert update.READER_UNIT == UNIT.name
    assert update.READER_UNIT in update.enabled_units.__defaults__[0]
    assert "dogsreader" in update.READER_PATHS
    # every Scraper module the reader imports (asked of a fresh interpreter) is a path whose
    # change restarts it
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-c", "import sys, dogsreader.__main__; print(' '.join("
                          "m for m in sys.modules if m.startswith('scraper')))"],
                         cwd=PKG.parent, capture_output=True, text=True, check=True).stdout.split()
    scraper = {m.replace(".", "/") + ".py" if m != "scraper" else "scraper/__init__.py" for m in out}
    assert "scraper/browser.py" in scraper
    assert scraper <= set(update.READER_PATHS)


def test_status_says_why_it_is_not_reading():
    now = datetime(2026, 12, 1, 11, 0, 10, tzinfo=timezone.utc)
    doc = {"at": "2026-12-01T11:00:09+00:00", "state": "not live", "live": False,
           "why": "signed out: waiting for the sign-in to take", "signed_in": False,
           "focus": {"id": "1.266268675", "track": "Sheffield", "off": "2026-12-01T11:01:00+00:00"},
           "last_read_at": "2026-12-01T11:00:00+00:00", "card": {"races": 102, "ahead": 101, "tab": "GB & IRE (9)"},
           "loads_last_hour": 2, "pages_open": 2, "signins_in_window": 1, "signin_limit": "3 in 6 h"}
    out = "\n".join(cli.status_lines(doc, now))
    assert "signed in    no" in out and "Sheffield" in out and "10 s ago" in out
    assert "why          signed out" in out and "1 of 3 in 6 h" in out
    stopped = "\n".join(cli.status_lines(doc, now, {"why": "Cloudflare check", "at": "x"}))
    assert "STOPPED      Cloudflare check" in stopped and "resume" in stopped
    assert "has not run" in cli.status_lines(None, now)[0]


def test_check_reads_a_saved_page_offline(capsys):
    fx = PKG / "tests" / "fixtures"
    assert cli.main(["check", str(fx / "race-1101-sheffield-0947.html")]) == 0
    assert "trap 1: back 3.5  lay 4.4" in capsys.readouterr().out
    assert cli.main(["check", "--card", "--day", "2026-12-01", str(fx / "card-today-0945.html")]) == 0
    assert "11:01 Sheffield" in capsys.readouterr().out


def test_resume_ends_a_stop(cfg):
    reader.stop(cfg, "Cloudflare check", datetime.now(timezone.utc))
    assert reader.resume(cfg)["why"] == "Cloudflare check"
    assert reader.stopped(cfg) is None
