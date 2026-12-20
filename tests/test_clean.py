"""Tests for src/clean/clean.py on a small hand-made table."""
import pandas as pd
import pytest

from src.clean.clean import clean
from src.config import load_settings


def make_listing(**changes) -> dict:
    """One valid listing in the format produced by sql/20_dedup_listings.sql."""
    base = {
        "id": "x", "city": "warszawa", "type": "blockOfFlats", "squareMeters": 50.0, "rooms": 2,
        "floor": 2.0, "floorCount": 4.0, "buildYear": 2000.0, "latitude": 52.2, "longitude": 21.0,
        "centreDistance": 3.0, "poiCount": 10, "schoolDistance": 0.3, "clinicDistance": 0.5,
        "postOfficeDistance": 0.4, "kindergartenDistance": 0.2, "restaurantDistance": 0.1,
        "collegeDistance": 1.0, "pharmacyDistance": 0.2, "ownership": "condominium",
        "buildingMaterial": "brick", "condition": None, "hasParkingSpace": False,
        "hasBalcony": True, "hasElevator": False, "hasSecurity": False, "hasStorageRoom": False,
        "first_price": 500000, "last_price": 500000,
    }
    return {**base, **changes}


@pytest.fixture
def result():
    # 200 ordinary flats with prices 400k..599k so that the percentile band is well defined
    rows = [make_listing(id=f"ok{i}", last_price=400000 + i * 1000) for i in range(200)]
    rows += [
        make_listing(id="share", ownership="udział"),
        make_listing(id="tiny", squareMeters=8.0),
        make_listing(id="floor_error", floor=9.0, floorCount=4.0),
        make_listing(id="future", buildYear=2090.0),
        make_listing(id="too_cheap", last_price=50000),
        make_listing(id="too_expensive", last_price=5000000),
        # valid rows with missing values, to test imputation
        make_listing(id="no_year", buildYear=None),
        make_listing(id="no_floor", floor=None),
        make_listing(id="tall_no_elevator_info", floorCount=10.0, floor=5.0, hasElevator=None),
        make_listing(id="no_type", type=None),
    ]
    kept, removed = clean(pd.DataFrame(rows), load_settings())
    return kept.set_index("id"), removed.set_index("id")


def test_every_row_is_either_kept_or_removed_with_a_reason(result):
    kept, removed = result
    assert len(kept) + len(removed) == 210
    assert removed["removal_reason"].notna().all()
    assert set(kept.index).isdisjoint(removed.index)


@pytest.mark.parametrize("listing_id, expected", [
    ("share", "ownership is a share, not a whole flat"),
    ("tiny", "area below minimum"),
    ("floor_error", "floor above number of floors"),
    ("future", "build year in the future"),
    ("too_cheap", "price per m2 below city 1st percentile"),
    ("too_expensive", "price per m2 above city 99th percentile"),
])
def test_bad_rows_are_removed_with_the_right_reason(result, listing_id, expected):
    _, removed = result
    assert removed.loc[listing_id, "removal_reason"] == expected


def test_no_missing_values_after_cleaning(result):
    kept, _ = result
    assert kept.isna().sum().sum() == 0


def test_imputation_sets_flags_and_plausible_values(result):
    kept, _ = result
    assert kept.loc["no_year", "was_missing_build_year"]
    assert kept.loc["no_year", "build_year"] == 2000          # group median
    assert kept.loc["no_floor", "was_missing_floor"]
    assert kept.loc["no_floor", "floor"] <= kept.loc["no_floor", "floor_count"]
    assert not kept.loc["ok100", "was_missing_build_year"]


def test_missing_elevator_follows_building_height(result):
    kept, _ = result
    assert kept.loc["tall_no_elevator_info", "was_missing_has_elevator"]
    assert kept.loc["tall_no_elevator_info", "has_elevator"]


def test_missing_category_becomes_unknown(result):
    kept, _ = result
    assert kept.loc["no_type", "building_type"] == "unknown"
    assert (kept["condition"] == "unknown").all()
