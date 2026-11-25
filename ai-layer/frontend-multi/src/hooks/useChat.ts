import { useCallback, useEffect, useRef, useState } from "react";
import { confirmFile, deleteFile, downloadFile, streamChat, uploadFile } from "../api/client";
import { ApiError, type Card, type FileRef } from "../api/types";

export type MessageStatus = "streaming" | "checking" | "done" | "error";

export const ATTACH_EXTENSIONS = [".csv", ".xlsx", ".zip"];
const MAX_FILE_IDS = 3;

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

const sameFile = (a: FileRef, b: FileRef) => a.file_id === b.file_id;
const sameCard = (a: Card, b: Card) => a.type === b.type && a.file_id === b.file_id;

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
  const [busy, setBusy] = useState(false);
  const sessionId = useRef<string | null>(null);
  const nextId = useRef(1);
  const abort = useRef<AbortController | null>(null);
  const waitingForCompanion = useRef<string | null>(null); // an uploaded sheet that still needs its .zip

  useEffect(() => () => abort.current?.abort(), []);

  const patchLast = (patch: Partial<ChatMessage>) => setMessages((all) => patchLastOf(all, () => patch));

  const ask = useCallback(
    async (question: string, fileIds: string[] = []) => {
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
      if (!question || busy) return;
      setMessages((all) => [...all, { id: nextId.current++, role: "user", text: question, status: "done", fileIds }]);
      void ask(question, fileIds);
    },
    [ask, busy],
  );

  /** Re-ask the last question after a failure; the failed bubble is replaced. */
  const retry = useCallback(() => {
    if (busy) return;
    const last = [...messages].reverse().find((m) => m.role === "user");
    if (!last) return;
    setMessages((all) => all.slice(0, -1)); // drop the failed answer
    void ask(last.text, last.fileIds);
  }, [ask, busy, messages]);

  const showError = (text: string) =>
    setMessages((all) => [...all, { id: nextId.current++, role: "assistant", text, status: "error", retryable: false }]);

  /** Uploads a file, then starts a turn with no text so the assistant looks at it. */
  const attach = useCallback(
    async (file: File) => {
      if (busy) return;
      const lower = file.name.toLowerCase();
      if (!ATTACH_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        showError("Only .csv, .xlsx and .zip files can be attached.");
        return;
      }
      setBusy(true);
      try {
        const up = await uploadFile(token, file);
        const ref: FileRef = { file_id: up.file_id, name: up.name, size: up.size, kind: "upload" };
        // A companion .zip goes along with the sheet it belongs to (up to 3 ids per turn).
        const ids = [waitingForCompanion.current, up.file_id].filter((x): x is string => !!x).slice(-MAX_FILE_IDS);
        waitingForCompanion.current = up.inspection.needs_companion ? up.file_id : null;
        setMessages((all) => [...all, { id: nextId.current++, role: "user", text: "", status: "done", files: [ref], fileIds: ids }]);
        setBusy(false);
        await ask("", ids);
      } catch (err) {
        setBusy(false);
        if (err instanceof ApiError && err.status === 401) return onUnauthorized();
        showError(err instanceof Error ? err.message : "The file could not be uploaded.");
      }
    },
    [ask, busy, token, onUnauthorized],
  );

  /** Confirms the upload on the server, then tells the assistant to go ahead. Resolves with an error message, if any. */
  const confirm = useCallback(
    async (card: Card): Promise<string | null> => {
      if (busy) return null;
      try {
        await confirmFile(token, card.file_id);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return null;
        }
        return err instanceof Error ? err.message : "Could not confirm the upload.";
      }
      send("Yes, upload it.", [card.file_id]);
      return null;
    },
    [busy, token, onUnauthorized, send],
  );

  /** Discards the uploaded file. Resolves with an error message, if any. */
  const cancel = useCallback(
    async (card: Card): Promise<string | null> => {
      try {
        await deleteFile(token, card.file_id);
        return null;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized();
          return null;
        }
        return err instanceof Error ? err.message : "Could not cancel the upload.";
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

  /** Start a fresh conversation: stops any answer in progress and forgets the history. */
  const reset = useCallback(() => {
    abort.current?.abort();
    sessionId.current = null;
    waitingForCompanion.current = null;
    setMessages([]);
    setBusy(false);
  }, []);

  return { messages, busy, send, retry, reset, attach, confirm, cancel, download };
}
