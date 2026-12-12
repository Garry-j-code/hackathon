# AR Desk web app

React + Vite + TypeScript. A landing page at `/` and the dashboard at `/app`:

| Route | Page |
| --- | --- |
| `/` | Landing page with the interactive "email to outcome" workflow |
| `/app` | Overview: scorecard, policy gate split, recent emails, what needs attention |
| `/app/emails`, `/app/emails/:key` | All emails with filters and search; one email's full timeline |
| `/app/queue` | Escalations waiting for a person: approve, reject, "teach the agents" |
| `/app/memory` | What the agents know, lessons to approve, conflicts to settle |
| `/app/invoices` | Open ERPNext invoices and customers |

It holds no data of its own. It reads the Python dashboard's API (`ar/dashboard.py`), polling every few seconds:
`GET /api/state`, `/api/memory`, `/api/email/<key>`, and `POST /api/decide`, `/api/memory/decide`.
The policy, agents and approval logic are untouched; this is only a front end.

## Run it

Production build, served by the Python dashboard (one process, one port):

```
cd web && npm install && npm run build
cd .. && python -m ar.dashboard          # http://127.0.0.1:8765
```

Development, with hot reload:

```
python -m ar.dashboard                   # the API on 8765
cd web && npm run dev                    # http://localhost:5180, proxies /api to 8765
```

The dev proxy rewrites `Origin` so the server's anti-forgery check keeps protecting the real server.
Port 5180 (not Vite's 5173) because Munder Difflin's dev server uses 5173.

`npm test` runs the unit tests, `npm run typecheck` the type check; `npm run build` does the type check first.

## Layout

```
src/
  api/         types.ts mirrors what ar/dashboard.py returns; client.ts is the only place that calls fetch
  lib/         AppData (one shared poll), usePoll, format and status helpers (with tests)
  layout/      AppShell and Sidebar for /app
  components/  small shared pieces
  pages/app/   one file per dashboard page
  pages/landing/  the landing page; Workflow.tsx animates the cases in workflowData.ts
  styles.css   design tokens (CSS variables) and the dashboard's styles; landing.css for the landing page
```

To restyle, start with the variables at the top of `styles.css`.
