"""Export the three quantile models to ONNX, so they can run in the browser.

Run from the project root (after train_quantile.py):
    python -m src.models.export_onnx

ONNX is a file format for models that many runtimes can read. The web app loads these
files with onnxruntime-web, so a valuation needs no server.

Output: app/public/models/q10.onnx, q50.onnx, q90.onnx
Check : the ONNX predictions must match the Python predictions (as prices) within 0.5 %.
"""
import joblib
import numpy as np
import onnxruntime as ort
from onnxmltools import convert_lightgbm
from onnxmltools.convert.common.data_types import FloatTensorType

from src.config import PROJECT_ROOT
from src.models.common import load_splits, model_matrix, models_dir

ONNX_DIR = PROJECT_ROOT / "app" / "public" / "models"
TOLERANCE = 0.005          # 0.5 % of the price
MODEL_NAMES = {0.1: "q10", 0.5: "q50", 0.9: "q90"}


def export_model(model, n_features: int, path) -> None:
    """Convert one LightGBM model. Input: float32 matrix [rows, n_features] named "input"."""
    onnx_model = convert_lightgbm(model, initial_types=[("input", FloatTensorType([None, n_features]))],
                                  target_opset=15, zipmap=False)
    path.write_bytes(onnx_model.SerializeToString())


def predict_onnx(path, X: np.ndarray) -> np.ndarray:
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return session.run(None, {"input": X.astype(np.float32)})[0].ravel()


def max_price_difference(python_target: np.ndarray, onnx_target: np.ndarray) -> float:
    """Largest relative difference between the two PRICES. Targets are on the log scale,
    so the price ratio is exp(difference)."""
    return float(np.max(np.abs(np.exp(onnx_target - python_target) - 1)))


def main() -> None:
    saved = joblib.load(models_dir() / "quantile.joblib")
    X = model_matrix(load_splits()["test"]).to_numpy(dtype=np.float32)
    ONNX_DIR.mkdir(parents=True, exist_ok=True)

    for quantile, model in saved["models"].items():
        path = ONNX_DIR / f"{MODEL_NAMES[quantile]}.onnx"
        export_model(model, X.shape[1], path)
        difference = max_price_difference(model.predict(X), predict_onnx(path, X))
        print(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB, {model.best_iteration_} trees, "
              f"largest price difference vs Python on {len(X):,} test flats: {100 * difference:.4f}%")
        if difference > TOLERANCE:
            raise SystemExit(f"ONNX and Python disagree by more than {100 * TOLERANCE}% for {path.name}")
    print("All ONNX models match Python.")


if __name__ == "__main__":
    main()
