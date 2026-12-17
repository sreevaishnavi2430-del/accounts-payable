"""FastAPI endpoints for the AP clerk workflow."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import case, select, text
from sqlalchemy.orm import Session, joinedload

from backend.agent import process_invoice
from backend.db import Invoice, SessionLocal, Vendor, create_schema, engine
from backend.memory import recall, reflect, remember_outcome


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_schema()
    yield


app = FastAPI(title="AP Agent API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_session():
    with SessionLocal() as session:
        yield session


class FeedbackRequest(BaseModel):
    action: Literal["approve", "reject", "correct"]
    corrected_decision: Literal["APPROVE", "HOLD", "QUERY_VENDOR"] | None = None
    note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_corrected_decision(self):
        if self.action == "correct" and self.corrected_decision is None:
            raise ValueError("corrected_decision is required when action is 'correct'")
        return self


def _invoice_json(invoice: Invoice) -> dict:
    return {
        "id": invoice.id,
        "vendor_id": invoice.vendor_id,
        "vendor_name": invoice.vendor.name if invoice.vendor else None,
        "po_id": invoice.po_id,
        "po_number": invoice.purchase_order.po_number if invoice.purchase_order else None,
        "po_amount": str(invoice.purchase_order.amount) if invoice.purchase_order else None,
        "invoice_number": invoice.invoice_number,
        "amount": str(invoice.amount),
        "gst_amount": str(invoice.gst_amount),
        "invoice_gstin": invoice.invoice_gstin,
        "invoice_date": invoice.invoice_date.isoformat() if invoice.invoice_date else None,
        "received_date": invoice.received_date.isoformat() if invoice.received_date else None,
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "status": invoice.status,
        "agent_decision": invoice.agent_decision,
        "agent_reason": invoice.agent_reason,
        "clerk_action": invoice.clerk_action,
        "clerk_decision": invoice.clerk_decision,
    }


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}") from exc


@app.get("/invoices")
def list_invoices(
    status: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    pending_first = case((Invoice.status == "pending", 0), else_=1)
    query = (
        select(Invoice)
        .options(joinedload(Invoice.vendor), joinedload(Invoice.purchase_order))
        .order_by(pending_first, Invoice.invoice_date.desc(), Invoice.id)
    )
    if status:
        query = query.where(Invoice.status == status)
    return [_invoice_json(invoice) for invoice in session.scalars(query).all()]


@app.post("/invoices/{invoice_id}/process")
def process_one_invoice(
    invoice_id: str,
    use_memory: bool = Query(default=True),
    session: Session = Depends(get_session),
):
    invoice = session.scalar(
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .options(joinedload(Invoice.vendor), joinedload(Invoice.purchase_order))
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    try:
        result = process_invoice(invoice, use_memory=use_memory)
        # Preserve historical settled records during Memory OFF/ON comparisons.
        if invoice.clerk_decision is None and (use_memory or not invoice.agent_decision):
            invoice.agent_decision = result["decision"]
            invoice.agent_reason = result["reason"]
            session.commit()
        return {
            "invoice_id": invoice.id,
            "decision": result["decision"],
            "reason": result["reason"],
            "confidence": result["confidence"],
            "rule_flags": result["rule_flags"],
            "flags": result["rule_flags"],
            "recalled_memories": result["recalled_memories"],
            "memories_used": result["memories_used"],
            "memory_enabled": use_memory,
            "memory_error": result["memory_error"],
            "model_error": result["model_error"],
            "source": result["source"],
        }
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail=f"Could not process invoice: {exc}") from exc


@app.post("/invoices/{invoice_id}/feedback")
def submit_feedback(
    invoice_id: str,
    feedback: FeedbackRequest,
    session: Session = Depends(get_session),
):
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if not invoice.agent_decision:
        raise HTTPException(status_code=409, detail="Process the invoice before submitting clerk feedback")

    if feedback.action == "approve":
        final_decision = "APPROVE"
        invoice.status = "approved"
    elif feedback.action == "reject":
        final_decision = "HOLD"
        invoice.status = "rejected"
    else:
        final_decision = feedback.corrected_decision
        invoice.status = {
            "APPROVE": "approved",
            "HOLD": "held",
            "QUERY_VENDOR": "query_vendor",
        }[final_decision]

    invoice.clerk_action = feedback.action
    invoice.clerk_decision = final_decision
    invoice.feedback_at = datetime.now(timezone.utc)
    session.commit()

    note = (feedback.note or "").strip() or "No additional note provided."
    memory_saved = True
    memory_error = None
    try:
        outcome_action = f"corrected to {final_decision}" if feedback.action == "correct" else feedback.action
        remember_outcome(
            vendor_id=invoice.vendor_id,
            invoice_id=invoice.id,
            decision=invoice.agent_decision,
            clerk_action=outcome_action,
            note=note,
            document_id=f"invoice-outcome-{invoice.id}",
            timestamp=invoice.feedback_at,
        )
    except Exception as exc:
        # SQLite is already committed; surface the memory failure without losing the clerk action.
        memory_saved = False
        memory_error = str(exc)

    return {
        "invoice_id": invoice.id,
        "agent_decision": invoice.agent_decision,
        "clerk_action": feedback.action,
        "clerk_decision": final_decision,
        "status": invoice.status,
        "memory_saved": memory_saved,
        "memory_error": memory_error,
    }


@app.get("/vendors")
def list_vendors(session: Session = Depends(get_session)):
    vendors = session.scalars(
        select(Vendor).options(joinedload(Vendor.invoices)).order_by(Vendor.name)
    ).unique().all()
    return [
        {
            "id": vendor.id,
            "name": vendor.name,
            "gstin": vendor.gstin,
            "payment_terms_days": vendor.payment_terms_days,
            "category": vendor.category,
            "invoice_count": len(vendor.invoices),
        }
        for vendor in vendors
    ]


@app.get("/vendors/{vendor_id}/memory")
def vendor_memory(
    vendor_id: str,
    query: str = Query(default="What recurring invoice issues and clerk resolutions are known for this vendor?"),
    limit: int = Query(default=5, ge=0, le=20),
    session: Session = Depends(get_session),
):
    vendor = session.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status_code=404, detail="Vendor not found")
    try:
        memories = recall(vendor_id, query, limit=limit)
        return {
            "vendor_id": vendor_id,
            "vendor_name": vendor.name,
            "query": query,
            "memories": [
                {
                    "id": getattr(memory, "id", None),
                    "text": memory.text,
                    "type": getattr(memory, "type", None),
                    "metadata": getattr(memory, "metadata", None),
                }
                for memory in memories
            ],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hindsight memory lookup failed: {exc}") from exc


@app.get("/vendors/{vendor_id}/policy")
def vendor_policy(
    vendor_id: str,
    session: Session = Depends(get_session),
):
    vendor = session.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status_code=404, detail="Vendor not found")
    try:
        synthesis = reflect(
            vendor_id,
            f"Summarize the learned Accounts Payable handling policy, approved exception boundaries, and rejection rules for {vendor.name} in 2-3 concise sentences.",
        )
        return {
            "vendor_id": vendor_id,
            "vendor_name": vendor.name,
            "policy": synthesis["text"],
            "facts": synthesis["facts"],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hindsight policy reflection failed: {exc}") from exc


@app.get("/stats/learning-curve")
def learning_curve(session: Session = Depends(get_session)):
    interactions = session.scalars(
        select(Invoice)
        .where(
            Invoice.clerk_decision.is_not(None),
            Invoice.agent_decision.is_not(None),
            Invoice.agent_decision != "",
        )
        .order_by(Invoice.feedback_at, Invoice.id)
    ).all()
    matches = 0
    points = []
    for index, invoice in enumerate(interactions, start=1):
        agreed = invoice.agent_decision == invoice.clerk_decision
        matches += int(agreed)
        points.append({
            "interaction": index,
            "invoice_id": invoice.id,
            "timestamp": invoice.feedback_at.isoformat() if invoice.feedback_at else None,
            "agent_decision": invoice.agent_decision,
            "clerk_decision": invoice.clerk_decision,
            "agreed": agreed,
            "agreement_rate": round(matches / index, 4),
        })
    return {
        "interactions": len(points),
        "agreements": matches,
        "agreement_rate": round(matches / len(points), 4) if points else 0.0,
        "points": points,
    }
