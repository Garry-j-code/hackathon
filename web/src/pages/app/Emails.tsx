import { useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, Pill } from "../../components/ui";
import { useAppData } from "../../lib/AppData";
import { ago } from "../../lib/format";
import { FILTERS, outcomeOf, type Filter } from "../../lib/status";

export function Emails() {
  const { state } = useAppData();
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  if (!state) return <p className="small">Loading…</p>;

  const all = (state.timelines ?? []).map((t) => ({ t, o: outcomeOf(t) }));
  const count = (f: Filter) => (f === "all" ? all.length : all.filter((r) => r.o.filter === f).length);
  const needle = q.trim().toLowerCase();
  const rows = all.filter(
    ({ t, o }) =>
      (filter === "all" || o.filter === filter) &&
      (!needle || [t.key, t.subject, t.from, t.from_name, t.label].some((v) => (v ?? "").toLowerCase().includes(needle))),
  );

  return (
    <>
      <PageHeader title="Emails" sub="Every customer email the desk has received, newest first. Open one to see each step." />
      <div className="filters">
        <div className="chips">
          {FILTERS.filter((f) => f.id === "all" || f.id === filter || count(f.id) > 0).map((f) => (
            <button key={f.id} className={`chip${f.id === filter ? " on" : ""}`} onClick={() => setFilter(f.id)}>
              {f.label} <span>{count(f.id)}</span>
            </button>
          ))}
        </div>
        <label className="search">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
          <input type="search" aria-label="Search emails" placeholder="Search sender, subject or invoice" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
      </div>

      <div className="table">
        <div>
          <div className="th tr emails-grid"><span>EMAIL</span><span>SUBJECT AND SENDER</span><span>LABEL</span><span>OUTCOME</span><span style={{ textAlign: "right" }}>WHEN</span></div>
          {rows.map(({ t, o }) => (
            <Link key={t.key} to={`/app/emails/${t.key}`} className="tr emails-grid">
              <span className="eyebrow">{t.key}</span>
              <div className="stack" style={{ minWidth: 0 }}>
                <b className="clip">{t.subject}</b>
                <span className="small clip">{t.from_name ? `${t.from_name} · ${t.from}` : t.from}</span>
              </div>
              <span style={{ fontSize: 13, fontWeight: 600, color: "var(--accent-ink)" }}>{t.label ?? "…"}</span>
              <span style={{ justifySelf: "start" }}><Pill tone={o.badge}>{o.label}</Pill></span>
              <span className="small" style={{ textAlign: "right" }}>{ago(t.start)}</span>
            </Link>
          ))}
          {rows.length === 0 && <p className="empty">No emails in this view.</p>}
        </div>
      </div>
      <span className="small">Showing {rows.length} of {all.length} emails</span>
    </>
  );
}
