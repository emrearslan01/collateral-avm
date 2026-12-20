"""Build the model-ready feature table.

Run from the project root (after clean.py):
    python -m src.features.build_features

Input : data/interim/listings_clean.parquet (+ snapshots for the market table)
Output: data/processed/features.parquet      one row per listing, features + target + split
        data/processed/market_monthly.parquet city x month price level and rental yield

Design in one paragraph
-----------------------
A listing is valued in the month we last saw it (`valuation_month`) at its last price.
Prices rose strongly during the data period, so we do not model the price itself but the
price RELATIVE to the city's level in the previous month:

    target = log(price) - log(area_m2 * city price per m2 last month)

"How much more or less than a typical flat of this size in this city is this flat worth?"
To get a price back:  price = exp(target) * area_m2 * city level.
"""
import hashlib

import duckdb
import h3
import numpy as np
import pandas as pd

from src.config import PROJECT_ROOT, get_path, load_settings

# Columns the models may use. Everything else in the table is an id, a target or bookkeeping.
NUMERIC_FEATURES = [
    "area_m2", "rooms", "area_per_room",
    "building_age", "floor", "floor_count", "floor_ratio",
    "latitude", "longitude", "centre_distance_km", "poi_count",
    "school_distance_km", "clinic_distance_km", "post_office_distance_km",
    "kindergarten_distance_km", "restaurant_distance_km", "college_distance_km",
    "pharmacy_distance_km",
    "te_h3_res8", "te_h3_res7", "te_city",
    "gross_yield_prev",
]
BOOLEAN_FEATURES = [
    "is_top_floor", "is_lowest_floor",
    "has_parking", "has_balcony", "has_elevator", "has_security", "has_storage",
    "was_missing_floor", "was_missing_build_year", "was_missing_has_elevator",
]
CATEGORICAL_FEATURES = ["city", "building_type", "building_material", "condition", "ownership"]


# --------------------------------------------------------------------------- market table
def build_market_table(interim_dir, processed_dir) -> pd.DataFrame:
    """Run sql/30_market_aggregates.sql and save the result."""
    sql = (PROJECT_ROOT / "sql" / "30_market_aggregates.sql").read_text(encoding="utf-8")
    con = duckdb.connect()
    con.execute(sql.replace("{interim_dir}", interim_dir.as_posix()))
    market = con.execute("SELECT * FROM market_monthly").df()
    market.to_parquet(processed_dir / "market_monthly.parquet", index=False)
    return market


# --------------------------------------------------------------------------- simple features
def add_basic_features(df: pd.DataFrame) -> pd.DataFrame:
    """Features that need only the listing's own row."""
    df = df.copy()
    df["valuation_month"] = df["last_seen_month"]
    df["price"] = df["last_price"]

    df["area_per_room"] = df["area_m2"] / df["rooms"]
    valuation_year = df["valuation_month"].str[:4].astype(int)
    df["building_age"] = (valuation_year - df["build_year"]).clip(lower=0)
    # decade bucket as text, for the linear model ("pre1900", "1900s", ..., "2020s")
    decade = (df["build_year"] // 10 * 10).astype(int)
    df["build_decade"] = np.where(decade < 1900, "pre1900", decade.astype(str) + "s")

    df["floor_ratio"] = df["floor"] / df["floor_count"]          # 1.0 = top floor
    df["is_top_floor"] = df["floor"] == df["floor_count"]
    df["is_lowest_floor"] = df["floor"] == 1                     # lowest floor value in the data
    return df


def add_h3_cells(df: pd.DataFrame, resolution: int, parent_resolution: int) -> pd.DataFrame:
    """H3 puts every point on earth into a hexagon. Same hexagon = same neighbourhood."""
    df = df.copy()
    df["h3_res8"] = [h3.latlng_to_cell(lat, lon, resolution)
                     for lat, lon in zip(df["latitude"], df["longitude"])]
    df["h3_res7"] = [h3.cell_to_parent(cell, parent_resolution) for cell in df["h3_res8"]]
    return df


def add_market_features(df: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    """Attach last month's city price level and yield, and build the relative target."""
    market_columns = market[["city", "snapshot_month", "price_level_prev", "gross_yield_prev"]]
    df = df.merge(market_columns, how="left",
                  left_on=["city", "valuation_month"], right_on=["city", "snapshot_month"],
                  validate="many_to_one").drop(columns="snapshot_month")

    # What a typical flat of this size costs in this city, by last month's price level
    df["baseline_price"] = df["area_m2"] * df["price_level_prev"]
    df["log_price"] = np.log(df["price"])
    df["target"] = df["log_price"] - np.log(df["baseline_price"])
    return df


# --------------------------------------------------------------------------- split
def assign_split(df: pd.DataFrame, split_settings: dict) -> pd.DataFrame:
    """Time-based split by valuation month, with a guard against seeing the same flat twice.

    train: months up to train_end, valid: next month(s), test: latest months.
    A valid/test listing whose property_key (same city, coordinates, area, rooms, floor)
    already occurs in an earlier period is marked 'excluded': it may be a flat the model has
    already seen under another id.
    """
    df = df.copy()
    month = df["valuation_month"]
    df["split"] = np.select(
        [month <= split_settings["train_end"],
         month.isin(split_settings["valid_months"]),
         month.isin(split_settings["test_months"])],
        ["train", "valid", "test"], default="unused")

    train_keys = set(df.loc[df["split"] == "train", "property_key"])
    valid_keys = set(df.loc[df["split"] == "valid", "property_key"])
    seen_in_valid = (df["split"] == "valid") & df["property_key"].isin(train_keys)
    seen_in_test = (df["split"] == "test") & df["property_key"].isin(train_keys | valid_keys)
    df.loc[seen_in_valid | seen_in_test, "split"] = "excluded"
    return df


def fold_of(property_key: str, n_folds: int) -> int:
    """Stable fold number from the property key (same key -> same fold, on every machine)."""
    return int(hashlib.md5(property_key.encode()).hexdigest()[:8], 16) % n_folds


# --------------------------------------------------------------------------- target encoding
def fit_target_encoding(train: pd.DataFrame) -> dict:
    """Learn, from training rows only, the average target per city and per H3 cell."""
    return {
        "city": train.groupby("city")["target"].mean(),
        "h3_res7": train.groupby("h3_res7")["target"].agg(["sum", "count"]),
        "h3_res8": train.groupby("h3_res8")["target"].agg(["sum", "count"]),
    }


def apply_target_encoding(rows: pd.DataFrame, encoding: dict, smoothing: float) -> pd.DataFrame:
    """Look up the learned averages for `rows`, shrinking small cells towards their parent.

    te = (n * cell_mean + m * parent_value) / (n + m)      with m = smoothing
    A cell with no training listings (n = 0) simply gets its parent's value.
    """
    out = pd.DataFrame(index=rows.index)
    out["te_city"] = rows["city"].map(encoding["city"])

    res7 = encoding["h3_res7"].reindex(rows["h3_res7"]).fillna(0)
    out["te_h3_res7"] = ((res7["sum"].to_numpy() + smoothing * out["te_city"])
                         / (res7["count"].to_numpy() + smoothing))

    res8 = encoding["h3_res8"].reindex(rows["h3_res8"]).fillna(0)
    out["te_h3_res8"] = ((res8["sum"].to_numpy() + smoothing * out["te_h3_res7"])
                         / (res8["count"].to_numpy() + smoothing))
    return out


def add_target_encoding(df: pd.DataFrame, smoothing: float, n_folds: int) -> pd.DataFrame:
    """Add te_* columns without leakage.

    - valid/test/excluded rows: encoded with averages learned from ALL training rows.
    - training rows: OUT-OF-FOLD. Training rows are cut into folds; each fold is encoded
      with averages learned from the other folds. A row's own price never enters its own
      feature. Folds follow property_key, so near-identical listings stay together.
    """
    df = df.copy()
    is_train = df["split"] == "train"
    df["fold"] = np.where(is_train, df["property_key"].map(lambda key: fold_of(key, n_folds)), -1)

    parts = []
    full_encoding = fit_target_encoding(df[is_train])
    parts.append(apply_target_encoding(df[~is_train], full_encoding, smoothing))
    for fold in range(n_folds):
        in_fold = is_train & (df["fold"] == fold)
        other_folds = is_train & (df["fold"] != fold)
        parts.append(apply_target_encoding(df[in_fold], fit_target_encoding(df[other_folds]), smoothing))

    encoded = pd.concat(parts)          # the index tells each row where it belongs
    return df.join(encoded)


# --------------------------------------------------------------------------- pipeline
def build_features(listings: pd.DataFrame, market: pd.DataFrame, settings: dict) -> pd.DataFrame:
    feature_settings = settings["features"]
    df = add_basic_features(listings)
    df = add_h3_cells(df, feature_settings["h3_resolution"], feature_settings["h3_parent_resolution"])
    df = add_market_features(df, market)
    df = assign_split(df, settings["split"])
    df = add_target_encoding(df, feature_settings["te_smoothing"], feature_settings["te_folds"])
    return df


def main() -> None:
    settings = load_settings()
    interim, processed = get_path("interim"), get_path("processed")
    processed.mkdir(parents=True, exist_ok=True)

    market = build_market_table(interim, processed)
    listings = pd.read_parquet(interim / "listings_clean.parquet")
    features = build_features(listings, market, settings)
    features.to_parquet(processed / "features.parquet", index=False)

    n_model_features = len(NUMERIC_FEATURES + BOOLEAN_FEATURES + CATEGORICAL_FEATURES)
    print(f"features.parquet: {len(features):,} rows, {features.shape[1]} columns, "
          f"{n_model_features} model features")
    print(features["split"].value_counts().to_string())
    print(f"H3 cells: {features['h3_res8'].nunique():,} at resolution 8, "
          f"{features['h3_res7'].nunique():,} at resolution 7")


if __name__ == "__main__":
    main()
