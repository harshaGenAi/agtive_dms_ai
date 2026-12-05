import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type FormEvent, type KeyboardEvent } from "react";
import { ATTACH_ACCEPT, type StagedFile } from "../lib/attachments";
import { AttachmentTray } from "./AttachmentTray";

interface Props {
  busy: boolean;
  /** Files picked or dropped, shown in the tray above the text box until the message is sent. */
  staged: StagedFile[];
  trayNotice: string | null;
  /** Sends the text (may be empty) with the tray's ready files. False when nothing was sent. */
  onSend: (text: string) => boolean;
  /** Files were picked or dropped: they upload in the background; no turn starts. */
  onStage: (files: File[]) => void;
  onUnstage: (localId: string) => void;
  /** Puts text in the box without sending it (a new id each time, so the same text can be set again). */
  prefill?: { id: number; text: string } | null;
}

const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer.types).includes("Files");

export function Composer({ busy, staged, trayNotice, onSend, onStage, onUnstage, prefill }: Props) {
  const [text, setText] = useState("");
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!prefill) return;
    setText(prefill.text);
    box.current?.focus();
  }, [prefill]);

  const uploading = staged.some((f) => f.state === "uploading");
  const canSend = !busy && !uploading && (text.trim() !== "" || staged.some((f) => f.state === "ready"));

  function submit(e?: FormEvent) {
    e?.preventDefault();
    if (!canSend) return;
    if (onSend(text)) setText("");
  }

  function picked(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []); // copy before clearing the input
    e.target.value = ""; // so picking the same file again still fires
    if (files.length) onStage(files);
    box.current?.focus();
  }

  function remove(localId: string) {
    onUnstage(localId);
    box.current?.focus(); // the removed button is gone: keep focus in the composer
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  }

  function dragOver(e: DragEvent<HTMLFormElement>) {
    if (!hasFiles(e)) return;
    e.preventDefault(); // allows the drop
    e.dataTransfer.dropEffect = "copy";
    setDragging(true);
  }

  function dragLeave(e: DragEvent<HTMLFormElement>) {
    if (e.relatedTarget instanceof Node && e.currentTarget.contains(e.relatedTarget)) return; // moved onto a child
    setDragging(false);
  }

  function drop(e: DragEvent<HTMLFormElement>) {
    if (!hasFiles(e)) return;
    e.preventDefault(); // keep the browser from opening the file
    setDragging(false);
    onStage(Array.from(e.dataTransfer.files)); // the hook refuses other types with the same message as the picker
    box.current?.focus();
  }

  return (
    <form className={dragging ? "composer dragging" : "composer"} onSubmit={submit} onDragEnter={dragOver} onDragOver={dragOver} onDragLeave={dragLeave} onDrop={drop}>
      <AttachmentTray staged={staged} notice={trayNotice} onRemove={remove} />
      <div className="composer-row">
        <input ref={picker} type="file" accept={ATTACH_ACCEPT} multiple hidden onChange={picked} aria-label="Attach .csv, .xlsx, .zip or .pdf files" />
        <button type="button" className="icon attach" onClick={() => picker.current?.click()} aria-label="Attach files" title="Attach .csv, .xlsx, .zip or .pdf files">
          📎
        </button>
        <textarea
          ref={box}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={staged.length ? "Add a message, or press Enter to send the files" : "Type a question and press Enter"}
          aria-label="Message"
          maxLength={2000}
          rows={1}
        />
        <button className="primary" type="submit" disabled={!canSend} title={uploading ? "Waiting for the upload" : undefined}>
          Send
        </button>
      </div>
    </form>
  );
}
