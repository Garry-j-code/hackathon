import { NavLink } from "react-router-dom";
import { Icon, Logo } from "../components/ui";
import { openQueue, useAppData } from "../lib/AppData";

const ITEMS = [
  { to: "/app", end: true, label: "Overview", d: "M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M14 14h6v6h-6z" },
  { to: "/app/emails", label: "Emails", d: "M3 6h18v12H3z M3 7l9 6 9-6" },
  { to: "/app/queue", label: "Waiting for a person", d: "M12 8v5 M12 16.5v.5 M10.3 3.9L2.4 18a2 2 0 001.7 3h15.8a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z", badge: true },
  { to: "/app/memory", label: "Memory", d: "M12 3a6 6 0 00-6 6c0 2 1 3.5 2 4.5V17h8v-3.5c1-1 2-2.5 2-4.5a6 6 0 00-6-6z M9 21h6" },
  { to: "/app/invoices", label: "Invoices and customers", d: "M6 3h12v18l-3-2-3 2-3-2-3 2z M9 8h6 M9 12h6" },
];

export function Sidebar() {
  const { state, memory, offline } = useAppData();
  const waiting = openQueue(state).length;
  // Only what the dashboard can really see: whether each service answered on the last refresh.
  const known = state !== null && !offline;
  const checks = [
    { name: "Dashboard server", up: !offline, known: true },
    { name: "MongoDB", up: known && !state?.error, known },
    { name: "ERPNext", up: known && !state?.error && !state?.erp_error, known: known && !state?.error },
    { name: "Memory", up: !!memory && !memory.error, known: memory !== null },
  ];
  return (
    <aside className="side">
      <div className="side-inner">
        <NavLink to="/" className="brand" aria-label="AR Desk home">
          <Logo />
          AR Desk
        </NavLink>
        <nav className="nav" aria-label="Main">
          {ITEMS.map((i) => (
            <NavLink key={i.to} to={i.to} end={i.end} className={({ isActive }) => (isActive ? "active" : "")}>
              <Icon d={i.d} />
              <span className="label">{i.label}</span>
              {i.badge && waiting > 0 && <span className="badge" aria-label={`${waiting} waiting`}>{waiting}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="sys">
          <h2>SYSTEM</h2>
          {checks.map((c) => (
            <div key={c.name}>
              <span className={`dot${!c.known ? " unknown" : c.up ? "" : " off"}`} />
              {c.name}
            </div>
          ))}
        </div>
      </div>
    </aside>
  );
}
