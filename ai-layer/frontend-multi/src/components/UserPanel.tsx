import { useEffect, useRef, useState, type CSSProperties } from "react";
import { fetchTools } from "../api/client";
import type { ToolInfo } from "../api/types";
import { useChat } from "../hooks/useChat";
import type { Panel } from "../hooks/useSessions";
import { accentFor, initials } from "../lib/roles";
import { FALLBACK_SUGGESTIONS, suggestionsFor } from "../lib/suggestions";
import { Composer } from "./Composer";
import { FollowUps } from "./FollowUps";
import { MessageList } from "./MessageList";
import { Suggestions } from "./Suggestions";
import { ToolsDrawer } from "./ToolsDrawer";

interface Props {
  panel: Panel;
  onClose: () => void;
  /** Show this user's chat full screen (from the grid). */
  onOpen: () => void;
  broadcast: { id: number; text: string } | null;
  /** grid: one of several side by side; full: the only one shown; hidden: kept alive but not shown. */
  view: "grid" | "full" | "hidden";
}

function firstName(username: string): string {
  const word = username.trim().split(/[\s@._+-]+/).filter(Boolean)[0] ?? "there";
  return word.charAt(0).toUpperCase() + word.slice(1);
}

export function UserPanel({ panel, onClose, onOpen, broadcast, view }: Props) {
  const root = useRef<HTMLElement>(null);
  const { messages, busy, send, sendText, retry, reset, staged, trayNotice, stage, unstage, confirm, cancel, approveEdits, rejectEdits, download } = useChat(
    panel.accessToken,
    onClose,
  );
  const [starters, setStarters] = useState<string[]>(FALLBACK_SUGGESTIONS);
  const [tools, setTools] = useState<ToolInfo[] | null>(null);
  const [showTools, setShowTools] = useState(false);

  useEffect(() => {
    fetchTools(panel.accessToken)
      .then((list) => {
        setStarters(suggestionsFor(list));
        setTools(list);
      })
      .catch(() => setStarters(FALLBACK_SUGGESTIONS));
  }, [panel.accessToken]);

  // A broadcast is sent once per id; a panel that is still answering skips it (send ignores when busy).
  // A panel added after a broadcast ignores that old one: only ids newer than the one at mount are sent.
  const lastSeen = useRef(broadcast?.id ?? 0);
  const broadcastId = broadcast?.id ?? 0;
  useEffect(() => {
    if (broadcast && broadcast.id > lastSeen.current) {
      lastSeen.current = broadcast.id;
      sendText(broadcast.text); // never takes this panel's staged files with it
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [broadcastId]);

  // A hidden element forgets its scroll position; when the panel is shown again, put the chat back at the latest message.
  useEffect(() => {
    if (view === "hidden") return;
    const log = root.current?.querySelector<HTMLElement>(".log");
    if (log) log.scrollTop = log.scrollHeight;
  }, [view]);

  const full = view === "full";
  const style = { "--accent": accentFor(panel.orgType, panel.role) } as CSSProperties;
  const empty = messages.length === 0;
  const last = messages[messages.length - 1];
  const followups = !busy && last?.role === "assistant" && last.status === "done" ? (last.followups ?? []) : [];
  const picker = <Suggestions questions={starters} onPick={sendText} />;

  return (
    <section ref={root} className={`panel ${view}`} id={`panel-${panel.id}`} style={style} hidden={view === "hidden"} tabIndex={-1} aria-label={`${panel.username}, ${panel.role}`}>
      <header>
        <span className="avatar" aria-hidden>{initials(panel.username)}</span>
        <div className="who">
          <strong>{panel.username}</strong>
          <div className="meta">
            <span className="pill">{panel.role || "No role"}</span>
            {tools && <span className="count">{tools.length} tools</span>}
            {busy && <span className="live">Answering</span>}
          </div>
        </div>
        <div className="actions-row">
          {full && (
            <>
              <button type="button" className="ghost small" onClick={() => setShowTools((s) => !s)} disabled={!tools} aria-pressed={showTools}>
                {showTools ? "Hide tools" : "Tools"}
              </button>
              <button type="button" className="ghost small" onClick={reset} disabled={empty && !busy && staged.length === 0}>
                New chat
              </button>
            </>
          )}
          {view === "grid" && (
            <button type="button" className="icon" onClick={onOpen} aria-label={`Open ${panel.username} full screen`} title="Open full screen">
              ⤢
            </button>
          )}
          <button type="button" className="icon" onClick={onClose} aria-label={`Close ${panel.username}`} title="Close">
            ×
          </button>
        </div>
      </header>

      <div className="body">
        <div className="chat">
          {empty ? (
            full ? (
              <div className="hero">
                <h2>What would you like to check, {firstName(panel.username)}?</h2>
                <p>Chatting as {panel.role || "this user"}. Answers come only from what this user can see.</p>
                {picker}
              </div>
            ) : (
              picker
            )
          ) : (
            <MessageList messages={messages} busy={busy} onRetry={retry} onConfirm={confirm} onCancel={cancel} onApprove={approveEdits} onReject={rejectEdits} onDownload={download} />
          )}
          <FollowUps questions={followups} onPick={sendText} />
          <Composer busy={busy} staged={staged} trayNotice={trayNotice} onSend={send} onStage={stage} onUnstage={unstage} />
          {full && <p className="keys">Enter to send. Shift+Enter for a new line.</p>}
        </div>
        {full && showTools && tools && <ToolsDrawer tools={tools} onClose={() => setShowTools(false)} />}
      </div>
    </section>
  );
}
