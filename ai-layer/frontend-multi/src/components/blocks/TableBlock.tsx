import { useMemo, useState } from "react";
import type { TableBlock as Table } from "../../api/types";
import { compareCells, formatCell } from "../../lib/format";

const NUMERIC = new Set(["number", "money", "percent"]);

/** A table of rows from a tool. Click a header to sort. Text is rendered as plain text. */
export function TableBlock({ block }: { block: Table }) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);

  const rows = useMemo(() => {
    if (!sort) return block.rows;
    return [...block.rows].sort((a, b) => compareCells(a[sort.key], b[sort.key], sort.dir));
  }, [block.rows, sort]);

  function toggle(key: string) {
    setSort((s) => (s?.key !== key ? { key, dir: 1 } : s.dir === 1 ? { key, dir: -1 } : null));
  }

  const total = block.total_rows ?? block.rows.length;
  const truncated = block.truncated || total > block.rows.length;

  return (
    <figure className="block table-block">
      <figcaption>{block.title}</figcaption>
      <div className="table-wrap">
        <table className="data">
          <thead>
            <tr>
              {block.columns.map((c) => {
                const active = sort?.key === c.key;
                return (
                  <th key={c.key} scope="col" className={NUMERIC.has(c.kind) ? "num" : undefined} aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                    <button type="button" onClick={() => toggle(c.key)} title={`Sort by ${c.label}`}>
                      {c.label}
                      <span aria-hidden>{active ? (sort.dir === 1 ? " \u25B2" : " \u25BC") : ""}</span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                {block.columns.map((c) => (
                  <td key={c.key} className={NUMERIC.has(c.kind) ? "num" : undefined}>
                    {formatCell(row[c.key], c.kind)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {truncated && (
        <p className="mute note">
          Showing {block.rows.length} of {total}
        </p>
      )}
    </figure>
  );
}
