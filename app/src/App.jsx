import { NavLink, Route, Routes } from "react-router-dom";
import Valuation from "./pages/Valuation.jsx";
import MarketMap from "./pages/MarketMap.jsx";
import Performance from "./pages/Performance.jsx";
import StressTest from "./pages/StressTest.jsx";
import Monitoring from "./pages/Monitoring.jsx";
import About from "./pages/About.jsx";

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
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-name">Kestrel Bank</span>
            <span className="brand-sub">Mortgage Collateral AVM</span>
            <span className="demo-tag">Portfolio project · fictional bank</span>
          </div>
          <nav className="nav" aria-label="Main">
            {PAGES.map(([path, label]) => (
              <NavLink key={path} to={path} end={path === "/"}>{label}</NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="page">
        <Routes>
          {PAGES.map(([path, , Page]) => <Route key={path} path={path} element={<Page />} />)}
        </Routes>
      </main>
      <footer className="footer">
        Asking prices from public listings (Kaggle, Apache 2.0), August 2023 – June 2024. Not transaction
        prices and not a formal valuation. The model runs in your browser; nothing you enter is sent anywhere.
      </footer>
    </>
  );
}
