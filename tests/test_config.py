"""Checks that settings.yaml is complete and internally consistent."""
from src.config import PROJECT_ROOT, get_path, load_settings


def test_settings_have_required_sections():
    settings = load_settings()
    for key in ["seed", "dataset", "paths", "cities", "cleaning", "split", "stress_test"]:
        assert key in settings, f"missing section: {key}"
    assert settings["seed"] == 42


def test_paths_are_inside_project():
    for name in ["raw", "interim", "processed", "sample", "docs"]:
        assert PROJECT_ROOT in get_path(name).parents


def test_split_months_are_in_time_order():
    # "YYYY-MM" strings sort correctly as plain text
    split = load_settings()["split"]
    assert split["train_end"] < min(split["valid_months"])
    assert max(split["valid_months"]) < min(split["test_months"])


def test_cities_are_unique():
    cities = load_settings()["cities"]
    assert len(cities) == len(set(cities)) == 15
