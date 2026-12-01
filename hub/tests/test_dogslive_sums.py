"""Live dogs fair prices: the sums, Callum's method (his skill `trap-group-fair-odds`).

For each trap the chance is the average of 1/back and 1/lay (1/back alone with no lay); a trap
with no price is left out; the chances are scaled to total 100%; a group's fair price is 1 over
the sum of its traps' scaled chances, in decimal only (Callum, 1 Dec 2026: "give numbers in
decimel on the dog tool").
"""
from __future__ import annotations

import pytest

from puntmore_hub.dogslive.sums import GROUPS, chance, fair_prices

# The skill's own worked example, its `runners` table.
SKILL = {1: (8.2, 8.8), 2: (5.6, 5.8), 3: (9.6, 11), 4: (4.5, 4.7), 5: (17.5, 21), 6: (3.05, 3.15)}


def test_the_groups_are_callums():
    assert GROUPS == {"inside": (1, 2, 3), "outside": (4, 5, 6), "odds": (1, 3, 5), "evens": (2, 4, 6)}


def test_a_traps_chance_is_the_average_of_back_and_lay():
    assert chance(4.0, 5.0) == pytest.approx((0.25 + 0.2) / 2)


def test_with_no_lay_the_chance_is_one_over_back():
    assert chance(4.0, None) == pytest.approx(0.25)


def test_a_trap_with_no_back_price_has_no_chance():
    assert chance(None, 5.0) is None
    assert chance(None, None) is None


def test_all_six_present_matches_the_skills_example():
    """The skill prints Inside 2.52, Outside 1.66, Odds 3.67, Evens 1.37 for this table."""
    assert fair_prices(SKILL) == {"inside": 2.52, "outside": 1.66, "odds": 3.67, "evens": 1.37}


def test_decimals_only_no_fractions():
    assert all(isinstance(v, float) for v in fair_prices(SKILL).values())


def test_the_scaled_chances_total_one_so_the_complementary_groups_do_too():
    out = fair_prices(SKILL)
    for a, b in (("inside", "outside"), ("odds", "evens")):
        exact = 1 / out[a] + 1 / out[b]
        assert exact == pytest.approx(1.0, abs=0.01)


def test_no_lay_uses_one_over_back_for_that_trap():
    with_lay = fair_prices({**SKILL, 5: (17.5, 21)})
    no_lay = fair_prices({**SKILL, 5: (17.5, None)})
    # 1/17.5 is larger than the average of 1/17.5 and 1/21, so the Odds (1, 3, 5) shorten.
    assert no_lay["odds"] < with_lay["odds"]
    mid = {t: (1 / b + 1 / l) / 2 for t, (b, l) in SKILL.items()}
    mid[5] = 1 / 17.5
    p = (mid[1] + mid[3] + mid[5]) / sum(mid.values())
    assert no_lay["odds"] == round(1 / p, 2)


def test_a_missing_trap_is_left_out_and_the_rest_rescaled():
    runners = {t: v for t, v in SKILL.items() if t != 4}   # trap 4 a non-runner
    mid = {t: (1 / b + 1 / l) / 2 for t, (b, l) in runners.items()}
    book = sum(mid.values())
    out = fair_prices(runners)
    assert out["outside"] == round(book / (mid[5] + mid[6]), 2)
    assert out["evens"] == round(book / (mid[2] + mid[6]), 2)
    assert out["inside"] == round(book / (mid[1] + mid[2] + mid[3]), 2)


def test_a_trap_with_no_price_counts_as_missing():
    assert fair_prices({**SKILL, 4: (None, None)}) == fair_prices(
        {t: v for t, v in SKILL.items() if t != 4})


def test_a_group_with_no_priced_trap_has_no_fair_price():
    out = fair_prices({1: (2.0, 2.1), 3: (3.0, 3.1), 5: (5.0, 5.2)})
    assert out["evens"] is None
    assert out["odds"] == 1.0


def test_no_traps_at_all_prices_nothing():
    assert fair_prices({}) == {"inside": None, "outside": None, "odds": None, "evens": None}
