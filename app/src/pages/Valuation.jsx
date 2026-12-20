// Screen 1: value one apartment in the browser.
import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { Loading, LoadError } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { surroundingsFor } from "../lib/features.js";
import { pct, pln, plnRounded, signedPct } from "../lib/format.js";
import { loadModels, valueFlats } from "../lib/model.js";

const LABELS = {
  building_type: { apartmentBuilding: "Apartment building", blockOfFlats: "Block of flats", tenement: "Tenement (old town house)", unknown: "Not stated" },
  building_material: { brick: "Brick", concreteSlab: "Concrete slab", unknown: "Not stated" },
  condition: { low: "Needs renovation", premium: "Premium finish", unknown: "Standard / not stated" },
  ownership: { condominium: "Full ownership", cooperative: "Cooperative" },
};
const AMENITIES = [["has_elevator", "Elevator"], ["has_balcony", "Balcony"], ["has_parking", "Parking space"],
                   ["has_storage", "Storage room"], ["has_security", "Security"]];

// What-if groups: which inputs are swapped for the city-typical value.
const GROUPS = [
  ["Neighbourhood", "location"],
  ["Size and rooms", ["area_m2", "rooms"]],
  ["Building", ["build_year", "building_type", "building_material", "ownership"]],
  ["Floor", ["floor", "floor_count"]],
  ["Condition and amenities", ["condition", ...AMENITIES.map(([key]) => key)]],
];

function typicalFlat(tables, city) {
  const info = tables.cities[city];
  return { city, latitude: info.centre[0], longitude: info.centre[1], ...info.typical };
}

// Adds the inputs the user does not type: neighbourhood medians and "nothing was missing" flags.
function completeFlat(form, tables) {
  const surroundings = surroundingsFor(tables, form.city, form.latitude, form.longitude);
  return {
    flat: { ...form, ...surroundings.values,
            was_missing_floor: false, was_missing_build_year: false, was_missing_has_elevator: false },
    surroundingsFromCell: surroundings.fromCell,
  };
}

// The flat itself + one variant per group, in which that group takes the city-typical value.
function whatIfVariants(flat, tables) {
  const info = tables.cities[flat.city];
  return GROUPS.map(([, inputs]) => {
    if (inputs === "location") {
      const citySurroundings = Object.fromEntries(tables.surroundings.map((name, i) => [name, info.surroundings[i]]));
      return { ...flat, ...citySurroundings, overrides: { te_h3_res8: info.te, te_h3_res7: info.te } };
    }
    return { ...flat, ...Object.fromEntries(inputs.map((name) => [name, info.typical[name]])) };
  });
}

function PickLocation({ onPick }) {
  useMapEvents({ click: (event) => onPick(event.latlng.lat, event.latlng.lng) });
  return null;
}

function FlyTo({ centre }) {
  const map = useMap();
  useEffect(() => { map.setView(centre, 12); }, [centre[0], centre[1]]);
  return null;
}

function NumberField({ label, value, onChange, min, max, step = 1 }) {
  return (
    <label className="field">{label}
      <input type="number" value={value} min={min} max={max} step={step}
             onChange={(event) => onChange(event.target.value === "" ? "" : Number(event.target.value))} />
    </label>
  );
}

function validate(form) {
  const problems = [];
  if (!(form.area_m2 >= 15 && form.area_m2 <= 200)) problems.push("Area must be between 15 and 200 m².");
  if (!(form.rooms >= 1 && form.rooms <= 6)) problems.push("Rooms must be between 1 and 6.");
  if (!(form.floor_count >= 1 && form.floor_count <= 30)) problems.push("Floors in building must be between 1 and 30.");
  if (!(form.floor >= 1 && form.floor <= form.floor_count)) problems.push("Floor must be between 1 and the number of floors (1 = lowest floor).");
  if (!(form.build_year >= 1850 && form.build_year <= 2024)) problems.push("Build year must be between 1850 and 2024.");
  return problems;
}

function EffectBars({ effects }) {
  const scale = Math.max(10, ...effects.map(([, value]) => Math.abs(value)));
  return (
    <div>
      {effects.map(([label, value]) => (
        <div className="effect-row" key={label}>
          <span>{label}</span>
          <div className="effect-track" title={`${label}: ${signedPct(value)}`}>
            <div className="effect-bar" style={{
              background: value >= 0 ? "#257de0" : "#c9403f",
              left: value >= 0 ? "50%" : `${50 - (50 * Math.abs(value)) / scale}%`,
              width: `${(50 * Math.abs(value)) / scale}%` }} />
            <div className="effect-axis" />
          </div>
          <span className="effect-value">{signedPct(value)}</span>
        </div>
      ))}
    </div>
  );
}

export default function Valuation() {
  const { data, error } = useData("valuation");
  const [form, setForm] = useState(null);
  const [loan, setLoan] = useState(400000);
  const [sessions, setSessions] = useState(null);
  const [result, setResult] = useState(null);
  const [modelError, setModelError] = useState(null);
  const tables = data?.valuation;

  useEffect(() => { if (tables && !form) setForm(typicalFlat(tables, "warszawa")); }, [tables]);

  // Download the three model files once (about 11 MB, 2 MB compressed)
  useEffect(() => {
    loadModels(async (name) => {
      const response = await fetch(`${import.meta.env.BASE_URL}models/${name}.onnx`);
      if (!response.ok) throw new Error(`Could not load model ${name}`);
      return new Uint8Array(await response.arrayBuffer());
    }).then(setSessions).catch(setModelError);
  }, []);

  const problems = useMemo(() => (form ? validate(form) : []), [form]);

  // Re-value whenever an input changes
  useEffect(() => {
    if (!sessions || !tables || !form || problems.length) return;
    let active = true;
    const info = tables.cities[form.city];
    const market = { price_level: info.price_level, gross_yield: info.gross_yield, valuation_year: tables.valuation_year };
    const { flat, surroundingsFromCell } = completeFlat(form, tables);
    valueFlats(sessions, [flat, ...whatIfVariants(flat, tables)], market, tables).then(([main, ...variants]) => {
      if (!active) return;
      const perM2 = main.q50 / flat.area_m2;
      setResult({
        ...main, perM2, surroundingsFromCell,
        effects: GROUPS.map(([label, inputs], i) => {
          const variantArea = Array.isArray(inputs) && inputs.includes("area_m2") ? info.typical.area_m2 : flat.area_m2;
          return [label, 100 * (perM2 / (variants[i].q50 / variantArea) - 1)];
        }),
      });
    }).catch(setModelError);
    return () => { active = false; };
  }, [sessions, tables, form, problems.length]);

  if (error || modelError) return <LoadError error={error || modelError} />;
  if (!tables || !form) return <Loading />;

  const info = tables.cities[form.city];
  const set = (name) => (value) => setForm({ ...form, [name]: value });
  const cityNames = Object.keys(tables.cities).sort((a, b) => tables.cities[a].label.localeCompare(tables.cities[b].label, "pl"));
  const support = result?.encoding.listingsInCell ?? 0;
  const ltv = result && loan > 0 ? { median: (100 * loan) / result.q50, cautious: (100 * loan) / result.q10 } : null;
  const ltvStatus = (value) => (value <= 80 ? ["good", "within 80%"] : value <= 100 ? ["warning", "above 80%"] : ["critical", "above 100%"]);
  const span = result ? result.q90 - result.q10 : 1;

  return (
    <>
      <h1>Value an apartment</h1>
      <p className="lead">
        Describe a flat and get an estimated market value with an 80% range. The estimate comes from a gradient-boosting
        model trained on 54,704 listings in 15 Polish cities. It runs entirely in this browser tab.
      </p>

      <div className="grid cols-form">
        <section className="card" aria-label="Apartment details">
          <h2>1. Location</h2>
          <div className="fields" style={{ marginBottom: 12 }}>
            <label className="field">City
              <select value={form.city} onChange={(event) => setForm(typicalFlat(tables, event.target.value))}>
                {cityNames.map((city) => <option key={city} value={city}>{tables.cities[city].label}</option>)}
              </select>
            </label>
          </div>
          <MapContainer className="map small" center={info.centre} zoom={12} scrollWheelZoom={false}>
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                       attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
            <FlyTo centre={info.centre} />
            <PickLocation onPick={(latitude, longitude) => setForm({ ...form, latitude, longitude })} />
            <CircleMarker center={[form.latitude, form.longitude]} radius={9}
                          pathOptions={{ color: "#fff", weight: 2, fillColor: "#0f2a47", fillOpacity: 1 }} />
          </MapContainer>
          <p className="small muted" style={{ marginTop: 8 }}>
            Click the map to move the flat. Position: {form.latitude.toFixed(4)}, {form.longitude.toFixed(4)}.
          </p>

          <h2 style={{ marginTop: 18 }}>2. The flat</h2>
          <div className="fields">
            <NumberField label="Area (m²)" value={form.area_m2} onChange={set("area_m2")} min={15} max={200} step={0.5} />
            <NumberField label="Rooms" value={form.rooms} onChange={set("rooms")} min={1} max={6} />
            <NumberField label="Build year" value={form.build_year} onChange={set("build_year")} min={1850} max={2024} />
            <NumberField label="Floor (1 = lowest)" value={form.floor} onChange={set("floor")} min={1} max={30} />
            <NumberField label="Floors in building" value={form.floor_count} onChange={set("floor_count")} min={1} max={30} />
            {Object.entries(LABELS).map(([name, options]) => (
              <label className="field" key={name}>
                {{ building_type: "Building type", building_material: "Material", condition: "Condition", ownership: "Ownership" }[name]}
                <select value={form[name]} onChange={(event) => set(name)(event.target.value)}>
                  {Object.entries(options).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
              </label>
            ))}
          </div>
          <div className="checks">
            {AMENITIES.map(([name, label]) => (
              <label key={name}><input type="checkbox" checked={form[name]} onChange={(event) => set(name)(event.target.checked)} />{label}</label>
            ))}
          </div>
          {problems.length > 0 && (
            <div className="error small" role="alert" style={{ marginTop: 12 }}>
              {problems.map((problem) => <div key={problem}>{problem}</div>)}
            </div>
          )}
        </section>

        <div className="grid">
          <section className="card" aria-live="polite" aria-label="Valuation result">
            <h2>Estimated market value</h2>
            {!sessions || !result ? <Loading text={sessions ? "Valuing…" : "Loading the model (about 2 MB)…"} /> : (
              <>
                <div className="hero-value">{plnRounded(result.q50)}</div>
                <div className="muted">{pln(result.perM2)} per m² · price level of {info.label}, June 2024</div>

                <div className="range-track" role="img"
                     aria-label={`80% range from ${plnRounded(result.q10)} to ${plnRounded(result.q90)}`}>
                  <div className="range-fill" style={{ left: 0, right: 0 }} />
                  <div className="range-median" style={{ left: `${(100 * (result.q50 - result.q10)) / span}%` }} />
                </div>
                <div className="range-labels num">
                  <span>{plnRounded(result.q10)}<br /><span className="muted">cautious (10%)</span></span>
                  <span style={{ textAlign: "right" }}>{plnRounded(result.q90)}<br /><span className="muted">optimistic (90%)</span></span>
                </div>
                <p className="small muted" style={{ marginTop: 12 }}>
                  8 out of 10 similar flats are advertised inside this range. Range width: {pct((100 * span) / result.q50, 0)} of the value.
                </p>

                <dl className="facts">
                  <dt>Typical flat of this size in {info.label}</dt><dd>{plnRounded(result.baselinePrice)}</dd>
                  <dt>This flat compared with it</dt><dd>{signedPct(100 * (result.q50 / result.baselinePrice - 1))}</dd>
                  <dt>Training listings in this neighbourhood (hexagon)</dt><dd>{support}</dd>
                </dl>
                <div style={{ marginTop: 10 }}>
                  {support >= 20 ? <span className="pill good">Well-covered neighbourhood</span>
                    : support >= 5 ? <span className="pill warning">Few listings nearby</span>
                    : <span className="pill serious">No local data: district or city average used</span>}
                </div>
              </>
            )}
          </section>

          {result && (
            <section className="card">
              <h2>Loan-to-value check</h2>
              <div className="fields" style={{ gridTemplateColumns: "minmax(0, 1fr)" }}>
                <NumberField label="Requested loan (PLN)" value={loan} onChange={setLoan} min={0} step={10000} />
              </div>
              {ltv && (
                <dl className="facts" style={{ marginTop: 12 }}>
                  <dt>LTV on the estimated value</dt>
                  <dd>{pct(ltv.median)} <span className={`pill ${ltvStatus(ltv.median)[0]}`}>{ltvStatus(ltv.median)[1]}</span></dd>
                  <dt>LTV on the cautious value</dt>
                  <dd>{pct(ltv.cautious)} <span className={`pill ${ltvStatus(ltv.cautious)[0]}`}>{ltvStatus(ltv.cautious)[1]}</span></dd>
                </dl>
              )}
              <p className="small muted" style={{ marginTop: 10, marginBottom: 0 }}>
                LTV = loan ÷ collateral value. Banks treat loans above 80% as higher risk.
              </p>
            </section>
          )}
        </div>
      </div>

      {result && (
        <section className="card section">
          <h2>What moves this value</h2>
          <p className="small muted">
            Each bar answers: how does the value per m² change compared with the same flat having the typical{" "}
            {info.label} value for that group? Blue raises the value, red lowers it.
          </p>
          <EffectBars effects={result.effects} />
          <p className="small muted" style={{ marginTop: 12, marginBottom: 0 }}>
            This is a what-if comparison computed in your browser, not an exact attribution, so the bars do not add up.
            Exact SHAP explanations for real listings are on the Model performance page.
            {" "}Distances to schools, shops and the centre are {result.surroundingsFromCell
              ? "medians of the listings in the same hexagon." : "city medians, because this hexagon has no listings."}
          </p>
        </section>
      )}
    </>
  );
}
