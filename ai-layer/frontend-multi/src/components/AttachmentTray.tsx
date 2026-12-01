import { isPdf, isZip, type StagedFile } from "../lib/attachments";
import { StagedChip, stagedStatus } from "./StagedChip";

interface Props {
  staged: StagedFile[];
  /** Why a picked file was refused (wrong type, too many), if any. */
  notice: string | null;
  onRemove: (localId: string) => void;
}

/** The files waiting to be sent, shown above the text box. Nothing is sent until the user sends the message. */
export function AttachmentTray({ staged, notice, onRemove }: Props) {
  const zipStaged = staged.some((f) => f.state !== "error" && isZip(f.name));
  const pdfCount = staged.filter((f) => f.state !== "error" && isPdf(f.name)).length;
  const status = [...staged.map((f) => `${f.name}: ${stagedStatus(f)}`), notice ?? ""].filter(Boolean).join(". ");

  return (
    <>
      {/* Always rendered so that screen readers announce changes to it. */}
      <p className="sr-only" aria-live="polite">
        {status}
      </p>
      {(staged.length > 0 || notice) && (
        <div className="tray">
          {staged.length > 0 && (
            <ul role="list" aria-label="Files to send">
              {staged.map((f) => (
                <StagedChip key={f.localId} file={f} zipStaged={zipStaged} pdfCount={pdfCount} onRemove={onRemove} />
              ))}
            </ul>
          )}
          {notice && <p className="error tray-notice">{notice}</p>}
        </div>
      )}
    </>
  );
}
