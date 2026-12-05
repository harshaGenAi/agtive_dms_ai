import { useCallback, useEffect, useRef, useState } from "react";
import { getPreferences, updatePreferences } from "../api/features";
import { ApiError, type Preferences } from "../api/types";

/** The saved language, default period and favourite questions. Loads once `enabled` (history is on). */
export function usePreferences(token: string, enabled: boolean, onUnauthorized: () => void) {
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    if (!enabled) return;
    getPreferences(token)
      .then((p) => alive.current && setPrefs(p))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) onUnauthorized();
        // Anything else: the chat works without preferences, so stay quiet.
      });
  }, [token, enabled, onUnauthorized]);

  /** Saves part of the preferences. Resolves with an error message, if any. */
  const save = useCallback(
    async (patch: Partial<Preferences>): Promise<string | null> => {
      setError(null);
      try {
        const next = await updatePreferences(token, patch);
        if (alive.current) setPrefs(next);
        return null;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return null;
        }
        const message = err instanceof Error ? err.message : "Could not save.";
        if (alive.current) setError(message);
        return message;
      }
    },
    [token, onUnauthorized],
  );

  return { prefs, error, save };
}
