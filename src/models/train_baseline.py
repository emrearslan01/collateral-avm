"""Baseline: hedonic regression (the classic valuation model).

Run from the project root (after build_features.py):
    python -m src.models.train_baseline

"Hedonic" = the price of a flat is the sum of the values of its characteristics.
With a log target, each coefficient reads as a percentage: a coefficient of 0.03 on
has_balcony means "a balcony adds about 3 % to the price, everything else equal".

Four runs are logged to MLflow so the design choices can be compared:
    naive_city_level      no model: every flat is worth area x last month's city price per m2
    hedonic_log_price     classic regression on log(price), no market level  (shows the drift problem)
    hedonic               classic regression on the relative target
    hedonic_neighbourhood the same plus the H3 neighbourhood price level (target encoding)
"""
import joblib
import mlflow
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from src.config import get_path, load_settings
from src.features.build_features import apply_target_encoding, fit_target_encoding
from src.models.common import load_splits, models_dir, save_predictions, start_mlflow, to_price
from src.models.evaluate import compute_metrics

DISTANCES = ["school_distance_km", "clinic_distance_km", "post_office_distance_km",
             "kindergarten_distance_km", "restaurant_distance_km", "college_distance_km",
             "pharmacy_distance_km"]
FLAGS = ["is_top_floor", "is_lowest_floor", "has_parking", "has_balcony", "has_elevator",
         "has_security", "has_storage", "was_missing_floor", "was_missing_build_year",
         "was_missing_has_elevator"]
CATEGORIES = ["city", "building_type", "building_material", "condition", "ownership", "build_decade"]
# The category left out of each group. Coefficients are read relative to it.
REFERENCE = {"city": "warszawa", "building_type": "blockOfFlats", "building_material": "brick",
             "condition": "unknown", "ownership": "condominium", "build_decade": "1970s"}


def design_matrix(rows: pd.DataFrame, with_neighbourhood: bool) -> pd.DataFrame:
    """Build the regression inputs (X) by hand, so every column has a clear meaning."""
    X = pd.DataFrame(index=rows.index)
    X["log_area"] = np.log(rows["area_m2"])
    X["rooms"] = rows["rooms"]
    X["floor_ratio"] = rows["floor_ratio"]
    X["log_floor_count"] = np.log(rows["floor_count"])
    X["poi_count_per_100"] = rows["poi_count"] / 100
    for column in DISTANCES:
        X[column] = rows[column]
    for column in FLAGS:
        X[column] = rows[column].astype(int)

    # One 0/1 column per category value, except the reference value
    for column in CATEGORIES:
        for value in sorted(rows[column].unique()):
            if value != REFERENCE[column]:
                X[f"{column}={value}"] = (rows[column] == value).astype(int)

    # The EDA showed that distance to the centre matters in some cities and not in others,
    # so every city gets its own slope.
    for city in sorted(rows["city"].unique()):
        X[f"centre_km:{city}"] = rows["centre_distance_km"] * (rows["city"] == city)

    if with_neighbourhood:
        X["te_h3_res8"] = rows["te_h3_res8"]
    return X


def fit_and_predict(splits: dict, with_neighbourhood: bool, target_column: str):
    """Fit ordinary least squares on train; return model, columns and predicted targets."""
    X_train = design_matrix(splits["train"], with_neighbourhood)
    model = LinearRegression().fit(X_train, splits["train"][target_column])
    predicted = {}
    for name, rows in splits.items():
        # reindex: a category value missing in valid/test simply gets a column of zeros
        X = design_matrix(rows, with_neighbourhood).reindex(columns=X_train.columns, fill_value=0)
        predicted[name] = model.predict(X)
    return model, list(X_train.columns), predicted


def log_run(name: str, params: dict, splits: dict, prices: dict) -> dict:
    """Compute metrics for every split and log one MLflow run."""
    with mlflow.start_run(run_name=name):
        mlflow.log_params(params)
        results = {}
        for split_name, rows in splits.items():
            results[split_name] = compute_metrics(rows["price"], prices[split_name])
            for metric, value in results[split_name].items():
                mlflow.log_metric(f"{split_name}_{metric}", value)
    test = results["test"]
    print(f"{name:<24} test: MAPE {test['mape_pct']:5.2f}%  MdAPE {test['mdape_pct']:5.2f}%  "
          f"PPE10 {test['ppe10_pct']:5.1f}%  PPE20 {test['ppe20_pct']:5.1f}%  bias {test['bias_pct']:+5.2f}%")
    return results


def spatial_cv(train: pd.DataFrame, with_neighbourhood: bool, n_folds: int = 5) -> dict:
    """How good is the model in districts it has never seen?

    Whole H3 parent cells (districts) are held out together. For the held-out district the
    neighbourhood encoding is rebuilt from the other districts only, so it falls back to
    the city level - exactly what would happen for a flat in a brand-new area.
    """
    smoothing = load_settings()["features"]["te_smoothing"]
    districts = pd.Series(train["h3_res7"].unique()).sample(frac=1, random_state=42)
    fold_of_district = {district: i % n_folds for i, district in enumerate(districts)}
    fold = train["h3_res7"].map(fold_of_district)

    predicted_price = np.zeros(len(train))
    for k in range(n_folds):
        fit_rows, held_out = train[fold != k].copy(), train[fold == k].copy()
        if with_neighbourhood:
            # fit_rows keep their out-of-fold encodings; only the held-out district is re-encoded
            encoding = fit_target_encoding(fit_rows)
            held_out[["te_city", "te_h3_res7", "te_h3_res8"]] = apply_target_encoding(
                held_out, encoding, smoothing)
        _, _, predicted = fit_and_predict({"train": fit_rows, "held_out": held_out},
                                          with_neighbourhood, "target")
        predicted_price[(fold == k).to_numpy()] = to_price(predicted["held_out"], held_out)
    return compute_metrics(train["price"], predicted_price)


def write_coefficients(model, columns: list[str]) -> None:
    """Save the hedonic coefficients as a readable table: docs/baseline_coefficients.md."""
    coefficients = pd.Series(model.coef_, index=columns)
    effect_pct = 100 * (np.exp(coefficients) - 1)          # exact % effect of +1 in the feature

    def section(title: str, names: list[str], note: str) -> list[str]:
        lines = [f"## {title}", "", note, "", "| Feature | Coefficient | Effect on price |", "|---|---|---|"]
        for column in names:
            lines.append(f"| `{column}` | {coefficients[column]:+.4f} | {effect_pct[column]:+.1f}% |")
        return lines + [""]

    groups = {
        "Amenities and floor position": [c for c in FLAGS if not c.startswith("was_missing")],
        "Building type, material, condition, ownership": [
            c for c in columns if c.split("=")[0] in ("building_type", "building_material", "condition", "ownership")],
        "Build decade": [c for c in columns if c.startswith("build_decade=")],
        "Distance to the city centre (per km), by city": [c for c in columns if c.startswith("centre_km:")],
        "Other distances (per km) and surroundings": DISTANCES + ["poi_count_per_100"],
        "Size and height": ["log_area", "rooms", "floor_ratio", "log_floor_count"],
        "City": [c for c in columns if c.startswith("city=")],
        "Missing-value flags": [c for c in FLAGS if c.startswith("was_missing")],
    }
    notes = {
        "Amenities and floor position": "Effect of having the feature, everything else equal.",
        "Building type, material, condition, ownership":
            "Relative to: block of flats, brick, condition unknown, condominium.",
        "Build decade": "Relative to buildings from the 1970s.",
        "Distance to the city centre (per km), by city": "Effect of one extra kilometre from the centre.",
        "Other distances (per km) and surroundings": "Effect of one extra kilometre / of 100 more points of interest.",
        "Size and height":
            "The target is already per m2 of a typical flat, so `log_area` measures how price per m2 "
            "changes with size: a coefficient of -0.2 means a 10 % larger flat is about 2 % cheaper per m2. "
            "The effect column is not meaningful for the two log features.",
        "City": "Relative to Warsaw, after removing each city's own price level. Close to zero by design.",
        "Missing-value flags": "Listings where the value was missing in the advert.",
    }
    lines = [
        "# Hedonic baseline: coefficients",
        "",
        "Generated by `python -m src.models.train_baseline` (model `hedonic`, ordinary least squares).",
        "",
        "Target: log of price relative to `area x last month's city price per m2`. A coefficient b "
        "means the price changes by `exp(b) - 1` when the feature goes up by one, holding all other "
        "features fixed. These are associations in asking prices, not guaranteed causal effects.",
        "",
    ]
    for title, names in groups.items():
        lines += section(title, names, notes[title])
    (get_path("docs") / "baseline_coefficients.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    start_mlflow()
    splits = load_splits()
    print({name: len(rows) for name, rows in splits.items()})

    # 0. No model at all: target = 0 for everyone
    naive = {name: rows["baseline_price"].to_numpy() for name, rows in splits.items()}
    log_run("naive_city_level", {"model": "none"}, splits, naive)

    # 1. Classic regression on log(price): no knowledge of the current market level
    _, _, predicted = fit_and_predict(splits, with_neighbourhood=False, target_column="log_price")
    log_run("hedonic_log_price", {"model": "ols", "target": "log_price", "neighbourhood": False},
            splits, {name: np.exp(p) for name, p in predicted.items()})

    # 2. Classic regression on the relative target
    model, columns, predicted = fit_and_predict(splits, with_neighbourhood=False, target_column="target")
    prices = {name: to_price(p, splits[name]) for name, p in predicted.items()}
    log_run("hedonic", {"model": "ols", "target": "relative", "neighbourhood": False,
                        "n_features": len(columns)}, splits, prices)
    write_coefficients(model, columns)

    # 3. The same plus the neighbourhood price level
    model_nb, columns_nb, predicted = fit_and_predict(splits, with_neighbourhood=True, target_column="target")
    prices_nb = {name: to_price(p, splits[name]) for name, p in predicted.items()}
    log_run("hedonic_neighbourhood", {"model": "ols", "target": "relative", "neighbourhood": True,
                                      "n_features": len(columns_nb)}, splits, prices_nb)

    # The neighbourhood version is "the baseline" that later models must beat
    save_predictions("baseline", splits, prices_nb)
    joblib.dump({"model": model_nb, "columns": columns_nb}, models_dir() / "baseline.joblib")

    # Spatial check: unseen districts
    print("\nSpatial cross-validation on the training period (whole districts held out):")
    for name, flag in [("hedonic", False), ("hedonic_neighbourhood", True)]:
        metrics = spatial_cv(splits["train"], with_neighbourhood=flag)
        with mlflow.start_run(run_name=f"{name}_spatial_cv"):
            mlflow.log_params({"model": "ols", "validation": "grouped by h3_res7", "neighbourhood": flag})
            mlflow.log_metrics({f"spatial_cv_{k}": v for k, v in metrics.items()})
        print(f"{name:<24} MAPE {metrics['mape_pct']:5.2f}%  MdAPE {metrics['mdape_pct']:5.2f}%  "
              f"PPE10 {metrics['ppe10_pct']:5.1f}%")
    print("\nCoefficients -> docs/baseline_coefficients.md")


if __name__ == "__main__":
    main()
