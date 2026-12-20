-- 30_market_aggregates.sql
-- One row per city and month: the price level of the market.
-- Built from ALL offers visible in a month (the snapshots), not from deduplicated listings.
-- {interim_dir} is replaced by src/features/build_features.py.
--
-- The *_prev columns are what a valuer knows at the start of a month: last month's level.
-- Using last month's level (not the current one) keeps the listing's own price out of
-- its features.

CREATE OR REPLACE TABLE market_monthly AS
WITH sale AS (
    SELECT city,
           snapshot_month,
           COUNT(*)                     AS sale_offers,
           MEDIAN(price / squareMeters) AS median_price_per_m2
    FROM read_parquet('{interim_dir}/sale_snapshots.parquet')
    GROUP BY city, snapshot_month
),
rent AS (
    SELECT city,
           snapshot_month,
           COUNT(*)                     AS rent_offers,
           MEDIAN(price / squareMeters) AS median_rent_per_m2
    FROM read_parquet('{interim_dir}/rent_snapshots.parquet')
    GROUP BY city, snapshot_month
),
joined AS (
    SELECT s.city,
           s.snapshot_month,
           s.sale_offers,
           s.median_price_per_m2,
           r.rent_offers,
           r.median_rent_per_m2,
           -- gross yield = yearly rent / price, in percent
           100.0 * 12 * r.median_rent_per_m2 / s.median_price_per_m2 AS gross_yield_pct
    FROM sale s
    LEFT JOIN rent r USING (city, snapshot_month)   -- rent data starts later than sale data
)
SELECT
    city,
    snapshot_month,
    sale_offers,
    ROUND(median_price_per_m2, 2) AS median_price_per_m2,
    -- price index: first month of the city = 100
    ROUND(100.0 * median_price_per_m2
          / FIRST_VALUE(median_price_per_m2) OVER (PARTITION BY city ORDER BY snapshot_month), 2)
                                  AS price_index,
    rent_offers,
    ROUND(median_rent_per_m2, 2)  AS median_rent_per_m2,
    ROUND(gross_yield_pct, 3)     AS gross_yield_pct,
    -- Last month's price level. The very first month has no previous month, so it uses itself.
    ROUND(COALESCE(LAG(median_price_per_m2) OVER (PARTITION BY city ORDER BY snapshot_month),
                   median_price_per_m2), 2)
                                  AS price_level_prev,
    -- Last month's yield. Before rent data exists, use the first yield we ever observe.
    ROUND(COALESCE(LAG(gross_yield_pct) OVER (PARTITION BY city ORDER BY snapshot_month),
                   FIRST_VALUE(gross_yield_pct IGNORE NULLS) OVER (
                       PARTITION BY city ORDER BY snapshot_month
                       ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)), 3)
                                  AS gross_yield_prev
FROM joined
ORDER BY city, snapshot_month;
