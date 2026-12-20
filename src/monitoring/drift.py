"""Model monitoring: has the data changed, and is the model still accurate?

Run from the project root (after train_quantile.py):
    python -m src.monitoring.drift

Two questions, two tools:
1. DATA DRIFT - PSI (Population Stability Index) per key feature: each month's
   distribution compared with the training period.
2. PERFORMANCE - PPE10, MAPE, bias and interval coverage per month after training
   (sql/40_monitoring.sql).

Rule: "retrain recommended" if any key feature has PSI above the alert level, or PPE10
has fallen by more than the allowed number of points since the reference month.

Outputs: docs/monitoring.md, docs/img/monitoring.png, data/processed/monitoring.json
"""
import json

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, get_path, load_settings

MIN_SHARE = 1e-4   # a bin's share is never treated as smaller than this (avoids log(0))


def psi_from_shares(expected: np.ndarray, actual: np.ndarray) -> float:
    """PSI = sum over bins of (actual - expected) * ln(actual / expected).

    0 = identical distributions. Common reading: < 0.10 stable, 0.10-0.25 moderate
    shift, > 0.25 significant shift.
    """
    expected = np.clip(np.asarray(expected, dtype=float), MIN_SHARE, None)
    actual = np.clip(np.asarray(actual, dtype=float), MIN_SHARE, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def psi(reference: pd.Series, current: pd.Series, n_bins: int = 10) -> float:
    """PSI between a reference sample and a current sample of one feature.

    Numbers: bins are the deciles of the reference sample, so each holds about 10 % of it.
    Categories (text): each category is a bin.
    """
    if reference.dtype == object or isinstance(reference.dtype, pd.StringDtype):
        categories = sorted(set(reference) | set(current))
        expected = reference.value_counts(normalize=True).reindex(categories, fill_value=0)
        actual = current.value_counts(normalize=True).reindex(categories, fill_value=0)
        return psi_from_shares(expected.to_numpy(), actual.to_numpy())

    edges = np.unique(np.quantile(reference, np.linspace(0, 1, n_bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf            # values outside the old range still count
    expected = np.histogram(reference, bins=edges)[0] / len(reference)
    actual = np.histogram(current, bins=edges)[0] / len(current)
    return psi_from_shares(expected, actual)


def psi_table(features: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """PSI of every key feature for every month, against the whole training period."""
    reference = features[features["split"] == "train"]
    rows = []
    for month, current in features.groupby("valuation_month"):
        for column in columns:
            rows.append({"valuation_month": month, "feature": column,
                         "psi": psi(reference[column], current[column])})
    return pd.DataFrame(rows).pivot(index="feature", columns="valuation_month", values="psi").loc[columns]


def performance_tables(processed_dir) -> tuple[pd.DataFrame, pd.DataFrame]:
    sql = (PROJECT_ROOT / "sql" / "40_monitoring.sql").read_text(encoding="utf-8")
    con = duckdb.connect()
    con.execute(sql.replace("{processed_dir}", processed_dir.as_posix()))
    return (con.execute("SELECT * FROM performance_by_month").df(),
            con.execute("SELECT * FROM performance_by_month_city").df())


def retrain_decision(psi_values: pd.DataFrame, performance: pd.DataFrame, settings: dict,
                     monitored_months: list[str]) -> dict:
    """Apply the retrain rule to the months after training."""
    reference_ppe10 = float(performance.iloc[0]["ppe10_pct"])      # first month after training
    latest = performance.iloc[-1]
    ppe10_drop = reference_ppe10 - float(latest["ppe10_pct"])

    monitored = psi_values[monitored_months]
    worst_psi = monitored.max(axis=1).sort_values(ascending=False)
    features_in_alert = worst_psi[worst_psi > settings["psi_alert"]].index.tolist()
    features_in_warning = worst_psi[(worst_psi > settings["psi_warning"])
                                    & (worst_psi <= settings["psi_alert"])].index.tolist()

    reasons = []
    if features_in_alert:
        reasons.append(f"PSI above {settings['psi_alert']} for: {', '.join(features_in_alert)}")
    if ppe10_drop > settings["ppe10_drop_points"]:
        reasons.append(f"PPE10 fell by {ppe10_drop:.1f} points since {performance.iloc[0]['valuation_month']}")
    return {
        "retrain_recommended": bool(reasons),
        "reasons": reasons,
        "reference_month": performance.iloc[0]["valuation_month"],
        "reference_ppe10_pct": reference_ppe10,
        "latest_month": latest["valuation_month"],
        "latest_ppe10_pct": float(latest["ppe10_pct"]),
        "ppe10_drop_points": ppe10_drop,
        "features_in_alert": features_in_alert,
        "features_in_warning": features_in_warning,
        "max_psi_feature": worst_psi.index[0],
        "max_psi": float(worst_psi.iloc[0]),
    }


def make_chart(psi_values: pd.DataFrame, performance: pd.DataFrame, settings: dict, path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.8))
    for feature, row in psi_values.iterrows():
        axes[0].plot(row.index, row.values, marker="o", markersize=3, label=feature)
    axes[0].axhline(settings["psi_warning"], color="#c8782a", linestyle="--", linewidth=1)
    axes[0].axhline(settings["psi_alert"], color="#a23b3b", linestyle="--", linewidth=1)
    axes[0].set(title="PSI per feature and month (vs training period)", ylabel="PSI")
    axes[0].tick_params(axis="x", rotation=45)
    axes[0].legend(fontsize=7, ncol=2)
    axes[0].grid(alpha=0.3)

    axes[1].plot(performance["valuation_month"], performance["ppe10_pct"], marker="o", color="#1f4e79",
                 label="PPE10")
    axes[1].plot(performance["valuation_month"], performance["coverage_pct"], marker="o", color="#9aa5b1",
                 label="interval coverage")
    axes[1].axhline(80, color="#9aa5b1", linestyle=":", linewidth=1)
    axes[1].set(title="Model performance by month after training", ylabel="%", ylim=(40, 100))
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def main() -> None:
    all_settings = load_settings()
    settings = all_settings["monitoring"]
    processed, docs = get_path("processed"), get_path("docs")

    features = pd.read_parquet(processed / "features.parquet")
    psi_values = psi_table(features, settings["key_features"])
    performance, performance_city = performance_tables(processed)
    monitored_months = [m for m in psi_values.columns if m > all_settings["split"]["train_end"]]
    decision = retrain_decision(psi_values, performance, settings, monitored_months)
    make_chart(psi_values, performance, settings, docs / "img" / "monitoring.png")

    (processed / "monitoring.json").write_text(json.dumps({
        "decision": decision,
        "thresholds": {k: settings[k] for k in ["psi_warning", "psi_alert", "ppe10_drop_points"]},
        "training_months_end": all_settings["split"]["train_end"],
        "psi": [{"feature": feature, **{month: round(float(v), 4) for month, v in row.items()}}
                for feature, row in psi_values.iterrows()],
        "performance_by_month": performance.to_dict("records"),
        "performance_by_month_city": performance_city.to_dict("records"),
    }, indent=1), encoding="utf-8")

    def status(value: float) -> str:
        return "ALERT" if value > settings["psi_alert"] else "watch" if value > settings["psi_warning"] else "ok"

    months = list(psi_values.columns)
    status_text = "**RETRAIN RECOMMENDED**" if decision["retrain_recommended"] else "**No retrain needed**"
    lines = [
        "# Model monitoring",
        "",
        "Generated by `python -m src.monitoring.drift`.",
        "",
        f"## Status: {status_text}",
        "",
        *([f"- {reason}" for reason in decision["reasons"]] or
          ["- No key feature has a PSI above the alert level in the months after training.",
           f"- PPE10 changed from {decision['reference_ppe10_pct']:.1f}% ({decision['reference_month']}) to "
           f"{decision['latest_ppe10_pct']:.1f}% ({decision['latest_month']}): "
           f"{-decision['ppe10_drop_points']:+.1f} points."]),
        "",
        f"Rule: retrain if any key feature has PSI > {settings['psi_alert']} or PPE10 falls by more than "
        f"{settings['ppe10_drop_points']} points since the first month after training.",
        "",
        "![Monitoring](img/monitoring.png)",
        "",
        "## Data drift: PSI per feature and month",
        "",
        f"Reference: all training listings (months up to {all_settings['split']['train_end']}). "
        f"PSI below {settings['psi_warning']} = stable, {settings['psi_warning']}-{settings['psi_alert']} = "
        f"watch, above {settings['psi_alert']} = alert. The training months are shown to see what normal "
        "month-to-month variation looks like.",
        "",
        "| Feature | " + " | ".join(months) + " | Worst after training |",
        "|" + "---|" * (len(months) + 2),
        *[f"| `{feature}` | " + " | ".join(f"{v:.3f}" for v in row.values) + " | "
          f"{row[monitored_months].max():.3f} {status(row[monitored_months].max())} |"
          for feature, row in psi_values.iterrows()],
        "",
        "## Performance by month (months after training)",
        "",
        "| Month | Listings | MAPE | MdAPE | PPE10 | Bias | Interval coverage |",
        "|---|---|---|---|---|---|---|",
        *[f"| {r['valuation_month']} | {r['listings']:,} | {r['mape_pct']:.2f}% | {r['mdape_pct']:.2f}% | "
          f"{r['ppe10_pct']:.1f}% | {r['bias_pct']:+.2f}% | {r['coverage_pct']:.1f}% |"
          for r in performance.to_dict("records")],
        "",
    ]
    (docs / "monitoring.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Status: {'RETRAIN RECOMMENDED' if decision['retrain_recommended'] else 'no retrain needed'}")
    print(f"Largest PSI after training: {decision['max_psi_feature']} = {decision['max_psi']:.3f}")
    print(performance.to_string(index=False))


if __name__ == "__main__":
    main()
