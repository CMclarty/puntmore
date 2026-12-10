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


# Team fouls, from the 2 Dec 2026 sweep's samples (Liverpool v Sunderland,
# pp-epl-most; the arrival event-page and a later price poll, trimmed into
# fixtures/pp_most/7-*, 8-*: the foul and saves markets, and two player-fouls
# markets cut to three runners). The arrival event-page carries
# TEAM_TO_COMMIT_<N>_OR_MORE_FOULS for N = 9..16 here (other pages had 8..16),
# each with two runners named by team, beside the goalkeeper saves.

F0 = 1_796_197_200.0
FOULS_EP = (FIX / "7-event-page-fouls.json").read_text()
FOULS_PRICES = (FIX / "8-prices-fouls.json").read_text()
# Both teams' prices on the arrival event-page, by N: (Liverpool, Sunderland).
FOULS_EP_PRICES = {9: (1.0556, 1.1429), 10: (1.125, 1.2857), 11: (1.25, 1.5), 12: (1.4444, 1.8),
                   13: (1.7273, 2.3), 14: (2.2, 3.0), 15: (2.8, 4.0), 16: (3.75, 5.5)}
# The later poll moved four of them.
FOULS = {**FOULS_EP_PRICES, 9: (1.0625, 1.1429), 12: (1.4444, 1.8333), 14: (2.2, 3.1),
         15: (2.875, 4.2)}


def _fouls_payloads(ep=FOULS_EP, prices=FOULS_PRICES):
    return [(F0 + 0, "http", EP, ep), (F0 + 30, "http", PRICES, prices)]


def _fouls_market(body, n):
    return next(m for m in body["attachments"]["markets"].values()
                if m["marketType"] == f"TEAM_TO_COMMIT_{n}_OR_MORE_FOULS")


def _fouls(rows):
    return {(r["side"], r["n"]): r for r in rows if r["market"] == "team_fouls"}


def test_both_teams_fouls_are_read_at_every_n_the_page_carries():
    rows = pp_most(None, _Cap(_fouls_payloads()), now=F0 + 60)
    got = _fouls(rows)
    assert set(got) == {(side, n) for n in FOULS for side in ("home", "away")}
    assert got[("home", 10)] == {
        "home": "Liverpool", "away": "Sunderland", "kickoff": "2026-12-02T19:30:00.000Z",
        "market": "team_fouls", "side": "home", "team": "Liverpool", "n": 10, "price": 1.125}
    for n, (home, away) in FOULS.items():
        assert (got[("home", n)]["price"], got[("away", n)]["price"]) == (home, away)
        assert got[("home", n)]["team"] == "Liverpool" and got[("away", n)]["team"] == "Sunderland"
    # the same payload's saves are read as before, and nothing else
    assert len(_saves(rows)) == 16
    assert {r["market"] for r in rows} == {"team_fouls", "keeper_saves"}


def test_the_event_page_alone_names_and_prices_the_fouls():
    got = _fouls(pp_most(None, _Cap(_fouls_payloads()[:1]), now=F0 + 60))
    assert {k: v["price"] for k, v in got.items()} == {
        (side, n): p[i] for n, p in FOULS_EP_PRICES.items() for i, side in enumerate(("home", "away"))}


def test_only_the_whole_team_fouls_type_is_read():
    """Player fouls ("Player To Commit ..."), a player's first half and a
    team's first half (not seen; named by analogy with the saves) are not."""
    def half(body):
        _fouls_market(body, 11)["marketType"] = "TEAM_TO_COMMIT_11_OR_MORE_FOULS_IN_FIRST_HALF"
    rows = pp_most(None, _Cap(_fouls_payloads(_edit(FOULS_EP, half))), now=F0 + 60)
    assert {n for _, n in _fouls(rows)} == set(FOULS) - {11}
    assert {r["market"] for r in rows} == {"team_fouls", "keeper_saves"}


def test_a_suspended_or_closed_fouls_market_is_not_sent():
    poll = json.loads(FOULS_PRICES)
    ep = json.loads(FOULS_EP)
    for n, status in ((10, "SUSPENDED"), (13, "CLOSED")):
        mid = _fouls_market(ep, n)["marketId"]
        next(m for m in poll if m["marketId"] == mid)["marketStatus"] = status
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(prices=json.dumps(poll))), now=F0 + 60))
    assert {n for _, n in got} == set(FOULS) - {10, 13}


def test_a_fouls_market_suspended_on_the_event_page_is_not_sent():
    ep = _edit(FOULS_EP, lambda b: _fouls_market(b, 16).__setitem__("marketStatus", "SUSPENDED"))
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(ep)[:1]), now=F0 + 60))
    assert {n for _, n in got} == set(FOULS) - {16}


def test_an_inactive_team_is_not_sent_and_the_other_still_is():
    poll = json.loads(FOULS_PRICES)
    mid = _fouls_market(json.loads(FOULS_EP), 12)["marketId"]
    m = next(m for m in poll if m["marketId"] == mid)
    m["runnerDetails"][0]["runnerStatus"] = "REMOVED"      # Liverpool
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(prices=json.dumps(poll))), now=F0 + 60))
    assert ("home", 12) not in got and got[("away", 12)]["price"] == 1.8333


def test_a_team_named_as_neither_side_is_not_sent():
    def rename(body):
        for m in body["attachments"]["markets"].values():
            for r in m.get("runners") or []:
                if r["runnerName"] == "Liverpool" and m["marketType"].startswith("TEAM_TO_COMMIT_"):
                    r["runnerName"] = "Liverpool FC"
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(_edit(FOULS_EP, rename))), now=F0 + 60))
    assert {s for s, _ in got} == {"away"} and len(got) == 8


def test_a_stale_fouls_price_is_not_sent():
    later = F0 + 30 + PRICE_FRESH_S + 5
    assert _fouls(pp_most(None, _Cap(_fouls_payloads()), now=later)) == {}


def test_a_team_with_no_name_gives_no_row_and_breaks_nothing():
    ep = _edit(FOULS_EP, lambda b: _fouls_market(b, 9)["runners"][0].__setitem__("runnerName", None))
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(ep)), now=F0 + 60))
    assert ("home", 9) not in got and got[("away", 9)]["price"] == 1.1429 and len(got) == 15


def test_a_fouls_market_with_no_runners_gives_no_row_and_breaks_nothing():
    ep = _edit(FOULS_EP, lambda b: _fouls_market(b, 14).__setitem__("runners", None))
    rows = pp_most(None, _Cap(_fouls_payloads(ep)), now=F0 + 60)
    assert {n for _, n in _fouls(rows)} == set(FOULS) - {14}
    assert len(_saves(rows)) == 16


def test_two_runners_on_one_side_give_that_side_no_fouls_row():
    def twin(body):
        m = _fouls_market(body, 15)
        m["runners"].append(dict(m["runners"][1], selectionId=99999999))   # a second "Sunderland"
    got = _fouls(pp_most(None, _Cap(_fouls_payloads(_edit(FOULS_EP, twin))), now=F0 + 60))
    assert ("away", 15) not in got and got[("home", 15)]["price"] == 2.875
    assert len(got) == 15


def test_fouls_still_read_after_the_ring_rolls_past_the_arrival_event_page(tmp_path):
    from scraper.capture import Capture, DiskBudget
    from scraper.sites import SITES

    class _Page:
        def on(self, *_):
            pass

    cap = Capture(_Page(), tmp_path, DiskBudget(10), keep_first=SITES["paddypower"].keep_first)
    cap._keep("http", EP, FOULS_EP)
    other = (FIX / "2-prices-corners.json").read_text()
    for _ in range(cap.recent.maxlen + 5):
        cap._keep("http", PRICES, other)
    assert not any("event-page" in r[2] for r in cap.recent)
    cap.first[0] = (time.time() - 3600, *cap.first[0][1:])
    assert _fouls(pp_most(None, cap)) == {}
    cap._keep("http", PRICES, FOULS_PRICES)
    assert len(_fouls(pp_most(None, cap))) == 16


def test_the_saves_capture_gives_no_fouls_rows():
    """The 26 Nov capture carried no team fouls: its rows are as before."""
    rows = pp_most(None, _Cap(_saves_payloads()), now=S0 + 60)
    assert _fouls(rows) == {} and len(_saves(rows)) == 16


# Team shots on target (Callum, 2 Dec 2026: "Add team shots and team shots on
# targets to the paddy tracker as before"; 10 Dec 2026: "Go live with team sot
# and team Fouls"). From the sweep's samples of 9 Dec 2026 (Man City v Chelsea,
# pp-epl-most, a page clicking Popular only): its arrival event-page, trimmed
# into fixtures/pp_most/9-* (the Popular and Shots tabs' layout cards, the
# shots markets the payload carried, two fouls and two saves markets, player
# markets cut to three runners). Its layout lists TEAM_TO_HAVE_<N>_OR_MORE_
# SHOTS_ON_TARGET (N = 3..15) on the Shots tab only, and the arrival payload
# carries none of them: they come in with a click on Shots. No Shots-tab
# payload has been cut into a fixture yet (the 2 Dec 2026 sample that held one
# was rotated away before this was built), so the rows below are the rule run
# on a real market relabelled, as the first-half test above relabels one.

M0 = 1_796_844_262.0
SOT_EP = (FIX / "9-event-page-arrival-sot.json").read_text()


def _shots_card(body):
    return next(c for c in body["layout"]["cards"].values() if c["title"] == "Shots")


def _sot(rows):
    return {(r["side"], r["n"]): r for r in rows if r["market"] == "team_sot"}


def _shots_tab_event_page():
    """The arrival event-page as a Shots click would bring it: its two team
    fouls markets relabelled as Paddy's team shots on target at N = 5 and 6
    (two runners named by team, the fouls' shape, as Paddy's layout pairs
    them; the prices are the fouls' own)."""
    def relabel(body):
        markets = body["attachments"]["markets"]
        for mid, m in list(markets.items()):
            got = {"TEAM_TO_COMMIT_10_OR_MORE_FOULS": 5, "TEAM_TO_COMMIT_11_OR_MORE_FOULS": 6}.get(m["marketType"])
            if got:                    # a market of its own: the fouls' id stays the fouls'
                markets[mid + "9"] = dict(m, marketId=mid + "9", marketName=f"Team To Have {got} Or More Shots On Target",
                                          marketType=f"TEAM_TO_HAVE_{got}_OR_MORE_SHOTS_ON_TARGET")
                del markets[mid]
    return _edit(SOT_EP, relabel)


def test_only_the_whole_team_sot_type_is_read():
    """Every market type Paddy's Shots tab lists (9 Dec 2026): the team's
    "N or more shots on target" is read, and nothing else there: not a
    team's plain shots, the match's shots or shots on target, the each-half
    markets or any player's; nor a first half (not seen for a team; named
    by the players')."""
    from scraper.parsers.pp_most import SOT_TYPE
    listed = _shots_card(json.loads(SOT_EP))["marketTypes"]
    read = {t: int(m.group(1)) for t in listed if (m := SOT_TYPE.fullmatch(t))}
    assert read == {f"TEAM_TO_HAVE_{n}_OR_MORE_SHOTS_ON_TARGET": n for n in range(3, 16)}
    for t in ("TEAM_TO_HAVE_7_OR_MORE_SHOTS", "MATCH_SHOTS_ON_TARGET", "MATCH_SHOTS",
              "HOME_TEAM_SHOTS_ON_TARGET_IN_EACH_HALF", "PLAYER_TO_HAVE_1_OR_MORE_SHOTS_ON_TARGET"):
        assert t in listed and not SOT_TYPE.fullmatch(t)
    for t in ("TEAM_TO_HAVE_5_OR_MORE_SHOTS_ON_TARGET_IN_1ST_HALF",
              "PLAYER_TO_HAVE_1_OR_MORE_SHOTS_ON_TARGET_INCLUDING_WOODWORK"):
        assert not SOT_TYPE.fullmatch(t)
    for t in ("TEAM_TO_HAVE_10_OR_MORE_SHOTS", "HOME_TEAM_SHOTS_ON_TARGET_IN_EACH_HALF"):
        assert not SOT_TYPE.search(t)


def test_the_arrival_event_page_gives_no_team_sot_so_a_watch_page_sends_none():
    """Popular lists no team shots on target and the arrival payload carries
    none: a watch page (no tab clicked) never sends one. Its saves and fouls
    are read as before; its shots markets (players', each half) are not."""
    body = json.loads(SOT_EP)
    popular = next(c for c in body["layout"]["cards"].values() if c["title"] == "Popular")
    assert not any(t.startswith("TEAM_TO_HAVE_") for t in popular["marketTypes"])
    rows = pp_most(None, _Cap([(M0, "http", EP, SOT_EP)]), now=M0 + 60)
    assert _sot(rows) == {}
    assert {r["market"] for r in rows} == {"team_fouls", "keeper_saves"}
    assert {(r["team"], r["n"]) for r in rows if r["market"] == "team_fouls"} == {
        (t, n) for t in ("Man City", "Chelsea") for n in (10, 11)}


def test_a_shots_click_on_a_clicked_page_gives_each_teams_sot_rows():
    rows = pp_most(None, _Cap([(M0, "http", EP, SOT_EP)],
                              pinned=[(M0 + 600, "http", EP, _shots_tab_event_page(), "tab:Shots")]),
                   now=M0 + 660)
    got = _sot(rows)
    assert set(got) == {(side, n) for side in ("home", "away") for n in (5, 6)}
    fouls = {(r["side"], r["n"]): r for r in rows if r["market"] == "team_fouls"}
    # the fouls' shape, `market` apart; the price the Shots payload carried
    for side in ("home", "away"):
        assert got[(side, 5)] == {**fouls[(side, 10)], "market": "team_sot", "n": 5}
    assert got[("home", 5)]["team"] == "Man City" and got[("away", 6)]["team"] == "Chelsea"


def test_a_sot_price_goes_stale_like_every_pp_most_price():
    """Back on Popular the page polls Popular's markets alone: a team's shots
    on target price lasts PRICE_FRESH_S from the Shots click that brought it."""
    cap = _Cap([(M0, "http", EP, SOT_EP)],
               pinned=[(M0 + 600, "http", EP, _shots_tab_event_page(), "tab:Shots")])
    assert len(_sot(pp_most(None, cap, now=M0 + 600 + PRICE_FRESH_S - 5))) == 4
    assert _sot(pp_most(None, cap, now=M0 + 600 + PRICE_FRESH_S + 5)) == {}


def test_the_shots_click_reaches_the_parser_through_the_pins(tmp_path):
    """The runner marks the click (`tab:Shots`); the event-page it brings is
    pinned, so it is read after the ring has rolled past it, and a page whose
    only event-page is the arrival (a watch page) has no team SOT."""
    from scraper.capture import PIN_WINDOW_S, Capture, DiskBudget
    from scraper.sites import SITES

    class _Page:
        def on(self, *_):
            pass

    cap = Capture(_Page(), tmp_path, DiskBudget(10), keep_first=SITES["paddypower"].keep_first)
    cap._keep("http", EP, SOT_EP)
    assert _sot(pp_most(None, cap)) == {}
    cap.mark("tab:Shots")
    cap._keep("http", EP, _shots_tab_event_page())
    cap._mark = (time.time() - PIN_WINDOW_S - 1, "tab:Shots")      # the pin window has passed
    other = (FIX / "2-prices-corners.json").read_text()
    for _ in range(cap.recent.maxlen + 5):
        cap._keep("http", PRICES, other)
    assert not any("TEAM_TO_HAVE_" in r[3] for r in cap.recent)
    assert len(_sot(pp_most(None, cap))) == 4
