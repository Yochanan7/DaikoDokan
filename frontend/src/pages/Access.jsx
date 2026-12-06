import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Store } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { register } from "../auth/session";
import { Feedback } from "../components/Feedback";

export default function Access({ registration = false }) {
  const { user, loading, login } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(null);

  if (loading) return <main><Feedback loading /></main>;
  if (user) return <Navigate replace to={location.state?.from || "/"} />;

  async function submit(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError(null);
    try {
      if (registration) {
        await register(fields);
        navigate("/login", { replace: true, state: { registered: true, from: location.state?.from } });
      } else {
        await login(fields);
      }
    } catch (failure) {
      setError(failure);
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="access-page">
      <section className="panel access-panel" aria-labelledby="access-title">
        <div className="brand"><Store aria-hidden="true" /> Daiko Dokan</div>
        <h1 id="access-title">{registration ? "Create account" : "Sign in"}</h1>
        {location.state?.registered && !registration && <Feedback>Account created. You can now sign in.</Feedback>}
        {location.state?.expired && !registration && <Feedback>Your session expired. Sign in to continue.</Feedback>}
        <Feedback error={error} />
        <form className="stack" onSubmit={submit}>
          <label>Username<input name="username" required autoComplete="username" maxLength={150} /></label>
          {registration && <label>Email<input name="email" type="email" autoComplete="email" required /></label>}
          <label>Password<input name={registration ? "password1" : "password"} type="password"
            autoComplete={registration ? "new-password" : "current-password"} required /></label>
          {registration && <label>Confirm password<input name="password2" type="password" autoComplete="new-password" required /></label>}
          <button className="button" disabled={pending}>{pending ? "Please wait…" : registration ? "Create account" : "Sign in"}</button>
        </form>
        <Link className="text-link" to={registration ? "/login" : "/register"} state={{ from: location.state?.from }}>
          {registration ? "Already have an account? Sign in" : "New to Daiko Dokan? Create an account"}
        </Link>
      </section>
    </main>
  );
}
