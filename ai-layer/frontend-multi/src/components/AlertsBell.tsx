import { useState } from "react";
import { usePopover } from "../hooks/usePopover";
import type { Alert } from "../api/types";

interface Props {
  alerts: Alert[];
  error: string | null;
  /** Snooze and dismiss need the database; hidden when history is off. */
  canHide: boolean;
  onHide: (ruleId: string, days: number | "dismiss") => Promise<string | null>;
  /** Puts a related question in the message box. */
  onAsk: (question: string) => void;
}

/** What to ask about a rule, from the part of its id after the portal (partner.stuck_orders -> stuck_orders). */
const QUESTIONS: Record<string, string> = {
  stuck_orders: "Which orders are stuck?",
  low_stock: "Which products are low on stock?",
  expiring_stock: "Which stock is about to expire?",
  overdue_invoices: "Which invoices are overdue?",
  invoices_i_owe_overdue: "Which invoices do I owe that are overdue?",
  invoices_owed_to_me_overdue: "Which invoices owed to me are overdue?",
  payouts_waiting: "Which payout requests are waiting?",
  returns_waiting: "Which returns are waiting?",
  onboarding_waiting: "Which dealer onboarding requests are waiting?",
  orders_awaiting_approval: "Which orders are awaiting approval?",
  sub_dealer_requests: "Which sub-dealer requests are pending?",
  retailer_onboarding_overdue: "Which retailer onboarding requests are overdue?",
  pickup_waiting: "Which orders are waiting for pickup?",
  ready_for_pickup: "Which of my orders are ready for pickup?",
  overdue_orders: "Which orders are overdue?",
  indents_to_receive: "Which indents are still to be received?",
  payouts: "Show my payout requests.",
  pending_payouts: "Show the pending payout requests.",
  kyc_pending: "How many users have KYC pending?",
};

export const questionFor = (ruleId: string): string | null => QUESTIONS[ruleId.split(".").slice(1).join(".")] ?? null;

const WORD = { alert: "Alert", warning: "Warning", info: "Info" } as const;

/** A bell with a count and a panel of alerts, each with Snooze (1 or 7 days) and Dismiss. */
export function AlertsBell({ alerts, error, canHide, onHide, onAsk }: Props) {
  const { open, setOpen, toggle, ref } = usePopover();
  const [problem, setProblem] = useState<string | null>(null);

  async function hide(id: string, days: number | "dismiss") {
    setProblem(await onHide(id, days));
  }

  return (
    <span className="menu-wrap" ref={ref}>
      <button type="button" className="ghost small" aria-expanded={open} aria-haspopup="dialog" onClick={toggle}>
        Alerts
        {alerts.length > 0 && <span className="count-badge" aria-label={`${alerts.length} alerts`}>{alerts.length}</span>}
      </button>
      {open && (
        <div className="popover alerts" role="dialog" aria-label="Alerts">
          {alerts.length === 0 && <p className="mute">{error ?? "Nothing needs your attention."}</p>}
          {problem && <p className="error" role="alert">{problem}</p>}
          <ul>
            {alerts.map((a) => {
              const q = questionFor(a.rule_id);
              return (
                <li key={a.rule_id} className={`alert-item ${a.severity}`}>
                  <span className="badge">{WORD[a.severity] ?? "Info"}</span>
                  <strong>{a.title}</strong>
                  <span className="mute"> ({a.count})</span>
                  <p>{a.detail}</p>
                  <div className="actions">
                    {q && (
                      <button
                        type="button"
                        className="ghost small"
                        onClick={() => {
                          onAsk(q);
                          setOpen(false);
                        }}
                      >
                        Ask about it
                      </button>
                    )}
                    {canHide && (
                      <>
                        <button type="button" className="ghost small" onClick={() => void hide(a.rule_id, 1)}>
                          Snooze 1 day
                        </button>
                        <button type="button" className="ghost small" onClick={() => void hide(a.rule_id, 7)}>
                          Snooze 7 days
                        </button>
                        <button type="button" className="ghost small" onClick={() => void hide(a.rule_id, "dismiss")}>
                          Dismiss
                        </button>
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </span>
  );
}
