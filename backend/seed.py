"""Load deterministic synthetic AP facts into SQLite and experience into Hindsight."""

import json
from collections import defaultdict
from datetime import date, datetime, time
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
    """Merge by stable IDs so reruns update rows instead of adding duplicates."""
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
        session.merge(Invoice(
            id=row["id"], vendor_id=row["vendor_id"], po_id=row["po_id"],
            invoice_number=row["invoice_number"], amount=Decimal(row["amount"]),
            gst_amount=Decimal(row["gst_amount"]), invoice_date=date.fromisoformat(row["invoice_date"]),
            due_date=date.fromisoformat(row["due_date"]), status=row["status"],
            agent_decision=row["agent_decision"], agent_reason=row["agent_reason"],
            clerk_action=row["clerk_action"], invoice_gstin=row.get("invoice_gstin"),
            clerk_decision=("APPROVE" if row["clerk_action"] == "approved" or row["status"] in {"approved", "paid"}
                            else "HOLD" if row["clerk_action"] == "rejected" or row["status"] in {"rejected", "duplicate"}
                            else None),
            feedback_at=datetime.combine(date.fromisoformat(row["invoice_date"]), time(17, 0)),
        ))


def _experience_documents(seed_data: dict) -> dict[str, str]:
    """Group each vendor's seeded history into one replaceable memory document."""
    vendors_by_id = {vendor["id"]: vendor for vendor in VENDORS}
    invoices_by_vendor: dict[str, list[dict]] = defaultdict(list)
    for invoice in seed_data["invoices"]:
        invoices_by_vendor[invoice["vendor_id"]].append(invoice)

    documents = {}
    for vendor_id, invoices in invoices_by_vendor.items():
        vendor = vendors_by_id[vendor_id]
        lines = [
            f"Vendor pattern: {vendor['quirk_description']}",
            f"Prior clerk resolution: {vendor['resolution']}",
            "The following synthetic invoice outcomes are prior experience:",
        ]
        for invoice in invoices:
            lines.append(
                f"Invoice {invoice['invoice_number']} on {invoice['invoice_date']}: "
                f"agent recommended {invoice['agent_decision']} because {invoice['agent_reason']} "
                f"Clerk action: {invoice['clerk_action']}. {invoice['clerk_note']}"
            )
        documents[vendor_id] = "\n".join(lines)
    return documents


def seed() -> tuple[int, int, int, int]:
    """Seed facts and learned experience; return vendor, PO, invoice, memory counts."""
    seed_data = load_seed_data()
    create_schema()
    with SessionLocal.begin() as session:
        seed_database(session, seed_data)

    # Stable document IDs make each vendor's seed memory an idempotent replacement.
    documents = _experience_documents(seed_data)
    for vendor_id, content in documents.items():
        remember(
            vendor_id,
            content,
            metadata={
                "kind": "synthetic_clerk_history",
                "source": "seed_data",
                "experience_count": sum(1 for row in seed_data["invoices"] if row["vendor_id"] == vendor_id),
            },
            document_id=f"ap-seed-v1-{vendor_id}",
        )

    return (
        len(seed_data["vendors"]),
        len(seed_data["purchase_orders"]),
        len(seed_data["invoices"]),
        len(documents),
    )


if __name__ == "__main__":
    vendor_count, po_count, invoice_count, memory_count = seed()
    experience_count = invoice_count
    print("Seed complete")
    print(f"Vendors: {vendor_count}")
    print(f"Purchase orders: {po_count}")
    print(f"Invoices: {invoice_count}")
    print(f"Hindsight memory documents: {memory_count} (covering {experience_count} clerk-resolved invoice experiences)")
