"""Bookie Bashing's signed-out answer of 9 Dec 2026: the tool's url stays put
and a membership notice replaces the tool (fixtures/bookiebashing/
membership_wall.html, cut from the page the Scraper had open). No page is
loaded: the fixture is set as the page's content."""
import pathlib

from scraper import browser, config
from scraper.tests.test_e2e_teamcasino import _headless

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "bookiebashing" / "membership_wall.html"
TOOL = "https://www.bookiebashing.net/tools/daily/#/coupon"


def _page(p, tmp_path):
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "profile", channel=None,
                        alert_webhook=None, healthcheck_url=None, capture_mb=20, targets=[])
    ctx = browser.launch(p, s, headless=_headless())
    return ctx, ctx.new_page()


def test_the_membership_wall_is_logged_out(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page = _page(p, tmp_path)
        page.set_content(FIXTURE.read_text())
        assert page.get_by_text("To access this content").is_visible()
        assert page.locator("input[type=password]:visible").count() == 0
        assert browser.logged_out(page, TOOL, "bookiebashing")
        b.close()


def test_a_page_without_the_login_menu_item_is_not(tmp_path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page = _page(p, tmp_path)
        page.set_content("<ul><li class='menu-item'><a>Logout</a></li></ul><div id='app'>tool</div>")
        assert not browser.logged_out(page, TOOL, "bookiebashing")
        b.close()
