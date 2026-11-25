import type { ChatMessage } from "../hooks/useChat";
import { CopyButton } from "./CopyButton";
import { Markdown } from "./Markdown";

interface Props {
  message: ChatMessage;
  onRetry: () => void;
  canRetry: boolean;
}

export function MessageBubble({ message, onRetry, canRetry }: Props) {
  if (message.role === "user") {
    return <div className="bubble user">{message.text}</div>;
  }

  if (message.status === "error") {
    return (
      <div className="bubble bot error-bubble" role="alert">
        <p>{message.text}</p>
        <button type="button" className="ghost small" onClick={onRetry} disabled={!canRetry}>
          Try again
        </button>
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
      {message.status === "done" && (
        <div className="actions">
          <CopyButton text={message.text} />
        </div>
      )}
    </div>
  );
}
