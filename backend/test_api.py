"""Automated tests for deterministic rules, fallback memory handling, and FastAPI routes."""

from types import SimpleNamespace
from unittest.mock import patch

from backend.db import Invoice, SessionLocal
from backend.main import (
    FeedbackRequest,
    health,
    learning_curve,
    list_invoices,
    list_vendors,
    process_one_invoice,
    submit_feedback,
)
from backend.rules import check_invoice


def test_health_and_queues():
    assert health()["status"] == "ok"
    with SessionLocal() as session:
        invoices = list_invoices(status=None, session=session)
        assert len(invoices) == 166
        assert invoices[0]["status"] == "pending"

        vendors = list_vendors(session=session)
        assert len(vendors) == 8

        curve = learning_curve(session=session)
        assert curve["interactions"] == 150
        assert curve["agreement_rate"] > 0.85


def test_all_quirk_rules_trigger():
    with SessionLocal() as session:
        # Pending Dakshin +₹275 freight
        inv_151 = session.get(Invoice, "inv-0151")
        assert [f["code"] for f in check_invoice(inv_151, session)] == ["amount_mismatch"]

        # Pending Deccan missing PO
        inv_153 = session.get(Invoice, "inv-0153")
        assert [f["code"] for f in check_invoice(inv_153, session)] == ["po_missing"]

        # Pending Acme GSTIN typo
        inv_155 = session.get(Invoice, "inv-0155")
        assert [f["code"] for f in check_invoice(inv_155, session)] == ["gstin_mismatch"]

        # Pending BluePeak ₹1 GST rounding
        inv_156 = session.get(Invoice, "inv-0156")
        assert [f["code"] for f in check_invoice(inv_156, session)] == ["gst_rounding_mismatch"]

        # Pending Saffron 5-day month-end date lag
        inv_157 = session.get(Invoice, "inv-0157")
        assert [f["code"] for f in check_invoice(inv_157, session)] == ["date_gap_backdated"]

        # Pending Nizam 15-day extended due date
        inv_158 = session.get(Invoice, "inv-0158")
        assert [f["code"] for f in check_invoice(inv_158, session)] == ["payment_terms_mismatch"]

        # Pending Kaveri duplicate resend
        inv_159 = session.get(Invoice, "inv-0159")
        assert [f["code"] for f in check_invoice(inv_159, session)] == ["duplicate_invoice"]

        # Original paid Kaveri invoice must NOT be flagged as a duplicate
        orig_kaveri = session.get(Invoice, "inv-0076")
        assert "duplicate_invoice" not in [f["code"] for f in check_invoice(orig_kaveri, session)]


def test_process_and_feedback_routes_with_mocked_memory():
    recalled_item = SimpleNamespace(
        text="Clerk confirmed the standard Rs 275 local freight charge and approved.",
        type="experience",
        occurred_start="2026-12-01T17:00:00Z",
    )
    with (
        patch("backend.agent.recall", return_value=[recalled_item]),
        patch("backend.agent.call_llm", side_effect=RuntimeError("offline test")),
        patch("backend.main.remember_outcome", return_value={"success": True}),
        SessionLocal() as session,
    ):
        off_res = process_one_invoice("inv-0151", use_memory=False, session=session)
        assert off_res["decision"] == "HOLD"
        assert off_res["rule_flags"][0]["code"] == "amount_mismatch"
        assert off_res["recalled_memories"] == []

        on_res = process_one_invoice("inv-0151", use_memory=True, session=session)
        assert on_res["decision"] == "APPROVE"
        assert on_res["memories_used"] == ["M1"]
        assert len(on_res["recalled_memories"]) == 1

        # Boundary test: ₹1,200 variance must STILL hold even with memory ON
        boundary_res = process_one_invoice("inv-0152", use_memory=True, session=session)
        assert boundary_res["decision"] == "HOLD"

        # Verify historical settled invoice decision is NOT overwritten when comparing Memory OFF
        hist = session.get(Invoice, "inv-0021")
        original_decision = hist.agent_decision
        process_one_invoice("inv-0021", use_memory=False, session=session)
        session.refresh(hist)
        assert hist.agent_decision == original_decision

        # Verify feedback endpoint normalizes clerk decision cleanly
        fb_res = submit_feedback(
            "inv-0151",
            FeedbackRequest(action="approve", note="Confirmed standard freight."),
            session=session,
        )
        assert fb_res["clerk_decision"] == "APPROVE"
        assert fb_res["memory_saved"] is True


if __name__ == "__main__":
    test_health_and_queues()
    test_all_quirk_rules_trigger()
    test_process_and_feedback_routes_with_mocked_memory()
    print("All automated API and rule tests passed!")
