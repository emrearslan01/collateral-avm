"""Tests for the metric functions and the baseline's inputs."""
import numpy as np
import pandas as pd
import pytest

from src.models.common import to_price
from src.models.evaluate import compute_metrics


def test_metrics_on_a_hand_made_example():
    actual = [100, 100, 100, 100]
    predicted = [105, 90, 130, 100]          # errors: +5 %, -10 %, +30 %, 0 %
    m = compute_metrics(actual, predicted)
    assert m["n"] == 4
    assert m["mape_pct"] == pytest.approx(11.25)      # (5 + 10 + 30 + 0) / 4
    assert m["mdape_pct"] == pytest.approx(7.5)       # median of 0, 5, 10, 30
    assert m["ppe10_pct"] == pytest.approx(75.0)      # 3 of 4 within 10 %
    assert m["ppe20_pct"] == pytest.approx(75.0)
    assert m["bias_pct"] == pytest.approx(6.25)       # (5 - 10 + 30 + 0) / 4
    assert m["mae_pln"] == pytest.approx(11.25)


def test_perfect_predictions():
    m = compute_metrics([200_000, 500_000], [200_000, 500_000])
    assert m["mape_pct"] == 0 and m["ppe10_pct"] == 100 and m["bias_pct"] == 0


def test_to_price_inverts_the_relative_target():
    rows = pd.DataFrame({"baseline_price": [500_000.0, 800_000.0]})
    prices = to_price([0.0, np.log(1.1)], rows)
    assert prices == pytest.approx([500_000.0, 880_000.0])


def test_design_matrix_leaves_out_reference_categories():
    from src.models.train_baseline import REFERENCE, design_matrix

    rows = pd.DataFrame({
        "area_m2": [50.0, 60.0], "rooms": [2, 3], "floor_ratio": [0.5, 1.0], "floor_count": [4, 4],
        "poi_count": [10, 20], "centre_distance_km": [2.0, 5.0], "te_h3_res8": [0.1, -0.1],
        "city": ["warszawa", "krakow"], "building_type": ["blockOfFlats", "tenement"],
        "building_material": ["brick", "brick"], "condition": ["unknown", "low"],
        "ownership": ["condominium", "condominium"], "build_decade": ["1970s", "2010s"],
        **{c: [0.5, 0.5] for c in ["school_distance_km", "clinic_distance_km", "post_office_distance_km",
                                   "kindergarten_distance_km", "restaurant_distance_km",
                                   "college_distance_km", "pharmacy_distance_km"]},
        **{c: [True, False] for c in ["is_top_floor", "is_lowest_floor", "has_parking", "has_balcony",
                                      "has_elevator", "has_security", "has_storage", "was_missing_floor",
                                      "was_missing_build_year", "was_missing_has_elevator"]},
    })
    X = design_matrix(rows, with_neighbourhood=True)
    for column, reference in REFERENCE.items():
        assert f"{column}={reference}" not in X.columns
    assert "city=krakow" in X.columns and "te_h3_res8" in X.columns
    # city-specific slope: the distance appears only in the row of that city
    assert X["centre_km:krakow"].tolist() == [0.0, 5.0]
    assert X.isna().sum().sum() == 0


def test_model_matrix_has_fixed_columns_and_one_hot_rows():
    from src.features.build_features import BOOLEAN_FEATURES, NUMERIC_FEATURES
    from src.models.common import CATEGORY_VALUES, model_matrix

    row = {column: 1.0 for column in NUMERIC_FEATURES}
    row.update({column: True for column in BOOLEAN_FEATURES})
    row.update({"city": "krakow", "building_type": "tenement", "building_material": "brick",
                "condition": "unknown", "ownership": "condominium"})
    X = model_matrix(pd.DataFrame([row, {**row, "city": "radom"}]))

    n_one_hot = sum(len(values) for values in CATEGORY_VALUES.values())
    assert X.shape == (2, len(NUMERIC_FEATURES) + len(BOOLEAN_FEATURES) + n_one_hot)
    # exactly one city column is 1 in each row
    city_columns = [c for c in X.columns if c.startswith("city=")]
    assert X[city_columns].sum(axis=1).tolist() == [1.0, 1.0]
    assert X.loc[0, "city=krakow"] == 1 and X.loc[1, "city=radom"] == 1
    assert X.isna().sum().sum() == 0


def test_category_values_cover_the_configured_cities():
    from src.config import load_settings
    from src.models.common import CATEGORY_VALUES

    assert sorted(CATEGORY_VALUES["city"]) == sorted(load_settings()["cities"])


def test_interval_metrics_on_a_hand_made_example():
    from src.models.evaluate import interval_metrics

    actual = [100, 100, 100, 100, 100]
    lower = [90, 90, 101, 90, 50]        # third flat: actual below the interval
    upper = [110, 99, 120, 110, 150]     # second flat: actual above the interval
    m = interval_metrics(actual, lower, upper, median_price=[100] * 5)
    assert m["coverage_pct"] == pytest.approx(60.0)
    assert m["below_lower_pct"] == pytest.approx(20.0)
    assert m["above_upper_pct"] == pytest.approx(20.0)
    assert m["avg_width_pct"] == pytest.approx((20 + 9 + 19 + 20 + 100) / 5)


def test_calibration_delta_gives_the_target_coverage():
    from src.models.train_quantile import calibration_delta

    rng = np.random.default_rng(42)
    y = rng.normal(0, 1, 5000)
    lower, upper = np.full(5000, -0.5), np.full(5000, 0.5)     # far too narrow: covers ~38 %
    assert np.mean((y >= lower) & (y <= upper)) < 0.45

    delta = calibration_delta(y, lower, upper, coverage=0.80)
    assert delta > 0                                           # must widen
    covered = np.mean((y >= lower - delta) & (y <= upper + delta))
    assert covered == pytest.approx(0.80, abs=0.005)


def test_calibration_delta_can_narrow_a_too_wide_interval():
    from src.models.train_quantile import calibration_delta

    rng = np.random.default_rng(42)
    y = rng.normal(0, 1, 5000)
    delta = calibration_delta(y, np.full(5000, -5.0), np.full(5000, 5.0), coverage=0.80)
    assert delta < 0


def test_shap_one_hot_columns_are_combined_and_groups_cover_every_feature():
    from src.features.build_features import BOOLEAN_FEATURES, CATEGORICAL_FEATURES, NUMERIC_FEATURES
    from src.models.explain import GROUPS, combine_groups, combine_one_hot

    values = pd.DataFrame({"area_m2": [0.10, -0.20], "city=krakow": [0.03, 0.00],
                           "city=radom": [0.01, -0.05], "has_balcony": [0.02, 0.02]})
    by_feature = combine_one_hot(values)
    assert sorted(by_feature.columns) == ["area_m2", "city", "has_balcony"]
    assert by_feature["city"].tolist() == pytest.approx([0.04, -0.05])
    # the total contribution per flat is unchanged
    assert by_feature.sum(axis=1).tolist() == pytest.approx(values.sum(axis=1).tolist())

    # every model feature belongs to exactly one group
    grouped = [feature for columns in GROUPS.values() for feature in columns]
    assert sorted(grouped) == sorted(NUMERIC_FEATURES + BOOLEAN_FEATURES + CATEGORICAL_FEATURES)
