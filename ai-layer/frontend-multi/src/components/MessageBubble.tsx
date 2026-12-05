import type { ActionResult, Card, FileRef } from "../api/types";
import { cardKey, type ChatMessage } from "../hooks/useChat";
import { CardView } from "./ConfirmCard";
import { FileChip } from "./FileChip";
import { AnswerActions } from "./AnswerActions";
import { BlockList } from "./blocks/BlockList";
import { Markdown } from "./Markdown";

interface Props {
  message: ChatMessage;
  onRetry: () => void;
  canRetry: boolean;
  busy: boolean;
  onConfirm: (card: Card) => Promise<ActionResult>;
  onCancel: (card: Card) => Promise<ActionResult>;
  onApprove: (card: Card) => Promise<ActionResult>;
  onReject: (card: Card) => Promise<ActionResult>;
  /** file_id -> `${message id}:${card key}` of the newest edit proposal for that file. */
  latestProposal: Map<string, string>;
  onDownload: (file: FileRef) => Promise<string | null>;
  /** What the answer actions (feedback, export, save as report) need. Without it only Copy is shown. */
  answer?: AnswerContext;
}

export interface AnswerContext {
  token: string;
  sessionId: string | null;
  /** Position among the stored messages; null when the server has not stored this answer. */
  messageIndex: number | null;
  historyOn: boolean;
  question?: string;
  onUnauthorized: () => void;
  onSaved?: () => void;
}

export function MessageBubble({ message, onRetry, canRetry, busy, onConfirm, onCancel, onApprove, onReject, latestProposal, onDownload, answer }: Props) {
  if (message.role === "user") {
    return (
      <div className="bubble user">
        {message.text}
        {message.files?.map((f) => (
          <FileChip key={f.file_id} file={f} />
        ))}
      </div>
    );
  }

  if (message.status === "error") {
    return (
      <div className="bubble bot error-bubble" role="alert">
        <p>{message.text}</p>
        {message.retryable !== false && (
          <button type="button" className="ghost small" onClick={onRetry} disabled={!canRetry}>
            Try again
          </button>
        )}
      </div>
    );
  }

  const waiting = message.status === "checking" || (message.status === "streaming" && !message.text);
  return (
    <div className="bubble bot">
      {waiting ? (
        <span className="mute thinking">{message.status === "checking" ? "Checking" : "Thinking"}</span>
      ) : (
        <>
          <Markdown text={message.text} />
          {message.status === "streaming" && <span className="cursor" aria-hidden />}
        </>
      )}
      {message.files && message.files.length > 0 && (
        <div className="files">
          {message.files.map((f) => (
            <FileChip key={f.file_id} file={f} onDownload={onDownload} />
          ))}
        </div>
      )}
      {message.status === "done" &&
        message.cards?.map((c) => (
          <CardView
            key={cardKey(c)}
            card={c}
            busy={busy}
            onConfirm={onConfirm}
            onCancel={onCancel}
            onApprove={onApprove}
            onReject={onReject}
            superseded={c.type === "edit_proposal" && latestProposal.get(c.file_id) !== `${message.id}:${cardKey(c)}`}
          />
        ))}
      {message.status === "done" && <BlockList blocks={message.blocks} />}
      {message.status === "done" && <AnswerActions text={message.text} {...(answer ?? { token: "", sessionId: null, messageIndex: null, historyOn: false, onUnauthorized: () => undefined })} />}
    </div>
  );
}
