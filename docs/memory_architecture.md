# Hindsight Memory Architecture

## Design boundary

The project keeps two kinds of information in two places:

- **SQLite stores facts and operational state:** vendor master data, GSTIN, payment terms, purchase orders, amounts, invoice numbers and dates, status, the recommendation saved for an invoice, and the clerk's final decision/action for auditing and the learning-curve calculation.
- **Hindsight stores learned experience:** recurring vendor behavior, discrepancy patterns, and the AP clerk's prior resolutions and notes that may help with a later invoice.

Hindsight is not used as the authoritative vendor, PO, invoice, or payment-status database. The agent reads those facts from the invoice and its SQLite relationships, then optionally supplements them with retrieved experience.

## Vendor isolation and client operations

[`backend/memory.py`](../backend/memory.py) wraps the official `hindsight-client` Python SDK. `_bank_id(vendor_id)` creates a stable vendor-specific bank ID (`ap-vendor-<vendor-id-slug>`), so a recall for one vendor searches that vendor's bank. The client is configured from `HINDSIGHT_API_URL` and `HINDSIGHT_API_KEY` in the root `.env`.

- `remember(vendor_id, text, metadata, document_id=..., timestamp=...)` calls the SDK's `Hindsight.retain(...)`.
- `recall(vendor_id, query, limit=...)` calls `Hindsight.recall(...)` and returns the first `limit` ranked results. Hindsight's API budgets recall by tokens, so the adapter requests up to 4096 tokens and applies the count limit locally.
- `reflect(vendor_id, query, budget=...)` calls `Hindsight.reflect(...)` to synthesize vendor-level learned policies and exception boundaries across stored facts and observations.
- `remember_outcome(...)` turns the agent recommendation and clerk action/note into a short experience narrative and retains it in that vendor's bank.

When `document_id` is supplied, `remember` uses Hindsight's `update_mode="replace"`. This makes the seed history and per-invoice feedback documents safe to update without accumulating duplicate copies of the same document.

## What gets remembered

[`data/vendor_quirks.md`](../data/vendor_quirks.md) describes the synthetic examples: a recurring freight charge, repeated GSTIN typo, duplicate after a payment reminder, missing PO on routine low-value stationery, small tax rounding difference, backdated invoice dates, and due-date variation. These descriptions are learned history, not substitutes for the vendor's registered GSTIN, contract terms, PO values, or invoice/payment records in SQLite.

[`backend/seed.py`](../backend/seed.py) groups each vendor's synthetic quirk and invoice-by-invoice agent/clerk resolutions into one experience document. It writes that text to the vendor's bank with a stable ID such as `ap-seed-v1-dakshin-packaging`. A rerun replaces the corresponding seed document. The narrative includes the recommendation, reason, clerk action, and resolution so the memory can surface both patterns and prior decisions.

At runtime, the `/invoices/{id}/feedback` route in [`backend/main.py`](../backend/main.py) first commits the clerk's final action and status to SQLite. It then calls `remember_outcome(...)` with the agent decision, clerk action (including a corrected decision where applicable), and optional note. The route uses `invoice-outcome-{invoice_id}` as a stable document ID, so later feedback for that invoice replaces its prior outcome document. If Hindsight is unavailable, the SQLite clerk action is retained and the API response reports that memory storage failed.

## When recall happens

[`backend/agent.py`](../backend/agent.py) runs deterministic checks from [`backend/rules.py`](../backend/rules.py) against the invoice, vendor, and PO facts. With `use_memory=True`, it queries Hindsight for relevant prior resolutions from the invoice vendor's bank. The invoice facts, rule flags, and returned memories are passed into the decision prompt. The response's `memories_used` values are checked against the recalled IDs before being returned to the UI.

With `use_memory=False`, the recall call is skipped. The model receives only the invoice and rule flags, providing the demo baseline. If Gemini returns invalid JSON or is unavailable, the agent falls back to deterministic decisions; when a sole amount-mismatch flag exactly matches a recalled, clerk-approved amount pattern, the fallback can use that experience. The result identifies which memories were used.

The `GET /vendors/{vendor_id}/memory` route is a separate inspector query (`recall`), and `GET /vendors/{vendor_id}/policy` uses `reflect()` to synthesize the vendor's learned exception policy. The frontend calls both to show the vendor profile's learned history. The invoice decision inspector displays the decision's `recalled_memories` and highlights IDs listed in `memories_used`.

## Feedback and learning curve

Clerk feedback updates the invoice's SQLite status, `clerk_action`, `clerk_decision`, and `feedback_at`. The final decision is normalized for comparison (`approve` becomes `APPROVE`; `reject` becomes `HOLD`; `correct` uses the clerk-supplied decision). The same outcome is retained in Hindsight as experience for future recall.

`GET /stats/learning-curve` calculates a chronological cumulative agreement rate from the SQLite interaction records. Hindsight supplies the experience that can influence later recommendations; SQLite remains the source for the chart's auditable agent-vs-clerk comparison.

## Code map

- Facts and ORM relationships: [`backend/db.py`](../backend/db.py)
- Deterministic checks: [`backend/rules.py`](../backend/rules.py)
- Hindsight SDK wrapper: [`backend/memory.py`](../backend/memory.py)
- Prompting, recall, validation, and fallback: [`backend/agent.py`](../backend/agent.py)
- Gemini provider wrapper: [`backend/llm.py`](../backend/llm.py)
- Feedback and memory-inspector routes: [`backend/main.py`](../backend/main.py)
- Synthetic history loading: [`backend/seed.py`](../backend/seed.py)
