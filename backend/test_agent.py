"""Compare the same seeded freight-variance invoice with Hindsight off and on."""

import json

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from backend.db import Invoice, SessionLocal
from backend.agent import process_invoice


def main() -> None:
    with SessionLocal() as session:
        invoice = session.scalar(
            select(Invoice)
            .where(
                Invoice.vendor_id == "dakshin-packaging",
                Invoice.amount > 0,
                Invoice.po_id.is_not(None),
            )
            .options(joinedload(Invoice.vendor), joinedload(Invoice.purchase_order))
            .order_by(Invoice.id)
            .limit(1)
        )
        if invoice is None:
            raise RuntimeError("Seed data is missing; run python data/generate_seed.py and python -m backend.seed first")

        result_without_memory = process_invoice(invoice, use_memory=False)
        result_with_memory = process_invoice(invoice, use_memory=True)

    # ASCII escaping keeps the side-by-side output safe in Windows cp1252 consoles.
    left = json.dumps(result_without_memory, indent=2, ensure_ascii=True).splitlines()
    right = json.dumps(result_with_memory, indent=2, ensure_ascii=True).splitlines()
    width = max(len(line) for line in left) + 4
    print("MEMORY OFF".ljust(width) + "MEMORY ON")
    print("-" * width + " " + "-" * width)
    for index in range(max(len(left), len(right))):
        left_line = left[index] if index < len(left) else ""
        right_line = right[index] if index < len(right) else ""
        print(left_line.ljust(width) + right_line)


if __name__ == "__main__":
    main()
