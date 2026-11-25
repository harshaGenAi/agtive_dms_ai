import { useRef, useState, type ChangeEvent, type FormEvent, type KeyboardEvent } from "react";

interface Props {
  busy: boolean;
  onSend: (text: string) => void;
  /** A file was picked: the chat uploads it at once and starts a turn, so nothing stays pending here. */
  onAttach: (file: File) => void;
}

export function Composer({ busy, onSend, onAttach }: Props) {
  const [text, setText] = useState("");
  const picker = useRef<HTMLInputElement>(null);

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (!text.trim() || busy) return;
    onSend(text);
    setText("");
  }

  function picked(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // so picking the same file again still fires
    if (file && !busy) onAttach(file);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      <input ref={picker} type="file" accept=".csv,.xlsx,.zip" hidden onChange={picked} aria-label="Attach a .csv, .xlsx or .zip file" />
      <button type="button" className="icon attach" onClick={() => picker.current?.click()} disabled={busy} aria-label="Attach a file" title="Attach a .csv, .xlsx or .zip file">
        📎
      </button>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Type a question and press Enter"
        maxLength={2000}
        rows={1}
      />
      <button className="primary" type="submit" disabled={busy || !text.trim()}>
        Send
      </button>
    </form>
  );
}
