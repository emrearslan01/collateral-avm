-- 10_combine_snapshots.sql
-- Stack all monthly CSV files into one table per offer type.
-- The month is not a column in the files: it is taken from the file name,
--   apartments_pl_2023_08.csv  ->  snapshot_month = '2023-08'
-- {raw_dir} is replaced with the real folder by src/ingest/build_listings.py.
-- Values are only typed here, not cleaned (cleaning is step 3).
-- The has* columns hold yes/no in the files; DuckDB reads them as BOOLEAN.

CREATE OR REPLACE TABLE sale_snapshots AS
SELECT
    -- 'YYYY' and 'MM' are the two number groups at the end of the file name
    regexp_extract(filename, '(\d{4})_(\d{2})\.csv$', 1) || '-' ||
    regexp_extract(filename, '(\d{4})_(\d{2})\.csv$', 2)      AS snapshot_month,
    CAST(id AS VARCHAR)                  AS id,
    CAST(city AS VARCHAR)                AS city,
    CAST("type" AS VARCHAR)              AS "type",
    CAST(squareMeters AS DOUBLE)         AS squareMeters,
    CAST(rooms AS INTEGER)               AS rooms,
    CAST(floor AS INTEGER)               AS floor,
    CAST(floorCount AS INTEGER)          AS floorCount,
    CAST(buildYear AS INTEGER)           AS buildYear,
    CAST(latitude AS DOUBLE)             AS latitude,
    CAST(longitude AS DOUBLE)            AS longitude,
    CAST(centreDistance AS DOUBLE)       AS centreDistance,
    CAST(poiCount AS INTEGER)            AS poiCount,
    CAST(schoolDistance AS DOUBLE)       AS schoolDistance,
    CAST(clinicDistance AS DOUBLE)       AS clinicDistance,
    CAST(postOfficeDistance AS DOUBLE)   AS postOfficeDistance,
    CAST(kindergartenDistance AS DOUBLE) AS kindergartenDistance,
    CAST(restaurantDistance AS DOUBLE)   AS restaurantDistance,
    CAST(collegeDistance AS DOUBLE)      AS collegeDistance,
    CAST(pharmacyDistance AS DOUBLE)     AS pharmacyDistance,
    CAST(ownership AS VARCHAR)           AS ownership,
    CAST(buildingMaterial AS VARCHAR)    AS buildingMaterial,
    CAST(condition AS VARCHAR)           AS condition,
    CAST(hasParkingSpace AS BOOLEAN)     AS hasParkingSpace,
    CAST(hasBalcony AS BOOLEAN)          AS hasBalcony,
    CAST(hasElevator AS BOOLEAN)         AS hasElevator,
    CAST(hasSecurity AS BOOLEAN)         AS hasSecurity,
    CAST(hasStorageRoom AS BOOLEAN)      AS hasStorageRoom,
    CAST(price AS BIGINT)                AS price          -- asking price, PLN
FROM read_csv('{raw_dir}/apartments_pl_*.csv', header = true, filename = true);

-- Rent offers have the same columns; price is the monthly rent in PLN.
-- They are only combined here. They are used later for rental yield.
CREATE OR REPLACE TABLE rent_snapshots AS
SELECT
    regexp_extract(filename, '(\d{4})_(\d{2})\.csv$', 1) || '-' ||
    regexp_extract(filename, '(\d{4})_(\d{2})\.csv$', 2)      AS snapshot_month,
    CAST(id AS VARCHAR)                  AS id,
    CAST(city AS VARCHAR)                AS city,
    CAST("type" AS VARCHAR)              AS "type",
    CAST(squareMeters AS DOUBLE)         AS squareMeters,
    CAST(rooms AS INTEGER)               AS rooms,
    CAST(floor AS INTEGER)               AS floor,
    CAST(floorCount AS INTEGER)          AS floorCount,
    CAST(buildYear AS INTEGER)           AS buildYear,
    CAST(latitude AS DOUBLE)             AS latitude,
    CAST(longitude AS DOUBLE)            AS longitude,
    CAST(centreDistance AS DOUBLE)       AS centreDistance,
    CAST(poiCount AS INTEGER)            AS poiCount,
    CAST(schoolDistance AS DOUBLE)       AS schoolDistance,
    CAST(clinicDistance AS DOUBLE)       AS clinicDistance,
    CAST(postOfficeDistance AS DOUBLE)   AS postOfficeDistance,
    CAST(kindergartenDistance AS DOUBLE) AS kindergartenDistance,
    CAST(restaurantDistance AS DOUBLE)   AS restaurantDistance,
    CAST(collegeDistance AS DOUBLE)      AS collegeDistance,
    CAST(pharmacyDistance AS DOUBLE)     AS pharmacyDistance,
    CAST(ownership AS VARCHAR)           AS ownership,
    CAST(buildingMaterial AS VARCHAR)    AS buildingMaterial,
    CAST(condition AS VARCHAR)           AS condition,
    CAST(hasParkingSpace AS BOOLEAN)     AS hasParkingSpace,
    CAST(hasBalcony AS BOOLEAN)          AS hasBalcony,
    CAST(hasElevator AS BOOLEAN)         AS hasElevator,
    CAST(hasSecurity AS BOOLEAN)         AS hasSecurity,
    CAST(hasStorageRoom AS BOOLEAN)      AS hasStorageRoom,
    CAST(price AS BIGINT)                AS price          -- monthly rent, PLN
FROM read_csv('{raw_dir}/apartments_rent_pl_*.csv', header = true, filename = true);
