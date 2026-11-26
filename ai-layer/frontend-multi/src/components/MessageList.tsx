import { useEffect, useRef } from "react";
import type { ActionResult, Card, FileRef } from "../api/types";
import { cardKey, type ChatMessage } from "../hooks/useChat";
import { MessageBubble } from "./MessageBubble";

interface Props {
  messages: ChatMessage[];
  busy: boolean;
  onRetry: () => void;
  onConfirm: (card: Card) => Promise<ActionResult>;
  onCancel: (card: Card) => Promise<ActionResult>;
  onApprove: (card: Card) => Promise<ActionResult>;
  onReject: (card: Card) => Promise<ActionResult>;
  onDownload: (file: FileRef) => Promise<string | null>;
}

const NEAR_BOTTOM_PX = 80;

export function MessageList({ messages, busy, onRetry, onConfirm, onCancel, onApprove, onReject, onDownload }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true); // follow new text only while the user is already at the bottom

  useEffect(() => {
    const el = box.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [messages]);

  function onScroll() {
    const el = box.current;
    if (el) stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
  }

  // The newest edit proposal per file: older ones for the same file are shown as replaced.
  const latestProposal = new Map<string, string>();
  for (const m of messages)
    for (const c of m.cards ?? []) if (c.type === "edit_proposal") latestProposal.set(c.file_id, `${m.id}:${cardKey(c)}`);

  return (
    <div className="log" ref={box} onScroll={onScroll} aria-live="polite">
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} onRetry={onRetry} canRetry={!busy} busy={busy} onConfirm={onConfirm} onCancel={onCancel} onApprove={onApprove} onReject={onReject} latestProposal={latestProposal} onDownload={onDownload} />
      ))}
    </div>
  );
}
