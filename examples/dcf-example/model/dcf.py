"""DCF property valuation: pure-function business logic.

This module is intentionally free of any protocol I/O, YAML loading, or Docker
dependency. Every public function takes typed dataclasses or primitives and
returns typed dataclasses or primitives, so it is fully unit-testable in
isolation via `pytest examples/dcf-example/tests/unit/`.

Simplifications (deliberate, for an example model):
  - Constant rent across all years (no rental growth).
  - No vacancy, no capex schedule, no debt.
  - IRR computed via Newton-Raphson; returns ``None`` on non-convergence.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Unit:
    name: str
    monthly_rent_eur: float
    area_sqm: float | None = None


@dataclass(frozen=True)
class Assumptions:
    holding_period_years: int
    discount_rate: float
    op_ex_ratio: float
    exit_cap_rate: float


@dataclass(frozen=True)
class PropertyInput:
    property_name: str
    units: tuple[Unit, ...]
    assumptions: Assumptions


@dataclass(frozen=True)
class CashFlow:
    year: int
    noi: float
    dcf: float


@dataclass(frozen=True)
class DCFResult:
    npv: float
    irr: float | None
    terminal_value: float
    cash_flows: tuple[CashFlow, ...] = field(default_factory=tuple)


def gross_rent_annual(units: tuple[Unit, ...] | list[Unit]) -> float:
    """Sum of monthly rents across all units, annualized (× 12)."""
    return sum(u.monthly_rent_eur for u in units) * 12.0


def noi(gross_rent: float, op_ex_ratio: float) -> float:
    """Net Operating Income: gross rent net of operating expenses."""
    return gross_rent * (1.0 - op_ex_ratio)


def terminal_value(noi_final: float, exit_cap_rate: float) -> float:
    """Terminal value at exit: final-year NOI capitalized at the exit cap rate."""
    return noi_final / exit_cap_rate


def cash_flows(prop: PropertyInput) -> tuple[CashFlow, ...]:
    """Per-year cash flow projection.

    With the constant-rent simplification, NOI is identical for every year of
    the holding period; the DCF column is the per-year discounted value of NOI
    (terminal value is reported separately, not folded into the cash flow list).
    """
    gross = gross_rent_annual(prop.units)
    annual_noi = noi(gross, prop.assumptions.op_ex_ratio)
    rate = prop.assumptions.discount_rate
    return tuple(
        CashFlow(
            year=y,
            noi=annual_noi,
            dcf=annual_noi / ((1.0 + rate) ** y),
        )
        for y in range(1, prop.assumptions.holding_period_years + 1)
    )


def npv(
    cash_flows_list: tuple[CashFlow, ...] | list[CashFlow],
    discount_rate: float,
    terminal_value_eur: float,
) -> float:
    """Net Present Value: sum of discounted yearly cash flows + discounted terminal value.

    The cash_flows list is expected to already contain pre-discounted ``dcf`` values
    per year (as produced by :func:`cash_flows`). The terminal value is discounted
    here from the final year of the holding period.
    """
    if not cash_flows_list:
        return terminal_value_eur
    final_year = max(cf.year for cf in cash_flows_list)
    discounted_yearly = sum(cf.dcf for cf in cash_flows_list)
    discounted_terminal = terminal_value_eur / ((1.0 + discount_rate) ** final_year)
    return discounted_yearly + discounted_terminal


def _npv_at(rate: float, undiscounted: tuple[float, ...], terminal: float) -> float:
    """Helper: NPV at an arbitrary rate, given the undiscounted NOI series and terminal."""
    n = len(undiscounted)
    if n == 0:
        return terminal
    pv_yearly = sum(cf / ((1.0 + rate) ** (i + 1)) for i, cf in enumerate(undiscounted))
    pv_terminal = terminal / ((1.0 + rate) ** n)
    return pv_yearly + pv_terminal


def irr(
    undiscounted_cash_flows: tuple[float, ...] | list[float],
    terminal_value_eur: float,
    initial_outlay: float,
    *,
    max_iter: int = 100,
    tolerance: float = 1e-7,
) -> float | None:
    """Internal Rate of Return via Newton-Raphson.

    The cash flow series MUST be undiscounted yearly NOI values (one per year of
    the holding period); ``terminal_value_eur`` is added at the final year, and
    ``initial_outlay`` is the period-0 investment (positive value; entered as a
    negative cash flow internally).

    Returns ``None`` if the iteration fails to converge within ``max_iter``
    iterations or the derivative becomes degenerate. This signals to callers
    that IRR is undefined for the given input rather than raising.
    """
    if initial_outlay <= 0:
        return None
    if not undiscounted_cash_flows and terminal_value_eur <= 0:
        return None

    rate = 0.10  # initial guess: 10%
    for _ in range(max_iter):
        f = _npv_at(rate, tuple(undiscounted_cash_flows), terminal_value_eur) - initial_outlay
        # Numerical derivative via central differences, fixed step.
        h = 1e-5
        f_plus = _npv_at(rate + h, tuple(undiscounted_cash_flows), terminal_value_eur) - initial_outlay
        f_minus = _npv_at(rate - h, tuple(undiscounted_cash_flows), terminal_value_eur) - initial_outlay
        derivative = (f_plus - f_minus) / (2 * h)
        if abs(derivative) < 1e-12:
            return None
        new_rate = rate - f / derivative
        if abs(new_rate - rate) < tolerance:
            return new_rate
        rate = new_rate
        if rate <= -0.99 or rate > 10.0:
            return None
    return None


def compute(prop: PropertyInput) -> DCFResult:
    """Top-level convenience: compose all pure functions into a DCFResult."""
    cfs = cash_flows(prop)
    final_noi = cfs[-1].noi if cfs else 0.0
    tv = terminal_value(final_noi, prop.assumptions.exit_cap_rate)
    rate = prop.assumptions.discount_rate

    # Default initial outlay: NPV at the discount rate (so IRR equals discount
    # rate by construction for a pure yield model). Real-world inputs would pass
    # a purchase price; the example surfaces NPV as the implicit outlay.
    npv_value = npv(cfs, rate, tv)
    undiscounted = tuple(cf.noi for cf in cfs)
    irr_value = irr(undiscounted, tv, initial_outlay=npv_value)

    return DCFResult(
        npv=npv_value,
        irr=irr_value,
        terminal_value=tv,
        cash_flows=cfs,
    )
