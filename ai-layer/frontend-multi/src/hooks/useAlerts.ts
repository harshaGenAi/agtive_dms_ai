import { useCallback, useEffect, useRef, useState } from "react";
import { dismissAlert, listAlerts, snoozeAlert } from "../api/features";
import { ApiError, type Alert } from "../api/types";

const EVERY_MS = 5 * 60 * 1000;

/**
 * Proactive alerts. Fetched when `active` turns on and then every few minutes while the tab is visible.
 * The call is heavy on the server, so a panel that is not on screen does not poll.
 */
export function useAlerts(token: string, active: boolean, onUnauthorized: () => void) {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  const inFlight = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const refresh = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    try {
      const list = await listAlerts(token);
      if (alive.current) {
        setAlerts(list);
        setError(null);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onUnauthorized();
      if (alive.current) setError(err instanceof Error ? err.message : "Could not load the alerts.");
    } finally {
      inFlight.current = false;
    }
  }, [token, onUnauthorized]);

  useEffect(() => {
    if (!active) return;
    void refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, EVERY_MS);
    const onVisible = () => document.visibilityState === "visible" && void refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [active, refresh]);

  /** Hides a rule for a while. The alert leaves the list at once; a failure puts it back and returns the message. */
  const hide = useCallback(
    async (ruleId: string, days: number | "dismiss"): Promise<string | null> => {
      const before = alerts;
      setAlerts((all) => all.filter((a) => a.rule_id !== ruleId));
      try {
        if (days === "dismiss") await dismissAlert(token, ruleId);
        else await snoozeAlert(token, ruleId, days);
        return null;
      } catch (err) {
        if (alive.current) setAlerts(before);
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return null;
        }
        return err instanceof Error ? err.message : "Could not hide the alert.";
      }
    },
    [alerts, token, onUnauthorized],
  );

  return { alerts, error, refresh, hide };
}
