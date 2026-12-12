import { Link } from "react-router-dom";
import { Pill, PageHeader } from "../../components/ui";
import { openQueue, useAppData } from "../../lib/AppData";
import { ago, CURRENCY, money, plural } from "../../lib/format";
import { describeAction, outcomeOf } from "../../lib/status";

export function Overview() {
  const { state, memory } = useAppData();
  if (!state) return <p className="small">Loading…</p>;
  const sc = state.scorecard;
  const lines = state.timelines ?? [];
  const waiting = openQueue(state);
  const invoices = state.invoices ?? [];
  const owed = invoices.reduce((sum, i) => sum + i.outstanding, 0);
  const customers = new Set(invoices.map((i) => i.customer)).size;
  const blocked = invoices.filter((i) => i.blocker).length;
  const p = sc?.policy ?? { allow: 0, escalate: 0, block: 0 };
  const decisions = p.allow + p.escalate + p.block;
  const first = waiting[0];

  const tiles = sc
    ? [
        { label: "EMAILS RECEIVED", value: String(sc.emails), sub: `${sc.noise} noise, ${plural(sc.requests, "customer request")}`, color: "var(--ink)" },
        { label: "RESOLVED BY AGENTS", value: String(sc.resolved), sub: "no person needed", color: "var(--good)" },
        { label: "WAITING FOR A PERSON", value: String(waiting.length), sub: "held by the policy gate", color: "var(--warn)" },
        { label: "CASH APPLIED", value: money(sc.money), sub: `${CURRENCY}, ${plural(sc.payments, "payment")} posted`, color: "var(--ink)" },
      ]
    : [];

  return (
    <>
      <PageHeader
        title="Overview"
        sub="Northstar Supply Co. accounts receivable desk"
        aside={<span className="live"><span className="dot" />Live · refreshes every 3 seconds</span>}
      />

      <div className="tiles">
        {tiles.map((t) => (
          <div className="tile" key={t.label}>
            <span className="eyebrow">{t.label}</span>
            <b className="num" style={{ color: t.color }}>{t.value}</b>
            <span className="small">{t.sub}</span>
          </div>
        ))}
      </div>

      <div className="row">
        <div className="col" style={{ flex: "2 1 520px" }}>
          <div className="card">
            <div className="between">
              <h2 className="h2">Policy gate</h2>
              <span className="small">{plural(decisions, "decision")} so far</span>
            </div>
            <div className="bar" role="img" aria-label={`${p.allow} allowed, ${p.escalate} sent to a person, ${p.block} blocked`}>
              <div style={{ flex: `${p.allow} 1 0`, background: "var(--good)" }} />
              <div style={{ flex: `${p.escalate} 1 0`, background: "var(--warn)" }} />
              <div style={{ flex: `${p.block} 1 0`, background: "var(--bad)" }} />
            </div>
            <div className="legend">
              <span><i style={{ background: "var(--good)" }} /><b>{p.allow}</b> allowed</span>
              <span><i style={{ background: "var(--warn)" }} /><b>{p.escalate}</b> sent to a person</span>
              <span><i style={{ background: "var(--bad)" }} /><b>{p.block}</b> blocked</span>
            </div>
          </div>

          <div className="card" style={{ paddingBottom: 8, gap: 4 }}>
            <div className="between" style={{ paddingBottom: 10 }}>
              <h2 className="h2">Recent emails</h2>
              <Link className="link" to="/app/emails">View all emails</Link>
            </div>
            {lines.slice(0, 4).map((t) => {
              const o = outcomeOf(t);
              return (
                <Link key={t.key} to={`/app/emails/${t.key}`} className="mail-row">
                  <span className="eyebrow" style={{ flex: "0 0 76px" }}>{t.key}</span>
                  <div className="stack" style={{ flex: "1 1 220px", minWidth: 0 }}>
                    <b className="clip">{t.subject}</b>
                    <span className="small clip">{t.from_name || t.from}</span>
                  </div>
                  <Pill tone={o.badge}>{o.label}</Pill>
                  <span className="small" style={{ flex: "0 0 64px", textAlign: "right" }}>{ago(t.start)}</span>
                </Link>
              );
            })}
            {lines.length === 0 && <p className="empty">No emails yet.</p>}
          </div>
        </div>

        <div className="col" style={{ flex: "1 1 300px" }}>
          {first && (
            <div className="card attn">
              <h2 className="h2" style={{ color: "var(--warn-fg)" }}>Needs your attention</h2>
              <div className="stack" style={{ gap: 4 }}>
                <b>{describeAction(first.action)}</b>
                {first.reasons.map((r) => <span key={r} className="small" style={{ color: "#4b3a12" }}>{r}</span>)}
              </div>
              <Link to="/app/queue" className="btn btn-warn" style={{ alignSelf: "flex-start" }}>
                Review in the queue{waiting.length > 1 ? ` (${waiting.length})` : ""}
              </Link>
            </div>
          )}
          <div className="card" style={{ gap: 6 }}>
            <h2 className="h2">Open in ERPNext</h2>
            <b className="h3 num" style={{ fontSize: 30 }}>{CURRENCY} {money(owed)}</b>
            <span className="small">
              {plural(invoices.length, "open invoice")} across {plural(customers, "customer")}, {blocked} with a blocker
            </span>
            <Link to="/app/invoices" className="link" style={{ marginTop: 6 }}>See invoices and customers</Link>
          </div>
          <div className="card" style={{ gap: 6 }}>
            <h2 className="h2">Memory</h2>
            <span className="small">
              {memory?.tiles
                ? `${plural(memory.tiles.active, "note")} on file. ${plural(memory.tiles.lessons_waiting, "lesson")} waiting for your approval.`
                : "Memory is not available right now."}
            </span>
            <Link to="/app/memory" className="link" style={{ marginTop: 6 }}>Open memory</Link>
          </div>
        </div>
      </div>
    </>
  );
}
