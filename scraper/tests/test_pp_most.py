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
        "market": "keeper_saves", "side": "home", "team": "Betis", "n": 3, "price": 1.5714,
        "fresh_at": _iso(S0 + 2)}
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
        "market": "team_fouls", "side": "home", "team": "Liverpool", "n": 10, "price": 1.125,
        "fresh_at": _iso(F0 + 30)}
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
        assert got[(side, 5)] == {**fouls[(side, 10)], "market": "team_sot", "n": 5,
                                  "fresh_at": _iso(M0 + 600)}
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


# WOPs ("What Odds Paddy", Paddy's prebuilt bet builders; Callum, 12 Dec 2026: the
# saves' and fouls' path, "I like that approach"). From the sweep's samples of
# 11 Dec 2026 (Liverpool v Leeds, pp-epl-most): the arrival event-page's five
# "#WhatOddsPaddy - ..." markets (PRE_MATCH_COMBO_-_...), every runner kept,
# 150 in all, cut into fixtures/pp_most/10-*, and the page's next price poll of
# those five markets into 11-*. Three WOPs per team are read; nothing else.

W0 = 1_797_000_000.0
WOP_EP = (FIX / "10-event-page-wop.json").read_text()
WOP_PRICES = (FIX / "11-prices-wop.json").read_text()
# The three WOPs' real prices on 11 Dec 2026: (Liverpool, Leeds).
WOPS = {"1g5c": (1.5714, 3.75), "2g6c": (3.25, 13.0), "1g5c2k": (2.25, 6.0)}


def _wop_payloads(ep=WOP_EP, prices=WOP_PRICES):
    return [(W0 + 0, "http", EP, ep), (W0 + 30, "http", PRICES, prices)]


def _wops(rows):
    return {(r["side"], r["wop"]): r for r in rows if r["market"] == "wop"}


def _wop_runner(body, name):
    """The market and runner of the WOP whose text is `name`."""
    return next((m, r) for m in body["attachments"]["markets"].values() for r in m["runners"]
                if r["runnerName"] == name)


A_HOME = "Liverpool scores 1+ goals & 5+ Liverpool corners"
B_HOME = "Liverpool scores 2+ goals & 6+ Liverpool corners"
C_HOME = "Liverpool to Score 1+ Goals; Liverpool 5+ Corners & Leeds 2+ Cards"


def test_the_three_wops_for_both_teams_come_off_the_arrival_event_page():
    rows = pp_most(None, _Cap(_wop_payloads()[:1]), now=W0 + 60)
    got = _wops(rows)
    assert set(got) == {(side, w) for w in WOPS for side in ("home", "away")}
    assert got[("home", "1g5c")] == {
        "home": "Liverpool", "away": "Leeds", "kickoff": "2026-12-12T15:00:00.000Z",
        "market": "wop", "side": "home", "team": "Liverpool", "wop": "1g5c", "price": 1.5714,
        "fresh_at": _iso(W0)}
    for w, (home, away) in WOPS.items():
        assert (got[("home", w)]["price"], got[("away", w)]["price"]) == (home, away)
        assert got[("home", w)]["team"] == "Liverpool" and got[("away", w)]["team"] == "Leeds"
    assert [r for r in rows if r["market"] != "wop"] == []      # nothing else in the fixture


def test_the_price_polls_keep_the_wops_fresh():
    """The page's getMarketPrices polls carry the WOP markets (all 150 runners,
    11 Dec 2026), so the rows last PRICE_FRESH_S from the newest poll."""
    later = W0 + PRICE_FRESH_S + 5
    assert _wops(pp_most(None, _Cap(_wop_payloads()[:1]), now=later)) == {}
    got = _wops(pp_most(None, _Cap(_wop_payloads()), now=later))
    assert {k: v["price"] for k, v in got.items()} == {
        (side, w): p[i] for w, p in WOPS.items() for i, side in enumerate(("home", "away"))}
    assert _wops(pp_most(None, _Cap(_wop_payloads()), now=W0 + 30 + PRICE_FRESH_S + 5)) == {}


def test_only_the_three_shapes_are_read_of_the_150_wop_runners():
    """The other WOPs on the same page, near misses among them, give no row."""
    from scraper.parsers.pp_most import wop_of
    body = json.loads(WOP_EP)
    names = [r["runnerName"] for m in body["attachments"]["markets"].values() for r in m["runners"]]
    assert len(names) == 150
    read = {n: wop_of(n, "Liverpool", "Leeds") for n in names}
    assert {n: w for n, w in read.items() if w} == {
        A_HOME: ("home", "Liverpool", "1g5c"), B_HOME: ("home", "Liverpool", "2g6c"),
        C_HOME: ("home", "Liverpool", "1g5c2k"),
        "Leeds scores 1+ goals & 5+ Leeds corners": ("away", "Leeds", "1g5c"),
        "Leeds scores 2+ goals & 6+ Leeds corners": ("away", "Leeds", "2g6c"),
        "Leeds to Score 1+ Goals; Leeds 5+ Corners & Liverpool 2+ Cards": ("away", "Leeds", "1g5c2k")}
    for near in ("Liverpool to Score 2+ Goals; Liverpool 5+ Corners & Leeds 2+ Cards",
                 "Leeds to Score 2+ Goals; Leeds 5+ Corners & Liverpool 2+ Cards",
                 "Liverpool 1+ Goals in Each Half; Liverpool 3+ Corners in Each Half & Leeds 1+ Cards in Each Half",
                 "Liverpool to Score 2+ Goals; Liverpool 6+ Corners & Leeds 3+ Cards",
                 "Leeds scores 3+ goals & 7+ Leeds corners",
                 "Liverpool to Score in Each Half & Liverpool 2+ Corners Each Half"):
        assert near in names and read[near] is None


def test_a_wop_names_the_events_own_teams_the_right_way_round():
    from scraper.parsers.pp_most import wop_of
    assert wop_of(A_HOME.upper(), "Liverpool", "Leeds") == ("home", "Liverpool", "1g5c")   # any case
    for name in ("Liverpool scores 1+ goals & 5+ Leeds corners",                   # goals and corners apart
                 "Liverpool to Score 1+ Goals; Liverpool 5+ Corners & Liverpool 2+ Cards",   # cards not the other
                 "Liverpool to Score 1+ Goals; Leeds 5+ Corners & Leeds 2+ Cards",
                 "Everton scores 1+ goals & 5+ Everton corners",                   # neither side
                 "Liverpool scores 1+ goals & 5+ Liverpool corners in Each Half"):
        assert wop_of(name, "Liverpool", "Leeds") is None, name
    # a team the event names otherwise is no row (never a guessed mapping)
    assert wop_of("Leeds scores 1+ goals & 5+ Leeds corners", "Liverpool", "Leeds United") is None


def test_an_event_named_otherwise_loses_every_wop_naming_that_team():
    """Leeds' three, and Liverpool's 1g5c2k, whose cards are "Leeds 2+ Cards"."""
    def rename(body):
        for ev in body["attachments"]["events"].values():
            ev["name"] = "Liverpool v Leeds United"
    got = _wops(pp_most(None, _Cap(_wop_payloads(_edit(WOP_EP, rename))[:1]), now=W0 + 60))
    assert set(got) == {("home", "1g5c"), ("home", "2g6c")}


def test_an_inactive_or_unpriced_wop_runner_is_dropped():
    def inactive(body):
        _wop_runner(body, C_HOME)[1]["runnerStatus"] = "SUSPENDED"
        _wop_runner(body, B_HOME)[1]["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"] = 1.0
    got = _wops(pp_most(None, _Cap(_wop_payloads(_edit(WOP_EP, inactive))[:1]), now=W0 + 60))
    assert set(got) == {(side, w) for w in WOPS for side in ("home", "away")} - {
        ("home", "1g5c2k"), ("home", "2g6c")}


def test_a_runner_the_poll_marks_inactive_is_dropped():
    ep = json.loads(WOP_EP)
    market, runner = _wop_runner(ep, A_HOME)
    poll = json.loads(WOP_PRICES)
    got = next(r for m in poll if m["marketId"] == market["marketId"] for r in m["runnerDetails"]
               if r["selectionId"] == runner["selectionId"])
    got["runnerStatus"] = "REMOVED"
    rows = _wops(pp_most(None, _Cap(_wop_payloads(prices=json.dumps(poll))), now=W0 + 60))
    assert ("home", "1g5c") not in rows and len(rows) == 5


def test_a_suspended_wop_market_gives_none_of_its_wops():
    """Five of the six are in "Up to 9/1"; Leeds' 2+ goals & 6+ corners is in "10/1 to 24/1"."""
    def suspend(body):
        _wop_runner(body, A_HOME)[0]["marketStatus"] = "SUSPENDED"
    got = _wops(pp_most(None, _Cap(_wop_payloads(_edit(WOP_EP, suspend))[:1]), now=W0 + 60))
    assert set(got) == {("away", "2g6c")}


def _copy_into(body, name, market_name, price):
    """The WOP `name` listed again, in another of the page's WOP markets."""
    _, runner = _wop_runner(body, name)
    other = next(m for m in body["attachments"]["markets"].values() if m["marketName"] == market_name)
    twin = json.loads(json.dumps(runner))
    twin["selectionId"] = 99999999
    twin["winRunnerOdds"]["trueOdds"]["decimalOdds"]["decimalOdds"] = price
    other["runners"].append(twin)


def test_a_wop_in_two_markets_at_one_price_is_one_row():
    ep = _edit(WOP_EP, lambda b: _copy_into(b, B_HOME, "#WhatOddsPaddy - Featured", 3.25))
    got = _wops(pp_most(None, _Cap(_wop_payloads(ep)[:1]), now=W0 + 60))
    assert len(got) == 6 and got[("home", "2g6c")]["price"] == 3.25
    assert sum(r["market"] == "wop" for r in pp_most(None, _Cap(_wop_payloads(ep)[:1]), now=W0 + 60)) == 6


def test_a_wop_in_two_markets_at_two_prices_is_no_row():
    ep = _edit(WOP_EP, lambda b: _copy_into(b, B_HOME, "#WhatOddsPaddy - Featured", 3.5))
    got = _wops(pp_most(None, _Cap(_wop_payloads(ep)[:1]), now=W0 + 60))
    assert set(got) == {(side, w) for w in WOPS for side in ("home", "away")} - {("home", "2g6c")}


def test_a_market_not_named_whatoddspaddy_is_not_read_as_a_wop():
    def rename(body):
        _wop_runner(body, A_HOME)[0]["marketName"] = "Up to 9/1"
    got = _wops(pp_most(None, _Cap(_wop_payloads(_edit(WOP_EP, rename))[:1]), now=W0 + 60))
    assert set(got) == {("away", "2g6c")}


def test_the_wop_fixtures_hold_payloads_only():
    """Cut from the response bodies: no request url, header or cookie."""
    for name in ("10-event-page-wop.json", "11-prices-wop.json"):
        text = (FIX / name).read_text()
        assert "http" not in text and "cookie" not in text.lower()


def test_the_other_captures_give_no_wop_rows():
    for payloads, now in ((_saves_payloads(), S0 + 60), (_fouls_payloads(), F0 + 60), (_payloads(), T0 + 60)):
        assert _wops(pp_most(None, _Cap(payloads), now=now)) == {}


# Team shots on target across click rounds (14 Dec 2026). The fault: on Render
# the SOT rows showed for about 15 minutes after a page was opened, then went.
# From the sweep's samples of 14 Dec 2026 (Hull v Tottenham, pp-epl-most,
# `market_tabs` ["Shots"]), response bodies only:
#   12-*  the event-page the first click on Shots brought (07:01:51): it alone
#         names TEAM_TO_HAVE_<N>_OR_MORE_SHOTS_ON_TARGET, N = 3..15;
#   13-*  the price poll 1 s after it (N = 3..13; 14 and 15 are never polled);
#   14-*  the price poll 2 s after a LATER click on Shots (07:30:15), a round the
#         job's status called "Shots clicked, nothing new": Paddy's page did not
#         fetch the Shots event-page again, but it did poll the Shots prices,
#         and they had moved (Hull 5+ 3.0 -> 2.875, Tottenham 8+ 3.75 -> 4.0);
#   15-*, 16-*  the arrival event-page's team fouls and a Popular poll of them.
# The page polls only the tab on screen, about every 5 s (on Popular two
# calls, ~0.2 MB and ~0.8 MB). The payloads are padded to their real sizes, so
# the capture's real caps (RING_BYTES, PIN_BYTES) act on them as they did live:
# within two minutes of the first round the Shots event-page had left the ring
# and the pins, nothing named the SOT markets any more, and every later Shots
# poll was read as prices of unknown markets.

H0 = 1_797_231_709.0                     # the first click on Shots, 14 Dec 2026 07:01:49 (UK)
HULL_SHOTS_EP = (FIX / "12-event-page-shots-sot.json").read_text()
HULL_SHOTS_POLL = (FIX / "13-prices-shots-sot.json").read_text()
HULL_SHOTS_POLL_LATER = (FIX / "14-prices-shots-sot-later.json").read_text()
HULL_ARRIVAL = (FIX / "15-event-page-arrival-fouls.json").read_text()
HULL_POPULAR_POLL = (FIX / "16-prices-popular-fouls.json").read_text()
POLL_EVERY_S = 5


def _sized(text, size):
    """A payload padded with JSON whitespace to its real size: it parses the same."""
    return text + " " * max(0, size - len(text))


class _Clock:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t


def _hull_page(tmp_path, monkeypatch):
    from scraper import capture as cap_mod
    from scraper.sites import SITES

    class _Page:
        def on(self, *_):
            pass

    clock = _Clock(H0 - 10)
    monkeypatch.setattr(cap_mod, "time", clock)
    site = SITES["paddypower"]
    cap = cap_mod.Capture(_Page(), tmp_path, cap_mod.DiskBudget(10), keep_first=site.keep_first,
                          price_poll=site.price_poll)
    cap._keep("http", EP, _sized(HULL_ARRIVAL, 392_000))           # the page's arrival
    return cap, clock


def _on_popular(cap, clock, seconds):
    """The page on Popular: its two price polls every POLL_EVERY_S."""
    end = clock.t + seconds
    while clock.t < end:
        clock.t += POLL_EVERY_S
        cap._keep("http", PRICES, _sized("[]", 210_000))
        cap._keep("http", PRICES, _sized(HULL_POPULAR_POLL, 770_000))


def _click_round(cap, clock, shots_payloads, first=False):
    """One click round as the live page answered it: Shots clicked, what it
    brought 2 s later, Shots on screen ~15 s (a poll each POLL_EVERY_S), then
    Popular clicked (on a page's first round its event-page comes again, as
    at 07:02:04) and left there."""
    cap.mark("tab:Shots")
    clock.t += 2
    for url, text in shots_payloads:
        cap._keep("http", url, text)
    for _ in range(2):
        clock.t += POLL_EVERY_S
        cap._keep("http", PRICES, shots_payloads[-1][1])
    clock.t += 3
    cap.mark("tab:Popular")
    if first:
        cap._keep("http", EP + "&tab=popular", _sized(HULL_ARRIVAL, 389_714))


def _sot_at(rows):
    return {(r["team"], r["n"]): r["price"] for r in rows if r["market"] == "team_sot"}


def test_sot_rows_outlive_the_ring_and_the_pins_after_the_first_round(tmp_path, monkeypatch):
    """14 Dec 2026, the fault: 64 rows handed at 07:02:14 (26 of them team
    SOT), 38 at 07:03:45, none of them SOT, while the prices were a minute
    old. The Shots event-page is the only payload naming the SOT markets;
    the tab keeps it, so its markets stay named for the page's life."""
    cap, clock = _hull_page(tmp_path, monkeypatch)
    _click_round(cap, clock, [(EP + "&tab=shots", _sized(HULL_SHOTS_EP, 343_000)),
                              (PRICES, _sized(HULL_SHOTS_POLL, 566_000))], first=True)
    _on_popular(cap, clock, 120)
    assert not any("TEAM_TO_HAVE_" in r[3] for r in cap.recent)
    assert not any("TEAM_TO_HAVE_" in r[3] for r in cap.pinned)     # the live caps had let it go
    rows = pp_most(None, cap, now=clock.t)
    got = _sot_at(rows)
    assert set(got) == {(t, n) for t in ("Hull", "Tottenham") for n in range(3, 16)}
    assert got[("Hull", 5)] == 3.0 and got[("Tottenham", 8)] == 3.75
    assert {r["n"] for r in rows if r["market"] == "team_fouls"} == set(range(9, 17))


def test_a_later_shots_click_brings_fresh_sot_prices_without_an_event_page(tmp_path, monkeypatch):
    """A later round's "Shots clicked, nothing new": no event-page, but the
    page polls the Shots prices while Shots is on screen. Those are read,
    named from the first round's event-page, with their own time."""
    cap, clock = _hull_page(tmp_path, monkeypatch)
    _click_round(cap, clock, [(EP + "&tab=shots", _sized(HULL_SHOTS_EP, 343_000)),
                              (PRICES, _sized(HULL_SHOTS_POLL, 566_000))], first=True)
    shots_ep_at = clock.t - 13
    _on_popular(cap, clock, 700)
    _click_round(cap, clock, [(PRICES, _sized(HULL_SHOTS_POLL_LATER, 571_000))])
    later_poll = clock.t - 3
    _on_popular(cap, clock, 120)
    rows = pp_most(None, cap, now=clock.t)
    got = _sot_at(rows)
    assert got[("Hull", 5)] == 2.875 and got[("Tottenham", 8)] == 4.0      # Paddy moved them
    assert got[("Hull", 3)] == 1.3
    sot = [r for r in rows if r["market"] == "team_sot" and r["n"] <= 13]
    assert len(sot) == 22
    assert {r["fresh_at"] for r in sot} == {_iso(later_poll)}
    # 14+ and 15+ are on the event-page only, never polled: they go once that
    # price is PRICE_FRESH_S old, never re-sent as new
    late = pp_most(None, cap, now=shots_ep_at + PRICE_FRESH_S + 1)
    assert {r["n"] for r in late if r["market"] == "team_sot"} == set(range(3, 14))


def test_a_sot_price_no_click_refreshes_goes_at_its_own_age(tmp_path, monkeypatch):
    """A round whose Shots click brings no poll leaves the last price as it
    was: sent with the time it was read, and not at all once PRICE_FRESH_S
    old. A remembered price is never sent as a new one."""
    cap, clock = _hull_page(tmp_path, monkeypatch)
    _click_round(cap, clock, [(EP + "&tab=shots", _sized(HULL_SHOTS_EP, 343_000)),
                              (PRICES, _sized(HULL_SHOTS_POLL, 566_000))], first=True)
    last_poll = clock.t - 3
    _on_popular(cap, clock, 600)
    cap.mark("tab:Shots")                       # clicked, and nothing came
    clock.t += 15
    cap.mark("tab:Popular")
    _on_popular(cap, clock, 120)
    rows = [r for r in pp_most(None, cap, now=clock.t) if r["market"] == "team_sot"]
    assert rows and {r["fresh_at"] for r in rows if r["n"] <= 13} == {_iso(last_poll)}
    assert [r for r in pp_most(None, cap, now=last_poll + PRICE_FRESH_S + 1)
            if r["market"] == "team_sot"] == []
    fouls = [r for r in pp_most(None, cap, now=last_poll + PRICE_FRESH_S + 1)
             if r["market"] == "team_fouls"]
    assert len(fouls) == 16                     # Popular's own prices are polled all along


def test_every_per_team_and_wop_row_says_when_its_price_was_read():
    """`fresh_at` (ISO 8601, UTC): the time of the newest payload carrying
    the price, which Render ages it from."""
    rows = pp_most(None, _Cap(_saves_payloads()), now=S0 + 60)
    assert rows and all(r["fresh_at"] == _iso(S0 + 2) for r in _saves(rows).values())
    rows = pp_most(None, _Cap(_wop_payloads()), now=W0 + 60)
    assert {r["fresh_at"] for r in _wops(rows).values()} == {_iso(W0 + 30)}


def test_the_hull_fixtures_hold_payloads_only():
    """Cut from the response bodies: no request url, header or cookie."""
    for n in range(12, 17):
        (path,) = FIX.glob(f"{n}-*.json")
        text = path.read_text()
        assert "http" not in text and "cookie" not in text.lower()


def _iso(ts):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_sot_rows_survive_the_cap_filled_by_large_popular_polls(tmp_path, monkeypatch):
    """Re-review of 14 Dec 2026: the byte cap on what a tab keeps must never
    cost the Shots list (Paddy sends it once) nor the Shots poll while
    Popular holds older polls of its own. Popular's polls of several market
    sets (the real fouls poll and parts of it), 1.6 MB each, fill the cap;
    the SOT rows still come."""
    from scraper import capture as cap_mod
    cap, clock = _hull_page(tmp_path, monkeypatch)
    cap.mark("tab:Shots")
    clock.t += 2
    cap._keep("http", EP + "&tab=shots", _sized(HULL_SHOTS_EP, 300_000))
    cap._keep("http", PRICES, _sized(HULL_SHOTS_POLL, 300_000))
    shots_poll = clock.t
    clock.t += 13
    cap.mark("tab:Popular")
    popular = json.loads(HULL_POPULAR_POLL)
    for k in range(len(popular), len(popular) - 5, -1):     # five market sets
        clock.t += 1
        cap._keep("http", PRICES, _sized(json.dumps(popular[:k]), 1_600_000))
    held = cap.clicked
    assert sum(len(r[3]) for r in held if r[2] == PRICES) <= cap_mod.CLICKED_BYTES
    assert [r[0] for r in held if r[4] == "tab:Shots"] == [shots_poll, shots_poll]
    _on_popular(cap, clock, 120)                       # the ring and the pins roll on
    rows = [r for r in pp_most(None, cap, now=clock.t) if r["market"] == "team_sot"]
    assert len(rows) == 26 and {r["fresh_at"] for r in rows} == {_iso(shots_poll)}
