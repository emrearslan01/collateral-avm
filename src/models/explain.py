"""Explain the valuation model with SHAP.

Run from the project root (after train_quantile.py):
    python -m src.models.explain

SHAP splits one prediction into contributions of the input features:
    prediction = average prediction + contribution(feature 1) + contribution(feature 2) + ...
The model predicts a log ratio, so a contribution of +0.05 means "this feature pushes the
price about 5 % up compared with an average flat".

Explained model: the median (q50) LightGBM model - the one the app uses as "the valuation".

Outputs
    docs/explainability.md                 global importance + example explanations
    docs/img/shap_*.png                    charts
    data/processed/shap_test_sample.parquet  SHAP values of the explained sample
    data/processed/shap_examples.json        per-flat explanations for the web app
"""
import json

import joblib
import matplotlib
matplotlib.use("Agg")           # draw charts to files
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

from src.config import get_path, load_settings
from src.models.common import load_splits, model_matrix, models_dir, to_price

SEED = load_settings()["seed"]
SAMPLE_SIZE = 5000
BLUE = "#1f4e79"

# Readable names for charts and for the app
LABELS = {
    "te_h3_res8": "Neighbourhood price level", "te_h3_res7": "District price level",
    "te_city": "City average", "area_m2": "Area", "rooms": "Rooms", "area_per_room": "Area per room",
    "building_age": "Building age", "floor": "Floor", "floor_count": "Floors in building",
    "floor_ratio": "Relative floor", "latitude": "Latitude", "longitude": "Longitude",
    "centre_distance_km": "Distance to centre", "poi_count": "Points of interest nearby",
    "gross_yield_prev": "City rental yield", "city": "City", "building_type": "Building type",
    "building_material": "Building material", "condition": "Condition", "ownership": "Ownership",
    "is_top_floor": "Top floor", "is_lowest_floor": "Lowest floor", "has_parking": "Parking",
    "has_balcony": "Balcony", "has_elevator": "Elevator", "has_security": "Security",
    "has_storage": "Storage room", "was_missing_floor": "Floor not stated",
    "was_missing_build_year": "Build year not stated",
    "was_missing_has_elevator": "Elevator not stated",
}
# Broader groups for the simple bar chart in the app
GROUPS = {
    "Location": ["te_h3_res8", "te_h3_res7", "te_city", "latitude", "longitude", "centre_distance_km",
                 "city", "gross_yield_prev"],
    "Surroundings": ["poi_count", "school_distance_km", "clinic_distance_km", "post_office_distance_km",
                     "kindergarten_distance_km", "restaurant_distance_km", "college_distance_km",
                     "pharmacy_distance_km"],
    "Size": ["area_m2", "rooms", "area_per_room"],
    "Building": ["building_age", "building_type", "building_material", "ownership", "floor_count",
                 "was_missing_build_year"],
    "Floor": ["floor", "floor_ratio", "is_top_floor", "is_lowest_floor", "was_missing_floor"],
    "Condition and amenities": ["condition", "has_parking", "has_balcony", "has_elevator",
                                "has_security", "has_storage", "was_missing_has_elevator"],
}


def original_feature(column: str) -> str:
    """'city=krakow' -> 'city'. One-hot columns belong to one original feature."""
    return column.split("=")[0]


def combine_one_hot(shap_values: pd.DataFrame) -> pd.DataFrame:
    """Add up the SHAP values of all one-hot columns of the same original feature.
    Allowed because SHAP values are additive."""
    return shap_values.T.groupby(original_feature).sum().T


def combine_groups(by_feature: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({group: by_feature[columns].sum(axis=1) for group, columns in GROUPS.items()})


def pct(log_effect):
    """Contribution on the log scale -> percent effect on the price."""
    return 100 * (np.exp(log_effect) - 1)


def main() -> None:
    processed, docs = get_path("processed"), get_path("docs")
    bundle = joblib.load(models_dir() / "quantile.joblib")
    model = bundle["models"][0.5]

    test = load_splits()["test"]
    sample = test.sample(SAMPLE_SIZE, random_state=SEED).reset_index(drop=True)
    X = model_matrix(sample)

    # TreeExplainer computes exact SHAP values for tree models
    explainer = shap.TreeExplainer(model)
    values = pd.DataFrame(explainer.shap_values(X), columns=X.columns)
    base_value = float(np.ravel(explainer.expected_value)[0])

    # Check the defining property: base value + contributions = model prediction
    reconstruction_error = np.abs(base_value + values.sum(axis=1) - model.predict(X)).max()
    assert reconstruction_error < 1e-4, reconstruction_error

    by_feature = combine_one_hot(values)
    by_group = combine_groups(by_feature)
    by_feature.assign(id=sample["id"]).to_parquet(processed / "shap_test_sample.parquet", index=False)

    # ---------------------------------------------------------------- global importance
    importance = by_feature.abs().mean().sort_values(ascending=False)
    group_importance = by_group.abs().mean().sort_values(ascending=False)

    top = importance.head(15)[::-1]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh([LABELS.get(f, f) for f in top.index], pct(top.values), color=BLUE)
    ax.set(title="What drives the valuation? (mean absolute SHAP, top 15)",
           xlabel="average effect on the price, %")
    ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(docs / "img" / "shap_global_importance.png", dpi=110); plt.close(fig)

    # ---------------------------------------------------------------- dependence plots
    dependence = [("te_h3_res8", "neighbourhood price level (log, vs city)"),
                  ("area_m2", "area, m2"), ("building_age", "building age, years"),
                  ("centre_distance_km", "distance to centre, km")]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    for ax, (feature, label) in zip(axes.ravel(), dependence):
        ax.scatter(sample[feature], pct(by_feature[feature]), s=4, alpha=0.3, color=BLUE)
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set(title=LABELS[feature], xlabel=label, ylabel="effect on price, %")
        ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(docs / "img" / "shap_dependence.png", dpi=110); plt.close(fig)

    # ---------------------------------------------------------------- local explanations
    predicted_price = to_price(model.predict(X), sample)
    typical_price = to_price(np.full(len(sample), base_value), sample)   # average flat of this size & city

    def explain_one(i: int) -> dict:
        contributions = by_feature.iloc[i].sort_values(key=np.abs, ascending=False)
        return {
            "id": sample.loc[i, "id"],
            "city": sample.loc[i, "city"],
            "area_m2": float(sample.loc[i, "area_m2"]),
            "rooms": int(sample.loc[i, "rooms"]),
            "build_year": int(sample.loc[i, "build_year"]),
            "asking_price": float(sample.loc[i, "price"]),
            "predicted_price": float(predicted_price[i]),
            "typical_price": float(typical_price[i]),
            "groups": {group: float(pct(v)) for group, v in by_group.iloc[i].items()},
            "top_features": [{"feature": LABELS.get(f, f), "effect_pct": float(pct(v))}
                             for f, v in contributions.head(6).items()],
        }

    # 20 examples spread over the range of predictions (not 20 random look-alikes)
    order = np.argsort(model.predict(X))
    example_rows = order[np.linspace(0, len(order) - 1, 20).astype(int)]
    examples = [explain_one(int(i)) for i in example_rows]

    app_export = {
        "base_value": base_value,
        "global_importance": [{"feature": LABELS.get(f, f), "effect_pct": float(pct(v))}
                              for f, v in importance.items()],
        "group_importance": [{"group": g, "effect_pct": float(pct(v))} for g, v in group_importance.items()],
        "examples": examples,
    }
    (processed / "shap_examples.json").write_text(json.dumps(app_export, indent=1), encoding="utf-8")

    # waterfall-style chart for three examples: low, middle, high
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
    for ax, example in zip(axes, [examples[1], examples[10], examples[18]]):
        groups = pd.Series(example["groups"]).sort_values()
        ax.barh(groups.index, groups.values, color=[BLUE if v >= 0 else "#c8782a" for v in groups.values])
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set(title=f"{example['city']}, {example['area_m2']:.0f} m2, built {example['build_year']}\\n"
                     f"valuation {example['predicted_price']:,.0f} PLN",
               xlabel="effect on price vs a typical flat, %")
        ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(docs / "img" / "shap_local_examples.png", dpi=110); plt.close(fig)

    # ---------------------------------------------------------------- markdown report
    lines = [
        "# Explainability (SHAP)",
        "",
        "Generated by `python -m src.models.explain`. Model: median (q50) LightGBM. "
        f"SHAP values were computed for a random sample of {SAMPLE_SIZE:,} test listings.",
        "",
        "SHAP splits each valuation into contributions of the inputs. The model predicts the price "
        "relative to a typical flat of the same size in the same city, so a contribution reads as "
        "\"this feature moves the price x% up or down\". The numbers below are the *average size* of "
        "that effect over all explained flats.",
        "",
        "## Global importance by group",
        "",
        "| Group | Average effect on price |",
        "|---|---|",
        *[f"| {group} | {pct(v):.1f}% |" for group, v in group_importance.items()],
        "",
        "## Global importance by feature (top 15)",
        "",
        "| Feature | Average effect on price |",
        "|---|---|",
        *[f"| {LABELS.get(f, f)} | {pct(v):.1f}% |" for f, v in importance.head(15).items()],
        "",
        "![Global importance](img/shap_global_importance.png)",
        "",
        "Note on *City rental yield*: it has one value per city and month, so the model partly uses it "
        "as a label for \"which city, which month\". Its SHAP value is not the effect of yield alone.",
        "",
        "## Dependence plots",
        "",
        "Each dot is one flat: the feature's value (x) and its effect on that flat's valuation (y).",
        "",
        "![Dependence](img/shap_dependence.png)",
        "",
        "## Local explanations (three example flats)",
        "",
        "![Local examples](img/shap_local_examples.png)",
        "",
        "| City | Area | Built | Typical flat | Valuation | Largest drivers |",
        "|---|---|---|---|---|---|",
    ]
    for example in [examples[1], examples[10], examples[18]]:
        drivers = ", ".join(f"{d['feature']} {d['effect_pct']:+.1f}%" for d in example["top_features"][:3])
        lines.append(f"| {example['city']} | {example['area_m2']:.0f} m2 | {example['build_year']} | "
                     f"{example['typical_price']:,.0f} | {example['predicted_price']:,.0f} | {drivers} |")
    lines += ["", "20 such explanations are exported to `data/processed/shap_examples.json` for the web app.", ""]
    (docs / "explainability.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"SHAP check passed (max reconstruction error {reconstruction_error:.1e})")
    print(f"Wrote {docs / 'explainability.md'}, 3 charts, shap_examples.json")


if __name__ == "__main__":
    main()
