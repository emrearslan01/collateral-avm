// Builds the 59 model inputs for one flat, exactly as the Python pipeline does
// (src/features/build_features.py and src/models/common.py -> model_matrix).
// Pure functions, no browser APIs: the same code runs in the unit test.
import { cellToParent, latLngToCell } from "h3-js";

// te = (sum + m * parent) / (count + m). A cell that is not in the table has
// sum = 0 and count = 0, so it simply gets its parent's value.
function smoothed(table, cell, parentValue, m) {
  const [sum, count] = table[cell] ?? [0, 0];
  return (sum + m * parentValue) / (count + m);
}

// Target encoding of a location: city -> district (H3 res 7) -> neighbourhood (H3 res 8).
export function locationEncoding(tables, city, latitude, longitude) {
  const cell8 = latLngToCell(latitude, longitude, tables.h3_resolution);
  const cell7 = cellToParent(cell8, tables.h3_parent_resolution);
  const teCity = tables.cities[city].te;
  const te7 = smoothed(tables.te_res7, cell7, teCity, tables.te_smoothing);
  const te8 = smoothed(tables.te_res8, cell8, te7, tables.te_smoothing);
  const listingsInCell = (tables.te_res8[cell8] ?? [0, 0])[1];
  return { cell8, cell7, teCity, te7, te8, listingsInCell };
}

// Distances to school, shops, ... : the user cannot know them, so we take the median of the
// listings in the same hexagon, or the city median when the hexagon has no listings.
export function surroundingsFor(tables, city, latitude, longitude) {
  const cell8 = latLngToCell(latitude, longitude, tables.h3_resolution);
  const values = tables.cell_surroundings[cell8] ?? tables.cities[city].surroundings;
  const result = {};
  tables.surroundings.forEach((name, i) => { result[name] = values[i]; });
  return { values: result, fromCell: cell8 in tables.cell_surroundings };
}

// flat   : raw inputs (see RAW_INPUTS in src/export/app_data.py)
// market : { price_level, gross_yield, valuation_year }
// flat.overrides (optional) replaces computed values, e.g. { te_h3_res8: ... }
// Returns { vector: Float32Array(59), named: {column: value}, baselinePrice, encoding }
export function buildFeatures(flat, market, tables) {
  const encoding = locationEncoding(tables, flat.city, flat.latitude, flat.longitude);
  const named = {
    ...flat,
    area_per_room: flat.area_m2 / flat.rooms,
    building_age: Math.max(0, market.valuation_year - flat.build_year),
    floor_ratio: flat.floor / flat.floor_count,
    is_top_floor: flat.floor === flat.floor_count,
    is_lowest_floor: flat.floor === 1,
    te_h3_res8: encoding.te8,
    te_h3_res7: encoding.te7,
    te_city: encoding.teCity,
    gross_yield_prev: market.gross_yield,
    // Optional replacements of final values, used by the what-if comparison in the app
    ...(flat.overrides ?? {}),
  };

  // Same column order as in training: numbers, then 0/1 flags, then one-hot categories.
  const vector = new Float32Array(tables.columns.length);
  tables.columns.forEach((column, i) => {
    if (column.includes("=")) {
      const [name, value] = column.split("=");
      vector[i] = flat[name] === value ? 1 : 0;
    } else {
      vector[i] = Number(named[column]);          // true/false become 1/0
    }
  });
  if (vector.some(Number.isNaN)) throw new Error("A model input is missing");

  // What a typical flat of this size costs in this city
  const baselinePrice = flat.area_m2 * market.price_level;
  return { vector, named, baselinePrice, encoding };
}

// Model outputs (log scale, relative to the baseline) -> prices in PLN.
// The three models are trained separately, so they are sorted first (they can cross in
// rare cases); then the calibrated interval is widened by delta on both ends.
export function toPrices(rawQuantiles, delta, baselinePrice) {
  const [low, median, high] = [...rawQuantiles].sort((a, b) => a - b);
  return {
    q10: Math.exp(low - delta) * baselinePrice,
    q50: Math.exp(median) * baselinePrice,
    q90: Math.exp(high + delta) * baselinePrice,
  };
}
