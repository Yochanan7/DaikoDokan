import { useEffect, useRef, useState } from "react";
import { sessionEvents } from "../services/api";
import { currentUser, signIn, signOut } from "./session";
import { AuthContext } from "./useAuth";

export default function AuthProvider({ children }) {
  const [session, setSession] = useState({ loading: true });
  const [attempt, setAttempt] = useState(0);
  const revision = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    let check;
    sessionEvents.addEventListener("check", verify, { signal: controller.signal });

    function verify() {
      if (check) return;
      const requestedRevision = revision.current;
      const isCurrent = () => !controller.signal.aborted && revision.current === requestedRevision;
      check = currentUser(controller.signal)
        .then((user) => {
          if (isCurrent()) setSession((previous) => ({
            user,
            expired: !user && Boolean(previous.user || previous.expired),
          }));
        })
        .catch((error) => {
          if (isCurrent()) {
            setSession((previous) => previous.user ? previous : { error });
          }
        })
        .finally(() => { check = undefined; });
    }
    verify();
    return () => controller.abort();
  }, [attempt]);

  async function login(credentials) {
    const user = await signIn(credentials);
    if (!user) throw new Error("Session unavailable.");
    revision.current += 1;
    setSession({ user });
  }

  async function logout() {
    await signOut();
    revision.current += 1;
    setSession({ user: null });
  }

  function retry() {
    setSession({ loading: true });
    setAttempt((value) => value + 1);
  }

  return (
    <AuthContext.Provider value={{ ...session, login, logout, retry }}>
      {children}
    </AuthContext.Provider>
  );
}
