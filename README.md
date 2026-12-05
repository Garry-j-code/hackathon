# AR email agents (hackathon)

Agents that read accounts-receivable emails, check the sender, look up customer history and ERPNext facts, and ask a human to approve before anything is closed.

This repo is being moved in from Agentic-Finance-Hack in small pull requests. Full setup steps arrive in the last PR.

## Setup so far
1. Python 3.14 in a `.venv`.
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in your own keys. Never commit `.env`.
