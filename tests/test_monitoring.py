"""Tests for the monitoring step (PSI and the retrain rule)."""
import numpy as np
import pandas as pd

from src.monitoring.drift import psi, psi_from_shares, retrain_decision

SETTINGS = {"psi_warning": 0.10, "psi_alert": 0.25, "ppe10_drop_points": 5}


def test_psi_is_zero_for_identical_shares():
    assert psi_from_shares([0.2, 0.3, 0.5], [0.2, 0.3, 0.5]) == 0


def test_psi_known_value():
    # (0.6-0.5)*ln(0.6/0.5) + (0.4-0.5)*ln(0.4/0.5) = 0.1*ln(1.2) - 0.1*ln(0.8)
    expected = 0.1 * np.log(1.2) - 0.1 * np.log(0.8)
    assert abs(psi_from_shares([0.5, 0.5], [0.6, 0.4]) - expected) < 1e-12


def test_psi_small_for_same_distribution_and_large_after_shift():
    rng = np.random.default_rng(42)
    reference = pd.Series(rng.normal(50, 10, 20_000))
    same = pd.Series(rng.normal(50, 10, 5_000))
    shifted = pd.Series(rng.normal(60, 10, 5_000))     # mean moved by one standard deviation
    assert psi(reference, same) < 0.02
    assert psi(reference, shifted) > 0.25


def test_psi_categories_including_a_new_category():
    reference = pd.Series(["a"] * 50 + ["b"] * 50)
    assert psi(reference, reference) == 0
    assert psi(reference, pd.Series(["a"] * 50 + ["c"] * 50)) > 0.25   # "c" never seen before


def _performance(ppe10_values):
    return pd.DataFrame({"valuation_month": [f"2024-0{4 + i}" for i in range(len(ppe10_values))],
                         "ppe10_pct": ppe10_values})


def test_no_retrain_when_stable():
    psi_values = pd.DataFrame({"2024-04": [0.01, 0.02], "2024-05": [0.03, 0.01]}, index=["area_m2", "rooms"])
    decision = retrain_decision(psi_values, _performance([63.0, 62.0]), SETTINGS, ["2024-04", "2024-05"])
    assert decision["retrain_recommended"] is False


def test_retrain_when_psi_above_alert():
    psi_values = pd.DataFrame({"2024-04": [0.01, 0.02], "2024-05": [0.30, 0.01]}, index=["area_m2", "rooms"])
    decision = retrain_decision(psi_values, _performance([63.0, 62.0]), SETTINGS, ["2024-04", "2024-05"])
    assert decision["retrain_recommended"] is True
    assert decision["features_in_alert"] == ["area_m2"]


def test_retrain_when_ppe10_drops_more_than_five_points():
    psi_values = pd.DataFrame({"2024-04": [0.01], "2024-05": [0.01]}, index=["area_m2"])
    decision = retrain_decision(psi_values, _performance([63.0, 57.5]), SETTINGS, ["2024-04", "2024-05"])
    assert decision["retrain_recommended"] is True
    assert abs(decision["ppe10_drop_points"] - 5.5) < 1e-9


def test_psi_alert_in_a_training_month_does_not_trigger():
    # Only months after training are monitored.
    psi_values = pd.DataFrame({"2024-02": [0.50], "2024-04": [0.01]}, index=["city"])
    decision = retrain_decision(psi_values, _performance([63.0, 62.5]), SETTINGS, ["2024-04"])
    assert decision["retrain_recommended"] is False
