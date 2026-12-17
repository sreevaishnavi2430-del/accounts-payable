"""Reset the demo database (and optionally Hindsight seed memories) to a clean starting state."""

import argparse

from sqlalchemy import delete

from backend.db import Invoice, PurchaseOrder, SessionLocal, Vendor, create_schema
from backend.seed import seed
from data.generate_seed import write_seed_data


def reset_demo(*, include_hindsight: bool = False) -> tuple[int, int, int, int]:
    """Regenerate seed JSON, clear SQLite tables, and re-seed cleanly."""
    write_seed_data()
    create_schema()
    with SessionLocal.begin() as session:
        session.execute(delete(Invoice))
        session.execute(delete(PurchaseOrder))
        session.execute(delete(Vendor))
    return seed(include_hindsight=include_hindsight)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reset the demo database for a fresh run.")
    parser.add_argument(
        "--with-hindsight",
        action="store_true",
        help="Also re-retain the 8 baseline vendor documents in Hindsight Cloud.",
    )
    args = parser.parse_args()
    vendors, pos, invoices, memories = reset_demo(include_hindsight=args.with_hindsight)
    print(f"Demo reset complete: {vendors} vendors, {pos} POs, {invoices} invoices, {memories} Hindsight docs.")
