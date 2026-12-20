"""Prediction intervals: quantile LightGBM at 10 %, 50 % and 90 %.

Run from the project root (after train_ml.py):
    python -m src.models.train_quantile

A normal model answers "what is the expected value?". A quantile model answers
"below which value do q % of similar flats fall?". Three models give
    q10 (cautious value), q50 (median = the valuation), q90 (optimistic value)
and [q10, q90] is an 80 % prediction interval.

Raw quantile models are usually a little too narrow or too wide on new data, so the
interval is calibrated on the validation month: both ends are moved by one number
(`delta`) chosen so that 80 % of the validation prices fall inside.
"""
import joblib
import lightgbm as lgb
import mlflow
import numpy as np
import pandas as pd

from src.config import get_path, load_settings
from src.models.common import load_splits, model_matrix, models_dir, start_mlflow, to_price
from src.models.evaluate import compute_metrics, interval_metrics

SEED = load_settings()["seed"]


def fit_quantile_model(X: dict, y: dict, quantile: float, params: dict, settings: dict) -> lgb.LGBMRegressor:
    """Same settings as the tuned point model, but with the quantile ("pinball") loss."""
    model = lgb.LGBMRegressor(**params, objective="quantile", alpha=quantile,
                              n_estimators=settings["max_rounds"], random_state=SEED,
                              verbose=-1, n_jobs=4)
    model.fit(X["train"], y["train"], eval_X=X["valid"], eval_y=y["valid"], eval_metric="quantile",
              callbacks=[lgb.early_stopping(settings["early_stopping_rounds"], verbose=False)])
    return model


def predict_quantiles(models: dict, X: pd.DataFrame) -> np.ndarray:
    """Columns: q10, q50, q90 (log scale). Sorting each row guarantees q10 <= q50 <= q90,
    because three separately trained models can cross in rare cases."""
    raw = np.column_stack([models[q].predict(X) for q in sorted(models)])
    return np.sort(raw, axis=1)


def calibration_delta(y_valid: np.ndarray, lower: np.ndarray, upper: np.ndarray, coverage: float) -> float:
    """Conformalized quantile regression.

    For each validation flat, `miss` says how far the actual value lies OUTSIDE the interval
    (negative if it is inside). If we widen both ends by the 80th percentile of `miss`,
    exactly 80 % of the validation flats are inside. A negative delta narrows the interval.
    """
    miss = np.maximum(lower - y_valid, y_valid - upper)
    n = len(miss)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)      # small-sample correction
    return float(np.quantile(miss, level))


def main() -> None:
    all_settings = load_settings()["models"]
    settings, lgbm_settings = all_settings["quantile"], all_settings["lightgbm"]
    start_mlflow()
    splits = load_splits()
    X = {name: model_matrix(rows) for name, rows in splits.items()}
    y = {name: rows["target"].to_numpy() for name, rows in splits.items()}
    params = joblib.load(models_dir() / "lightgbm.joblib")["params"]   # tuned in step 7

    models = {}
    for quantile in settings["quantiles"]:
        models[quantile] = fit_quantile_model(X, y, quantile, params, lgbm_settings)
        print(f"q{int(quantile * 100)}: {models[quantile].best_iteration_} trees")

    raw = {name: predict_quantiles(models, X[name]) for name in splits}
    delta = calibration_delta(y["valid"], raw["valid"][:, 0], raw["valid"][:, 2],
                              settings["target_coverage"])
    print(f"calibration delta (log scale): {delta:+.4f}  "
          f"= each end moves by {100 * (np.exp(delta) - 1):+.2f}% of the price\n")

    frames = []
    with mlflow.start_run(run_name="lightgbm_quantile"):
        mlflow.log_params({"model": "lightgbm_quantile", "quantiles": str(settings["quantiles"]),
                           "calibration_delta": delta, **params})
        for name, rows in splits.items():
            q10 = to_price(raw[name][:, 0] - delta, rows)
            q50 = to_price(raw[name][:, 1], rows)
            q90 = to_price(raw[name][:, 2] + delta, rows)
            q10_raw, q90_raw = to_price(raw[name][:, 0], rows), to_price(raw[name][:, 2], rows)

            before = interval_metrics(rows["price"], q10_raw, q90_raw, q50)
            after = interval_metrics(rows["price"], q10, q90, q50)
            point = compute_metrics(rows["price"], q50)
            for metric, value in {**after, **point}.items():
                mlflow.log_metric(f"{name}_{metric}", value)
            mlflow.log_metric(f"{name}_coverage_uncalibrated_pct", before["coverage_pct"])
            print(f"{name:<5}: coverage {before['coverage_pct']:.1f}% -> {after['coverage_pct']:.1f}% "
                  f"after calibration | width {after['avg_width_pct']:.1f}% of the median | "
                  f"below {after['below_lower_pct']:.1f}% above {after['above_upper_pct']:.1f}% | "
                  f"median model PPE10 {point['ppe10_pct']:.1f}%")
            if name != "train":
                frames.append(pd.DataFrame({
                    "id": rows["id"], "split": name, "city": rows["city"], "price": rows["price"],
                    "q10_price": q10, "predicted_price": q50, "q90_price": q90}))

    pd.concat(frames, ignore_index=True).to_parquet(
        get_path("processed") / "predictions_quantile.parquet", index=False)
    joblib.dump({"models": models, "delta": delta, "columns": list(X["train"].columns)},
                models_dir() / "quantile.joblib")


if __name__ == "__main__":
    main()
