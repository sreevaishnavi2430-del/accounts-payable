"""Load deterministic synthetic AP facts into SQLite and experience into Hindsight."""

import argparse
import json
from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from backend.db import Invoice, PurchaseOrder, SessionLocal, Vendor, create_schema
from backend.memory import remember
from data.generate_seed import OUTPUT, VENDORS, write_seed_data


def load_seed_data(path: Path = OUTPUT) -> dict:
    """Load the generated JSON, creating it first when needed."""
    if not path.exists():
        write_seed_data(path)
    return json.loads(path.read_text(encoding="utf-8"))


def seed_database(session: Session, seed_data: dict) -> None:
    """Merge by stable IDs so reruns restore baseline rows cleanly."""
    for row in seed_data["vendors"]:
        session.merge(Vendor(**row))
    session.flush()

    for row in seed_data["purchase_orders"]:
        session.merge(PurchaseOrder(
            id=row["id"], vendor_id=row["vendor_id"], po_number=row["po_number"],
            amount=Decimal(row["amount"]), status=row["status"],
        ))
    session.flush()

    for row in seed_data["invoices"]:
        is_pending = row["status"] == "pending"
        clerk_decision = None
        feedback_at = None
        if not is_pending:
            clerk_decision = (
                "APPROVE" if row["clerk_action"] == "approved" or row["status"] in {"approved", "paid"}
                else "HOLD" if row["clerk_action"] == "rejected" or row["status"] in {"rejected", "duplicate"}
                else None
            )
            feedback_at = datetime.combine(date.fromisoformat(row["invoice_date"]), time(17, 0), tzinfo=timezone.utc)

        session.merge(Invoice(
            id=row["id"], vendor_id=row["vendor_id"], po_id=row["po_id"],
            invoice_number=row["invoice_number"], amount=Decimal(row["amount"]),
            gst_amount=Decimal(row["gst_amount"]), invoice_date=date.fromisoformat(row["invoice_date"]),
            received_date=date.fromisoformat(row["received_date"]) if row.get("received_date") else None,
            due_date=date.fromisoformat(row["due_date"]), status=row["status"],
            agent_decision=row["agent_decision"], agent_reason=row["agent_reason"],
            clerk_action=row["clerk_action"], invoice_gstin=row.get("invoice_gstin"),
            clerk_decision=clerk_decision,
            feedback_at=feedback_at,
        ))


def _experience_documents(seed_data: dict) -> dict[str, tuple[str, str, int]]:
    """Group each vendor's settled history into one replaceable memory document."""
    vendors_by_id = {vendor["id"]: vendor for vendor in VENDORS}
    invoices_by_vendor: dict[str, list[dict]] = defaultdict(list)
    for invoice in seed_data["invoices"]:
        if invoice["status"] != "pending":
            invoices_by_vendor[invoice["vendor_id"]].append(invoice)

    documents = {}
    for vendor_id, invoices in invoices_by_vendor.items():
        vendor = vendors_by_id[vendor_id]
        latest_date = max(inv["invoice_date"] for inv in invoices)
        lines = [
            f"Vendor pattern for {vendor['name']}: {vendor['quirk_description']}",
            f"Prior clerk resolution: {vendor['resolution']}",
            "Settled historical invoice outcomes:",
        ]
        for invoice in invoices:
            lines.append(
                f"Invoice {invoice['invoice_number']} on {invoice['invoice_date']}: "
                f"agent recommended {invoice['agent_decision']}. "
                f"Clerk action: {invoice['clerk_action']}. {invoice['clerk_note']}"
            )
        documents[vendor_id] = ("\n".join(lines), latest_date, len(invoices))
    return documents


def seed(include_hindsight: bool = True) -> tuple[int, int, int, int]:
    """Seed facts and optionally learned experience; return counts."""
    seed_data = load_seed_data()
    create_schema()
    with SessionLocal.begin() as session:
        seed_database(session, seed_data)

    documents = _experience_documents(seed_data)
    if include_hindsight:
        for vendor_id, (content, latest_date, count) in documents.items():
            remember(
                vendor_id,
                content,
                metadata={
                    "kind": "synthetic_clerk_history",
                    "source": "seed_data",
                    "experience_count": count,
                },
                document_id=f"ap-seed-v1-{vendor_id}",
                timestamp=latest_date,
            )

    return (
        len(seed_data["vendors"]),
        len(seed_data["purchase_orders"]),
        len(seed_data["invoices"]),
        len(documents) if include_hindsight else 0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed SQLite facts and Hindsight vendor experience.")
    parser.add_argument("--sqlite-only", action="store_true", help="Skip Hindsight Cloud calls and seed SQLite only.")
    args = parser.parse_args()

    vendor_count, po_count, invoice_count, memory_count = seed(include_hindsight=not args.sqlite_only)
    print("Seed complete")
    print(f"Vendors: {vendor_count}")
    print(f"Purchase orders: {po_count}")
    print(f"Invoices: {invoice_count}")
    print(f"Hindsight memory documents retained: {memory_count}")
