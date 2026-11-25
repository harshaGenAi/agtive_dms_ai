import { useState } from "react";
import { BroadcastBar } from "./components/BroadcastBar";
import { Sidebar, type Selection } from "./components/Sidebar";
import { UserPanel } from "./components/UserPanel";
import { useSessions } from "./hooks/useSessions";

export function App() {
  const { panels, add, addMany, remove, clear } = useSessions();
  const [broadcast, setBroadcast] = useState<{ id: number; text: string } | null>(null);
  const [selection, setSelection] = useState<Selection>("all");

  // If the selected user's panel is gone (closed or expired), fall back to showing everyone.
  const selected: Selection = panels.some((p) => p.id === selection) ? selection : "all";

  return (
    <div className="shell">
      <Sidebar panels={panels} selected={selected} onSelect={setSelection} onAdd={add} onAddMany={addMany} onCloseAll={clear} />
      <main className="main">
        {panels.length === 0 ? (
          <div className="empty">
            <h1>Test every role at once</h1>
            <p>Log in several users, then chat with each side by side or ask them all the same question.</p>
            <p className="hint">Start with Log in all in the sidebar.</p>
          </div>
        ) : (
          // Every panel stays mounted and is only hidden, so a chat carries on where it was when you switch views.
          <div className={selected === "all" ? "stage" : "stage single"}>
            {panels.map((p) => (
              <UserPanel
                key={p.id}
                panel={p}
                broadcast={broadcast}
                view={selected === "all" ? "grid" : selected === p.id ? "full" : "hidden"}
                onClose={() => remove(p.id)}
                onOpen={() => setSelection(p.id)}
              />
            ))}
          </div>
        )}
        {selected === "all" && (
          <BroadcastBar disabled={panels.length === 0} count={panels.length} onSend={(text) => setBroadcast((b) => ({ id: (b?.id ?? 0) + 1, text }))} />
        )}
      </main>
    </div>
  );
}
