"""Load config/settings.yaml and resolve project folders.

Every script imports from here so that paths and thresholds are defined once.
pathlib is used everywhere so the same code works on Windows and Linux.
"""
from pathlib import Path

import yaml

# src/config.py -> parent is src/, parent of that is the project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SETTINGS_FILE = PROJECT_ROOT / "config" / "settings.yaml"


def load_settings() -> dict:
    """Read settings.yaml into a plain dictionary."""
    with open(SETTINGS_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_path(name: str) -> Path:
    """Return an absolute folder path from the `paths` section, e.g. get_path("raw")."""
    relative = load_settings()["paths"][name]
    return PROJECT_ROOT / relative
