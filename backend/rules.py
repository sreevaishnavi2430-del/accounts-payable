"""Deterministic AP invoice checks against SQLite facts."""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, object_session

from backend.db import Invoice, SessionLocal, Vendor

AMOUNT_TOLERANCE = Decimal("2.00")
GST_SLABS = (Decimal("0.05"), Decimal("0.12"), Decimal("0.18"), Decimal("0.28"))
GST_ROUNDING_MAX = Decimal("5.00")
MAX_RECEIPT_LAG_DAYS = 3
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def _value(record, name, default=None):
    if isinstance(record, dict):
        return record.get(name, default)
    return getattr(record, name, default)


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    return None


def _attached_session(invoice):
    """Return an ORM session when possible; plain dictionaries are also supported."""
    return None if isinstance(invoice, dict) else object_session(invoice)


def _find_duplicate(invoice, session: Session | None) -> bool:
    invoice_number = _value(invoice, "invoice_number")
    vendor_id = _value(invoice, "vendor_id")
    invoice_id = _value(invoice, "id")
    invoice_date = _as_date(_value(invoice, "invoice_date"))
    if not invoice_number or not vendor_id:
        return False

    query = select(Invoice.id).where(
        Invoice.vendor_id == vendor_id,
        Invoice.invoice_number == invoice_number,
    )
    if invoice_id is not None:
        query = query.where(Invoice.id != invoice_id)
    # Match only already-settled or earlier invoices so the original paid invoice is not flagged.
    if invoice_date is not None and invoice_id is not None:
        query = query.where(
            or_(
                Invoice.status.in_(("paid", "approved")),
                Invoice.invoice_date < invoice_date,
                and_(Invoice.invoice_date == invoice_date, Invoice.id < invoice_id),
            )
        )
    query = query.limit(1)
    active_session = session or _attached_session(invoice)
    if active_session is not None:
        return active_session.scalar(query) is not None
    with SessionLocal() as own_session:
        return own_session.scalar(query) is not None


def check_invoice(invoice, session: Session | None = None) -> list[dict]:
    """Return rule flags. Each flag has a code, severity, and explanation."""
    flags = []

    def flag(code: str, severity: str, message: str, **details) -> None:
        flags.append({"code": code, "severity": severity, "message": message, **details})

    vendor_id = _value(invoice, "vendor_id")
    vendor = _value(invoice, "vendor")
    po = _value(invoice, "purchase_order")
    active_session = session or _attached_session(invoice)

    if _find_duplicate(invoice, active_session):
        flag("duplicate_invoice", "high", "This vendor already has an invoice with the same invoice number.")

    po_id = _value(invoice, "po_id")
    if not po_id:
        flag("po_missing", "high", "No purchase order is linked to this invoice.")
    elif po is None:
        flag("po_not_found", "high", "The linked purchase order could not be loaded.")
    else:
        po_vendor_id = _value(po, "vendor_id")
        if po_vendor_id != vendor_id:
            flag("po_vendor_mismatch", "high", "The purchase order belongs to a different vendor.")
        invoice_amount = Decimal(str(_value(invoice, "amount", 0)))
        po_amount = Decimal(str(_value(po, "amount", 0)))
        variance = invoice_amount - po_amount
        if abs(variance) > AMOUNT_TOLERANCE:
            flag(
                "amount_mismatch", "medium", "Invoice amount differs from the linked PO beyond the ₹2 tolerance.",
                invoice_amount=str(invoice_amount), po_amount=str(po_amount), variance=str(variance),
            )

    registered_gstin = _value(vendor, "gstin")
    invoice_gstin = _value(invoice, "invoice_gstin")
    if not invoice_gstin:
        flag("gstin_missing", "high", "Invoice GSTIN is missing.")
    elif not GSTIN_PATTERN.fullmatch(str(invoice_gstin).upper()):
        flag("gstin_format_invalid", "high", "Invoice GSTIN does not match the expected 15-character format.")
    elif registered_gstin and str(invoice_gstin).upper() != str(registered_gstin).upper():
        flag("gstin_mismatch", "high", "Invoice GSTIN differs from the registered vendor GSTIN.")

    terms_days = _value(vendor, "payment_terms_days")
    if terms_days is None and vendor_id:
        if active_session is not None:
            vendor = active_session.get(Vendor, vendor_id)
        else:
            with SessionLocal() as own_session:
                vendor = own_session.get(Vendor, vendor_id)
        terms_days = _value(vendor, "payment_terms_days")
    invoice_date = _as_date(_value(invoice, "invoice_date"))
    due_date = _as_date(_value(invoice, "due_date"))
    received_date = _as_date(_value(invoice, "received_date"))
    if terms_days is not None and invoice_date and due_date:
        expected_due_date = invoice_date + timedelta(days=int(terms_days))
        if due_date != expected_due_date:
            flag(
                "payment_terms_mismatch", "medium",
                f"Due date is {due_date.isoformat()}, but the vendor's {terms_days}-day terms imply {expected_due_date.isoformat()}.",
                expected_due_date=expected_due_date.isoformat(), actual_due_date=due_date.isoformat(),
            )

    raw_amount = _value(invoice, "amount")
    raw_gst = _value(invoice, "gst_amount")
    if raw_amount is not None and raw_gst is not None:
        inv_amt = Decimal(str(raw_amount))
        gst_amt = Decimal(str(raw_gst))
        if inv_amt > Decimal("0"):
            nearest_diff = min(
                abs(gst_amt - (inv_amt * rate).quantize(Decimal("0.01")))
                for rate in GST_SLABS
            )
            if Decimal("0.00") < nearest_diff <= GST_ROUNDING_MAX:
                flag(
                    "gst_rounding_mismatch", "medium",
                    f"GST amount (₹{gst_amt}) differs from standard slab calculation by ₹{nearest_diff}.",
                    gst_amount=str(gst_amt), variance=str(nearest_diff),
                )
            elif nearest_diff > GST_ROUNDING_MAX:
                flag(
                    "gst_amount_mismatch", "high",
                    f"GST amount (₹{gst_amt}) does not match standard Indian GST slabs by ₹{nearest_diff}.",
                    gst_amount=str(gst_amt), variance=str(nearest_diff),
                )

    if invoice_date and received_date:
        gap_days = (received_date - invoice_date).days
        if gap_days > MAX_RECEIPT_LAG_DAYS:
            flag(
                "date_gap_backdated", "medium",
                f"Invoice date ({invoice_date.isoformat()}) is {gap_days} days before receipt date ({received_date.isoformat()}).",
                invoice_date=invoice_date.isoformat(), received_date=received_date.isoformat(), gap_days=gap_days,
            )
    return flags
