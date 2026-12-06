import { useState } from "react";
import { usePopover } from "../hooks/usePopover";
import { LANGUAGES, PERIODS, type Preferences, type Usage } from "../api/types";
import { UsageSummary } from "./UsageSummary";

interface Props {
  /** Null when preferences are not available (history is off). */
  prefs: Preferences | null;
  /** The language picked in this session, if any. */
  language: string | null;
  error: string | null;
  /** The caller's own usage; null until loaded (and when history is off). */
  usage: Usage | null;
  usageError: string | null;
  onLanguage: (code: string) => void;
  onSave: (patch: Partial<Preferences>) => Promise<string | null>;
}

const MAX_FAVOURITES = 10;

/** Language, default period and favourite questions. */
export function SettingsPopover({ prefs, language, error, usage, usageError, onLanguage, onSave }: Props) {
  const { open, toggle, ref } = usePopover();
  const [draft, setDraft] = useState("");

  const favourites = prefs?.favourite_questions ?? [];

  async function add() {
    const q = draft.trim();
    if (!q || favourites.includes(q)) return;
    if ((await onSave({ favourite_questions: [...favourites, q] })) === null) setDraft("");
  }

  return (
    <span className="menu-wrap" ref={ref}>
      <button type="button" className="ghost small" aria-expanded={open} aria-haspopup="dialog" onClick={toggle}>
        Settings
      </button>
      {open && (
        <div className="popover settings" role="dialog" aria-label="Settings">
          <label>
            <span className="mute">Answer language</span>
            <select
              value={language ?? prefs?.language ?? "en"}
              onChange={(e) => {
                onLanguage(e.target.value);
                if (prefs) void onSave({ language: e.target.value });
              }}
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code} lang={l.code}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
          {prefs ? (
            <>
              <label>
                <span className="mute">Default period</span>
                <select value={prefs.default_period} onChange={(e) => void onSave({ default_period: e.target.value })}>
                  {PERIODS.map((p) => (
                    <option key={p.value} value={p.value}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
              <div>
                <span className="mute">Favourite questions</span>
                <ul className="fav-list">
                  {favourites.map((q) => (
                    <li key={q}>
                      <span>{q}</span>
                      <button type="button" className="ghost small" onClick={() => void onSave({ favourite_questions: favourites.filter((f) => f !== q) })} aria-label={`Remove ${q}`}>
                        Remove
                      </button>
                    </li>
                  ))}
                </ul>
                {favourites.length < MAX_FAVOURITES && (
                  <form
                    className="inline-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void add();
                    }}
                  >
                    <input value={draft} maxLength={200} placeholder="Add a question" aria-label="New favourite question" onChange={(e) => setDraft(e.target.value)} />
                    <button type="submit" className="ghost small" disabled={!draft.trim()}>
                      Add
                    </button>
                  </form>
                )}
              </div>
            </>
          ) : (
            <p className="mute">The default period and favourite questions are saved with the chat history, which is not set up here. The language applies to this session only.</p>
          )}
          {prefs && <UsageSummary usage={usage} error={usageError} />}
          {error && <p className="error" role="alert">{error}</p>}
        </div>
      )}
    </span>
  );
}
