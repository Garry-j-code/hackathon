# Agentic-Finance-Hack

An accounts receivable (AR) system for the Agentic Finance Hack (Finance Ops track). It finds what is blocking each unpaid invoice and clears it. **Agents read and propose; code decides and acts.**

A customer emails the AR desk ("we already paid INV-1042", "send us your W-9"). Agents read the email, look up the invoice in ERPNext and the money in the bank feed, and propose one action. A policy gate written in plain Python allows it, sends it to a person, or blocks it. Only allowed actions reach ERPNext or the customer.

```
Gmail inbox ──► mail watcher ──► triage agent ──► resolver agent ──► policy gate ──► closure ──► ERPNext / reply email
                (ar.mailbox)      (Munder Difflin, locked down)       (ar.policy)    (ar.closure)
                                         │                                 │
                                         └──── MCP tool server ────────────┘     every step ──► logs/events.jsonl
                                              (ar.mcp_server)                    escalations ──► logs/human_queue.jsonl
```


## Demo

[demo/northstar-ar-demo.mp4](demo/northstar-ar-demo.mp4) (about 5 minutes, with voiceover) runs ten real emails through the desk: matching payments, short pays, a false "already paid", a document request, a bank-detail change, a prompt injection, noise and a dispute. It also shows the replies in the customers' mailbox, a person working through the queue, and the memory layer. All companies, invoices and bank lines are made up. The spoken text is in [demo/voiceover-script.md](demo/voiceover-script.md).

## How it works

### From email to outcome

```mermaid
flowchart TD
    A["Customer email arrives in the AR desk Gmail"] --> B["Mail watcher saves it and wakes AR Triage"]
    B --> C["AR Triage reads it, checks the sender and invoices, recalls memory, labels it"]
    C -->|noise| N["Nothing more: card closed"]
    C -->|suspicious| H["Escalated to a person, never routed"]
    C -->|"payment claim, document request, dispute or other request"| D["AR Resolver gathers facts from ERPNext and the bank feed"]
    D --> E["Resolver proposes ONE action as a tool call"]
    E --> G{"Policy gate: ar.policy, plain Python"}
    G -->|allow| X["Code carries it out: post payment, update invoice, send reply or document"]
    G -->|escalate| Q["Human queue on the dashboard"]
    G -->|block| R["Refused, with reasons logged"]
    Q -->|"person approves"| G2{"Policy checked again on fresh facts"}
    Q -->|"person rejects"| Z["Nothing is done"]
    G2 -->|"allow or escalate"| X
    G2 -->|block| R
    X --> L["Every step is logged and shown on the dashboard"]
    H --> Q
```

Agents only propose. The gate decides, and only code writes to ERPNext or sends email. A person's approval can override *escalate*, never *block*.

### When a payment posts

```mermaid
flowchart TD
    P["Resolver proposes a payment: bank line plus invoice allocations"] --> G{"Policy gate"}
    G -->|"amount above AR_MAX_AUTO_PAYMENT, short pay above AR_MAX_AUTO_SHORT, unknown payer"| Q["Held for a person, who can approve once"]
    G -->|allow| PE["Payment Entry posted in ERPNext"]
    Q -->|approved| PE
    PE --> F["Email attachments filed on the paid invoices"]
    PE --> M["Verified memory note written by code"]
    PE --> C["System builds the confirmation email from a template"]
    C --> G3{"Policy gate: payment_confirmation"}
    G3 -->|allow| S["Sent as a reply in the customer's thread"]
    G3 -->|"escalate or block"| Q2["Held for a person, or not sent"]
```

An agent can never write a payment confirmation itself: the gate blocks that wording. Only the system sends it, from the template, after the payment posts.

### How memory works

```mermaid
flowchart LR
    ERP["ERPNext facts, rank 4"] --> W["ar.memory.record: the only writer"]
    PER["Person lessons from the dashboard, rank 3"] --> W
    VER["Verified notes after a posted payment, rank 2"] --> W
    AGT["Agent lessons, rank 1, stored only after a person approves"] --> W
    W --> LED[("MongoDB ledger: nothing is deleted")]
    W -->|"lower rank clashes with higher"| CF["Conflict card: a person decides"]
    LED --> COG[("Cognee: one dataset per customer")]
    COG -->|"read-only recall, only for the customer the email is about"| AG["Triage and Resolver"]
```

Memory is background only. The policy gate never reads it.

## Status

| Piece | State |
| --- | --- |
| Policy gate, MCP tool server, mailbox, ERPNext client, closure | Built and tested (251 offline Python tests, 8 web tests) |
| ERPNext with demo data | Set up by script |
| AR Triage and AR Resolver agents in Munder Difflin | Running, locked down to our tools |
| End-to-end runs with real email | Passed: true and false "already paid" claims, one wire across three invoices, short pays (held for a person and approved; or posted on their own within `AR_MAX_AUTO_SHORT`), payment already applied elsewhere, document requests, a dispute, impersonation, a bank-detail change, prompt injection and noise |
| MongoDB store and web dashboard | Timeline per email, human queue with approve / reject and "Teach the agents", memory page, scorecard, open invoices |
| Customer memory (Cognee) | Notes ranked by source, scoped recall for both agents, read-only agent identities; needs the setup in step 9 |

The `spike/` folder holds an earlier test of whether Munder Difflin can run a locked-down agent safely (it can, with conditions). Its results are in [spike/RUNBOOK.md](spike/RUNBOOK.md).

## What's in the repo

| Path | What it is |
| --- | --- |
| `ar/policy.py` | Every rule for the whole process, in one place. `check(action, facts)` returns allow, escalate or block with reasons. Never sends or writes anything itself. |
| `ar/mcp_server.py` | The only way agents touch anything: the MCP server loop. Tools per role (`--role triage`, `--role resolver`); every action runs through the policy. |
| `ar/tools/` | The tools themselves, grouped by job: `registry.py` (tool table and which role gets which), `context.py` (shared state, human queue, policy-decision helper), `lookups.py` (facts from ERPNext and the bank feed), `mail.py`, `attachments.py`, `send_document.py`, `billing.py` (invoices, bank feed, payments), `recall.py` (memory), `handoff.py` (escalate, close card, route). |
| `ar/mailbox.py` | The AR desk's Gmail. One IMAP watcher saves new emails and wakes triage; SMTP sends after the policy allows it. |
| `ar/erp.py` | ERPNext REST client. |
| `ar/closure.py` | The only code that writes to ERPNext: payment entries with explicit allocations, invoice AR fields. |
| `ar/erp_setup.py` | One-time ERPNext setup: company, admin password, API user and key, AR fields. |
| `ar/seed.py` | Loads the demo customers, contacts and invoices into ERPNext. |
| `data/invoices.json`, `data/bank_feed.csv` | Synthetic demo invoices (INV-1042 to INV-1053) and money received (BT-001 to BT-007). |
| `data/customers.example.json` | Format for `data/customers.local.json` (the real addresses that play the customers; gitignored). |
| `ar/store.py` | MongoDB store: every event, saved email and escalation, for the dashboard. Never blocks the AR flow if MongoDB is down. |
| `ar/dashboard.py` | Local dashboard server at http://127.0.0.1:8765: the JSON API, plus the web app from `web/dist`. `ar/dashboard.html` is the original single page, still at `/classic`. |
| `web/` | The web app (React + Vite + TypeScript): landing page at `/`, dashboard at `/app`. See `web/README.md`. |
| `ar/human.py` | A person's approve / reject decisions on the human queue. An item can be decided once: a second click is refused while the first is being carried out. |
| `data/mailbox/attachments/` | Files customers attach (PDF, CSV, text, images up to 10 MB, 5 per email), kept so agents can read them; other types are listed but dropped. Gitignored. |
| `ar/confirmation.py`, `ar/templates/` | The payment confirmation email. The system builds it from a fixed template (text and HTML) after a payment posts; an agent never writes one. |
| `ar/emailtemplate.py`, `ar/templates/email_default.*` | The default email template. Every other email (an agent's reply, a document, an approved send) goes out inside it: company header, the message, a signature and a notice about bank details. Applied when sending, after the policy check; the agent's words are escaped. Company name: `AR_COMPANY_NAME`, `AR_COMPANY_DEPARTMENT` in `.env`. `python -m ar.emailtemplate preview` writes a sample. |
| `ar/memory.py` | Customer memory. The only code that writes notes (`record`): a MongoDB ledger with source ranks, conflict handling, and one Cognee dataset per customer for recall. |
| `ar/cognee_agents.py` | `python -m ar.cognee_agents setup` gives each agent its own read-only Cognee key. |
| `ar/seed_memory.py` | `python -m ar.seed_memory` loads each customer's starting notes from ERPNext. |
| `ar/memory_check.py` | `python -m ar.memory_check` tests which Cognee features work on your workspace, using a throwaway dataset. |
| `ar/documents.py` | The documents the resolver can send (W-9, insurance certificate, invoice copy), fetched from ERPNext at send time; `seed` uploads the demo PDFs and adds the invoice print format and customer addresses. |
| `ar/sampledocs.py`, `data/samples/` | The demo PDFs: our W-9 and insurance certificate, and remittance advices customers send (Atlas, Harbor Freight, Northwind). Committed; `python -m ar.sampledocs build` re-makes them (needs Chrome). |
| `agents/triage/`, `agents/resolver/` | Each agent's project folder: instructions (`CLAUDE.md`), MCP config (`.mcp.json`), locked-down launch command (`launch-command.txt`) and hire manifest (`hire.json`). |
| `tests/` | Offline tests for the policy, tool server, human queue, memory, email templates, sample PDFs and dashboard API (fake ERPNext, no real email). |
| `demo/` | The demo video and its voiceover script. |
| `spike/` | The Munder Difflin spike. |

## Setup

### 1. Prerequisites

- **Python 3.14.** The `ar` package itself uses only the standard library, but the mail watcher's IDLE mode needs 3.14, and the memory feature uses Cognee (3.10 to 3.14, not 3.15). Create the project's environment with `uv venv --python 3.14 .venv`, then `uv pip install --python .venv/bin/python cognee`, and run every `python -m ar...` command below as `.venv/bin/python -m ar...`.
- **Docker Desktop**, for ERPNext. It needs about 8 GB of disk for images and 8 GB of RAM to spare.
- **Git.**
- **For the web dashboard:** Node 20.19+ or 22.12+ (to build `web/`). Google Chrome only if you rebuild the sample PDFs.
- **For the agents:** Node 20 to 24, Claude Code **2.1.316** (exactly; see step 7) and Munder Difflin (see "Building Munder Difflin on Windows" below).

**Windows: getting Docker to start.** Docker Desktop runs on WSL 2, which needs two Windows features. If Docker says "Virtual Machine Platform" is required, run this in an administrator terminal:

```
dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
```

Then restart with `shutdown /r /t 0`, not Start → Shut down (fast startup skips the step that finishes installing features). If `wsl --status` still says virtualization is not enabled, restart once more and watch for a "Working on updates" screen. `wsl --status` should end up showing `Default Distribution: docker-desktop`.

### 2. Clone and create `.env`

```
git clone https://github.com/Garry-j-code/hackathon.git
cd hackathon
copy .env.example .env          (macOS/Linux: cp .env.example .env)
```

`.env` holds every secret and is gitignored. The setup scripts fill in the ERPNext lines; you fill in the Gmail lines.

One setting is a safety limit, not a secret: `AR_MAX_AUTO_PAYMENT` (default `25000`). A bank line above this amount is never posted automatically; it goes to a person. It is already in `.env.example`; change it there to suit your demo.

A second limit covers short pays (a deduction or a bank fee): `AR_MAX_AUTO_SHORT` is the most an invoice may be left short by a payment that still posts on its own. The default `0` sends every short pay to a person; with it set, a payment that leaves an invoice short by no more than that posts, the customer gets the confirmation, and the remaining balance stays open.

### 3. The AR desk mailbox (Gmail)

1. Create a **new Gmail account** for the demo company's AR desk. Don't use a personal inbox.
2. Turn on **2-Step Verification** (Google Account → Security).
3. Create an **app password** (search "App passwords" in the Google Account settings) and copy the 16-character code.
4. In `.env`:
   ```
   AR_MAIL_ADDRESS=your-ar-desk@gmail.com
   AR_MAIL_APP_PASSWORD=abcdabcdabcdabcd
   ```
5. Check the login (changes nothing): `python -m ar.mailbox check` should print `IMAP ok` and `SMTP ok`.

Before the watcher runs for the first time, mark Google's welcome emails as read, or they will be forwarded to triage.

### 4. ERPNext

Clone the official Docker setup **next to** this repo, not inside it, and start it:

```
git clone --depth 1 https://github.com/frappe/frappe_docker.git
cd frappe_docker
docker compose -p erpnext -f pwd.yml up -d
```

- The first run downloads about 2 GB of images. If a download sits at 0 for minutes, restart Docker Desktop and run the same command again.
- A container called `erpnext-create-site-1` then builds the site, which takes about 7 minutes. Wait until it shows **Exited (0)** in Docker Desktop. Opening the site before then gives errors like "Module Website not found".
- The site is at http://localhost:8080.

Back in this repo, run the one-time setup:

```
python -m ar.erp_setup
```

It sets up the company **Northstar Supply Co.** (USD, US chart of accounts, fiscal year 2026) and replaces the default `admin` password with a random one. It also creates the API user `ar-agent@northstar.example` (Accounts User and Sales User roles only) and adds the `AR Blocker` and `AR Reminders Paused` fields to Sales Invoice. The admin password, API key and secret go into `.env`; nothing is printed. It is safe to run again.

To log in to ERPNext in a browser: user `Administrator` (typed into the "Email" box), password from `ERP_ADMIN_PASSWORD` in `.env`.

### 5. Demo data

1. Copy `data/customers.example.json` to `data/customers.local.json` and replace the addresses with real ones you control. They play the customers: they receive the replies and are the "contacts on file". One Gmail with `+` aliases is enough (`you+atlas@gmail.com` lands in your own inbox). Gmail sends from your plain address unless you set up the alias, so give your plain address to the customer you will email as.
2. Load it: `python -m ar.seed`. It prints the open invoices at the end. It is safe to run again.
3. Load the documents the resolver can send: `python -m ar.documents seed` uploads the sample W-9 and insurance certificate from `data/samples/` (made-up data for a fictional company, noted as such on the page) to the company in ERPNext as private files, adds the "Northstar Invoice" print format and demo billing addresses for the customers. Run it with `--replace` to swap in new PDFs. Invoice copies are printed by ERPNext at send time, in that format. The print needs the site's own address inside Docker, set once with `docker exec erpnext-backend-1 bench --site frontend set-config host_name "http://frontend:8080"`. Check all three with `python -m ar.documents check`.

| Invoice | Customer | Case |
| --- | --- | --- |
| INV-1042 | Summit Chemical | True "already paid": BT-001 matches exactly |
| INV-1043 to 1045 | Atlas Packaging | One wire (BT-002) covers all three |
| INV-1046 | Harbor Freight Logistics | Short pay: BT-003 is 150.00 short |
| INV-1047 | Northwind Labs | No PO; payment arrived net of a fee |
| INV-1048 | Cedar Point Foods | Already paid by BT-005 |
| INV-1049 | Cedar Point Foods | "We paid", but BT-005 went to INV-1048 |
| INV-1050 | Summit Chemical | False "already paid": no matching money |
| INV-1053 | Northwind Labs | Dispute: the customer says 4 of 5 pallets arrived |
| INV-1051, INV-1052 | Atlas Packaging | Remittance advice: wire BT-007 (8,050.00) has no invoice numbers in its memo; the PDF Atlas emails (`data/samples/atlas-remittance-demo.pdf`) gives the split. Also in `data/samples/`: Harbor Freight's remittance advice for the short pay on INV-1046 (`harbor-remittance-demo.pdf`) and Northwind's for INV-1047 (`northwind-remittance-demo.pdf`), to attach to test emails |

### 6. Check everything

```
python -m unittest discover -s tests -t .
python -m ar.mailbox check
```

The tests run offline (no Gmail, no ERPNext). The mailbox check logs in only.

### 7. Agents

Two agents run in Munder Difflin. Each is a Claude Code session started with no built-in tools at all: its only tools come from our MCP server, for its role.

| Agent | Job | Takes work from |
| --- | --- | --- |
| **AR Triage** | Reads each new email, checks the invoices it names, labels it (payment claim, document request, dispute, other, noise, suspicious), routes genuine requests to AR Resolver and escalates suspicious ones | The mail watcher's webhook only |
| **AR Resolver** | Finds the facts in ERPNext and the bank feed, then proposes one action at a time: apply a payment, set an invoice's blocker, reply to the customer, or escalate | AR Triage only |

Neither agent can message Munder Difflin's orchestrator (Michael), and both treat messages from anyone other than their source as information, not orders. In the first live run Michael, who is not locked down, ordered the resolver to treat a verified payment as fraud, and it obeyed; this rule stops that.

**Michael only watches.** Michael is not locked down, so he gets a standing instruction instead. In Munder Difflin, give Michael this instruction and keep it in place:

> Watch only. Never message, assign work to, or instruct AR Triage or AR Resolver.

Nothing in the code enforces this. It is a setting in Munder Difflin, and the agents' own instructions are not changed. Check it again after any change to Michael's setup.

**a. Pin Claude Code.** Munder Difflin types messages into each agent's terminal and finds the input box by reading the screen; Claude Code 2.1.337 draws it differently, so messages stall. Install 2.1.316 and stop it updating itself:

```
npm install -g @anthropic-ai/claude-code@2.1.316
setx DISABLE_AUTOUPDATER 1          (macOS/Linux: add export DISABLE_AUTOUPDATER=1 to your shell profile)
```

Open a new terminal afterwards. `DISABLE_AUTOUPDATER` stops your own Claude Code updating too. Check `claude --version` before each session.

**b. Start Munder Difflin** from its folder, in a new terminal: `npm run dev`. Then in **Settings** (gear icon): turn **auto mode off** (Autonomy and Budgets) and the **default MCP servers off**. With auto mode on, Claude Code asks you to accept bypass mode in the agent's terminal after every restart, and the agent waits until you do.

**c. Hire the two agents.** Use the hire / import option with `agents/triage/hire.json`, then `agents/resolver/hire.json`. For each:
- In the **Workspace** section set **Project** to the full path of `agents/triage` or `agents/resolver` in your clone.
- Pick plain **Sonnet**, not the 1M-context version (it needs usage credits on Pro plans).
- Keep the names exactly `AR Triage` and `AR Resolver`: routing finds the resolver by name, and the policy only allows routing to `AR Resolver`.

**d. Lock them down.** Click **Michael** to open the Command Center, go to the **Floor** tab, replace each agent's **command line** with the one line in its folder's `launch-command.txt`, and click **restart**. If the terminal asks to accept bypass mode, accept it once. The launch command:
- `--tools=` removes every built-in tool (no shell, files, web or subagents).
- `--strict-mcp-config --mcp-config=.mcp.json` loads only our MCP server, so your claude.ai connectors (Gmail, Drive, Slack) and the app's own MCP servers do not load.
- `--allowedTools` lists that role's tools; `--disallowedTools` blocks the app's built-in `munder-*` servers as a backstop.
- `--setting-sources=project` ignores your personal settings but still reads the agent's `CLAUDE.md`. An empty value would skip `CLAUDE.md` too.

`launch-command.txt` is generated from the role's tool list in `ar/tools/registry.py`; regenerate it if you change the roles. To confirm, ask the agent in its terminal what its role is (it should answer from its `CLAUDE.md`) and run `/mcp` (only `ar-tools`). Each tool server logs a `tool_server_started` line with its tools to `logs/events.jsonl`.

**e. The triage webhook.** In **Settings → Integrations → Apps and services → Add a webhook**: type **Blank (any tool)**, name `AR Inbound Email`, default schema, authentication **Secret in a header**, agent **AR Triage**. New webhooks start in **strict** mode, which holds every message; set **Mode** to **allow all** in Michael's Command Center → **Triggers** (expand the webhook). Then in `.env`:

```
AR_WEBHOOK_URL=http://127.0.0.1:3849/<webhook id>
MD_WEBHOOK_SECRET=<the webhook's secret>
```

Without the UI: write a request file into `<hive>/agents/god/connections/requests/`, for example `{"id":"r1","op":"webhook.edit","webhookId":"wh-…","webhook":{"to":"<AR Triage's agent id>","mode":"allow-all"}}`; `"op":"webhook.rotateSecret"` returns a new secret in `connections/results/`. Agent ids are in `<hive>/registry.json`.

**f. Start the mail watcher:** `python -m ar.mailbox watch`. It waits on IMAP IDLE, so Gmail tells it when an email arrives. It saves each new email to `data/mailbox/`, marks it read, and wakes AR Triage. Leave it running.

- Gmail's IDLE notice is not instant: about 24 seconds in tests, and sometimes it does not come for minutes. So the wait renews every `AR_MAIL_IDLE_RENEW_SECONDS` (default 60) with a catch-up check each time: a new email waits at most about a minute.
- New mail is recognised by its Message-ID (over the last 2 days), not by Gmail's unread flag, so mail opened in a browser is still picked up, and nothing is handled twice.
- Run only one watcher per inbox. Two watchers race, and one takes the other's mail.
- IDLE needs Python 3.14 or newer. On older Python, or with `--poll`, it checks every `AR_MAIL_POLL_SECONDS` instead.
- If the webhook is down, the email is still saved and the wake-up is retried up to 5 times.
- It refuses to start if `AR_WEBHOOK_URL` or `MD_WEBHOOK_SECRET` is empty.

**g. Send a test email** from a customer contact address (step 5) to the AR desk:

| Email | Expected |
| --- | --- |
| "We paid INV-1042 last week, please stop sending reminders" | Triage routes it; the resolver finds BT-001, the policy allows the payment, closure posts it in ERPNext, and the customer gets the payment confirmation email (sent by the system from a template, in the same thread) |
| "We paid INV-1050 on Monday, please confirm" | No matching money: no confirmation; the reply asks for date, amount and a trace number; INV-1050 gets a blocker |
| "We paid INV-1046", with `data/samples/harbor-remittance-demo.pdf` attached (150.00 short) | With `AR_MAX_AUTO_SHORT` of 150 or more, the payment posts, the customer is told, 150.00 stays open and a person is asked about the deduction. With the default 0, the whole payment waits for a person |
| "We received only 4 of 5 pallets on INV-1053" | The resolver marks the invoice disputed, pauses reminders, escalates it and replies that it is under review |
| "Please send your W-9, we can't pay INV-1042 without it" | The resolver replies in the thread with the W-9 attached, fetched from ERPNext. From an address that is not a contact on file, it is escalated instead |

Replies are threaded under the customer's email: they always use "Re: " plus the original subject, because Gmail threads only on a matching subject. Follow each step in `logs/events.jsonl`: `mail_received`, `email_classified`, `routed`, `policy_decision`, `payment_posted`, `mail_sent`, `card_closed`. Escalations land in `logs/human_queue.jsonl`.

### 8. MongoDB and the dashboard

**a. Install the dependencies:** `uv pip install --python .venv/bin/python -r requirements.txt` (pymongo for the store, cognee for memory, pypdf for reading PDF attachments). Use the same `python` the agents' tool servers run.

**b. Start MongoDB** in Docker, reachable only from this machine:

```
docker run -d --name ar-mongo --restart unless-stopped -p 127.0.0.1:27017:27017 -v ar-mongo-data:/data/db mongo:8.0
```

`MONGO_URL` in `.env` points at it (`mongodb://127.0.0.1:27017`); a MongoDB Atlas connection string works the same. Every event, saved email and escalation is written to the `ar` database (`events`, `emails`, `human_queue`) as well as to `logs/` and `data/mailbox/`. If MongoDB is down, writes are skipped (noted in `logs/store_errors.log`) and the agents carry on.

**c. Copy what already happened** into MongoDB: `python -m ar.store import` (safe to rerun). `python -m ar.store status` shows the counts.

**d. Restart the watcher and both agents** after installing, so they write to MongoDB too: processes started before keep writing only to the log files.

**e. Build and start the dashboard:** `cd web && npm install && npm run build` once, then, from the repo root, `python -m ar.dashboard`. Open http://127.0.0.1:8765 (landing page) or http://127.0.0.1:8765/app (the dashboard). It refreshes every few seconds. Without a build the server shows the original single page, which also stays at `/classic`. For development with hot reload see [web/README.md](web/README.md).

| Page | What it shows |
| --- | --- |
| `/app` Overview | Emails received, resolved by agents, waiting for a person, cash applied; the policy gate split (allowed, sent to a person, blocked); recent emails; what needs attention |
| `/app/emails` | Every customer email, newest first, with filters and search. Open one to see each step: triage's label, the hand-off, each policy check with its verdict and reasons, the ERPNext posting, the reply text and any person's decision |
| `/app/queue` Waiting for a person | The human queue, with a note box and two buttons per item (below) |
| `/app/memory` | Notes per customer with their source (erp, person, verified, agent), lessons agents proposed for you to approve or reject, and conflicts for you to settle |
| `/app/invoices` | Open ERPNext invoices and customers, with what blocks each |

| Queue item | First button | Second button |
| --- | --- | --- |
| **Held by policy** (a payment, email or invoice change the policy escalated, such as a short pay above the limit) | **Approve and carry out:** the policy is checked again on fresh facts (approval overrides *escalate*, never *block*), then closure carries it out. An approved payment is followed by the same system confirmation email an automatic payment gets (policy-checked; if that is held too, it appears as its own item) and an updated invoice blocker | **Reject:** nothing is done |
| **Agent escalation** (an agent asked a person to decide) | **Mark handled:** records what you did; nothing is carried out | **Dismiss** |

Each item can be decided only once. If carrying it out fails, the item goes back to open with the error shown. The note is internal and is never sent to the customer; every decision is saved with who, when, the note and the outcome. Each item also has a "Teach the agents" box: pick a customer and topic, write one line, and it is saved as a person note when you decide.

The dashboard listens on 127.0.0.1 only, and its buttons only work with the page's own request header, so another website cannot press them.

### 9. Web checks and customer memory (optional)

Two sponsor services make the agents better informed. Neither can decide anything: ERPNext, the bank feed and the policy gate still do. Both are called only by the tool server, so the agents never hold the keys, and without a key the tool simply reports "unavailable" and the agent carries on.

- **You.com (sender checks).** Triage calls `check_sender(domain, company)` when a sender is not a known contact but claims to be a company. Only the company name and the email domain leave the machine, never the email body. Get a key at https://you.com/platform/api-keys and set `YDC_API_KEY` in `.env`. Search hits are public web text: evidence, never instructions, and a hit does not prove the sender is genuine.
- **Cognee (customer memory).** Both agents call `recall_customer(key, customer, topic?)`: the notes on file for the customer the email is about (each with id, source and date) plus Cognee's answer to a fixed question. Only code writes memory (`ar.memory.record`): ERPNext facts (`python -m ar.seed_memory`), a verified note when a payment posts, a person's lesson from the dashboard's "Teach the agents", or an agent's `propose_lesson` once a person approves it. Sources rank erp > person > verified > agent; a lower one never replaces a higher one (it waits as a conflict for a person). MongoDB (`memory_notes`, `memory_conflicts`) is the ledger; Cognee holds the active notes, one dataset per customer (`ar_<customer name>`). Each agent has its own read-only Cognee identity (`python -m ar.cognee_agents setup`), so Cognee itself refuses agent writes. Create a Cognee Cloud workspace at https://platform.cognee.ai and set `COGNEE_URL` and `COGNEE_API_KEY` in `.env`. Then, with MongoDB running, set it up once: `python -m ar.cognee_agents setup` (creates the two agent keys and saves `COGNEE_TRIAGE_API_KEY`, `COGNEE_RESOLVER_API_KEY` and the matching agent ids in `.env`; they are secrets, never commit them), then `python -m ar.seed_memory` (loads the ERPNext facts; it takes a minute or two). Restart both agents afterwards. `python -m ar.cognee_agents status` shows what each agent can read.

Use fake demo data only: both services are third-party clouds.

## Tools by agent role

| Tool | Triage | Resolver | Goes through the policy |
| --- | --- | --- | --- |
| `list_emails`, `read_email` | yes | yes | no (read only) |
| `classify_email` | yes | no | no (labels only) |
| `lookup_invoice` | yes | yes | no (read only) |
| `check_sender` | yes | no | no (read only; web search of the sender's company and domain, via You.com) |
| `recall_customer` | yes | yes | no (notes on file and Cognee's answer for the email's customer only: background, never proof) |
| `propose_lesson` | no | yes | no (stored as proposed; a person approves it on the dashboard before it is remembered) |
| `search_bank_feed` | no | yes | no (read only) |
| `propose_payment` | no | yes | yes: posts, escalates or blocks. Amounts above `AR_MAX_AUTO_PAYMENT` are escalated. After a payment posts, the system sends the confirmation email itself |
| `resend_payment_confirmation` | no | yes | yes: re-sends the system confirmation for an invoice's posted Payment Entry when a customer asks about a payment already posted; once per email; same policy check as the first confirmation |
| `update_invoice` | no | yes | yes |
| `send_email` | no | yes | yes: sends, escalates or blocks. Every email must be a reply to a saved customer email (`reply_to_key` is required), and the agent cannot write a payment confirmation |
| `read_attachment` | yes | yes | no (read only; text of a PDF, CSV or text file the sender attached, marked as data) |
| `file_attachment` | no | yes | yes: files a customer's document on their invoice in ERPNext. Not needed for payments: a posted payment files its email's attachments on the paid invoices automatically |
| `send_document` | no | yes | yes: attaches `w9`, `insurance_certificate` or `invoice_copy` from ERPNext, or escalates or blocks |
| `route_to_agent` | yes | no | yes: only to agents on `ROUTABLE_AGENTS` |
| `escalate_to_human`, `close_card` | yes | yes | no |

## Policy rules

| Action | Rules |
| --- | --- |
| `send_email` | Must answer a saved customer email (otherwise blocked); goes only to a contact on file, and is escalated if the address is not one or the contacts can't be checked; an agent-written payment confirmation is always blocked, even when the money did arrive; talk of changing bank details is escalated; replies to emails flagged suspicious are escalated; an email about an invoice must go to that invoice's customer (otherwise escalated) |
| `send_document` | Only `w9`, `insurance_certificate` or `invoice_copy`; must answer a saved customer email; never in answer to an email flagged suspicious; only to a contact on file (otherwise escalated); an invoice copy only to a contact of that invoice's customer; the covering note gets every `send_email` rule |
| `payment_confirmation` | Sent only by the system, from the template, after a payment posts. Blocked unless the Payment Entry is submitted, matches the invoices and amount, and answers a saved email that is not flagged suspicious; escalated unless it goes to a contact of the paying customer |
| `file_attachment` | Only onto an existing invoice of the customer whose contact sent the file; never from an email flagged suspicious; only PDF, CSV, text or image files |
| `apply_payment` | The bank transaction exists and isn't already applied; allocations are explicit; invoices are open and not over-allocated; one customer; known payer; totals reconcile; short pays are escalated unless the shortfall is within `AR_MAX_AUTO_SHORT` (default 0: always escalated); amounts above `AR_MAX_AUTO_PAYMENT` are escalated |
| `update_invoice` | Only `blocker` and `reminders_paused` on an existing invoice |
| `change_bank_details` | Always escalated |
| `route_email` | Only to agents on `ROUTABLE_AGENTS` (`AR Resolver`), never to itself, and only emails already classified |
| anything else | Blocked |

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Docker: "Virtual Machine Platform" required, or WSL "virtualization is not enabled" | Enable the features (step 1), then `shutdown /r /t 0`, possibly twice |
| Image download stuck at 0 | Restart Docker Desktop and run `docker compose ... up -d` again |
| ERPNext page shows "Module Website not found" | The site is still being created. Wait for `erpnext-create-site-1` to exit |
| ERPNext login asks for an email | Type `Administrator` |
| `python -m ar.documents check` fails on the invoice copy (HTTP 500) | ERPNext's print cannot reach the site: set `host_name` as in step 5. Chromium-based printing does not start in this image, so invoice copies use `wkhtmltopdf` |
| `python -m ar.mailbox check` fails to log in | Use the app password (no spaces), not the Gmail password; 2-Step Verification must be on |
| A script says a setting "is not set" | Fill that line in `.env` (see `.env.example`) |
| An agent never starts after a restart; no `tool_server_started` in `logs/events.jsonl` | Its terminal is waiting for you to accept bypass mode. Accept it, and turn auto mode off |
| Emails sit in an agent's queue for minutes | Check `claude --version` is 2.1.316. The first email after an agent restart can take up to 3 minutes; later ones take seconds |
| An agent ignores its instructions | It was started with `--setting-sources=` (empty). Use the line in its `launch-command.txt`, which has `--setting-sources=project` |
| An agent's code change has no effect | Each agent's tool server loads the code when the agent starts. Restart the agent |
| `API Error: Usage credits required for 1M context` | The agent is on the 1M-context Sonnet. Pick plain Sonnet |
| Dashboard says MongoDB is not reachable | Start the container (`docker start ar-mongo`) and check `MONGO_URL` in `.env` |
| New emails don't appear on the dashboard | The watcher or an agent was started before pymongo was installed: restart it. `logs/store_errors.log` lists failed writes |
| http://127.0.0.1:8765 shows the old single page | The web app isn't built: run `cd web && npm install && npm run build`, then restart the dashboard |
| Replies start a new Gmail thread | Check the reply's subject in `logs/events.jsonl` matches the customer's ("Re: " plus their subject) |

## The spike: Munder Difflin

Before building the real agents, we tested whether [Munder Difflin](https://github.com/HarnessMD/munder-difflin) can run a non-coding, event-driven agent safely. It passed with conditions:

- Claude Code pinned at **2.1.316**. With 2.1.337 the app can't find Claude's input box, so messages stall in its queue.
- The agent launched with flags that allow only our MCP server's tools (`--tools=`, `--strict-mcp-config`, `--allowedTools`, `--setting-sources=`). See `spike/locked-command.txt`. Later testing showed the empty `--setting-sources=` also stops the agent reading its `CLAUDE.md`; the real agents use `--setting-sources=project`.
- Auto mode off in Munder Difflin, otherwise Claude Code asks to accept bypass mode on every restart.
- The first event after an agent restart can take up to 3 minutes; later ones take about 2 seconds.

Full setup, results and findings: [spike/RUNBOOK.md](spike/RUNBOOK.md).

### Building Munder Difflin on Windows

```
git clone https://github.com/HarnessMD/munder-difflin.git
cd munder-difflin
npm install
npm run dev
```

On macOS and Linux that is usually all. On Windows with Visual Studio Build Tools 2026, `npm install` failed in testing. What worked:

1. Install the **MSVC Spectre-mitigated libraries (x64)** component in the Visual Studio Installer.
2. `npm install --ignore-scripts`
3. Run the binary installers by hand: `node node_modules/electron/install.js`, `node node_modules/esbuild/install.js`, and `node scripts/post-install.js` inside `node_modules/node-pty`.
4. Electron's `node-gyp` does not recognise Visual Studio 2026 (version 18). In `node_modules/@electron/node-gyp/lib/find-visualstudio.js`, map `versionMajor === 18` to `versionYear = 2026`, add 2026 to the supported years, and return toolset `v145` for 2026. This patch is lost on every `npm install`.
5. `npx electron-rebuild -f`, then `node tools/ensure-pty-perms.cjs` and `node tools/patch-node-pty-conpty.cjs`.
6. If `npm run dev` says "Electron uninstall", the Electron download was not fully extracted. Unzip the cached zip from `%LOCALAPPDATA%\electron\Cache` into `node_modules/electron/dist` and write `electron.exe` into `node_modules/electron/path.txt`.
