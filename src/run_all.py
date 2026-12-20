"""Run the whole pipeline, from download to the files the web app reads.

    python -m src.run_all

Each step is the same module you can also run on its own. Takes about 10 minutes
(most of it is the model search in train_ml).
"""
import subprocess
import sys
import time

STEPS = [
    "src.ingest.download",              # raw CSVs from Kaggle -> data/raw/
    "src.ingest.data_dictionary",       # docs/data_dictionary.md
    "src.ingest.build_listings",        # combine months + deduplicate -> data/interim/
    "src.clean.clean",                  # remove impossible rows, fill missing values
    "src.clean.quality_report",         # docs/data_quality.md
    "src.features.build_features",      # data/processed/features.parquet
    "src.models.train_baseline",        # hedonic regression
    "src.models.train_ml",              # Random Forest + LightGBM (Optuna)
    "src.models.train_quantile",        # q10 / q50 / q90 + calibration
    "src.models.evaluate",              # docs/model_results.md
    "src.models.explain",               # SHAP -> docs/explainability.md
    "src.portfolio.build_mortgage_book",
    "src.portfolio.stress_test",        # docs/stress_test.md
    "src.monitoring.drift",             # docs/monitoring.md
    "src.models.export_onnx",           # app/public/models/*.onnx
    "src.export.app_data",              # app/public/data/*.json
]


def main() -> None:
    for number, module in enumerate(STEPS, start=1):
        print(f"\n=== [{number}/{len(STEPS)}] python -m {module} ===", flush=True)
        started = time.time()
        subprocess.run([sys.executable, "-m", module], check=True)     # stops at the first error
        print(f"    done in {time.time() - started:.0f} s", flush=True)
    print("\nPipeline finished.")


if __name__ == "__main__":
    main()
