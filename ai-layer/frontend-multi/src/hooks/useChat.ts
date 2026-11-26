import { useCallback, useEffect, useRef, useState } from "react";
import { approveEdits as approveEditsCall, confirmFile, deleteFile, downloadFile, rejectEdits as rejectEditsCall, streamChat, uploadFile } from "../api/client";
import { ApiError, type ActionResult, type Card, type FileRef } from "../api/types";

export type MessageStatus = "streaming" | "checking" | "done" | "error";

export const ATTACH_EXTENSIONS = [".csv", ".xlsx", ".zip"];
/** The backend keeps an uploaded file for 30 minutes; stop offering a companion slightly before that. */
const COMPANION_TTL_MS = 25 * 60 * 1000;

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  status: MessageStatus;
  /** Suggested next questions, only on the assistant answer that produced them. */
  followups?: string[];
  /** Files shown as chips: the user's attachment, or files the assistant made. */
  files?: FileRef[];
  /** Cards shown under the answer. */
  cards?: Card[];
  /** Ids sent with this user message (not shown), so a retry sends the same ones. */
  fileIds?: string[];
  /** False for errors where asking again would not help (a rejected upload). */
  retryable?: boolean;
}

/** Sent as the user message after the user approves proposed edits. */
const APPROVED_MESSAGE = "I approved the changes. Please upload the corrected rows.";

/** A failed edit action: the server text, and whether it says a newer proposal replaced this one. */
function failure(err: unknown, fallback: string): ActionResult {
  const error = err instanceof Error ? err.message : fallback;
  return { ok: false, error, replaced: err instanceof ApiError && err.status === 409 && /replaced/i.test(error) };
}

const sameFile = (a: FileRef, b: FileRef) => a.file_id === b.file_id;

/** Identity of a card. Falls back to the whole card for a future type that has no file_id. */
export function cardKey(card: Card): string {
  // A replaced proposal for the same file has a new proposal_id, so it must get a different key.
  if (card.type === "edit_proposal") return `${card.type}:${card.file_id}:${card.proposal_id}`;
  const id = (card as { file_id?: unknown }).file_id;
  return `${card.type}:${typeof id === "string" ? id : JSON.stringify(card)}`;
}
const sameCard = (a: Card, b: Card) => cardKey(a) === cardKey(b);

/** Adds items that are not already present: the events and the final `done` carry the same data. */
function addNew<T>(have: T[] | undefined, more: T[] | undefined, same: (a: T, b: T) => boolean): T[] {
  const out = [...(have ?? [])];
  for (const m of more ?? []) if (!out.some((o) => same(o, m))) out.push(m);
  return out;
}

const patchLastOf = (all: ChatMessage[], patch: (m: ChatMessage) => Partial<ChatMessage>) =>
  all.map((m, i) => (i === all.length - 1 ? { ...m, ...patch(m) } : m));

/** The conversation: sends questions, fills the answer in as it streams, supports retry and file attachments. */
export function useChat(token: string, onUnauthorized: () => void) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusyState] = useState(false);
  const busyRef = useRef(false); // current value, for checks inside async code
  const sessionId = useRef<string | null>(null);
  const nextId = useRef(1);
  const abort = useRef<AbortController | null>(null); // the streaming turn
  const ops = useRef<AbortController | null>(null); // upload / confirm / cancel requests
  const mounted = useRef(false);
  const epoch = useRef(0); // bumped by reset and unmount: results of older requests are dropped
  const pendingCompanion = useRef<{ sheetId: string; createdAt: number } | null>(null);
  const companions = useRef(new Map<string, string>()); // sheet file_id -> companion .zip file_id

  const setBusy = (b: boolean) => {
    busyRef.current = b;
    setBusyState(b);
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      epoch.current++;
      abort.current?.abort();
      ops.current?.abort();
    };
  }, []);

  const opsSignal = () => {
    if (!ops.current || ops.current.signal.aborted) ops.current = new AbortController();
    return ops.current.signal;
  };

  const forgetCompanion = (sheetId: string) => {
    if (pendingCompanion.current?.sheetId === sheetId) pendingCompanion.current = null;
    companions.current.delete(sheetId);
  };

  const patchLast = (patch: Partial<ChatMessage>) => setMessages((all) => patchLastOf(all, () => patch));

  const ask = useCallback(
    async (question: string, fileIds: string[] = []) => {
      if (!mounted.current) return;
      setBusy(true);
      const assistant: ChatMessage = { id: nextId.current++, role: "assistant", text: "", status: "streaming" };
      setMessages((all) => [...all, assistant]);

      abort.current = new AbortController();
      let shown = "";
      try {
        const result = await streamChat(
          token,
          question,
          sessionId.current,
          {
            onSession: (id) => (sessionId.current = id),
            onToken: (t) => {
              shown += t;
              patchLast({ text: shown, status: "streaming" });
            },
            onFollowups: (questions) => patchLast({ followups: questions }),
            onFiles: (files) => setMessages((all) => patchLastOf(all, (m) => ({ files: addNew(m.files, files, sameFile) }))),
            onCard: (card) => setMessages((all) => patchLastOf(all, (m) => ({ cards: addNew(m.cards, [card], sameCard) }))),
            onTool: () => {
              shown = "";
              patchLast({ text: "", status: "checking" });
            },
          },
          abort.current.signal,
          fileIds,
        );
        sessionId.current = result.session_id;
        setMessages((all) =>
          patchLastOf(all, (m) => ({
            text: result.answer,
            status: "done",
            files: addNew(m.files, result.files, sameFile),
            cards: addNew(m.cards, result.cards, sameCard),
          })),
        );
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        // The server no longer knows one of the files (expired or refused): do not keep offering it.
        if (err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 429) {
          for (const id of fileIds) forgetCompanion(id);
        }
        patchLast({ text: err instanceof Error ? err.message : "Something went wrong.", status: "error" });
      } finally {
        setBusy(false);
      }
    },
    [token, onUnauthorized],
  );

  const send = useCallback(
    (text: string, fileIds: string[] = []) => {
      const question = text.trim();
      if (!question || busyRef.current) return;
      setMessages((all) => [...all, { id: nextId.current++, role: "user", text: question, status: "done", fileIds }]);
      void ask(question, fileIds);
    },
    [ask],
  );

  /** Re-ask the last question after a failure; the failed bubble is replaced. Sends exactly the same file ids. */
  const retry = useCallback(() => {
    if (busyRef.current) return;
    const last = [...messages].reverse().find((m) => m.role === "user");
    if (!last) return;
    setMessages((all) => all.slice(0, -1)); // drop the failed answer
    void ask(last.text, last.fileIds);
  }, [ask, messages]);

  const addNote = (text: string, status: MessageStatus) =>
    setMessages((all) => [...all, { id: nextId.current++, role: "assistant", text, status, retryable: false }]);

  /** Uploads a file; a sheet (or a .zip that belongs to a waiting sheet) then starts a turn with no text. */
  const attach = useCallback(
    async (file: File) => {
      if (busyRef.current || !mounted.current) return;
      const lower = file.name.toLowerCase();
      if (!ATTACH_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        addNote("Only .csv, .xlsx and .zip files can be attached.", "error");
        return;
      }
      const startEpoch = epoch.current;
      setBusy(true);
      try {
        const up = await uploadFile(token, file, opsSignal());
        if (epoch.current !== startEpoch) {
          // The chat was reset or closed while uploading: discard the file, show nothing.
          void deleteFile(token, up.file_id).catch(() => undefined);
          return;
        }
        const isZip = lower.endsWith(".zip");
        let ids: string[];
        let kind: FileRef["kind"];
        if (isZip) {
          const pending = pendingCompanion.current;
          if (!pending || Date.now() - pending.createdAt > COMPANION_TTL_MS) {
            pendingCompanion.current = null;
            void deleteFile(token, up.file_id).catch(() => undefined);
            addNote("Attach the spreadsheet first, then the images/documents ZIP.", "done");
            setBusy(false);
            return;
          }
          companions.current.set(pending.sheetId, up.file_id);
          pendingCompanion.current = null;
          ids = [pending.sheetId, up.file_id];
          kind = "companion";
        } else {
          const insp = up.inspection;
          pendingCompanion.current =
            insp?.needs_companion === true && insp.allowed && !insp.problem ? { sheetId: up.file_id, createdAt: Date.now() } : null;
          ids = [up.file_id];
          kind = "upload";
        }
        const ref: FileRef = { file_id: up.file_id, name: up.name, size: up.size, kind };
        setMessages((all) => [...all, { id: nextId.current++, role: "user", text: "", status: "done", files: [ref], fileIds: ids }]);
        await ask("", ids); // ask keeps the chat busy until the answer is done
      } catch (err) {
        if (epoch.current !== startEpoch || (err as Error).name === "AbortError") return;
        setBusy(false);
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        addNote(err instanceof Error ? err.message : "The file could not be uploaded.", "error");
      }
    },
    [ask, token, onUnauthorized],
  );

  /** Confirms the upload on the server, then tells the assistant to go ahead. */
  const confirm = useCallback(
    async (card: Card): Promise<ActionResult> => {
      if (card.type !== "confirm_upload") return { ok: false, error: "This card cannot be confirmed." };
      if (busyRef.current || !mounted.current) return { ok: false, error: "Please wait for the current answer to finish." };
      const startEpoch = epoch.current;
      setBusy(true); // locks the composer and the card buttons while the request is in flight
      let started = false;
      try {
        await confirmFile(token, card.file_id, opsSignal());
        if (epoch.current !== startEpoch) return { ok: true };
        const zip = companions.current.get(card.file_id);
        const ids = zip ? [card.file_id, zip] : [card.file_id];
        forgetCompanion(card.file_id);
        setMessages((all) => [...all, { id: nextId.current++, role: "user", text: "Yes, upload it.", status: "done", fileIds: ids }]);
        started = true;
        void ask("Yes, upload it.", ids);
        return { ok: true };
      } catch (err) {
        if (epoch.current !== startEpoch || (err as Error).name === "AbortError") return { ok: false, error: "Cancelled." };
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return { ok: false, error: "Your session has expired." };
        }
        return { ok: false, error: err instanceof Error ? err.message : "Could not confirm the upload." };
      } finally {
        if (!started && epoch.current === startEpoch) setBusy(false);
      }
    },
    [ask, token, onUnauthorized],
  );

  /** Discards the uploaded file (and its companion .zip, if any). */
  const cancel = useCallback(
    async (card: Card): Promise<ActionResult> => {
      if (card.type !== "confirm_upload") return { ok: false, error: "This card cannot be cancelled." };
      try {
        await deleteFile(token, card.file_id, opsSignal());
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return { ok: false, error: "Your session has expired." };
        }
        if (!(err instanceof ApiError && err.status === 404)) {
          return { ok: false, error: err instanceof Error ? err.message : "Could not cancel the upload." };
        }
      }
      const zip = companions.current.get(card.file_id);
      if (zip) void deleteFile(token, zip).catch(() => undefined);
      forgetCompanion(card.file_id);
      return { ok: true };
    },
    [token, onUnauthorized],
  );

  /** Applies the proposed edits to the working copy, then asks the assistant to upload the corrected rows. */
  const approveEdits = useCallback(
    async (card: Card): Promise<ActionResult> => {
      if (card.type !== "edit_proposal") return { ok: false, error: "This card cannot be approved." };
      if (busyRef.current || !mounted.current) return { ok: false, error: "Please wait for the current answer to finish." };
      const startEpoch = epoch.current;
      setBusy(true); // locks the composer and the card buttons while the request is in flight
      let started = false;
      try {
        await approveEditsCall(token, card.file_id, card.proposal_id, opsSignal());
        if (epoch.current !== startEpoch) return { ok: true };
        const ids = [card.file_id];
        setMessages((all) => [...all, { id: nextId.current++, role: "user", text: APPROVED_MESSAGE, status: "done", fileIds: ids }]);
        started = true;
        void ask(APPROVED_MESSAGE, ids);
        return { ok: true };
      } catch (err) {
        if (epoch.current !== startEpoch || (err as Error).name === "AbortError") return { ok: false, error: "Cancelled." };
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return { ok: false, error: "Your session has expired." };
        }
        return failure(err, "Could not apply the changes.");
      } finally {
        if (!started && epoch.current === startEpoch) setBusy(false);
      }
    },
    [ask, token, onUnauthorized],
  );

  /** Discards the proposed edits. Nothing is sent to the assistant. */
  const rejectEdits = useCallback(
    async (card: Card): Promise<ActionResult> => {
      if (card.type !== "edit_proposal") return { ok: false, error: "This card cannot be rejected." };
      try {
        await rejectEditsCall(token, card.file_id, card.proposal_id, opsSignal());
        return { ok: true };
      } catch (err) {
        if ((err as Error).name === "AbortError") return { ok: false, error: "Cancelled." };
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return { ok: false, error: "Your session has expired." };
        }
        return failure(err, "Could not reject the changes.");
      }
    },
    [token, onUnauthorized],
  );

  /** Saves a file the assistant made. Resolves with an error message, if any. */
  const download = useCallback(
    async (ref: FileRef): Promise<string | null> => {
      try {
        await downloadFile(token, ref);
        return null;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return null;
        }
        return err instanceof Error ? err.message : "The download failed.";
      }
    },
    [token, onUnauthorized],
  );

  /** Start a fresh conversation: stops any answer or upload in progress and forgets the history. */
  const reset = useCallback(() => {
    epoch.current++;
    abort.current?.abort();
    ops.current?.abort();
    ops.current = null;
    sessionId.current = null;
    pendingCompanion.current = null;
    companions.current.clear();
    setMessages([]);
    setBusy(false);
  }, []);

  return { messages, busy, send, retry, reset, attach, confirm, cancel, approveEdits, rejectEdits, download };
}
