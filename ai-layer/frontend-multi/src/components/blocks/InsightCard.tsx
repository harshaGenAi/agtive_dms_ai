import type { InsightBlock } from "../../api/types";

const WORD = { info: "Info", warning: "Warning", alert: "Alert" } as const;

/** A short finding worked out from the data. The severity is a coloured text badge, never an icon. */
export function InsightCard({ block }: { block: InsightBlock }) {
  const sev = block.severity in WORD ? block.severity : "info";
  return (
    <div className={`block insight ${sev}`}>
      <span className="badge">{WORD[sev]}</span>
      <div>
        <strong>{block.title}</strong>
        <p>{block.detail}</p>
      </div>
    </div>
  );
}
