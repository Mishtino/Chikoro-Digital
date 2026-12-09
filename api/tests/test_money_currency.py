from decimal import Decimal

from app.models.payment import Invoice, Payment, PaymentAllocation
from app.models.school import School
from app.models.student import Student
from app.services.money import allocate_payment, invoice_balance, is_valid_payment_amount, student_balance


def _records(db_session):
    school = School(code="MONEY1", name="Money Test School")
    db_session.add(school)
    db_session.flush()
    student = Student(
        school_id=school.id,
        student_number="M001",
        first_name="Test",
        last_name="Learner",
        status="active",
    )
    db_session.add(student)
    db_session.flush()
    usd = Invoice(
        school_id=school.id,
        student_id=student.id,
        invoice_number="USD-001",
        currency="USD",
        total=Decimal("100.00"),
        status="issued",
    )
    zwl = Invoice(
        school_id=school.id,
        student_id=student.id,
        invoice_number="ZWL-001",
        currency="ZWL",
        total=Decimal("500.00"),
        status="issued",
    )
    db_session.add_all([usd, zwl])
    db_session.commit()
    return school, student, usd, zwl


def test_automatic_allocation_never_crosses_currencies(db_session):
    _, student, usd, zwl = _records(db_session)
    payment = Payment(
        school_id=usd.school_id,
        student_id=student.id,
        amount=Decimal("30.00"),
        currency="USD",
        method="cash",
    )
    db_session.add(payment)
    db_session.flush()

    allocate_payment(db_session, payment)
    db_session.commit()

    assert invoice_balance(db_session, usd) == Decimal("70.00")
    assert invoice_balance(db_session, zwl) == Decimal("500.00")
    allocations = db_session.query(PaymentAllocation).filter(
        PaymentAllocation.payment_id == payment.id
    ).all()
    assert len(allocations) == 1
    assert allocations[0].invoice_id == usd.id


def test_invoice_balance_ignores_mismatched_currency_allocations(db_session):
    _, student, usd, _ = _records(db_session)
    wrong_currency_payment = Payment(
        school_id=usd.school_id,
        student_id=student.id,
        amount=Decimal("25.00"),
        currency="ZWL",
        method="cash",
    )
    db_session.add(wrong_currency_payment)
    db_session.flush()
    db_session.add(PaymentAllocation(
        school_id=usd.school_id,
        payment_id=wrong_currency_payment.id,
        invoice_id=usd.id,
        amount=Decimal("25.00"),
    ))
    db_session.commit()

    assert invoice_balance(db_session, usd) == Decimal("100.00")


def test_invoice_balance_ignores_allocations_from_another_school(db_session):
    school, student, usd, _ = _records(db_session)
    foreign_school = School(code="MONEY2", name="Foreign Money School")
    db_session.add(foreign_school)
    db_session.flush()
    foreign_student = Student(
        school_id=foreign_school.id,
        student_number="M002",
        first_name="Foreign",
        last_name="Learner",
        status="active",
    )
    db_session.add(foreign_student)
    db_session.flush()
    foreign_payment = Payment(
        school_id=foreign_school.id,
        student_id=foreign_student.id,
        amount=Decimal("40.00"),
        currency="USD",
        method="cash",
    )
    db_session.add(foreign_payment)
    db_session.flush()
    # Simulate a malformed cross-tenant allocation row. The invoice balance
    # must not treat another school's payment as money received by this school.
    db_session.add(PaymentAllocation(
        school_id=school.id,
        payment_id=foreign_payment.id,
        invoice_id=usd.id,
        amount=Decimal("40.00"),
    ))
    db_session.commit()

    assert invoice_balance(db_session, usd) == Decimal("100.00")


def test_invoice_balance_ignores_allocations_from_another_student_in_same_school(db_session):
    school, student, usd, _ = _records(db_session)
    other_student = Student(
        school_id=school.id,
        student_number="M003",
        first_name="Other",
        last_name="Learner",
        status="active",
    )
    db_session.add(other_student)
    db_session.flush()
    other_payment = Payment(
        school_id=school.id,
        student_id=other_student.id,
        amount=Decimal("35.00"),
        currency="USD",
        method="cash",
    )
    db_session.add(other_payment)
    db_session.flush()
    db_session.add(PaymentAllocation(
        school_id=school.id,
        payment_id=other_payment.id,
        invoice_id=usd.id,
        amount=Decimal("35.00"),
    ))
    db_session.commit()

    assert invoice_balance(db_session, usd) == Decimal("100.00")
    assert student_balance(db_session, school.id, student.id, "USD") == Decimal("100.00")


def test_student_balance_uses_school_scoped_payment_totals(db_session):
    school, student, usd, _ = _records(db_session)
    payment = Payment(
        school_id=school.id,
        student_id=student.id,
        amount=Decimal("30.00"),
        currency="USD",
        method="cash",
    )
    db_session.add(payment)
    db_session.flush()
    db_session.add(PaymentAllocation(
        school_id=school.id,
        payment_id=payment.id,
        invoice_id=usd.id,
        amount=Decimal("30.00"),
    ))
    db_session.commit()

    assert student_balance(db_session, school.id, student.id, "USD") == Decimal("70.00")


def test_payment_amount_precision_is_explicit():
    assert is_valid_payment_amount("10")
    assert is_valid_payment_amount("10.00")
    assert is_valid_payment_amount("10.000")
    assert not is_valid_payment_amount("10.001")
    assert not is_valid_payment_amount("NaN")
    assert not is_valid_payment_amount("Infinity")
    assert not is_valid_payment_amount("0")
    assert not is_valid_payment_amount("-0.01")


def test_payment_request_schemas_preserve_decimal_input_without_float_conversion():
    from decimal import Decimal
    from app.routers.payments import PaymentCreate
    from app.routers.paynow import PaynowInitiateRequest

    exact_amount = "0.30000000000000004"
    manual = PaymentCreate(
        student_id=1, amount=exact_amount, currency="USD"
    )
    paynow = PaynowInitiateRequest(amount=exact_amount)

    assert manual.amount == Decimal(exact_amount)
    assert paynow.amount == Decimal(exact_amount)
    assert not is_valid_payment_amount(manual.amount)
    assert not is_valid_payment_amount(paynow.amount)


def test_legacy_allocation_constructor_derives_student_from_same_school_invoice(db_session):
    school, student, invoice, _ = _records(db_session)
    payment = Payment(
        school_id=school.id,
        student_id=student.id,
        amount=Decimal("20.00"),
        currency="USD",
        method="cash",
    )
    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        school_id=school.id,
        payment_id=payment.id,
        invoice_id=invoice.id,
        amount=Decimal("20.00"),
    )
    db_session.add(allocation)
    db_session.flush()

    assert allocation.student_id == student.id
