"""Trap-group fair prices, by Callum's method (his skill `trap-group-fair-odds`).

For each trap the chance is the average of 1/back and 1/lay, or 1/back alone when there is no
lay price. A trap with no price (a non-runner, or no back price) is left out. The chances are
scaled to total 100%, and a group's fair price is 1 over the sum of its traps' scaled chances.

Decimal only, to two places: Callum, 1 Dec 2026, "give numbers in decimel on the dog tool". The
skill's fractions are not worked or sent.
"""
from __future__ import annotations

from typing import Mapping, Optional

GROUPS: dict[str, tuple[int, ...]] = {
    "inside": (1, 2, 3),
    "outside": (4, 5, 6),
    "odds": (1, 3, 5),
    "evens": (2, 4, 6),
}

Price = Optional[float]


def _ok(price: Price) -> bool:
    return price is not None and price > 1.0


def chance(back: Price, lay: Price) -> Optional[float]:
    """One trap's chance: the average of 1/back and 1/lay, 1/back with no lay, None with no
    back price."""
    if not _ok(back):
        return None
    if not _ok(lay):
        return 1 / back
    return (1 / back + 1 / lay) / 2


def fair_prices(traps: Mapping[int, tuple[Price, Price]]) -> dict[str, Optional[float]]:
    """The four groups' fair prices from each trap's (back, lay), decimal to two places, or
    None for a group none of whose traps has a price."""
    chances = {t: c for t, (back, lay) in traps.items() if (c := chance(back, lay)) is not None}
    book = sum(chances.values())
    out: dict[str, Optional[float]] = {}
    for name, members in GROUPS.items():
        share = sum(chances[t] for t in members if t in chances)
        if book <= 0 or share <= 0:
            out[name] = None
            continue
        p = share / book            # the group's scaled chance, as the skill works it
        out[name] = round(1 / p, 2)
    return out
