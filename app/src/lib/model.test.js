// The browser must give the same valuation as Python.
// 20 test flats were exported with their Python predictions (src/export/app_data.py).
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildFeatures, locationEncoding, toPrices } from "./features.js";
import { loadModels, valueFlats } from "./model.js";
import { runScenario } from "./stress.js";

const read = (name) => JSON.parse(readFileSync(`public/data/${name}`, "utf-8"));
const tables = read("valuation.json");
const flats = read("parity_flats.json");
const TOLERANCE = 0.005;                                   // 0.5 %

describe("feature building", () => {
  it("finds the same H3 cell and neighbourhood encoding as Python", () => {
    for (const flat of flats) {
      const { inputs, expected } = flat;
      const encoding = locationEncoding(tables, inputs.city, inputs.latitude, inputs.longitude);
      expect(encoding.cell8).toBe(expected.h3_res8);
      expect(encoding.te8).toBeCloseTo(expected.te_h3_res8, 4);
    }
  });

  it("builds 59 inputs in the training order", () => {
    const { vector, named } = buildFeatures(flats[0].inputs, flats[0].market, tables);
    expect(vector.length).toBe(59);
    expect(vector[tables.columns.indexOf("area_m2")]).toBeCloseTo(flats[0].inputs.area_m2, 3);
    expect(vector[tables.columns.indexOf(`city=${flats[0].inputs.city}`)]).toBe(1);
    expect(named.area_per_room).toBeCloseTo(flats[0].inputs.area_m2 / flats[0].inputs.rooms, 6);
  });

  it("falls back to the city value for a location with no training listings", () => {
    const encoding = locationEncoding(tables, "warszawa", 0.5, 0.5);     // a point in the ocean
    expect(encoding.te8).toBeCloseTo(tables.cities.warszawa.te, 10);
    expect(encoding.listingsInCell).toBe(0);
  });

  it("sorts crossing quantiles and widens the interval by delta", () => {
    const prices = toPrices([0.1, -0.1, 0.0], 0.02, 100);
    expect(prices.q10).toBeCloseTo(100 * Math.exp(-0.12), 8);
    expect(prices.q50).toBeCloseTo(100, 8);
    expect(prices.q90).toBeCloseTo(100 * Math.exp(0.12), 8);
  });
});

describe("ONNX model in JavaScript", () => {
  it("matches the Python prediction for 20 flats within 0.5 %", async () => {
    const sessions = await loadModels(async (name) => readFileSync(`public/models/${name}.onnx`));
    for (const flat of flats) {
      const [result] = await valueFlats(sessions, [flat.inputs], flat.market, tables);
      for (const quantile of ["q10", "q50", "q90"]) {
        const difference = Math.abs(result[quantile] / flat.expected[quantile] - 1);
        expect(difference, `${quantile} of ${flat.inputs.city} flat`).toBeLessThan(TOLERANCE);
      }
    }
  });
});

describe("stress test", () => {
  it("reproduces the Python scenarios", () => {
    const book = read("portfolio.json");
    for (const expected of book.python_check) {
      const result = runScenario(book.loans, expected.price_shock, expected.negotiation_discount);
      expect(result.loans).toBe(expected.loans);
      expect(result.loansAbove80).toBe(expected.loans_above_80);
      expect(result.loansAbove100).toBe(expected.loans_above_100);
      expect(result.shortfall / expected.shortfall_pln).toBeCloseTo(1, 6);
      expect(result.portfolioLtvPct).toBeCloseTo(expected.portfolio_ltv_pct, 6);
      expect(result.bucketPct[3]).toBeCloseTo(expected["bucket_>100%_pct"], 6);
    }
  });
});
