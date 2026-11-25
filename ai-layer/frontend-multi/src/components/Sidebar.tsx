import type { CSSProperties } from "react";
import type { Credentials, Panel } from "../hooks/useSessions";
import { accentFor, initials } from "../lib/roles";
import { AddUserForm } from "./AddUserForm";
import { SavedAccountsButton } from "./SavedAccountsButton";

/** "all" shows every chat side by side; otherwise the id of the one panel shown full screen. */
export type Selection = "all" | string;

interface Props {
  panels: Panel[];
  selected: Selection;
  onSelect: (selection: Selection) => void;
  onAdd: (email: string, password: string) => Promise<void>;
  onAddMany: (creds: Credentials[]) => Promise<string[]>;
  onCloseAll: () => void;
}

export function Sidebar({ panels, selected, onSelect, onAdd, onAddMany, onCloseAll }: Props) {
  return (
    <aside className="side">
      <div className="brand">
        <span className="logo" aria-hidden>A</span>
        <div>
          <strong>Agtive Assistant</strong>
          <span>Multi-user test bench</span>
        </div>
      </div>

      <SavedAccountsButton openEmails={panels.map((p) => p.email ?? "")} onOpen={onAddMany} />

      <section>
        <h2>Add one user</h2>
        <AddUserForm onAdd={onAdd} />
      </section>

      <section className="people">
        <h2>Logged in ({panels.length})</h2>
        {panels.length === 0 ? (
          <p className="hint">Nobody yet. Log in all saved accounts, or add one user above.</p>
        ) : (
          <ul>
            <li>
              <button type="button" className={selected === "all" ? "on" : ""} aria-pressed={selected === "all"} onClick={() => onSelect("all")}>
                <span className="avatar sm all" aria-hidden>{panels.length}</span>
                <span className="txt">
                  <strong>All users</strong>
                  <span>Every chat side by side</span>
                </span>
              </button>
            </li>
            {panels.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  className={selected === p.id ? "on" : ""}
                  aria-pressed={selected === p.id}
                  onClick={() => onSelect(p.id)}
                  style={{ "--accent": accentFor(p.orgType, p.role) } as CSSProperties}
                >
                  <span className="avatar sm" aria-hidden>{initials(p.username)}</span>
                  <span className="txt">
                    <strong>{p.username}</strong>
                    <span>{p.role}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {panels.length > 1 && (
          <button type="button" className="textbtn" onClick={onCloseAll}>
            Close all panels
          </button>
        )}
      </section>
    </aside>
  );
}
