import type { ChatMessage } from "../hooks/useChat";

/**
 * The position of each finished answer among the messages the server stored (user and assistant, from 0).
 * The server stores a question and its answer together, only when the answer succeeded, so a failed turn
 * (an error bubble and the question before it) does not count. Keyed by the message id.
 */
export function storedIndexes(messages: ChatMessage[]): Map<number, number> {
  const out = new Map<number, number>();
  let stored = 0;
  messages.forEach((m, i) => {
    if (m.role !== "assistant" || m.status !== "done" || messages[i - 1]?.role !== "user") return;
    out.set(m.id, stored + 1);
    stored += 2;
  });
  return out;
}
