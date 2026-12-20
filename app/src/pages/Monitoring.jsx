// Screen 5: is the data changing, and is the model still accurate?
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Loading, LoadError, TooltipBox } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { number, pct, signedPct } from "../lib/format.js";

const FEATURE_LABELS = {
  area_m2: "Area", rooms: "Rooms", building_age: "Building age", floor: "Floor", centre_distance_km: "Distance to centre",
  poi_count: "Points of interest nearby", te_h3_res8: "Neighbourhood price level", city: "City mix",
  building_type: "Building type", condition: "Condition",
};

export default function Monitoring() {
  const { data, error } = useData("monitoring");
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const { decision, thresholds, psi, performance_by_month: performance, training_months_end: trainEnd } = data.monitoring;
  const months = Object.keys(psi[0]).filter((key) => key !== "feature");
  const psiClass = (value) => (value > thresholds.psi_alert ? "alert" : value > thresholds.psi_warning ? "watch" : "");

  return (
    <>
      <h1>Monitoring</h1>
      <p className="lead">
        A model is trained once but used for months. Two checks run on every new month of data: has the mix of flats
        changed (data drift), and are the valuations still accurate?
      </p>

      <section className={`card banner ${decision.retrain_recommended ? "critical" : "good"}`}>
        <h2 style={{ marginBottom: 6 }}>
          <span className={`pill ${decision.retrain_recommended ? "critical" : "good"}`}>
            {decision.retrain_recommended ? "Retrain recommended" : "No retrain needed"}
          </span>
        </h2>
        {decision.retrain_recommended
          ? decision.reasons.map((reason) => <div key={reason}>{reason}</div>)
          : <div>
              No monitored input has drifted since training (largest PSI {decision.max_psi.toFixed(3)}), and the share of valuations
              within ±10% moved from {pct(decision.reference_ppe10_pct)} in {decision.reference_month} to {pct(decision.latest_ppe10_pct)} in {decision.latest_month}.
            </div>}
        <div className="small muted" style={{ marginTop: 6 }}>
          Rule: retrain if any monitored input has PSI above {thresholds.psi_alert}, or the ±10% share falls by more than {thresholds.ppe10_drop_points} points.
        </div>
      </section>

      <div className="grid cols-2 section">
        <section className="card">
          <h2>Accuracy and range coverage after training</h2>
          <div className="legend" style={{ marginTop: 0 }}>
            <span><i className="swatch" style={{ background: "#f47230" }} />Inside the 80% range</span>
            <span><i className="swatch" style={{ background: "#257de0" }} />Within ±10%</span>
          </div>
          <ResponsiveContainer width="100%" height={250}>
            <LineChart data={performance} margin={{ top: 8, right: 24, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#e8ecf0" vertical={false} />
              <XAxis dataKey="valuation_month" tickLine={false} axisLine={{ stroke: "#c3cbd5" }} padding={{ left: 40, right: 40 }} />
              <YAxis domain={[40, 100]} tickLine={false} axisLine={false} width={40} tickFormatter={(value) => `${value}%`} />
              <ReferenceLine y={80} stroke="#8c97a3" strokeDasharray="4 4" label={{ value: "coverage target 80%", position: "insideTopRight", fontSize: 12, fill: "#5b6672" }} />
              <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
                <TooltipBox title={label} rows={payload.map((item) => [item.name, pct(item.value)])} />) : null} />
              <Line name="Inside the 80% range" dataKey="coverage_pct" stroke="#f47230" strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
              <Line name="Within ±10%" dataKey="ppe10_pct" stroke="#257de0" strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </section>
        <section className="card">
          <h2>By month</h2>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Month</th><th>Listings</th><th>Within ±10%</th><th>Median error</th><th>Bias</th><th>In range</th></tr></thead>
              <tbody>
                {performance.map((row) => (
                  <tr key={row.valuation_month}>
                    <td>{row.valuation_month}</td><td>{number(row.listings)}</td><td>{pct(row.ppe10_pct)}</td>
                    <td>{pct(row.mdape_pct)}</td><td>{signedPct(row.bias_pct, 2)}</td><td>{pct(row.coverage_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="small muted" style={{ marginTop: 12, marginBottom: 0 }}>
            The bias drifts below zero: the model slowly falls behind a rising market. This is the first number to watch.
          </p>
        </section>
      </div>

      <section className="card section">
        <h2>Data drift: PSI by input and month</h2>
        <p className="small muted">
          PSI (Population Stability Index) compares each month's distribution with the training period (up to {trainEnd}).
          Below {thresholds.psi_warning} is stable, {thresholds.psi_warning}–{thresholds.psi_alert} is worth watching, above {thresholds.psi_alert} is a clear shift.
        </p>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Input</th>{months.map((month) => <th key={month}>{month.slice(2)}{month > trainEnd ? " *" : ""}</th>)}</tr></thead>
            <tbody>
              {psi.map((row) => (
                <tr key={row.feature}>
                  <td>{FEATURE_LABELS[row.feature] ?? row.feature}</td>
                  {months.map((month) => (
                    <td key={month}><span className={`psi ${psiClass(row[month])}`}>{row[month].toFixed(3)}{psiClass(row[month]) === "alert" ? " !" : ""}</span></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted" style={{ marginTop: 12, marginBottom: 0 }}>
          * months after training, the ones the rule looks at. The marked value for City mix in February 2024 is a data
          problem found by this check: the source file for that month contains no listings from Łódź. The city price level
          is deliberately not monitored with PSI, because it rises every month by design.
        </p>
      </section>
    </>
  );
}
