import { readSse } from "./sse";
import { ApiError, type ChatResult, type FileRef, type Session, type StreamHandlers, type ToolInfo, type UploadedFile } from "./types";

export async function errorOf(r: Response): Promise<ApiError> {
  const body = await r.json().catch(() => ({}));
  // `detail` is a string, except for validation errors (a list or object): never show that raw.
  const detail = typeof body.detail === "string" && body.detail ? body.detail : "";
  if (r.status === 429) {
    // A per-minute limit sends Retry-After; the daily limit does not and explains itself in the body.
    const wait = Number(r.headers.get("Retry-After"));
    if (Number.isFinite(wait) && wait > 0) return new ApiError(`You are asking too fast, try again in ${Math.ceil(wait)} seconds.`, 429);
    return new ApiError(detail || "You are asking too fast, please try again in a moment.", 429);
  }
  if (r.status === 409) return new ApiError(detail || "Your previous request is still running. Please try again in a moment.", 409);
  return new ApiError(detail || `Request failed (${r.status})`, r.status);
}

export async function login(email: string, password: string): Promise<Session> {
  const r = await fetch("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!r.ok) throw await errorOf(r);
  const d = await r.json();
  return { accessToken: d.access_token, username: d.username ?? d.email ?? "", role: d.role ?? "", orgType: d.org_type ?? "" };
}

export async function fetchTools(token: string): Promise<ToolInfo[]> {
  const r = await fetch("/tools", { headers: { Authorization: `Bearer ${token}` } });
  if (!r.ok) throw await errorOf(r);
  return (await r.json()).tools;
}

/** Sends one question and reports the answer as it is written. Resolves with the final result. */
export async function streamChat(
  token: string,
  message: string,
  sessionId: string | null,
  handlers: StreamHandlers,
  signal?: AbortSignal,
  fileIds: string[] = [],
  language?: string | null,
): Promise<ChatResult> {
  // Streams are never retried by the client, so no Idempotency-Key is sent. `language` only when the user picked one.
  const r = await fetch("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message, session_id: sessionId, file_ids: fileIds, ...(language ? { language } : {}) }),
    signal,
  });
  if (!r.ok || !r.body) throw await errorOf(r);

  let result: ChatResult | null = null;
  for await (const { event, data } of readSse(r.body)) {
    const d = JSON.parse(data);
    if (event === "session") handlers.onSession?.(d.session_id);
    else if (event === "token") handlers.onToken?.(d.text);
    else if (event === "tool") handlers.onTool?.();
    else if (event === "followups") handlers.onFollowups?.(Array.isArray(d.questions) ? d.questions : []);
    else if (event === "files") handlers.onFiles?.(Array.isArray(d.files) ? d.files : []);
    else if (event === "card") {
      if (d.card) handlers.onCard?.(d.card);
    } else if (event === "done") {
      result = d;
      handlers.onDone?.(d);
    } else if (event === "error") throw new ApiError(d.detail, d.status);
  }
  if (!result) throw new ApiError("The answer was cut off. Please try again.", 0);
  return result;
}

const auth = (token: string) => ({ Authorization: `Bearer ${token}` });

/** Uploads one file for the assistant to look at. The server's `detail` is the error message. */
export async function uploadFile(token: string, file: File, signal?: AbortSignal): Promise<UploadedFile> {
  const form = new FormData();
  form.append("file", file);
  const r = await fetch("/chat/files", { method: "POST", headers: auth(token), body: form, signal });
  if (!r.ok) throw await errorOf(r);
  return r.json();
}

/** Downloads a file the assistant made. The token is a header, so this fetches the bytes and saves them. */
export async function downloadFile(token: string, ref: FileRef): Promise<void> {
  const r = await fetch(`/chat/files/${encodeURIComponent(ref.file_id)}`, { headers: auth(token) });
  if (!r.ok) throw await errorOf(r);
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = ref.name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export async function confirmFile(token: string, id: string, signal?: AbortSignal): Promise<void> {
  const r = await fetch(`/chat/files/${encodeURIComponent(id)}/confirm`, { method: "POST", headers: auth(token), signal });
  if (!r.ok) throw await errorOf(r);
}

export async function deleteFile(token: string, id: string, signal?: AbortSignal): Promise<void> {
  const r = await fetch(`/chat/files/${encodeURIComponent(id)}`, { method: "DELETE", headers: auth(token), signal });
  if (!r.ok) throw await errorOf(r);
}

/** Applies the proposed edits to the working copy. A 409 `detail` says why it was refused. */
export async function approveEdits(token: string, id: string, proposalId: string, signal?: AbortSignal): Promise<void> {
  await postProposal(token, id, "approve", proposalId, "Could not apply: please try again", signal);
}

export async function rejectEdits(token: string, id: string, proposalId: string, signal?: AbortSignal): Promise<void> {
  await postProposal(token, id, "reject", proposalId, "Could not reject: please try again", signal);
}

/** Approve and reject name the proposal the user saw, so a replaced one is refused (409). */
async function postProposal(token: string, id: string, action: "approve" | "reject", proposalId: string, fallback: string, signal?: AbortSignal) {
  const r = await fetch(`/chat/files/${encodeURIComponent(id)}/edits/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth(token) },
    body: JSON.stringify({ proposal_id: proposalId }),
    signal,
  });
  if (!r.ok) {
    const err = await errorOf(r);
    throw r.status === 422 ? new ApiError(fallback, 422) : err;
  }
}
