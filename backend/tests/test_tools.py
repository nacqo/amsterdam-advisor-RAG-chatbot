"""Unit tests for the deterministic calculator functions.

These need no API key and verify the math the LLM is not trusted to do.
"""

import pytest

from tools import (
    compute_monthly_budget,
    compute_net_salary,
    compute_rent_affordability,
)


def test_net_salary_without_ruling_is_taxed_on_full_gross():
    r = compute_net_salary(60_000, has_30_ruling=False)
    assert r["tax_free_amount"] == 0.0
    assert r["taxable_income"] == 60_000
    # Net must be below gross but a sane fraction of it.
    assert 35_000 < r["net_annual"] < 60_000
    assert r["net_monthly"] == round(r["net_annual"] / 12, 2)


def test_30_ruling_exempts_30_percent_and_raises_net():
    without = compute_net_salary(60_000, has_30_ruling=False)
    with_ruling = compute_net_salary(60_000, has_30_ruling=True)
    assert with_ruling["tax_free_amount"] == pytest.approx(18_000)
    assert with_ruling["taxable_income"] == pytest.approx(42_000)
    # The ruling must increase take-home pay.
    assert with_ruling["net_annual"] > without["net_annual"]


def test_high_earner_hits_top_bracket():
    r = compute_net_salary(120_000, has_30_ruling=False)
    # Effective rate should exceed the low bracket rate once into the top bracket.
    assert r["effective_tax_rate"] > 0.30


def test_net_salary_rejects_negative():
    with pytest.raises(ValueError):
        compute_net_salary(-1)


def test_rent_affordability_uses_three_times_rule():
    r = compute_rent_affordability(3_000)
    assert r["max_rent_landlord_accepts"] == pytest.approx(1_000)
    assert r["typical_deposit"] == pytest.approx(r["comfortable_rent"] * 1.5)


def test_budget_scales_with_household_and_lifestyle():
    single = compute_monthly_budget(1_500, household_size=1, lifestyle="comfortable")
    couple = compute_monthly_budget(1_500, household_size=2, lifestyle="comfortable")
    lavish = compute_monthly_budget(1_500, household_size=1, lifestyle="comfortable+")

    assert single["total"] < couple["total"]  # more people -> higher groceries etc.
    assert single["total"] < lavish["total"]  # richer lifestyle -> higher total
    assert single["rent"] == 1_500


def test_budget_rejects_bad_lifestyle():
    with pytest.raises(ValueError):
        compute_monthly_budget(1_500, lifestyle="champagne")
