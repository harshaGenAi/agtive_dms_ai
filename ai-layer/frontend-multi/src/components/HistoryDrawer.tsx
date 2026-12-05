import { useState } from "react";
import { getConversation } from "../api/features";
import { ApiError, type Conversation } from "../api/types";
import type { useConversations } from "../hooks/useConversations";
import type { useReports } from "../hooks/useReports";
import { jsonText, tablesFrom } from "../lib/reportTables";
import { TableBlock } from "./blocks/TableBlock";

type Conversations = ReturnType<typeof useConversations>;
type Reports = ReturnType<typeof useReports>;

interface Props {
  token: string;
  conversations: Conversations;
  reports: Reports;
  currentId: string | null;
  /** Shows the chat in the panel and continues it. */
  onOpen: (conv: Conversation) => void;
  onUnauthorized: () => void;
  onClose: () => void;
}

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "never");

/** Past chats and saved reports of this user, in a side drawer. */
export function HistoryDrawer({ token, conversations, reports, currentId, onOpen, onUnauthorized, onClose }: Props) {
  const [tab, setTab] = useState<"chats" | "reports">("chats");
  const [confirm, setConfirm] = useState<string | null>(null); // id waiting for "Delete" to be confirmed
  const [opening, setOpening] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function open(id: string) {
    setOpening(id);
    setProblem(null);
    try {
      onOpen(await getConversation(token, id));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onUnauthorized();
      setProblem(err instanceof Error ? err.message : "Could not open the chat.");
    } finally {
      setOpening(null);
    }
  }

  async function removeChat(id: string) {
    setConfirm(null);
    setProblem(await conversations.remove(id));
  }

  return (
    <aside className="tools history" aria-label="History and saved reports">
      <div className="tools-head">
        <div className="tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === "chats"} className={tab === "chats" ? "on" : ""} onClick={() => setTab("chats")}>
            Chats
          </button>
          <button type="button" role="tab" aria-selected={tab === "reports"} className={tab === "reports" ? "on" : ""} onClick={() => setTab("reports")}>
            Reports
          </button>
        </div>
        <button type="button" className="icon" onClick={onClose} aria-label="Hide history" title="Hide">
          ×
        </button>
      </div>
      {problem && <p className="error" role="alert">{problem}</p>}

      {tab === "chats" ? (
        <>
          <ul className="rows">
            {conversations.items.map((c) => (
              <li key={c.id} className={c.id === currentId ? "current" : undefined}>
                <button type="button" className="row-main" onClick={() => void open(c.id)} disabled={opening !== null}>
                  <span className="title">{c.title || "Untitled chat"}</span>
                  <span className="mute">
                    {c.message_count} messages, {when(c.updated_at)}
                  </span>
                </button>
                {confirm === c.id ? (
                  <span className="confirm-row">
                    <button type="button" className="ghost small danger" onClick={() => void removeChat(c.id)}>
                      Delete
                    </button>
                    <button type="button" className="ghost small" onClick={() => setConfirm(null)}>
                      Keep
                    </button>
                  </span>
                ) : (
                  <button type="button" className="ghost small" onClick={() => setConfirm(c.id)} aria-label={`Delete chat ${c.title}`}>
                    Delete
                  </button>
                )}
              </li>
            ))}
            {!conversations.loading && conversations.items.length === 0 && <li className="none">No saved chats yet.</li>}
          </ul>
          {conversations.error && <p className="error">{conversations.error}</p>}
          {conversations.more && (
            <button type="button" className="ghost small" onClick={() => void conversations.loadMore()} disabled={conversations.loading}>
              Load more
            </button>
          )}
          <button type="button" className="ghost small" onClick={() => void conversations.refresh()} disabled={conversations.loading}>
            Refresh
          </button>
        </>
      ) : (
        <>
          <ul className="rows">
            {reports.items.map((r) => (
              <li key={r.id}>
                <div className="row-main">
                  <span className="title">{r.title}</span>
                  <span className="mute">Last run: {when(r.last_run_at)}</span>
                </div>
                <span className="confirm-row">
                  <button type="button" className="ghost small" onClick={() => void reports.start(r.id)} disabled={reports.running !== null}>
                    {reports.running === r.id ? "Running" : "Run"}
                  </button>
                  {confirm === r.id ? (
                    <>
                      <button
                        type="button"
                        className="ghost small danger"
                        onClick={() => {
                          setConfirm(null);
                          void reports.remove(r.id);
                        }}
                      >
                        Delete
                      </button>
                      <button type="button" className="ghost small" onClick={() => setConfirm(null)}>
                        Keep
                      </button>
                    </>
                  ) : (
                    <button type="button" className="ghost small" onClick={() => setConfirm(r.id)} aria-label={`Delete report ${r.title}`}>
                      Delete
                    </button>
                  )}
                </span>
              </li>
            ))}
            {!reports.loading && reports.items.length === 0 && <li className="none">No saved reports. Use Save as report under an answer.</li>}
          </ul>
          {reports.error && <p className="error">{reports.error}</p>}
          {reports.run && <ReportResult run={reports.run} onClose={reports.closeRun} />}
        </>
      )}
    </aside>
  );
}

/** The result of a report run: lists of rows as tables, anything else as plain text. */
function ReportResult({ run, onClose }: { run: NonNullable<Reports["run"]>; onClose: () => void }) {
  return (
    <section className="run" aria-label={`Result of ${run.title}`}>
      <div className="tools-head">
        <strong>{run.title}</strong>
        <button type="button" className="ghost small" onClick={onClose}>
          Close
        </button>
      </div>
      <p className="mute">Run at {when(run.ran_at)} with fresh data.</p>
      {run.results.map((res, i) => {
        const tables = res.ok ? tablesFrom(res.data, res.tool) : [];
        return (
          <div key={i} className="run-result">
            <strong>{res.tool}</strong>
            {res.note && <p className="mute">{res.note}</p>}
            {tables.map((t, j) => (
              <TableBlock key={j} block={t} />
            ))}
            {res.ok && tables.length === 0 && res.data !== null && res.data !== undefined && <pre>{jsonText(res.data)}</pre>}
          </div>
        );
      })}
    </section>
  );
}
