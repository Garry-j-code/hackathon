import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CASES, ENDS, STAGES, type ChipKind, type VerdictId } from "./workflowData";

const VERDICTS: Record<VerdictId, { text: string; cls: string }> = {
  allow: { text: "ALLOW", cls: "v-allow" },
  person: { text: "SENT TO A PERSON", cls: "v-person" },
  block: { text: "BLOCKED", cls: "v-block" },
};
const STEP_MS = 2200;

/** The interactive "email to outcome" diagram: pick a case, then play or step through it. */
export function Workflow() {
  const [caseId, setCaseId] = useState(CASES[0].id);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);

  const cur = CASES.find((c) => c.id === caseId) ?? CASES[0];
  const last = cur.steps.length - 1;
  const at = Math.min(step, last);
  const now = cur.steps[at];
  const atEnd = at >= last;

  useEffect(() => {
    if (!playing) return;
    if (atEnd) {
      setPlaying(false);
      return;
    }
    const t = setTimeout(() => setStep(at + 1), STEP_MS);
    return () => clearTimeout(t);
  }, [playing, at, atEnd]);

  const pick = (id: string) => {
    setCaseId(id);
    setStep(0);
    setPlaying(false);
  };
  const go = (n: number) => {
    setPlaying(false);
    setStep(Math.max(0, Math.min(last, n)));
  };
  const togglePlay = () => {
    if (playing) return setPlaying(false);
    if (atEnd) setStep(0);
    setPlaying(true);
  };

  const chips = cur.steps.slice(0, at + 1).flatMap((s) => s.chips);
  const verdict = now.verdict ? VERDICTS[now.verdict] : null;

  return (
    <div className="wf">
      <div className="wf-cases" role="tablist" aria-label="Case">
        {CASES.map((c) => (
          <button key={c.id} role="tab" aria-selected={c.id === caseId} className={`wf-pill${c.id === caseId ? " on" : ""}`} onClick={() => pick(c.id)}>
            {c.label}
          </button>
        ))}
      </div>

      <div className="wf-pipe-wrap">
        <ol className="wf-pipe">
          {STAGES.map((s, i) => {
            const state = i > cur.maxStop ? "unused" : i < now.stop ? "done" : i === now.stop ? "now" : "next";
            const tone = state === "now" && now.verdict ? ` t-${now.verdict}` : "";
            return (
              <li key={s.label} className={`wf-stop ${state}${tone}`} aria-current={state === "now" ? "step" : undefined}>
                {i < STAGES.length - 1 && (
                  <span className="wf-line"><span style={{ width: now.stop > i && i < cur.maxStop ? "100%" : "0%" }} /></span>
                )}
                <span className="wf-circle">
                  <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={s.icon} /></svg>
                </span>
                <span className="wf-stop-text">
                  <b>{s.label}</b>
                  <span>{s.sub}</span>
                </span>
              </li>
            );
          })}
        </ol>
      </div>

      <div className="wf-stage">
        <div className="wf-mail">
          <div className="wf-from">
            <span className={`wf-avatar tint-${cur.mail.tint}`}>{cur.mail.initials}</span>
            <div>
              <b>{cur.mail.from}</b>
              <span>to the AR desk inbox</span>
            </div>
          </div>
          <h3>{cur.mail.subject}</h3>
          <p>{cur.mail.body}</p>
          <div className="wf-chips" aria-live="polite">
            {chips.map(([text, kind]: [string, ChipKind], i) => <span key={i} className={`wf-chip k-${kind}`}>{text}</span>)}
          </div>
        </div>

        <div className="wf-panel">
          <div className="wf-panel-top">
            <span className="wf-kicker">STEP {at + 1} OF {cur.steps.length}</span>
            {verdict && <span className={`wf-verdict ${verdict.cls}`}>{verdict.text}</span>}
          </div>
          <h3>{now.title}</h3>
          <p>{now.text}</p>
          {now.link && <Link className="wf-link" to={now.link[1]}>{now.link[0]} →</Link>}
          <div className="wf-controls">
            <button className="wf-btn primary" onClick={togglePlay}>{playing ? "Pause" : atEnd ? "Replay" : "Play"}</button>
            <button className="wf-btn" disabled={at === 0} onClick={() => go(at - 1)}>Back</button>
            <button className="wf-btn" disabled={atEnd} onClick={() => go(at + 1)}>Next</button>
          </div>
        </div>
      </div>

      <div className="wf-ends">
        <span className="wf-kicker">WHERE IT CAN END</span>
        {ENDS.map((e) => <span key={e.id} className={`wf-end${now.end === e.id ? ` on e-${e.id}` : ""}`}><i />{e.label}</span>)}
      </div>
    </div>
  );
}
