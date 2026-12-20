"""Tests for the loan arithmetic and the stress-test scenarios."""
import pandas as pd
import pytest

from src.portfolio.build_mortgage_book import months_between, outstanding_balance
from src.portfolio.stress_test import run_scenario


def test_outstanding_balance_start_and_end():
    assert outstanding_balance(400_000, 0.075, 300, 0) == pytest.approx(400_000)
    assert outstanding_balance(400_000, 0.075, 300, 300) == pytest.approx(0, abs=1e-6)


def test_outstanding_balance_matches_a_month_by_month_schedule():
    loan, rate, term = 400_000.0, 0.075, 300
    r = rate / 12
    instalment = loan * r / (1 - (1 + r) ** -term)     # standard annuity payment
    balance = loan
    for _ in range(12):
        balance = balance * (1 + r) - instalment       # add interest, subtract payment
    assert outstanding_balance(loan, rate, term, 12) == pytest.approx(balance)
    assert balance < loan                               # the loan amortises


def test_months_between():
    months = months_between(pd.Series(["2023-08", "2024-03", "2024-06"]), "2024-06")
    assert months.tolist() == [10, 3, 0]


@pytest.fixture
def book():
    # four loans on flats worth 100: LTV 50 %, 70 %, 90 %, 110 %
    return pd.DataFrame({"city": ["a", "a", "b", "b"],
                         "outstanding_balance": [50.0, 70.0, 90.0, 110.0],
                         "avm_value": [100.0] * 4, "avm_q10": [80.0] * 4})


def test_scenario_without_shock(book):
    r = run_scenario(book, price_shock=0.0, negotiation_discount=0.0)
    assert r["loans_above_80"] == 2 and r["loans_above_100"] == 1
    assert r["shortfall_pln"] == pytest.approx(10.0)             # only the 110 loan: 110 - 100
    assert r["portfolio_ltv_pct"] == pytest.approx(80.0)         # 320 / 400
    assert [r[f"bucket_{b}_pct"] for b in ["<60%", "60-80%", "80-100%", ">100%"]] == [25, 25, 25, 25]


def test_price_shock_moves_loans_up_the_buckets(book):
    r = run_scenario(book, price_shock=-0.20, negotiation_discount=0.0)   # flats now worth 80
    # LTVs: 62.5 %, 87.5 %, 112.5 %, 137.5 %
    assert r["loans_above_80"] == 3 and r["loans_above_100"] == 2
    assert r["shortfall_pln"] == pytest.approx((90 - 80) + (110 - 80))


def test_discount_and_shock_multiply(book):
    combined = run_scenario(book, price_shock=-0.10, negotiation_discount=0.05)
    assert combined["portfolio_ltv_pct"] == pytest.approx(100 * 320 / (400 * 0.95 * 0.90))


def test_conservative_value_column(book):
    r = run_scenario(book, 0.0, 0.0, value_column="avm_q10")     # same as a 20 % shock here
    assert r["loans_above_100"] == 2
