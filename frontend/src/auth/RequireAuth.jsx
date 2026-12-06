import { useState } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./useAuth";
import { Feedback } from "../components/Feedback";

function NoBusinessAccess({ logout }) {
  const [state, setState] = useState({});

  async function leave() {
    setState({ pending: true });
    try {
      await logout();
    } catch (error) {
      setState({ error });
    }
  }

  return (
    <main className="stack">
      <h1>Business access unavailable</h1>
      <p>This account does not have shop owner or administrator access.</p>
      <Feedback error={state.error} />
      <button className="button self-start" type="button" onClick={leave} disabled={state.pending}>Sign out</button>
    </main>
  );
}

export default function RequireAuth() {
  const { user, loading, error, expired, retry, logout } = useAuth();
  const location = useLocation();
  if (loading) return <main><Feedback loading /></main>;
  if (error) return <main><Feedback error={error} retry={retry} /></main>;
  if (!user) return <Navigate to="/login" replace state={{ from: location, expired }} />;
  if (!user.canAccessBusiness) return <NoBusinessAccess logout={logout} />;
  return <Outlet />;
}
