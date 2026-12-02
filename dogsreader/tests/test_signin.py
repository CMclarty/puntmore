"""The sign-in: the limits, the scrub, and what it does to a page (two fills, one click)."""
from __future__ import annotations

from dogsreader import config, pages, signin
from dogsreader.tests.fakes import Context, Site

CREDS = ("dummy-user@example.com", "pw Not/Real&42")
NOW = 1_800_000_000.0


def test_three_in_six_hours(tmp_path):
    for i in range(3):
        assert signin.allowed(tmp_path, NOW + i)
        assert signin.record_sent(tmp_path, NOW + i)
    assert not signin.allowed(tmp_path, NOW + 10)
    assert signin.allowed(tmp_path, NOW + 6 * 3600 + 1)     # the first has left the window


def test_no_record_no_sign_in(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("")
    assert signin.record_sent(blocked / "sub", NOW) is False


def test_forget(tmp_path):
    signin.record_sent(tmp_path, NOW)
    signin.forget(tmp_path)
    assert signin.sent(tmp_path, NOW) == []


def test_scrub_strikes_both_credentials_however_written():
    text = "failed for dummy-user%40example.com with pw+Not%2FReal%2642 and PW NOT/REAL&amp;42"
    out = signin.scrub(text, CREDS)
    assert "dummy-user" not in out and "Real" not in out and "REAL" not in out


def test_attempt_fills_two_fields_and_presses_log_in():
    ctx = Context(Site())
    page = ctx.pages[0]
    page.goto(pages.CARD_URL)
    assert signin.attempt(page, CREDS) is None
    acts = [a for a in ctx.actions if a[0] in ("fill", "click")]
    assert acts == [("fill", pages.USER_FIELD, CREDS[0]), ("fill", pages.PASSWORD_FIELD, CREDS[1]),
                    ("click", pages.SUBMIT_BUTTON)]
    assert ("route",) in ctx.actions and ("unroute",) in ctx.actions


def test_attempt_with_no_form_presses_nothing():
    site = Site()
    site.signed_in = True              # no sign-in form on the page
    ctx = Context(site)
    assert signin.attempt(ctx.pages[0], CREDS) == "no sign-in form on the page"
    assert not ctx.actions


def test_a_password_in_a_url_is_what_the_route_stops():
    assert signin.names_password("https://identitysso.betfair.com/api/login?username=a&password=b")
    assert not signin.names_password("https://www.betfair.com/exchange/plus/greyhound-racing/market/1.2")
    assert not signin.names_password("https://x/?forgot_password=1")


def test_the_login_comes_from_the_env_file_and_never_reaches_chrome(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("PUNTMORE_DOGSREADER=1\nPUNTMORE_DOGSREADER_LIVE=1\nBETFAIR_USERNAME=u\nBETFAIR_PASSWORD='p w'\n")
    for name in config.LOGIN_NAMES + ("PUNTMORE_DOGSREADER", "PUNTMORE_DOGSREADER_LIVE"):
        monkeypatch.delenv(name, raising=False)
    cfg = config.load(env)
    assert cfg.enabled and cfg.live
    assert config.credentials(cfg) == ("u", "p w")
    import os
    assert "BETFAIR_PASSWORD" not in os.environ              # read into a dict, not the environment
    monkeypatch.setenv("BETFAIR_PASSWORD", "x")
    assert "BETFAIR_PASSWORD" not in config.chrome_env()


def test_off_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("PUNTMORE_DOGSREADER", raising=False)
    monkeypatch.delenv("PUNTMORE_DOGSREADER_LIVE", raising=False)
    cfg = config.load(tmp_path / "missing.env")
    assert not cfg.enabled and not cfg.live and config.credentials(cfg) is None
    assert cfg.data_dir.name == "data" and cfg.profile_dir == cfg.data_dir / "profile"
