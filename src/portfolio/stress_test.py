"""Stress test of the mortgage book: what happens to LTV if prices fall?

Run from the project root (after build_mortgage_book.py):
    python -m src.portfolio.stress_test

For every scenario:
    stressed value = AVM value x (1 - negotiation discount) x (1 + price shock)
    LTV            = outstanding balance / stressed value
    shortfall      = max(0, outstanding balance - stressed value)   (loan not covered by collateral)

Outputs: data/processed/stress_results.json and docs/stress_test.md
"""
import json

import numpy as np
import pandas as pd

from src.config import get_path, load_settings

BUCKET_LABELS = ["<60%", "60-80%", "80-100%", ">100%"]


def run_scenario(book: pd.DataFrame, price_shock: float, negotiation_discount: float,
                 value_column: str = "avm_value") -> dict:
    """Portfolio figures for one scenario."""
    settings = load_settings()["stress_test"]
    value = book[value_column] * (1 - negotiation_discount) * (1 + price_shock)
    balance = book["outstanding_balance"]
    ltv = balance / value
    bucket = pd.cut(ltv, [0, *settings["ltv_buckets"], np.inf], labels=BUCKET_LABELS)
    shortfall = (balance - value).clip(lower=0)

    result = {
        "price_shock": price_shock,
        "negotiation_discount": negotiation_discount,
        "loans": int(len(book)),
        "exposure_pln": float(balance.sum()),
        "mean_ltv_pct": float(100 * ltv.mean()),
        # exposure-weighted LTV = total balance / total collateral value
        "portfolio_ltv_pct": float(100 * balance.sum() / value.sum()),
        "loans_above_80": int((ltv > 0.8).sum()),
        "loans_above_80_pct": float(100 * (ltv > 0.8).mean()),
        "exposure_above_80_pln": float(balance[ltv > 0.8].sum()),
        "loans_above_100": int((ltv > 1.0).sum()),
        "loans_above_100_pct": float(100 * (ltv > 1.0).mean()),
        "exposure_above_100_pln": float(balance[ltv > 1.0].sum()),
        "shortfall_pln": float(shortfall.sum()),
    }
    for label in BUCKET_LABELS:
        result[f"bucket_{label}_pct"] = float(100 * (bucket == label).mean())
    return result


def scenario_table(book: pd.DataFrame, shocks: list, discount: float, value_column="avm_value") -> pd.DataFrame:
    return pd.DataFrame([run_scenario(book, shock, discount, value_column) for shock in shocks])


def by_city(book: pd.DataFrame, price_shock: float, discount: float) -> pd.DataFrame:
    rows = [{"city": city, **run_scenario(group, price_shock, discount)}
            for city, group in book.groupby("city")]
    return pd.DataFrame(rows).sort_values("loans", ascending=False)


def main() -> None:
    settings = load_settings()["stress_test"]
    processed = get_path("processed")
    book = pd.read_parquet(processed / "mortgage_book.parquet")
    shocks = [0.0] + settings["price_shocks"]
    discounts = [settings["negotiation_discount_default"]] + settings["negotiation_discount_sensitivity"]

    base = scenario_table(book, shocks, discounts[0])
    conservative = scenario_table(book, shocks, discounts[0], value_column="avm_q10")
    sensitivity = pd.DataFrame([run_scenario(book, shock, discount)
                                for discount in discounts for shock in shocks])
    cities_15 = by_city(book, -0.15, discounts[0])

    results = {"base": base.to_dict("records"), "conservative_q10": conservative.to_dict("records"),
               "discount_sensitivity": sensitivity.to_dict("records"),
               "by_city_shock_15": cities_15.to_dict("records")}
    (processed / "stress_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")

    # ------------------------------------------------------------------ markdown report
    def shock_label(x):
        return "no shock" if x == 0 else f"{100 * x:.0f}%"

    def main_table(table):
        lines = ["| Price shock | Portfolio LTV | <60% | 60-80% | 80-100% | >100% | Loans >80% | "
                 "Exposure >80% (m PLN) | Loans >100% | Shortfall (m PLN) |", "|" + "---|" * 10]
        for r in table.to_dict("records"):
            lines.append(
                f"| {shock_label(r['price_shock'])} | {r['portfolio_ltv_pct']:.1f}% | "
                f"{r['bucket_<60%_pct']:.1f}% | {r['bucket_60-80%_pct']:.1f}% | "
                f"{r['bucket_80-100%_pct']:.1f}% | {r['bucket_>100%_pct']:.1f}% | "
                f"{r['loans_above_80']:,} ({r['loans_above_80_pct']:.1f}%) | "
                f"{r['exposure_above_80_pln'] / 1e6:,.0f} | {r['loans_above_100']:,} | "
                f"{r['shortfall_pln'] / 1e6:,.1f} |")
        return lines

    pivot_80 = sensitivity.pivot(index="negotiation_discount", columns="price_shock",
                                 values="loans_above_80_pct")[shocks]
    pivot_short = sensitivity.pivot(index="negotiation_discount", columns="price_shock",
                                    values="shortfall_pln")[shocks] / 1e6

    def pivot_lines(pivot, fmt):
        lines = ["| Negotiation discount | " + " | ".join(shock_label(s) for s in pivot.columns) + " |",
                 "|" + "---|" * (len(pivot.columns) + 1)]
        for discount, row in pivot.iterrows():
            lines.append(f"| {100 * discount:.0f}% | " + " | ".join(fmt.format(v) for v in row) + " |")
        return lines

    r0 = base.iloc[0]
    r15 = base[base["price_shock"] == -0.15].iloc[0]
    lines = [
        "# Collateral revaluation and stress test",
        "",
        "Generated by `python -m src.portfolio.stress_test`.",
        "",
        "> **The apartments are real, the loans are synthetic.** Kestrel Bank is fictional. The collateral "
        "is a sample of real listings; loan amounts, rates and terms are drawn from the assumptions in "
        "`config/settings.yaml`.",
        "",
        "## The book",
        "",
        f"- {len(book):,} loans, total exposure {book['outstanding_balance'].sum() / 1e9:.2f} bn PLN, "
        f"collateral value (AVM median) {book['avm_value'].sum() / 1e9:.2f} bn PLN",
        f"- Origination: {book['origination_month'].min()} to {book['origination_month'].max()}, "
        f"LTV 50-90% (mean {100 * book['origination_ltv'].mean():.1f}%), annuity loans at "
        f"{100 * book['annual_interest_rate'].iloc[0]:.1f}% over 20-30 years",
        f"- Revalued with the AVM as of {load_settings()['mortgage_book']['reporting_month']}; "
        "the model never trained on these flats",
        "",
        "## Stress scenarios (AVM median value, no negotiation discount)",
        "",
        *main_table(base),
        "",
        f"**Headline:** today {r0['loans_above_80_pct']:.1f}% of loans are above 80% LTV. "
        f"A 15% price drop pushes that to **{r15['loans_above_80_pct']:.1f}%** of loans "
        f"({r15['exposure_above_80_pln'] / 1e6:,.0f} m PLN of exposure) and puts "
        f"{int(r15['loans_above_100']):,} loans above 100% LTV, with a collateral shortfall of "
        f"{r15['shortfall_pln'] / 1e6:,.1f} m PLN.",
        "",
        "Shortfall = sum over loans of (outstanding balance - stressed collateral value), where positive. "
        "It is the part of the exposure not covered by collateral, not an expected loss: a loss also "
        "needs the borrower to default.",
        "",
        "## Conservative view: lower bound of the 80% interval (q10) as the value",
        "",
        *main_table(conservative),
        "",
        "## Negotiation discount (asking price vs transaction price)",
        "",
        "The AVM is trained on asking prices. If flats sell below the asking price, collateral is worth less.",
        "",
        "Share of loans above 80% LTV:",
        "",
        *pivot_lines(pivot_80, "{:.1f}%"),
        "",
        "Collateral shortfall, m PLN:",
        "",
        *pivot_lines(pivot_short, "{:,.1f}"),
        "",
        "## By city, 15% price drop",
        "",
        "| City | Loans | Exposure (m PLN) | Portfolio LTV | Loans >80% | Loans >100% | Shortfall (m PLN) |",
        "|---|---|---|---|---|---|---|",
        *[f"| {r['city']} | {r['loans']:,} | {r['exposure_pln'] / 1e6:,.0f} | {r['portfolio_ltv_pct']:.1f}% | "
          f"{r['loans_above_80_pct']:.1f}% | {r['loans_above_100_pct']:.1f}% | {r['shortfall_pln'] / 1e6:,.2f} |"
          for r in cities_15.to_dict("records")],
        "",
    ]
    (get_path("docs") / "stress_test.md").write_text("\n".join(lines), encoding="utf-8")
    print(base[["price_shock", "portfolio_ltv_pct", "loans_above_80_pct", "loans_above_100", "shortfall_pln"]]
          .round(1).to_string(index=False))
    print("Wrote docs/stress_test.md and data/processed/stress_results.json")


if __name__ == "__main__":
    main()
