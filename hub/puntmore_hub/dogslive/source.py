"""Where live dogs prices come from: a price source, and the one there is so far, the dummy.

A price source has the day's card, `card(now)`: every race on it (id, track, off time), as the
exchange lists them. Prices are read for ONE race at a time, `read(race_id, now)`: a `Snapshot`
of that race's traps, each trap's best back and best lay, and when they were read; or None when
the source cannot price it. The later Betfair reader watches one race page at a time, so the
service asks for one race only: the race in focus, always the next on the card to go off
(Callum, 1 Dec 2026: "it CAN look at the upcoming races, but it should only pull live prices for
the race in focus at that time").

The dummy invents all of it (Callum, 1 Dec 2026: "that's fine, can use dummy prices for now") and
loads no page. The real source is `betfair.py`, the Betfair reader's hand-off file: the reader
(`dogsreader/`) is a service of its own, separate from the Scraper, and signed in, since Betfair
shows old odds to a visitor who is not (the register, 1 and 2 Dec 2026).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, Protocol, runtime_checkable

# Invented; no real track is named. The dummy's day is three meetings of eight races.
DUMMY_TRACKS = ("Dummy Park", "Pretend Lane", "Madeup Meadows")
DUMMY_TRACK = DUMMY_TRACKS[0]
RACES_PER_TRACK = 8


@dataclass(frozen=True)
class Race:
    id: str                       # the source's own id for the race, stable for the day
    track: str
    off: datetime                 # the scheduled off time, UTC


@dataclass(frozen=True)
class Snapshot:
    source: str                   # "dummy" for invented prices; the page says so
    race: Race
    traps: dict[int, tuple[Optional[float], Optional[float]]]   # trap -> (best back, best lay)
    priced_at: datetime           # when the source read these prices, UTC


@runtime_checkable
class PriceSource(Protocol):
    name: str

    def card(self, now: datetime) -> list[Race]:
        """The day's races, in any order; ones that have gone off may be included."""

    def read(self, race_id: str, now: datetime) -> Optional[Snapshot]:
        """One race's prices now, or None when the source cannot price it."""


def gone_off(race: Race, now: datetime) -> bool:
    """A race has gone off once its scheduled off time is reached, to the second (the builder's
    call: the exchange's own "off" is not read yet)."""
    return now >= race.off


def upcoming(card: list[Race], now: datetime) -> list[Race]:
    """The races still to go off, in off-time order (ties by track, then id)."""
    return sorted((r for r in card if not gone_off(r, now)), key=lambda r: (r.off, r.track, r.id))


def focus(card: list[Race], now: datetime) -> Optional[Race]:
    """The race in focus: always the next on the card to go off; at its off, the one after."""
    ahead = upcoming(card, now)
    return ahead[0] if ahead else None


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
    """An invented day: three invented tracks of eight races each, interleaved `gap_s` apart
    (Dummy Park, Pretend Lane, Madeup Meadows, Dummy Park, ...), so each track runs every three
    gaps. When fewer than `roll_at` races are left ahead, the next day's 24 are added, so there
    are always races ahead. Prices exist only for the race asked for: six traps (sometimes five,
    a non-runner), back and lay drifting a little on each read (the service reads once a second),
    a lay now and then missing. Asked for another race, it starts that race's prices afresh."""

    name = "dummy"

    def __init__(self, rng: Optional[random.Random] = None, *, gap_s: float = 240.0,
                 first_off: Optional[datetime] = None, roll_at: int = 6,
                 lay_missing_p: float = 0.03, nonrunner_p: float = 0.2, drift: float = 0.02):
        self.rng = rng or random.Random()
        self.gap_s = gap_s
        self.first_off = first_off           # set on the first card() when not given
        self.roll_at = roll_at
        self.lay_missing_p = lay_missing_p
        self.nonrunner_p = nonrunner_p
        self.drift = drift
        self._race_id: Optional[str] = None
        self._weights: dict[int, float] = {}

    @property
    def per_day(self) -> int:
        return len(DUMMY_TRACKS) * RACES_PER_TRACK

    def _race(self, n: int) -> Race:
        day, i = divmod(n, self.per_day)
        track = DUMMY_TRACKS[i % len(DUMMY_TRACKS)]
        number = i // len(DUMMY_TRACKS) + 1
        off = self.first_off + timedelta(seconds=self.gap_s * n)
        return Race(id=f"dummy-{day}-{track.lower().replace(' ', '-')}-r{number}", track=track, off=off)

    def card(self, now: datetime) -> list[Race]:
        if self.first_off is None:
            # The first race a few minutes ahead, on the minute.
            self.first_off = (now + timedelta(minutes=3)).replace(second=0, microsecond=0)
        elapsed = (now - self.first_off).total_seconds()
        n_next = max(0, math.floor(elapsed / self.gap_s) + 1) if elapsed >= 0 else 0
        day = n_next // self.per_day
        end = (day + 1) * self.per_day
        if end - n_next < self.roll_at:
            end += self.per_day                # roll: the next day's card is out
        return [self._race(n) for n in range(day * self.per_day, end)]

    def _find(self, race_id: str, now: datetime) -> Optional[Race]:
        return next((r for r in self.card(now) if r.id == race_id), None)

    def read(self, race_id: str, now: datetime) -> Optional[Snapshot]:
        race = self._find(race_id, now)
        if race is None:
            return None
        if race_id != self._race_id:
            self._race_id = race_id
            traps = [1, 2, 3, 4, 5, 6]
            if self.rng.random() < self.nonrunner_p:
                traps.remove(self.rng.choice(traps))
            self._weights = {t: self.rng.uniform(0.5, 3.0) for t in traps}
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
        return Snapshot(source=self.name, race=race, traps=traps, priced_at=now)
