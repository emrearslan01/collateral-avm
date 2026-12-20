// Portfolio stress test, the same arithmetic as src/portfolio/stress_test.py (run_scenario).
// A loan is [city index, outstanding balance, AVM value, AVM q10].
export const BUCKET_LABELS = ["<60%", "60-80%", "80-100%", ">100%"];

export function runScenario(loans, priceShock, negotiationDiscount, { useQ10 = false, cityIndex = null } = {}) {
  let count = 0, exposure = 0, collateral = 0, ltvSum = 0;
  let above80 = 0, above100 = 0, exposureAbove80 = 0, exposureAbove100 = 0, shortfall = 0;
  const buckets = [0, 0, 0, 0];

  for (const [city, balance, value, q10] of loans) {
    if (cityIndex !== null && city !== cityIndex) continue;
    const stressedValue = (useQ10 ? q10 : value) * (1 - negotiationDiscount) * (1 + priceShock);
    const ltv = balance / stressedValue;
    count += 1; exposure += balance; collateral += stressedValue; ltvSum += ltv;
    if (ltv > 0.8) { above80 += 1; exposureAbove80 += balance; }
    if (ltv > 1.0) { above100 += 1; exposureAbove100 += balance; }
    shortfall += Math.max(0, balance - stressedValue);
    buckets[ltv <= 0.6 ? 0 : ltv <= 0.8 ? 1 : ltv <= 1.0 ? 2 : 3] += 1;
  }
  return {
    loans: count,
    exposure,
    meanLtvPct: (100 * ltvSum) / count,
    portfolioLtvPct: (100 * exposure) / collateral,     // total balance / total collateral value
    loansAbove80: above80,
    loansAbove80Pct: (100 * above80) / count,
    exposureAbove80,
    loansAbove100: above100,
    loansAbove100Pct: (100 * above100) / count,
    exposureAbove100,
    shortfall,
    bucketPct: buckets.map((n) => (100 * n) / count),
  };
}
