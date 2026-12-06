import type { Usage } from "../api/types";

const COUNT = new Intl.NumberFormat("en-IN");

const WINDOWS = [
  ["today", "Today"],
  ["last_7_days", "Last 7 days"],
  ["last_30_days", "Last 30 days"],
] as const;

/** The user's own use of the assistant: questions and tokens per period, the daily limit and the tools used most. */
export function UsageSummary({ usage, error }: { usage: Usage | null; error: string | null }) {
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!usage) return <p className="mute">Loading your usage...</p>;
  const quota = usage.daily_token_quota;
  const used = usage.today.total_tokens;
  return (
    <section className="usage" aria-label="Your usage">
      <span className="mute">Your usage</span>
      <table>
        <thead>
          <tr>
            <th />
            <th>Questions</th>
            <th>Tokens</th>
          </tr>
        </thead>
        <tbody>
          {WINDOWS.map(([key, label]) => (
            <tr key={key}>
              <th scope="row">{label}</th>
              <td>{COUNT.format(usage[key].requests)}</td>
              <td>{COUNT.format(usage[key].total_tokens)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {quota > 0 && (
        <>
          <progress value={Math.min(used, quota)} max={quota} aria-label="Daily token limit" />
          <span className="mute">
            {COUNT.format(used)} of {COUNT.format(quota)} tokens used today
          </span>
        </>
      )}
      {usage.top_tools.length > 0 && (
        <ul className="fav-list">
          {usage.top_tools.map((t) => (
            <li key={t.tool}>
              <span>{t.tool}</span>
              <span className="mute">{COUNT.format(t.calls)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
