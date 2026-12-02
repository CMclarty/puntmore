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
    assert card.signed_in is False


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
    assert read.signed_in is False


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


def test_a_removed_runner_is_left_out_and_named():
    # DERIVED: the page's template marks a non-runner's row `removed-runner` and draws no price
    # cells for it; here trap 1's row is given that class.
    html = fixture(RACE_0947).replace('<tr class="runner-line"', '<tr class="runner-line removed-runner"', 1)
    read = pages.parse_race(html)
    assert read.ok and read.non_runners == [1] and sorted(read.traps) == [2, 3, 4, 5, 6]


def test_a_row_with_no_prices_and_no_non_runner_mark_is_unreadable():
    # DERIVED: trap 1's cells taken out, its row not marked.
    html = fixture(RACE_0947)
    start = html.index('<td class="bet-buttons')
    end = html.index("</tr>", start)
    read = pages.parse_race(html[:start] + html[end:])
    assert read.traps == {} and "trap 1 has no prices" in read.why


def test_an_empty_offer_is_no_price():
    # DERIVED: trap 1's best lay label emptied, as the depth cells with no offer are on the page.
    html = fixture(RACE_0947)
    i = html.index('first-lay-cell')
    j = html.index('<label ng-if="!$ctrl.isSp" class="Zs3u5 AUP11 Qe-26">4.4</label>', i)
    html = html[:j] + html[j:].replace(">4.4</label>", "></label>", 1)
    assert pages.parse_race(html).traps[1] == (3.5, None)


def test_signed_in_needs_the_header_and_no_signed_out_mark():
    assert pages.signed_in(pages.parse(fixture(RACE_0947))) is False
    assert pages.signed_in(pages.parse(without_signed_out_marks(fixture(RACE_0947)))) is True
    no_header = without_signed_out_marks(fixture(RACE_0947)).replace('<div id="ssc-hw" class=""></div>', "")
    assert pages.signed_in(pages.parse(no_header)) is None
    assert pages.parse_race(no_header).signed_in is None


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


def test_the_page_extract_only_reads():
    js = pages.EXTRACT_JS.lower()
    for word in ("click", "dispatchevent", "submit", "focus(", ".value", "keydown", "mouse", "fetch(",
                 "xmlhttprequest", "location.href =", "location.assign", "navigate"):
        assert word not in js, word
