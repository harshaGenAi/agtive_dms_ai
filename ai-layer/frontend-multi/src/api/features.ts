import { errorOf } from "./client";
import type { Alert, Conversation, Usage, ConversationSummary, ExportFormat, Preferences, Rating, ReportRun, ReportSummary } from "./types";

const headers = (token: string, json = false): Record<string, string> => ({ Authorization: `Bearer ${token}`, ...(json ? { "Content-Type": "application/json" } : {}) });

async function call<T>(token: string, path: string, init: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const r = await fetch(path, {
    method: init.method ?? "GET",
    headers: headers(token, init.body !== undefined),
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
    signal: init.signal,
  });
  if (!r.ok) throw await errorOf(r);
  return r.json();
}

// ----- history (503 when the service has no database) -----

export async function listConversations(token: string, limit: number, offset: number, signal?: AbortSignal): Promise<ConversationSummary[]> {
  return (await call<{ items: ConversationSummary[] }>(token, `/conversations?limit=${limit}&offset=${offset}`, { signal })).items;
}

export const getConversation = (token: string, id: string) => call<Conversation>(token, `/conversations/${encodeURIComponent(id)}`);

export const deleteConversation = (token: string, id: string) => call<{ deleted: boolean }>(token, `/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });

// ----- feedback, export, reports -----

export const sendFeedback = (token: string, sessionId: string, messageIndex: number, rating: Rating, reason?: string) =>
  call<{ saved: boolean }>(token, "/feedback", {
    method: "POST",
    body: { session_id: sessionId, message_index: messageIndex, rating, ...(reason ? { reason } : {}) },
  });

/** The caller's votes in one chat, as message index to rating. */
export async function myVotes(token: string, sessionId: string): Promise<Record<number, Rating>> {
  const r = await call<{ items: { message_index: number; rating: Rating }[] }>(token, `/feedback/mine?session_id=${encodeURIComponent(sessionId)}`);
  return Object.fromEntries(r.items.map((i) => [i.message_index, i.rating]));
}

/** Asks for an xlsx or pdf of one answer and saves it under the name the server gives it. */
export async function exportAnswer(token: string, sessionId: string, messageIndex: number, format: ExportFormat): Promise<void> {
  const r = await fetch("/export", {
    method: "POST",
    headers: headers(token, true),
    body: JSON.stringify({ session_id: sessionId, message_index: messageIndex, format }),
  });
  if (!r.ok) throw await errorOf(r);
  const disposition = r.headers.get("Content-Disposition") ?? "";
  const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)?.[1];
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name ? decodeURIComponent(name) : `answer.${format}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export const saveReport = (token: string, sessionId: string, messageIndex: number, title: string) =>
  call<ReportSummary>(token, "/reports", { method: "POST", body: { session_id: sessionId, message_index: messageIndex, title } });

export async function listReports(token: string): Promise<ReportSummary[]> {
  return (await call<{ items: ReportSummary[] }>(token, "/reports")).items;
}

export const runReport = (token: string, id: string) => call<ReportRun>(token, `/reports/${encodeURIComponent(id)}/run`, { method: "POST" });

export const deleteReport = (token: string, id: string) => call<{ deleted: boolean }>(token, `/reports/${encodeURIComponent(id)}`, { method: "DELETE" });

// ----- preferences -----

export const getPreferences = (token: string) => call<Preferences>(token, "/preferences");

export const updatePreferences = (token: string, patch: Partial<Preferences>) => call<Preferences>(token, "/preferences", { method: "PUT", body: patch });

// ----- alerts -----

export async function listAlerts(token: string, signal?: AbortSignal): Promise<Alert[]> {
  return (await call<{ items: Alert[] }>(token, "/alerts", { signal })).items;
}

export const snoozeAlert = (token: string, ruleId: string, days: number) =>
  call<{ hidden_until: string }>(token, `/alerts/${encodeURIComponent(ruleId)}/snooze`, { method: "POST", body: { days } });

export const dismissAlert = (token: string, ruleId: string) => call<{ hidden_until: string }>(token, `/alerts/${encodeURIComponent(ruleId)}/dismiss`, { method: "POST" });

// ----- usage -----

/** The caller's own token use (503 when the service has no database). */
export const myUsage = (token: string, signal?: AbortSignal) => call<Usage>(token, "/usage/me", { signal });
