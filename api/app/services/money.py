from decimal import Decimal, InvalidOperation
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.payment import Invoice, Payment, PaymentAllocation, Receipt


def to_decimal(value) -> Decimal:
    return Decimal(str(value)) if value is not None else Decimal("0")


def is_valid_payment_amount(value) -> bool:
    """Payments are stored to two decimal places; reject silent rounding."""
    try:
        amount = to_decimal(value)
        return (
            amount.is_finite()
            and amount > 0
            and amount == amount.quantize(Decimal("0.01"))
        )
    except (InvalidOperation, ValueError, TypeError):
        return False


def invoice_paid_amount(db: Session, invoice_id: int, currency: str, school_id: int) -> Decimal:
    total = (
        db.query(func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .join(Payment, Payment.id == PaymentAllocation.payment_id)
        .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
        .filter(PaymentAllocation.invoice_id == invoice_id)
        .filter(Invoice.school_id == school_id)
        .filter(Invoice.student_id == Payment.student_id)
        .filter(PaymentAllocation.school_id == school_id)
        .filter(Payment.school_id == school_id)
        .filter(Payment.voided.is_(False))
        .filter(Payment.currency == currency)
        .scalar()
    )
    return to_decimal(total)


def invoice_balance(db: Session, invoice: Invoice) -> Decimal:
    return to_decimal(invoice.total) - invoice_paid_amount(
        db, invoice.id, invoice.currency, invoice.school_id
    )


def student_balance(db: Session, school_id: int, student_id: int, currency: str | None = None) -> Decimal:
    query = db.query(Invoice).filter(
        Invoice.school_id == school_id, Invoice.student_id == student_id, Invoice.status != "void"
    )
    if currency is not None:
        query = query.filter(Invoice.currency == currency)
    invoices = query.all()
    total_invoiced = sum((to_decimal(i.total) for i in invoices), Decimal("0"))
    paid = Decimal("0")
    for inv in invoices:
        paid += invoice_paid_amount(db, inv.id, inv.currency, inv.school_id)
    return total_invoiced - paid


def allocate_payment(db: Session, payment: Payment, invoice_ids: list[int] | None = None) -> None:
    """Allocate a payment to invoices. If invoice_ids provided, allocate to those; else oldest open invoices first."""
    remaining = to_decimal(payment.amount)
    if invoice_ids:
        invoices = db.query(Invoice).filter(
            Invoice.id.in_(invoice_ids), Invoice.school_id == payment.school_id, Invoice.student_id == payment.student_id, Invoice.currency == payment.currency, Invoice.status != "void"
        ).all()
    else:
        invoices = (
            db.query(Invoice)
            .filter(
                Invoice.school_id == payment.school_id,
                Invoice.student_id == payment.student_id,
                Invoice.currency == payment.currency,
                Invoice.status != "void",
            )
            .order_by(Invoice.issued_at.asc(), Invoice.id.asc())
            .all()
        )

    for inv in invoices:
        if remaining <= 0:
            break
        bal = invoice_balance(db, inv)
        if bal <= 0:
            continue
        alloc = min(bal, remaining)
        db.add(PaymentAllocation(school_id=payment.school_id, student_id=payment.student_id, payment_id=payment.id, invoice_id=inv.id, amount=alloc))
        remaining -= alloc
    db.flush()


def next_receipt_number(db: Session, school_id: int) -> str:
    """Return the next school receipt number.

    Callers must hold the school's row lock while generating and inserting
    the receipt so concurrent manual and Paynow payments serialize.
    """
    existing = db.query(Receipt.receipt_number).filter(
        Receipt.school_id == school_id
    ).all()
    highest = 0
    for (receipt_number,) in existing:
        if not isinstance(receipt_number, str) or not receipt_number.startswith("RCP-"):
            continue
        suffix = receipt_number[4:]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"RCP-{highest + 1:05d}"
