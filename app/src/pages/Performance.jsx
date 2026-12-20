// Screen 3: how accurate is the model on months it has never seen?
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart,
         Tooltip, XAxis, YAxis } from "recharts";
import { Kpi, Loading, LoadError, Segmented, TooltipBox } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { number, pct, pln, signedPct } from "../lib/format.js";

const ACCENT = "#0f7a5a", CONTEXT = "#bdb5a6";
const SEGMENTS = [["by_price_segment", "Price band"], ["by_area_group", "Area"], ["by_age_group", "Build year"]];

function GroupTable({ rows, firstColumn, labelOf = (group) => group, compact = false }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>{firstColumn}</th>{!compact && <th>Listings</th>}<th>Within ±10%</th><th>Median error</th><th>Bias</th><th>{compact ? "In range" : "Inside 80% range"}</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.group}>
              <td>{labelOf(row.group)}</td>{!compact && <td>{number(row.listings)}</td>}
              <td className={compact ? "" : "cell-bar"}>{!compact && <span className="inline-bar" style={{ width: row.ppe10_pct * 0.8 }} />}{pct(row.ppe10_pct)}</td>
              <td>{pct(row.mdape_pct)}</td><td>{signedPct(row.bias_pct)}</td><td>{pct(row.coverage_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Performance() {
  const { data, error } = useData("metrics", "explain", "valuation");
  const [segment, setSegment] = useState("by_price_segment");
  const [example, setExample] = useState(0);
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const { metrics, explain } = data;
  const cities = data.valuation.cities;
  const final = metrics.models[metrics.models.length - 1];          // the median model used in the app
  const scatter = metrics.scatter.map(([actual, predicted]) => ({ actual, predicted }));
  const limit = 3000;                                                // thousand PLN shown on both axes
  const chosen = explain.examples[example];
  const groups = Object.entries(chosen.groups).map(([group, effect]) => ({ group, effect }));

  return (
    <>
      <h1>Model performance</h1>
      <p className="lead">
        Tested on {number(metrics.test_listings)} listings from {metrics.test_months.join(" and ")}. The model was trained on
        earlier months only and never saw these flats. Errors are measured against asking prices.
      </p>

      <div className="grid cols-4">
        <Kpi label="Within ±10% of the asking price" value={pct(final.ppe10_pct)} note="PPE10, the standard AVM measure" />
        <Kpi label="Within ±20%" value={pct(final.ppe20_pct)} note="PPE20" />
        <Kpi label="Median error" value={pct(final.mdape_pct)} note="MdAPE: half of all valuations are closer" />
        <Kpi label="Inside the 80% range" value={pct(metrics.interval.coverage_pct)} note={`target 80%; average width ${pct(metrics.interval.avg_width_pct, 0)}`} />
      </div>

      <div className="grid cols-2 section">
        <section className="card">
          <h2>Share of valuations within ±10%, by model</h2>
          <ResponsiveContainer width="100%" height={230}>
            <BarChart data={metrics.models} layout="vertical" margin={{ top: 0, right: 48, bottom: 0, left: 0 }} barCategoryGap={8}>
              <XAxis type="number" domain={[0, 70]} hide />
              <YAxis type="category" dataKey="model" width={210} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: "#f1ede3" }} content={({ active, payload }) => active && payload?.length ? (
                <TooltipBox title={payload[0].payload.model} rows={[["Within ±10%", pct(payload[0].payload.ppe10_pct)],
                  ["Median error", pct(payload[0].payload.mdape_pct)], ["Mean error (MAPE)", pct(payload[0].payload.mape_pct)],
                  ["Bias", signedPct(payload[0].payload.bias_pct, 2)]]} />) : null} />
              <Bar dataKey="ppe10_pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {metrics.models.map((row, i) => <Cell key={row.model} fill={i === metrics.models.length - 1 ? ACCENT : CONTEXT} />)}
                <LabelList dataKey="ppe10_pct" position="right" formatter={(value) => pct(value)} fill="#1c1a17" fontSize={13} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>
            The naive rule and the hedonic regression are the baselines a new model has to beat. The green bar is the
            median model used in this app.
          </p>
        </section>

        <section className="card">
          <h2>Estimated value against asking price</h2>
          <ResponsiveContainer width="100%" height={230}>
            <ScatterChart margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
              <CartesianGrid stroke="#e9e3d6" />
              <XAxis type="number" dataKey="actual" domain={[0, limit]} allowDataOverflow tickLine={false} axisLine={{ stroke: "#cfc7b6" }}
                     tickFormatter={number} label={{ value: "asking price, thousand PLN", position: "insideBottom", offset: -10, fontSize: 12, fill: "#6b655b" }} />
              <YAxis type="number" dataKey="predicted" domain={[0, limit]} allowDataOverflow tickLine={false} axisLine={false} width={44} tickFormatter={number} />
              <ReferenceLine segment={[{ x: 0, y: 0 }, { x: limit, y: limit }]} stroke="#6b655b" strokeDasharray="4 4" />
              <Tooltip cursor={false} content={({ active, payload }) => active && payload?.length ? (
                <TooltipBox rows={[["Asking", pln(payload[0].payload.actual * 1000)], ["Estimate", pln(payload[0].payload.predicted * 1000)]]} />) : null} />
              <Scatter data={scatter} fill={ACCENT} fillOpacity={0.35} isAnimationActive={false} shape={(props) => <circle cx={props.cx} cy={props.cy} r={2.5} fill={ACCENT} fillOpacity={0.35} />} />
            </ScatterChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>
            A random sample of {number(scatter.length)} test listings. Points on the dashed line are valued exactly at the asking price.
          </p>
        </section>
      </div>

      <div className="grid cols-2 section">
        <section className="card">
          <h2>Distribution of the error</h2>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={metrics.error_histogram} margin={{ top: 8, right: 8, bottom: 18, left: 0 }} barCategoryGap={2}>
              <CartesianGrid stroke="#e9e3d6" vertical={false} />
              <XAxis dataKey="from" interval={1} tickLine={false} axisLine={{ stroke: "#cfc7b6" }} tickFormatter={(value) => `${value}%`}
                     label={{ value: "estimate vs asking price (band start)", position: "insideBottom", offset: -10, fontSize: 12, fill: "#6b655b" }} />
              <YAxis tickLine={false} axisLine={false} width={40} tickFormatter={(value) => `${value}%`} />
              <Tooltip cursor={{ fill: "#f1ede3" }} content={({ active, payload }) => active && payload?.length ? (
                <TooltipBox title={`${payload[0].payload.from}% to ${payload[0].payload.to}%`} rows={[["Share of flats", pct(payload[0].value)]]} />) : null} />
              <Bar dataKey="share_pct" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                {metrics.error_histogram.map((band) => <Cell key={band.from} fill={band.from >= -10 && band.to <= 10 ? ACCENT : CONTEXT} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>
            Green bands are within ±10%. The average error is {signedPct(final.bias_pct, 2)}: slightly low, because prices kept
            rising after the training period.
          </p>
        </section>

        <section className="card">
          <h2>Where the model is weaker</h2>
          <div style={{ marginBottom: 12 }}><Segmented label="Group by" value={segment} onChange={setSegment} options={SEGMENTS} /></div>
          <GroupTable compact rows={metrics[segment]} firstColumn={SEGMENTS.find(([key]) => key === segment)[1]} />
        </section>
      </div>

      <section className="card section">
        <h2>Accuracy by city</h2>
        <GroupTable rows={[...metrics.by_city].sort((a, b) => b.listings - a.listings)} firstColumn="City" labelOf={(city) => cities[city].label} />
      </section>

      <h1 style={{ marginTop: 32 }}>Explanations</h1>
      <p className="lead">
        SHAP values split each valuation into the contribution of every input. They are computed in Python on a sample
        of 5 000 test listings.
      </p>
      <div className="grid cols-2">
        <section className="card">
          <h2>What matters most overall</h2>
          <ResponsiveContainer width="100%" height={330}>
            <BarChart data={explain.global_importance.slice(0, 12)} layout="vertical" margin={{ top: 0, right: 48, bottom: 0, left: 0 }} barCategoryGap={6}>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="feature" width={180} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fill: "#f1ede3" }} content={({ active, payload }) => active && payload?.length ? (
                <TooltipBox title={payload[0].payload.feature} rows={[["Average effect on value", pct(payload[0].value)]]} />) : null} />
              <Bar dataKey="effect_pct" fill={ACCENT} radius={[0, 4, 4, 0]} isAnimationActive={false}>
                <LabelList dataKey="effect_pct" position="right" formatter={(value) => pct(value)} fill="#1c1a17" fontSize={13} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>Average size of each input's effect on the value, up or down.</p>
        </section>

        <section className="card">
          <h2>One valuation, explained</h2>
          <label className="field" style={{ marginBottom: 12 }}>Example listing
            <select value={example} onChange={(event) => setExample(Number(event.target.value))}>
              {explain.examples.map((item, i) => (
                <option key={item.id} value={i}>{cities[item.city].label}, {item.area_m2} m², {item.rooms} rooms, built {item.build_year}</option>
              ))}
            </select>
          </label>
          <dl className="facts">
            <dt>Typical flat of this size in the city</dt><dd>{pln(chosen.typical_price)}</dd>
            <dt>Model estimate</dt><dd><strong>{pln(chosen.predicted_price)}</strong></dd>
            <dt>Asking price</dt><dd>{pln(chosen.asking_price)}</dd>
          </dl>
          <ResponsiveContainer width="100%" height={210}>
            <BarChart data={groups} layout="vertical" margin={{ top: 12, right: 56, bottom: 0, left: 0 }} barCategoryGap={6}>
              <XAxis type="number" hide domain={[(min) => Math.min(min, -1) * 1.5, (max) => Math.max(max, 1) * 1.5]} />
              <YAxis type="category" dataKey="group" width={170} tickLine={false} axisLine={false} />
              <ReferenceLine x={0} stroke="#9a9282" />
              <Tooltip cursor={{ fill: "#f1ede3" }} content={({ active, payload }) => active && payload?.length ? (
                <TooltipBox title={payload[0].payload.group} rows={[["Effect on value", signedPct(payload[0].value)]]} />) : null} />
              <Bar dataKey="effect" radius={4} isAnimationActive={false}>
                {groups.map((row) => <Cell key={row.group} fill={row.effect >= 0 ? ACCENT : "#b4532a"} />)}
                <LabelList dataKey="effect" position="right" formatter={(value) => signedPct(value)} fill="#1c1a17" fontSize={13} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <p className="small muted" style={{ marginBottom: 0 }}>
            Green raises the value above the typical flat, rust lowers it. Largest single inputs:{" "}
            {chosen.top_features.slice(0, 3).map((item) => `${item.feature} (${signedPct(item.effect_pct)})`).join(", ")}.
          </p>
        </section>
      </div>
    </>
  );
}
