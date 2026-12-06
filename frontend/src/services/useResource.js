import { useEffect, useState } from "react";

export function useResource(key, load) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    load(key, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, revision, data });
      })
      .catch((error) => {
        if (!controller.signal.aborted) setResult({ key, revision, error });
      });
    return () => controller.abort();
  }, [key, load, revision]);

  const current = result?.key === key ? result : null;
  const loading = Boolean(key && current?.revision !== revision);
  return { data: current?.data, error: loading ? null : current?.error, loading, refresh: () => setRevision((value) => value + 1) };
}
