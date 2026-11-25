import { useCallback, useState } from "react";
import { login } from "../api/client";
import type { Session } from "../api/types";

export type Panel = Session & { id: string; email: string };

export interface Credentials {
  email: string;
  password: string;
}

const KEY = "agtive.multi.sessions";

function restore(): Panel[] {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter((p) => p && typeof p.id === "string" && typeof p.accessToken === "string") : [];
  } catch {
    return [];
  }
}

function persist(panels: Panel[]): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(panels));
  } catch {
    /* storage blocked: panels just will not survive a reload */
  }
}

/** The logged-in users. Tokens are kept in sessionStorage; passwords are never stored. */
export function useSessions() {
  const [panels, setPanels] = useState<Panel[]>(restore);

  const append = useCallback((fresh: Panel[]) => {
    setPanels((all) => {
      const next = [...all, ...fresh];
      persist(next);
      return next;
    });
  }, []);

  const add = useCallback(
    async (email: string, password: string) => {
      const session = await login(email, password); // throws on a bad login; the form shows it
      append([{ ...session, id: crypto.randomUUID(), email }]);
    },
    [append],
  );

  /** Logs several users in at once. Panels are added in the order given; returns the emails that failed. */
  const addMany = useCallback(
    async (creds: Credentials[]): Promise<string[]> => {
      const results = await Promise.allSettled(creds.map((c) => login(c.email, c.password)));
      const fresh: Panel[] = [];
      const failed: string[] = [];
      results.forEach((r, i) => {
        if (r.status === "fulfilled") fresh.push({ ...r.value, id: crypto.randomUUID(), email: creds[i].email });
        else failed.push(creds[i].email);
      });
      append(fresh);
      return failed;
    },
    [append],
  );

  const remove = useCallback((id: string) => {
    setPanels((all) => {
      const next = all.filter((p) => p.id !== id);
      persist(next);
      return next;
    });
  }, []);

  const clear = useCallback(() => {
    persist([]);
    setPanels([]);
  }, []);

  return { panels, add, addMany, remove, clear };
}
