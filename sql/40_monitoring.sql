-- 40_monitoring.sql
-- Model performance by month, on months AFTER the training period.
-- Joins the saved predictions (median, q10, q90) with the feature table to get the month.
-- {processed_dir} is replaced by src/monitoring/drift.py.

CREATE OR REPLACE TABLE scored AS
SELECT
    f.valuation_month,
    f.city,
    p.price,
    p.predicted_price,
    p.q10_price,
    p.q90_price,
    (p.predicted_price - p.price) / p.price           AS error_pct,        -- signed
    ABS(p.predicted_price - p.price) / p.price        AS ape                -- absolute
FROM read_parquet('{processed_dir}/predictions_quantile.parquet') p
JOIN read_parquet('{processed_dir}/features.parquet') f USING (id);

CREATE OR REPLACE TABLE performance_by_month AS
SELECT
    valuation_month,
    COUNT(*)                                                            AS listings,
    ROUND(100 * AVG(ape), 2)                                            AS mape_pct,
    ROUND(100 * MEDIAN(ape), 2)                                         AS mdape_pct,
    ROUND(100 * AVG(CASE WHEN ape <= 0.10 THEN 1 ELSE 0 END), 2)        AS ppe10_pct,
    ROUND(100 * AVG(error_pct), 2)                                      AS bias_pct,
    ROUND(100 * AVG(CASE WHEN price BETWEEN q10_price AND q90_price
                         THEN 1 ELSE 0 END), 2)                         AS coverage_pct
FROM scored
GROUP BY valuation_month
ORDER BY valuation_month;

CREATE OR REPLACE TABLE performance_by_month_city AS
SELECT
    valuation_month,
    city,
    COUNT(*)                                                            AS listings,
    ROUND(100 * AVG(CASE WHEN ape <= 0.10 THEN 1 ELSE 0 END), 2)        AS ppe10_pct,
    ROUND(100 * AVG(error_pct), 2)                                      AS bias_pct
FROM scored
GROUP BY valuation_month, city
ORDER BY valuation_month, city;
