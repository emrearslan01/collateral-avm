# PLAN.md — Kestrel Bank: Mortgage Collateral AVM (Automated Valuation Model)

> **Instructions for Claude Code**
> - Work **one step at a time**, in the order below. Start a step only after the previous step's *Done when* criteria pass.
> - Use Plan Mode: show the plan for each step, wait for approval, then implement.
> - After each step: run the checks, commit (`feat(step-N): ...`), and append that step's notes to `docs/LEARNING.md` (format at the end of this file).
> - The owner (Yunus) must be able to explain every line in an interview. Prefer clear, well-commented code over clever code. No unnecessary abstractions.
> - Everything must run on **Windows 11** (PowerShell) and in GitHub Actions (Linux).
> - Never invent column names: after downloading the data, inspect the real files and adapt this plan to what is actually there. Report any differences before continuing.

---

## 1. Business problem

Kestrel Bank (fictional, same bank as the `bank-recon-dwh` project) holds a mortgage book secured on Polish apartments. KNF Recommendation J requires banks to monitor local property markets and the risk of each property used as collateral; values may be assessed with statistical methods instead of a full valuation report.

**Business question:**
> *What is each collateral apartment worth today, how confident are we, and what happens to the bank's loan-to-value (LTV) risk if prices fall?*

**Deliverables that answer it:**
1. A cleaned, enriched, deduplicated dataset of real Polish apartment listings.
2. An AVM: baseline hedonic regression vs. ML models, with prediction intervals and explanations.
3. A collateral revaluation + stress test of a mortgage book (LTV distribution under price-drop scenarios).
4. Model monitoring (drift and performance over time).
5. A React web app: "Value an apartment" + market map + portfolio stress test, running in the browser with no server.

**Headline metrics for README/CV:** MAPE, median APE, **PPE10** (% of predictions within ±10% of price, the standard AVM accuracy metric), interval coverage, and the stress-test result (e.g. "a 15% price drop pushes X% of loans above 80% LTV").

---

## 2. Data

**Main source (real):** Kaggle dataset *"Apartment Prices in Poland"* (krzysztofjamroz) — monthly snapshots of sale and rent offers in the 15 largest Polish cities.
- Files like `apartments_pl_YYYY_MM.csv` (sale) and `apartments_rent_pl_YYYY_MM.csv` (rent).
- Downloaded with the Kaggle API (`kaggle datasets download ...`) by `src/ingest/download.py`. Raw files are **not** committed; `data/raw/` is gitignored.
- Expected kinds of columns (verify!): id, city, type, squareMeters, rooms, floor, floorCount, buildYear, latitude, longitude, distances to centre and points of interest, ownership, buildingMaterial, condition, amenity flags (parking, balcony, elevator, security, storage), price.

**Important limitation (must be documented in README):** these are **asking prices**, not transaction prices. Handle it explicitly: model asking price, then apply a configurable negotiation discount scenario (default 0%, sensitivity 3–8%) in the collateral valuation. Mention official transaction price registers as future work.

**Rent data use:** gross rental yield per area (rent × 12 / price) as an extra market feature and a dashboard layer.

---

## 3. Tech stack

| Area | Choice |
|---|---|
| Language | Python 3.12 |
| Storage & SQL | DuckDB + Parquet (SQL transformation files in `sql/`) |
| Wrangling | pandas (+ DuckDB SQL for joins/aggregations) |
| Geo features | `h3` (hexagonal grid cells), haversine distances |
| Models | scikit-learn (linear/hedonic, Random Forest), LightGBM (point + quantile models) |
| Tuning | Optuna |
| Explainability | SHAP |
| Experiment tracking | MLflow (local `mlruns/`) |
| Model export | ONNX (`onnxmltools`) for in-browser inference |
| EDA | Jupyter notebooks (plotly / matplotlib) |
| Web app | React 18 + Vite (JavaScript), `onnxruntime-web`, `h3-js`, `recharts`, `react-leaflet` (OpenStreetMap tiles), HashRouter for GitHub Pages |
| Tests | pytest |
| CI/CD | GitHub Actions: tests on push; build and deploy app to GitHub Pages |

Random seed `42` everywhere.

---

## 4. Repository structure

```
collateral-avm/
├── PLAN.md
├── README.md
├── requirements.txt
├── config/settings.yaml          # cities, cleaning thresholds, split dates, scenarios
├── data/
│   ├── raw/                      # Kaggle CSVs (gitignored)
│   ├── interim/                  # combined + cleaned Parquet (gitignored)
│   ├── processed/                # model-ready features (gitignored)
│   └── sample/                   # small committed sample for demos/tests
├── sql/
│   ├── 10_combine_snapshots.sql
│   ├── 20_dedup_listings.sql
│   ├── 30_market_aggregates.sql
│   └── 40_monitoring.sql
├── src/
│   ├── ingest/download.py
│   ├── clean/quality_report.py   # data quality report before/after cleaning
│   ├── clean/clean.py            # outliers, missing values, type fixes
│   ├── features/build_features.py
│   ├── models/train_baseline.py
│   ├── models/train_ml.py
│   ├── models/train_quantile.py
│   ├── models/evaluate.py
│   ├── models/explain.py
│   ├── models/export_onnx.py
│   ├── portfolio/build_mortgage_book.py
│   ├── portfolio/stress_test.py
│   ├── monitoring/drift.py
│   └── export/app_data.py        # JSON/Parquet for the web app
├── notebooks/
│   ├── 01_eda.ipynb
│   ├── 02_model_comparison.ipynb
│   └── 03_stress_test.ipynb
├── tests/
├── app/                          # React + Vite
├── docs/
│   ├── architecture.md           # Mermaid diagrams
│   ├── model_card.md             # what the model does, data, metrics, limits
│   ├── LEARNING.md
│   └── img/
└── .github/workflows/
```

---

## 5. Pipeline

### 5.1 Data manipulation (the heaviest part)
1. **Combine snapshots** (`10_`): all monthly sale files into one table with `snapshot_month`.
2. **Deduplicate** (`20_`): the same offer appears in many months. Build one row per listing (by id; if ids are unreliable, by a fingerprint of city + rounded lat/lon + area + floor + rooms). Keep first-seen month, last-seen month, first and last price, number of months listed, price change %. **This prevents data leakage** (the same flat in train and test).
3. **Data quality report** (`quality_report.py`): missing % per column, impossible values, duplicate rate — before and after cleaning, saved as `docs/data_quality.md`.
4. **Cleaning** (`clean.py`):
   - Remove impossible values (price/m² outside city-specific 1st–99th percentile bands, area < 12 m² or > 300 m², floor > floorCount, buildYear outside 1850–current year).
   - Missing values: model-based or group-median imputation (by city + building type + decade), plus `was_missing_*` flags. No silent dropping — log every removed row with a reason.
   - Standardise categories.

### 5.2 Feature engineering
- Size: area, rooms, area per room.
- Building: age, decade bucket, floor ratio (floor / floorCount), top floor and ground floor flags, material, condition, amenities.
- Location: latitude/longitude, distance to city centre and POIs, **H3 cell** (resolution ~8) and parent cell (~7), **out-of-fold target encoding** of median price/m² per H3 cell and per city (no leakage), POI density.
- Market: city-level rental yield, months on market.
- Time: snapshot month (for trend), city price index per month (`30_market_aggregates.sql`).

### 5.3 Validation design
- **Time-based split:** train on older months, validate on the next, test on the latest months (realistic: the bank values today with yesterday's data).
- Additional **spatial check**: grouped CV by H3 parent cell to see how the model performs in areas it hasn't seen.
- Target: `log(price)`; also report errors on price.

### 5.4 Models
1. **Baseline – hedonic regression:** linear regression on log(price) with interpretable features (the classic valuation approach). Coefficients reported ("a balcony adds ~x%").
2. **Random Forest.**
3. **LightGBM** tuned with Optuna (time-split validation).
4. **Quantile LightGBM** at 10%, 50%, 90% → prediction interval; calibrate so that ~80% of test prices fall inside.
All runs logged to MLflow (params, metrics, artifacts).

### 5.5 Evaluation (`evaluate.py`)
Per model, overall and per city: MAE, MAPE, median APE, PPE10, PPE20, interval coverage and average interval width. Error analysis: where the model fails (old buildings, luxury segment, small cities). Results to `docs/model_results.md` and charts to `docs/img/`.

### 5.6 Explainability (`explain.py`)
SHAP: global feature importance, dependence plots (e.g. distance to centre), and per-prediction explanations exported for the app.

### 5.7 Mortgage book & stress test (`portfolio/`)
- Build a **mortgage book**: sample ~5,000 real listings (from earlier months) as collateral; attach synthetic loans (origination date = first-seen month, origination LTV 50–90%, amortisation over time). Document clearly that the loans are synthetic and the properties are real.
- **Revaluation:** current value from the AVM (median + interval) → current LTV per loan.
- **Stress test:** price shocks of −5%, −10%, −15%, −20%, −30% (configurable), applied overall and per city. Output: LTV bucket distribution (<60, 60–80, 80–100, >100%), number and exposure of loans above 80% and 100% LTV, and expected shortfall in PLN.
- Negotiation-discount sensitivity (asking vs transaction price).

### 5.8 Monitoring (`monitoring/drift.py`, `40_monitoring.sql`)
- **PSI** (Population Stability Index) per key feature, month vs training period.
- Model error by month on newer data (performance decay).
- A simple rule: "retrain recommended" if PSI > 0.25 on a key feature or PPE10 drops by > 5 points.

### 5.9 Export
- ONNX models (median, q10, q90) + feature lookup tables (H3 target encodings, city stats) as JSON for the app.
- Aggregated map data (price/m² per H3 cell per city), stress test results, monitoring results, model metrics.

---

## 6. React app (`app/`)

No backend. Models run in the browser with `onnxruntime-web`; features are rebuilt in JS using the exported lookup tables (`h3-js` for cells). A JS unit test must confirm the browser prediction matches Python for 20 sample flats (±0.5%).

**Screens**
1. **Value an apartment** — pick a point on the map (or city + address area), enter area, rooms, floor, year, amenities → estimated price, 80% interval, price/m², and a SHAP bar chart "what drives this value".
2. **Market map** — H3 hexagon heatmap of price/m² per city, rental yield layer, model error layer (where the model is weaker).
3. **Model performance** — model comparison table (baseline vs RF vs LightGBM), PPE10 by city, predicted vs actual scatter.
4. **Portfolio stress test** — slider for price shock (0 to −30%) and negotiation discount → LTV distribution, loans above 80%/100% LTV, shortfall in PLN, per-city breakdown.
5. **Monitoring** — PSI per feature and error by month, with "retrain recommended" status.
6. **About** — business problem, data, limitations, architecture diagram, links.

**Design:** clean, professional banking style, one accent colour, responsive, PLN formatting with thousands separators, loading state while models load.

---

## 7. Steps and "Done when" criteria

| # | Step | Done when |
|---|---|---|
| 1 | Repo skeleton, requirements, settings, `download.py` | Raw Kaggle files downloaded; actual columns documented in `docs/data_dictionary.md` |
| 2 | Combine snapshots + dedup (SQL in DuckDB) | One row per listing; dedup rate reported; tests for no duplicate ids |
| 3 | Data quality report + cleaning | `docs/data_quality.md` before/after; every removed row logged with reason |
| 4 | EDA notebook | Key distributions, price/m² by city, maps, correlations, written observations |
| 5 | Feature engineering | Feature table built; target encoding is out-of-fold (test proves no leakage) |
| 6 | Validation design + baseline hedonic model | Time split in place; baseline metrics logged to MLflow |
| 7 | Random Forest + LightGBM with Optuna | Metrics logged; LightGBM beats baseline on PPE10 |
| 8 | Quantile models | 80% interval coverage between 75% and 85% on test |
| 9 | Evaluation + error analysis | `docs/model_results.md` + charts |
| 10 | SHAP explainability | Global + local explanations saved |
| 11 | Mortgage book + stress test | Stress table per scenario; notebook 03 with charts |
| 12 | Monitoring (PSI, error by month) | Monitoring outputs + retrain rule |
| 13 | ONNX export + app data export | Python vs ONNX predictions match (±0.5%) |
| 14 | React app | All 6 screens work locally; JS vs Python prediction test passes |
| 15 | GitHub Actions + Pages | Tests green; app deployed |
| 16 | Docs | README, model_card.md, architecture.md complete |

---

## 8. README requirements

Top: one-line pitch, live demo link, GIF of "Value an apartment", 3 headline numbers (PPE10, interval coverage, stress-test result).
Then: Business problem (incl. KNF Recommendation J context) → Data & limitations (asking vs transaction prices) → Architecture diagram → Data cleaning & dedup → Features → Validation design (why time split, how leakage was prevented) → Model comparison → Explainability → Stress test → Monitoring → How to run (≤ 6 commands) → Project structure → What I would do next.

---

## 9. `docs/LEARNING.md` format (append after every step)

```
## Step N — <title>

### English
What we built, why this design, which alternatives were rejected and why.
Key code explained (short snippets).

### Türkçe
Aynı içeriğin Türkçe açıklaması (teknik terimler İngilizce kalsın).

### Glossary (EN → TR)
| Term | Türkçe |

### Interview questions
- Q: ...
  A: ...

```
