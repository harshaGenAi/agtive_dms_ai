import { useCallback, useEffect, useRef, useState } from "react";
import { approveEdits as approveEditsCall, confirmFile, deleteFile, downloadFile, rejectEdits as rejectEditsCall, streamChat, uploadFile } from "../api/client";
import { ApiError, type ActionResult, type Block, type Card, type Conversation, type FileRef, type Inspection } from "../api/types";
import {
  companionsComplete,
  COMPANION_TTL_MS,
  extensionOf,
  isPdf,
  isSheet,
  isZip,
  MAX_STAGED,
  needsCompanion,
  needsDocuments,
  ONE_ZIP,
  TOO_MANY,
  WRONG_TYPE,
  ZIP_FIRST,
  type ReadyFile,
  type StagedFile,
} from "../lib/attachments";

export type MessageStatus = "streaming" | "checking" | "done" | "error";

const ignore = () => undefined;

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
  /** Tables, charts and insight cards under the answer. */
  blocks?: Block[];
  /** Ids sent with this user message (not shown), so a retry sends the same ones. */
  fileIds?: string[];
  /** False for errors where asking again would not help (a rejected upload). */
  retryable?: boolean;
}

/** Sent as the user message after the user approves proposed edits. */
const APPROVED_MESSAGE = "I approved the changes. Please upload the corrected rows.";

/** A failed card action: the server text. Any 409 is final (finished); other errors can be retried. */
function failure(err: unknown, fallback: string): ActionResult {
  const error = err instanceof Error ? err.message : fallback;
  if (err instanceof ApiError && err.status === 409) return { ok: false, error, finished: true, replaced: error.includes("was replaced") };
  return { ok: false, error };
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

const refOf = (f: ReadyFile, kind: FileRef["kind"]): FileRef => ({ file_id: f.upload.file_id, name: f.upload.name, size: f.upload.size, kind });

/** A companion file (a .zip or a .pdf) that goes with a sheet: its server id and its name. */
interface Companion {
  id: string;
  name: string;
}

/** A sent sheet that still waits for its companion files. */
interface Pending {
  sheetId: string;
  createdAt: number;
  insp: Inspection | undefined;
}

const needsMore = (insp: Inspection | undefined) => needsCompanion(insp) || needsDocuments(insp);

/**
 * What a send carries: the ids (sheet first, then its companions: PDFs, then the .zip), the chips for the
 * user bubble, and the companion bookkeeping. `null` when companion files have no sheet to go with.
 * `held` are the companions of the owning sheet that were sent in earlier turns.
 */
function planSend(ready: ReadyFile[], pending: Pending | null, held: (sheetId: string) => Companion[]) {
  const sheets = ready.filter((f) => isSheet(f.name));
  const loose = [...ready.filter((f) => isPdf(f.name)), ...ready.filter((f) => isZip(f.name))];
  if (loose.length > 0 && sheets.length === 0 && !pending) return null;
  const owner = sheets.find((s) => needsMore(s.upload.inspection)) ?? sheets[0];
  const ownerId = owner ? owner.upload.file_id : pending?.sheetId ?? null;
  const ownerInsp = owner ? owner.upload.inspection : pending?.insp;
  const ids: string[] = [];
  const refs: FileRef[] = [];
  if (sheets.length === 0 && loose.length > 0) ids.push(pending!.sheetId); // the sheet from an earlier turn
  for (const s of sheets) {
    ids.push(s.upload.file_id);
    refs.push(refOf(s, "upload"));
  }
  const fresh: Companion[] = loose.map((f) => ({ id: f.upload.file_id, name: f.name }));
  for (const f of loose) refs.push(refOf(f, "companion"));
  // everything that goes with the owning sheet, so the server sees all of it in this turn
  const have = ownerId && loose.length > 0 ? [...held(ownerId).filter((h) => !fresh.some((c) => c.id === h.id)), ...fresh] : [];
  for (const c of have) if (!ids.includes(c.id)) ids.push(c.id);
  return {
    ids,
    refs,
    hasSheet: sheets.length > 0,
    ownerId,
    ownerInsp,
    /** The owning sheet's companions after this send (empty when none were sent). */
    have,
    /** A sent sheet that still waits for companion files (sent without them). */
    waiting: loose.length === 0 ? sheets.find((s) => needsMore(s.upload.inspection)) : undefined,
  };
}

/** The conversation: sends questions, fills the answer in as it streams, supports retry and file attachments. */
export function useChat(token: string, onUnauthorized: () => void, language: string | null = null) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusyState] = useState(false);
  const busyRef = useRef(false); // current value, for checks inside async code
  const sessionId = useRef<string | null>(null);
  const [sid, setSid] = useState<string | null>(null); // the same id, for components that need it to render
  const langRef = useRef(language); // only set when the user picked a language in this session
  const nextId = useRef(1);
  const abort = useRef<AbortController | null>(null); // the streaming turn
  const ops = useRef<AbortController | null>(null); // upload / confirm / cancel requests
  const mounted = useRef(false);
  const epoch = useRef(0); // bumped by reset and unmount: results of older requests are dropped
  const pendingCompanion = useRef<Pending | null>(null);
  const companions = useRef(new Map<string, Companion[]>()); // sheet file_id -> its companion .zip and .pdf files
  // The composer's tray. The ref is the current value for async code; the state is for rendering.
  const [staged, setStagedState] = useState<StagedFile[]>([]);
  const stagedRef = useRef<StagedFile[]>([]);
  const [trayNotice, setTrayNotice] = useState<string | null>(null);
  const uploads = useRef(new Map<string, AbortController>()); // localId -> its in-flight upload
  const nextLocal = useRef(1);
  const tokenRef = useRef(token); // for the unmount cleanup, which runs with the first render's closure

  useEffect(() => {
    tokenRef.current = token;
  }, [token]);

  useEffect(() => {
    langRef.current = language;
  }, [language]);

  const setSession = (id: string | null) => {
    sessionId.current = id;
    if (mounted.current) setSid(id);
  };

  const setBusy = (b: boolean) => {
    busyRef.current = b;
    setBusyState(b);
  };

  const setTray = (next: StagedFile[]) => {
    stagedRef.current = next;
    if (mounted.current) setStagedState(next);
  };
  const replaceChip = (next: StagedFile) => setTray(stagedRef.current.map((f) => (f.localId === next.localId ? next : f)));

  /** Empties the tray: aborts uploads in flight and discards uploaded files (best effort). */
  const discardTray = () => {
    for (const c of uploads.current.values()) c.abort();
    uploads.current.clear();
    for (const f of stagedRef.current) if (f.state === "ready") void deleteFile(tokenRef.current, f.upload.file_id).catch(ignore);
    setTray([]);
    if (mounted.current) setTrayNotice(null);
  };

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      epoch.current++;
      abort.current?.abort();
      ops.current?.abort();
      discardTray(); // only refs are touched once `mounted` is false
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const opsSignal = () => {
    if (!ops.current || ops.current.signal.aborted) ops.current = new AbortController();
    return ops.current.signal;
  };

  const forgetCompanion = (sheetId: string) => {
    if (pendingCompanion.current?.sheetId === sheetId) pendingCompanion.current = null;
    companions.current.delete(sheetId);
  };

  /** The sheet from an earlier turn that waits for its .zip, if it is still fresh. */
  const livePending = () => {
    const p = pendingCompanion.current;
    if (p && Date.now() - p.createdAt > COMPANION_TTL_MS) pendingCompanion.current = null;
    return pendingCompanion.current;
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
            onSession: (id) => setSession(id),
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
          langRef.current,
        );
        setSession(result.session_id);
        setMessages((all) =>
          patchLastOf(all, (m) => ({
            text: result.answer,
            status: "done",
            files: addNew(m.files, result.files, sameFile),
            cards: addNew(m.cards, result.cards, sameCard),
            blocks: result.blocks,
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

  /** Sends a question with no files (suggestions, follow-ups, broadcasts). The tray is left as it is. */
  const sendText = useCallback(
    (text: string) => {
      const question = text.trim();
      if (!question || busyRef.current || !mounted.current) return;
      setMessages((all) => [...all, { id: nextId.current++, role: "user", text: question, status: "done", fileIds: [] }]);
      void ask(question, []);
    },
    [ask],
  );

  /**
   * Sends the composer's turn: the text (may be empty) with the tray's ready files, as one user message.
   * Returns false when nothing was sent (busy, an upload still running, nothing to send, or a lone .zip).
   */
  const send = useCallback(
    (text: string): boolean => {
      if (busyRef.current || !mounted.current) return false;
      const tray = stagedRef.current;
      if (tray.some((f) => f.state === "uploading")) return false;
      const question = text.trim();
      const ready = tray.filter((f): f is ReadyFile => f.state === "ready");
      if (!question && ready.length === 0) return false;

      const plan = planSend(ready, livePending(), (id) => companions.current.get(id) ?? []);
      if (!plan) {
        // Companion files on their own, and no sheet from an earlier turn waits for them: refuse them on their chips.
        for (const f of ready.filter((r) => !isSheet(r.name))) {
          void deleteFile(token, f.upload.file_id).catch(ignore);
          replaceChip({ localId: f.localId, name: f.name, size: f.size, state: "error", error: ZIP_FIRST });
        }
        return false;
      }
      if (plan.have.length > 0 && plan.ownerId) {
        companions.current.set(plan.ownerId, plan.have);
        const done = companionsComplete(plan.ownerInsp, plan.have.map((c) => c.name));
        const earlier = pendingCompanion.current?.sheetId === plan.ownerId ? pendingCompanion.current.createdAt : Date.now();
        pendingCompanion.current = done ? null : { sheetId: plan.ownerId, createdAt: earlier, insp: plan.ownerInsp };
      } else if (plan.hasSheet) {
        pendingCompanion.current = plan.waiting
          ? { sheetId: plan.waiting.upload.file_id, createdAt: plan.waiting.uploadedAt, insp: plan.waiting.upload.inspection }
          : null;
      }
      setTray([]); // ready files go with the message; refused ones are dropped
      setTrayNotice(null);
      setMessages((all) => [
        ...all,
        { id: nextId.current++, role: "user", text: question, status: "done", files: plan.refs.length ? plan.refs : undefined, fileIds: plan.ids },
      ]);
      void ask(question, plan.ids); // sets busy synchronously
      return true;
    },
    [ask, token],
  );

  /** Uploads one picked file in the background and updates its chip. No turn starts. */
  const startUpload = useCallback(
    async (chip: StagedFile, file: File) => {
      const startEpoch = epoch.current;
      const ctl = new AbortController();
      uploads.current.set(chip.localId, ctl);
      const base = { localId: chip.localId, name: chip.name, size: chip.size };
      // Still wanted: no reset/unmount since it started, and the chip was not removed.
      const wanted = () => epoch.current === startEpoch && stagedRef.current.some((f) => f.localId === chip.localId);
      try {
        const up = await uploadFile(token, file, ctl.signal);
        if (!wanted()) {
          void deleteFile(token, up.file_id).catch(ignore);
          return;
        }
        const others = stagedRef.current.filter((f) => f.localId !== chip.localId && f.state !== "error");
        if ((isZip(chip.name) || isPdf(chip.name)) && !others.some((f) => isSheet(f.name)) && !livePending()) {
          void deleteFile(token, up.file_id).catch(ignore);
          replaceChip({ ...base, state: "error", error: ZIP_FIRST });
          return;
        }
        replaceChip({ ...base, state: "ready", upload: up, uploadedAt: Date.now() });
      } catch (err) {
        if ((err as Error).name === "AbortError" || !wanted()) return;
        if (err instanceof ApiError && err.status === 401) {
          replaceChip({ ...base, state: "error", error: "Your session has expired." });
          return onUnauthorized();
        }
        replaceChip({ ...base, state: "error", error: err instanceof Error ? err.message : "The file could not be uploaded." });
      } finally {
        if (uploads.current.get(chip.localId) === ctl) uploads.current.delete(chip.localId);
      }
    },
    [token, onUnauthorized],
  );

  /** Adds picked or dropped files to the tray and starts their uploads. Refused files get a tray notice. */
  const stage = useCallback(
    (files: File[]) => {
      if (!mounted.current) return;
      let notice: string | null = null;
      const added: { chip: StagedFile; file: File }[] = [];
      const live = () => [...stagedRef.current, ...added.map((a) => a.chip)].filter((f) => f.state !== "error");
      for (const file of files) {
        if (!extensionOf(file.name)) notice = WRONG_TYPE;
        else if (live().length >= MAX_STAGED) notice = TOO_MANY;
        else if (isZip(file.name) && live().some((f) => isZip(f.name))) notice = ONE_ZIP;
        else added.push({ chip: { localId: `staged-${nextLocal.current++}`, name: file.name, size: file.size, state: "uploading" }, file });
      }
      setTrayNotice(notice);
      if (added.length === 0) return;
      setTray([...stagedRef.current, ...added.map((a) => a.chip)]); // every chip is in the tray before any upload settles
      for (const { chip, file } of added) void startUpload(chip, file);
    },
    [startUpload],
  );

  /** Removes a chip: aborts its upload, or discards the uploaded file (best effort). */
  const unstage = useCallback(
    (localId: string) => {
      const chip = stagedRef.current.find((f) => f.localId === localId);
      if (!chip) return;
      setTray(stagedRef.current.filter((f) => f.localId !== localId));
      setTrayNotice(null);
      const ctl = uploads.current.get(localId);
      if (ctl) {
        uploads.current.delete(localId);
        ctl.abort(); // if the server already has it, startUpload sees the chip is gone and deletes it
      } else if (chip.state === "ready") {
        void deleteFile(token, chip.upload.file_id).catch(ignore);
      }
    },
    [token],
  );

  /** Re-ask the last question after a failure; the failed bubble is replaced. Sends exactly the same file ids. */
  const retry = useCallback(() => {
    if (busyRef.current) return;
    const last = [...messages].reverse().find((m) => m.role === "user");
    if (!last) return;
    setMessages((all) => all.slice(0, -1)); // drop the failed answer
    void ask(last.text, last.fileIds);
  }, [ask, messages]);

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
        const ids = [card.file_id, ...(companions.current.get(card.file_id) ?? []).map((c) => c.id)];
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
        return failure(err, "Could not confirm the upload.");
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
          return failure(err, "Could not cancel the upload.");
        }
      }
      for (const c of companions.current.get(card.file_id) ?? []) void deleteFile(token, c.id).catch(() => undefined);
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

  /** Start a fresh conversation: stops any answer or upload in progress, empties the tray and forgets the history. */
  const reset = useCallback(() => {
    epoch.current++;
    abort.current?.abort();
    ops.current?.abort();
    ops.current = null;
    discardTray();
    setSession(null);
    pendingCompanion.current = null;
    companions.current.clear();
    setMessages([]);
    setBusy(false);
  }, []);

  /** Shows a stored conversation and continues it: the next question uses its id as the session. */
  const open = useCallback(
    (conv: Conversation) => {
      reset();
      setSession(conv.id);
      setMessages(
        conv.messages.map((m) => ({
          id: nextId.current++,
          role: m.role,
          text: m.content,
          status: "done" as const,
          blocks: m.role === "assistant" ? (m.blocks ?? undefined) : undefined,
          fileIds: m.role === "user" ? [] : undefined,
        })),
      );
    },
    [reset],
  );

  return { messages, busy, sessionId: sid, open, send, sendText, retry, reset, staged, trayNotice, stage, unstage, confirm, cancel, approveEdits, rejectEdits, download };
}
