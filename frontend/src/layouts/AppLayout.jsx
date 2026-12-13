import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Store, LayoutDashboard, ChartNoAxesCombined, Package, Boxes, LogOut, ScanBarcode, ScanText, Settings, MoreHorizontal } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { Feedback } from "../components/Feedback";
import { read } from "../services/business";
import { useResource } from "../services/useResource";
import "../styles/layout.css";

const navigation = [
  { name: "Dashboard", path: "/", icon: LayoutDashboard },
  { name: "Record", path: "/record", icon: ScanBarcode },
  { name: "Sales", path: "/sales", icon: ChartNoAxesCombined },
  { name: "Products", path: "/catalog", icon: Boxes },
  { name: "Inventory", path: "/inventory", icon: Package },
  { name: "Invoice Scanner", path: "/invoices", icon: ScanText },
  { name: "Settings", path: "/settings", icon: Settings },
];

const mobileNavigation = [
  { name: "Dashboard", path: "/", icon: LayoutDashboard, end: true },
  { name: "Sale", path: "/record", icon: ScanBarcode },
  { name: "Stock", path: "/inventory", icon: Package },
];

const moreNavigation = navigation.filter(({ path }) =>
  ["/sales", "/catalog", "/invoices", "/settings"].includes(path)
);

export default function AppLayout() {
  const location = useLocation();
  const { user, logout } = useAuth();
  const shops = useResource("shops/", read);
  const [selected, setSelected] = useState(null);
  const shop = shops.data?.find(({ id }) => id === selected) ?? shops.data?.[0];
  const [leaving, setLeaving] = useState(false);
  const [logoutError, setLogoutError] = useState(null);
  const [moreOpenPath, setMoreOpenPath] = useState(null);
  const moreOpen = moreOpenPath === location.pathname;
  const moreActive = moreNavigation.some(({ path }) =>
    location.pathname === path || location.pathname.startsWith(`${path}/`)
  );

  async function leave() {
    setLeaving(true);
    setLogoutError(null);
    try {
      await logout();
    } catch (error) {
      setLogoutError(error);
    } finally {
      setLeaving(false);
    }
  }

  return (
    <div className="app-layout">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="sidebar">
        <div className="brand"><Store size={24} aria-hidden="true" /><span>Daiko Dokan</span></div>
        <nav className="navigation" aria-label="Main navigation">
          {navigation.map(({ name, path, icon: Icon }) => (
            <NavLink key={path} to={path} end={path === "/"} className="nav-link">
              <Icon size={19} aria-hidden="true" /><span>{name}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <nav className="mobile-navigation" aria-label="Mobile navigation">
        {mobileNavigation.map(({ name, path, icon: Icon, end }) => (
          <NavLink key={path} to={path} end={end} className="mobile-nav-link">
            <Icon size={20} aria-hidden="true" /><span>{name}</span>
          </NavLink>
        ))}
        <button
          type="button"
          className={`mobile-nav-link mobile-more-trigger${moreActive ? " active" : ""}`}
          aria-expanded={moreOpen}
          aria-controls="mobile-more-menu"
          aria-current={moreActive ? "page" : undefined}
          onClick={() => setMoreOpenPath(moreOpen ? null : location.pathname)}
        >
          <MoreHorizontal size={20} aria-hidden="true" /><span>More</span>
        </button>
        {moreOpen && (
          <div className="mobile-more-menu" id="mobile-more-menu" aria-label="More pages">
            {moreNavigation.map(({ name, path, icon: Icon }) => (
              <NavLink key={path} to={path} className="mobile-more-link" onClick={() => setMoreOpenPath(null)}>
                <Icon size={19} aria-hidden="true" /><span>{name}</span>
              </NavLink>
            ))}
            <button type="button" className="mobile-more-link" onClick={() => { setMoreOpenPath(null); void leave(); }} disabled={leaving}>
              <LogOut size={19} aria-hidden="true" /><span>{leaving ? "Signing out…" : "Sign out"}</span>
            </button>
          </div>
        )}
      </nav>

      <div className="app-content">
        <header className="app-header">
          {shop ? (
            <label className="shop-switch">Active shop
              <select value={shop.id} onChange={(event) => setSelected(Number(event.target.value))}>
                {shops.data.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}
              </select>
            </label>
          ) : <span>{shops.loading ? "Loading shops…" : "Shop workspace"}</span>}
          <div className="account-actions">
            <span>{user.username}</span>
            <button className="button secondary" type="button" onClick={leave} disabled={leaving}>
              <LogOut size={16} aria-hidden="true" />{leaving ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </header>
        <main className="page-content" id="main-content" tabIndex={-1}>
          <Feedback error={logoutError} />
          <Feedback loading={shops.loading} error={shops.error} retry={shops.refresh} />
          {shops.data && <Outlet context={{ shop, shops: shops.data, setSelected, refreshShops: shops.refresh }} />}
        </main>
      </div>
    </div>
  );
}
