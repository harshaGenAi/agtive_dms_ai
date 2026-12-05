import type { Cell, ChartBlock, ColumnKind } from "../api/types";

const NUMBER = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const MONEY = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });
const COMPACT = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });

/** One table cell as plain text, by the column's kind. Anything unexpected is shown as it is. */
export function formatCell(value: Cell | undefined, kind: ColumnKind): string {
  if (value === null || value === undefined || value === "") return "-";
  if (kind === "number" || kind === "money" || kind === "percent") {
    if (typeof value !== "number") return String(value);
    if (kind === "money") return MONEY.format(value);
    return kind === "percent" ? `${NUMBER.format(value)}%` : NUMBER.format(value);
  }
  if (kind === "date" && typeof value === "string") {
    const d = new Date(`${value.slice(0, 10)}T00:00:00`);
    if (!Number.isNaN(d.getTime())) return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
  }
  return String(value);
}

/** A chart value with its unit (INR as money, qty and count as plain numbers). */
export function formatValue(value: number, unit: ChartBlock["unit"]): string {
  if (!Number.isFinite(value)) return "-";
  return unit === "INR" ? MONEY.format(value) : NUMBER.format(value);
}

/** A short form for axis ticks, such as 1.2L or 3.5Cr. */
export function formatTick(value: number): string {
  return COMPACT.format(value);
}

/** Sorts cells: numbers by value, text by locale, empty cells last whichever way it goes. Returns the order to apply. */
export function compareCells(a: Cell | undefined, b: Cell | undefined, dir: 1 | -1): number {
  const aEmpty = a === null || a === undefined;
  const bEmpty = b === null || b === undefined;
  if (aEmpty || bEmpty) return aEmpty === bEmpty ? 0 : aEmpty ? 1 : -1;
  if (typeof a === "number" && typeof b === "number") return (a - b) * dir;
  return String(a).localeCompare(String(b), undefined, { numeric: true }) * dir;
}

/** Turns a key such as order_status into "Order status". */
export function labelOf(key: string): string {
  const text = key.replace(/[_-]+/g, " ").trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : key;
}
