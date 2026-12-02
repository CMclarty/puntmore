"""The two files the reader writes, each atomically (a temp file, then a rename).

`live.json`, the hand-off to the Hub's live dogs service (`hub/puntmore_hub/dogslive/betfair.py`
reads it; the two are one contract, pinned by `tests/test_contract.py`). Written once a second:

    {"v": 1, "source": "betfair", "written_at": "<ISO UTC>", "signed_in": true | false,
     "card": [{"id": "1.266268675", "track": "Sheffield", "off": "<ISO UTC>"}, ...],
     "card_read_at": "<ISO UTC>" | null,
     "focus": null | {"id": ..., "track": ..., "off": ..., "read_at": "<ISO UTC>" | null,
                      "live": true | false, "why": null | "<why not live>",
                      "traps": [{"trap": 1, "back": 3.5, "lay": 4.4}, ...]}}

`traps` is empty unless `live` is true, and `live` is true only for a race read signed in, this
second, with nothing unseen on its page: the file never carries a signed-out (delayed) price.

`status.json`, for a person (`python -m dogsreader status`): what the reader is doing and, when
it is not reading, why.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .pages import CardRace, RaceRead

VERSION = 1
SOURCE = "betfair"


def iso(t: Optional[datetime]) -> Optional[str]:
    return t.astimezone(timezone.utc).isoformat() if t is not None else None


def write_json(path: Path, doc: dict) -> None:
    """Atomic: the reader of the file sees the old one or the new one, never half of either."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(doc, fh, separators=(",", ":"))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _race(r: CardRace) -> dict:
    return {"id": r.id, "track": r.track, "off": iso(r.off)}


def live_doc(now: datetime, *, signed_in: bool, card: list[CardRace], card_read_at: Optional[datetime],
             focus: Optional[CardRace], read: Optional[RaceRead], read_at: Optional[datetime],
             why: Optional[str]) -> dict:
    """The hand-off. `why` is the reason the focus race is not live (None when it is)."""
    doc = {"v": VERSION, "source": SOURCE, "written_at": iso(now), "signed_in": bool(signed_in),
           "card": [_race(r) for r in card], "card_read_at": iso(card_read_at), "focus": None}
    if focus is not None:
        live = why is None and signed_in and read is not None and read.ok and bool(read.traps)
        doc["focus"] = {
            **_race(focus), "read_at": iso(read_at), "live": live,
            "why": None if live else (why or (read.why if read is not None else None) or "not read"),
            "traps": ([{"trap": t, "back": b, "lay": l} for t, (b, l) in sorted(read.traps.items())]
                      if live else []),
        }
    return doc


def read_json(path: Path) -> Optional[dict]:
    try:
        doc = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None
