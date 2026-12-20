# Architecture

Two halves: a **Python pipeline** that runs on a laptop and produces files, and a **static web app**
that reads those files. There is no server and no database in production.

## Data flow

```mermaid
flowchart TD
    K[Kaggle: 11 monthly sale CSVs<br/>+ 8 rent CSVs] -->|src.ingest.download| RAW[data/raw]
    RAW -->|sql/10 combine| SNAP[sale_snapshots<br/>195,568 rows]
    SNAP -->|sql/20 dedup| LIST[listings<br/>92,967 rows, one per id]
    LIST -->|src.clean.clean| CLEAN[listings_clean<br/>91,109 rows]
    SNAP -->|sql/30 aggregates| MKT[market_monthly<br/>city x month price level, yield]
    CLEAN --> FEAT[src.features.build_features<br/>H3 cells, target encoding,<br/>relative target, time split]
    MKT --> FEAT
    FEAT --> BASE[Hedonic baseline]
    FEAT --> ML[Random Forest, LightGBM + Optuna]
    ML --> Q[Quantile LightGBM<br/>q10 / q50 / q90 + calibration]
    BASE --> EVAL[evaluate.py<br/>docs/model_results.md]
    ML --> EVAL
    Q --> EVAL
    Q --> SHAP[explain.py<br/>SHAP]
    Q --> BOOK[Mortgage book<br/>5,000 synthetic loans]
    BOOK --> STRESS[stress_test.py]
    Q --> DRIFT[monitoring/drift.py<br/>PSI + error by month]
    Q -->|export_onnx.py| ONNX[app/public/models/*.onnx]
    FEAT -->|app_data.py| JSON[app/public/data/*.json]
    EVAL --> JSON
    SHAP --> JSON
    STRESS --> JSON
    DRIFT --> JSON
```

## What happens when someone values a flat in the browser

```mermaid
sequenceDiagram
    participant U as User
    participant A as React app
    participant F as features.js
    participant O as onnxruntime-web (WebAssembly)
    A->>A: fetch valuation.json and q10/q50/q90.onnx (once)
    U->>A: city, point on the map, area, rooms, ...
    A->>F: raw inputs
    F->>F: lat/lon to H3 cell (h3-js)
    F->>F: target encoding: cell, else district, else city
    F->>F: derived features + one-hot, fixed column order
    F->>O: 59 numbers per flat (the flat + 5 what-if variants)
    O-->>A: three log-ratios per flat
    A->>A: price = exp(output ± delta) × area × city price level
    A-->>U: value, 80% range, LTV, what-if bars
```

Nothing the user types leaves the browser.

## Build and deployment

```mermaid
flowchart LR
    P[git push] --> T1[tests.yml: pytest]
    P --> T2[tests.yml: vitest + vite build]
    P -->|main only| D1[deploy.yml: test + build]
    D1 --> D2[upload app/dist]
    D2 --> D3[GitHub Pages]
```

- CI never trains a model: it has no data. It tests the code on small fake tables and ships the
  ONNX and JSON files that are committed in `app/public/`.
- The JavaScript test `app/src/lib/model.test.js` is the bridge between the two halves: 20 test
  flats must get the same value in the browser code as in Python (±0.5%).

## Main design decisions

| Decision | Why | Cost |
|---|---|---|
| DuckDB SQL for combining, dedup and aggregates | Set logic is clearer in SQL; no database server to install | Two languages in one project |
| One row per listing `id`; `property_key` fingerprint kept as a column | Monthly snapshots repeat the same offer (52.5% duplicates); the fingerprint keeps near-identical listings on one side of the split | Cannot tell a relisting from an identical flat next door |
| Relative target: log(price) − log(area × city price level last month) | Prices rose 9–26% in 11 months; a model of the raw price would be out of date at once | Needs a monthly price level per city |
| Time split (train ≤ 2024-03, valid 2024-04, test 2024-05/06) | A valuation model is always used on the future | Fewer training rows than a random split |
| Out-of-fold target encoding on H3 cells | Location is the strongest signal; out-of-fold stops a flat's own price leaking into its feature | More code, slower |
| Quantile models + conformal calibration | A bank needs a cautious value, not only a best guess | Three models instead of one |
| ONNX in the browser, no backend | Free hosting, nothing to keep running | No exact SHAP in the app; 6 MB download |
