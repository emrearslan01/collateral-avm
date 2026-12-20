# collateral-avm

**Kestrel Bank — Mortgage Collateral AVM.** An automated valuation model for Polish apartments
used as mortgage collateral: what is each flat worth today, how confident are we, and what
happens to the bank's loan-to-value risk if prices fall?

> Work in progress. The full plan is in [PLAN.md](PLAN.md); this README is completed in the last step.

## Status

| Step | What | State |
|---|---|---|
| 1 | Repo skeleton, settings, data download, data dictionary | done |
| 2 | Combine monthly snapshots, one row per listing ([dedup report](docs/dedup_report.md)) | done |
| 3 | Cleaning with logged removals and missing-value flags ([data quality report](docs/data_quality.md)) | done |
| 4 | EDA notebook with written observations ([notebooks/01_eda.ipynb](notebooks/01_eda.ipynb)) | done |
| 5 | Feature table: H3 cells, out-of-fold target encoding, city price level, time split | done |
| 6 | Time-split validation + hedonic baseline: test PPE10 53.9% ([coefficients](docs/baseline_coefficients.md)) | done |
| 7 | Random Forest + LightGBM (Optuna): test PPE10 62.0% vs 53.9% baseline | done |
| 8 | Quantile LightGBM, calibrated 80% interval: test coverage 80.0% | done |
| 9 | Evaluation and error analysis ([model results](docs/model_results.md), [notebook](notebooks/02_model_comparison.ipynb)) | done |
| 10 | SHAP explanations, global and per flat ([explainability](docs/explainability.md)) | done |
| 11 | Mortgage book (real flats, synthetic loans) + stress test ([report](docs/stress_test.md), [notebook](notebooks/03_stress_test.ipynb)) | done |
| 12 | Monitoring: PSI drift + monthly error + retrain rule ([report](docs/monitoring.md)) | done |
| 13 | ONNX export (matches Python within 0.0001%) + JSON data for the web app | done |
| 14 | Web app (React + Vite, 6 screens); the model runs in the browser and matches Python for 20 test flats | done |
| 15 | GitHub Actions: tests (Python + JavaScript) and deployment to GitHub Pages | done |
| 16 | Final README, model card, architecture | to do |

## Data

Kaggle dataset [Apartment Prices in Poland](https://www.kaggle.com/datasets/krzysztofjamroz/apartment-prices-in-poland)
(Apache 2.0): monthly snapshots of sale and rent offers in 15 Polish cities, 2023-08 to 2024-06.
The real columns are documented in [docs/data_dictionary.md](docs/data_dictionary.md).

**Limitation:** these are asking prices, not transaction prices.

## How to run (so far)

Python 3.12. The commands are the same in PowerShell and bash, except for activating the venv.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python -m src.ingest.download       # downloads the raw CSVs into data/raw/ (no API key needed)
python -m src.ingest.data_dictionary
python -m src.ingest.build_listings # combine + deduplicate -> data/interim/*.parquet
python -m src.clean.clean           # remove impossible rows, fill missing values
python -m src.clean.quality_report  # docs/data_quality.md
python -m src.features.build_features # data/processed/features.parquet
python -m src.models.train_baseline  # hedonic regression, logged to MLflow
python -m src.models.train_ml        # Random Forest + LightGBM with Optuna (about 5 minutes)
python -m src.models.train_quantile  # q10 / q50 / q90 models and interval calibration
python -m src.models.evaluate        # docs/model_results.md + charts
python -m src.models.explain         # SHAP: docs/explainability.md + charts
python -m src.portfolio.build_mortgage_book  # 5,000 synthetic loans on real flats
python -m src.portfolio.stress_test  # docs/stress_test.md
python -m src.monitoring.drift       # PSI + monthly error: docs/monitoring.md
python -m src.models.export_onnx     # q10/q50/q90 -> app/public/models/*.onnx
python -m src.export.app_data        # JSON lookup tables -> app/public/data/
pytest -q

cd app                               # the web app (needs Node 22)
npm install
npm test                             # browser model = Python model
npm run dev                          # http://localhost:5173
```

Learning notes for each step (English + Turkish) are in [docs/LEARNING.md](docs/LEARNING.md).
