import { NavLink, Outlet } from "react-router-dom";
import {
  Store,
  LayoutDashboard,
  ChartNoAxesCombined,
  Package,
} from "lucide-react";

import "../styles/layout.css";

// Define navigation in one place to simplify maintenance.
const navigation = [
  { name: "Dashboard", path: "/", icon: LayoutDashboard },
  { name: "Sales", path: "/sales", icon: ChartNoAxesCombined },
  { name: "Inventory", path: "/inventory", icon: Package },
];

export default function AppLayout() {
  return (
    <div className="app-layout">
      {/* Persistent navigation across all application pages. */}
      <aside className="sidebar">
        <div className="brand">
          <Store size={24} />
          <span>Daiko Dokan</span>
        </div>

        <nav className="navigation" aria-label="Main navigation">
          {navigation.map(({ name, path, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                isActive ? "nav-link active" : "nav-link"
              }
            >
              <Icon size={20} aria-hidden="true" />
              <span>{name}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="app-content">
        <header className="app-header">
          Business overview
        </header>

        {/* React Router renders the selected page here. */}
        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}