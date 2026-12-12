import type { ReactNode } from "react";
import type { Badge } from "../lib/status";

export function Pill({ tone, small, children }: { tone: Badge | "mem" | "erp"; small?: boolean; children: ReactNode }) {
  return <span className={`pill pill-${tone}${small ? " sm" : ""}`}>{children}</span>;
}

export function PageHeader({ title, sub, aside }: { title: string; sub?: string; aside?: ReactNode }) {
  return (
    <div className="head">
      <div className="stack">
        <h1 className="h1">{title}</h1>
        {sub && <p className="sub">{sub}</p>}
      </div>
      {aside}
    </div>
  );
}

export function Banner({ children }: { children: ReactNode }) {
  return <div className="banner" role="alert">{children}</div>;
}

export function Icon({ d, size = 20 }: { d: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 30 30" aria-hidden="true">
      <rect width="30" height="30" rx="8" fill="#3B4BD8" />
      <path d="M8 21 L15 8 L22 21 M11 17 H19" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
