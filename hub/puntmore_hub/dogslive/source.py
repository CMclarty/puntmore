"""Where live dogs prices come from: a price source, and the one there is in slice 1, the dummy.

A price source reads one race's win market and returns a `Snapshot`: the race (track, off time),
each trap's best back and best lay, and when it read them; or None when it has no race to show.
The dummy invents all of it (Callum, 1 Dec 2026: "that's fine, can use dummy prices for now") and
loads no page. The later Betfair reader is a service of its own, separate from the Scraper, and
signed in, since Betfair shows old odds to a visitor who is not (the register, 1 Dec 2026).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Protocol, runtime_checkable

DUMMY_TRACK = "Dummy Park"        # invented; no real track is named


@dataclass(frozen=True)
class Race:
    track: str
    off: datetime                 # the off time, UTC


@dataclass(frozen=True)
class Snapshot:
    source: str                   # "dummy" for invented prices; the page says so
    race: Race
    traps: dict[int, tuple[Optional[float], Optional[float]]]   # trap -> (best back, best lay)
    priced_at: datetime           # when the source read these prices, UTC


@runtime_checkable
class PriceSource(Protocol):
    name: str

    def read(self, now: datetime) -> Optional[Snapshot]:
        """The race's prices now, or None with no race to show."""


# Betfair's price ladder: up to each bound, the step between prices.
_LADDER = ((2.0, 0.01), (3.0, 0.02), (4.0, 0.05), (6.0, 0.1), (10.0, 0.2), (20.0, 0.5),
           (30.0, 1.0), (50.0, 2.0), (100.0, 5.0), (1000.0, 10.0))


def to_tick(price: float, up: bool = False) -> float:
    """`price` moved onto Betfair's ladder (down, or up), within 1.01 to 1000."""
    if price <= 1.01:
        return 1.01
    if price >= 1000:
        return 1000.0
    low = 1.0
    for bound, step in _LADDER:
        if price < bound or bound == 1000.0:
            n = (price - low) / step
            n = math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)
            return round(max(1.01, min(1000.0, low + n * step)), 2)
        low = bound
    return 1000.0   # not reached


class DummySource:
    """One invented race at a time at Dummy Park: six traps (sometimes five, a non-runner), each
    with a back and a lay price that drift a little on every read (the service reads once a
    second), a lay now and then missing, and a new race every `race_every_s` seconds."""

    name = "dummy"

    def __init__(self, rng: Optional[random.Random] = None, *, race_every_s: float = 180.0,
                 lay_missing_p: float = 0.03, nonrunner_p: float = 0.2, drift: float = 0.02):
        self.rng = rng or random.Random()
        self.race_every_s = race_every_s
        self.lay_missing_p = lay_missing_p
        self.nonrunner_p = nonrunner_p
        self.drift = drift
        self._race: Optional[Race] = None
        self._started: Optional[datetime] = None
        self._weights: dict[int, float] = {}

    def _new_race(self, now: datetime) -> None:
        # The off a few minutes ahead, on the minute.
        ahead = now + timedelta(seconds=self.race_every_s + 60)
        off = ahead.replace(second=0, microsecond=0)
        self._race = Race(track=DUMMY_TRACK, off=off)
        self._started = now
        traps = [1, 2, 3, 4, 5, 6]
        if self.rng.random() < self.nonrunner_p:
            traps.remove(self.rng.choice(traps))
        self._weights = {t: self.rng.uniform(0.5, 3.0) for t in traps}

    def read(self, now: datetime) -> Snapshot:
        if self._race is None or (now - self._started).total_seconds() >= self.race_every_s:
            self._new_race(now)
        else:
            for t in self._weights:
                self._weights[t] *= math.exp(self.rng.gauss(0.0, self.drift))
        total = sum(self._weights.values())
        traps: dict[int, tuple[Optional[float], Optional[float]]] = {}
        for t, w in sorted(self._weights.items()):
            fair = total / w
            back = to_tick(fair * 0.97)
            # At least one tick above the back price, as on the exchange.
            lay = max(to_tick(fair * 1.03, up=True), to_tick(back + 0.005, up=True))
            if self.rng.random() < self.lay_missing_p:
                lay = None
            traps[t] = (back, lay)
        return Snapshot(source=self.name, race=self._race, traps=traps, priced_at=now)
