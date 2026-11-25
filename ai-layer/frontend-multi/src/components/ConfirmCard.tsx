import { useState } from "react";
import type { ActionResult, Card } from "../api/types";

interface Props {
  card: Card;
  busy: boolean;
  onConfirm: (card: Card) => Promise<ActionResult>;
  onCancel: (card: Card) => Promise<ActionResult>;
}

type State = "ready" | "working" | "confirmed" | "cancelled";

/** Shows a card under an answer. Unknown card types render nothing. */
export function CardView(props: Props) {
  switch (props.card.type) {
    case "confirm_upload":
      return <ConfirmCard {...props} />;
    default:
      return null;
  }
}

export function ConfirmCard({ card, busy, onConfirm, onCancel }: Props) {
  const [state, setState] = useState<State>("ready");
  const [error, setError] = useState<string | null>(null);
  if (card.type !== "confirm_upload") return null;
  const settled = state !== "ready";

  async function confirm() {
    setState("working");
    const r = await onConfirm(card);
    setError(r.ok ? null : r.error);
    setState(r.ok ? "confirmed" : "ready");
  }

  async function cancel() {
    setState("working");
    const r = await onCancel(card);
    setError(r.ok ? null : r.error);
    setState(r.ok ? "cancelled" : "ready");
  }

  return (
    <div className="card" role="group" aria-label={card.label}>
      <strong>{card.label}</strong>
      {state === "cancelled" ? (
        <p className="mute">Cancelled. The file was discarded.</p>
      ) : state === "confirmed" ? (
        <p className="mute">Confirmed. Uploading...</p>
      ) : (
        <div className="actions">
          <button type="button" className="primary small" onClick={confirm} disabled={busy || settled}>
            Upload {card.rows} rows now
          </button>
          <button type="button" className="ghost small" onClick={cancel} disabled={busy || settled}>
            Cancel
          </button>
        </div>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
