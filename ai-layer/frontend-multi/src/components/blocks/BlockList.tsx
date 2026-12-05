import type { Block } from "../../api/types";
import { ChartBlock } from "./ChartBlock";
import { InsightCard } from "./InsightCard";
import { TableBlock } from "./TableBlock";

const isList = (v: unknown): v is unknown[] => Array.isArray(v);

/** Whether a stored block has the fields its renderer reads: old or odd data is skipped, never thrown on. */
function usable(b: Block): boolean {
  if (!b || typeof b !== "object") return false;
  if (b.type === "table") return isList(b.columns) && isList(b.rows) && b.columns.length > 0;
  if (b.type === "chart") return isList(b.labels) && isList(b.series) && b.series.every((s) => s && isList(s.values));
  if (b.type === "insight") return typeof b.title === "string";
  return false;
}

/** Insight cards, charts and tables in the order the server sent them. */
export function BlockList({ blocks }: { blocks: Block[] | undefined | null }) {
  const shown = (blocks ?? []).filter(usable);
  if (shown.length === 0) return null;
  return (
    <div className="blocks">
      {shown.map((b, i) =>
        b.type === "table" ? <TableBlock key={i} block={b} /> : b.type === "chart" ? <ChartBlock key={i} block={b} /> : <InsightCard key={i} block={b as import("../../api/types").InsightBlock} />,
      )}
    </div>
  );
}
