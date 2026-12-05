import { useEffect, useId, useRef, useState } from "react";

const OPENED = "agtive:popover-opened";

/**
 * Open/close state of a popover or menu. It closes on Escape, on a click outside `ref`, and when another popover
 * opens, so two panels never sit on top of each other.
 */
export function usePopover() {
  const id = useId();
  const ref = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onOther = (e: Event) => {
      if ((e as CustomEvent<string>).detail !== id) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    window.addEventListener(OPENED, onOther);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener(OPENED, onOther);
    };
  }, [open, id]);

  function toggle() {
    if (!open) window.dispatchEvent(new CustomEvent(OPENED, { detail: id }));
    setOpen(!open);
  }

  return { open, setOpen, toggle, ref };
}
