// Screen 2: asking prices by neighbourhood (H3 hexagons) and by month.
import { useEffect, useMemo, useState } from "react";
import { cellToBoundary } from "h3-js";
import { MapContainer, Polygon, TileLayer, Tooltip as MapTooltip, useMap } from "react-leaflet";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Kpi, Loading, LoadError, Segmented, TooltipBox } from "../components/Common.jsx";
import { useData } from "../lib/data.js";
import { number, pct, pln, signedPct } from "../lib/format.js";

// One hue, light to dark = low to high
const SEQUENTIAL = ["#b6d5f8", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"];
// Two hues around a neutral grey = below / above the city median
const DIVERGING = ["#1b64be", "#84b9f3", "#d3d7db", "#e89a9a", "#c9403f"];
const DIVERGING_LIMITS = [-15, -5, 5, 15];

function FitBounds({ bounds }) {
  const map = useMap();
  useEffect(() => { map.fitBounds(bounds); }, [JSON.stringify(bounds)]);
  return null;
}

// Four limits that split the values into five equally filled classes
function quintiles(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return [0.2, 0.4, 0.6, 0.8].map((share) => sorted[Math.floor(share * (sorted.length - 1))]);
}
const classOf = (value, limits) => limits.filter((limit) => value > limit).length;

export default function MarketMap() {
  const { data, error } = useData("map", "market", "valuation");
  const [city, setCity] = useState("warszawa");
  const [metric, setMetric] = useState("price");

  const cells = useMemo(() => (data ? data.map.cells.filter((cell) => cell[1] === city)
    .map(([id, , listings, price, vsCity, area, year]) => ({ id, listings, price, vsCity, area, year,
                                                               boundary: cellToBoundary(id) })) : []), [data, city]);
  const limits = useMemo(() => (metric === "price" ? quintiles(cells.map((cell) => cell.price)) : DIVERGING_LIMITS), [cells, metric]);

  if (error) return <LoadError error={error} />;
  if (!data) return <Loading />;

  const cities = data.valuation.cities;
  const cityNames = Object.keys(cities).sort((a, b) => cities[a].label.localeCompare(cities[b].label, "pl"));
  const colours = metric === "price" ? SEQUENTIAL : DIVERGING;
  const history = data.market.filter((row) => row.city === city);
  const first = history[0], last = history[history.length - 1];
  const legendLabels = metric === "price"
    ? [`up to ${number(limits[0])}`, ...limits.slice(0, 3).map((limit, i) => `${number(limit)}–${number(limits[i + 1])}`), `over ${number(limits[3])}`]
    : ["more than 15% below", "5–15% below", "within ±5%", "5–15% above", "more than 15% above"];

  return (
    <>
      <h1>Market map</h1>
      <p className="lead">
        Median asking price per m² in each neighbourhood. A neighbourhood is an H3 hexagon of about 0.7 km²;
        only hexagons with at least {data.map.min_listings} listings are shown.
      </p>
      <div className="toolbar">
        <label className="field">City
          <select value={city} onChange={(event) => setCity(event.target.value)}>
            {cityNames.map((name) => <option key={name} value={name}>{cities[name].label}</option>)}
          </select>
        </label>
        <Segmented label="Colour by" value={metric} onChange={setMetric}
                   options={[["price", "Price per m²"], ["vsCity", "Compared with city median"]]} />
      </div>

      <div className="grid cols-map">
        <div>
          <MapContainer className="map" bounds={cities[city].bounds} scrollWheelZoom>
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" opacity={0.75}
                       attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' />
            <FitBounds bounds={cities[city].bounds} />
            {cells.map((cell) => (
              <Polygon key={`${cell.id}-${metric}`} positions={cell.boundary}
                       pathOptions={{ color: "#ffffff", weight: 1, fillOpacity: 0.78,
                                      fillColor: colours[classOf(metric === "price" ? cell.price : cell.vsCity, limits)] }}>
                <MapTooltip sticky>
                  <strong>{pln(cell.price)} per m²</strong><br />
                  {signedPct(cell.vsCity)} vs city median<br />
                  {cell.listings} listings · median {cell.area} m², built {cell.year}
                </MapTooltip>
              </Polygon>
            ))}
          </MapContainer>
          <div className="legend" aria-label="Map legend">
            <span>{metric === "price" ? "PLN per m²:" : "Versus city median:"}</span>
            {colours.map((colour, i) => (
              <span key={colour}><i className="swatch" style={{ background: colour }} />{legendLabels[i]}</span>
            ))}
          </div>
        </div>

        <div className="grid">
          <div className="grid cols-2">
            <Kpi label={`Median price per m², ${last.snapshot_month}`} value={number(last.median_price_per_m2)}
                 note={`${signedPct(last.price_index - 100)} since ${first.snapshot_month}`} />
            <Kpi label="Gross rental yield" value={pct(last.gross_yield_pct)} note="12 × median rent ÷ median price" />
          </div>
          <section className="card">
            <h2>Median asking price per m², {cities[city].label}</h2>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={history} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#e8ecf0" vertical={false} />
                <XAxis dataKey="snapshot_month" tickLine={false} axisLine={{ stroke: "#c3cbd5" }} minTickGap={24} />
                <YAxis domain={["auto", "auto"]} tickLine={false} axisLine={false} width={52} tickFormatter={number} />
                <Tooltip content={({ active, payload, label }) => active && payload?.length ? (
                  <TooltipBox title={label} rows={[["PLN per m²", number(payload[0].value)],
                                                    ["Index (Aug 2023 = 100)", payload[0].payload.price_index.toFixed(1)]]} />) : null} />
                <Line type="monotone" dataKey="median_price_per_m2" stroke="#257de0" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
            <p className="small muted" style={{ marginBottom: 0 }}>
              Prices rose in every city during the 11 months of data. The model therefore predicts a flat's value
              relative to its city's level in the previous month.
            </p>
          </section>
          <section className="card">
            <h2>All cities, {last.snapshot_month}</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th>City</th><th>PLN per m²</th><th>Since Aug 2023</th><th>Yield</th></tr></thead>
                <tbody>
                  {cityNames.map((name) => {
                    const rows = data.market.filter((row) => row.city === name);
                    const latest = rows[rows.length - 1];
                    return (
                      <tr key={name} className={name === city ? "highlight" : ""}>
                        <td>{cities[name].label}</td><td>{number(latest.median_price_per_m2)}</td>
                        <td>{signedPct(latest.price_index - 100)}</td><td>{pct(latest.gross_yield_pct)}</td>
                      </tr>);
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
