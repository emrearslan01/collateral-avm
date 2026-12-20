# Sample data

`listings_clean_sample.csv`: 1,000 random rows (seed 42) of `data/interim/listings_clean.parquet`,
the cleaned one-row-per-listing table produced by step 3. It is here so you can look at the
data without running the pipeline. The full data (92,967 listings) is downloaded by
`python -m src.ingest.download`.

Source: [Apartment Prices in Poland](https://www.kaggle.com/datasets/krzysztofjamroz/apartment-prices-in-poland)
by Krzysztof Jamroz (Apache 2.0). Column meanings: [docs/data_dictionary.md](../../docs/data_dictionary.md)
(raw names) and `src/clean/clean.py` (renamed columns).
