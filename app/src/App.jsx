import { NavLink, Route, Routes } from "react-router-dom";
import Valuation from "./pages/Valuation.jsx";
import MarketMap from "./pages/MarketMap.jsx";
import Performance from "./pages/Performance.jsx";
import StressTest from "./pages/StressTest.jsx";
import Monitoring from "./pages/Monitoring.jsx";
import About from "./pages/About.jsx";

// path, menu label, page
const PAGES = [
  ["/", "Value an apartment", Valuation],
  ["/map", "Market map", MarketMap],
  ["/performance", "Model performance", Performance],
  ["/stress", "Portfolio stress test", StressTest],
  ["/monitoring", "Monitoring", Monitoring],
  ["/about", "About", About],
];

export default function App() {
  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">K</span>
          <div>
            <div className="brand-name">Kestrel Bank</div>
            <div className="brand-sub">Collateral valuation</div>
          </div>
        </div>
        <nav className="nav" aria-label="Main">
          {PAGES.map(([path, label], i) => (
            <NavLink key={path} to={path} end={path === "/"}>
              <span className="nav-number">{String(i + 1).padStart(2, "0")}</span>{label}
            </NavLink>
          ))}
        </nav>
        <div className="rail-note">
          Portfolio project. Kestrel Bank is fictional; the flats are real public listings.
        </div>
      </aside>

      <div className="content">
        <main className="page">
          <Routes>
            {PAGES.map(([path, , Page]) => <Route key={path} path={path} element={<Page />} />)}
          </Routes>
        </main>
        <footer className="footer">
          Asking prices from public listings (Kaggle, Apache 2.0), August 2023 – June 2024. Not transaction
          prices and not a formal valuation. The model runs in your browser; nothing you enter is sent anywhere.
        </footer>
      </div>
    </div>
  );
}
