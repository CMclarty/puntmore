"""Live dogs fair prices: the price source and the dummy (no page is loaded).

A source has the day's card, `card(now)`, and prices for one race at a time, `read(race_id,
now)`. The race in focus is always the next on the card to go off (`focus`)."""
from __future__ import annotations

import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from puntmore_hub.dogslive.source import (DUMMY_TRACKS, RACES_PER_TRACK, DummySource, PriceSource,
                                          Race, focus, gone_off, to_tick, upcoming)

T0 = datetime(2026, 12, 1, 19, 0, 0, tzinfo=timezone.utc)
FIRST = T0 + timedelta(minutes=2)


def secs(n: float) -> datetime:
    return T0 + timedelta(seconds=n)


def dummy(**kw) -> DummySource:
    kw.setdefault("rng", random.Random(1))
    kw.setdefault("first_off", FIRST)
    return DummySource(**kw)


# --- focus ----------------------------------------------------------------------------------

A = Race("a", "Dummy Park", T0 + timedelta(minutes=4))
B = Race("b", "Pretend Lane", T0 + timedelta(minutes=8))
C = Race("c", "Madeup Meadows", T0 + timedelta(minutes=12))


def test_the_focus_is_the_next_race_to_go_off_whatever_the_card_order():
    assert focus([C, A, B], T0) == A
    assert [r.id for r in upcoming([C, A, B], T0)] == ["a", "b", "c"]


def test_a_race_has_gone_off_at_its_off_time_to_the_second():
    assert not gone_off(A, A.off - timedelta(seconds=1))
    assert gone_off(A, A.off)
    assert focus([A, B, C], A.off - timedelta(seconds=1)) == A
    assert focus([A, B, C], A.off) == B
    assert focus([A, B, C], C.off) is None


# --- the dummy's card -----------------------------------------------------------------------

def test_the_dummy_is_a_price_source_named_dummy():
    src = dummy()
    assert isinstance(src, PriceSource) and src.name == "dummy"


def test_a_day_is_three_invented_tracks_of_eight_races_interleaved():
    card = dummy(gap_s=240).card(T0)
    assert len(card) == 24
    assert Counter(r.track for r in card) == {t: RACES_PER_TRACK for t in DUMMY_TRACKS}
    assert DUMMY_TRACKS == ("Dummy Park", "Pretend Lane", "Madeup Meadows")
    assert [r.track for r in card[:4]] == ["Dummy Park", "Pretend Lane", "Madeup Meadows", "Dummy Park"]
    gaps = {(b.off - a.off).total_seconds() for a, b in zip(card, card[1:])}
    assert gaps == {240}
    assert len({r.id for r in card}) == 24
    assert card[0].off == FIRST and all(r.off.tzinfo is not None for r in card)


def test_the_first_off_is_set_a_few_minutes_ahead_on_the_minute_when_not_given():
    card = DummySource(rng=random.Random(1)).card(T0 + timedelta(seconds=17))
    assert card[0].off == T0 + timedelta(minutes=3)


def test_the_card_rolls_so_there_are_always_races_ahead():
    src = dummy(gap_s=60, roll_at=6)
    for minute in range(0, 24 * 60 * 2, 7):                  # two days of the dummy's racing
        now = secs(minute * 60)
        ahead = upcoming(src.card(now), now)
        assert len(ahead) >= 6, minute
    # Near the end of a day the next day's card is out as well.
    late = FIRST + timedelta(seconds=60 * 19 + 30)           # races 20-23 of the day still to go
    card = src.card(late)
    assert len(card) == 48 and len(upcoming(card, late)) == 28


def test_race_ids_are_stable_for_the_day():
    src = dummy()
    assert [r.id for r in src.card(T0)] == [r.id for r in src.card(secs(300))]


# --- the dummy's prices ---------------------------------------------------------------------

def test_prices_are_read_for_the_race_asked_only():
    src = dummy(nonrunner_p=0.0, lay_missing_p=0.0)
    race = src.card(T0)[0]
    snap = src.read(race.id, T0)
    assert snap.source == "dummy" and snap.race == race and snap.priced_at == T0
    assert sorted(snap.traps) == [1, 2, 3, 4, 5, 6]
    for back, lay in snap.traps.values():
        assert 1.01 <= back < lay <= 1000
    assert src.read("no-such-race", T0) is None


def test_prices_drift_a_little_each_read():
    src = dummy(rng=random.Random(2), nonrunner_p=0.0, lay_missing_p=0.0)
    race = src.card(T0)[0]
    prev = src.read(race.id, T0)
    moved = 0
    for n in range(1, 31):
        snap = src.read(race.id, secs(n))
        for t, (back, _lay) in snap.traps.items():
            assert abs(back / prev.traps[t][0] - 1) < 0.25
        moved += snap.traps != prev.traps
        prev = snap
    assert moved >= 20


def test_a_new_race_in_focus_starts_its_own_prices():
    src = dummy(rng=random.Random(4), nonrunner_p=0.0)
    first, second = src.card(T0)[:2]
    a = src.read(first.id, T0)
    b = src.read(second.id, secs(1))
    assert b.race == second and b.traps != a.traps


def test_a_lay_price_is_sometimes_missing():
    src = dummy(rng=random.Random(3), nonrunner_p=0.0, lay_missing_p=0.1)
    race = src.card(T0)[0]
    missing = sum(lay is None for n in range(100) for _b, lay in src.read(race.id, secs(n)).traps.values())
    assert missing > 0


def test_a_race_may_have_a_non_runner():
    src = dummy(nonrunner_p=1.0)
    race = src.card(T0)[0]
    assert len(src.read(race.id, T0).traps) == 5


def test_prices_sit_on_betfairs_ladder():
    assert to_tick(1.234) == 1.23
    assert to_tick(2.03) == 2.02
    assert to_tick(3.33) == 3.3
    assert to_tick(4.47) == 4.4
    assert to_tick(7.1) == 7.0
    assert to_tick(13.7) == 13.5
    assert to_tick(25.4) == 25
    assert to_tick(0.5) == 1.01
    assert to_tick(5000) == 1000
    assert to_tick(4.47, up=True) == 4.5
