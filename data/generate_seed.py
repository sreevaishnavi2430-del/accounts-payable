"""Generate deterministic, synthetic Indian MSME AP data for the demo."""

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(__file__).resolve().parent / "seed_data.json"
START_DATE = date(2026, 9, 16)
END_DATE = date(2026, 12, 14)
CLOSE_DATE = date(2026, 12, 16)

# Fictional GSTINs using realistic state codes and PAN entity markers (C/F/P).
VENDORS = [
    {
        "id": "acme-traders", "name": "Acme Traders", "gstin": "36AABCA4829F1Z8",
        "payment_terms_days": 30, "category": "Industrial supplies", "quirk": "gstin_typo",
        "quirk_description": "Some invoice GSTINs repeat a one-character typo; the clerk corrects the GSTIN against the vendor master and approves when the rest of the invoice matches.",
        "resolution": "Correct the invoice GSTIN to the registered vendor GSTIN, record the correction, and approve when other checks pass.",
    },
    {
        "id": "dakshin-packaging", "name": "Dakshin Packaging Works", "gstin": "29AAEFD6314K1Z2",
        "payment_terms_days": 30, "category": "Packaging", "quirk": "freight_addon",
        "quirk_description": "Invoices include a recurring ₹275 local freight charge above the PO amount (standard freight allowance up to ₹300; larger unapproved amounts must be held).",
        "resolution": "The clerk confirms the standard ₹275 local freight charge and approves the ₹275 variance, while holding higher unapproved variances.",
    },
    {
        "id": "deccan-office-mart", "name": "Deccan Office Mart", "gstin": "36AAHFD7392M1Z4",
        "payment_terms_days": 15, "category": "Office supplies", "quirk": "missing_po",
        "quirk_description": "Routine low-value stationery invoices under ₹10,000 often arrive without a PO reference.",
        "resolution": "For routine stationery orders at or below ₹10,000, the clerk checks the receiving record and approves without a PO; higher-value orders without a PO are held.",
    },
    {
        "id": "kaveri-electricals", "name": "Kaveri Electricals & Controls", "gstin": "33AATFK3928N1Z6",
        "payment_terms_days": 30, "category": "Electrical equipment", "quirk": "duplicate_after_reminder",
        "quirk_description": "After payment reminders, the vendor sometimes resends an already paid invoice with the same invoice number.",
        "resolution": "The clerk checks the prior payment record and always rejects the repeated invoice as a duplicate.",
    },
    {
        "id": "bluepeak-it", "name": "BluePeak IT Solutions", "gstin": "29AAKFC5736P1Z1",
        "payment_terms_days": 45, "category": "IT services", "quirk": "gst_rounding",
        "quirk_description": "GST on service invoices can differ by ₹1 because the vendor rounds tax per line item.",
        "resolution": "The clerk checks the line-level tax calculation, accepts a ₹1 GST rounding difference, and approves when the net and PO amounts match.",
    },
    {
        "id": "saffron-industrial", "name": "Saffron Industrial Supplies", "gstin": "27AAQFS8145R1Z3",
        "payment_terms_days": 30, "category": "Industrial supplies", "quirk": "backdated_month_end",
        "quirk_description": "Invoices often carry a date 5 days before the actual receipt date, clustered near month end.",
        "resolution": "The clerk verifies the invoice against the receiving record and approves; the month-end receipt lag alone is not treated as a discrepancy.",
    },
    {
        "id": "nizam-foods", "name": "Nizam Foods & Provisions", "gstin": "36AAJFN6284S1Z9",
        "payment_terms_days": 15, "category": "Pantry supplies", "quirk": "extended_due_date",
        "quirk_description": "Some invoices show a due date 15 days later than the agreed 15-day payment term.",
        "resolution": "The clerk corrects the due date to invoice date plus the agreed 15 days and approves when the invoice otherwise matches.",
    },
    {
        "id": "mango-leaf-furnishings", "name": "Mango Leaf Office Furnishings", "gstin": "29AAZFM7419T1Z7",
        "payment_terms_days": 30, "category": "Office furnishings", "quirk": "packing_rounding",
        "quirk_description": "Invoices consistently include a small ₹5 packing and rounding line above the PO total.",
        "resolution": "The clerk confirms the routine ₹5 packing line and approves the minor variance.",
    },
]

COUNTS = [20, 19, 19, 19, 19, 19, 18, 17]  # 150 settled historical invoices.


def _gstin_typo(gstin: str) -> str:
    """Change one PAN character while preserving a GSTIN-like shape."""
    chars = list(gstin)
    chars[4] = "Z" if chars[4] != "Z" else "Y"
    return "".join(chars)


def _tax_rate(vendor: dict) -> Decimal:
    return Decimal("0.18") if vendor["category"] not in {"Pantry supplies", "Office supplies"} else Decimal("0.05")


def generate_seed_data() -> dict:
    rng = random.Random(4104)
    vendors = [{key: value for key, value in vendor.items() if key not in {"quirk", "quirk_description", "resolution"}} for vendor in VENDORS]
    purchase_orders = []
    invoices = []
    invoice_counter = 0
    latest_paid_by_vendor: dict[str, str] = {}

    for vendor_index, (vendor, count) in enumerate(zip(VENDORS, COUNTS), start=1):
        previous_paid_invoice_number = None
        quirk_seen = 0
        for index in range(count):
            invoice_counter += 1
            date_span = (END_DATE - START_DATE).days
            invoice_date = START_DATE + timedelta(days=round(index * date_span / max(count - 1, 1)))
            invoice_date += timedelta(days=rng.randint(-1, 1))
            invoice_date = min(END_DATE, max(START_DATE, invoice_date))

            is_backdated = vendor["quirk"] == "backdated_month_end" and index % 4 == 0
            if is_backdated:
                invoice_date = (invoice_date.replace(day=1) - timedelta(days=1)) - timedelta(days=2)
                invoice_date = max(START_DATE, invoice_date)
                received_date = invoice_date + timedelta(days=5)
            else:
                received_date = invoice_date + timedelta(days=rng.randint(0, 2))

            odd_rupees = Decimal(rng.choice([0, 20, 45, 75, 130, 260, 410]))
            base_amount = (Decimal(rng.randrange(4000, 58000, 100)) + odd_rupees).quantize(Decimal("0.01"))
            if vendor["quirk"] == "missing_po" and index % 4 != 0:
                # Keep routine PO-less stationery orders under ₹10,000.
                base_amount = (Decimal(rng.randrange(1200, 8800, 100)) + odd_rupees).quantize(Decimal("0.01"))

            po_id = f"po-{invoice_counter:04d}"
            po_number = f"PO-{2026}-{vendor_index:02d}-{index + 1:03d}"
            missing_po = vendor["quirk"] == "missing_po" and index % 4 != 0 and base_amount <= Decimal("10000")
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
                latest_paid_by_vendor[vendor["id"]] = invoice_number

            amount = base_amount
            if vendor["quirk"] == "freight_addon":
                amount += Decimal("275.00")
            elif vendor["quirk"] == "packing_rounding":
                amount += Decimal("5.00")

            expected_gst = (amount * _tax_rate(vendor)).quantize(Decimal("0.01"))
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

            # Simulate realistic learning across interactions: early quirks need clerk correction,
            # while later occurrences are recognized from Hindsight experience.
            quirk_triggered = (
                is_duplicate
                or invoice_gstin != vendor["gstin"]
                or vendor["quirk"] in {"freight_addon", "packing_rounding"}
                or (vendor["quirk"] == "missing_po" and po_id is None)
                or (vendor["quirk"] == "gst_rounding" and gst_amount != expected_gst)
                or is_backdated
                or (vendor["quirk"] == "extended_due_date" and due_days > vendor["payment_terms_days"])
            )
            if quirk_triggered:
                quirk_seen += 1
            learned = quirk_seen >= 3

            if is_duplicate:
                decision, reason, action, status = (
                    "HOLD", "Invoice number matches a previously paid Kaveri invoice.", "rejected", "duplicate"
                )
                note = "Clerk checked payment history and rejected the resent duplicate."
            elif invoice_gstin != vendor["gstin"]:
                decision = "APPROVE" if learned else "QUERY_VENDOR"
                reason = (
                    "Recurring one-character GSTIN typo matches prior clerk correction practice."
                    if learned else "Invoice GSTIN differs from the registered vendor GSTIN."
                )
                action, status = ("approved" if learned else "corrected"), "approved"
                note = "Clerk corrected the invoice GSTIN to the registered vendor GSTIN, then approved."
            elif vendor["quirk"] == "freight_addon":
                decision = "APPROVE" if learned else "HOLD"
                reason = (
                    "Standard ₹275 local freight variance matches prior clerk approvals for Dakshin Packaging."
                    if learned else "Invoice is ₹275 above the PO for the recurring local freight line."
                )
                action, status = ("approved" if learned else "corrected"), "approved"
                note = "Clerk confirmed the standard ₹275 local freight charge and approved."
            elif vendor["quirk"] == "missing_po" and po_id is None:
                decision = "APPROVE" if learned else "HOLD"
                reason = (
                    "Routine low-value stationery order without PO matches prior approved Deccan Office Mart practice."
                    if learned else "Low-value routine stationery invoice has no PO reference."
                )
                action, status = "approved", "paid"
                note = "Clerk verified the receiving record and approved the routine low-value purchase under ₹10,000 without a PO."
            elif vendor["quirk"] == "gst_rounding" and gst_amount != expected_gst:
                decision = "APPROVE" if learned else "HOLD"
                reason = (
                    "₹1 per-line GST rounding difference matches prior clerk-approved BluePeak billing practice."
                    if learned else "GST differs by ₹1 due to per-line rounding."
                )
                action, status = ("approved" if learned else "corrected"), "approved"
                note = "Clerk verified per-line rounding, accepted the ₹1 GST variance, and approved."
            elif is_backdated:
                decision = "APPROVE" if learned else "HOLD"
                reason = (
                    "5-day month-end receipt lag matches prior approved Saffron Industrial delivery pattern."
                    if learned else "Invoice date is 5 days before receipt date near month end."
                )
                action, status = "approved", "paid"
                note = "Clerk checked the receiving record and approved; the vendor's month-end lag pattern is known."
            elif vendor["quirk"] == "extended_due_date" and due_days > vendor["payment_terms_days"]:
                decision = "APPROVE" if learned else "QUERY_VENDOR"
                reason = (
                    "15-day due-date display discrepancy matches prior Nizam Foods clerk correction practice."
                    if learned else "Due date is 15 days later than the agreed payment terms."
                )
                action, status = ("approved" if learned else "corrected"), "approved"
                note = "Clerk corrected the due date to invoice date plus the agreed 15 days and approved."
            elif vendor["quirk"] == "packing_rounding":
                decision = "APPROVE" if learned else "HOLD"
                reason = (
                    "Routine ₹5 packing variance matches prior clerk approvals for Mango Leaf."
                    if learned else "Invoice is ₹5 above PO for the recurring packing line."
                )
                action, status = "approved", "paid"
                note = "Clerk confirmed the routine ₹5 packing line and approved the minor variance."
            else:
                decision, reason, action, status = (
                    "APPROVE", "Invoice matches the vendor, PO, GSTIN, amount, and agreed terms.", "approved", "paid"
                )
                note = "Clerk approved the invoice after the routine checks matched."

            invoices.append({
                "id": f"inv-{invoice_counter:04d}", "vendor_id": vendor["id"], "po_id": po_id,
                "invoice_number": invoice_number, "amount": str(amount), "gst_amount": str(gst_amount),
                "invoice_date": invoice_date.isoformat(), "received_date": received_date.isoformat(),
                "due_date": due_date.isoformat(), "status": status,
                "agent_decision": decision, "agent_reason": reason, "clerk_action": action,
                "invoice_gstin": invoice_gstin,
                "clerk_note": note,
            })

    # Pending month-end close queue (December 2026) for live clerk review & Memory ON/OFF demos.
    pending_specs = [
        ("dakshin-packaging", Decimal("28100.00"), Decimal("275.00"), True, False, False, False, 0, "Standard ₹275 local freight variance (Memory ON should APPROVE)"),
        ("dakshin-packaging", Decimal("19400.00"), Decimal("1200.00"), True, False, False, False, 0, "Boundary test: unexpected ₹1,200 freight variance (Memory ON must still HOLD)"),
        ("deccan-office-mart", Decimal("2450.00"), Decimal("0.00"), False, False, False, False, 0, "Low-value ₹2,450 stationery without PO (Memory ON should APPROVE)"),
        ("deccan-office-mart", Decimal("24500.00"), Decimal("0.00"), False, False, False, False, 0, "Boundary test: high-value ₹24,500 order without PO (must still HOLD)"),
        ("acme-traders", Decimal("16750.00"), Decimal("0.00"), True, True, False, False, 0, "1-char GSTIN typo matching prior pattern"),
        ("bluepeak-it", Decimal("42300.00"), Decimal("0.00"), True, False, True, False, 0, "₹1 per-line GST rounding variance"),
        ("saffron-industrial", Decimal("31850.00"), Decimal("0.00"), True, False, False, False, 5, "Month-end invoice dated 5 days before receipt"),
        ("nizam-foods", Decimal("11200.00"), Decimal("0.00"), True, False, False, True, 0, "Due date 15 days beyond agreed 15-day terms"),
        ("kaveri-electricals", Decimal("22400.00"), Decimal("0.00"), True, False, False, False, 0, "Duplicate resend of already paid invoice"),
        ("mango-leaf-furnishings", Decimal("14600.00"), Decimal("5.00"), True, False, False, False, 0, "Routine ₹5 packing variance above PO"),
        ("acme-traders", Decimal("19240.00"), Decimal("0.00"), True, False, False, False, 0, "Clean invoice matching all checks"),
        ("dakshin-packaging", Decimal("15820.00"), Decimal("275.00"), True, False, False, False, 0, "Second pending ₹275 freight invoice"),
        ("bluepeak-it", Decimal("29500.00"), Decimal("0.00"), True, False, False, False, 0, "Clean IT services invoice"),
        ("deccan-office-mart", Decimal("4890.00"), Decimal("0.00"), False, False, False, False, 0, "Second low-value stationery order without PO"),
        ("saffron-industrial", Decimal("26100.00"), Decimal("0.00"), True, False, False, False, 0, "Clean industrial supply invoice"),
        ("nizam-foods", Decimal("8450.00"), Decimal("0.00"), True, False, False, False, 0, "Clean pantry supply invoice"),
    ]

    vendors_by_id = {v["id"]: v for v in VENDORS}
    vendor_num = {v["id"]: idx for idx, v in enumerate(VENDORS, start=1)}

    for idx, (v_id, po_amt, addon, has_po, gstin_typo, gst_round, ext_due, lag_days, _label) in enumerate(pending_specs, start=1):
        invoice_counter += 1
        vendor = vendors_by_id[v_id]
        v_num = vendor_num[v_id]
        inv_date = CLOSE_DATE - timedelta(days=max(lag_days, 1))
        rec_date = inv_date + timedelta(days=lag_days if lag_days else 1)

        po_id = None
        if has_po:
            po_id = f"po-{invoice_counter:04d}"
            purchase_orders.append({
                "id": po_id,
                "vendor_id": v_id,
                "po_number": f"PO-2026-CLOSE-{idx:03d}",
                "amount": str(po_amt.quantize(Decimal("0.01"))),
                "status": "open",
            })

        inv_number = f"{v_num:02d}/2026/CLOSE-{idx:03d}"
        if v_id == "kaveri-electricals" and idx == 9:
            inv_number = latest_paid_by_vendor[v_id]

        amount = (po_amt + addon).quantize(Decimal("0.01"))
        gst_amount = (amount * _tax_rate(vendor)).quantize(Decimal("0.01"))
        if gst_round:
            gst_amount += Decimal("1.00")

        inv_gstin = _gstin_typo(vendor["gstin"]) if gstin_typo else vendor["gstin"]
        due_days = vendor["payment_terms_days"] + (15 if ext_due else 0)
        due_date = inv_date + timedelta(days=due_days)

        invoices.append({
            "id": f"inv-{invoice_counter:04d}",
            "vendor_id": v_id,
            "po_id": po_id,
            "invoice_number": inv_number,
            "amount": str(amount),
            "gst_amount": str(gst_amount),
            "invoice_date": inv_date.isoformat(),
            "received_date": rec_date.isoformat(),
            "due_date": due_date.isoformat(),
            "status": "pending",
            "agent_decision": "",
            "agent_reason": "",
            "clerk_action": "",
            "invoice_gstin": inv_gstin,
            "clerk_note": "",
        })

    assert len(invoices) == 166
    return {"vendors": vendors, "purchase_orders": purchase_orders, "invoices": invoices}


def write_seed_data(path: Path = OUTPUT) -> Path:
    """Write reproducible JSON so database seeding can load a stable snapshot."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(generate_seed_data(), indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    output_path = write_seed_data()
    print(f"Wrote synthetic seed data to {output_path}")
