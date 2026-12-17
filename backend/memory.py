"""Small adapter for vendor-scoped Hindsight experience memories."""

from datetime import date, datetime
import os
import re
from typing import Any

from dotenv import load_dotenv
from hindsight_client import Hindsight

# Resolve the root .env independently of the caller's current directory.
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def _settings() -> tuple[str, str]:
    """Read Cloud credentials only when an operation is requested."""
    base_url = os.getenv("HINDSIGHT_API_URL")
    api_key = os.getenv("HINDSIGHT_API_KEY")
    if not base_url or not api_key:
        raise RuntimeError("Set HINDSIGHT_API_URL and HINDSIGHT_API_KEY in the project .env")
    return base_url, api_key


def _bank_id(vendor_id: str) -> str:
    """Give each vendor an isolated bank with a stable, API-friendly ID."""
    slug = re.sub(r"[^a-z0-9-]+", "-", vendor_id.lower()).strip("-")
    if not slug:
        raise ValueError("vendor_id must contain at least one letter or number")
    return f"ap-vendor-{slug[:48]}"


def _string_metadata(metadata: dict[str, Any] | None) -> dict[str, str]:
    """Hindsight metadata values are strings; omit None values."""
    return {key: str(value) for key, value in (metadata or {}).items() if value is not None}


def _iso_timestamp(value: datetime | date | str | None) -> str | None:
    """Normalize optional timestamps for Hindsight's temporal memory index."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return f"{value.isoformat()}T17:00:00Z"
    return str(value)


def remember(
    vendor_id: str,
    text: str,
    metadata: dict[str, Any] | None = None,
    *,
    document_id: str | None = None,
    timestamp: datetime | date | str | None = None,
):
    """Retain learned experience in this vendor's Hindsight bank."""
    base_url, api_key = _settings()
    with Hindsight(base_url=base_url, api_key=api_key) as client:
        retain_options: dict[str, Any] = {
            "bank_id": _bank_id(vendor_id),
            "content": text,
            "context": "accounts payable vendor experience",
            "metadata": {"vendor_id": vendor_id, **_string_metadata(metadata)},
        }
        normalized_ts = _iso_timestamp(timestamp)
        if normalized_ts is not None:
            retain_options["timestamp"] = normalized_ts
        if document_id is not None:
            retain_options["document_id"] = document_id
            retain_options["update_mode"] = "replace"
        return client.retain(**retain_options)


def recall(vendor_id: str, query: str, limit: int = 5):
    """Return up to `limit` relevant memories from this vendor's bank.

    Hindsight exposes a token budget rather than a result-count parameter;
    this adapter applies the requested count limit to the ranked results.
    """
    if limit < 0:
        raise ValueError("limit must be zero or greater")
    if limit == 0:
        return []
    base_url, api_key = _settings()
    with Hindsight(base_url=base_url, api_key=api_key) as client:
        response = client.recall(
            bank_id=_bank_id(vendor_id),
            query=query,
            max_tokens=4096,
        )
    return response.results[:limit]


def reflect(vendor_id: str, query: str, budget: str = "low") -> dict[str, Any]:
    """Synthesize vendor-level learned policies and observations via Hindsight reflect."""
    base_url, api_key = _settings()
    with Hindsight(base_url=base_url, api_key=api_key) as client:
        response = client.reflect(
            bank_id=_bank_id(vendor_id),
            query=query,
            budget=budget,
            include_facts=True,
        )
    facts = []
    based_on = getattr(response, "based_on", None)
    if based_on:
        # based_on may be a dict or list depending on SDK response shape
        raw_items = based_on.values() if isinstance(based_on, dict) else [based_on]
        for group in raw_items:
            if isinstance(group, list):
                for fact in group:
                    text = getattr(fact, "text", None)
                    if text:
                        facts.append({
                            "id": getattr(fact, "id", None),
                            "text": text,
                            "type": getattr(fact, "type", None),
                        })
    return {
        "text": getattr(response, "text", "") or "",
        "facts": facts[:5],
    }


def remember_outcome(
    vendor_id: str,
    invoice_id: str,
    decision: str,
    clerk_action: str,
    note: str,
    *,
    document_id: str | None = None,
    timestamp: datetime | date | str | None = None,
):
    """Store the clerk's decision outcome as learned experience, not a fact."""
    content = (
        f"For invoice {invoice_id} from vendor {vendor_id}, the agent recommended "
        f"{decision}. The AP clerk took action: {clerk_action}. Clerk note: {note}"
    )
    return remember(
        vendor_id,
        content,
        metadata={
            "kind": "clerk_outcome",
            "invoice_id": invoice_id,
            "decision": decision,
            "clerk_action": clerk_action,
        },
        document_id=document_id,
        timestamp=timestamp,
    )
