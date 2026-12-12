import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import type { Step, Tone } from "../../api/types";
import { PageHeader, Pill } from "../../components/ui";
import { ago, clock } from "../../lib/format";
import { outcomeOf } from "../../lib/status";
import { usePoll } from "../../lib/usePoll";

const DOT: Record<Tone, { bg: string; fg: string }> = {
  info: { bg: "var(--accent-soft)", fg: "var(--accent-ink)" },
  good: { bg: "var(--good-bg)", fg: "#166534" },
  warn: { bg: "var(--warn-bg)", fg: "var(--warn-fg)" },
  bad: { bg: "var(--bad-bg)", fg: "var(--bad-fg)" },
  memory: { bg: "var(--mem-bg)", fg: "var(--mem-fg)" },
};
const VERDICT = { allow: ["good", "ALLOW"], escalate: ["warn", "SENT TO A PERSON"], block: ["bad", "BLOCKED"] } as const;

export function EmailDetail() {
  const { key = "" } = useParams();
  const { data: mail, error } = usePoll(() => api.email(key), 3000, [key]);

  if (error && !mail) {
    return (
      <>
        <div className="crumbs"><Link to="/app/emails">Emails</Link> / {key}</div>
        <p className="empty card">No email {key} was found.</p>
      </>
    );
  }
  if (!mail) return <p className="small">Loading…</p>;

  const o = outcomeOf(mail);
  const decisions = mail.steps.filter((s) => s.verdict);
  const replies = mail.steps.filter((s) => s.body);

  return (
    <>
      <div className="stack" style={{ gap: 10 }}>
        <div className="crumbs"><Link to="/app/emails">Emails</Link> / {mail.key}</div>
        <PageHeader title={mail.subject || "(no subject)"} />
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          {mail.label && <Pill tone="info">{mail.label}</Pill>}
          <Pill tone={o.badge}>{o.label}</Pill>
          {mail.suspicious && <Pill tone="bad">suspicious</Pill>}
          <span className="small">From {mail.from_name ? `${mail.from_name} <${mail.from}>` : mail.from} · {ago(mail.start)} ago</span>
        </div>
      </div>

      <div className="row">
        <div className="card" style={{ flex: "3 1 460px", minWidth: 0, padding: 24, gap: 0 }}>
          <h2 className="h2" style={{ marginBottom: 18 }}>Timeline</h2>
          {mail.steps.map((s, i) => <TimelineStep key={i} n={i + 1} s={s} />)}
          {mail.steps.length === 0 && <p className="small">Nothing recorded for this email yet.</p>}
        </div>

        <div className="col" style={{ flex: "2 1 340px" }}>
          <div className="card">
            <h2 className="h2">The email</h2>
            <div className="quote">{mail.body || "(no text saved)"}</div>
            <span className="small" style={{ fontSize: 13 }}>Customer text: shown as data only. Agents never take instructions from it.</span>
          </div>

          {decisions.length > 0 && (
            <div className="card">
              <h2 className="h2">Policy decisions</h2>
              {decisions.map((s, i) => (
                <div key={i} className="stack" style={{ borderTop: i ? "1px solid var(--line-soft)" : 0, paddingTop: i ? 10 : 0, gap: 4 }}>
                  <span style={{ fontSize: 14 }}>{s.text.replace(/^Policy check: /, "")}</span>
                  <span><Pill small tone={VERDICT[s.verdict!][0]}>{VERDICT[s.verdict!][1]}</Pill></span>
                  {s.detail && <span className="small">{s.detail}</span>}
                </div>
              ))}
            </div>
          )}

          {replies.map((s, i) => (
            <div className="card" key={i}>
              <h2 className="h2">Reply to the customer</h2>
              <span className="small" style={{ fontSize: 13 }}>{s.text.replace(/^Policy check: /, "")}</span>
              <div className="quote">{s.body}</div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

function TimelineStep({ n, s }: { n: number; s: Step }) {
  const c = DOT[s.tone] ?? DOT.info;
  return (
    <div className="step">
      <div className="step-rail">
        <span className="step-dot" style={{ background: c.bg, color: c.fg }}>{n}</span>
        <i />
      </div>
      <div className="step-body">
        <div className="between">
          <b>{s.text}</b>
          <span className="small" style={{ fontSize: 13 }}>{clock(s.ts)}</span>
        </div>
        {s.detail && <span style={{ fontSize: 14, color: "var(--ink-2)" }}>{s.detail}</span>}
        {s.verdict && <span style={{ marginTop: 4 }}><Pill small tone={VERDICT[s.verdict][0]}>{VERDICT[s.verdict][1]}</Pill></span>}
      </div>
    </div>
  );
}
