import { useId, useState } from "react";
import type { ChartBlock as Chart } from "../../api/types";
import { formatTick, formatValue } from "../../lib/format";

const W = 360;
const COLOURS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];
const colour = (i: number) => COLOURS[i % COLOURS.length];
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

type Props = { block: Chart };

/** Horizontal bars, one row per label, one bar per series. */
function Bars({ block }: Props) {
  const all = block.series.flatMap((s) => s.values);
  const lo = Math.min(0, ...all);
  const hi = Math.max(0, ...all) || 1;
  const left = 112;
  const right = 78;
  const span = hi - lo || 1;
  const x = (v: number) => left + ((v - lo) / span) * (W - left - right);
  const barH = 11;
  const row = block.series.length * barH + 9;
  const height = block.labels.length * row + 4;
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="chart-svg" aria-hidden>
      <line x1={x(0)} x2={x(0)} y1={0} y2={height} className="axis" />
      {block.labels.map((label, i) => (
        <g key={i} transform={`translate(0 ${i * row + 2})`}>
          <text x={left - 6} y={row / 2} textAnchor="end" dominantBaseline="middle" className="lbl">
            {clip(label, 18)}
            <title>{label}</title>
          </text>
          {block.series.map((s, j) => {
            const v = s.values[i] ?? 0;
            const x0 = Math.min(x(0), x(v));
            return (
              <g key={j}>
                <rect x={x0} y={j * barH + 2} width={Math.max(1, Math.abs(x(v) - x(0)))} height={barH - 2} rx={2} fill={colour(j)}>
                  <title>{`${label}, ${s.name}: ${formatValue(v, block.unit)}`}</title>
                </rect>
                <text x={Math.max(x(v), x(0)) + 4} y={j * barH + barH / 2 + 2} dominantBaseline="middle" className="val">
                  {formatTick(v)}
                </text>
              </g>
            );
          })}
        </g>
      ))}
    </svg>
  );
}

/** Lines over evenly spaced labels, with dots and a few value ticks. */
function Lines({ block }: Props) {
  const H = 190;
  const m = { l: 44, r: 10, t: 10, b: 26 };
  const all = block.series.flatMap((s) => s.values);
  const lo = Math.min(0, ...all);
  const hi = Math.max(0, ...all) || 1;
  const span = hi - lo || 1;
  const n = block.labels.length;
  const x = (i: number) => m.l + (n <= 1 ? (W - m.l - m.r) / 2 : (i / (n - 1)) * (W - m.l - m.r));
  const y = (v: number) => m.t + (1 - (v - lo) / span) * (H - m.t - m.b);
  const ticks = [lo, lo + span / 2, hi];
  const every = Math.max(1, Math.ceil(n / 6));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart-svg" aria-hidden>
      {ticks.map((t, i) => (
        <g key={i}>
          <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} className="grid" />
          <text x={m.l - 5} y={y(t)} textAnchor="end" dominantBaseline="middle" className="val">
            {formatTick(t)}
          </text>
        </g>
      ))}
      {block.labels.map((label, i) =>
        i % every === 0 || i === n - 1 ? (
          <text key={i} x={x(i)} y={H - 8} textAnchor="middle" className="lbl">
            {clip(label, 8)}
          </text>
        ) : null,
      )}
      {block.series.map((s, j) => (
        <g key={j}>
          <polyline fill="none" stroke={colour(j)} strokeWidth={2} strokeLinejoin="round" points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
          {s.values.map((v, i) => (
            <circle key={i} cx={x(i)} cy={y(v)} r={3} fill={colour(j)}>
              <title>{`${block.labels[i]}, ${s.name}: ${formatValue(v, block.unit)}`}</title>
            </circle>
          ))}
        </g>
      ))}
    </svg>
  );
}

/** One pie of the first series, with a legend beside it. */
function Pie({ block }: Props) {
  const values = (block.series[0]?.values ?? []).map((v) => Math.max(0, v));
  const total = values.reduce((a, b) => a + b, 0);
  if (total <= 0) return <p className="mute">Nothing to show.</p>;
  const R = 70;
  const cx = 80;
  const cy = 80;
  let angle = -Math.PI / 2;
  const slices = values.map((v, i) => {
    const sweep = (v / total) * Math.PI * 2;
    const a0 = angle;
    angle += sweep;
    const p = (a: number) => `${cx + R * Math.cos(a)} ${cy + R * Math.sin(a)}`;
    const d =
      sweep >= Math.PI * 2 - 1e-6
        ? `M ${cx - R} ${cy} A ${R} ${R} 0 1 1 ${cx + R} ${cy} A ${R} ${R} 0 1 1 ${cx - R} ${cy}`
        : `M ${cx} ${cy} L ${p(a0)} A ${R} ${R} 0 ${sweep > Math.PI ? 1 : 0} 1 ${p(angle)} Z`;
    return { d, i, v, share: (v / total) * 100 };
  });
  return (
    <div className="pie">
      <svg viewBox="0 0 160 160" className="chart-svg pie-svg" aria-hidden>
        {slices.map((s) => (
          <path key={s.i} d={s.d} fill={colour(s.i)} stroke="var(--surface)" strokeWidth={1.5}>
            <title>{`${block.labels[s.i]}: ${formatValue(s.v, block.unit)} (${s.share.toFixed(1)}%)`}</title>
          </path>
        ))}
      </svg>
      <ul className="legend">
        {slices.map((s) => (
          <li key={s.i}>
            <span className="swatch" style={{ background: colour(s.i) }} aria-hidden />
            {block.labels[s.i]}: {s.share.toFixed(1)}%
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The same numbers as a table: for screen readers and for anyone who wants the exact values. */
function DataTable({ block }: Props) {
  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th scope="col">Label</th>
            {block.series.map((s) => (
              <th key={s.name} scope="col" className="num">
                {s.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.labels.map((l, i) => (
            <tr key={i}>
              <th scope="row">{l}</th>
              {block.series.map((s) => (
                <td key={s.name} className="num">
                  {formatValue(s.values[i] ?? 0, block.unit)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A bar, line or pie chart drawn as inline SVG, with a toggle to see the numbers as a table. */
export function ChartBlock({ block }: Props) {
  const [asTable, setAsTable] = useState(false);
  const titleId = useId();
  if (block.labels.length === 0 || block.series.length === 0) return null;
  const legend = block.kind !== "pie" && block.series.length > 1;
  return (
    <figure className="block chart-block" aria-labelledby={titleId}>
      <figcaption id={titleId}>
        {block.title}
        {block.unit === "INR" && <span className="mute"> (INR)</span>}
      </figcaption>
      {asTable ? (
        <DataTable block={block} />
      ) : (
        <div role="img" aria-label={`${block.kind} chart: ${block.title}. Use Show as table for the values.`}>
          {block.kind === "pie" ? <Pie block={block} /> : block.kind === "line" ? <Lines block={block} /> : <Bars block={block} />}
        </div>
      )}
      {legend && !asTable && (
        <ul className="legend">
          {block.series.map((s, j) => (
            <li key={s.name}>
              <span className="swatch" style={{ background: colour(j) }} aria-hidden />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="ghost small" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable}>
        {asTable ? "Show as chart" : "Show as table"}
      </button>
    </figure>
  );
}
