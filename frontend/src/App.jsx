import { BrowserRouter, Routes, Route, Outlet } from "react-router-dom";
import AuthProvider from "./auth/AuthProvider";
import RequireAuth from "./auth/RequireAuth";
import AppLayout from "./layouts/AppLayout";
import Access from "./pages/Access";
import Catalog from "./pages/Catalog";
import Dashboard from "./pages/Dashboard";
import Sales from "./pages/Sales";
import Record from "./pages/Record";
import Settings from "./pages/Settings";
import PublicReceipt from "./pages/PublicReceipt";
import Inventory from "./pages/Inventory";
import Invoices from "./pages/Invoices";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="receipt" element={<PublicReceipt />} />
        <Route element={<AuthProvider><Outlet /></AuthProvider>}>
          <Route path="login" element={<Access key="login" />} />
          <Route path="register" element={<Access key="register" registration />} />
          <Route element={<RequireAuth />}>
            <Route element={<AppLayout />}>
              <Route index element={<Dashboard />} />
              <Route path="record" element={<Record />} />
              <Route path="sales" element={<Sales />} />
              <Route path="settings" element={<Settings />} />
              <Route path="catalog" element={<Catalog />} />
              <Route path="inventory" element={<Inventory />} />
              <Route path="invoices" element={<Invoices />} />
              <Route path="*" element={<h1>Page not found</h1>} />
            </Route>
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
