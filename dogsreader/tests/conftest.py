"""The reader's tests: hermetic. No browser is started and no page is loaded; the pages are the
fixtures cut from real Betfair pages saved on 1 Dec 2026 (signed out), and a few inputs DERIVED
from them in the tests (each says so) for states not yet seen."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from dogsreader import config

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text()


SIGNED_OUT_LINES = re.compile(r'^(<input id="ssc-li[up]w?"[^\n]*|<input type="submit" id="ssc-lis"[^\n]*|'
                              r'<span class="login-link"[^\n]*|<div class="settings-info-logged-out"[^\n]*)\n',
                              re.M)


def without_signed_out_marks(html: str) -> str:
    """DERIVED, not seen: a real page with its sign-in form and signed-out notes taken out, the
    header kept. How a signed-in page really looks has not been seen."""
    out = SIGNED_OUT_LINES.sub("", html)
    assert "ssc-lipw" not in out and "login-link" not in out and 'id="ssc-hw"' in out
    return out


@pytest.fixture
def cfg(tmp_path: Path) -> config.Settings:
    return config.Settings(enabled=True, data_dir=tmp_path / "data", profile_dir=tmp_path / "profile",
                           chrome_path="/nonexistent/chrome", env_file=tmp_path / ".env")
