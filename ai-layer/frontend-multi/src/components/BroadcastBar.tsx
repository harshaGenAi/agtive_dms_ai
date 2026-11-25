import { useState, type FormEvent } from "react";

interface Props {
  onSend: (text: string) => void;
  disabled: boolean;
  count: number;
}

export function BroadcastBar({ onSend, disabled, count }: Props) {
  const [text, setText] = useState("");

  function submit(e: FormEvent) {
    e.preventDefault();
    const t = text.trim();
    if (!t) return;
    onSend(t);
    setText("");
  }

  return (
    <form className="broadcast" onSubmit={submit}>
      <input
        placeholder={disabled ? "Log in a user to ask a question" : `Ask all ${count} ${count === 1 ? "user" : "users"} the same question`}
        aria-label="Question for all panels"
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={disabled}
      />
      <button className="primary" type="submit" disabled={disabled || !text.trim()}>
        Ask everyone
      </button>
    </form>
  );
}
