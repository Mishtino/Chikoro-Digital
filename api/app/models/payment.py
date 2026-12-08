from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, ForeignKey, Numeric, Boolean, Date, UniqueConstraint, ForeignKeyConstraint, select, event
from sqlalchemy.orm import relationship

from app.database import Base


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    term_id = Column(Integer, ForeignKey("terms.id"), nullable=True, index=True)
    invoice_number = Column(String(40), nullable=False, index=True)
    currency = Column(String(3), nullable=False, default="USD")
    total = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(20), nullable=False, default="issued")  # draft, issued, paid, void
    due_date = Column(Date, nullable=True)
    issued_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    voided_at = Column(DateTime(timezone=True), nullable=True)
    void_reason = Column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint("school_id", "invoice_number", name="uq_invoice_number_per_school"),
        UniqueConstraint("school_id", "id", name="uq_invoice_school_id_id"),
        UniqueConstraint("school_id", "student_id", "id", name="uq_invoice_school_student_id"),
        UniqueConstraint("school_id", "student_id", "term_id", name="uq_invoice_student_term_per_school"),
    )


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False, index=True)
    description = Column(String(255), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    method = Column(String(40), nullable=False, default="manual")  # manual, cash, bank, mobile, paynow
    reference = Column(String(120), nullable=True)
    received_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    received_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    voided = Column(Boolean, default=False, nullable=False)
    voided_at = Column(DateTime(timezone=True), nullable=True)
    void_reason = Column(String(255), nullable=True)

    __table_args__ = (
        UniqueConstraint("school_id", "reference", name="uq_payment_reference_per_school"),
        UniqueConstraint("school_id", "id", name="uq_payment_school_id_id"),
        UniqueConstraint("school_id", "student_id", "id", name="uq_payment_school_student_id"),
    )


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    student_id = Column(Integer, nullable=False, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)

    __table_args__ = (
        UniqueConstraint("payment_id", "invoice_id", name="uq_payment_allocation_per_invoice"),
        ForeignKeyConstraint(
            ["school_id", "student_id", "payment_id"],
            ["payments.school_id", "payments.student_id", "payments.id"],
            name="fk_payment_allocation_payment_school_student",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id", "invoice_id"],
            ["invoices.school_id", "invoices.student_id", "invoices.id"],
            name="fk_payment_allocation_invoice_school_student",
        ),
    )


@event.listens_for(PaymentAllocation, "before_insert")
def _populate_allocation_student_id(_mapper, connection, allocation):
    """Preserve legacy ORM constructors while deriving tenant identity from the invoice.

    The composite payment foreign key still independently verifies that the payment
    belongs to this same student and school in databases enforcing the model constraints.
    """
    if allocation.student_id is not None:
        return

    invoice_student_id = connection.execute(
        select(Invoice.student_id).where(
            Invoice.id == allocation.invoice_id,
            Invoice.school_id == allocation.school_id,
        )
    ).scalar_one_or_none()

    if invoice_student_id is not None:
        allocation.student_id = invoice_student_id


class Receipt(Base):
    __tablename__ = "receipts"

    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    receipt_number = Column(String(40), nullable=False, index=True)
    issued_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)

    __table_args__ = (UniqueConstraint("school_id", "receipt_number", name="uq_receipt_number_per_school"),)
