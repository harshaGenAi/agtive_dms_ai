import { useState, type FormEvent } from "react";

interface Props {
  onAdd: (email: string, password: string) => Promise<void>;
}

export function AddUserForm({ onAdd }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onAdd(email.trim(), password);
      setEmail("");
      setPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="add-user" onSubmit={submit}>
      <input type="email" placeholder="Email" aria-label="Email" autoComplete="off" name="add-user-email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      <input type="password" placeholder="Password" aria-label="Password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      <button className="secondary wide" type="submit" disabled={busy}>
        {busy ? "Adding…" : "Add user"}
      </button>
      <p className="error" role="alert">{error}</p>
    </form>
  );
}
