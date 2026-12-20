-- 20_dedup_listings.sql
-- One row per listing (id). The same offer appears in many monthly snapshots;
-- if we modelled on snapshots, the same flat would be in train AND test (data leakage).
--
-- Key = id. Checked on the real data: id is unique inside each month and never changes city.
-- Sellers edit offers over time, so for the flat's attributes we keep the LAST snapshot
-- (the latest correction), and we keep the price history as first/last price.
--
-- arg_max(x, snapshot_month) = "value of x in the row with the latest snapshot_month".
-- 'YYYY-MM' text sorts in time order, so min/max on it work as first/last month.

CREATE OR REPLACE TABLE listings AS
WITH price_steps AS (
    -- For every snapshot: did the price differ from the same listing's previous snapshot?
    SELECT
        *,
        LAG(price) OVER (PARTITION BY id ORDER BY snapshot_month) AS previous_price
    FROM sale_snapshots
),
per_listing AS (
    SELECT
        id,
        -- listing history
        MIN(snapshot_month)                              AS first_seen_month,
        MAX(snapshot_month)                              AS last_seen_month,
        COUNT(*)                                         AS months_listed,
        arg_min(price, snapshot_month)                   AS first_price,
        arg_max(price, snapshot_month)                   AS last_price,
        COUNT(*) FILTER (WHERE price <> previous_price)  AS n_price_changes,
        -- attributes as of the last snapshot
        arg_max(city, snapshot_month)                    AS city,
        arg_max("type", snapshot_month)                  AS "type",
        arg_max(squareMeters, snapshot_month)            AS squareMeters,
        arg_max(rooms, snapshot_month)                   AS rooms,
        arg_max(floor, snapshot_month)                   AS floor,
        arg_max(floorCount, snapshot_month)              AS floorCount,
        arg_max(buildYear, snapshot_month)               AS buildYear,
        arg_max(latitude, snapshot_month)                AS latitude,
        arg_max(longitude, snapshot_month)               AS longitude,
        arg_max(centreDistance, snapshot_month)          AS centreDistance,
        arg_max(poiCount, snapshot_month)                AS poiCount,
        arg_max(schoolDistance, snapshot_month)          AS schoolDistance,
        arg_max(clinicDistance, snapshot_month)          AS clinicDistance,
        arg_max(postOfficeDistance, snapshot_month)      AS postOfficeDistance,
        arg_max(kindergartenDistance, snapshot_month)    AS kindergartenDistance,
        arg_max(restaurantDistance, snapshot_month)      AS restaurantDistance,
        arg_max(collegeDistance, snapshot_month)         AS collegeDistance,
        arg_max(pharmacyDistance, snapshot_month)        AS pharmacyDistance,
        arg_max(ownership, snapshot_month)               AS ownership,
        arg_max(buildingMaterial, snapshot_month)        AS buildingMaterial,
        arg_max(condition, snapshot_month)               AS condition,
        arg_max(hasParkingSpace, snapshot_month)         AS hasParkingSpace,
        arg_max(hasBalcony, snapshot_month)              AS hasBalcony,
        arg_max(hasElevator, snapshot_month)             AS hasElevator,
        arg_max(hasSecurity, snapshot_month)             AS hasSecurity,
        arg_max(hasStorageRoom, snapshot_month)          AS hasStorageRoom
    FROM price_steps
    GROUP BY id
),
with_history AS (
    SELECT
        *,
        ROUND(100.0 * (last_price - first_price) / first_price, 2) AS price_change_pct,
        -- A gap = the listing disappeared for a month and came back:
        -- it was seen in fewer months than the span from first to last month.
        months_listed < date_diff('month',
                                  strptime(first_seen_month, '%Y-%m'),
                                  strptime(last_seen_month,  '%Y-%m')) + 1 AS has_listing_gap,
        -- Fingerprint of the physical flat. Different ids can describe the same flat
        -- (relisting, several agencies) or identical flats in one new building.
        -- We do NOT merge on it (that would delete real flats); we keep it so the
        -- train/test split can put all ids of one probable property on the same side.
        md5(concat_ws('|',
                      city,
                      CAST(ROUND(latitude, 4)  AS VARCHAR),   -- 4 decimals is about 10 m
                      CAST(ROUND(longitude, 4) AS VARCHAR),
                      CAST(squareMeters AS VARCHAR),
                      CAST(rooms AS VARCHAR),
                      COALESCE(CAST(floor AS VARCHAR), 'NA'))) AS property_key
    FROM per_listing
)
SELECT
    id,
    property_key,
    COUNT(*) OVER (PARTITION BY property_key) AS ids_sharing_property_key,
    first_seen_month,
    last_seen_month,
    months_listed,
    has_listing_gap,
    first_price,
    last_price,
    price_change_pct,
    n_price_changes,
    city, "type", squareMeters, rooms, floor, floorCount, buildYear,
    latitude, longitude, centreDistance, poiCount,
    schoolDistance, clinicDistance, postOfficeDistance, kindergartenDistance,
    restaurantDistance, collegeDistance, pharmacyDistance,
    ownership, buildingMaterial, condition,
    hasParkingSpace, hasBalcony, hasElevator, hasSecurity, hasStorageRoom
FROM with_history
ORDER BY id;
