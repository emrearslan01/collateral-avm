# Kestrel Bank: Mortgage Collateral AVM

**What is the flat behind each mortgage worth today, and how sure are we?**
An automated valuation model (AVM) for apartments in 15 Polish cities, from raw listing data to a
web app that values a flat in the browser and stress-tests a mortgage book.

**Live demo:** https://emrearslan01.github.io/collateral-avm/ · [Model card](docs/model_card.md) · [Architecture](docs/architecture.md) · [Learning notes (EN + TR)](docs/LEARNING.md)

![Value an apartment](docs/img/app_valuation.gif)

| 61.7% | 80.0% | 30% → 66% |
|:---:|:---:|:---:|
| of valuations within ±10% of the asking price (PPE10) on 25,099 flats from months the model never saw. Naive rule: 37.3%, hedonic regression: 53.9% | of prices fall inside the model's 80% range (target: 80%) | of loans above 80% loan-to-value when prices fall 15%, in a book of 5,000 loans |

*Kestrel Bank is fictional. This is a portfolio project. The flats are real public listings; the loans are synthetic.*

[![tests](https://github.com/emrearslan01/collateral-avm/actions/workflows/tests.yml/badge.svg)](https://github.com/emrearslan01/collateral-avm/actions/workflows/tests.yml)

---

## 1. Business problem

A mortgage is secured by a flat. If the borrower stops paying, the bank sells the flat, so the
flat's value decides how much the bank can lose. The key ratio is **loan-to-value (LTV)** =
loan balance ÷ flat value.

Values change every month, and a bank cannot send a valuer to tens of thousands of flats. European
rules (CRR, Article 208) expect banks to monitor residential collateral values regularly and allow
statistical methods for it. In Poland, the financial supervisor KNF adds two recommendations:
**Recommendation J** on how banks collect and use property-market data, and **Recommendation S** on
managing mortgage-secured exposures. An AVM is the tool that makes this monitoring possible:
it revalues the whole book each month, flags loans whose LTV has risen, and answers
"what if prices fall by 15%?".

This project builds that tool end to end, on public data.

## 2. Data and its limits

[Apartment Prices in Poland](https://www.kaggle.com/datasets/krzysztofjamroz/apartment-prices-in-poland)
(Kaggle, Apache 2.0): monthly snapshots of sale and rent offers in 15 cities, August 2023 to June 2024.
195,568 sale rows and 70,847 rent rows. Real column names and missing-value shares:
[docs/data_dictionary.md](docs/data_dictionary.md). A 1,000-row sample is in [data/sample/](data/sample/).

**The main limitation: these are asking prices, not transaction prices.** A flat usually sells for
a few percent less than advertised. The project handles this openly:

- the model is described everywhere as a model of asking prices;
- the collateral valuation has a **negotiation discount** parameter (default 0%, sensitivity 3%, 5%, 8%);
- with official transaction registers (for example the RCiWN price registers or the NBP transaction
  database) the same pipeline could be retrained on sale prices. That is future work.

Other limits: only 11 months, all in a rising market; no photos or descriptions; the February 2024
file has no listings from Łódź.

## 3. Architecture

```mermaid
flowchart LR
    A[Kaggle CSVs] --> B[DuckDB SQL<br/>combine + dedup]
    B --> C[Clean]
    C --> D[Features<br/>H3 + target encoding]
    D --> E[Baseline, RF,<br/>LightGBM]
    E --> F[Quantile models<br/>q10 / q50 / q90]
    F --> G[SHAP, stress test,<br/>monitoring]
    F --> H[ONNX + JSON]
    G --> H
    H --> I[React app<br/>GitHub Pages]
```

A Python pipeline produces files; a static site reads them. No server, no database.
Details and more diagrams: [docs/architecture.md](docs/architecture.md).

## 4. Data cleaning and deduplication

- **Deduplication (SQL).** The same offer appears in every month it stays online: 195,568 rows are
  only 92,967 offers (**52.5% duplicates**). Each offer is kept once, with its first and last price
  and the months it was listed. A fingerprint of city, coordinates, area, rooms and floor
  (`property_key`) marks offers that are probably the same flat under another id.
  → [docs/dedup_report.md](docs/dedup_report.md)
- **Cleaning.** 1,858 listings (2.0%) removed, each with a recorded reason: price per m² outside the
  city's 1st–99th percentile, shares of a flat, a floor above the building's height. Missing values
  are filled and flagged with `was_missing_*` columns. → [docs/data_quality.md](docs/data_quality.md)
- **EDA.** → [notebooks/01_eda.ipynb](notebooks/01_eda.ipynb)

## 5. Features

- **The target is relative:** `log(price) − log(area × city median price per m² last month)`.
  Prices rose 9–26% during the 11 months; a model of the raw price would be out of date immediately.
  The model learns "how much more or less than a typical flat here", and the monthly city level
  carries the market movement.
- **Location:** each flat is placed in an H3 hexagon (about 0.7 km²). The average target of the
  hexagon, of its parent hexagon and of the city are features, smoothed so that small hexagons lean
  on their parent.
- **Flat and building:** area, rooms, floor, relative floor, building age, type, material,
  condition, ownership, amenities, distances to the centre and to schools, shops and so on.
- Not used: months on the market (unknown at valuation time), and a "listings in hexagon" count that
  behaved differently in training and test.

## 6. Validation design

- **Time split.** Train: up to March 2024. Validation: April. Test: May and June. A valuation model
  is always used on the future, so it is tested on the future.
- **No flat on both sides.** 4,997 later listings whose fingerprint already appeared earlier are
  excluded from validation and test.
- **Out-of-fold target encoding.** For training rows, a hexagon's average is computed without the
  row's own fold, so a flat's price never leaks into its own feature. Folds follow the fingerprint.
- **Spatial check.** In cross-validation that leaves out whole districts, PPE10 is only 51.3%. The model depends
  on having seen the neighbourhood, and the app says so when it has not.

## 7. Model comparison

Test months, 25,099 listings ([full results](docs/model_results.md), [notebook](notebooks/02_model_comparison.ipynb)):

| Model | MAPE | Median APE | PPE10 | PPE20 |
|---|---|---|---|---|
| Naive: area × city price level | 16.3% | 13.9% | 37.3% | 66.5% |
| Hedonic regression (baseline) | 11.2% | 9.1% | 53.9% | 85.1% |
| Random Forest | 9.8% | 7.8% | 60.8% | 89.4% |
| LightGBM, tuned with Optuna | 9.4% | 7.6% | 62.0% | 90.6% |
| **LightGBM median (q50), used in the app** | **9.5%** | **7.6%** | **61.7%** | **90.4%** |

**Prediction range.** Three quantile models give a cautious (10%), median and optimistic (90%)
value. Raw coverage on the test months was 72.8%; after conformal calibration on the validation
month it is **80.0%**, with an average width of 31.7% of the value.

**Where it is weaker.** Top 5% most expensive flats: PPE10 42.0%, valued 9.7% too low. Katowice:
51.6%. All runs are logged to MLflow.

![PPE10 by city](docs/img/results_ppe10_by_city.png)

## 8. Explainability

SHAP values for 5,000 test listings: building age, the neighbourhood price level and area matter
most. Each valuation can be split into "location, size, building, floor, condition".
→ [docs/explainability.md](docs/explainability.md). The hedonic baseline has readable coefficients:
[docs/baseline_coefficients.md](docs/baseline_coefficients.md).

In the app, exact SHAP is shown for example listings. For the user's own flat the app shows a
what-if comparison with the typical flat of the city, because TreeSHAP cannot run in ONNX.

## 9. Stress test

5,000 synthetic annuity loans on real flats, revalued with the model in June 2024
([report](docs/stress_test.md), [notebook](notebooks/03_stress_test.ipynb)):

| Price shock | Loans above 80% LTV | Loans above 100% LTV | Uncovered amount |
|---|---|---|---|
| today | 30.0% | 152 | 13.3 m PLN |
| −15% | 66.1% | 936 | 71.3 m PLN |
| −30% | 92.5% | 2,989 | 303.7 m PLN |

Total exposure: 3.04 bn PLN. The app has sliders for the shock and the negotiation discount.

![Stress test screen](docs/img/app_stress.png)

## 10. Monitoring

PSI (Population Stability Index) for ten inputs each month, plus PPE10, bias and range coverage on
new months. Rule: **retrain if PSI > 0.25 or PPE10 falls by more than 5 points.** Current status:
no retrain needed; PPE10 went from 63.2% (April) to 61.4% (June), and the bias from +0.1% to −1.0%.
The check also found a real data problem: Łódź is missing from the February 2024 file.
→ [docs/monitoring.md](docs/monitoring.md)

## 11. How to run

Python 3.12 and Node 22. Same commands in Windows PowerShell and bash, except activating the venv.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1      # Windows PowerShell.  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m src.run_all           # whole pipeline: download, clean, train, export (about 10 minutes)
pytest -q                       # 60 Python tests
cd app; npm install; npm test; npm run dev     # the web app on http://localhost:5173
```

No Kaggle account is needed. Every step can also be run alone (`python -m src.clean.clean`, ...);
the order is listed in [src/run_all.py](src/run_all.py). `mlflow ui --backend-store-uri sqlite:///mlflow.db`
shows the logged runs.

## 12. Project structure

```
config/settings.yaml      every threshold, path and model setting in one place
sql/                      10 combine snapshots · 20 dedup · 30 market aggregates · 40 monitoring
src/ingest/               download, data dictionary, build listings
src/clean/                cleaning rules, data-quality report
src/features/             feature table, time split, target encoding
src/models/               baseline, RF + LightGBM, quantile models, evaluation, SHAP, ONNX export
src/portfolio/            synthetic mortgage book, stress test
src/monitoring/           PSI drift and monthly performance
src/export/               JSON files for the web app
src/run_all.py            runs everything in order
tests/                    pytest (small fake data, runs in CI without the real data)
notebooks/                01 EDA · 02 model comparison · 03 stress test
app/                      React + Vite web app; app/public/ holds the exported models and data
docs/                     generated reports, model card, architecture, LEARNING.md (EN + TR)
.github/workflows/        tests.yml (pytest + vitest) · deploy.yml (GitHub Pages)
```

## 13. What I would do next

1. **Transaction prices.** Retrain on official sale-price registers and measure the real gap to asking prices.
2. **A longer history**, including a falling market, and a proper house-price index per district instead of a city median.
3. **Regional shocks and default probabilities** in the stress test, to estimate expected loss and not only LTV.
4. **Listing text and photos** to capture renovation standard, the main thing the model cannot see.
5. **Scheduled retraining** with the monitoring rule as the trigger, and a comparison of the new model with the old one before it replaces it.

---

Data: Krzysztof Jamroz, *Apartment Prices in Poland*, Apache 2.0. Map tiles © OpenStreetMap contributors.
Built by Yunus Emre Arslan.
