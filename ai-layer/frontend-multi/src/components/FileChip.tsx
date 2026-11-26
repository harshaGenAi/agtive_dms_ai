import { useState } from "react";
import type { FileRef } from "../api/types";

interface Props {
  file: FileRef;
  /** Downloads the file; resolves with an error message when it failed. Omit for a plain (non-downloadable) chip. */
  onDownload?: (file: FileRef) => Promise<string | null>;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** A file reference: the user's attachment (plain) or a template / failed-rows file the user can download. */
export function FileChip({ file, onDownload }: Props) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!onDownload || (file.kind !== "template" && file.kind !== "failed_rows")) {
    return (
      <span className="filechip">
        <span aria-hidden>📎</span> {file.name} <span className="mute">{formatSize(file.size)}</span>
      </span>
    );
  }

  async function click() {
    setWorking(true);
    setError(null);
    setError(await onDownload!(file));
    setWorking(false);
  }

  return (
    <span className="filechip-wrap">
      <button type="button" className="filechip download" onClick={click} disabled={working} aria-label={`Download ${file.name}`}>
        <span aria-hidden>⬇</span> {file.name} <span className="mute">{formatSize(file.size)}</span>
      </button>
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
    </span>
  );
}
