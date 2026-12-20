"""Build a mortgage book: REAL apartments as collateral, SYNTHETIC loans on top.

Run from the project root (after train_quantile.py):
    python -m src.portfolio.build_mortgage_book

Real:      the apartments, their locations, attributes and asking prices (Kaggle listings).
Synthetic: everything about the loans - Kestrel Bank does not exist. Loan-to-value at
           origination, interest rate and term are drawn from simple, documented assumptions.

Which apartments? Listings first seen in 2023-08..2024-03 that were still on the market
after March 2024. They are "from earlier months", and the model has never trained on them
(their valuation month is in the validation/test period), so the revaluation is out-of-sample.
"""
import joblib
import numpy as np
import pandas as pd

from src.config import get_path, load_settings
from src.models.common import model_matrix, models_dir
from src.models.train_quantile import predict_quantiles


def months_between(start_month: pd.Series, end_month: str) -> pd.Series:
    """Whole months from 'YYYY-MM' to 'YYYY-MM'."""
    start = pd.to_datetime(start_month, format="%Y-%m")
    end = pd.to_datetime(end_month, format="%Y-%m")
    return (end.year - start.dt.year) * 12 + (end.month - start.dt.month)


def outstanding_balance(loan_amount, annual_rate: float, term_months, months_paid):
    """Balance of an annuity loan (equal monthly instalments) after `months_paid` payments.

        balance = loan * ((1 + r)^n - (1 + r)^k) / ((1 + r)^n - 1)
    r = monthly rate, n = term in months, k = payments made.
    """
    r = annual_rate / 12
    growth_n = (1 + r) ** np.asarray(term_months, dtype=float)
    growth_k = (1 + r) ** np.asarray(months_paid, dtype=float)
    return np.asarray(loan_amount, dtype=float) * (growth_n - growth_k) / (growth_n - 1)


def revalue(rows: pd.DataFrame, month: str, market: pd.DataFrame) -> pd.DataFrame:
    """AVM value of each flat as of `month`: q10, median and q90 in PLN.

    The flat's own features stay the same; only the market inputs move to `month`
    (last month's city price level and rental yield).
    """
    market_now = market[market["snapshot_month"] == month].set_index("city")
    rows = rows.copy()
    rows["price_level_prev"] = rows["city"].map(market_now["price_level_prev"])
    rows["gross_yield_prev"] = rows["city"].map(market_now["gross_yield_prev"])
    rows["baseline_price"] = rows["area_m2"] * rows["price_level_prev"]
    rows["building_age"] = (int(month[:4]) - rows["build_year"]).clip(lower=0)

    bundle = joblib.load(models_dir() / "quantile.joblib")
    quantiles = predict_quantiles(bundle["models"], model_matrix(rows))
    baseline = rows["baseline_price"].to_numpy()
    return pd.DataFrame({
        "avm_q10": np.exp(quantiles[:, 0] - bundle["delta"]) * baseline,
        "avm_value": np.exp(quantiles[:, 1]) * baseline,
        "avm_q90": np.exp(quantiles[:, 2] + bundle["delta"]) * baseline,
    }, index=rows.index)


def build_mortgage_book(features: pd.DataFrame, market: pd.DataFrame, settings: dict) -> pd.DataFrame:
    book_settings = settings["mortgage_book"]
    rng = np.random.default_rng(settings["seed"])
    reporting_month = book_settings["reporting_month"]

    # 1. Collateral pool and sample
    pool = features[(features["first_seen_month"] <= settings["split"]["train_end"])
                    & features["split"].isin(["valid", "test"])]
    size = min(settings["stress_test"]["mortgage_book_size"], len(pool))
    collateral = pool.sample(size, random_state=settings["seed"]).reset_index(drop=True)

    # 2. Synthetic loans
    ltv = book_settings["origination_ltv"]
    book = pd.DataFrame({
        "loan_id": [f"KB-{i:05d}" for i in range(1, size + 1)],
        "listing_id": collateral["id"],
        "city": collateral["city"],
        "area_m2": collateral["area_m2"],
        "origination_month": collateral["first_seen_month"],
        # value at origination = the asking price when the flat was first listed
        "origination_value": collateral["first_price"].astype(float),
        "origination_ltv": rng.triangular(ltv["min"], ltv["mode"], ltv["max"], size),
        "term_months": rng.choice(book_settings["terms_years"], size) * 12,
        "annual_interest_rate": book_settings["annual_interest_rate"],
    })
    book["loan_amount"] = (book["origination_value"] * book["origination_ltv"]).round(-2)
    book["months_on_book"] = months_between(book["origination_month"], reporting_month)
    book["outstanding_balance"] = outstanding_balance(
        book["loan_amount"], book_settings["annual_interest_rate"],
        book["term_months"], book["months_on_book"]).round(2)

    # 3. Revaluation with the AVM as of the reporting month
    book = book.join(revalue(collateral, reporting_month, market).round(0))
    book["current_ltv"] = book["outstanding_balance"] / book["avm_value"]
    return book


def main() -> None:
    settings = load_settings()
    processed = get_path("processed")
    features = pd.read_parquet(processed / "features.parquet")
    market = pd.read_parquet(processed / "market_monthly.parquet")

    book = build_mortgage_book(features, market, settings)
    book.to_parquet(processed / "mortgage_book.parquet", index=False)

    print(f"Mortgage book: {len(book):,} loans, reporting month {settings['mortgage_book']['reporting_month']}")
    print(f"  total exposure:        {book['outstanding_balance'].sum() / 1e9:.2f} bn PLN")
    print(f"  total collateral (AVM): {book['avm_value'].sum() / 1e9:.2f} bn PLN")
    print(f"  origination LTV: mean {book['origination_ltv'].mean():.1%}")
    print(f"  current LTV:     mean {book['current_ltv'].mean():.1%}, "
          f"share above 80%: {(book['current_ltv'] > 0.8).mean():.1%}")
    print(f"  value change since origination (AVM vs origination value): "
          f"median {100 * (book['avm_value'] / book['origination_value'] - 1).median():+.1f}%")


if __name__ == "__main__":
    main()
