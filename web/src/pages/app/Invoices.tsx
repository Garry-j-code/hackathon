import { useState } from "react";
import { PageHeader, Pill } from "../../components/ui";
import { useAppData } from "../../lib/AppData";
import { CURRENCY, money, plural } from "../../lib/format";

const STATUS_TONE: Record<string, "bad" | "gray" | "good" | "warn"> = { Overdue: "bad", Unpaid: "gray", "Partly Paid": "warn", Paid: "good" };

export function Invoices() {
  const { state, memory } = useAppData();
  const [tab, setTab] = useState<"invoices" | "customers">("invoices");
  if (!state) return <p className="small">Loading…</p>;
  const invoices = state.invoices ?? [];
  const owed = invoices.reduce((s, i) => s + i.outstanding, 0);

  const byCustomer = new Map<string, { balance: number; count: number }>();
  for (const i of invoices) {
    const c = byCustomer.get(i.customer) ?? { balance: 0, count: 0 };
    byCustomer.set(i.customer, { balance: c.balance + i.outstanding, count: c.count + 1 });
  }
  const erpNote = (name: string) =>
    memory?.customers?.find((c) => c.name === name)?.notes.find((n) => n.source === "erp" && n.status === "active")?.text;

  return (
    <>
      <PageHeader
        title="Invoices and customers"
        sub="Read straight from ERPNext. What blocks each invoice is shown beside it."
        aside={
          <div className="stack" style={{ textAlign: "right" }}>
            <span className="eyebrow">OPEN IN ERPNEXT</span>
            <b className="h3 num" style={{ fontSize: 28 }}>{CURRENCY} {money(owed)}</b>
          </div>
        }
      />
      <div className="chips">
        <button className={`chip${tab === "invoices" ? " on" : ""}`} onClick={() => setTab("invoices")}>Open invoices <span>{invoices.length}</span></button>
        <button className={`chip${tab === "customers" ? " on" : ""}`} onClick={() => setTab("customers")}>Customers <span>{byCustomer.size}</span></button>
      </div>

      {tab === "invoices" ? (
        <div className="table">
          <div style={{ minWidth: 900 }}>
            <div className="th tr inv-grid"><span>INVOICE</span><span>CUSTOMER</span><span style={{ textAlign: "right" }}>OUTSTANDING</span><span>DUE</span><span>STATUS</span><span>WHAT IS BLOCKING IT</span></div>
            {invoices.map((i) => (
              <div key={i.id} className="tr inv-grid">
                <b>{i.id}</b>
                <span>{i.customer}</span>
                <span className="num" style={{ textAlign: "right" }}>{money(i.outstanding)}</span>
                <span className="small" style={{ color: "var(--ink-2)" }}>{i.due_date}</span>
                <span style={{ justifySelf: "start" }}><Pill small tone={STATUS_TONE[i.status] ?? "gray"}>{i.status}</Pill></span>
                <span style={{ fontSize: 14, color: i.blocker ? "var(--warn-fg)" : "var(--muted)" }}>{i.blocker || "—"}</span>
              </div>
            ))}
            {invoices.length === 0 && <p className="empty">No open invoices.</p>}
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
          {[...byCustomer].map(([name, c]) => (
            <div className="card cust-card" key={name} style={{ gap: 10 }}>
              <h2 className="h3" style={{ fontSize: 20 }}>{name}</h2>
              <span className="small">{erpNote(name) ?? "No notes on file."}</span>
              <div className="between" style={{ borderTop: "1px solid var(--line-soft)", paddingTop: 12 }}>
                <b className="h3 num" style={{ fontSize: 24 }}>{money(c.balance)}</b>
                <span className="small">{plural(c.count, "open invoice")}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
