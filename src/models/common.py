"""Small helpers shared by all training scripts."""
import os

import mlflow
import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, get_path, load_settings


def load_splits() -> dict[str, pd.DataFrame]:
    """Read the feature table and return {"train": ..., "valid": ..., "test": ...}."""
    features = pd.read_parquet(get_path("processed") / "features.parquet")
    return {name: features[features["split"] == name].reset_index(drop=True)
            for name in ["train", "valid", "test"]}


def to_price(predicted_target, rows: pd.DataFrame) -> np.ndarray:
    """Turn a predicted relative target back into PLN.

    target = log(price) - log(baseline_price)   =>   price = exp(target) * baseline_price
    """
    return np.exp(np.asarray(predicted_target)) * rows["baseline_price"].to_numpy()


def models_dir():
    folder = PROJECT_ROOT / load_settings()["paths_models"]
    folder.mkdir(exist_ok=True)
    return folder


def start_mlflow() -> None:
    """Point MLflow at the local database and experiment from settings.yaml."""
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")   # no usage data sent to mlflow.org
    settings = load_settings()["mlflow"]
    mlflow.set_tracking_uri(settings["tracking_uri"])
    mlflow.set_experiment(settings["experiment"])


def save_predictions(model_name: str, splits: dict, predictions: dict) -> None:
    """Save id, actual price and predicted price for valid and test (used by evaluate.py)."""
    frames = []
    for name in ["valid", "test"]:
        rows = splits[name]
        frames.append(pd.DataFrame({
            "id": rows["id"], "split": name, "city": rows["city"],
            "price": rows["price"], "predicted_price": predictions[name]}))
    out = pd.concat(frames, ignore_index=True)
    out.to_parquet(get_path("processed") / f"predictions_{model_name}.parquet", index=False)


# --------------------------------------------------------------------------- model matrix
# Fixed list of category values. Fixing it here (instead of reading it from the data)
# guarantees the same columns in the same order in training, in ONNX and in the browser app.
CATEGORY_VALUES = {
    "city": ["bialystok", "bydgoszcz", "czestochowa", "gdansk", "gdynia", "katowice", "krakow",
             "lodz", "lublin", "poznan", "radom", "rzeszow", "szczecin", "warszawa", "wroclaw"],
    "building_type": ["apartmentBuilding", "blockOfFlats", "tenement", "unknown"],
    "building_material": ["brick", "concreteSlab", "unknown"],
    "condition": ["low", "premium", "unknown"],
    "ownership": ["condominium", "cooperative"],
}


def model_matrix(rows: pd.DataFrame) -> pd.DataFrame:
    """Numeric matrix for the tree models: numbers as they are, booleans as 0/1,
    categories as one 0/1 column per value (one-hot)."""
    from src.features.build_features import BOOLEAN_FEATURES, NUMERIC_FEATURES

    X = rows[NUMERIC_FEATURES].astype("float32").copy()
    for column in BOOLEAN_FEATURES:
        X[column] = rows[column].astype("float32")
    for column, values in CATEGORY_VALUES.items():
        for value in values:
            X[f"{column}={value}"] = (rows[column] == value).astype("float32")
    return X
