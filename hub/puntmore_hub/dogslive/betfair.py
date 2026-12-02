"""The real price source: the Betfair reader's hand-off file (stdlib only; `hub/` loads no page).

The Betfair reader (`dogsreader/`, its own service, unit puntmore-dogsreader) reads Betfair's
greyhound card and ONE race page, the race in focus, signed in, and writes `live.json` once a
second (`dogsreader/handoff.py` is the format; `dogsreader/tests/test_contract.py` holds the two
sides to it). This source only reads that file:

- `card(now)`: the races on it, while the reader read the card within `CARD_MAX_AGE_S`;
  otherwise none, so the service posts nothing.
- `read(race_id, now)`: that race's best back and best lay per trap, only when ALL of: the file
  was written within `MAX_AGE_S`, the reader says it is signed in, its race in focus is this
  race, it marks the race live, the read itself is within `MAX_AGE_S`, and it carries at least
  `MIN_RUNNERS` traps, each with a back price on Betfair's ladder and a lay (when there is one)
  on the ladder and above its back. One bad trap and the whole read is refused.
  Anything less is None: the service posts nothing and the page shows the prices as old within
  5 s, then "waiting" when the focus moves. A signed-out (delayed) price is never handed over:
  the reader writes none, and this source would refuse one.

Chosen by `PUNTMORE_DOGSLIVE_SOURCE=betfair` (the dummy stays the default); the file is
`PUNTMORE_DOGSREADER_FILE` (default `dogsreader/data/live.json` in the checkout). Its name,
"betfair", is what the page is sent as `source`, so the page's "Dummy prices" label is off.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from .source import Race, Snapshot

log = logging.getLogger("puntmore.dogslive.betfair")

VERSION = 1
MAX_AGE_S = 3.0            # the file and its read: the reader writes every second
CARD_MAX_AGE_S = 1800.0    # the card: the reader reads it every 30 s and reloads it every 15 min
MIN_RUNNERS = 5            # traps with a back price, as the reader requires (dogsreader/pages.py)

# Betfair's price ladder: up to each bound (inclusive), the step from the bound before, in
# hundredths. The reader reads only prices on it; this side checks again.
_LADDER = ((200, 1), (300, 2), (400, 5), (600, 10), (1000, 20), (2000, 50), (3000, 100),
           (5000, 200), (10000, 500), (100000, 1000))


def on_ladder(p: float) -> bool:
    c = round(p * 100)
    if abs(c - p * 100) > 1e-6 or not 101 <= c <= 100000:
        return False
    low = 100
    for bound, step in _LADDER:
        if c <= bound:
            return (c - low) % step == 0
        low = bound
    return False


def _when(raw) -> Optional[datetime]:
    if not isinstance(raw, str):
        return None
    try:
        t = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _price(raw) -> tuple[bool, Optional[float]]:
    if raw is None:
        return True, None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not on_ladder(raw):
        return False, None
    return True, float(raw)


class BetfairFileSource:
    name = "betfair"

    def __init__(self, path: Path, max_age_s: float = MAX_AGE_S, card_max_age_s: float = CARD_MAX_AGE_S):
        self.path = Path(path)
        self.max_age_s = max_age_s
        self.card_max_age_s = card_max_age_s
        self._said: Optional[str] = None

    def _say(self, why: str) -> None:
        """Log why the file gives nothing, once per change of reason."""
        if why != self._said:
            log.info("Betfair reader's file: %s", why)
            self._said = why

    def _doc(self) -> Optional[dict]:
        try:
            doc = json.loads(self.path.read_text())
        except FileNotFoundError:
            self._say(f"no {self.path} (is puntmore-dogsreader running?)")
            return None
        except (OSError, ValueError) as exc:
            self._say(f"unreadable ({type(exc).__name__})")
            return None
        if not isinstance(doc, dict) or doc.get("v") != VERSION or doc.get("source") != self.name:
            self._say(f"not a version {VERSION} hand-off")
            return None
        return doc

    @staticmethod
    def _races(doc: dict) -> Optional[list[Race]]:
        out = []
        for r in doc.get("card") or []:
            if not isinstance(r, dict):
                return None
            off = _when(r.get("off"))
            rid, track = r.get("id"), r.get("track")
            if off is None or not isinstance(rid, str) or not rid or not isinstance(track, str) or not track:
                return None
            out.append(Race(id=rid, track=track, off=off))
        return out

    def card(self, now: datetime) -> list[Race]:
        doc = self._doc()
        if doc is None:
            return []
        read_at = _when(doc.get("card_read_at"))
        if read_at is None or (now - read_at).total_seconds() > self.card_max_age_s:
            self._say("no card read in the last %.0f min" % (self.card_max_age_s / 60))
            return []
        races = self._races(doc)
        if races is None:
            self._say("a race on the card could not be read")
            return []
        return races

    def read(self, race_id: str, now: datetime) -> Optional[Snapshot]:
        doc = self._doc()
        if doc is None:
            return None
        written = _when(doc.get("written_at"))
        if written is None or abs((now - written).total_seconds()) > self.max_age_s:
            self._say("old: the reader has not written for over %.0f s" % self.max_age_s)
            return None
        if doc.get("signed_in") is not True:
            self._say("the reader is not signed in")
            return None
        focus = doc.get("focus")
        if not isinstance(focus, dict) or focus.get("id") != race_id:
            self._say("the reader's race in focus is not the Hub's")
            return None
        if focus.get("live") is not True:
            self._say(f"not live: {focus.get('why') or 'no reason given'}")
            return None
        read_at = _when(focus.get("read_at"))
        if read_at is None or abs((now - read_at).total_seconds()) > self.max_age_s:
            self._say("the race's last read is over %.0f s old" % self.max_age_s)
            return None
        races = self._races(doc) or []
        race = next((r for r in races if r.id == race_id), None)   # its line on the card, as posted
        if race is None:
            self._say("the race in focus is not on the reader's card")
            return None
        traps: dict[int, tuple[Optional[float], Optional[float]]] = {}
        for t in focus.get("traps") or []:
            if not isinstance(t, dict):
                return None
            n = t.get("trap")
            ok_b, back = _price(t.get("back"))
            ok_l, lay = _price(t.get("lay"))
            if (isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 6 or n in traps
                    or not (ok_b and ok_l) or back is None or (lay is not None and lay <= back)):
                self._say("a trap could not be read")
                return None
            traps[n] = (back, lay)
        if len(traps) < MIN_RUNNERS:
            self._say(f"only {len(traps)} traps (at least {MIN_RUNNERS})")
            return None
        self._said = None
        return Snapshot(source=self.name, race=race, traps=traps, priced_at=read_at)
