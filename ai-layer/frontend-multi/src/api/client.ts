import { readSse } from "./sse";
import { ApiError, type ChatResult, type Session, type StreamHandlers, type ToolInfo } from "./types";

async function errorOf(r: Response): Promise<ApiError> {
  const body = await r.json().catch(() => ({}));
  return new ApiError(body.detail || `Request failed (${r.status})`, r.status);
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
): Promise<ChatResult> {
  const r = await fetch("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ message, session_id: sessionId }),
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
    else if (event === "done") {
      result = d;
      handlers.onDone?.(d);
    } else if (event === "error") throw new ApiError(d.detail, d.status);
  }
  if (!result) throw new ApiError("The answer was cut off. Please try again.", 0);
  return result;
}
