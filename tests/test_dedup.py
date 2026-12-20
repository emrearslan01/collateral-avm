"""Tests for sql/10_combine_snapshots.sql and sql/20_dedup_listings.sql.

The raw Kaggle files are not in git, so the tests build tiny fake monthly CSVs
in a temporary folder and run the real SQL on them.
"""
import duckdb
import pandas as pd
import pytest

from src.config import get_path
from src.ingest.build_listings import build_listings

# One complete raw row; each test row overrides only what it needs.
BASE_ROW = {
    "id": "a", "city": "warszawa", "type": "blockOfFlats", "squareMeters": 50.0, "rooms": 2.0,
    "floor": 3.0, "floorCount": 5.0, "buildYear": 2000.0, "latitude": 52.2000, "longitude": 21.0000,
    "centreDistance": 3.0, "poiCount": 10.0, "schoolDistance": 0.3, "clinicDistance": 0.5,
    "postOfficeDistance": 0.4, "kindergartenDistance": 0.2, "restaurantDistance": 0.1,
    "collegeDistance": 1.0, "pharmacyDistance": 0.2, "ownership": "condominium",
    "buildingMaterial": "brick", "condition": "", "hasParkingSpace": "no", "hasBalcony": "yes",
    "hasElevator": "no", "hasSecurity": "no", "hasStorageRoom": "no", "price": 500000,
}


def row(**changes) -> dict:
    return {**BASE_ROW, **changes}


def write_month(folder, file_name, rows) -> None:
    pd.DataFrame(rows).to_csv(folder / file_name, index=False)


@pytest.fixture
def listings(tmp_path) -> pd.DataFrame:
    """Three sale months and one rent month -> the deduplicated listings table."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    # "a": listed 3 months, price cut 500k -> 450k, area corrected in the last month
    # "b": listed in month 1 and 3 only (gap), price unchanged
    # "c": one month only; same city/coordinates/area/rooms/floor as "d" (different id)
    write_month(raw_dir, "apartments_pl_2024_01.csv", [
        row(id="a", price=500000),
        row(id="b", latitude=52.3, price=700000),
    ])
    write_month(raw_dir, "apartments_pl_2024_02.csv", [
        row(id="a", price=480000),
        row(id="c", latitude=52.4, price=600000),
    ])
    write_month(raw_dir, "apartments_pl_2024_03.csv", [
        row(id="a", price=450000, squareMeters=51.0),
        row(id="b", latitude=52.3, price=700000),
        row(id="d", latitude=52.4, price=610000),
    ])
    write_month(raw_dir, "apartments_rent_pl_2024_01.csv", [row(id="r", price=3000)])

    con = build_listings(raw_dir, tmp_path / "interim")
    return con.execute("SELECT * FROM listings").df().set_index("id")


def test_one_row_per_id(listings):
    assert listings.index.is_unique
    assert sorted(listings.index) == ["a", "b", "c", "d"]


def test_first_and_last_month_and_price(listings):
    a = listings.loc["a"]
    assert (a["first_seen_month"], a["last_seen_month"]) == ("2024-01", "2024-03")
    assert a["months_listed"] == 3
    assert (a["first_price"], a["last_price"]) == (500000, 450000)
    assert a["price_change_pct"] == -10.0
    assert a["n_price_changes"] == 2


def test_attributes_come_from_last_snapshot(listings):
    assert listings.loc["a", "squareMeters"] == 51.0


def test_gap_flag(listings):
    assert listings.loc["b", "months_listed"] == 2
    assert bool(listings.loc["b", "has_listing_gap"]) is True
    assert bool(listings.loc["a", "has_listing_gap"]) is False


def test_same_fingerprint_shares_property_key_but_is_not_merged(listings):
    assert listings.loc["c", "property_key"] == listings.loc["d", "property_key"]
    assert listings.loc["c", "ids_sharing_property_key"] == 2
    assert listings.loc["a", "property_key"] != listings.loc["b", "property_key"]
    assert listings.loc["b", "ids_sharing_property_key"] == 1


def test_parquet_files_are_written(tmp_path, listings):
    for table in ["sale_snapshots", "rent_snapshots", "listings"]:
        assert (tmp_path / "interim" / f"{table}.parquet").exists()


def test_real_listings_have_no_duplicate_ids():
    """Runs on the real output if it has been built; skipped otherwise (e.g. in CI)."""
    parquet_file = get_path("interim") / "listings.parquet"
    if not parquet_file.exists():
        pytest.skip("data/interim/listings.parquet not built")
    rows, ids = duckdb.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT id) FROM '{parquet_file.as_posix()}'"
    ).fetchone()
    assert rows == ids > 0
