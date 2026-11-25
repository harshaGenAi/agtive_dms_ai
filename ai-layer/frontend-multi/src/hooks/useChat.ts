import { useCallback, useEffect, useRef, useState } from "react";
import { streamChat } from "../api/client";
import { ApiError } from "../api/types";

export type MessageStatus = "streaming" | "checking" | "done" | "error";

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  status: MessageStatus;
  /** Suggested next questions, only on the assistant answer that produced them. */
  followups?: string[];
}

/** The conversation: sends questions, fills the answer in as it streams, supports retry. */
export function useChat(token: string, onUnauthorized: () => void) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);
  const nextId = useRef(1);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const patchLast = (patch: Partial<ChatMessage>) =>
    setMessages((all) => all.map((m, i) => (i === all.length - 1 ? { ...m, ...patch } : m)));

  const ask = useCallback(
    async (question: string) => {
      setBusy(true);
      const assistant: ChatMessage = { id: nextId.current++, role: "assistant", text: "", status: "streaming" };
      setMessages((all) => [...all, assistant]);

      abort.current = new AbortController();
      let shown = "";
      try {
        const result = await streamChat(
          token,
          question,
          sessionId.current,
          {
            onSession: (id) => (sessionId.current = id),
            onToken: (t) => {
              shown += t;
              patchLast({ text: shown, status: "streaming" });
            },
            onFollowups: (questions) => patchLast({ followups: questions }),
            onTool: () => {
              shown = "";
              patchLast({ text: "", status: "checking" });
            },
          },
          abort.current.signal,
        );
        sessionId.current = result.session_id;
        patchLast({ text: result.answer, status: "done" });
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        patchLast({ text: err instanceof Error ? err.message : "Something went wrong.", status: "error" });
      } finally {
        setBusy(false);
      }
    },
    [token, onUnauthorized],
  );

  const send = useCallback(
    (text: string) => {
      const question = text.trim();
      if (!question || busy) return;
      setMessages((all) => [...all, { id: nextId.current++, role: "user", text: question, status: "done" }]);
      void ask(question);
    },
    [ask, busy],
  );

  /** Re-ask the last question after a failure; the failed bubble is replaced. */
  const retry = useCallback(() => {
    if (busy) return;
    const last = [...messages].reverse().find((m) => m.role === "user");
    if (!last) return;
    setMessages((all) => all.slice(0, -1)); // drop the failed answer
    void ask(last.text);
  }, [ask, busy, messages]);

  /** Start a fresh conversation: stops any answer in progress and forgets the history. */
  const reset = useCallback(() => {
    abort.current?.abort();
    sessionId.current = null;
    setMessages([]);
    setBusy(false);
  }, []);

  return { messages, busy, send, retry, reset };
}
