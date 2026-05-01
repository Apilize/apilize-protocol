"""Unit tests for pure-function DCF business logic.

These tests run without Docker, without YAML loading, and without any protocol
I/O. Every test docstring follows the GIVEN / WHEN / THEN convention required
by `apilize-protocol/CLAUDE.md`.
"""

from __future__ import annotations

import math

from model.dcf import (
    Assumptions,
    CashFlow,
    PropertyInput,
    Unit,
    cash_flows,
    compute,
    gross_rent_annual,
    irr,
    noi,
    npv,
    terminal_value,
)


def _sample_property(
    holding_period_years: int = 5,
    discount_rate: float = 0.08,
    op_ex_ratio: float = 0.30,
    exit_cap_rate: float = 0.06,
    purchase_price_eur: float | None = None,
) -> PropertyInput:
    return PropertyInput(
        property_name="Test Plaza",
        units=(Unit(name="Floor 1", monthly_rent_eur=10_000.0),),
        assumptions=Assumptions(
            holding_period_years=holding_period_years,
            discount_rate=discount_rate,
            op_ex_ratio=op_ex_ratio,
            exit_cap_rate=exit_cap_rate,
            purchase_price_eur=purchase_price_eur,
        ),
    )


# ---------------------------------------------------------------------------
# gross_rent_annual
# ---------------------------------------------------------------------------


def test_gross_rent_annual_single_unit() -> None:
    """
    GIVEN one unit with a monthly rent of 10000 EUR
    WHEN gross_rent_annual is invoked
    THEN the result equals 120000 EUR (10000 × 12)
    """
    units = (Unit(name="A", monthly_rent_eur=10_000.0),)
    assert gross_rent_annual(units) == 120_000.0


def test_gross_rent_annual_multiple_units() -> None:
    """
    GIVEN three units with monthly rents 5000, 7500, 10000 EUR
    WHEN gross_rent_annual is invoked
    THEN the result equals (5000 + 7500 + 10000) × 12 = 270000
    """
    units = (
        Unit(name="A", monthly_rent_eur=5_000.0),
        Unit(name="B", monthly_rent_eur=7_500.0),
        Unit(name="C", monthly_rent_eur=10_000.0),
    )
    assert gross_rent_annual(units) == 270_000.0


# ---------------------------------------------------------------------------
# noi
# ---------------------------------------------------------------------------


def test_noi_subtracts_op_ex_proportionally() -> None:
    """
    GIVEN gross rent 120000 and op_ex_ratio 0.30
    WHEN noi is computed
    THEN the result equals 84000 (120000 × 0.70)
    """
    assert noi(120_000.0, 0.30) == 84_000.0


# ---------------------------------------------------------------------------
# terminal_value
# ---------------------------------------------------------------------------


def test_terminal_value_capitalizes_final_noi() -> None:
    """
    GIVEN a final-year NOI of 84000 and exit cap rate 0.06
    WHEN terminal_value is computed
    THEN the result equals 84000 / 0.06 = 1400000
    """
    assert terminal_value(84_000.0, 0.06) == 1_400_000.0


# ---------------------------------------------------------------------------
# cash_flows
# ---------------------------------------------------------------------------


def test_cash_flows_length_matches_holding_period() -> None:
    """
    GIVEN a property with holding_period_years = 7
    WHEN cash_flows is invoked
    THEN the result contains exactly 7 CashFlow entries
    """
    prop = _sample_property(holding_period_years=7)
    cfs = cash_flows(prop)
    assert len(cfs) == 7


def test_cash_flows_years_are_one_indexed_and_monotonic() -> None:
    """
    GIVEN any valid property input
    WHEN cash_flows is invoked
    THEN years run from 1 to holding_period_years inclusive in ascending order
    """
    prop = _sample_property(holding_period_years=5)
    years = [cf.year for cf in cash_flows(prop)]
    assert years == [1, 2, 3, 4, 5]


def test_cash_flows_dcf_values_are_strictly_decreasing_for_constant_noi() -> None:
    """
    GIVEN a property with constant rent and a positive discount rate
    WHEN cash_flows is invoked
    THEN the discounted-cash-flow column is strictly decreasing year over year
    """
    prop = _sample_property(holding_period_years=5, discount_rate=0.08)
    dcf_values = [cf.dcf for cf in cash_flows(prop)]
    assert all(dcf_values[i] > dcf_values[i + 1] for i in range(len(dcf_values) - 1))


# ---------------------------------------------------------------------------
# npv
# ---------------------------------------------------------------------------


# Hand-derived NPV reference for the _sample_property() defaults:
#   gross_rent = 1 × 10000 × 12 = 120000 EUR/year
#   NOI       = 120000 × (1 - 0.30) = 84000
#   Σ DCF    = 84000 × (1 - 1.08⁻⁵) / 0.08 = 335387.64...
#   TV        = 84000 / 0.06 = 1400000
#   PV(TV)    = 1400000 / 1.08⁵ = 952816.48...
#   NPV       = Σ DCF + PV(TV) = 1288204.12 (rounded to cents)
#
# This scalar is intentionally hardcoded (not recomputed in Python) so the
# test catches a regression in the implementation formula itself, not just
# regressions vs. an inline copy of the same formula.
EXPECTED_NPV_REFERENCE = 1_288_204.12


def test_npv_reference_value() -> None:
    """
    GIVEN a property: 1 unit @ 10000 EUR/mo, 5-year hold, 8% discount rate,
        30% op-ex ratio, 6% exit cap rate
    WHEN npv is computed via cash_flows() then npv()
    THEN the result equals the hand-derived reference value EXPECTED_NPV_REFERENCE
        within 0.5 EUR tolerance
    """
    prop = _sample_property()
    cfs = cash_flows(prop)
    tv = terminal_value(cfs[-1].noi, prop.assumptions.exit_cap_rate)
    result = npv(cfs, prop.assumptions.discount_rate, tv)
    assert math.isclose(result, EXPECTED_NPV_REFERENCE, abs_tol=0.5)


def test_npv_empty_cash_flows_returns_terminal() -> None:
    """
    GIVEN an empty cash_flows list and a terminal value of 1000
    WHEN npv is called with discount rate 0.08
    THEN the result equals the terminal value (the function falls back rather
        than dividing by an undefined final year)
    """
    assert npv([], 0.08, 1_000.0) == 1_000.0


# ---------------------------------------------------------------------------
# irr
# ---------------------------------------------------------------------------


def test_irr_converges_for_typical_input() -> None:
    """
    GIVEN a 5-year cash flow series of 100000 EUR/year, terminal value
        1_500_000 EUR, and an initial outlay of 1_000_000 EUR
    WHEN irr is computed via Newton-Raphson
    THEN the result is a finite float strictly between 0.0 and 1.0
    """
    result = irr(
        undiscounted_cash_flows=(100_000.0,) * 5,
        terminal_value_eur=1_500_000.0,
        initial_outlay=1_000_000.0,
    )
    assert result is not None
    assert 0.0 < result < 1.0


def test_irr_returns_none_when_cash_flows_empty_and_no_terminal() -> None:
    """
    GIVEN an empty cash flow series and a zero terminal value
    WHEN irr is invoked with any positive initial outlay
    THEN the function returns None (IRR is undefined; never raises)
    """
    assert irr(undiscounted_cash_flows=(), terminal_value_eur=0.0, initial_outlay=1_000.0) is None


def test_irr_returns_none_for_non_positive_initial_outlay() -> None:
    """
    GIVEN any cash flow series
    WHEN irr is invoked with initial_outlay = 0
    THEN the function returns None (a yield-only model has no defined IRR)
    """
    result = irr(
        undiscounted_cash_flows=(100_000.0,) * 5,
        terminal_value_eur=1_500_000.0,
        initial_outlay=0.0,
    )
    assert result is None


# ---------------------------------------------------------------------------
# compute (integration of pure functions)
# ---------------------------------------------------------------------------


def test_compute_returns_dcf_result_with_all_fields() -> None:
    """
    GIVEN a valid PropertyInput without a purchase_price_eur assumption
    WHEN compute is invoked
    THEN the returned DCFResult has a finite npv, a tuple of CashFlow entries
        of length holding_period_years, a positive terminal_value, and
        ``irr is None`` (because no purchase price was provided to anchor IRR)
    """
    prop = _sample_property(holding_period_years=5)
    result = compute(prop)
    assert isinstance(result.npv, float)
    assert math.isfinite(result.npv)
    assert len(result.cash_flows) == 5
    assert all(isinstance(cf, CashFlow) for cf in result.cash_flows)
    assert result.terminal_value > 0.0
    assert result.irr is None


def test_compute_with_purchase_price_returns_finite_irr() -> None:
    """
    GIVEN a valid PropertyInput with a positive purchase_price_eur in the
        assumptions
    WHEN compute is invoked
    THEN the returned DCFResult has a finite irr value strictly between -1.0
        and 1.0 (rather than None)
    """
    prop = _sample_property(holding_period_years=5, purchase_price_eur=1_500_000.0)
    result = compute(prop)
    assert result.irr is not None
    assert -1.0 < result.irr < 1.0
