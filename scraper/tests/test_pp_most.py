"""Paddy's most corners / most cards, read from the 29 Oct 2026 capture
(Chelsea v Man Utd, trimmed into fixtures/pp_most/1-* to 4-*), and its
goalkeeper saves, from the 26 Nov 2026 capture (5-*, 6-*)."""
import collections
import json
import pathlib
import time

from scraper.parsers.pp_most import PRICE_FRESH_S, pp_most

FIX = pathlib.Path(__file__).parent / "fixtures" / "pp_most"
EP = "https://apisms.paddypower.com/smspp/event-page/v5?eventId=36206188"
PRICES = "https://smp.paddypower.com/www/sports/fixedodds/readonly/v1/getMarketPrices"
T0 = 1_793_278_400.0


class _Cap:
    def __init__(self, payloads, pinned=()):
        self.recent = collections.deque(payloads)
        self.pinned = collections.deque(pinned)


def _payloads():
    return [(T0 + 0, "http", EP, (FIX / "1-event-page-corners.json").read_text()),
            (T0 + 1, "http", PRICES, (FIX / "2-prices-corners.json").read_text()),
            (T0 + 10, "http", EP, (FIX / "3-event-page-cards.json").read_text()),
            (T0 + 11, "http", PRICES, (FIX / "4-prices-cards.json").read_text())]


def _by_market(rows):
    return {r["market"]: r for r in rows}


def test_both_three_ways_are_read_with_names_kickoff_and_true_odds():
    rows = _by_market(pp_most(None, _Cap(_payloads()), now=T0 + 60))
    assert rows["most_corners"] == {
        "home": "Chelsea", "away": "Man Utd", "kickoff": "2026-10-31T12:30:00.000Z",
        "market": "most_corners", "home_price": 1.5333, "tie_price": 7.5, "away_price": 3.0}
    assert rows["most_cards"] == {
        "home": "Chelsea", "away": "Man Utd", "kickoff": "2026-10-31T12:30:00.000Z",
        "market": "most_cards", "home_price": 2.4, "tie_price": 4.3333, "away_price": 2.1}


def test_a_market_the_page_stopped_refreshing_goes_once_its_price_is_stale():
    """After Cards & Fouls is clicked the page polls only the cards market:
    Corners' last price ages out rather than being sent for hours."""
    later = T0 + 1 + PRICE_FRESH_S + 5
    assert set(_by_market(pp_most(None, _Cap(_payloads()), now=later))) == {"most_cards"}


def test_an_event_page_only_in_the_pins_still_names_the_markets():
    """The ring rolls over on a busy page; the click's pinned event-page
    still names the markets the later price polls carry."""
    p = _payloads()
    pinned = [(*p[0], "tab:Corners"), (*p[2], "tab:Cards & Fouls")]
    rows = pp_most(None, _Cap([p[1], p[3]], pinned), now=T0 + 60)
    assert set(_by_market(rows)) == {"most_corners", "most_cards"}


def test_a_suspended_market_is_not_sent():
    p = _payloads()
    p[3] = (p[3][0], "http", PRICES, p[3][3].replace('"marketStatus": "OPEN"', '"marketStatus": "SUSPENDED"'))
    assert "most_cards" not in _by_market(pp_most(None, _Cap(p), now=T0 + 60))


def test_nothing_captured_is_no_rows():
    assert pp_most(None, _Cap([]), now=T0) == []


def test_the_old_capture_gives_only_the_two_three_ways():
    """The saves reading leaves the most rows exactly as they were."""
    rows = pp_most(None, _Cap(_payloads()), now=T0 + 60)
    assert sorted(r["market"] for r in rows) == ["most_cards", "most_corners"]


# Goalkeeper saves, from the 26 Nov 2026 capture (Betis v Rayo Vallecano, first
# load, nothing clicked; trimmed into fixtures/pp_most/5-*, 6-*): the event-page
# carries GOALKEEPER_TO_MAKE_<N>_OR_MORE_SAVES for N = 3..10, and the page's
# first price poll carries all eight.

S0 = 1_795_718_434.0
SAVES_EP = (FIX / "5-event-page-saves.json").read_text()
SAVES_PRICES = (FIX / "6-prices-saves.json").read_text()
# Both keepers' prices in the capture, by N: (Betis, Rayo Vallecano).
SAVES = {3: (1.5714, 1.2222), 4: (2.4, 1.5714), 5: (4.2, 2.2), 6: (7.5, 3.4),
         7: (14.0, 5.5), 8: (31.0, 9.0), 9: (71.0, 15.0), 10: (126.0, 26.0)}


def _saves_payloads(ep=SAVES_EP, prices=SAVES_PRICES):
    return [(S0 + 0, "http", EP, ep), (S0 + 2, "http", PRICES, prices)]


def _edit(text, fn):
    body = json.loads(text)
    fn(body)
    return json.dumps(body)


def _ep_market(body, n):
    return next(m for m in body["attachments"]["markets"].values()
                if m["marketType"] == f"GOALKEEPER_TO_MAKE_{n}_OR_MORE_SAVES")


def _saves(rows):
    return {(r["side"], r["n"]): r for r in rows if r["market"] == "keeper_saves"}


def test_both_keepers_saves_are_read_at_every_n():
    rows = pp_most(None, _Cap(_saves_payloads()), now=S0 + 60)
    got = _saves(rows)
    assert set(got) == {(side, n) for n in SAVES for side in ("home", "away")}
    assert got[("home", 3)] == {
        "home": "Betis", "away": "Rayo Vallecano", "kickoff": "2026-11-28T13:00:00.000Z",
        "market": "keeper_saves", "side": "home", "team": "Betis", "n": 3, "price": 1.5714}
    for n, (home, away) in SAVES.items():
        assert got[("home", n)]["price"] == home and got[("home", n)]["team"] == "Betis"
        assert got[("away", n)]["price"] == away
        assert got[("away", n)]["team"] == "Rayo Vallecano"
    assert [r for r in rows if r["market"] != "keeper_saves"] == []   # nothing else in it


def test_the_event_page_alone_names_and_prices_the_saves():
    rows = pp_most(None, _Cap(_saves_payloads()[:1]), now=S0 + 60)
    assert len(_saves(rows)) == 16


def test_a_suspended_or_closed_saves_market_is_not_sent():
    """The newest status wins, as for the three-ways: the poll's here."""
    poll = json.loads(SAVES_PRICES)
    ep = json.loads(SAVES_EP)
    for n, status in ((5, "SUSPENDED"), (7, "CLOSED")):
        mid = _ep_market(ep, n)["marketId"]
        next(m for m in poll if m["marketId"] == mid)["marketStatus"] = status
    got = _saves(pp_most(None, _Cap(_saves_payloads(prices=json.dumps(poll))), now=S0 + 60))
    assert {n for _, n in got} == set(SAVES) - {5, 7}


def test_a_saves_market_suspended_on_the_event_page_is_not_sent():
    ep = _edit(SAVES_EP, lambda b: _ep_market(b, 9).__setitem__("marketStatus", "SUSPENDED"))
    got = _saves(pp_most(None, _Cap(_saves_payloads(ep)[:1]), now=S0 + 60))
    assert {n for _, n in got} == set(SAVES) - {9}


def test_an_inactive_keeper_is_not_sent_and_the_other_still_is():
    poll = json.loads(SAVES_PRICES)
    mid = _ep_market(json.loads(SAVES_EP), 4)["marketId"]
    m = next(m for m in poll if m["marketId"] == mid)
    m["runnerDetails"][0]["runnerStatus"] = "REMOVED"      # Betis' keeper
    got = _saves(pp_most(None, _Cap(_saves_payloads(prices=json.dumps(poll))), now=S0 + 60))
    assert ("home", 4) not in got and got[("away", 4)]["price"] == 1.5714


def test_a_first_half_saves_market_is_not_read():
    def half(body):
        _ep_market(body, 6)["marketType"] = "GOALKEEPER_TO_MAKE_6_OR_MORE_SAVES_IN_THE_FIRST_HALF"
    got = _saves(pp_most(None, _Cap(_saves_payloads(_edit(SAVES_EP, half))), now=S0 + 60))
    assert {n for _, n in got} == set(SAVES) - {6}


def test_a_keeper_matched_to_neither_side_is_not_sent():
    def rename(body):
        for m in body["attachments"]["markets"].values():
            for r in m["runners"]:
                if r["runnerName"] == "Betis Goalkeeper":
                    r["runnerName"] = "Real Betis Goalkeeper"
                elif r["runnerName"] == "Rayo Vallecano Goalkeeper" and m["marketType"].startswith(
                        "GOALKEEPER_TO_MAKE_3_"):
                    r["runnerName"] = "Rayo Vallecano"              # not "<Team> Goalkeeper"
    got = _saves(pp_most(None, _Cap(_saves_payloads(_edit(SAVES_EP, rename))), now=S0 + 60))
    assert {s for s, _ in got} == {"away"}
    assert {n for _, n in got} == set(SAVES) - {3}


def test_a_stale_saves_price_is_not_sent():
    later = S0 + 2 + PRICE_FRESH_S + 5
    assert _saves(pp_most(None, _Cap(_saves_payloads()), now=later)) == {}


def test_a_newer_poll_price_replaces_the_event_page_price():
    poll = json.loads(SAVES_PRICES)
    mid = _ep_market(json.loads(SAVES_EP), 8)["marketId"]
    m = next(m for m in poll if m["marketId"] == mid)
    m["runnerDetails"][1]["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"] = 10.0
    got = _saves(pp_most(None, _Cap(_saves_payloads(prices=json.dumps(poll))), now=S0 + 60))
    assert got[("away", 8)]["price"] == 10.0 and got[("home", 8)]["price"] == 31.0


def test_saves_and_the_three_ways_come_out_together():
    # the two captures moved onto one clock, so both are fresh at once
    rows = pp_most(None, _Cap([(S0 - 10 + i, *p[1:]) for i, p in enumerate(_payloads())]
                              + _saves_payloads()), now=S0 + 60)
    most = {r["market"]: r for r in rows if r["market"] != "keeper_saves"}
    assert most["most_corners"]["home_price"] == 1.5333
    assert most["most_cards"]["tie_price"] == 4.3333
    assert len(_saves(rows)) == 16


def test_a_keeper_with_no_name_gives_no_row_and_breaks_nothing():
    def unname(body):
        _ep_market(body, 3)["runners"][0]["runnerName"] = None       # Betis' keeper
    ep = _edit(SAVES_EP, unname)
    rows = pp_most(None, _Cap([(S0 - 10 + i, *p[1:]) for i, p in enumerate(_payloads())]
                              + _saves_payloads(ep)), now=S0 + 60)
    got = _saves(rows)
    assert ("home", 3) not in got and got[("away", 3)]["price"] == 1.2222
    assert len(got) == 15
    assert {"most_corners", "most_cards"} <= {r["market"] for r in rows}


def test_a_saves_market_with_no_runners_gives_no_row_and_breaks_nothing():
    ep = _edit(SAVES_EP, lambda b: _ep_market(b, 4).__setitem__("runners", None))
    poll = json.loads(SAVES_PRICES)
    mid = _ep_market(json.loads(SAVES_EP), 6)["marketId"]
    next(m for m in poll if m["marketId"] == mid)["runnerDetails"] = None
    rows = pp_most(None, _Cap([(S0 - 10 + i, *p[1:]) for i, p in enumerate(_payloads())]
                              + _saves_payloads(ep, json.dumps(poll))), now=S0 + 60)
    got = _saves(rows)
    assert {n for _, n in got} == set(SAVES) - {4}      # 6 keeps its event-page prices
    assert {"most_corners", "most_cards"} <= {r["market"] for r in rows}


def test_two_keepers_on_one_side_give_that_side_no_row():
    def twin(body):
        m = _ep_market(body, 5)
        m["runners"].append(dict(m["runners"][0], selectionId=99999999))   # a second "Betis Goalkeeper"
    got = _saves(pp_most(None, _Cap(_saves_payloads(_edit(SAVES_EP, twin))), now=S0 + 60))
    assert ("home", 5) not in got and got[("away", 5)]["price"] == 2.2
    assert len(got) == 15


def test_a_newer_open_event_page_reopens_a_market_a_poll_suspended():
    poll = json.loads(SAVES_PRICES)
    for m in poll:
        m["marketStatus"] = "SUSPENDED"
    p = _saves_payloads(prices=json.dumps(poll)) + [(S0 + 5, "http", EP, SAVES_EP)]
    assert len(_saves(pp_most(None, _Cap(p), now=S0 + 60))) == 16
    assert _saves(pp_most(None, _Cap(p[:2]), now=S0 + 60)) == {}


def test_payloads_out_of_order_give_the_same_rows():
    ordered = _payloads()[:2] + _saves_payloads()
    ordered = [(S0 - 10 + i, *r[1:]) for i, r in enumerate(ordered[:2])] + ordered[2:]
    want = pp_most(None, _Cap(ordered), now=S0 + 60)
    shuffled = [ordered[3], ordered[0], ordered[2], ordered[1]]
    assert pp_most(None, _Cap(shuffled), now=S0 + 60) == want
    split = pp_most(None, _Cap([ordered[3], ordered[1]], [(*ordered[2], "x"), (*ordered[0], "y")]),
                    now=S0 + 60)
    assert split == want
    assert len(_saves(want)) == 16 and any(r["market"] == "most_corners" for r in want)


def test_saves_still_read_after_the_ring_rolls_past_the_arrival_event_page(tmp_path):
    """The arrival event-page is the only one that names the saves (a Corners
    or Cards click brings only that tab's markets): the tab keeps it, so a
    fresh poll long after still gives rows."""
    from scraper.capture import Capture, DiskBudget
    from scraper.sites import SITES

    class _Page:
        def on(self, *_):
            pass

    cap = Capture(_Page(), tmp_path, DiskBudget(10), keep_first=SITES["paddypower"].keep_first)
    cap._keep("http", EP, SAVES_EP)
    other = (FIX / "2-prices-corners.json").read_text()
    for _ in range(cap.recent.maxlen + 5):
        cap._keep("http", PRICES, other)
    assert not any("event-page" in r[2] for r in cap.recent)
    # the arrival an hour back: its own prices are stale, its names are not
    cap.first[0] = (time.time() - 3600, *cap.first[0][1:])
    assert _saves(pp_most(None, cap)) == {}
    cap._keep("http", PRICES, SAVES_PRICES)
    assert len(_saves(pp_most(None, cap))) == 16


def test_a_three_way_runner_with_no_name_is_no_row_for_that_market_only():
    def unname(value):
        def fn(body):
            m = next(m for m in body["attachments"]["markets"].values()
                     if m["marketType"] == "CORNERS_MATCH_BET")
            m["runners"][1]["runnerName"] = value                    # the Draw
        return fn
    for value in (None, 7):
        p = [(S0 - 10 + i, *r[1:]) for i, r in enumerate(_payloads())]
        p[0] = (*p[0][:3], _edit(p[0][3], unname(value)))
        rows = pp_most(None, _Cap(p + _saves_payloads()), now=S0 + 60)
        assert {r["market"] for r in rows} == {"most_cards", "keeper_saves"}
        assert len(_saves(rows)) == 16
