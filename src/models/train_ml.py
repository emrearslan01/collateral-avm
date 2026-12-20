"""Machine-learning models: Random Forest and LightGBM (tuned with Optuna).

Run from the project root (after train_baseline.py):
    python -m src.models.train_ml

Both models predict the same relative target as the baseline and use the same splits:
    train  -> fit
    valid  -> choose hyper-parameters and the number of trees (early stopping)
    test   -> reported once, at the end
"""
import joblib
import lightgbm as lgb
import mlflow
import numpy as np
import optuna
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from src.config import load_settings
from src.features.build_features import apply_target_encoding, fit_target_encoding
from src.models.common import (load_splits, model_matrix, models_dir, save_predictions,
                               start_mlflow, to_price)
from src.models.evaluate import compute_metrics

SEED = load_settings()["seed"]


def log_run(name: str, params: dict, splits: dict, predicted_target: dict) -> dict:
    """Metrics for every split, logged as one MLflow run. Returns predicted prices."""
    prices = {split: to_price(predicted_target[split], rows) for split, rows in splits.items()}
    with mlflow.start_run(run_name=name):
        mlflow.log_params(params)
        for split, rows in splits.items():
            for metric, value in compute_metrics(rows["price"], prices[split]).items():
                mlflow.log_metric(f"{split}_{metric}", value)
    for split in ["train", "valid", "test"]:
        m = compute_metrics(splits[split]["price"], prices[split])
        print(f"{name:<14} {split:<5}: MAPE {m['mape_pct']:5.2f}%  MdAPE {m['mdape_pct']:5.2f}%  "
              f"PPE10 {m['ppe10_pct']:5.1f}%  PPE20 {m['ppe20_pct']:5.1f}%  bias {m['bias_pct']:+5.2f}%")
    return prices


# --------------------------------------------------------------------------- random forest
def train_random_forest(X: dict, y: dict, params: dict) -> RandomForestRegressor:
    model = RandomForestRegressor(**params, n_jobs=-1, random_state=SEED)
    return model.fit(X["train"], y["train"])


# --------------------------------------------------------------------------- lightgbm
def fit_lightgbm(X: dict, y: dict, params: dict, settings: dict) -> lgb.LGBMRegressor:
    """Fit on train; stop adding trees when the validation error stops improving."""
    model = lgb.LGBMRegressor(**params, n_estimators=settings["max_rounds"], objective="regression",
                              random_state=SEED, verbose=-1, n_jobs=4)
    model.fit(X["train"], y["train"], eval_X=X["valid"], eval_y=y["valid"], eval_metric="l1",
              callbacks=[lgb.early_stopping(settings["early_stopping_rounds"], verbose=False)])
    return model


def tune_lightgbm(X: dict, y: dict, settings: dict) -> dict:
    """Optuna tries hyper-parameter combinations and keeps the one with the lowest
    mean absolute error on the validation month."""

    def objective(trial: optuna.Trial) -> float:
        params = {
            # The search space is kept small on purpose: the model must also run in the
            # browser, so trees are limited to 63 leaves and 1,500 rounds (a few MB).
            # A search up to 255 leaves gave +0.3 points of PPE10 for a model 8 times larger.
            "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.10, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 15, 63, log=True),        # tree size
            "min_child_samples": trial.suggest_int("min_child_samples", 5, 100, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),                # rows per tree
            "subsample_freq": 1,
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.4, 1.0),  # features per tree
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 10.0, log=True),  # L2 penalty
        }
        model = fit_lightgbm(X, y, params, settings)
        trial.set_user_attr("best_iteration", model.best_iteration_)
        return float(np.mean(np.abs(model.predict(X["valid"]) - y["valid"])))

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=settings["optuna_trials"])
    print(f"Optuna: best validation MAE (log scale) {study.best_value:.4f} "
          f"after {len(study.trials)} trials, {study.best_trial.user_attrs['best_iteration']} trees")
    return {**study.best_params, "subsample_freq": 1}


# --------------------------------------------------------------------------- spatial check
def spatial_cv_lightgbm(train: pd.DataFrame, params: dict, n_trees: int, n_folds: int = 5) -> dict:
    """Hold out whole districts (H3 resolution 7), as in the baseline's spatial check."""
    smoothing = load_settings()["features"]["te_smoothing"]
    districts = pd.Series(train["h3_res7"].unique()).sample(frac=1, random_state=SEED)
    fold = train["h3_res7"].map({district: i % n_folds for i, district in enumerate(districts)})

    predicted_price = np.zeros(len(train))
    for k in range(n_folds):
        fit_rows, held_out = train[fold != k], train[fold == k].copy()
        held_out[["te_city", "te_h3_res7", "te_h3_res8"]] = apply_target_encoding(
            held_out, fit_target_encoding(fit_rows), smoothing)
        model = lgb.LGBMRegressor(**params, n_estimators=n_trees, random_state=SEED, verbose=-1, n_jobs=4)
        model.fit(model_matrix(fit_rows), fit_rows["target"])
        predicted_price[(fold == k).to_numpy()] = to_price(model.predict(model_matrix(held_out)), held_out)
    return compute_metrics(train["price"], predicted_price)


def main() -> None:
    settings = load_settings()["models"]
    start_mlflow()
    splits = load_splits()
    X = {name: model_matrix(rows) for name, rows in splits.items()}
    y = {name: rows["target"] for name, rows in splits.items()}
    print(f"{X['train'].shape[1]} input columns, {len(X['train']):,} training rows\n")

    # 1. Random Forest
    forest = train_random_forest(X, y, settings["random_forest"])
    forest_prices = log_run("random_forest", {"model": "random_forest", **settings["random_forest"]},
                            splits, {name: forest.predict(X[name]) for name in splits})
    save_predictions("random_forest", splits, forest_prices)
    joblib.dump(forest, models_dir() / "random_forest.joblib", compress=3)
    print()

    # 2. LightGBM: tune, then refit once with the best settings
    best_params = tune_lightgbm(X, y, settings["lightgbm"])
    booster = fit_lightgbm(X, y, best_params, settings["lightgbm"])
    lgbm_prices = log_run("lightgbm", {"model": "lightgbm", **best_params,
                                       "n_trees": booster.best_iteration_},
                          splits, {name: booster.predict(X[name]) for name in splits})
    save_predictions("lightgbm", splits, lgbm_prices)
    joblib.dump({"model": booster, "params": best_params, "n_trees": booster.best_iteration_,
                 "columns": list(X["train"].columns)}, models_dir() / "lightgbm.joblib")

    # 3. Spatial check for LightGBM
    spatial = spatial_cv_lightgbm(splits["train"], best_params, booster.best_iteration_)
    with mlflow.start_run(run_name="lightgbm_spatial_cv"):
        mlflow.log_params({"model": "lightgbm", "validation": "grouped by h3_res7"})
        mlflow.log_metrics({f"spatial_cv_{k}": v for k, v in spatial.items()})
    print(f"\nlightgbm spatial CV (unseen districts): MAPE {spatial['mape_pct']:.2f}%  "
          f"PPE10 {spatial['ppe10_pct']:.1f}%")

    # 4. Done-when check for this step
    baseline = pd.read_parquet(models_dir().parent / "data" / "processed" / "predictions_baseline.parquet")
    baseline_test = baseline[baseline["split"] == "test"]
    baseline_ppe10 = compute_metrics(baseline_test["price"], baseline_test["predicted_price"])["ppe10_pct"]
    lgbm_ppe10 = compute_metrics(splits["test"]["price"], lgbm_prices["test"])["ppe10_pct"]
    print(f"\nTest PPE10: baseline {baseline_ppe10:.1f}%  ->  LightGBM {lgbm_ppe10:.1f}%")


if __name__ == "__main__":
    main()
