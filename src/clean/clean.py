"""Clean the deduplicated listings.

Run from the project root (after build_listings.py):
    python -m src.clean.clean

Three stages, each a small function:
    1. standardise()      rename columns to snake_case, add price_per_m2
    2. removal_reason()   decide which rows are impossible/out of scope, and why
    3. impute()           fill missing values, remembering where they were (was_missing_*)

Outputs in data/interim/:
    listings_clean.parquet   the cleaned table
    removed_rows.csv         every removed row with the reason (nothing is dropped silently)
"""
import pandas as pd

from src.config import get_path, load_settings

# Raw (camelCase) name -> our name. Units are added where they are not obvious.
RENAME = {
    "type": "building_type",
    "squareMeters": "area_m2",
    "floorCount": "floor_count",
    "buildYear": "build_year",
    "centreDistance": "centre_distance_km",
    "poiCount": "poi_count",
    "schoolDistance": "school_distance_km",
    "clinicDistance": "clinic_distance_km",
    "postOfficeDistance": "post_office_distance_km",
    "kindergartenDistance": "kindergarten_distance_km",
    "restaurantDistance": "restaurant_distance_km",
    "collegeDistance": "college_distance_km",
    "pharmacyDistance": "pharmacy_distance_km",
    "buildingMaterial": "building_material",
    "hasParkingSpace": "has_parking",
    "hasBalcony": "has_balcony",
    "hasElevator": "has_elevator",
    "hasSecurity": "has_security",
    "hasStorageRoom": "has_storage",
}

CATEGORY_COLUMNS = ["building_type", "building_material", "condition"]
DISTANCE_COLUMNS = [
    "school_distance_km", "clinic_distance_km", "post_office_distance_km",
    "kindergarten_distance_km", "restaurant_distance_km", "college_distance_km",
    "pharmacy_distance_km",
]


def standardise(listings: pd.DataFrame) -> pd.DataFrame:
    """Rename columns and add price per m2. No rows or values are changed."""
    df = listings.rename(columns=RENAME).copy()
    # The model target is the last asking price we saw for the listing.
    df["price_per_m2"] = df["last_price"] / df["area_m2"]
    return df


def removal_reason(df: pd.DataFrame, settings: dict) -> pd.Series:
    """Return, for every row, the reason it must be removed, or None if it stays.

    Rules are checked in order and the first one that matches is recorded.
    A comparison with a missing value is False, so missing values never remove a row.
    """
    rules = settings["cleaning"]
    reason = pd.Series(None, index=df.index, dtype="object")

    def mark(mask: pd.Series, text: str) -> None:
        # only rows that do not have a reason yet
        reason[mask & reason.isna()] = text

    mark(df["ownership"].isin(rules["excluded_ownership"]), "ownership is a share, not a whole flat")
    mark(df["area_m2"] < rules["min_area_m2"], "area below minimum")
    mark(df["area_m2"] > rules["max_area_m2"], "area above maximum")
    mark(df["floor"] > df["floor_count"], "floor above number of floors")
    mark(df["build_year"] < rules["min_build_year"], "build year too old")
    mark(df["build_year"] > rules["max_build_year"], "build year in the future")

    # Price per m2 must be inside the 1st-99th percentile band of its own city.
    # Bands are computed on the rows that passed the rules above.
    valid = df[reason.isna()]
    by_city = valid.groupby("city")["price_per_m2"]
    lower = df["city"].map(by_city.quantile(rules["price_per_m2_lower_pct"]))
    upper = df["city"].map(by_city.quantile(rules["price_per_m2_upper_pct"]))
    mark(df["price_per_m2"] < lower, "price per m2 below city 1st percentile")
    mark(df["price_per_m2"] > upper, "price per m2 above city 99th percentile")
    return reason


def fill_with_group_median(df: pd.DataFrame, column: str, group_columns: list[str]) -> None:
    """Fill missing values of `column` with the median of its group, then of its city."""
    group_median = df.groupby(group_columns, dropna=False)[column].transform("median")
    city_median = df.groupby("city")[column].transform("median")
    df[column] = df[column].fillna(group_median).fillna(city_median)


def impute(df: pd.DataFrame, settings: dict) -> pd.DataFrame:
    """Fill missing values and add was_missing_* flags so the model can still see them."""
    df = df.copy()

    # Categories: "unknown" is its own category (missing can itself carry information,
    # e.g. sellers of renovated flats are more likely to fill in `condition`).
    for column in CATEGORY_COLUMNS:
        df[column] = df[column].fillna("unknown")

    numeric_to_impute = ["floor_count", "build_year", "floor", "has_elevator"] + DISTANCE_COLUMNS
    for column in numeric_to_impute:
        df[f"was_missing_{column}"] = df[column].isna()

    # Number of floors and build year: similar buildings in the same city.
    fill_with_group_median(df, "floor_count", ["city", "building_type"])
    fill_with_group_median(df, "build_year", ["city", "building_type"])
    # Floor: typical floor in buildings of the same height, never above the top floor.
    fill_with_group_median(df, "floor", ["city", "floor_count"])
    df["floor"] = df[["floor", "floor_count"]].min(axis=1)
    # Distances are missing when no such place exists nearby: use the city median.
    for column in DISTANCE_COLUMNS:
        fill_with_group_median(df, column, ["city"])

    # Elevator: tall buildings usually have one, low buildings usually do not.
    is_tall = df["floor_count"] > settings["cleaning"]["elevator_floor_threshold"]
    df["has_elevator"] = df["has_elevator"].astype("boolean").fillna(is_tall).astype(bool)

    # Medians can be x.5; these columns are whole numbers.
    for column in ["floor_count", "build_year", "floor"]:
        df[column] = df[column].round().astype(int)
    return df


def clean(listings: pd.DataFrame, settings: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Full cleaning. Returns (clean table, removed rows with a `removal_reason` column)."""
    df = standardise(listings)
    reason = removal_reason(df, settings)

    removed = df[reason.notna()].copy()
    removed["removal_reason"] = reason[reason.notna()]

    kept = impute(df[reason.isna()], settings)
    return kept, removed


def main() -> None:
    settings = load_settings()
    interim = get_path("interim")
    listings = pd.read_parquet(interim / "listings.parquet")

    kept, removed = clean(listings, settings)

    kept.to_parquet(interim / "listings_clean.parquet", index=False)
    removed.to_csv(interim / "removed_rows.csv", index=False)

    print(f"Listings in:   {len(listings):,}")
    print(f"Removed:       {len(removed):,} ({len(removed) / len(listings):.1%})")
    for text, count in removed["removal_reason"].value_counts().items():
        print(f"   {count:>6,}  {text}")
    print(f"Listings kept: {len(kept):,} -> data/interim/listings_clean.parquet")
    print("Removed rows with reasons -> data/interim/removed_rows.csv")


if __name__ == "__main__":
    main()
