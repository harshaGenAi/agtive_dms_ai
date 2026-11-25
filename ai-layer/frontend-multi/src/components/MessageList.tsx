import { useEffect, useRef } from "react";
import type { ActionResult, Card, FileRef } from "../api/types";
import type { ChatMessage } from "../hooks/useChat";
import { MessageBubble } from "./MessageBubble";

interface Props {
  messages: ChatMessage[];
  busy: boolean;
  onRetry: () => void;
  onConfirm: (card: Card) => Promise<ActionResult>;
  onCancel: (card: Card) => Promise<ActionResult>;
  onDownload: (file: FileRef) => Promise<string | null>;
}

const NEAR_BOTTOM_PX = 80;

export function MessageList({ messages, busy, onRetry, onConfirm, onCancel, onDownload }: Props) {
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

  return (
    <div className="log" ref={box} onScroll={onScroll} aria-live="polite">
      {messages.map((m) => (
        <MessageBubble key={m.id} message={m} onRetry={onRetry} canRetry={!busy} busy={busy} onConfirm={onConfirm} onCancel={onCancel} onDownload={onDownload} />
      ))}
    </div>
  );
}
