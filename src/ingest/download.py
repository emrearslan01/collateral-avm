"""Download the Kaggle dataset "Apartment Prices in Poland" into data/raw/.

Run from the project root:
    python -m src.ingest.download            # download (skips if files are already there)
    python -m src.ingest.download --force    # download again

The dataset is public, so we call Kaggle's public download endpoint with `requests`.
No Kaggle account or API key is needed, which also keeps GitHub Actions simple.
"""
import argparse
import zipfile

import requests

from src.config import get_path, load_settings


def download_zip(url: str, zip_path) -> None:
    """Stream the zip file to disk in chunks (does not load it all into memory)."""
    print(f"Downloading {url}")
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()  # stop with a clear error on 4xx/5xx
        with open(zip_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1 MB
                f.write(chunk)
    print(f"Saved {zip_path.name} ({zip_path.stat().st_size / 1e6:.1f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download raw apartment listings.")
    parser.add_argument("--force", action="store_true", help="download even if files exist")
    args = parser.parse_args()

    settings = load_settings()
    raw_dir = get_path("raw")
    raw_dir.mkdir(parents=True, exist_ok=True)

    existing = sorted(raw_dir.glob("*.csv"))
    if existing and not args.force:
        print(f"{len(existing)} CSV files already in {raw_dir} - nothing to do (use --force).")
        return

    zip_path = raw_dir / "archive.zip"
    download_zip(settings["dataset"]["download_url"], zip_path)

    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(raw_dir)
    zip_path.unlink()  # the CSVs are enough; remove the zip

    sale_files = sorted(raw_dir.glob(settings["dataset"]["sale_file_pattern"]))
    rent_files = sorted(raw_dir.glob(settings["dataset"]["rent_file_pattern"]))
    print(f"Extracted {len(sale_files)} sale files and {len(rent_files)} rent files:")
    for path in sale_files + rent_files:
        print(f"  {path.name}")


if __name__ == "__main__":
    main()
