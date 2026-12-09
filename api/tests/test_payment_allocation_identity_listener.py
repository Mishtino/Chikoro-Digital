"""Regression coverage for legacy PaymentAllocation identity derivation.

These tests exercise the SQLAlchemy before_insert listener without connecting to
or modifying a database. PostgreSQL composite foreign keys and NOT NULL remain
the authoritative cross-student/cross-school enforcement.
"""
from unittest.mock import Mock

from app.models.payment import (
    PaymentAllocation,
    _populate_allocation_student_id,
)


def test_legacy_allocation_derives_student_from_same_school_invoice():
    connection = Mock()
    connection.execute.return_value.scalar_one_or_none.return_value = 417
    allocation = PaymentAllocation(
        school_id=12,
        payment_id=91,
        invoice_id=203,
        amount=25,
    )

    _populate_allocation_student_id(None, connection, allocation)

    assert allocation.student_id == 417
    statement = connection.execute.call_args.args[0]
    params = statement.compile().params
    assert 203 in params.values()
    assert 12 in params.values()


def test_explicit_student_identity_is_not_overwritten():
    connection = Mock()
    allocation = PaymentAllocation(
        school_id=12,
        student_id=999,
        payment_id=91,
        invoice_id=203,
        amount=25,
    )

    _populate_allocation_student_id(None, connection, allocation)

    assert allocation.student_id == 999
    connection.execute.assert_not_called()


def test_missing_or_wrong_school_invoice_leaves_identity_unresolved():
    connection = Mock()
    connection.execute.return_value.scalar_one_or_none.return_value = None
    allocation = PaymentAllocation(
        school_id=12,
        payment_id=91,
        invoice_id=203,
        amount=25,
    )

    _populate_allocation_student_id(None, connection, allocation)

    assert allocation.student_id is None
    # The database NOT NULL and composite foreign-key constraints must reject
    # persistence; the listener must never invent an identity on lookup failure.
