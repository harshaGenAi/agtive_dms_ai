import { useState } from "react";

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked: nothing useful to do */
    }
  }

  return (
    <button type="button" className="ghost small" onClick={copy} aria-label="Copy answer">
      {copied ? "Copied" : "Copy"}
    </button>
  );
}
