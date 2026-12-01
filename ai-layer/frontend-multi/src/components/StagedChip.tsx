import { COMPANION_HINT, DOCS_HINT, extensionOf, MIN_BRAND_PDFS, needsDocuments, PROBLEM_TEXT, type StagedFile } from "../lib/attachments";
import { formatSize } from "./FileChip";

interface Props {
  file: StagedFile;
  /** True when a .zip is also in the tray, so the "attach the ZIP too" hint is not needed. */
  zipStaged: boolean;
  /** How many .pdf files are in the tray, for the brand-documents hint. */
  pdfCount: number;
  onRemove: (localId: string) => void;
}

/** What the chip's status line says; also used for the tray's screen-reader announcement. */
export function stagedStatus(file: StagedFile): string {
  if (file.state === "uploading") return "Uploading";
  if (file.state === "error") return file.error;
  return "Ready";
}

/** One staged file: type label, name, size, state, an optional note from the server's inspection, and remove. */
export function StagedChip({ file, zipStaged, pdfCount, onRemove }: Props) {
  const ext = extensionOf(file.name)?.slice(1).toUpperCase() ?? "FILE";
  const insp = file.state === "ready" ? file.upload.inspection : undefined;
  const note = insp?.problem
    ? PROBLEM_TEXT[insp.problem]
    : insp?.needs_companion && !zipStaged
      ? COMPANION_HINT
      : needsDocuments(insp) && pdfCount < MIN_BRAND_PDFS
        ? DOCS_HINT
        : null;

  return (
    <li className={`staged ${file.state}`} role="listitem">
      <span className="ext" aria-hidden>
        {ext}
      </span>
      <span className="info">
        <span className="name" title={file.name}>
          {file.name}
        </span>
        <span className="state">
          {file.state === "uploading" && <span className="spin" aria-hidden />}
          <span className="mute">{formatSize(file.size)}</span>
          <span className={file.state === "error" ? "err-text" : "mute"}>{stagedStatus(file)}</span>
        </span>
        {note && <span className="note">{note}</span>}
      </span>
      <button type="button" className="icon remove" onClick={() => onRemove(file.localId)} aria-label={`Remove ${file.name}`} title="Remove">
        ×
      </button>
    </li>
  );
}
