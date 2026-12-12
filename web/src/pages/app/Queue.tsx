import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { QueueItem } from "../../api/types";
import { PageHeader, Pill } from "../../components/ui";
import { openQueue, useAppData } from "../../lib/AppData";
import { ago } from "../../lib/format";
import { describeAction, isExecutable } from "../../lib/status";

export function Queue() {
  const { state } = useAppData();
  if (!state) return <p className="small">Loading…</p>;
  const waiting = openQueue(state);
  const decided = (state.queue ?? []).filter((q) => q.status !== "open" && q.status !== "processing").slice(0, 8);
  return (
    <>
      <PageHeader
        title="Waiting for a person"
        sub="Actions the policy gate held for you. Approving checks the policy again on fresh facts and then carries the action out. An approval can override a hold, never a block."
      />
      {waiting.map((q) => <QueueCard key={q.id} q={q} />)}
      {waiting.length === 0 && <p className="card empty" style={{ maxWidth: 980 }}>Nothing waiting. The agents have it.</p>}
      {decided.length > 0 && (
        <details className="card" style={{ maxWidth: 980 }}>
          <summary className="h2" style={{ cursor: "pointer" }}>Recently decided ({decided.length})</summary>
          <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 14 }}>
            {decided.map((q) => (
              <div key={q.id} className="small">
                <b>{q.id}</b> {q.status}: {q.outcome}
                {q.note ? ` · “${q.note}”` : ""}
                {q.learned?.note ? ` · taught ${q.learned.note}` : ""}
                {q.learned?.error ? ` · lesson not saved: ${q.learned.error}` : ""}
              </div>
            ))}
          </div>
        </details>
      )}
    </>
  );
}

function QueueCard({ q }: { q: QueueItem }) {
  const { memory, refresh } = useAppData();
  const act = isExecutable(q.action);
  const [note, setNote] = useState("");
  const [teach, setTeach] = useState({ customer: "", topic: "", text: "" });
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = typeof q.action.key === "string" ? q.action.key : typeof q.action.reply_to_key === "string" ? q.action.reply_to_key : null;

  async function decide(verdict: "approve" | "reject") {
    setBusy(verdict);
    setError(null);
    try {
      await api.decide(q.id, verdict, note, teach.text ? teach : null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(null);
    }
  }

  return (
    <div className="card" style={{ maxWidth: 980, padding: 26, gap: 20 }}>
      <div className="between" style={{ alignItems: "center" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <Pill tone="warn">{act ? "Held by policy" : "Agent escalation"}</Pill>
          <span className="eyebrow" style={{ fontSize: 13 }}>{q.id} · from {q.agent ?? "an agent"} · {ago(q.ts)} ago</span>
        </div>
        {key && <Link className="link" to={`/app/emails/${key}`}>See the email, {key}</Link>}
      </div>

      <div className="stack" style={{ gap: 4 }}>
        <h2 className="h3">{describeAction(q.action)}</h2>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
        {q.reasons.length > 0 && (
          <div className="why warn">
            <span className="eyebrow" style={{ color: "var(--warn-fg)" }}>WHY THE GATE HELD IT</span>
            {q.reasons.map((r) => <span key={r}>{r}</span>)}
          </div>
        )}
        {q.note && (
          <div className="why plain">
            <span className="eyebrow">WHAT THE AGENT SAID</span>
            <span>{q.note}</span>
          </div>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
        <label className="field" style={{ flex: "1 1 280px" }}>
          Note (internal, never sent to the customer)
          <input type="text" placeholder="What you did or why" value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button className="btn btn-primary" disabled={busy !== null} onClick={() => decide("approve")}>
            {busy === "approve" ? "Working…" : act ? "Approve and carry out" : "Mark handled"}
          </button>
          <button className="btn btn-danger" disabled={busy !== null} onClick={() => decide("reject")}>
            {busy === "reject" ? "Saving…" : act ? "Reject" : "Dismiss"}
          </button>
        </div>
      </div>
      {(error || q.last_error) && <p className="err" role="alert">{error ?? `Last attempt failed: ${q.last_error}`}</p>}

      <details>
        <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--mem-fg)" }}>Teach the agents (optional)</summary>
        <p className="small" style={{ margin: "8px 0 12px" }}>
          One line the agents should know next time. It is saved as a person note, which outranks anything an agent learned on its own.
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
          <label className="field">
            Customer
            <select value={teach.customer} onChange={(e) => setTeach({ ...teach, customer: e.target.value })}>
              <option value="">Choose…</option>
              {(memory?.customers ?? []).map((c) => <option key={c.name}>{c.name}</option>)}
            </select>
          </label>
          <label className="field">
            Topic
            <select value={teach.topic} onChange={(e) => setTeach({ ...teach, topic: e.target.value })}>
              <option value="">Choose…</option>
              {(memory?.topics ?? []).map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}
            </select>
          </label>
        </div>
        <label className="field" style={{ marginTop: 12 }}>
          Lesson
          <input type="text" value={teach.text} placeholder="One line the agents should know next time" onChange={(e) => setTeach({ ...teach, text: e.target.value })} />
        </label>
      </details>
    </div>
  );
}
