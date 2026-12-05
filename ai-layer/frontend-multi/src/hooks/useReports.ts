import { useCallback, useEffect, useRef, useState } from "react";
import { deleteReport, listReports, runReport } from "../api/features";
import { ApiError, type ReportRun, type ReportSummary } from "../api/types";

/** Saved reports: list, run (fresh data, no model) and delete. Only loads once `enabled` (history is on). */
export function useReports(token: string, enabled: boolean, onUnauthorized: () => void) {
  const [items, setItems] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState<string | null>(null);
  const [run, setRun] = useState<ReportRun | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const fail = useCallback(
    (err: unknown, fallback: string) => {
      if (err instanceof ApiError && err.status === 401) return onUnauthorized();
      if (alive.current) setError(err instanceof Error ? err.message : fallback);
    },
    [onUnauthorized],
  );

  const refresh = useCallback(async () => {
    if (!enabled) return;
    setLoading(true);
    setError(null);
    try {
      const list = await listReports(token);
      if (alive.current) setItems(list);
    } catch (err) {
      fail(err, "Could not load the reports.");
    } finally {
      if (alive.current) setLoading(false);
    }
  }, [token, enabled, fail]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const start = useCallback(
    async (id: string) => {
      setRunning(id);
      setError(null);
      try {
        const result = await runReport(token, id);
        if (alive.current) setRun(result);
        void refresh(); // last_run_at changed
      } catch (err) {
        fail(err, "Could not run the report.");
      } finally {
        if (alive.current) setRunning(null);
      }
    },
    [token, refresh, fail],
  );

  const remove = useCallback(
    async (id: string) => {
      try {
        await deleteReport(token, id);
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) return fail(err, "Could not delete the report.");
      }
      if (alive.current) setItems((all) => all.filter((r) => r.id !== id));
    },
    [token, fail],
  );

  return { items, loading, error, running, run, closeRun: () => setRun(null), refresh, start, remove };
}
