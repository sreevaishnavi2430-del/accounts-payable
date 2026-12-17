"""Invoice review flow: facts and rules, optional experience, then a recommendation."""

import json
import re
from datetime import date, datetime
from decimal import Decimal

from backend.llm import call_llm
from backend.memory import recall
from backend.rules import check_invoice

DECISIONS = {"APPROVE", "HOLD", "QUERY_VENDOR"}


def _read(record, key, default=None):
    if isinstance(record, dict):
        return record.get(key, default)
    return getattr(record, key, default)


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _invoice_payload(invoice) -> dict:
    """Convert either an ORM invoice or a plain dictionary to prompt-safe facts."""
    fields = (
        "id", "vendor_id", "po_id", "invoice_number", "amount", "gst_amount",
        "invoice_date", "received_date", "due_date", "status", "invoice_gstin",
    )
    payload = {field: _json_value(_read(invoice, field)) for field in fields}
    vendor = _read(invoice, "vendor")
    if vendor is not None:
        payload["vendor"] = {
            key: _json_value(_read(vendor, key))
            for key in ("id", "name", "gstin", "payment_terms_days", "category")
        }
    po = _read(invoice, "purchase_order")
    if po is not None:
        payload["purchase_order"] = {
            key: _json_value(_read(po, key))
            for key in ("id", "vendor_id", "po_number", "amount", "status")
        }
    return payload


def _parse_json(text: str) -> dict:
    """Parse JSON from model output, tolerating code fences or brief surrounding text."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start:end + 1]
    result = json.loads(cleaned)
    if not isinstance(result, dict):
        raise ValueError("LLM response must be a JSON object")
    decision = result.get("decision")
    reason = result.get("reason")
    confidence = result.get("confidence")
    memories_used = result.get("memories_used")
    if decision not in DECISIONS:
        raise ValueError("LLM response has an invalid decision")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("LLM response needs a non-empty reason")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("LLM response confidence must be a number from 0 to 1")
    if not isinstance(memories_used, list) or not all(isinstance(item, str) for item in memories_used):
        raise ValueError("LLM response memories_used must be a list of strings")
    return {
        "decision": decision,
        "reason": reason.strip(),
        "confidence": float(confidence),
        "memories_used": memories_used,
    }


_CURRENCY_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)
_APPROVED_RE = re.compile(r"\b(?:approv(?:e|ed|al)|accept(?:ed)?|confirm(?:ed)?)\b", re.IGNORECASE)


def _fallback(flags: list[dict], memories: list[dict], invoice=None) -> dict:
    """Use conservative rule decisions (plus exact recalled precedent) if Gemini fails."""
    codes = {item["code"] for item in flags}

    if codes == {"amount_mismatch"} and flags:
        variance = abs(Decimal(flags[0]["variance"]))
        for memory in memories:
            text = memory["text"]
            mentions_amount = any(
                abs(Decimal(value.replace(",", "")) - variance) <= Decimal("0.01")
                for value in _CURRENCY_RE.findall(text)
            )
            if mentions_amount and _APPROVED_RE.search(text):
                return {
                    "decision": "APPROVE",
                    "reason": f"This ₹{variance:.2f} variance matches a vendor-specific charge the clerk previously approved.",
                    "confidence": 0.68,
                    "memories_used": [memory["id"]],
                }

    if codes == {"po_missing"} and invoice is not None:
        raw_amount = _read(invoice, "amount")
        inv_amount = Decimal(str(raw_amount)) if raw_amount is not None else Decimal("999999")
        for memory in memories:
            text = memory["text"]
            if ("no po" in text.lower() or "without a po" in text.lower() or "missing po" in text.lower()) and _APPROVED_RE.search(text):
                if inv_amount <= Decimal("10000"):
                    return {
                        "decision": "APPROVE",
                        "reason": f"Low-value routine order (₹{inv_amount:.2f}) without a PO matches prior clerk-approved vendor practice.",
                        "confidence": 0.65,
                        "memories_used": [memory["id"]],
                    }

    if codes == {"gst_rounding_mismatch"}:
        for memory in memories:
            if "round" in memory["text"].lower() and _APPROVED_RE.search(memory["text"]):
                return {
                    "decision": "APPROVE",
                    "reason": "Minor per-line GST rounding difference matches previously approved vendor billing practice.",
                    "confidence": 0.65,
                    "memories_used": [memory["id"]],
                }

    if codes == {"date_gap_backdated"}:
        for memory in memories:
            if ("backdat" in memory["text"].lower() or "month end" in memory["text"].lower() or "month-end" in memory["text"].lower()) and _APPROVED_RE.search(memory["text"]):
                return {
                    "decision": "APPROVE",
                    "reason": "Month-end invoice date gap matches known vendor billing timing previously approved by the clerk.",
                    "confidence": 0.64,
                    "memories_used": [memory["id"]],
                }

    if not flags:
        decision = "APPROVE"
    elif "duplicate_invoice" in codes or "po_vendor_mismatch" in codes or "gst_amount_mismatch" in codes:
        decision = "HOLD"
    elif "gstin_mismatch" in codes or "gstin_format_invalid" in codes or "payment_terms_mismatch" in codes:
        decision = "QUERY_VENDOR"
    elif "po_missing" in codes or "po_not_found" in codes or "amount_mismatch" in codes:
        decision = "HOLD"
    elif "gst_rounding_mismatch" in codes or "date_gap_backdated" in codes:
        decision = "HOLD"
    else:
        decision = "HOLD"
    reason = "Rule-based fallback: " + (" ".join(item["message"] for item in flags) if flags else "all deterministic checks passed.")
    return {"decision": decision, "reason": reason, "confidence": 0.5, "memories_used": []}


def process_invoice(invoice, use_memory: bool = True) -> dict:
    """Review one invoice and return a validated decision plus explainability data."""
    flags = check_invoice(invoice)
    payload = _invoice_payload(invoice)
    memories = []
    memory_error = None

    if use_memory:
        vendor_id = _read(invoice, "vendor_id")
        vendor_name = _read(_read(invoice, "vendor"), "name", vendor_id)
        flag_summary = ", ".join(item["code"] for item in flags) or "routine check"
        try:
            recalled = recall(
                str(vendor_id),
                f"How has the AP clerk resolved past discrepancies for {vendor_name}, especially invoices with: {flag_summary}?",
                limit=5,
            )
            memories = [
                {
                    "id": f"M{index}",
                    "text": item.text,
                    "type": getattr(item, "type", None),
                    "occurred_start": _json_value(getattr(item, "occurred_start", None)),
                }
                for index, item in enumerate(recalled, start=1)
            ]
        except Exception as exc:
            # Keep invoice review available if the memory service is temporarily down.
            memory_error = str(exc)

    memory_text = "\n".join(
        f"[{item['id']}] ({item.get('type') or 'memory'}) {item['text']}"
        for item in memories
    ) or "No recalled vendor history."
    prompt = f"""You are an Accounts Payable clerk assistant for an Indian MSME. Review the invoice and recommend one action.

Invoice facts (SQLite):
{json.dumps(payload, indent=2, ensure_ascii=False)}

Deterministic rule flags:
{json.dumps(flags, indent=2, ensure_ascii=False)}

Learned vendor experience (Hindsight):
{memory_text if use_memory else "Memory is OFF. Ignore vendor history and use only the invoice facts and rule flags."}

Choose APPROVE, HOLD, or QUERY_VENDOR. Treat rule flags as material evidence.
- A prior clerk resolution may justify APPROVE on a matching, bounded vendor-specific quirk (such as a known ₹275 freight line, ₹5 packing line, ₹1 GST rounding, low-value PO-less stationery, or month-end receipt lag).
- Respect boundaries: do NOT approve if the variance or amount far exceeds the learned precedent (e.g., ₹1,200 when only ₹275 is standard, or high-value order without PO), and never override duplicate_invoice, po_vendor_mismatch, or an uncorrected GSTIN mismatch without citing prior correction practice.
- Do not invent facts. Return only valid JSON with exact keys: {{"decision":"APPROVE|HOLD|QUERY_VENDOR","reason":"brief explanation","confidence":0.0,"memories_used":["M1"]}}. confidence must be from 0 to 1. memories_used must contain only the IDs of recalled memories that affected this decision (empty array when memory is OFF or no memories affected it)."""

    model_error = None
    try:
        parsed = _parse_json(call_llm(prompt))
        valid_memory_ids = {item["id"] for item in memories} if use_memory else set()
        parsed["memories_used"] = [item for item in parsed["memories_used"] if item in valid_memory_ids]
        parsed["source"] = "gemini"
    except Exception as exc:
        model_error = str(exc)
        parsed = _fallback(flags, memories, invoice=invoice)
        parsed["source"] = "rules_and_memory_fallback" if parsed["memories_used"] else "rules_fallback"

    return {
        **parsed,
        "rule_flags": flags,
        "recalled_memories": memories,
        "memory_enabled": use_memory,
        "memory_error": memory_error,
        "model_error": model_error,
    }
