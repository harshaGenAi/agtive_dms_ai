import { useCallback, useEffect, useRef, useState } from "react";
import { deleteConversation, listConversations } from "../api/features";
import { ApiError, type ConversationSummary } from "../api/types";

const PAGE = 20;

/**
 * The past chats of this user. The first request also tells whether the service keeps history at all:
 * a 503 means it does not, and every history-dependent action is then hidden (`available === false`).
 */
export function useConversations(token: string, onUnauthorized: () => void) {
  const [available, setAvailable] = useState<boolean | null>(null); // null = not known yet
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [more, setMore] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const load = useCallback(
    async (offset: number) => {
      setLoading(true);
      setError(null);
      try {
        const page = await listConversations(token, PAGE, offset);
        if (!alive.current) return;
        setAvailable(true);
        setItems((all) => (offset === 0 ? page : [...all, ...page.filter((p) => !all.some((a) => a.id === p.id))]));
        setMore(page.length === PAGE);
      } catch (err) {
        if (!alive.current) return;
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        if (err instanceof ApiError && err.status === 503) setAvailable(false);
        else {
          setAvailable((a) => a ?? true); // a hiccup is not "history is off"
          setError(err instanceof Error ? err.message : "Could not load the chats.");
        }
      } finally {
        if (alive.current) setLoading(false);
      }
    },
    [token, onUnauthorized],
  );

  // Probe once at start so the answer actions know whether to show.
  useEffect(() => {
    void load(0);
  }, [load]);

  const refresh = useCallback(() => load(0), [load]);
  const loadMore = useCallback(() => load(items.length), [load, items.length]);

  const remove = useCallback(
    async (id: string): Promise<string | null> => {
      try {
        await deleteConversation(token, id);
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) return err instanceof Error ? err.message : "Could not delete the chat.";
      }
      if (alive.current) setItems((all) => all.filter((c) => c.id !== id));
      return null;
    },
    [token],
  );

  return { available, items, more, loading, error, refresh, loadMore, remove };
}
