"""Keep the proposed financial SQL migration aligned with ORM constraints.

Static contract tests only; disposable PostgreSQL rehearsal remains authoritative.
"""
from pathlib import Path

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from app.models.payment import Invoice, Payment, PaymentAllocation

ROOT = Path(__file__).resolve().parents[2]
PROPOSAL = (
    ROOT / "supabase" / "proposed_migrations"
    / "20261105_add_financial_uniqueness_backstops.sql"
)
REHEARSAL = ROOT / "scripts" / "rehearse_financial_migration.py"


def _normalized(sql: str) -> str:
    return " ".join(sql.lower().split())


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
    selected = {
        "uq_invoice_student_term_per_school",
        "uq_invoice_school_id_id",
        "uq_invoice_school_student_id",
        "uq_payment_reference_per_school",
        "uq_payment_school_id_id",
        "uq_payment_school_student_id",
        "uq_payment_allocation_per_invoice",
    }
    actual = {
        **{k: v for k, v in _unique_constraints(Invoice).items() if k in selected},
        **{k: v for k, v in _unique_constraints(Payment).items() if k in selected},
        **{k: v for k, v in _unique_constraints(PaymentAllocation).items() if k in selected},
    }
    expected = {
        "uq_invoice_student_term_per_school": ("school_id", "student_id", "term_id"),
        "uq_invoice_school_id_id": ("school_id", "id"),
        "uq_invoice_school_student_id": ("school_id", "student_id", "id"),
        "uq_payment_reference_per_school": ("school_id", "reference"),
        "uq_payment_school_id_id": ("school_id", "id"),
        "uq_payment_school_student_id": ("school_id", "student_id", "id"),
        "uq_payment_allocation_per_invoice": ("payment_id", "invoice_id"),
    }
    assert actual == expected
    for name, columns in expected.items():
        assert f"add constraint {name} unique ({', '.join(columns)})" in sql


def test_proposed_financial_composite_foreign_keys_enforce_school_and_student():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))
    expected = {
        "fk_payment_allocation_payment_school_student": (
            ("school_id", "student_id", "payment_id"),
            "payments",
            ("school_id", "student_id", "id"),
        ),
        "fk_payment_allocation_invoice_school_student": (
            ("school_id", "student_id", "invoice_id"),
            "invoices",
            ("school_id", "student_id", "id"),
        ),
    }
    assert _composite_foreign_keys(PaymentAllocation) == expected
    for name, (local, table, remote) in expected.items():
        assert (
            f"add constraint {name} foreign key ({', '.join(local)}) "
            f"references public.{table} ({', '.join(remote)})"
        ) in sql


def test_migration_backfills_student_identity_and_fails_closed():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))
    assert "add column if not exists student_id integer" in sql
    assert "set student_id = p.student_id" in sql
    assert "alter column student_id set not null" in sql
    assert "where student_id is null" in sql
    # Ordinary <> comparisons evaluate to UNKNOWN when either side is NULL.
    # The migration must fail closed for missing or mismatched ownership identities.
    assert "pa.school_id is distinct from p.school_id" in sql
    assert "pa.school_id is distinct from i.school_id" in sql
    assert "p.school_id is distinct from i.school_id" in sql
    assert "p.student_id is distinct from i.student_id" in sql

    assert "p.student_id <> i.student_id" not in sql
    assert "pa.school_id <> p.school_id" not in sql
    assert "pa.school_id <> i.school_id" not in sql


def test_existing_unique_constraints_are_accepted_only_when_definitions_match():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))
    # Rehearsal schemas may already have exact ORM constraints. The migration
    # must accept exact definitions, reject same-name mismatches, and add only
    # missing constraints.
    assert "pg_get_constraintdef(oid)" in sql
    assert "existing_definition <> 'unique (school_id, student_id, term_id)'" in sql
    assert "existing_definition <> 'unique (school_id, reference)'" in sql
    assert "existing_definition <> 'unique (payment_id, invoice_id)'" in sql
    assert "existing_definition <> 'unique (school_id, id)'" in sql
    assert "existing_definition <> 'unique (school_id, student_id, id)'" in sql
    assert "if not exists (select 1 from pg_constraint" in sql
    assert "uq_invoice_school_student_id" in sql
    assert "uq_payment_school_student_id" in sql


def test_allocation_constraints_are_definition_checked_and_added_conditionally():
    sql = _normalized(PROPOSAL.read_text(encoding="utf-8"))
    expected_definitions = (
        "unique (payment_id, invoice_id)",
        "foreign key (school_id, student_id, payment_id) references payments(school_id, student_id, id)",
        "foreign key (school_id, student_id, invoice_id) references invoices(school_id, student_id, id)",
    )
    for definition in expected_definitions:
        assert f"existing_definition <> '{definition}'" in sql

    for name in (
        "uq_payment_allocation_per_invoice",
        "fk_payment_allocation_payment_school_student",
        "fk_payment_allocation_invoice_school_student",
    ):
        assert f"and conname = '{name}'" in sql
    assert sql.count("if not exists (") >= 9


def test_financial_rehearsal_matches_composite_constraint_names_and_is_idempotent():
    rehearsal = REHEARSAL.read_text(encoding="utf-8")
    expected_names = (
        "fk_payment_allocation_payment_school_student",
        "fk_payment_allocation_invoice_school_student",
    )
    for name in expected_names:
        assert name in rehearsal
    assert '"fk_payment_allocation_payment_school",' not in rehearsal
    assert '"fk_payment_allocation_invoice_school",' not in rehearsal
    assert "Repeated proposal should require inspection" not in rehearsal
    assert "already exists; inspect it" not in rehearsal
    # The isolated rehearsal must execute the same proposal twice and compare
    # every financial row before/after the successful reapplication.
    assert rehearsal.count("db.execute(migration)") == 3
    assert "assert financial_snapshot() == before" in rehearsal


def test_post_migration_allocation_fixtures_supply_student_identity():
    import re

    rehearsal = REHEARSAL.read_text(encoding="utf-8")
    post_migration = rehearsal.split("# Seed a valid allocation", 1)[1]
    inserts = re.findall(
        r"insert into payment_allocations\s*\(([^)]*)\)",
        post_migration,
        flags=re.IGNORECASE,
    )
    assert len(inserts) == 4
    for columns in inserts:
        assert "student_id" in {column.strip().lower() for column in columns.split(",")}


def test_pre_migration_allocation_fixtures_match_their_schema_phase():
    import re

    rehearsal = REHEARSAL.read_text(encoding="utf-8")
    pre_migration_cases = rehearsal.split("cases = (", 1)[1].split(
        "for message, table, setup in cases:", 1
    )[0]
    inserts = re.findall(
        r"insert into payment_allocations\s*\(([^)]*)\)",
        pre_migration_cases,
        flags=re.IGNORECASE,
    )
    # All three negative fixtures execute before the migration adds
    # payment_allocations.student_id. Ownership mismatches are detected by
    # joining the legacy allocation to its payment and invoice.
    assert len(inserts) == 3
    for columns in inserts:
        assert "student_id" not in {
            column.strip().lower() for column in columns.split(",")
        }


def test_finance_api_rls_rehearsal_names_allocation_columns_after_student_id_migration():
    rehearsal = (ROOT / "scripts" / "rehearse_finance_api_rls.py").read_text(
        encoding="utf-8"
    )
    normalized = _normalized(rehearsal)
    # The migration appends student_id to the legacy table. Never rely on
    # physical column order in this post-migration RLS fixture.
    assert (
        "insert into public.payment_allocations "
        "(id,school_id,payment_id,invoice_id,amount,student_id) "
        "values (20,2,2,3,20,3)"
    ) in normalized
    # Invalid cross-student allocation is tested as a database constraint
    # violation in the migration rehearsal; it cannot be seeded here because
    # the composite foreign key correctly rejects it before RLS is exercised.
    assert "(90,1,1,2,5,1)" not in normalized


def test_finance_write_rehearsal_grants_allocation_student_identity_column():
    """The API ORM insert includes student_id; the rehearsal role must have that column privilege."""
    policy = (
        ROOT / "scripts" / "staging_finance_write_policies.py"
    ).read_text(encoding="utf-8")
    allocation_policy = next(
        line for line in policy.splitlines()
        if "'payment_allocations':" in line
    )
    granted_columns_text = allocation_policy.split('("', 1)[1].split('"', 1)[0]
    granted_columns = {
        column.strip().lower() for column in granted_columns_text.split(",")
    }
    assert granted_columns == {
        "school_id", "student_id", "payment_id", "invoice_id", "amount"
    }
