import { describe, expect, it } from "vitest";
import type { Timeline } from "../api/types";
import { ago, money, plural } from "./format";
import { describeAction, isExecutable, outcomeOf } from "./status";

const line = (over: Partial<Timeline>): Timeline => ({
  key: "MAIL-0001", from: null, from_name: null, subject: null, label: "payment_claim", suspicious: false,
  status: "in progress", start: "2026-01-01T00:00:00+00:00", seconds: 0, steps: [], ...over,
});

describe("outcomeOf", () => {
  it("calls noise noise whatever its status", () => {
    expect(outcomeOf(line({ label: "noise", status: "resolved" })).filter).toBe("noise");
  });
  it("says a payment was posted only when one was", () => {
    const step = { ts: "", who: "system", kind: "payment_posted", tone: "good" as const, text: "", detail: "" };
    expect(outcomeOf(line({ status: "resolved", steps: [step] })).label).toBe("Payment posted, customer told");
    expect(outcomeOf(line({ status: "resolved" })).label).toBe("Resolved");
  });
  it("maps an escalation to waiting and a suspicious email to blocked", () => {
    expect(outcomeOf(line({ status: "escalated" })).filter).toBe("waiting");
    expect(outcomeOf(line({ status: "blocked" })).badge).toBe("bad");
  });
});

describe("describeAction", () => {
  it("describes a payment with its allocations", () => {
    expect(describeAction({ type: "apply_payment", bank_txn_id: "BT-003", allocations: [{ invoice: "INV-1046", amount: 14100 }] }))
      .toBe("Apply BT-003: INV-1046 14,100.00");
  });
  it("only payments, mail, documents and invoice updates are carried out on approval", () => {
    expect(isExecutable({ type: "apply_payment" })).toBe(true);
    expect(isExecutable({ type: "agent_escalation" })).toBe(false);
  });
});

describe("format", () => {
  it("formats money with two decimals", () => expect(money(22400)).toBe("22,400.00"));
  it("pluralises", () => expect([plural(1, "note"), plural(2, "note")]).toEqual(["1 note", "2 notes"]));
  it("shows compact ages", () => {
    const now = Date.parse("2026-01-01T01:00:00Z");
    expect(ago("2026-01-01T00:58:00Z", now)).toBe("2 min");
    expect(ago("2026-01-01T00:00:00Z", now)).toBe("1 h");
  });
});
