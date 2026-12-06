import { errorMessage } from "../services/api";

export function Feedback({ loading, error, retry, children }) {
  if (loading) return <p className="feedback" role="status">Loading…</p>;
  if (error) {
    return (
      <div className="feedback error" role="alert">
        <p>{errorMessage(error)}</p>
        {retry && <button type="button" className="button secondary" onClick={retry}>Try again</button>}
      </div>
    );
  }
  if (children) return <p className="feedback" role="status">{children}</p>;
  return null;
}
