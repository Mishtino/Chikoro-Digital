"""Keep the proposed financial SQL migration aligned with ORM constraints.

This is a static contract test. It does not connect to or modify Supabase.
The disposable PostgreSQL rehearsal remains the authority for DDL behavior.
"""
import re
from pathlib import Path

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from app.models.payment import Invoice, Payment, PaymentAllocation

ROOT = Path(__file__).resolve().parents[2]
PROPOSAL = (
    ROOT
    / "supabase"
    / "proposed_migrations"
    / "20261105_add_financial_uniqueness_backstops.sql"
)


def _normalized(sql: str) -> str:
    return re.sub(r"\\s+", " ", sql.lower()).strip()


def _unique_constraints(model):
    return {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def _composite_foreign_keys(model):
    result = {}
    for constraint in model.__table__.constraints:
        if not isinstance(constraint, ForeignKeyConstraint) or len(constraint.elements) < 2:
            continue
        result[constraint.name] = (
            tuple(element.parent.name for element in constraint.elements),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
        )
    return result


def test_proposed_financial_unique_constraints_match_orm_metadata():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))

    expected = {
        **{
            name: columns
            for name, columns in _unique_constraints(Invoice).items()
            if name in {"uq_invoice_student_term_per_school", "uq_invoice_school_id_id"}
        },
        **{
            name: columns
            for name, columns in _unique_constraints(Payment).items()
            if name in {"uq_payment_reference_per_school", "uq_payment_school_id_id"}
        },
        **_unique_constraints(PaymentAllocation),
    }

    assert expected == {
        "uq_invoice_student_term_per_school": ("school_id", "student_id", "term_id"),
        "uq_invoice_school_id_id": ("school_id", "id"),
        "uq_payment_reference_per_school": ("school_id", "reference"),
        "uq_payment_school_id_id": ("school_id", "id"),
        "uq_payment_allocation_per_invoice": ("payment_id", "invoice_id"),
    }

    for name, columns in expected.items():
        column_sql = ", ".join(columns)
        assert f"add constraint {name} unique ({column_sql})" in sql


def test_proposed_financial_composite_foreign_keys_match_orm_metadata():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))
    expected = {
        "fk_payment_allocation_payment_school": (
            ("school_id", "payment_id"),
            "payments",
            ("school_id", "id"),
        ),
        "fk_payment_allocation_invoice_school": (
            ("school_id", "invoice_id"),
            "invoices",
            ("school_id", "id"),
        ),
    }

    assert _composite_foreign_keys(PaymentAllocation) == expected

    for name, (local_columns, target_table, target_columns) in expected.items():
        local_sql = ", ".join(local_columns)
        target_sql = ", ".join(target_columns)
        assert (
            f"add constraint {name} foreign key ({local_sql}) "
            f"references public.{target_table} ({target_sql})"
        ) in sql


def test_financial_migration_preflights_duplicates_and_tenant_mismatches():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))

    required_preflight_fragments = (
        "group by school_id, student_id, term_id having count(*) > 1",
        "group by school_id, reference having count(*) > 1",
        "group by payment_id, invoice_id having count(*) > 1",
        "pa.school_id <> p.school_id",
        "pa.school_id <> i.school_id",
        "p.student_id <> i.student_id",
    )
    for fragment in required_preflight_fragments:
        assert fragment in sql
