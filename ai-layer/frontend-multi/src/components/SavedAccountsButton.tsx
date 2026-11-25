import { useEffect, useState } from "react";
import type { Credentials } from "../hooks/useSessions";

interface Props {
  /** Emails that already have a panel; they are skipped. */
  openEmails: string[];
  onOpen: (creds: Credentials[]) => Promise<string[]>;
}

/** Dev-server only: lists the accounts in ../test_accounts.working.json and logs each one in. */
export function SavedAccountsButton({ openEmails, onOpen }: Props) {
  const [accounts, setAccounts] = useState<Credentials[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    fetch("/__saved-accounts")
      .then((r) => r.json())
      .then((list) => setAccounts(Array.isArray(list) ? list.filter((a) => a?.email && a?.password) : []))
      .catch(() => setAccounts([])); // not on the dev server: no button
  }, []);

  const open = new Set(openEmails.map((e) => e.toLowerCase()));
  const todo = accounts.filter((a) => !open.has(a.email.toLowerCase()));

  if (accounts.length === 0) return null;

  async function loginAll() {
    setBusy(true);
    setNote("");
    try {
      if (todo.length === 0) return setNote("Everyone is already logged in.");
      const failed = await onOpen(todo);
      setNote(failed.length ? `Could not sign in: ${failed.join(", ")}` : "");
    } finally {
      setBusy(false);
    }
  }

  // Always clickable: after a session ends (panel closed or expired) one click brings it back.
  return (
    <div className="saved">
      <button className="primary wide" type="button" disabled={busy} onClick={loginAll}>
        {busy ? "Logging in…" : todo.length === 0 ? "Log in all" : `Log in all (${todo.length} not logged in)`}
      </button>
      {note && <p className={todo.length === 0 && !busy ? "hint" : "error"} role="alert">{note}</p>}
    </div>
  );
}
