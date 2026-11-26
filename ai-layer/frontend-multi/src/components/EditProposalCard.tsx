import { useState } from "react";
import type { ActionResult, Card, EditProposalCard as Proposal } from "../api/types";

interface Props {
  card: Card;
  busy: boolean;
  /** A newer proposal for the same file exists: this one is shown disabled. */
  superseded: boolean;
  onApprove: (card: Card) => Promise<ActionResult>;
  onReject: (card: Card) => Promise<ActionResult>;
}

type State = "ready" | "working" | "approved" | "rejected" | "finished";

const MAX_CELL = 60;

/** A value as text, shortened when long (the full value is in the title). React escapes it: never HTML. */
function Cell({ value }: { value: string }) {
  const text = String(value ?? "");
  const long = text.length > MAX_CELL;
  return <span title={long ? text : undefined}>{long ? `${text.slice(0, MAX_CELL - 1)}…` : text}</span>;
}

/** Lists the fixes the assistant proposes. Only these buttons can apply them. */
export function EditProposalCard({ card, busy, superseded, onApprove, onReject }: Props) {
  const [state, setState] = useState<State>("ready");
  const [error, setError] = useState<string | null>(null);
  const [replaced, setReplaced] = useState(false);
  if (card.type !== "edit_proposal") return null;
  const proposal: Proposal = card;
  const n = proposal.edits.length; // the table caption only
  const rows = proposal.rows; // what Approve re-uploads: every working-copy row
  const locked = busy || state !== "ready" || superseded;

  async function approve() {
    setState("working");
    const r = await onApprove(proposal);
    setError(r.ok ? null : r.error);
    setState(r.ok ? "approved" : r.finished ? "finished" : "ready");
    if (!r.ok && r.replaced) setReplaced(true);
  }

  async function reject() {
    setState("working");
    const r = await onReject(proposal);
    setError(r.ok ? null : r.error);
    setState(r.ok ? "rejected" : r.finished ? "finished" : "ready");
    if (!r.ok && r.replaced) setReplaced(true);
  }

  return (
    <div className="card" role="group" aria-label={proposal.label}>
      <strong>{proposal.label}</strong>
      <p className="mute">
        {n} proposed {n === 1 ? "change" : "changes"}
      </p>
      <div className="table-wrap">
        <table className="edits">
          <caption className="sr-only">Proposed changes to the spreadsheet</caption>
          <thead>
            <tr>
              <th scope="col">Row</th>
              <th scope="col">Column</th>
              <th scope="col">Change</th>
              <th scope="col">Reason</th>
            </tr>
          </thead>
          <tbody>
            {proposal.edits.map((e, i) => (
              <tr key={i}>
                <th scope="row">{e.row}</th>
                <td>
                  <Cell value={e.column} />
                </td>
                <td>
                  <Cell value={e.old} /> <span aria-label="becomes">→</span> <Cell value={e.new} />
                </td>
                <td>
                  <Cell value={e.reason} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {superseded || replaced ? (
        <p className="mute">Replaced by a newer proposal.</p>
      ) : state === "finished" ? (
        <p className="mute">No longer available.</p>
      ) : state === "rejected" ? (
        <p className="mute">Rejected. The file was not changed.</p>
      ) : state === "approved" ? (
        <p className="mute">Approved. Uploading…</p>
      ) : (
        <div className="actions">
          <button type="button" className="primary small" onClick={approve} disabled={locked}>
            Apply fixes and re-upload {rows} {rows === 1 ? "row" : "rows"}
          </button>
          <button type="button" className="ghost small" onClick={reject} disabled={locked}>
            Reject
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
