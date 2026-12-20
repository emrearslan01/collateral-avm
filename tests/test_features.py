"""Tests for src/features/build_features.py, on a small synthetic table.

The most important one proves that the target encoding is out-of-fold:
a training row's own price never influences its own encoded feature.
"""
import numpy as np
import pandas as pd
import pytest

from src.config import load_settings
from src.features.build_features import (
    BOOLEAN_FEATURES, CATEGORICAL_FEATURES, NUMERIC_FEATURES,
    build_features, fold_of,
)

MONTHS = ["2023-12", "2024-01", "2024-02", "2024-03", "2024-04", "2024-05", "2024-06"]


def make_listings(n: int = 600) -> pd.DataFrame:
    """Random but valid cleaned listings in a small area of Warsaw."""
    rng = np.random.default_rng(42)
    area = rng.uniform(30, 90, n).round(1)
    df = pd.DataFrame({
        "id": [f"id{i}" for i in range(n)],
        "property_key": [f"key{i}" for i in range(n)],
        "city": "warszawa",
        "last_seen_month": rng.choice(MONTHS, n),
        "last_price": (area * rng.uniform(12000, 20000, n)).round(),
        "area_m2": area,
        "rooms": rng.integers(1, 5, n),
        "floor": rng.integers(1, 5, n),
        "floor_count": 5,
        "build_year": rng.integers(1950, 2024, n),
        # about 3 km x 3 km: a handful of H3 cells, each with many listings
        "latitude": rng.uniform(52.22, 52.25, n),
        "longitude": rng.uniform(21.00, 21.04, n),
    })
    return df


def make_market() -> pd.DataFrame:
    return pd.DataFrame({
        "city": "warszawa", "snapshot_month": MONTHS,
        "price_level_prev": [15000.0 + 100 * i for i in range(len(MONTHS))],
        "gross_yield_prev": 5.5,
    })


@pytest.fixture(scope="module")
def settings():
    return load_settings()


@pytest.fixture(scope="module")
def features(settings):
    return build_features(make_listings(), make_market(), settings)


def test_one_row_per_listing_and_no_missing_engineered_values(features):
    assert len(features) == 600 and features["id"].is_unique
    engineered = ["area_per_room", "building_age", "floor_ratio", "h3_res8", "h3_res7",
                  "target", "te_h3_res8", "te_h3_res7", "te_city", "split"]
    assert features[engineered].isna().sum().sum() == 0


def test_feature_lists_have_no_duplicates_or_leaky_columns():
    columns = NUMERIC_FEATURES + BOOLEAN_FEATURES + CATEGORICAL_FEATURES
    assert len(columns) == len(set(columns))
    # nothing derived from the listing's own price may be a model input
    for leaky in ["price", "last_price", "first_price", "price_per_m2", "log_price", "target",
                  "price_change_pct", "n_price_changes", "baseline_price"]:
        assert leaky not in columns


def test_price_can_be_rebuilt_from_target(features):
    rebuilt = np.exp(features["target"]) * features["baseline_price"]
    assert np.allclose(rebuilt, features["price"])


def test_split_follows_time(features, settings):
    split = settings["split"]
    assert (features.loc[features["split"] == "train", "valuation_month"] <= split["train_end"]).all()
    assert features.loc[features["split"] == "valid", "valuation_month"].isin(split["valid_months"]).all()
    assert features.loc[features["split"] == "test", "valuation_month"].isin(split["test_months"]).all()


def test_property_seen_in_train_is_excluded_from_test(settings):
    listings = make_listings()
    # give one test-month listing the property_key of a training-month listing
    train_row = listings.index[listings["last_seen_month"] == "2024-01"][0]
    test_row = listings.index[listings["last_seen_month"] == "2024-06"][0]
    listings.loc[test_row, "property_key"] = listings.loc[train_row, "property_key"]

    result = build_features(listings, make_market(), settings).set_index("id")
    assert result.loc[listings.loc[test_row, "id"], "split"] == "excluded"
    assert result.loc[listings.loc[train_row, "id"], "split"] == "train"


def test_fold_is_stable_and_follows_property_key():
    assert fold_of("abc", 5) == fold_of("abc", 5)
    assert {fold_of(f"key{i}", 5) for i in range(200)} == {0, 1, 2, 3, 4}


def test_target_encoding_is_out_of_fold(settings):
    """Change ONE training listing's price a lot and rebuild everything.

    - Its own encoded features must not move at all (its price is not used for itself).
    - Other training listings in the same H3 cell but another fold must move
      (so the encoding really does use prices - the test is not trivially true).
    """
    listings = make_listings()
    before = build_features(listings, make_market(), settings).set_index("id")

    train = before[before["split"] == "train"]
    chosen = train.index[0]
    changed = listings.copy()
    changed.loc[changed["id"] == chosen, "last_price"] *= 5
    after = build_features(changed, make_market(), settings).set_index("id")

    te_columns = ["te_h3_res8", "te_h3_res7", "te_city"]
    assert np.allclose(before.loc[chosen, te_columns].astype(float),
                       after.loc[chosen, te_columns].astype(float))

    same_cell_other_fold = train[(train["h3_res8"] == train.loc[chosen, "h3_res8"])
                                 & (train["fold"] != train.loc[chosen, "fold"])].index
    assert len(same_cell_other_fold) > 0
    assert not np.allclose(before.loc[same_cell_other_fold, "te_h3_res8"],
                           after.loc[same_cell_other_fold, "te_h3_res8"])


def test_test_rows_are_encoded_from_training_rows_only(settings):
    """Changing a TEST listing's price must not change any encoded feature anywhere."""
    listings = make_listings()
    before = build_features(listings, make_market(), settings).set_index("id")
    chosen = before.index[before["split"] == "test"][0]
    changed = listings.copy()
    changed.loc[changed["id"] == chosen, "last_price"] *= 5
    after = build_features(changed, make_market(), settings).set_index("id")
    for column in ["te_h3_res8", "te_h3_res7", "te_city"]:
        assert np.allclose(before[column], after[column])
