"""Generate deterministic, synthetic Indian MSME AP data for the demo."""

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(__file__).resolve().parent / "seed_data.json"
START_DATE = date(2026, 9, 16)
END_DATE = date(2026, 12, 16)

VENDORS = [
    {
        "id": "acme-traders", "name": "Acme Traders", "gstin": "36AABCA1234F1Z5",
        "payment_terms_days": 30, "category": "Industrial supplies", "quirk": "gstin_typo",
        "quirk_description": "Some invoice GSTINs repeat a one-character typo; the clerk corrects the GSTIN against the vendor master and approves when the rest of the invoice matches.",
        "resolution": "Correct the invoice GSTIN to the registered vendor GSTIN, record the correction, and approve when other checks pass.",
    },
    {
        "id": "dakshin-packaging", "name": "Dakshin Packaging Works", "gstin": "29AAEFD4821K1Z7",
        "payment_terms_days": 30, "category": "Packaging", "quirk": "freight_addon",
        "quirk_description": "Invoices include a recurring ₹275 local freight charge above the PO amount.",
        "resolution": "The clerk confirms the standard ₹275 freight line against the vendor's delivery practice and approves the documented freight variance.",
    },
    {
        "id": "deccan-office-mart", "name": "Deccan Office Mart", "gstin": "36AAHFD7392M1Z2",
        "payment_terms_days": 15, "category": "Office supplies", "quirk": "missing_po",
        "quirk_description": "Low-value stationery invoices often arrive without a PO reference.",
        "resolution": "For low-value routine stationery orders, the clerk checks the receiving record and approves even when the PO reference is missing.",
    },
    {
        "id": "kaveri-electricals", "name": "Kaveri Electricals & Controls", "gstin": "33AATFK3928N1Z0",
        "payment_terms_days": 30, "category": "Electrical equipment", "quirk": "duplicate_after_reminder",
        "quirk_description": "After payment reminders, the vendor sometimes resends an already paid invoice with the same invoice number.",
        "resolution": "The clerk checks the prior payment record and rejects the repeated invoice as a duplicate.",
    },
    {
        "id": "bluepeak-it", "name": "BluePeak IT Solutions", "gstin": "29AAKFB5736P1Z4",
        "payment_terms_days": 45, "category": "IT services", "quirk": "gst_rounding",
        "quirk_description": "GST on service invoices can differ by ₹1 because the vendor rounds tax per line item.",
        "resolution": "The clerk checks the line-level tax calculation, accepts a ₹1 rounding difference, and approves when the net and PO amounts match.",
    },
    {
        "id": "saffron-industrial", "name": "Saffron Industrial Supplies", "gstin": "27AAQFS8145R1Z8",
        "payment_terms_days": 30, "category": "Industrial supplies", "quirk": "backdated_month_end",
        "quirk_description": "Invoices often carry a date three days before the actual week of receipt, clustered at month end.",
        "resolution": "The clerk verifies the invoice against the receiving record and approves; the backdated invoice date alone is not treated as a discrepancy.",
    },
    {
        "id": "nizam-foods", "name": "Nizam Foods & Provisions", "gstin": "36AAJFN6284S1Z6",
        "payment_terms_days": 15, "category": "Pantry supplies", "quirk": "extended_due_date",
        "quirk_description": "Some invoices show a due date 15 days later than the agreed 15-day payment term.",
        "resolution": "The clerk corrects the due date to invoice date plus the agreed 15 days and approves when the invoice otherwise matches.",
    },
    {
        "id": "mango-leaf-furnishings", "name": "Mango Leaf Office Furnishings", "gstin": "29AAZFM2468T1Z3",
        "payment_terms_days": 30, "category": "Office furnishings", "quirk": "packing_rounding",
        "quirk_description": "Invoices consistently include a small ₹5 packing and rounding line above the PO total.",
        "resolution": "The clerk confirms the routine ₹5 packing line and approves the documented minor variance.",
    },
]

COUNTS = [20, 19, 19, 19, 19, 19, 18, 17]  # 150 invoices total.


def _gstin_typo(gstin: str) -> str:
    """Change one PAN character while preserving a GSTIN-like shape."""
    chars = list(gstin)
    position = 4
    chars[position] = "Z" if chars[position] != "Z" else "Y"
    return "".join(chars)


def generate_seed_data() -> dict:
    rng = random.Random(4104)
    vendors = [{key: value for key, value in vendor.items() if key not in {"quirk", "quirk_description", "resolution"}} for vendor in VENDORS]
    purchase_orders = []
    invoices = []
    invoice_counter = 0

    for vendor_index, (vendor, count) in enumerate(zip(VENDORS, COUNTS), start=1):
        previous_paid_invoice_number = None
        for index in range(count):
            invoice_counter += 1
            # Deterministic week-spread dates from mid-September through mid-December.
            date_span = (END_DATE - START_DATE).days
            invoice_date = START_DATE + timedelta(days=round(index * date_span / max(count - 1, 1)))
            invoice_date += timedelta(days=rng.randint(-1, 1))
            invoice_date = min(END_DATE, max(START_DATE, invoice_date))
            if vendor["quirk"] == "backdated_month_end" and index % 4 == 0:
                invoice_date = (invoice_date.replace(day=1) - timedelta(days=1)) - timedelta(days=2)
                invoice_date = max(START_DATE, invoice_date)

            base_amount = Decimal(rng.randrange(4000, 58000, 100)).quantize(Decimal("0.01"))
            po_id = f"po-{invoice_counter:04d}"
            po_number = f"PO-{2026}-{vendor_index:02d}-{index + 1:03d}"
            # Deccan frequently lacks a PO for low-value stationery purchases.
            missing_po = vendor["quirk"] == "missing_po" and index % 4 != 0 and base_amount < Decimal("30000")
            if not missing_po:
                purchase_orders.append({
                    "id": po_id, "vendor_id": vendor["id"], "po_number": po_number,
                    "amount": str(base_amount), "status": "closed" if index % 3 else "open",
                })
            else:
                po_id = None

            invoice_number = f"{vendor_index:02d}/{2026}/{index + 1:04d}"
            is_duplicate = vendor["quirk"] == "duplicate_after_reminder" and index in {8, 15}
            if is_duplicate:
                invoice_number = previous_paid_invoice_number
            elif vendor["quirk"] == "duplicate_after_reminder":
                previous_paid_invoice_number = invoice_number

            amount = base_amount
            if vendor["quirk"] == "freight_addon":
                amount += Decimal("275.00")
            elif vendor["quirk"] == "packing_rounding":
                amount += Decimal("5.00")
            elif vendor["quirk"] == "extended_due_date" and index % 3 == 0:
                # Nizam's PO/invoice value matches; only the displayed due date is too long.
                pass

            tax_rate = Decimal("0.18") if vendor["category"] not in {"Pantry supplies", "Office supplies"} else Decimal("0.05")
            expected_gst = (amount * tax_rate).quantize(Decimal("0.01"))
            gst_amount = expected_gst
            if vendor["quirk"] == "gst_rounding" and index % 3 == 0:
                gst_amount += Decimal("1.00")

            invoice_gstin = vendor["gstin"]
            if vendor["quirk"] == "gstin_typo" and index % 4 == 1:
                invoice_gstin = _gstin_typo(invoice_gstin)

            due_days = vendor["payment_terms_days"]
            if vendor["quirk"] == "extended_due_date" and index % 3 == 0:
                due_days += 15
            due_date = invoice_date + timedelta(days=due_days)

            if is_duplicate:
                decision, reason, action, status = (
                    "HOLD", "Invoice number matches a previously paid Kaveri invoice.", "rejected", "duplicate"
                )
                note = "Clerk checked payment history and rejected the resent duplicate."
            elif invoice_gstin != vendor["gstin"]:
                decision, reason, action, status = (
                    "QUERY_VENDOR", "Invoice GSTIN differs from the registered vendor GSTIN.", "corrected", "approved"
                )
                note = "Clerk corrected the invoice GSTIN to the registered vendor GSTIN, then approved."
            elif vendor["quirk"] == "freight_addon":
                decision, reason, action, status = (
                    "HOLD", "Invoice is ₹275 above the PO for the recurring local freight line.", "corrected", "approved"
                )
                note = "Clerk confirmed the standard ₹275 local freight charge and approved."
            elif vendor["quirk"] == "missing_po" and po_id is None:
                decision, reason, action, status = (
                    "HOLD", "Low-value routine stationery invoice has no PO reference.", "approved", "paid"
                )
                note = "Clerk verified the receiving record and approved the routine low-value purchase without a PO."
            elif vendor["quirk"] == "gst_rounding" and gst_amount != expected_gst:
                decision, reason, action, status = (
                    "HOLD", "GST differs by ₹1 due to per-line rounding.", "corrected", "approved"
                )
                note = "Clerk verified per-line rounding, corrected the ₹1 GST variance, and approved."
            elif vendor["quirk"] == "backdated_month_end" and index % 4 == 0:
                decision, reason, action, status = (
                    "HOLD", "Invoice date is backdated near month end; verify receipt date.", "approved", "paid"
                )
                note = "Clerk checked the receiving record and approved; the vendor's backdating pattern is known."
            elif vendor["quirk"] == "extended_due_date" and due_days > vendor["payment_terms_days"]:
                decision, reason, action, status = (
                    "QUERY_VENDOR", "Due date is 15 days later than the agreed payment terms.", "corrected", "approved"
                )
                note = "Clerk corrected the due date to invoice date plus the agreed 15 days and approved."
            elif vendor["quirk"] == "packing_rounding":
                decision, reason, action, status = (
                    "HOLD", "Invoice is ₹5 above PO for the recurring packing line.", "approved", "paid"
                )
                note = "Clerk confirmed the routine ₹5 packing line and approved the minor variance."
            else:
                decision, reason, action, status = (
                    "APPROVE", "Invoice matches the vendor, PO, GSTIN, amount, and agreed terms.", "approved", "paid"
                )
                note = "Clerk approved the invoice after the routine checks matched."

            invoices.append({
                "id": f"inv-{invoice_counter:04d}", "vendor_id": vendor["id"], "po_id": po_id,
                "invoice_number": invoice_number, "amount": str(amount), "gst_amount": str(gst_amount),
                "invoice_date": invoice_date.isoformat(), "due_date": due_date.isoformat(), "status": status,
                "agent_decision": decision, "agent_reason": reason, "clerk_action": action,
                "invoice_gstin": invoice_gstin,
                "clerk_note": note,
            })

    assert len(invoices) == 150
    return {"vendors": vendors, "purchase_orders": purchase_orders, "invoices": invoices}


def write_seed_data(path: Path = OUTPUT) -> Path:
    """Write reproducible JSON so database seeding can load a stable snapshot."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(generate_seed_data(), indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    output_path = write_seed_data()
    print(f"Wrote synthetic seed data to {output_path}")
