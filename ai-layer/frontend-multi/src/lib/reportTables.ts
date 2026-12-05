import type { Cell, TableBlock } from "../api/types";
import { labelOf } from "./format";

const MAX_ROWS = 100;
const MAX_COLUMNS = 8;
const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

function cell(v: unknown): Cell {
  if (v === null || v === undefined) return null;
  if (typeof v === "number" || typeof v === "string") return v;
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return JSON.stringify(v);
}

/** Every list of records inside a tool result (up to 3 levels deep) as a table. Other data is left to `jsonText`. */
export function tablesFrom(data: unknown, title = "Rows", depth = 0): TableBlock[] {
  if (Array.isArray(data)) {
    const rows = data.filter(isRecord);
    if (rows.length >= 1 && rows.length === data.length) {
      const keys = [...new Set(rows.slice(0, 20).flatMap((r) => Object.keys(r)))].slice(0, MAX_COLUMNS);
      return [
        {
          type: "table",
          title,
          columns: keys.map((key) => ({ key, label: labelOf(key), kind: rows.every((r) => typeof r[key] === "number" || r[key] == null) ? ("number" as const) : ("text" as const) })),
          rows: rows.slice(0, MAX_ROWS).map((r) => Object.fromEntries(keys.map((k) => [k, cell(r[k])]))),
          total_rows: rows.length,
          truncated: rows.length > MAX_ROWS,
        },
      ];
    }
    return [];
  }
  if (isRecord(data) && depth < 3) return Object.entries(data).flatMap(([k, v]) => tablesFrom(v, depth === 0 ? labelOf(k) : `${title}: ${labelOf(k)}`, depth + 1));
  return [];
}

/** The data as indented text, for results that have no list of rows. */
export function jsonText(data: unknown): string {
  try {
    return JSON.stringify(data, null, 2) ?? "";
  } catch {
    return String(data);
  }
}
