# Model card: Kestrel Bank collateral AVM

*A portfolio project. Kestrel Bank is fictional; the model is not used by any bank.*

## What it does

Estimates the **asking price** of an apartment in 15 Polish cities, with an 80% range:

- `q50` the valuation (median), `q10` a cautious value, `q90` an optimistic value.
- Output is in PLN, for the price level of a given month.

**Intended use:** monthly revaluation of the flats behind a mortgage book, to monitor loan-to-value
and to run price-shock scenarios; a quick first estimate for one flat.

**Not intended for:** a formal valuation for granting a loan, a sale or a court; houses, land or
commercial property; cities outside the 15; any decision about a person.

## Data

| | |
|---|---|
| Source | Kaggle, *Apartment Prices in Poland* (Krzysztof Jamroz), Apache 2.0 |
| Period | Monthly snapshots, August 2023 – June 2024 |
| Raw size | 195,568 sale rows; 70,847 rent rows |
| After deduplication | 92,967 listings (one per offer id) |
| After cleaning | 91,109 listings (1,858 removed: price per m² outside the city's 1–99% band, shares of a flat, impossible floor) |
| Train / validation / test | 54,704 (≤ 2024-03) / 6,309 (2024-04) / 25,099 (2024-05, 2024-06) |
| Excluded | 4,997 later listings whose fingerprint (city, coordinates, area, rooms, floor) already appeared earlier |

**Target:** `log(price) − log(area × city median price per m² in the previous month)`.
**Inputs (37 before one-hot, 59 after):** area, rooms, floor, floors in building, building age, coordinates,
distance to the centre and to seven kinds of amenities, number of points of interest, five amenities
flags, building type, material, condition, ownership, city, city rental yield, and the smoothed
average target of the H3 hexagon (resolution 8), its parent (resolution 7) and the city.
"Months on the market" is **not** an input: it is unknown at the moment a flat is valued.

## Model

Three LightGBM models with the quantile loss (10%, 50%, 90%), hyper-parameters from a 40-trial
Optuna search on the validation month (limited to 63 leaves and 1,500 trees to keep the browser
download small). The range is calibrated with conformalized quantile regression on the validation
month: both ends move by 0.0202 on the log scale (about 2% of the price). Seed 42.

## Performance on the test months (25,099 listings, never seen in training)

| Model | MAPE | Median APE | PPE10 | PPE20 | Bias |
|---|---|---|---|---|---|
| Naive: area × city price level | 16.3% | 13.9% | 37.3% | 66.5% | +0.8% |
| Hedonic regression (baseline) | 11.2% | 9.1% | 53.9% | 85.1% | +1.4% |
| Random Forest | 9.8% | 7.8% | 60.8% | 89.4% | +0.5% |
| LightGBM (mean) | 9.4% | 7.6% | 62.0% | 90.6% | −0.6% |
| **LightGBM median, q50 (this model)** | **9.5%** | **7.6%** | **61.7%** | **90.4%** | **−0.9%** |

- 80% range: **80.0%** of test prices fall inside (72.8% before calibration); average width 31.7% of the value.
- PPE10 = share of valuations within ±10% of the asking price.
- Leave-one-district-out check (LightGBM): PPE10 51.3%. In a district with no listings at all the model is clearly weaker.

**Where it is weaker** (details in [model_results.md](model_results.md)):

| Group | PPE10 | Note |
|---|---|---|
| Top 5% most expensive flats | 42.0% | valued 9.7% too low on average |
| Katowice | 51.6% | weakest large city; range coverage 75.7% |
| Cheapest 20% | 60.1% | valued 2.7% too high on average |

## Limits and risks

1. **Asking prices, not sale prices.** The model learns what sellers ask. Sale prices are typically a
   few percent lower; the stress test has a negotiation-discount parameter (default 0%, sensitivity 3–8%).
2. **Eleven months, one market phase.** All data comes from a rising market. Behaviour in a falling
   market is untested.
3. **Slowly falls behind the market.** Bias moved from +0.1% (April) to −1.0% (June 2024).
   Mitigation: the city price level is updated monthly; monitoring recommends a retrain when PPE10 falls by 5 points.
4. **Unseen quality.** No photos, no description, no renovation detail. Luxury flats are undervalued.
5. **Listing selection.** Flats that sell fast appear in fewer snapshots; flats that stay are over-represented in the latest month.
6. **Source gaps.** The February 2024 file has no listings from Łódź (found by the PSI check).
7. **Location privacy and fairness.** The inputs describe the flat and its surroundings only, no personal
   data. Location features can still act as a stand-in for the wealth of an area; the model must
   not be used to decide who gets a loan.

## Monitoring

`python -m src.monitoring.drift` computes PSI for ten inputs and the error per month.
Rule: retrain if PSI > 0.25 for a monitored input or PPE10 falls by more than 5 points.
Current status: no retrain needed ([monitoring.md](monitoring.md)).

## Reproduce

`python -m src.run_all` rebuilds every number in this card from the public data (about 10 minutes).
Runs are logged to MLflow (`sqlite:///mlflow.db`).
