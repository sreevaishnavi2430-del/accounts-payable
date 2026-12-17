"""SQLite database models and session helpers for AP facts."""

import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


class Base(DeclarativeBase):
    """Base for the SQLite tables."""


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    gstin: Mapped[str] = mapped_column(String(15), nullable=False)
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)

    purchase_orders: Mapped[list["PurchaseOrder"]] = relationship(back_populates="vendor")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="vendor")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), nullable=False, index=True)
    po_number: Mapped[str] = mapped_column(String, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)

    vendor: Mapped[Vendor] = relationship(back_populates="purchase_orders")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="purchase_order")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    vendor_id: Mapped[str] = mapped_column(ForeignKey("vendors.id"), nullable=False, index=True)
    po_id: Mapped[str | None] = mapped_column(ForeignKey("purchase_orders.id"), nullable=True, index=True)
    invoice_number: Mapped[str] = mapped_column(String, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    agent_decision: Mapped[str] = mapped_column(String, nullable=False)
    agent_reason: Mapped[str] = mapped_column(String, nullable=False)
    clerk_action: Mapped[str] = mapped_column(String, nullable=False)

    # Extra source field lets the demo represent and check recurring GSTIN typos.
    invoice_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    clerk_decision: Mapped[str | None] = mapped_column(String, nullable=True)
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    vendor: Mapped[Vendor] = relationship(back_populates="invoices")
    purchase_order: Mapped[PurchaseOrder | None] = relationship(back_populates="invoices")


def _database_url() -> str:
    """Use an explicit DATABASE_URL when configured, otherwise project SQLite."""
    configured = os.getenv("DATABASE_URL")
    if configured:
        return configured
    database_path = PROJECT_ROOT / "data" / "ap_agent.db"
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{database_path.as_posix()}"


engine = create_engine(_database_url(), future=True)


@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(connection, _record):
    """SQLite leaves foreign keys disabled unless every connection enables them."""
    if engine.dialect.name == "sqlite":
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def create_schema() -> None:
    """Create tables and add the two feedback analytics fields to older SQLite files."""
    Base.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        columns = {column["name"] for column in inspect(engine).get_columns("invoices")}
        with engine.begin() as connection:
            if "received_date" not in columns:
                connection.execute(text("ALTER TABLE invoices ADD COLUMN received_date DATE"))
            if "clerk_decision" not in columns:
                connection.execute(text("ALTER TABLE invoices ADD COLUMN clerk_decision VARCHAR"))
            if "feedback_at" not in columns:
                connection.execute(text("ALTER TABLE invoices ADD COLUMN feedback_at DATETIME"))
            # Backfill seed/legacy clerk outcomes so the learning curve has a baseline.
            connection.execute(text("""
                UPDATE invoices
                SET clerk_decision = CASE
                    WHEN lower(clerk_action) = 'approved' THEN 'APPROVE'
                    WHEN lower(clerk_action) = 'rejected' THEN 'HOLD'
                    WHEN lower(clerk_action) = 'corrected' AND lower(status) IN ('approved', 'paid') THEN 'APPROVE'
                    WHEN lower(clerk_action) = 'corrected' AND lower(status) IN ('rejected', 'duplicate') THEN 'HOLD'
                    ELSE clerk_decision
                END
                WHERE clerk_decision IS NULL
            """))
            connection.execute(text("""
                UPDATE invoices
                SET feedback_at = invoice_date || ' 17:00:00'
                WHERE feedback_at IS NULL AND clerk_action IS NOT NULL
            """))
