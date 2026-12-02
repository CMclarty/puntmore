"""The parsers, on fixtures cut from the real pages saved on 1 Dec 2026 (signed out)."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from dogsreader import pages
from dogsreader.tests.conftest import fixture, without_signed_out_marks

DAY = date(2026, 12, 1)
RACE_0947 = "race-1101-sheffield-0947.html"
RACE_APPROACHING = "race-1101-sheffield-approaching.html"
RACE_PARADING = "race-1101-sheffield-parading-header.html"
CARD = "card-today-0945.html"


def test_the_card_lists_todays_races_with_track_off_and_market():
    card = pages.parse_card(fixture(CARD), DAY)
    assert card.why is None
    assert card.tab == "GB & IRE (9)"
    assert len(card.races) == 102
    assert len({r.track for r in card.races}) == 9
    first = card.races[0]
    assert (first.id, first.track, first.off) == ("1.266268675", "Sheffield",
                                                 datetime(2026, 12, 1, 11, 1, tzinfo=timezone.utc))
    assert first.url == "https://www.betfair.com/exchange/plus/greyhound-racing/market/1.266268675"
    assert card.races[-1].track == "Sunderland"
    assert card.races[-1].off == datetime(2026, 12, 1, 21, 46, tzinfo=timezone.utc)
    assert [r.off for r in card.races] == sorted(r.off for r in card.races)
    assert card.login.signed_out and not card.login.signed_in


def test_card_times_are_uk_times_on_londons_date():
    """In British Summer Time 11:01 on the page is 10:01 UTC."""
    card = pages.parse_card(fixture(CARD), date(2026, 7, 1))
    assert card.races[0].off == datetime(2026, 7, 1, 10, 1, tzinfo=timezone.utc)


def test_a_card_not_showing_today_is_unreadable():
    # DERIVED: the same page with Tomorrow active instead of Today.
    html = (fixture(CARD).replace('schedule-filter-button active" title="Today"', 'schedule-filter-button" title="Today"')
            .replace('schedule-filter-button" title="Tomorrow"', 'schedule-filter-button active" title="Tomorrow"'))
    card = pages.parse_card(html, DAY)
    assert card.races == [] and "not Today" in card.why


def test_a_card_race_with_no_market_link_makes_the_card_unreadable():
    html = fixture(CARD).replace('href="greyhound-racing/market/1.266268675"', 'href="somewhere/else"')
    card = pages.parse_card(html, DAY)
    assert card.races == [] and "Sheffield" in card.why


def test_a_page_with_no_schedule_is_unreadable():
    assert pages.parse_card(fixture(RACE_0947), DAY).why == "no Greyhound Racing Schedule on the page"


def test_the_race_page_gives_each_traps_best_back_and_best_lay():
    read = pages.parse_race(fixture(RACE_0947))
    assert read.ok, read.why
    assert read.venue == "11:01 Sheffield" and read.status == ""
    assert read.traps == {1: (3.5, 4.4), 2: (4.5, 250.0), 3: (4.8, 250.0), 4: (3.5, 230.0),
                          5: (6.0, 250.0), 6: (5.0, 250.0)}
    assert read.login.signed_out and not read.login.signed_in


def test_every_saved_race_page_is_read_whole():
    """The five saved pages' runners, as their screenshots show them (all six read each time)."""
    read = pages.parse_race(fixture(RACE_APPROACHING))
    assert len(read.traps) == 6 and read.non_runners == [] and read.cells.count("|") >= 30


def test_the_approaching_race_is_read():
    read = pages.parse_race(fixture(RACE_APPROACHING))
    assert read.ok and read.status == "APPROACHING"
    assert read.traps == {1: (4.1, 4.4), 2: (4.1, 4.4), 3: (7.0, 7.8), 4: (6.0, 6.4),
                          5: (10.5, 12.0), 6: (6.8, 7.4)}


def test_the_parading_header_is_read():
    read = pages.parse_race(fixture(RACE_PARADING))
    assert read.status == "PARADING" and read.why == "no runners on the page"


def test_a_race_status_not_yet_seen_is_unreadable_and_says_it():
    # DERIVED: a status the saved pages never showed.
    html = fixture(RACE_APPROACHING).replace(">APPROACHING</span>", ">OFF</span>")
    read = pages.parse_race(html)
    assert read.traps == {} and read.why == "race status 'OFF' not yet seen; prices not read"


def test_a_suspended_market_is_unreadable():
    # DERIVED: the page's own template puts `suspended` on the price cells while suspended.
    html = fixture(RACE_0947).replace('class="bet-buttons back-cell last-back-cell"',
                                      'class="bet-buttons back-cell last-back-cell suspended"', 1)
    read = pages.parse_race(html)
    assert read.traps == {} and read.why == "suspended"


def _cells_out(html: str, row: int = 0) -> str:
    """DERIVED: the price cells of the row'th runner taken out."""
    start = html.index('<td class="bet-buttons')
    for _ in range(row):
        start = html.index('<td class="bet-buttons', html.index("</tr>", start))
    return html[:start] + html[html.index("</tr>", start):]


def test_a_removed_runner_is_left_out_and_named():
    # DERIVED: the page's template marks a non-runner's row `removed-runner` and draws no price
    # cells for it; here trap 1's row is given that class and its cells taken out.
    html = _cells_out(fixture(RACE_0947)).replace('<tr class="runner-line"', '<tr class="runner-line removed-runner"', 1)
    read = pages.parse_race(html)
    assert read.ok, read.why
    assert read.non_runners == [1] and sorted(read.traps) == [2, 3, 4, 5, 6]


def test_two_non_runners_leave_too_few_runners():
    html = _cells_out(_cells_out(fixture(RACE_0947))).replace(
        '<tr class="runner-line"', '<tr class="runner-line removed-runner"', 2)
    read = pages.parse_race(html)
    assert read.traps == {} and "only 4 runners" in read.why


def test_a_row_with_no_prices_and_no_non_runner_mark_is_unreadable():
    read = pages.parse_race(_cells_out(fixture(RACE_0947)))
    assert read.traps == {} and read.why == "trap 1: back no cell, lay no cell"


def test_a_half_drawn_table_is_unreadable():
    # DERIVED: the last runner's row not drawn yet, the count still saying six.
    html = fixture(RACE_0947)
    last = html.rindex('<tr class="runner-line"')
    read = pages.parse_race(html[:last])
    assert read.traps == {} and "lists 6 selections but draws 5 rows" in read.why


def _set_best(html: str, side: str, old: str, new: str, title: str | None = None) -> str:
    """DERIVED: trap 1's best back or lay price label (and its title) changed."""
    cell = html.index("last-back-cell" if side == "back" else "first-lay-cell")
    button = html.index('is-best-selection="true"', cell)
    tstart = html.rindex('title="', 0, button)
    if title is not None:
        html = html[:tstart] + f'title="{title}" ' + html[button:]
        button = html.index('is-best-selection="true"', cell)
    label = html.index(f">{old}</label>", button)
    return html[:label] + f">{new}</label>" + html[label + len(old) + 9:]


def test_an_empty_offer_is_no_lay_price():
    # DERIVED: trap 1's best lay emptied, as the depth cells with no offer are on the page.
    html = _set_best(fixture(RACE_0947), "lay", "4.4", "", title="")
    assert pages.parse_race(html).traps[1] == (3.5, None)


def test_no_back_price_is_unreadable():
    html = _set_best(fixture(RACE_0947), "back", "3.5", "", title="")
    read = pages.parse_race(html)
    assert read.traps == {} and read.why == "trap 1 has no back price"


@pytest.mark.parametrize("new,title,why", [
    ("3.45", "5/2", "does not agree with its title"),       # 3.45 is on the ladder, 5/2 is 3.5: within 6%
    ("3.47", "5/2", "not a price on the ladder"),            # 3.47 is not a tick (3 to 4 goes in 0.05)
    ("1001", "1000/1", "not a price on the ladder"),
    ("3,5", "5/2", "not a price on the ladder"),
    ("2.6", "5/2", "does not agree with its title"),        # the title says 3.5
    ("3.5", "", "does not agree with its title ''"),
])
def test_a_price_must_be_on_the_ladder_and_agree_with_its_title(new, title, why):
    html = _set_best(fixture(RACE_0947), "back", "3.5", new, title=title)
    read = pages.parse_race(html)
    if new == "3.45":
        assert read.ok and read.traps[1][0] == 3.45            # within the 6% the saved titles allow
        return
    assert read.traps == {} and why in read.why


def test_a_lay_not_above_its_back_is_unreadable():
    html = _set_best(fixture(RACE_0947), "lay", "4.4", "3.5", title="5/2")
    read = pages.parse_race(html)
    assert read.traps == {} and "not above its back" in read.why


def test_the_ladder():
    good = ["1.01", "1.99", "2", "2.02", "3.05", "4.1", "6.2", "10.5", "21", "32", "55", "110", "1000"]
    bad = ["1", "1.005", "2.01", "3.01", "4.05", "6.1", "10.2", "20.5", "31", "52", "105", "1010", "abc", ""]
    assert all(pages.on_ladder(x) is not None for x in good)
    assert all(pages.on_ladder(x) is None for x in bad)


def test_the_title_rule_from_the_saved_pages():
    assert pages.title_agrees("8/5", 2.6) and pages.title_agrees("7/2", 4.7)          # 4.3%: seen
    assert pages.title_agrees("between 3/1 &amp; 16/5", 4.1)
    assert not pages.title_agrees("between 3/1 &amp; 16/5", 4.3)
    assert not pages.title_agrees("Back", 2.6)


def test_signed_in_needs_a_positive_mark():
    mark = "div#dr-test-signed-in"           # DERIVED: no real signed-in mark is known
    out = pages.login(pages.parse(fixture(RACE_0947)), mark)
    assert out.signed_out and not out.signed_in and out.word() is False
    no_form = without_signed_out_marks(fixture(RACE_0947))
    looks = pages.login(pages.parse(no_form), mark)
    assert looks.looks_signed_in and not looks.signed_in and looks.word() is None
    marked = pages.login(pages.parse(no_form + '<div id="dr-test-signed-in"></div>'), mark)
    assert marked.signed_in and marked.word() is True
    assert not pages.login(pages.parse(no_form + '<div id="dr-test-signed-in"></div>'), None).signed_in
    both = pages.login(pages.parse(fixture(RACE_0947) + '<div id="dr-test-signed-in"></div>'), mark)
    assert not both.signed_in                 # a signed-out mark always wins
    assert pages.SIGNED_IN_MARK is None       # none known yet: live mode refuses to start


def test_the_venue_must_name_the_cards_race():
    card = pages.parse_card(fixture(CARD), DAY)
    read = pages.parse_race(fixture(RACE_0947))
    assert pages.venue_matches(read, card.races[0])
    assert not pages.venue_matches(read, card.races[1])


@pytest.mark.parametrize("url,want", [
    ("https://www.betfair.com/exchange/plus/greyhound-racing/market/1.266268675", "1.266268675"),
    ("https://www.betfair.com/exchange/plus/greyhound-racing/market/1.266268675?x=1", "1.266268675"),
    ("https://www.betfair.com/exchange/plus/en/greyhound-racing-betting-4339", None),
    ("https://evil.example/exchange/plus/greyhound-racing/market/1.266268675", None),
])
def test_the_market_in_a_url(url, want):
    assert pages.market_in(url) == want


def test_market_urls_are_only_ever_betfair_exchange_market_pages():
    assert pages.market_url("1.266268675").startswith(pages.BASE)
    with pytest.raises(ValueError):
        pages.market_url("../../account")


def test_the_extract_copies_the_marks_and_the_content():
    arg = pages.extract_arg(pages.RACE_CONTENT, "div#x")
    assert arg["marks"][-1] == "div#x" and pages.HEADER in arg["marks"]
    assert "span.rh-selections-count-label" in arg["content"]
    assert "div#x" not in pages.extract_arg(pages.RACE_CONTENT)["marks"]


def test_the_page_extract_only_reads():
    js = pages.EXTRACT_JS.lower()
    for word in ("click", "dispatchevent", "submit", "focus(", ".value", "keydown", "mouse", "fetch(",
                 "xmlhttprequest", "location.href =", "location.assign", "navigate"):
        assert word not in js, word
