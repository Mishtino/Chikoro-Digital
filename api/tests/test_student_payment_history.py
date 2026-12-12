from uuid import uuid4

from app.deps_supabase import SupabasePrincipal, get_supabase_principal
from app.main import app
from app.models.payment import Invoice, Payment, PaymentAllocation, Receipt
from app.models.student import Student


def test_student_payment_history_returns_only_own_school_receipts(client, db_session, seed_two_schools):
    school = seed_two_schools["s1"]
    other_school = seed_two_schools["s2"]
    student = Student(
        school_id=school.id, student_number="STU-REC-1",
        first_name="Receipt", last_name="Owner", form="Form 1",
        portal_user_id=seed_two_schools["u1"].id, status="active",
    )
    other_student = Student(
        school_id=other_school.id, student_number="STU-REC-2",
        first_name="Other", last_name="Learner", form="Form 1", status="active",
    )
    db_session.add_all([student, other_student])
    db_session.flush()
    invoice = Invoice(
        school_id=school.id, student_id=student.id, invoice_number="INV-REC-1",
        currency="USD", total=100, status="issued",
    )
    other_invoice = Invoice(
        school_id=other_school.id, student_id=other_student.id, invoice_number="INV-REC-2",
        currency="USD", total=100, status="issued",
    )
    db_session.add_all([invoice, other_invoice])
    db_session.flush()
    payment = Payment(
        school_id=school.id, student_id=student.id, amount=40, currency="USD",
        method="cash", reference="CASH-001",
    )
    other_payment = Payment(
        school_id=other_school.id, student_id=other_student.id, amount=90, currency="USD",
        method="cash", reference="CASH-002",
    )
    db_session.add_all([payment, other_payment])
    db_session.flush()
    db_session.add_all([
        PaymentAllocation(school_id=school.id, payment_id=payment.id, invoice_id=invoice.id, amount=40),
        PaymentAllocation(school_id=other_school.id, payment_id=other_payment.id, invoice_id=other_invoice.id, amount=90),
        Receipt(school_id=school.id, payment_id=payment.id, receipt_number="RCP-00011"),
        Receipt(school_id=other_school.id, payment_id=other_payment.id, receipt_number="RCP-00012"),
    ])
    db_session.commit()

    principal = SupabasePrincipal(
        auth_user_id=uuid4(), user_id=seed_two_schools["u1"].id,
        school_id=school.id, role="student", is_admin=False,
    )
    app.dependency_overrides[get_supabase_principal] = lambda: principal
    response = client.get("/portal/payment-history")

    assert response.status_code == 200
    payments = response.json()["payments"]
    assert len(payments) == 1
    assert payments[0]["receipt_number"] == "RCP-00011"
    assert payments[0]["amount"] == 40
    assert payments[0]["allocations"] == [{"invoice_number": "INV-REC-1", "amount": 40}]
