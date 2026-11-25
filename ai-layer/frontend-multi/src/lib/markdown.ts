import DOMPurify from "dompurify";
import { marked } from "marked";

marked.setOptions({ gfm: true, breaks: true });

// Links in answers open in a new tab and can't touch this page.
DOMPurify.addHook("afterSanitizeAttributes", (node) => {
  if (node.tagName === "A") {
    node.setAttribute("target", "_blank");
    node.setAttribute("rel", "noopener noreferrer");
  }
});

/** Markdown from the model -> safe HTML. Raw HTML in the text is removed by the sanitizer. */
export function renderMarkdown(text: string): string {
  const html = marked.parse(text, { async: false }) as string;
  const safe = DOMPurify.sanitize(html);
  // Wide tables scroll sideways inside the bubble instead of stretching the page.
  return safe.replace(/<table/g, '<div class="table-wrap"><table').replace(/<\/table>/g, "</table></div>");
}
