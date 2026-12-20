"""Write the JSON files the web app reads. The app has no server: everything it shows
comes from these files and from the ONNX models.

Run from the project root (after export_onnx.py and drift.py):
    python -m src.export.app_data

Output folder: app/public/data/
    valuation.json     lookup tables to build the model inputs in the browser
    map.json           one record per H3 cell (median price per m2, listings)
    metrics.json       model comparison, error by city and segment, scatter sample
    portfolio.json     the loan book (one entry per loan) + Python results for the stress slider
    monitoring.json    PSI and monthly performance (copied from step 12)
    explain.json       SHAP: global importance and worked examples (copied from step 10)
    parity_flats.json  20 test flats with the Python predictions, for the JavaScript test
"""
import json
import shutil

import joblib
import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, get_path, load_settings
from src.features.build_features import BOOLEAN_FEATURES, NUMERIC_FEATURES, fit_target_encoding
from src.models.common import CATEGORY_VALUES, model_matrix, models_dir
from src.models.evaluate import MODELS, add_segments, compute_metrics, interval_metrics, \
    load_test_predictions, metrics_by_group
from src.models.train_quantile import predict_quantiles
from src.portfolio.stress_test import run_scenario

APP_DATA_DIR = PROJECT_ROOT / "app" / "public" / "data"

# City names with Polish letters, for display only
CITY_LABELS = {
    "bialystok": "Białystok", "bydgoszcz": "Bydgoszcz", "czestochowa": "Częstochowa",
    "gdansk": "Gdańsk", "gdynia": "Gdynia", "katowice": "Katowice", "krakow": "Kraków",
    "lodz": "Łódź", "lublin": "Lublin", "poznan": "Poznań", "radom": "Radom",
    "rzeszow": "Rzeszów", "szczecin": "Szczecin", "warszawa": "Warszawa", "wroclaw": "Wrocław",
}
# Inputs a user cannot know by heart. The app fills them from the neighbourhood.
SURROUNDINGS = ["centre_distance_km", "poi_count", "school_distance_km", "clinic_distance_km",
                "post_office_distance_km", "kindergarten_distance_km", "restaurant_distance_km",
                "college_distance_km", "pharmacy_distance_km"]
# Raw inputs of one flat (everything else is derived from these in the browser)
RAW_INPUTS = ["city", "latitude", "longitude", "area_m2", "rooms", "floor", "floor_count", "build_year",
              "building_type", "building_material", "condition", "ownership",
              "has_parking", "has_balcony", "has_elevator", "has_security", "has_storage",
              "was_missing_floor", "was_missing_build_year", "was_missing_has_elevator", *SURROUNDINGS]


def write_json(name: str, content) -> None:
    path = APP_DATA_DIR / name
    path.write_text(json.dumps(content, separators=(",", ":")), encoding="utf-8")
    print(f"{name}: {path.stat().st_size / 1024:,.0f} KB")


def records(frame: pd.DataFrame, decimals: int = 2) -> list[dict]:
    return json.loads(frame.round(decimals).to_json(orient="records"))


# --------------------------------------------------------------------------- valuation.json
def valuation_tables(features: pd.DataFrame, market: pd.DataFrame, saved: dict, settings: dict) -> dict:
    train = features[features["split"] == "train"]
    encoding = fit_target_encoding(train)            # the same tables valid/test rows were encoded with
    latest_month = market["snapshot_month"].max()
    latest = market[market["snapshot_month"] == latest_month].set_index("city")
    typical = features[features["valuation_month"] >= settings["split"]["valid_months"][0]]

    cities = {}
    for city, rows in features.groupby("city"):
        recent = typical[typical["city"] == city]
        cities[city] = {
            "label": CITY_LABELS[city],
            # the app values flats "after the latest month", so last month's level = latest level
            "price_level": float(latest.loc[city, "median_price_per_m2"]),
            "gross_yield": float(latest.loc[city, "gross_yield_pct"]),
            "te": round(float(encoding["city"][city]), 6),
            "centre": [round(float(rows["latitude"].median()), 5), round(float(rows["longitude"].median()), 5)],
            "bounds": [[float(rows["latitude"].min()), float(rows["longitude"].min())],
                       [float(rows["latitude"].max()), float(rows["longitude"].max())]],
            "surroundings": [round(float(rows[c].median()), 3) for c in SURROUNDINGS],
            # a typical flat of the city: the starting point of the form and of the "what moves
            # the value" comparison
            "typical": {
                "area_m2": float(recent["area_m2"].median()), "rooms": int(recent["rooms"].median()),
                "floor": int(recent["floor"].median()), "floor_count": int(recent["floor_count"].median()),
                "build_year": int(recent["build_year"].median()),
                **{c: recent[c].mode().iloc[0] for c in CATEGORY_VALUES if c != "city"},
                **{c: bool(recent[c].mean() >= 0.5) for c in
                   ["has_parking", "has_balcony", "has_elevator", "has_security", "has_storage"]},
            },
        }

    def cell_table(table: pd.DataFrame) -> dict:
        return {cell: [round(float(s), 5), int(n)] for cell, s, n in
                zip(table.index, table["sum"], table["count"])}

    cell_medians = features.groupby("h3_res8")[SURROUNDINGS].median().round(3)
    return {
        "columns": saved["columns"],
        "numeric_features": NUMERIC_FEATURES,
        "boolean_features": BOOLEAN_FEATURES,
        "category_values": CATEGORY_VALUES,
        "surroundings": SURROUNDINGS,
        "h3_resolution": settings["features"]["h3_resolution"],
        "h3_parent_resolution": settings["features"]["h3_parent_resolution"],
        "te_smoothing": settings["features"]["te_smoothing"],
        "calibration_delta": saved["delta"],
        "market_month": latest_month,
        "valuation_year": int(latest_month[:4]),
        "cities": cities,
        "te_res7": cell_table(encoding["h3_res7"]),       # cell -> [sum of targets, listings]
        "te_res8": cell_table(encoding["h3_res8"]),
        "cell_surroundings": {cell: values for cell, values in
                              zip(cell_medians.index, cell_medians.to_numpy().tolist())},
    }


# --------------------------------------------------------------------------- map.json
def map_cells(features: pd.DataFrame, min_listings: int = 5) -> dict:
    """Per hexagon: listings, median asking price per m2, and how it compares with its city."""
    cells = (features.groupby(["h3_res8", "city"])
             .agg(listings=("id", "size"), price_per_m2=("price_per_m2", "median"),
                  area_m2=("area_m2", "median"), build_year=("build_year", "median"))
             .reset_index())
    cells = cells[cells["listings"] >= min_listings]
    city_median = features.groupby("city")["price_per_m2"].median()
    cells["vs_city_pct"] = 100 * (cells["price_per_m2"] / cells["city"].map(city_median) - 1)
    return {
        "min_listings": min_listings,
        "fields": ["cell", "city", "listings", "price_per_m2", "vs_city_pct", "area_m2", "build_year"],
        "cells": [[r.h3_res8, r.city, int(r.listings), round(r.price_per_m2), round(r.vs_city_pct, 1),
                   round(r.area_m2, 1), int(r.build_year)] for r in cells.itertuples()],
    }


# --------------------------------------------------------------------------- metrics.json
def model_metrics(seed: int) -> dict:
    table = add_segments(load_test_predictions())
    models = []
    for name, label in MODELS.items():
        models.append({"model": label, **compute_metrics(table["price"], table[f"pred_{name}"])})
    naive = compute_metrics(table["price"], table["baseline_price"])
    models.insert(0, {"model": "Naive (area × city price level)", **naive})

    def grouped(column: str) -> list[dict]:
        return records(metrics_by_group(table, column, model="quantile").reset_index()
                       .rename(columns={column: "group"}).astype({"group": str}))

    sample = table.sample(1500, random_state=seed)
    return {
        "test_months": sorted(table["valuation_month"].unique()),
        "test_listings": int(len(table)),
        "models": models,
        "interval": interval_metrics(table["price"], table["q10_price"], table["q90_price"],
                                     table["pred_quantile"]),
        "by_city": grouped("city"),
        "by_price_segment": grouped("price_segment"),
        "by_age_group": grouped("age_group"),
        "by_area_group": grouped("area_group"),
        # [actual, predicted, q10, q90] in thousand PLN
        "scatter": [[round(a / 1000), round(p / 1000), round(lo / 1000), round(hi / 1000)] for a, p, lo, hi in
                    zip(sample["price"], sample["pred_quantile"], sample["q10_price"], sample["q90_price"])],
        "error_histogram": error_histogram(table),
    }


def error_histogram(table: pd.DataFrame) -> list[dict]:
    """Share of test flats per 5-point band of signed error (predicted vs asking)."""
    error = 100 * (table["pred_quantile"] / table["price"] - 1)
    edges = np.arange(-40, 45, 5)
    counts = np.histogram(error.clip(-39.9, 39.9), bins=edges)[0]
    return [{"from": int(lo), "to": int(lo + 5), "share_pct": round(100 * c / len(error), 2)}
            for lo, c in zip(edges[:-1], counts)]


# --------------------------------------------------------------------------- portfolio.json
def portfolio(book: pd.DataFrame, settings: dict) -> dict:
    cities = sorted(book["city"].unique())
    stress = settings["stress_test"]
    return {
        "reporting_month": settings["mortgage_book"]["reporting_month"],
        "cities": cities,
        "ltv_buckets": stress["ltv_buckets"],
        "price_shocks": stress["price_shocks"],
        # one entry per loan: [city index, outstanding balance, AVM value, AVM q10]
        "loans": [[cities.index(c), round(b), round(v), round(q)] for c, b, v, q in
                  zip(book["city"], book["outstanding_balance"], book["avm_value"], book["avm_q10"])],
        # Python results for a few scenarios: the JavaScript test must reproduce them
        "python_check": [run_scenario(book.assign(outstanding_balance=book["outstanding_balance"].round(),
                                                  avm_value=book["avm_value"].round()), shock, discount)
                         for shock, discount in [(0.0, 0.0), (-0.15, 0.0), (-0.30, 0.05)]],
    }


# --------------------------------------------------------------------------- parity_flats.json
def parity_flats(features: pd.DataFrame, saved: dict, seed: int, n: int = 20) -> list[dict]:
    """Raw inputs of 20 test flats + what Python predicts for them."""
    rows = features[features["split"] == "test"].sample(n, random_state=seed).reset_index(drop=True)
    quantiles = predict_quantiles(saved["models"], model_matrix(rows))     # log scale, sorted
    quantiles[:, 0] -= saved["delta"]
    quantiles[:, 2] += saved["delta"]
    prices = np.exp(quantiles) * rows[["baseline_price"]].to_numpy()

    flats = []
    for i, row in rows.iterrows():
        flat = {name: (row[name].item() if hasattr(row[name], "item") else row[name]) for name in RAW_INPUTS}
        flats.append({
            "inputs": flat,
            "market": {"price_level": float(row["price_level_prev"]), "gross_yield": float(row["gross_yield_prev"]),
                       "valuation_year": int(row["valuation_month"][:4])},
            "expected": {"q10": float(prices[i, 0]), "q50": float(prices[i, 1]), "q90": float(prices[i, 2]),
                         "te_h3_res8": float(row["te_h3_res8"]), "h3_res8": row["h3_res8"]},
        })
    return flats


def main() -> None:
    settings = load_settings()
    processed = get_path("processed")
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

    features = pd.read_parquet(processed / "features.parquet")
    market = pd.read_parquet(processed / "market_monthly.parquet")
    book = pd.read_parquet(processed / "mortgage_book.parquet")
    saved = joblib.load(models_dir() / "quantile.joblib")

    write_json("valuation.json", valuation_tables(features, market, saved, settings))
    write_json("map.json", map_cells(features))
    write_json("metrics.json", model_metrics(settings["seed"]))
    write_json("portfolio.json", portfolio(book, settings))
    write_json("parity_flats.json", parity_flats(features, saved, settings["seed"]))
    market_columns = ["city", "snapshot_month", "median_price_per_m2", "price_index", "gross_yield_pct"]
    write_json("market.json", records(market[market_columns]))
    shutil.copy(processed / "monitoring.json", APP_DATA_DIR / "monitoring.json")
    shutil.copy(processed / "shap_examples.json", APP_DATA_DIR / "explain.json")
    print("copied monitoring.json and explain.json")


if __name__ == "__main__":
    main()
