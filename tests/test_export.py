"""Tests for the ONNX export and the app data files (step 13)."""
import json

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest

from src.config import PROJECT_ROOT
from src.export.app_data import error_histogram, map_cells
from src.models.export_onnx import export_model, max_price_difference, predict_onnx

APP_DATA = PROJECT_ROOT / "app" / "public" / "data"


def test_onnx_matches_lightgbm(tmp_path):
    rng = np.random.default_rng(42)
    X = rng.normal(size=(500, 6)).astype(np.float32)
    y = X[:, 0] * 0.3 + np.where(X[:, 1] > 0, 0.2, -0.1) + rng.normal(scale=0.05, size=500)
    model = lgb.LGBMRegressor(n_estimators=30, objective="quantile", alpha=0.5, verbose=-1).fit(X, y)

    path = tmp_path / "model.onnx"
    export_model(model, n_features=6, path=path)
    assert max_price_difference(model.predict(X), predict_onnx(path, X)) < 0.005


def test_max_price_difference_is_relative_price_gap():
    # log(1.01) apart on the log scale = prices 1 % apart
    assert abs(max_price_difference(np.array([0.0, 0.0]), np.array([0.0, np.log(1.01)])) - 0.01) < 1e-12


def test_map_cells_drops_small_cells_and_compares_with_city():
    features = pd.DataFrame({
        "id": range(8), "h3_res8": ["a"] * 5 + ["b"] * 3, "city": ["x"] * 8,
        "price_per_m2": [10_000] * 5 + [20_000] * 3, "area_m2": [50.0] * 8, "build_year": [2000] * 8})
    result = map_cells(features, min_listings=5)
    assert [cell[0] for cell in result["cells"]] == ["a"]            # "b" has only 3 listings
    assert result["cells"][0][2] == 5
    assert result["cells"][0][4] == 0.0                              # city median is 10,000 too


def test_error_histogram_shares_sum_to_100():
    table = pd.DataFrame({"price": [100.0] * 4, "pred_quantile": [90.0, 101.0, 104.0, 300.0]})
    histogram = error_histogram(table)
    assert abs(sum(band["share_pct"] for band in histogram) - 100) < 0.01
    assert histogram[-1]["share_pct"] == 25.0                        # the +200 % error is clipped into the last band


@pytest.mark.skipif(not (APP_DATA / "valuation.json").exists(), reason="app data not exported")
def test_exported_valuation_tables_are_consistent():
    tables = json.loads((APP_DATA / "valuation.json").read_text(encoding="utf-8"))
    assert len(tables["columns"]) == 59
    assert set(tables["cities"]) == set(tables["category_values"]["city"])
    assert all(len(city["surroundings"]) == len(tables["surroundings"]) for city in tables["cities"].values())
    flats = json.loads((APP_DATA / "parity_flats.json").read_text(encoding="utf-8"))
    assert len(flats) == 20
    assert all(flat["expected"]["q10"] <= flat["expected"]["q50"] <= flat["expected"]["q90"] for flat in flats)
