// Screen 6: what this project is, how it works and where its limits are.
import { Loading, LoadError } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { number, pct } from "../lib/format.js";

const REPO = "https://github.com/emrearslan01/collateral-avm";

export default function About() {
  const { data, error } = useData("metrics");
  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;
  const models = data.metrics.models;
  const final = models[models.length - 1];

  return (
    <>
      <h1>About this project</h1>
      <p className="lead">
        Kestrel Bank is a fictional bank. This is a portfolio project by Yunus Emre Arslan that follows one question
        from raw data to a working tool: <em>what is the flat behind each mortgage worth today, and how sure are we?</em>
      </p>

      <div className="grid cols-2">
        <section className="card">
          <h2>Why a bank needs this</h2>
          <p>A mortgage is secured by a flat. If the borrower stops paying, the bank sells the flat, so its value decides how much the bank can lose.
             Sending a valuer to every flat every year is too expensive. An automated valuation model (AVM) revalues the whole book each month.</p>
          <p style={{ marginBottom: 0 }}>The key ratio is loan-to-value (LTV): loan balance ÷ flat value. When prices fall, LTV rises, and loans above 80% or 100% need attention.</p>
        </section>
        <section className="card">
          <h2>How it works</h2>
          <ol style={{ margin: 0, paddingLeft: 20 }}>
            <li>195,568 monthly listing rows are combined and deduplicated into 92,967 flats (SQL in DuckDB).</li>
            <li>Impossible and extreme rows are removed; missing values are filled and flagged.</li>
            <li>Features: size, age, floor, amenities, and the price level of the neighbourhood (H3 hexagons).</li>
            <li>The model predicts a flat's value relative to its city's price level last month, so it keeps working when prices rise.</li>
            <li>Three LightGBM models give a cautious, a median and an optimistic value; the range is calibrated to hold 80% of cases.</li>
            <li>The models are exported to ONNX and run in your browser. A test checks that the browser gives the same values as Python.</li>
          </ol>
        </section>
      </div>

      <section className="card section">
        <h2>Architecture</h2>
        <div className="flow">
          {[["Kaggle CSVs", "11 monthly snapshots"], ["DuckDB SQL", "combine, deduplicate"], ["Clean + features", "H3, target encoding"],
            ["LightGBM", "q10 / q50 / q90"], ["ONNX + JSON", "exported files"], ["This app", "runs in the browser"]].map(([title, note], i) => (
            <div className="flow-step" key={title}>
              <div className="flow-box"><strong>{title}</strong><span>{note}</span></div>
              {i < 5 && <span className="flow-arrow" aria-hidden="true">→</span>}
            </div>
          ))}
        </div>
        <p className="small muted" style={{ margin: "12px 0 0" }}>
          A Python pipeline produces files; a static site reads them. No server, no database.
          Full diagrams: <a href={`${REPO}/blob/main/docs/architecture.md`}>docs/architecture.md</a> ·
          Model card: <a href={`${REPO}/blob/main/docs/model_card.md`}>docs/model_card.md</a>
        </p>
      </section>

      <section className="card section">
        <h2>Results on unseen months ({number(data.metrics.test_listings)} listings)</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Model</th><th>Within ±10%</th><th>Within ±20%</th><th>Median error</th><th>Mean error</th></tr></thead>
            <tbody>
              {models.map((row) => (
                <tr key={row.model} className={row === final ? "highlight" : ""}>
                  <td>{row.model}</td><td>{pct(row.ppe10_pct)}</td><td>{pct(row.ppe20_pct)}</td><td>{pct(row.mdape_pct)}</td><td>{pct(row.mape_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid cols-2 section">
        <section className="card">
          <h2>Limits you should know</h2>
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            <li><strong>Asking prices, not sale prices.</strong> Flats usually sell for a few percent less. The stress test has a slider for this.</li>
            <li><strong>Eleven months of data</strong> (August 2023 – June 2024), all in a rising market. The model has never seen a downturn.</li>
            <li><strong>The loans are synthetic.</strong> Only the flats are real.</li>
            <li><strong>No photos or text.</strong> Renovation standard, view and layout are mostly invisible to the model.</li>
            <li><strong>In this app</strong>, distances to schools and shops are neighbourhood medians, not measured for your exact address.</li>
            <li>It is weakest for luxury flats, old tenements and small cities. See Model performance.</li>
          </ul>
        </section>
        <section className="card">
          <h2>Built with</h2>
          <p>Python 3.12, DuckDB, pandas, scikit-learn, LightGBM, Optuna, SHAP, MLflow, H3 · ONNX Runtime Web, React, Vite, Recharts, Leaflet · pytest, Vitest, GitHub Actions.</p>
          <p>Data: <a href="https://www.kaggle.com/datasets/krzysztofjamroz/apartment-prices-in-poland">Apartment Prices in Poland</a> (Kaggle, Apache 2.0). Map tiles © OpenStreetMap contributors.</p>
          <p style={{ marginBottom: 0 }}>
            Code, tests and step-by-step notes: <a href={REPO}>github.com/emrearslan01/collateral-avm</a>
          </p>
        </section>
      </div>
    </>
  );
}
