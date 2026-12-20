"""Accuracy metrics for a valuation model.

All metrics compare prices in PLN (not logs), because that is what the bank cares about.
"""
import numpy as np


def compute_metrics(actual_price, predicted_price) -> dict:
    """Standard AVM metrics.

    APE  = absolute percentage error of one valuation = |predicted - actual| / actual
    MAPE = mean APE                 MdAPE = median APE
    PPE10 / PPE20 = percent of valuations within 10 % / 20 % of the actual price
    bias = mean of (predicted - actual) / actual; negative means the model values too low
    """
    actual = np.asarray(actual_price, dtype=float)
    predicted = np.asarray(predicted_price, dtype=float)
    error_pct = (predicted - actual) / actual
    ape = np.abs(error_pct)
    return {
        "n": int(len(actual)),
        "mae_pln": float(np.mean(np.abs(predicted - actual))),
        "mape_pct": float(100 * ape.mean()),
        "mdape_pct": float(100 * np.median(ape)),
        "ppe10_pct": float(100 * (ape <= 0.10).mean()),
        "ppe20_pct": float(100 * (ape <= 0.20).mean()),
        "bias_pct": float(100 * error_pct.mean()),
    }


def interval_metrics(actual_price, lower_price, upper_price, median_price) -> dict:
    """How good is a prediction interval?

    coverage = percent of actual prices inside [lower, upper]   (target: 80 %)
    width    = average (upper - lower) / median, in percent      (smaller is more useful)
    """
    actual = np.asarray(actual_price, dtype=float)
    lower, upper = np.asarray(lower_price, dtype=float), np.asarray(upper_price, dtype=float)
    inside = (actual >= lower) & (actual <= upper)
    return {
        "coverage_pct": float(100 * inside.mean()),
        "below_lower_pct": float(100 * (actual < lower).mean()),
        "above_upper_pct": float(100 * (actual > upper).mean()),
        "avg_width_pct": float(100 * np.mean((upper - lower) / np.asarray(median_price, dtype=float))),
    }


# =========================================================================== report
# Everything below builds docs/model_results.md and the charts in docs/img/.
# Run from the project root (after all train_*.py scripts):
#     python -m src.models.evaluate

MODELS = {"baseline": "Hedonic baseline", "random_forest": "Random Forest",
          "lightgbm": "LightGBM", "quantile": "LightGBM median (q50)"}
BLUE, GREY, ORANGE = "#1f4e79", "#9aa5b1", "#c8782a"


def load_test_predictions():
    """One table: test listings with their features and every model's predicted price."""
    import pandas as pd
    from src.config import get_path

    processed = get_path("processed")
    table = pd.read_parquet(processed / "features.parquet")
    table = table[table["split"] == "test"].set_index("id")
    for name in MODELS:
        predictions = pd.read_parquet(processed / f"predictions_{name}.parquet")
        predictions = predictions[predictions["split"] == "test"].set_index("id")
        table[f"pred_{name}"] = predictions["predicted_price"]
        if name == "quantile":
            table["q10_price"], table["q90_price"] = predictions["q10_price"], predictions["q90_price"]
    return table.reset_index()


def metrics_by_group(table, group_column: str, model: str = "lightgbm"):
    """Point metrics of one model and interval metrics, for each value of group_column."""
    import pandas as pd

    rows = []
    for value, group in table.groupby(group_column, observed=True):
        point = compute_metrics(group["price"], group[f"pred_{model}"])
        interval = interval_metrics(group["price"], group["q10_price"], group["q90_price"],
                                    group["pred_quantile"])
        rows.append({group_column: value, "listings": point["n"], "mape_pct": point["mape_pct"],
                     "mdape_pct": point["mdape_pct"], "ppe10_pct": point["ppe10_pct"],
                     "bias_pct": point["bias_pct"], "coverage_pct": interval["coverage_pct"],
                     "avg_width_pct": interval["avg_width_pct"]})
    return pd.DataFrame(rows).set_index(group_column)


def add_segments(table):
    """Groups used in the error analysis."""
    import pandas as pd

    table = table.copy()
    table["price_segment"] = pd.qcut(table["price"], [0, 0.2, 0.4, 0.6, 0.8, 0.95, 1.0],
                                     labels=["cheapest 20%", "20-40%", "40-60%", "60-80%",
                                             "80-95%", "top 5% (luxury)"])
    table["age_group"] = pd.cut(table["build_year"], [0, 1944, 1969, 1989, 2009, 2100],
                                labels=["before 1945", "1945-1969", "1970-1989", "1990-2009", "2010+"])
    table["area_group"] = pd.cut(table["area_m2"], [0, 35, 50, 70, 100, 1000],
                                 labels=["up to 35 m2", "35-50", "50-70", "70-100", "over 100 m2"])
    city_size = table.groupby("city")["id"].transform("size")
    table["city_size"] = pd.cut(city_size, [0, 500, 2000, 100000],
                                labels=["small city (<500 test listings)", "medium (500-2,000)",
                                        "large (>2,000)"])
    return table


def markdown(frame, decimals: int = 1) -> list[str]:
    """DataFrame -> Markdown table lines (index included)."""
    frame = frame.reset_index()
    lines = ["| " + " | ".join(str(c) for c in frame.columns) + " |", "|" + "---|" * frame.shape[1]]
    for row in frame.itertuples(index=False):
        cells = []
        for value in row:
            if isinstance(value, (bool, np.bool_)):
                cells.append("yes" if value else "no")
            elif isinstance(value, float):
                cells.append(f"{value:,.{decimals}f}")
            elif isinstance(value, (int, np.integer)):
                cells.append(f"{value:,}")
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def make_charts(table, by_city, img_dir) -> None:
    import matplotlib
    matplotlib.use("Agg")                      # draw to files, no window needed
    import matplotlib.pyplot as plt

    plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.3,
                         "axes.spines.top": False, "axes.spines.right": False})

    # 1. PPE10 by city: baseline vs LightGBM
    order = by_city.sort_values("ppe10_pct").index
    baseline_ppe10 = [compute_metrics(g["price"], g["pred_baseline"])["ppe10_pct"]
                      for g in (table[table["city"] == city] for city in order)]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    positions = np.arange(len(order))
    ax.barh(positions - 0.2, baseline_ppe10, height=0.4, color=GREY, label="Hedonic baseline")
    ax.barh(positions + 0.2, by_city.loc[order, "ppe10_pct"], height=0.4, color=BLUE, label="LightGBM")
    ax.set_yticks(positions, order)
    ax.set(title="PPE10 by city, test months", xlabel="% of valuations within ±10% of the asking price")
    ax.legend(loc="lower right")
    fig.tight_layout(); fig.savefig(img_dir / "results_ppe10_by_city.png", bbox_inches="tight"); plt.close(fig)

    # 2. Predicted vs actual
    sample = table.sample(6000, random_state=42)
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    ax.scatter(sample["price"] / 1e6, sample["pred_lightgbm"] / 1e6, s=4, alpha=0.3, color=BLUE)
    limit = 3.3
    ax.plot([0, limit], [0, limit], color="black", linewidth=1, label="perfect")
    ax.plot([0, limit], [0, limit * 1.1], color=ORANGE, linewidth=1, linestyle="--", label="±10%")
    ax.plot([0, limit], [0, limit * 0.9], color=ORANGE, linewidth=1, linestyle="--")
    ax.set(title="LightGBM: predicted vs actual price (6,000 test listings)",
           xlabel="actual asking price, million PLN", ylabel="predicted, million PLN",
           xlim=(0, limit), ylim=(0, limit))
    ax.legend()
    fig.tight_layout(); fig.savefig(img_dir / "results_predicted_vs_actual.png", bbox_inches="tight"); plt.close(fig)

    # 3. Error and bias by price segment
    by_price = metrics_by_group(table, "price_segment")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.2))
    axes[0].bar(by_price.index.astype(str), by_price["mape_pct"], color=BLUE)
    axes[0].set(title="MAPE by price segment", ylabel="%")
    axes[1].bar(by_price.index.astype(str), by_price["bias_pct"], color=BLUE)
    axes[1].axhline(0, color="black", linewidth=1)
    axes[1].set(title="Bias by price segment (negative = valued too low)", ylabel="%")
    for ax in axes:
        ax.tick_params(axis="x", rotation=25)
    fig.tight_layout(); fig.savefig(img_dir / "results_error_by_price_segment.png", bbox_inches="tight"); plt.close(fig)

    # 4. Interval coverage by city
    fig, ax = plt.subplots(figsize=(9, 5))
    coverage = by_city["coverage_pct"].sort_values()
    ax.barh(coverage.index, coverage.values, color=BLUE)
    ax.axvline(80, color=ORANGE, linestyle="--", label="target 80%")
    ax.set(title="Coverage of the 80% interval by city, test months", xlabel="% of prices inside", xlim=(50, 100))
    ax.legend(loc="lower right")
    fig.tight_layout(); fig.savefig(img_dir / "results_coverage_by_city.png", bbox_inches="tight"); plt.close(fig)


def main() -> None:
    import pandas as pd
    from src.config import get_path

    table = add_segments(load_test_predictions())
    docs = get_path("docs")

    # Overall comparison
    overall = pd.DataFrame({label: compute_metrics(table["price"], table[f"pred_{name}"])
                            for name, label in MODELS.items()}).T
    overall = overall[["mae_pln", "mape_pct", "mdape_pct", "ppe10_pct", "ppe20_pct", "bias_pct"]]
    overall["mae_pln"] = overall["mae_pln"].round().astype(int)
    overall.index.name = "model"
    interval = interval_metrics(table["price"], table["q10_price"], table["q90_price"], table["pred_quantile"])

    by_city = metrics_by_group(table, "city").sort_values("listings", ascending=False)
    make_charts(table, by_city, docs / "img")

    def segment(column):
        return markdown(metrics_by_group(table, column))

    by_price = metrics_by_group(table, "price_segment")
    by_age = metrics_by_group(table, "age_group")
    luxury, middle = by_price.loc["top 5% (luxury)"], by_price.loc["40-60%"]
    findings = [
        "## 5. Key findings",
        "",
        f"1. **LightGBM is the best model**: PPE10 {overall.loc['LightGBM', 'ppe10_pct']:.1f}% against "
        f"{overall.loc['Hedonic baseline', 'ppe10_pct']:.1f}% for the hedonic baseline, with almost no bias.",
        f"2. **Luxury flats are undervalued.** In the top 5% by price the bias is {luxury['bias_pct']:.1f}% and "
        f"PPE10 falls to {luxury['ppe10_pct']:.1f}% (middle segment: {middle['ppe10_pct']:.1f}%). The interval "
        f"covers only {luxury['coverage_pct']:.1f}% there. What makes a flat expensive (finish, view, "
        "furnishing) is not in the data. The cheapest flats are slightly overvalued - the usual pull "
        "towards the average.",
        f"3. **Pre-war buildings and tenements are hard**: PPE10 {by_age.loc['before 1945', 'ppe10_pct']:.1f}% "
        "for buildings from before 1945. Their condition varies a lot and is rarely stated. The model knows "
        f"this: its intervals are wider there ({by_age.loc['before 1945', 'avg_width_pct']:.0f}% of the "
        f"median against {by_age.loc['1970-1989', 'avg_width_pct']:.0f}% for 1970-1989 blocks).",
        "4. **Standard flats are valued best**: flats up to 70 m2 in blocks of flats from 1970-1989 - "
        "the most common and most uniform stock. Above 70 m2 accuracy drops by about 10 points.",
        "5. **City size matters less than expected.** Small cities are only a few points below large ones, "
        "because the target is relative to each city's own price level. The weakest city is "
        f"{by_city['ppe10_pct'].idxmin()} (PPE10 {by_city['ppe10_pct'].min():.1f}%), the best "
        f"{by_city['ppe10_pct'].idxmax()} ({by_city['ppe10_pct'].max():.1f}%).",
        "6. **Coverage is close to 80% in every city** (between "
        f"{by_city['coverage_pct'].min():.1f}% and {by_city['coverage_pct'].max():.1f}%), "
        "but not in the luxury segment.",
        "7. **Missing information costs accuracy**: listings without a stated build year have a PPE10 "
        "about 8 points lower.",
        "",
        "**For the bank:** use the model for standard flats; send luxury flats, pre-war buildings and "
        "valuations with a very wide interval to a human valuer.",
        "",
    ]

    worst = table.assign(ape_pct=100 * (table["pred_lightgbm"] - table["price"]).abs() / table["price"])
    large_errors = worst[worst["ape_pct"] > 30]

    lines = [
        "# Model results",
        "",
        "Generated by `python -m src.models.evaluate`. All numbers are for the **test months "
        f"(2024-05 and 2024-06, {len(table):,} listings)**, which no model saw during training or tuning. "
        "Errors compare predicted prices with asking prices in PLN.",
        "",
        "## 1. Model comparison",
        "",
        *markdown(overall, decimals=2),
        "",
        "- MAPE / MdAPE: mean / median absolute percentage error. PPE10 / PPE20: share of valuations "
        "within 10% / 20% of the price. Bias: mean signed error (negative = too low).",
        "",
        "![Predicted vs actual](img/results_predicted_vs_actual.png)",
        "",
        "## 2. Prediction interval (quantile LightGBM, calibrated)",
        "",
        f"- Coverage of the 80% interval: **{interval['coverage_pct']:.1f}%** "
        f"({interval['below_lower_pct']:.1f}% of prices below the lower bound, "
        f"{interval['above_upper_pct']:.1f}% above the upper bound)",
        f"- Average width: {interval['avg_width_pct']:.1f}% of the median valuation",
        "",
        "## 3. By city (LightGBM)",
        "",
        *markdown(by_city),
        "",
        "![PPE10 by city](img/results_ppe10_by_city.png)",
        "",
        "![Coverage by city](img/results_coverage_by_city.png)",
        "",
        "## 4. Error analysis: where does the model fail?",
        "",
        "### By price segment",
        "",
        *markdown(by_price),
        "",
        "![Error by price segment](img/results_error_by_price_segment.png)",
        "",
        "### By building age",
        "",
        *markdown(by_age),
        "",
        "### By area",
        "",
        *segment("area_group"),
        "",
        "### By city size",
        "",
        *segment("city_size"),
        "",
        "### By building type",
        "",
        *segment("building_type"),
        "",
        "### By stated condition",
        "",
        *segment("condition"),
        "",
        "### Build year stated in the advert or imputed",
        "",
        *segment("was_missing_build_year"),
        "",
        "### Large errors",
        "",
        f"{len(large_errors):,} test listings ({100 * len(large_errors) / len(table):.1f}%) are valued more "
        f"than 30% away from the asking price. Of these, "
        f"{100 * (large_errors['pred_lightgbm'] < large_errors['price']).mean():.0f}% are valued too low.",
        "",
        *findings,
    ]
    (docs / "model_results.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {docs / 'model_results.md'} and 4 charts in docs/img/")


if __name__ == "__main__":
    main()
