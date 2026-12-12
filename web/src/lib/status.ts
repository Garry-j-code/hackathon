import type { Action, Timeline } from "../api/types";
import { money } from "./format";

export type Badge = "good" | "warn" | "bad" | "gray" | "info";

/** What happened to an email, in words a person would use, and the colour to show it in. */
export function outcomeOf(t: Timeline): { label: string; badge: Badge; filter: Filter } {
  if (t.label === "noise") return { label: "No action needed", badge: "gray", filter: "noise" };
  switch (t.status) {
    case "blocked":
      return { label: "Blocked as suspicious", badge: "bad", filter: "blocked" };
    case "escalated":
      return { label: "Waiting for a person", badge: "warn", filter: "waiting" };
    case "handled by a person":
      return { label: "Handled by a person", badge: "good", filter: "resolved" };
    case "resolved": {
      const posted = t.steps.some((s) => s.kind === "payment_posted");
      return { label: posted ? "Payment posted, customer told" : "Resolved", badge: "good", filter: "resolved" };
    }
    default:
      return { label: "In progress", badge: "info", filter: "progress" };
  }
}

export type Filter = "all" | "waiting" | "resolved" | "noise" | "blocked" | "progress";

export const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "waiting", label: "Waiting for a person" },
  { id: "resolved", label: "Resolved" },
  { id: "noise", label: "Noise" },
  { id: "blocked", label: "Blocked" },
  { id: "progress", label: "In progress" },
];

const DOCS: Record<string, string> = { w9: "W-9", insurance_certificate: "insurance certificate", invoice_copy: "invoice copy" };

/** One line saying what an escalated action would do. */
export function describeAction(a: Action): string {
  const s = (k: string) => String(a[k] ?? "");
  const allocations = (a.allocations as { invoice: string; amount: number }[] | undefined) ?? [];
  switch (a.type) {
    case "apply_payment":
      return `Apply ${s("bank_txn_id")}: ` + allocations.map((x) => `${x.invoice} ${money(x.amount)}`).join(", ");
    case "send_email":
      return `Send email to ${s("to")}: ${s("subject")}`;
    case "payment_confirmation":
      return `Send the payment confirmation for ${s("payment_entry")} to ${s("to")}`;
    case "send_document":
      return `Send ${DOCS[s("document")] ?? s("document")}${a.invoice ? " of " + s("invoice") : ""} to ${s("to")}: ${s("subject")}`;
    case "update_invoice":
      return `Update ${s("invoice")}: ` + Object.entries((a.fields as Record<string, unknown>) ?? {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ");
    default:
      return a.key ? `About ${s("key")}` : "Needs a person";
  }
}

/** Actions a person's approval carries out. Anything else is an agent's own escalation: handled or dismissed. */
export const EXECUTABLE = new Set(["apply_payment", "send_email", "send_document", "update_invoice", "payment_confirmation"]);
export const isExecutable = (a: Action) => EXECUTABLE.has(String(a.type));
