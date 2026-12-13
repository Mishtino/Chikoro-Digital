"""Keep the proposed financial SQL migration aligned with ORM constraints.

Static contract tests only; disposable PostgreSQL rehearsal remains authoritative.
"""
from pathlib import Path
import re

from sqlalchemy import ForeignKeyConstraint, UniqueConstraint

from app.models.payment import Invoice, Payment, PaymentAllocation

ROOT = Path(__file__).resolve().parents[2]
PROPOSAL = (
    ROOT / "supabase" / "proposed_migrations"
    / "20261105_add_financial_uniqueness_backstops.sql"
)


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
    assert "add column student_id integer" in sql
    assert "set student_id = p.student_id" in sql
    assert "alter column student_id set not null" in sql
    assert "where student_id is null" in sql

    ownership_checks = (
        "pa.school_id is distinct from p.school_id",
        "pa.school_id is distinct from i.school_id",
        "p.school_id is distinct from i.school_id",
        "p.student_id is distinct from i.student_id",
    )
    for check in ownership_checks:
        assert check in sql
    assert "raise exception 'cross-school or cross-student allocations exist" in sql

    unsafe_comparisons = (
        "pa.school_id <> p.school_id",
        "pa.school_id <> i.school_id",
        "p.school_id <> i.school_id",
        "p.student_id <> i.student_id",
    )
    for comparison in unsafe_comparisons:
        assert comparison not in sql



def test_post_migration_rehearsal_allocations_supply_student_identity():
    script = (ROOT / "scripts" / "rehearse_financial_migration.py").read_text(
        encoding="utf-8"
    )
    post_migration = script.split("# Seed a valid allocation", 1)[1]
    allocation_inserts = re.findall(
        r"INSERT INTO payment_allocations\s*\(([^)]*)\)",
        post_migration,
        flags=re.IGNORECASE,
    )
    assert len(allocation_inserts) == 4
    for columns in allocation_inserts:
        assert "student_id" in {column.strip().lower() for column in columns.split(",")}


def test_pre_migration_rehearsal_allocations_use_legacy_columns():
    script = (ROOT / "scripts" / "rehearse_financial_migration.py").read_text(
        encoding="utf-8"
    )
    pre_migration_cases = script.split("cases = (", 1)[1].split(
        "for message, table, setup in cases:", 1
    )[0]
    allocation_inserts = re.findall(
        r"INSERT INTO payment_allocations\s*\(([^)]*)\)",
        pre_migration_cases,
        flags=re.IGNORECASE,
    )
    assert len(allocation_inserts) == 3
    for columns in allocation_inserts:
        assert "student_id" not in {
            column.strip().lower() for column in columns.split(",")
        }

    # The historical duplicate-allocation fixture must supply exactly one
    # value per legacy column; dropping student_id must not leave a stale value.
    statements = re.findall(
        r'"(INSERT INTO payment_allocations[^"]+)"',
        pre_migration_cases,
        flags=re.IGNORECASE,
    )
    assert len(statements) == 3
    for statement in statements:
        column_match = re.search(
            r"INSERT INTO payment_allocations\s*\(([^)]*)\)",
            statement,
            flags=re.IGNORECASE,
        )
        assert column_match is not None
        column_count = len(column_match.group(1).split(","))
        values = statement.split("VALUES", 1)[1]
        tuples = re.findall(r"\(([^()]*)\)", values)
        assert tuples, f"No VALUES tuples found: {statement}"
        for value_tuple in tuples:
            assert len(value_tuple.split(",")) == column_count, (
                f"Expected {column_count} values, got {value_tuple}"
            )


def test_finance_api_rls_rehearsal_uses_explicit_migrated_allocation_columns():
    script = (ROOT / "scripts" / "rehearse_finance_api_rls.py").read_text(
        encoding="utf-8"
    )
    inserts = re.findall(
        r"INSERT INTO public\.payment_allocations\s*\(([^)]*)\)\s*VALUES\s*([^\"]+)",
        script,
        flags=re.IGNORECASE,
    )
    assert len(inserts) == 1
    columns, values = inserts[0]
    assert tuple(column.strip().lower() for column in columns.split(",")) == (
        "id", "school_id", "payment_id", "invoice_id", "amount", "student_id"
    )
    tuples = re.findall(r"\(([^()]*)\)", values)
    # Only seed rows that satisfy the migrated composite school/student FKs.
    # A deliberately cross-student allocation cannot be inserted after migration.
    assert tuples == ["20,2,2,3,20,3"]
    assert all(len(value.split(",")) == 6 for value in tuples)
    assert len(tuples) == 1


def test_finance_write_rehearsal_grants_insert_for_allocation_student_identity():
    script = (ROOT / "scripts" / "staging_finance_write_policies.py").read_text(
        encoding="utf-8"
    )
    allocation_grant = next(
        line for line in script.splitlines() if "'payment_allocations':" in line
    )
    granted_columns = {
        column.strip().lower()
        for column in allocation_grant.split('("', 1)[1].split('"', 1)[0].split(",")
    }
    assert granted_columns == {
        "school_id", "student_id", "payment_id", "invoice_id", "amount"
    }



def test_finance_api_rehearsal_uses_non_bypass_role_and_narrow_table_grants():
    rehearsal = (ROOT / "scripts" / "rehearse_finance_api_rls.py").read_text(
        encoding="utf-8"
    )
    write_policies = (ROOT / "scripts" / "staging_finance_write_policies.py").read_text(
        encoding="utf-8"
    )

    # The API rehearsal must exercise PostgreSQL as an ordinary restricted role,
    # not as a superuser, owner, or role that can bypass row-level security.
    assert (
        "CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS "
        "NOCREATEDB NOCREATEROLE NOINHERIT"
    ) in rehearsal
    assert "SET LOCAL ROLE {role}" in rehearsal

    # Financial write permissions are intentionally column-scoped. A table-level
    # grant would silently broaden the rehearsal's security contract.
    normalized = " ".join(write_policies.lower().split())
    for table in ("payments", "payment_allocations", "receipts", "audit_logs"):
        assert not re.search(
            rf"grant (?:insert|update|delete|all) on public\.{table}\b",
            normalized,
        ), f"Unexpected table-wide write grant on {table}"

    assert "'payment_allocations': (" in normalized
    assert '"school_id,student_id,payment_id,invoice_id,amount"' in normalized
