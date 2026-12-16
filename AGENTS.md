# Project Instructions

## Project
An Accounts Payable (AP) Agent for a small Indian company, built for the hackathon HackwithHyderabad 4.0 (theme: AI agents that learn using Hindsight memory).

## What It Does
An AP clerk receives vendor invoices. The agent checks each invoice (PO match, duplicate invoice, GST number, amount, payment terms) and recommends: `APPROVE`, `HOLD`, or `QUERY_VENDOR`, with a reason. The clerk then approves, rejects, or corrects the decision. That outcome is stored in Hindsight memory, so the next time a similar invoice from the same vendor arrives, the agent handles it better.

## Core Rule
Hindsight memory stores **learned experience** (vendor quirks, past discrepancy resolutions, what the clerk approved or rejected). SQLite stores **facts** (vendors, POs, invoices, payment status). Never mix the two roles.

## Stack
- Backend: Python + FastAPI + SQLite (SQLAlchemy).
- Frontend: React + Vite.
- Memory: Hindsight (Cloud).
- LLM: Gemini, behind one function `call_llm(prompt)` so the provider can be swapped in one file.
- Config via `.env` (never commit it).

## Judging
- Innovation: 30%.
- Use of Hindsight memory: 25% (memory must visibly improve the agent over time).
- Technical implementation: 20%.
- UX: 15%.
- Real-world impact: 10%.

## Demo Story
It's month-end close. A clerk has 200 invoices pending.
- Interaction 1: the agent gives a generic answer.
- Interaction 5: it recalls vendor-specific history.
- Interaction 20: it handles a vendor's known quirk on its own.

The UI must show this with a **memory ON/OFF** toggle.

## Rules for Codex
- Do **not** guess the Hindsight API. Read the official docs at <https://hindsight.vectorize.io/> and the repository at <https://github.com/vectorize-io/hindsight>; use the exact client and method names from there.
- Keep code simple and commented.
- Work only on the step I ask for.
- Keep the scope tight: one workflow, one persona (AP clerk).
