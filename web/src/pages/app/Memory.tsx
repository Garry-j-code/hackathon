import { useState } from "react";
import { api } from "../../api/client";
import type { MemoryConflict, MemoryNote, NoteSource } from "../../api/types";
import { PageHeader, Pill } from "../../components/ui";
import { useAppData } from "../../lib/AppData";
import { plural, titleCase } from "../../lib/format";

const SOURCE_TONE: Record<NoteSource, "erp" | "mem" | "good" | "gray"> = { erp: "erp", person: "mem", verified: "good", agent: "gray" };
const RANKS: { n: number; src: NoteSource; text: string }[] = [
  { n: 4, src: "erp", text: "Facts from ERPNext" },
  { n: 3, src: "person", text: "Lessons you teach on the dashboard" },
  { n: 2, src: "verified", text: "Written by code after a payment posts" },
  { n: 1, src: "agent", text: "An agent’s lesson, stored only after you approve it" },
];

export function Memory() {
  const { memory } = useAppData();
  if (!memory) return <p className="small">Loading…</p>;
  if (memory.error) return <><PageHeader title="Memory" /><p className="card empty">{memory.error}</p></>;
  const open = (memory.conflicts ?? []).filter((c) => c.status === "open");
  const settled = (memory.conflicts ?? []).filter((c) => c.status !== "open").slice(0, 6);

  return (
    <>
      <PageHeader
        title="Memory"
        sub="What the agents know about each customer. Memory is background only: it never proves a payment or who sent an email, and the policy gate never reads it."
      />
      <div className="row">
        <div className="col" style={{ flex: "2 1 520px", gap: 20 }}>
          <h2 className="h2" style={{ fontSize: 21 }}>What the agents know</h2>
          {(memory.customers ?? []).map((c) => (
            <div className="card" key={c.name} style={{ padding: "20px 22px", gap: 12 }}>
              <div className="between">
                <h3 className="h2" style={{ fontSize: 18 }}>{c.name}</h3>
                <span className="small" style={{ fontSize: 13 }}>{plural(c.notes.length, "note")}</span>
              </div>
              {c.notes.map((n) => <Note key={n.id} n={n} />)}
            </div>
          ))}
          {(memory.customers ?? []).length === 0 && <p className="card empty">Nothing in memory yet.</p>}
        </div>

        <div className="col" style={{ flex: "1 1 320px", gap: 20 }}>
          <div className="card">
            <h2 className="h2">Lessons to approve</h2>
            {(memory.lessons ?? []).map((n) => <Lesson key={n.id} n={n} />)}
            {(memory.lessons ?? []).length === 0 && <p className="small">None. When an agent learns something worth keeping, it waits here for you.</p>}
          </div>

          <div className="card">
            <h2 className="h2">Conflicts to settle</h2>
            {open.map((c) => <Conflict key={c.id} c={c} />)}
            {open.length === 0 && <p className="small">None. When a lower-ranked note disagrees with a higher one, it waits here for you instead of replacing it.</p>}
            {settled.length > 0 && (
              <details>
                <summary style={{ cursor: "pointer", fontSize: 14, fontWeight: 600 }}>Settled conflicts ({settled.length})</summary>
                {settled.map((c) => (
                  <p key={c.id} className="small" style={{ marginTop: 8 }}>
                    <b>{c.id}</b> {c.customer}: kept {c.winner ?? "—"}. {c.reason}
                  </p>
                ))}
              </details>
            )}
          </div>

          <div className="card" style={{ gap: 10 }}>
            <h2 className="h2">Which source wins</h2>
            {RANKS.map((r) => (
              <div key={r.n} style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 14 }}>
                <b style={{ flex: "0 0 22px", color: "var(--muted)" }}>{r.n}</b>
                <span style={{ flex: "0 0 76px", textAlign: "center" }}><Pill small tone={SOURCE_TONE[r.src]}>{r.src}</Pill></span>
                <span style={{ color: "var(--ink-2)" }}>{r.text}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}

function Note({ n }: { n: MemoryNote }) {
  return (
    <div className="note-line" style={{ opacity: n.status === "active" ? 1 : 0.6 }}>
      <span className="eyebrow" style={{ flex: "0 0 60px", fontSize: 13 }}>{n.id}</span>
      <Pill small tone={SOURCE_TONE[n.source] ?? "gray"}>{n.source}</Pill>
      <div className="stack" style={{ flex: "1 1 280px", minWidth: 0, gap: 0 }}>
        <span className="eyebrow">{titleCase(n.topic).toUpperCase()}{n.status !== "active" ? ` · ${n.status}` : ""}</span>
        <span style={{ fontSize: 14, color: "#2b323d" }}>{n.text}</span>
      </div>
    </div>
  );
}

function Lesson({ n }: { n: MemoryNote }) {
  const { refresh } = useAppData();
  const [text, setText] = useState(n.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function decide(verdict: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      await api.decideLesson(n.id, verdict, verdict === "approve" ? text : undefined);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <div className="stack" style={{ gap: 8 }}>
      <span className="small" style={{ fontSize: 13 }}>{n.id} · proposed by {n.agent ?? n.by ?? "an agent"} · {n.customer} · {titleCase(n.topic).toLowerCase()}</span>
      <div className="field"><input aria-label="Lesson wording" type="text" value={text} onChange={(e) => setText(e.target.value)} /></div>
      <span className="small" style={{ fontSize: 13 }}>Only facts the agent verified in ERPNext or the bank feed. You can edit the wording before approving.</span>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button className="btn btn-primary" disabled={busy} onClick={() => decide("approve")}>Approve</button>
        <button className="btn btn-danger" disabled={busy} onClick={() => decide("reject")}>Reject</button>
      </div>
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}

function Conflict({ c }: { c: MemoryConflict }) {
  const { refresh } = useAppData();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function keep(id: string) {
    setBusy(true);
    setError(null);
    try {
      await api.settleConflict(c.id, id, reason);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  const notes = [c.a, c.b].filter((n): n is MemoryNote => !!n);
  return (
    <div className="stack" style={{ gap: 8 }}>
      <span className="small" style={{ fontSize: 13 }}>{c.id} · {c.customer} · {c.reason}</span>
      {notes.map((n) => (
        <div key={n.id} className="quote" style={{ padding: 12 }}>
          <b>{n.id}</b> <Pill small tone={SOURCE_TONE[n.source] ?? "gray"}>{n.source}</Pill>
          <div>{n.text}</div>
          <button className="btn" style={{ marginTop: 8 }} disabled={busy} onClick={() => keep(n.id)}>Keep {n.id}</button>
        </div>
      ))}
      <div className="field"><input aria-label="Reason" type="text" placeholder="Why (optional)" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}
