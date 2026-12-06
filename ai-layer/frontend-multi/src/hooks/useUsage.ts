import { useEffect, useState } from "react";
import { myUsage } from "../api/features";
import { ApiError, type Usage } from "../api/types";

/** The user's own token use. Fetched each time `active` turns on (the panel is open), so the numbers are current. */
export function useUsage(token: string, active: boolean, onUnauthorized: () => void) {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!active) return;
    const ctl = new AbortController();
    myUsage(token, ctl.signal)
      .then((u) => {
        setUsage(u);
        setError(null);
      })
      .catch((err) => {
        if (ctl.signal.aborted) return;
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        setError(err instanceof Error ? err.message : "Could not load your usage.");
      });
    return () => ctl.abort();
  }, [token, active, onUnauthorized]);

  return { usage, error };
}
