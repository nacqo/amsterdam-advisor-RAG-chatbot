"""Deterministic calculator tools for the Amsterdam advisor agent.

These exist *because* an LLM is unreliable at arithmetic and tax rules. They are
not RAG wrappers — informational questions are answered by retrieval. Each tool is
a thin wrapper over a pure, unit-tested function so the math can be verified in
isolation.

Tax model: simplified Dutch Box 1 (2024), under state-pension age. Includes the two
statutory brackets plus the general tax credit (algemene heffingskorting) and a
simplified labour credit (arbeidskorting). Results are ESTIMATES, not tax advice.
"""

from typing import Optional

from langchain_core.tools import tool

# --- 2024 constants (Box 1, under AOW age) ---------------------------------
_BRACKET_CUTOFF = 75_518.0
_RATE_LOW = 0.3697
_RATE_HIGH = 0.4950

# Algemene heffingskorting (general tax credit), 2024.
_GENERAL_CREDIT_MAX = 3_362.0
_GENERAL_CREDIT_PHASEOUT_START = 24_813.0
_GENERAL_CREDIT_PHASEOUT_RATE = 0.06630

# Simplified arbeidskorting (labour credit): a flat cap reached for typical
# expat salaries, then phased out at high income. Documented as approximate.
_LABOUR_CREDIT_MAX = 5_532.0
_LABOUR_CREDIT_PHASEOUT_START = 39_958.0
_LABOUR_CREDIT_PHASEOUT_RATE = 0.06510

# 30% ruling: share of gross that is reimbursed tax-free.
_RULING_EXEMPT_SHARE = 0.30

# Rule-of-thumb landlords use: gross income must be >= this multiple of monthly rent.
_RENT_INCOME_MULTIPLE = 3.0


def _gross_income_tax(taxable: float) -> float:
    """Statutory bracket tax on a taxable income, before credits."""
    if taxable <= 0:
        return 0.0
    if taxable <= _BRACKET_CUTOFF:
        return taxable * _RATE_LOW
    return _BRACKET_CUTOFF * _RATE_LOW + (taxable - _BRACKET_CUTOFF) * _RATE_HIGH


def _general_credit(taxable: float) -> float:
    """Algemene heffingskorting with its income phase-out (clamped >= 0)."""
    if taxable <= _GENERAL_CREDIT_PHASEOUT_START:
        return _GENERAL_CREDIT_MAX
    reduced = _GENERAL_CREDIT_MAX - (taxable - _GENERAL_CREDIT_PHASEOUT_START) * _GENERAL_CREDIT_PHASEOUT_RATE
    return max(0.0, reduced)


def _labour_credit(taxable: float) -> float:
    """Simplified arbeidskorting: capped, then phased out at higher income."""
    if taxable <= 0:
        return 0.0
    if taxable <= _LABOUR_CREDIT_PHASEOUT_START:
        return _LABOUR_CREDIT_MAX
    reduced = _LABOUR_CREDIT_MAX - (taxable - _LABOUR_CREDIT_PHASEOUT_START) * _LABOUR_CREDIT_PHASEOUT_RATE
    return max(0.0, reduced)


def compute_net_salary(gross_annual: float, has_30_ruling: bool = False) -> dict:
    """Estimate net Dutch salary from gross, optionally applying the 30% ruling.

    Args:
        gross_annual: Gross annual salary in euros.
        has_30_ruling: If True, 30% of gross is treated as a tax-free reimbursement.

    Returns:
        Dict with gross, tax-free amount, taxable base, total tax after credits,
        and net annual / monthly figures (all euros, rounded to cents).
    """
    if gross_annual < 0:
        raise ValueError("gross_annual must be non-negative")

    tax_free = gross_annual * _RULING_EXEMPT_SHARE if has_30_ruling else 0.0
    taxable = gross_annual - tax_free

    gross_tax = _gross_income_tax(taxable)
    credits = _general_credit(taxable) + _labour_credit(taxable)
    net_tax = max(0.0, gross_tax - credits)

    net_annual = gross_annual - net_tax
    return {
        "gross_annual": round(gross_annual, 2),
        "has_30_ruling": has_30_ruling,
        "tax_free_amount": round(tax_free, 2),
        "taxable_income": round(taxable, 2),
        "income_tax": round(net_tax, 2),
        "net_annual": round(net_annual, 2),
        "net_monthly": round(net_annual / 12, 2),
        "effective_tax_rate": round(net_tax / gross_annual, 4) if gross_annual else 0.0,
    }


def compute_rent_affordability(net_monthly_income: float) -> dict:
    """Estimate the rent an Amsterdam landlord would accept and the deposit needed.

    Args:
        net_monthly_income: Net monthly take-home pay in euros.

    Returns:
        Dict with the income-based max rent, a comfortable target (~30% of net),
        and a typical deposit (1.5x rent).
    """
    if net_monthly_income < 0:
        raise ValueError("net_monthly_income must be non-negative")

    max_rent = net_monthly_income / _RENT_INCOME_MULTIPLE
    comfortable_rent = net_monthly_income * 0.30
    return {
        "net_monthly_income": round(net_monthly_income, 2),
        "max_rent_landlord_accepts": round(max_rent, 2),
        "comfortable_rent": round(comfortable_rent, 2),
        "typical_deposit": round(comfortable_rent * 1.5, 2),
        "rule": f"Landlords typically require gross income >= {_RENT_INCOME_MULTIPLE:.0f}x rent.",
    }


# Baseline monthly costs (euros) for a single person, excluding rent. Sourced from
# the cost-of-living knowledge base; scaled by household size where it makes sense.
_BUDGET_BASELINE = {
    "utilities": 150.0,
    "groceries": 300.0,
    "transport": 30.0,  # a bike, not GVB
    "health_insurance": 150.0,
    "phone_internet": 90.0,
    "social_leisure": 250.0,
}
_LIFESTYLE_MULTIPLIER = {"tight": 0.8, "comfortable": 1.0, "comfortable+": 1.4}


def compute_monthly_budget(
    rent: float,
    household_size: int = 1,
    lifestyle: str = "comfortable",
) -> dict:
    """Estimate a full monthly budget given a rent figure and lifestyle.

    Args:
        rent: Monthly rent in euros.
        household_size: Number of people (scales groceries, health, phone).
        lifestyle: One of 'tight', 'comfortable', 'comfortable+'.

    Returns:
        Dict with a per-category breakdown and the monthly total.
    """
    if rent < 0:
        raise ValueError("rent must be non-negative")
    if household_size < 1:
        raise ValueError("household_size must be >= 1")
    if lifestyle not in _LIFESTYLE_MULTIPLIER:
        raise ValueError(f"lifestyle must be one of {sorted(_LIFESTYLE_MULTIPLIER)}")

    mult = _LIFESTYLE_MULTIPLIER[lifestyle]
    # These scale with people in the household; utilities/transport scale weakly.
    per_person = {"groceries", "health_insurance", "phone_internet"}
    breakdown = {"rent": round(rent, 2)}
    for category, base in _BUDGET_BASELINE.items():
        amount = base * mult
        if category in per_person:
            amount *= household_size
        breakdown[category] = round(amount, 2)

    total = round(sum(breakdown.values()), 2)
    breakdown["total"] = total
    return breakdown


# --- LangChain tool wrappers ----------------------------------------------
# Thin layer: parse/validate handled by the pure functions above; here we just
# expose them to the agent with clear, specific descriptions and string output.


@tool
def calculate_net_salary(gross_annual: float, has_30_ruling: bool = False) -> str:
    """Estimate net Dutch take-home pay from a gross annual salary.

    Use when the user gives a salary and asks what they will actually earn, or
    wants to know the impact of the 30% ruling. Set has_30_ruling=True only if the
    user says they qualify for or have it.

    Args:
        gross_annual: Gross annual salary in euros.
        has_30_ruling: Whether the 30% ruling applies.
    """
    r = compute_net_salary(gross_annual, has_30_ruling)
    return (
        f"Gross EUR{r['gross_annual']:,.0f}/yr"
        f"{' with 30% ruling' if has_30_ruling else ''}: "
        f"tax-free EUR{r['tax_free_amount']:,.0f}, taxable EUR{r['taxable_income']:,.0f}, "
        f"income tax EUR{r['income_tax']:,.0f} ({r['effective_tax_rate']*100:.1f}% effective). "
        f"Net EUR{r['net_annual']:,.0f}/yr = EUR{r['net_monthly']:,.0f}/month. "
        f"(Estimate, not tax advice.)"
    )


@tool
def calculate_rent_affordability(net_monthly_income: float) -> str:
    """Estimate the rent an Amsterdam landlord would accept for a given net income.

    Use when the user asks how much rent they can afford or qualify for.

    Args:
        net_monthly_income: Net monthly take-home pay in euros.
    """
    r = compute_rent_affordability(net_monthly_income)
    return (
        f"On EUR{r['net_monthly_income']:,.0f}/month net: landlords accept up to "
        f"~EUR{r['max_rent_landlord_accepts']:,.0f} rent ({r['rule']}) "
        f"Comfortable target ~EUR{r['comfortable_rent']:,.0f}, "
        f"deposit ~EUR{r['typical_deposit']:,.0f}."
    )


@tool
def estimate_monthly_budget(
    rent: float,
    household_size: int = 1,
    lifestyle: str = "comfortable",
) -> str:
    """Estimate a full monthly cost-of-living budget in Amsterdam.

    Use when the user asks what life costs per month, or whether a salary covers it.

    Args:
        rent: Monthly rent in euros.
        household_size: Number of people in the household.
        lifestyle: 'tight', 'comfortable', or 'comfortable+'.
    """
    r = compute_monthly_budget(rent, household_size, lifestyle)
    parts = ", ".join(
        f"{k} EUR{v:,.0f}" for k, v in r.items() if k != "total"
    )
    return f"Monthly budget ({lifestyle}, {household_size}p): {parts}. Total ~EUR{r['total']:,.0f}/month."


TOOLS = [calculate_net_salary, calculate_rent_affordability, estimate_monthly_budget]
