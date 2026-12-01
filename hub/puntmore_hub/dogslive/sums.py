"""Trap-group fair prices, by Callum's method (his skill `trap-group-fair-odds`).

For each trap the chance is the average of 1/back and 1/lay, or 1/back alone when there is no
lay price. A trap with no price (a non-runner, or no back price) is left out. The chances are
scaled to total 100%, and a group's fair price is 1 over the sum of its traps' scaled chances.

The fraction is the skill's code exactly: `Fraction(decimal - 1).limit_denominator(20)`, from
the unrounded decimal. The skill's printed example gives Inside as 3/2 where its code gives
29/19 for the same table; the code is followed here (`tests/test_dogslive_sums.py`).
"""
from __future__ import annotations

from fractions import Fraction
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


def fraction(decimal: float) -> str:
    """A decimal price as a fraction, the skill's way."""
    f = Fraction(decimal - 1).limit_denominator(20)
    return f"{f.numerator}/{f.denominator}"


def fair_prices(traps: Mapping[int, tuple[Price, Price]]) -> dict[str, Optional[dict]]:
    """The four groups' fair prices from each trap's (back, lay): `{"decimal": 2.52,
    "fraction": "29/19"}` per group, or None for a group none of whose traps has a price."""
    chances = {t: c for t, (back, lay) in traps.items() if (c := chance(back, lay)) is not None}
    book = sum(chances.values())
    out: dict[str, Optional[dict]] = {}
    for name, members in GROUPS.items():
        share = sum(chances[t] for t in members if t in chances)
        if book <= 0 or share <= 0:
            out[name] = None
            continue
        p = share / book            # the group's scaled chance, as the skill works it
        dec = 1 / p
        out[name] = {"decimal": round(dec, 2), "fraction": fraction(dec)}
    return out
