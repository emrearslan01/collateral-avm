// Screen 4: what happens to the mortgage book if prices fall?
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Kpi, Loading, LoadError, Segmented, TooltipBox } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { number, pct, plnMillions } from "../lib/format.js";
import { BUCKET_LABELS, runScenario } from "../lib/stress.js";

export default function StressTest() {
  const { data, error } = useData("portfolio", "valuation");
  const [shockPct, setShockPct] = useState(-15);
  const [discountPct, setDiscountPct] = useState(0);
  const [basis, setBasis] = useState("median");

  const loans = data?.portfolio.loans;
  const options = { useQ10: basis === "q10" };
  const today = useMemo(() => loans && runScenario(loans, 0, 0), [loans]);
  const stressed = useMemo(() => loans && runScenario(loans, shockPct / 100, discountPct / 100, options), [loans, shockPct, discountPct, basis]);
  const byCity = useMemo(() => loans && data.portfolio.cities
    .map((city, index) => ({ city, ...runScenario(loans, shockPct / 100, discountPct / 100, { ...options, cityIndex: index }) }))
    .sort((a, b) => b.exposure - a.exposure), [loans, shockPct, discountPct, basis]);

  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const cities = data.valuation.cities;
  const buckets = BUCKET_LABELS.map((label, i) => ({ label: `LTV ${label}`, Today: today.bucketPct[i], Scenario: stressed.bucketPct[i] }));

  return (
    <>
      <h1>Portfolio stress test</h1>
      <p className="lead">
        A book of {number(today.loans)} mortgages, revalued with the model as of {data.portfolio.reporting_month}. The flats are real listings;
        the loans are synthetic. Move the sliders to see how a fall in prices changes loan-to-value (LTV) and the
        uncovered amount.
      </p>

      <section className="card">
        <div className="grid cols-3">
          <label className="field">House-price shock: <strong className="num" style={{ color: "#191919" }}>{shockPct}%</strong>
            <input type="range" min={-40} max={0} step={1} value={shockPct} onChange={(event) => setShockPct(Number(event.target.value))} />
          </label>
          <label className="field">Negotiation discount (asking → sale price): <strong className="num" style={{ color: "#191919" }}>{discountPct}%</strong>
            <input type="range" min={0} max={10} step={1} value={discountPct} onChange={(event) => setDiscountPct(Number(event.target.value))} />
          </label>
          <div className="field">Collateral value used
            <Segmented label="Collateral value used" value={basis} onChange={setBasis}
                       options={[["median", "Estimate (median)"], ["q10", "Cautious (10%)"]]} />
          </div>
        </div>
      </section>

      <div className="grid cols-4 section">
        <Kpi label="Portfolio LTV" value={pct(stressed.portfolioLtvPct)} note={`today: ${pct(today.portfolioLtvPct)}`} />
        <Kpi label="Loans above 80% LTV" value={pct(stressed.loansAbove80Pct)} note={`${number(stressed.loansAbove80)} loans · today: ${pct(today.loansAbove80Pct)}`} />
        <Kpi label="Loans above 100% LTV" value={number(stressed.loansAbove100)} note={`${pct(stressed.loansAbove100Pct)} of loans · today: ${number(today.loansAbove100)}`} />
        <Kpi label="Uncovered amount" value={plnMillions(stressed.shortfall)} note={`balance above collateral value · today: ${plnMillions(today.shortfall)}`} />
      </div>

      <div className="grid cols-2 section">
        <section className="card">
          <h2>Share of loans by LTV band</h2>
          <div className="legend" style={{ marginTop: 0 }}>
            <span><i className="swatch" style={{ background: "#aab3bd" }} />Today</span>
            <span><i className="swatch" style={{ background: "#257de0" }} />Scenario</span>
          </div>
          <ResponsiveContainer width="100%" height={270}>
            <BarChart data={buckets} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2} barCategoryGap="22%">
              <CartesianGrid stroke="#e8ecf0" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: "#c3cbd5" }} />
              <YAxis tickLine={false} axisLine={false} width={40} tickFormatter={(value) => `${value}%`} domain={[0, 100]} />
              <Tooltip cursor={{ fill: "#f1f4f7" }} content={({ active, payload, label }) => active && payload?.length ? (
                <TooltipBox title={label} rows={payload.map((item) => [item.name, pct(item.value)])} />) : null} />
              <Bar dataKey="Today" fill="#aab3bd" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              <Bar dataKey="Scenario" fill="#257de0" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>
            Total exposure {plnMillions(today.exposure)}; {plnMillions(stressed.exposureAbove80)} of it sits in loans above 80% LTV
            in this scenario, {plnMillions(stressed.exposureAbove100)} in loans above 100%.
          </p>
        </section>

        <section className="card">
          <h2>By city, in this scenario</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>City</th><th>Loans</th><th>Exposure</th><th>LTV</th><th>Above 80%</th><th>Uncovered</th></tr></thead>
              <tbody>
                {byCity.map((row) => (
                  <tr key={row.city}>
                    <td>{cities[row.city].label}</td><td>{number(row.loans)}</td><td>{plnMillions(row.exposure)}</td>
                    <td>{pct(row.portfolioLtvPct)}</td><td>{pct(row.loansAbove80Pct)}</td><td>{plnMillions(row.shortfall)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="card section small muted">
        <strong style={{ color: "#191919" }}>How to read this.</strong> Stressed value = model value × (1 − negotiation discount) × (1 + price shock).
        LTV = outstanding balance ÷ stressed value. Uncovered amount = the part of the balance above the stressed value, summed over
        loans. The same shock is applied to every flat; a real stress test would vary it by region and add default probabilities.
        The cautious view uses each flat's 10% value instead of the median.
      </section>
    </>
  );
}
