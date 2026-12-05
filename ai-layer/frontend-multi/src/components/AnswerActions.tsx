import { useEffect, useState } from "react";
import { usePopover } from "../hooks/usePopover";
import { exportAnswer, saveReport, myVotes, sendFeedback } from "../api/features";
import { ApiError, type ExportFormat, type Rating } from "../api/types";
import { CopyButton } from "./CopyButton";

interface Props {
  text: string;
  token: string;
  /** Where this answer sits in the stored chat; null until the server has stored it. */
  sessionId: string | null;
  messageIndex: number | null;
  /** False when the service has no history: the actions that need it are hidden. */
  historyOn: boolean;
  /** The question that led to this answer, used as the default report title. */
  question?: string;
  onUnauthorized: () => void;
  /** Called after a report was saved, so a report list can refresh. */
  onSaved?: () => void;
}

type Note = { kind: "ok" | "err"; text: string } | null;

/** Copy, thumbs up or down, export to Excel or PDF, and save as a report, under one finished answer. */
export function AnswerActions({ text, token, sessionId, messageIndex, historyOn, question, onUnauthorized, onSaved }: Props) {
  const [rating, setRating] = useState<Rating | null>(null);
  const [reasonOpen, setReasonOpen] = useState(false);
  const [reason, setReason] = useState("");
  const { open: menu, setOpen: setMenu, toggle: toggleMenu, ref: menuRef } = usePopover();
  const [titleOpen, setTitleOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>(null);

  const target = historyOn && sessionId !== null && messageIndex !== null ? { sessionId, messageIndex } : null;

  // Show a vote saved earlier, e.g. after reopening the chat from history.
  const targetSession = target?.sessionId;
  const targetIndex = target?.messageIndex;
  useEffect(() => {
    if (targetSession === undefined || targetIndex === undefined) return;
    let live = true;
    myVotes(token, targetSession).then((v) => { if (live && v[targetIndex]) setRating(v[targetIndex]); }).catch(() => undefined);
    return () => { live = false; };
  }, [token, targetSession, targetIndex]);

  async function run(job: () => Promise<void>, done?: string) {
    setBusy(true);
    setNote(null);
    try {
      await job();
      if (done) setNote({ kind: "ok", text: done });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onUnauthorized();
      // History turned off on the server: say so calmly instead of showing an error.
      if (err instanceof ApiError && err.status === 503) return setNote({ kind: "ok", text: "This needs chat history, which is not set up here." });
      setNote({ kind: "err", text: err instanceof Error ? err.message : "Something went wrong." });
    } finally {
      setBusy(false);
    }
  }

  async function vote(next: Rating, why?: string) {
    if (!target) return;
    await run(
      async () => {
        await sendFeedback(token, target.sessionId, target.messageIndex, next, why);
        setRating(next);
      },
      next === "up" ? "Thanks for the feedback." : why ? "Thanks, noted." : undefined,
    );
  }

  function thumbsDown() {
    void vote("down");
    setReasonOpen(true);
  }

  async function sendReason() {
    const why = reason.trim();
    setReasonOpen(false);
    setReason("");
    if (why) await vote("down", why);
  }

  function doExport(format: ExportFormat) {
    if (!target) return;
    setMenu(false);
    void run(() => exportAnswer(token, target.sessionId, target.messageIndex, format));
  }

  async function doSave() {
    const t = title.trim();
    if (!target || !t) return;
    await run(async () => {
      await saveReport(token, target.sessionId, target.messageIndex, t.slice(0, 200));
      setTitleOpen(false);
      onSaved?.();
    }, "Saved as a report.");
  }

  return (
    <div className="answer-actions">
      <div className="actions">
        <CopyButton text={text} />
        {historyOn && (
          <>
            <button type="button" className={rating === "up" ? "ghost small on" : "ghost small"} disabled={!target || busy} aria-pressed={rating === "up"} onClick={() => void vote("up")}>
              Helpful
            </button>
            <button type="button" className={rating === "down" ? "ghost small on" : "ghost small"} disabled={!target || busy} aria-pressed={rating === "down"} onClick={thumbsDown}>
              Not helpful
            </button>
            <span className="menu-wrap" ref={menuRef}>
              <button type="button" className="ghost small" disabled={!target || busy} aria-haspopup="menu" aria-expanded={menu} onClick={toggleMenu}>
                Export
              </button>
              {menu && (
                <span className="menu" role="menu">
                  <button type="button" role="menuitem" onClick={() => doExport("xlsx")}>
                    Excel (.xlsx)
                  </button>
                  <button type="button" role="menuitem" onClick={() => doExport("pdf")}>
                    PDF
                  </button>
                </span>
              )}
            </span>
            <button
              type="button"
              className="ghost small"
              disabled={!target || busy}
              onClick={() => {
                setTitle((question ?? "").slice(0, 80));
                setTitleOpen(true);
              }}
            >
              Save as report
            </button>
          </>
        )}
      </div>
      {reasonOpen && (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            void sendReason();
          }}
        >
          <input value={reason} maxLength={500} placeholder="What was wrong? (optional)" aria-label="Reason" autoFocus onChange={(e) => setReason(e.target.value)} />
          <button type="submit" className="ghost small">
            Send
          </button>
          <button type="button" className="ghost small" onClick={() => setReasonOpen(false)}>
            Skip
          </button>
        </form>
      )}
      {titleOpen && (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            void doSave();
          }}
        >
          <input value={title} maxLength={200} placeholder="Report title" aria-label="Report title" autoFocus onChange={(e) => setTitle(e.target.value)} />
          <button type="submit" className="ghost small" disabled={!title.trim() || busy}>
            Save
          </button>
          <button type="button" className="ghost small" onClick={() => setTitleOpen(false)}>
            Cancel
          </button>
        </form>
      )}
      {note && (
        <p className={note.kind === "err" ? "error" : "mute"} role={note.kind === "err" ? "alert" : "status"}>
          {note.text}
        </p>
      )}
    </div>
  );
}
