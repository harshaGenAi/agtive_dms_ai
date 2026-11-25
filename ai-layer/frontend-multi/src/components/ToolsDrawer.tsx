import { useState } from "react";
import type { ToolInfo } from "../api/types";

interface Props {
  tools: ToolInfo[];
  onClose: () => void;
}

/** What this user's assistant can look up: handy for checking a role gets the tools it should. */
export function ToolsDrawer({ tools, onClose }: Props) {
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const shown = q ? tools.filter((t) => t.name.toLowerCase().includes(q) || (t.module ?? "").toLowerCase().includes(q)) : tools;

  return (
    <aside className="tools" aria-label="Tools this user can use">
      <div className="tools-head">
        <strong>Tools ({tools.length})</strong>
        <button type="button" className="icon" onClick={onClose} aria-label="Hide tools" title="Hide">×</button>
      </div>
      <input type="search" placeholder="Search tools" aria-label="Search tools" value={query} onChange={(e) => setQuery(e.target.value)} />
      <ul>
        {shown.map((t) => (
          <li key={t.name}>
            <span>{t.name}</span>
            {t.module && <em>{t.module}</em>}
          </li>
        ))}
        {shown.length === 0 && <li className="none">No tool matches “{query}”.</li>}
      </ul>
    </aside>
  );
}
