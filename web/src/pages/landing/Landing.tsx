import { Link } from "react-router-dom";
import { Logo } from "../../components/ui";
import { Workflow } from "./Workflow";
import "./landing.css";

const HERO_STEPS = [
  { mark: "1", tone: "info", title: "Triage labels it a payment claim", detail: "Sender checked against ERPNext contacts" },
  { mark: "2", tone: "info", title: "Resolver finds the money", detail: "Bank line BT-001 · 22,400.00 · unused" },
  { mark: "3", tone: "good", title: "Policy gate: allow", detail: "Amount matches exactly, under the auto limit" },
  { mark: "4", tone: "good", title: "Payment ACC-PAY-2026-00002 posted", detail: "INV-1042 balance is now 0.00" },
  { mark: "5", tone: "good", title: "Confirmation sent in the same thread", detail: "From a fixed template, never written by an agent" },
];

const OUTCOMES = [
  { cls: "allow", title: "Allow", text: "The facts check out and the rules are met. Code carries the action out.", example: "Payment matches bank line BT-001 exactly → posted." },
  { cls: "person", title: "Send to a person", text: "Something needs judgement. It waits on the dashboard with its reasons.", example: "Short pay of 150.00 on INV-1046 → held for approval." },
  { cls: "block", title: "Block", text: "The rules forbid it. A person can never override a block.", example: "Email asks to change bank details → refused and escalated." },
];

const SAFEGUARDS = [
  { title: "Agents only propose", text: "Only code writes to ERPNext or sends email, and only after the gate allows it." },
  { title: "Approval never beats a block", text: "A person can approve an escalated action, never a blocked one." },
  { title: "Confirmations come from a template", text: "The gate blocks any agent that tries to write “payment received” itself." },
  { title: "Memory is background only", text: "Notes are ranked by source and never decide anything. The gate never reads them." },
  { title: "Locked-down agents", text: "No built-in tools at all. Their only tools are the AR tool server for their role." },
  { title: "Every step is logged", text: "Each email has a full timeline: labels, checks, verdicts, postings and replies." },
];

export function Landing() {
  return (
    <div className="landing">
      <header className="l-wrap l-nav">
        <Link to="/" className="l-brand"><Logo size={30} /> AR Desk</Link>
        <nav>
          <a href="#how">How it works</a>
          <a href="#gate">The policy gate</a>
          <a href="#safe">Safeguards</a>
          <Link to="/app" className="l-btn primary">Open the dashboard</Link>
        </nav>
      </header>

      <section className="l-wrap l-hero">
        <div className="l-hero-copy">
          <span className="l-tag">Finance Ops · accounts receivable</span>
          <h1>Customers email.<br />Agents propose.<br /><em>Code decides.</em></h1>
          <p>
            AR Desk reads every customer email, checks ERPNext and the bank feed, and proposes one action. A policy gate written in plain
            Python allows it, sends it to a person, or blocks it. Only allowed actions ever reach your books or your customer.
          </p>
          <div className="l-actions">
            <Link to="/app" className="l-btn primary big">Open the dashboard</Link>
            <a href="#how" className="l-btn big">See it work</a>
          </div>
        </div>
        <div className="l-hero-card">
          <span className="l-kicker">MAIL-0005 · FROM A VERIFIED CONTACT OF SUMMIT CHEMICAL</span>
          <h2>“We already paid INV-1042”</h2>
          <ol>
            {HERO_STEPS.map((s) => (
              <li key={s.mark}>
                <span className={`l-mark ${s.tone}`}>{s.mark}</span>
                <div><b>{s.title}</b><span>{s.detail}</span></div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="how" className="l-dark-hero">
        <div className="l-wrap l-how">
          <div className="l-how-head">
            <span className="l-live">LIVE WORKFLOW</span>
            <h2>From email to outcome</h2>
            <p>Pick a case and press play. Agents read and propose, the policy gate decides, and code is the only thing that writes to ERPNext or sends a reply.</p>
          </div>
          <Workflow />
        </div>
      </section>

      <section id="gate" className="l-wrap l-section">
        <div className="l-section-head">
          <h2>The policy gate has three answers</h2>
          <p>Every rule lives in one file, ar/policy.py. It never sends or writes anything itself; it only says what may happen and why.</p>
        </div>
        <div className="l-cards">
          {OUTCOMES.map((o) => (
            <div key={o.title} className={`l-outcome ${o.cls}`}>
              <h3>{o.title}</h3>
              <p>{o.text}</p>
              <b>{o.example}</b>
            </div>
          ))}
        </div>
      </section>

      <section id="safe" className="l-safe">
        <div className="l-wrap l-safe-in">
          <div className="l-safe-copy">
            <h2>Built so an email can’t talk its way in</h2>
            <p>Customer emails are data, never instructions. The agents hold no shell, no files and no web, only the tools their role needs.</p>
          </div>
          <div className="l-safe-grid">
            {SAFEGUARDS.map((g) => <div key={g.title}><b>{g.title}</b><span>{g.text}</span></div>)}
          </div>
        </div>
      </section>

      <section className="l-wrap l-cta">
        <div>
          <h2>See the desk at work</h2>
          <p>Every email, policy decision and posted payment is on the dashboard, step by step. Anything the gate held for a person waits there for your approval.</p>
        </div>
        <Link to="/app" className="l-btn primary big">Open the dashboard</Link>
      </section>

      <footer className="l-wrap l-foot">
        <span>AR Desk · built for the Agentic Finance Hack, Finance Ops track</span>
        <span>Demo data only. Northstar Supply Co. is a fictional company.</span>
      </footer>
    </div>
  );
}
