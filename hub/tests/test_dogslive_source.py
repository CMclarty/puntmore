"""Live dogs fair prices: the dummy price source (slice 1; no page is loaded)."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from puntmore_hub.dogslive.source import DUMMY_TRACK, DummySource, PriceSource, to_tick

T0 = datetime(2026, 12, 1, 19, 0, 0, tzinfo=timezone.utc)


def secs(n: float) -> datetime:
    return T0 + timedelta(seconds=n)


def test_the_dummy_is_a_price_source_named_dummy():
    src = DummySource(rng=random.Random(1))
    assert isinstance(src, PriceSource)
    assert src.name == "dummy"


def test_one_invented_race_with_six_traps_and_an_off_time_ahead():
    snap = DummySource(rng=random.Random(1), nonrunner_p=0.0, lay_missing_p=0.0).read(T0)
    assert snap.source == "dummy"
    assert snap.race.track == DUMMY_TRACK == "Dummy Park"
    assert snap.race.off > T0 and snap.race.off.second == 0 and snap.race.off.tzinfo is not None
    assert sorted(snap.traps) == [1, 2, 3, 4, 5, 6]
    for back, lay in snap.traps.values():
        assert 1.01 <= back < lay <= 1000
    assert snap.priced_at == T0


def test_prices_drift_a_little_each_read():
    src = DummySource(rng=random.Random(2), nonrunner_p=0.0, lay_missing_p=0.0)
    first = src.read(T0)
    moved = 0
    prev = first
    for n in range(1, 31):
        snap = src.read(secs(n))
        assert snap.race == first.race                  # the same race
        for t, (back, _lay) in snap.traps.items():
            old = prev.traps[t][0]
            assert abs(back / old - 1) < 0.25           # a little, never a jump
        moved += snap.traps != prev.traps
        prev = snap
    assert moved >= 20                                   # most seconds something moved


def test_a_lay_price_is_sometimes_missing():
    src = DummySource(rng=random.Random(3), nonrunner_p=0.0, lay_missing_p=0.1)
    missing = sum(lay is None for n in range(200) for _b, lay in src.read(secs(n)).traps.values())
    assert missing > 0
    assert all(back is not None for n in range(200, 210) for back, _l in src.read(secs(n)).traps.values())


def test_a_new_race_every_few_minutes():
    src = DummySource(rng=random.Random(4), race_every_s=180)
    first = src.read(T0).race
    assert src.read(secs(179)).race == first
    second = src.read(secs(180)).race
    assert second != first and second.off > first.off


def test_a_race_may_have_a_non_runner():
    src = DummySource(rng=random.Random(5), race_every_s=1, nonrunner_p=1.0)
    snap = src.read(T0)
    assert len(snap.traps) == 5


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
