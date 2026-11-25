import { memo, useMemo } from "react";
import { renderMarkdown } from "../lib/markdown";

/** Renders model text as formatted, sanitized markdown. Re-renders cheaply while streaming. */
export const Markdown = memo(function Markdown({ text }: { text: string }) {
  const html = useMemo(() => renderMarkdown(text), [text]);
  return <div className="md" dangerouslySetInnerHTML={{ __html: html }} />;
});
