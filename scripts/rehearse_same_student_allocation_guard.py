"""Run the same-student allocation proposal on an EMPTY loopback PostgreSQL DB.

This is a disposable local rehearsal only. It applies the already-reviewed
financial uniqueness proposal, exercises malformed allocation preflights,
then applies the same-student guard and verifies database-enforced edges.
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg

from local_db_guard import validate_database_url

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
BASE_MIGRATION = (
    ROOT / "supabase" / "proposed_migrations"
    / "20261105_add_financial_uniqueness_backstops.sql"
)
GUARD_MIGRATION = (
    ROOT / "supabase" / "proposed_migrations"
    / "20261214_add_same_student_payment_allocation_guard.sql"
)
BASE_CONSTRAINTS = (
    "uq_invoice_student_term_per_school",
    "uq_payment_reference_per_school",
    "uq_payment_allocation_per_invoice",
    "fk_payment_allocation_payment_school",
    "fk_payment_allocation_invoice_school",
)
GUARD_CONSTRAINTS = (
    "uq_payment_school_student_id",
    "uq_invoice_school_student_id",
    "fk_payment_allocation_payment_school_student",
    "fk_payment_allocation_invoice_school_student",
)


def financial_snapshot(db):
    return (
        tuple(db.execute(
            "SELECT id, school_id, student_id, term_id, invoice_number "
            "FROM public.invoices ORDER BY id"
        ).fetchall()),
        tuple(db.execute(
            "SELECT id, school_id, student_id, amount, reference "
            "FROM public.payments ORDER BY id"
        ).fetchall()),
        tuple(db.execute(
            "SELECT id, school_id, payment_id, invoice_id, amount "
            "FROM public.payment_allocations ORDER BY id"
        ).fetchall()),
    )


def expect_preflight_failure(db, migration: str, message: str) -> None:
    before = financial_snapshot(db)
    try:
        db.execute(migration)
    except psycopg.errors.RaiseException as exc:
        assert message in str(exc), str(exc)
        db.rollback()
    else:
        raise AssertionError(f"Migration incorrectly accepted fixture: {message}")
    assert financial_snapshot(db) == before, (
        "Failed preflight changed existing financial records"
    )
    names = {
        row[0] for row in db.execute(
            "SELECT conname FROM pg_constraint WHERE conname = ANY(%s)",
            (list(GUARD_CONSTRAINTS),),
        ).fetchall()
    }
    assert not names, f"Failed preflight left partial guard constraints: {names}"
    student_column = db.execute(
        """SELECT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public'
                 AND table_name = 'payment_allocations'
                 AND column_name = 'student_id'
           )"""
    ).fetchone()[0]
    assert not student_column, (
        "Failed preflight left payment_allocations.student_id behind"
    )


def run() -> None:
    url = os.environ.get("DATABASE_URL", "")
    allowed, reason = validate_database_url(url)
    if not allowed:
        raise RuntimeError(f"Unsafe PostgreSQL rehearsal target: {reason}")
    if os.environ.get("CHIKORO_REHEARSAL_EMPTY_DATABASE") != "yes":
        raise RuntimeError(
            "Set CHIKORO_REHEARSAL_EMPTY_DATABASE=yes for an EMPTY local test database"
        )

    for path in (SCHEMA, BASE_MIGRATION, GUARD_MIGRATION):
        if not path.is_file():
            raise RuntimeError(f"Required rehearsal input is missing: {path}")

    with psycopg.connect(url, autocommit=True) as db:
        objects = db.execute(
            """SELECT count(*) FROM pg_class c
               JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public'
                 AND c.relkind IN ('r', 'p', 'v', 'm', 'f')"""
        ).fetchone()[0]
        if objects:
            raise RuntimeError("Refusing rehearsal: public schema is not empty")

        db.execute(SCHEMA.read_text(encoding="utf-8"))
        db.execute(
            """INSERT INTO schools (id, code, name)
               VALUES (1, 'S1', 'School One'), (2, 'S2', 'School Two');
               INSERT INTO students
                   (id, school_id, student_number, first_name, last_name)
               VALUES (1, 1, 'A', 'A', 'A'), (2, 1, 'B', 'B', 'B'),
                      (3, 2, 'C', 'C', 'C');
               INSERT INTO terms (id, school_id, name, academic_year)
               VALUES (1, 1, 'Term 1', '2026'), (2, 1, 'Term 2', '2026');
               INSERT INTO invoices
                   (id, school_id, student_id, term_id, invoice_number)
               VALUES (1, 1, 1, 1, 'INV-1'), (2, 1, 2, 1, 'INV-2'),
                      (3, 2, 3, NULL, 'INV-3');
               INSERT INTO payments (id, school_id, student_id, amount, reference)
               VALUES (1, 1, 1, 30, 'PAY-1'), (2, 2, 3, 20, 'PAY-2');
               INSERT INTO payment_allocations
                   (id, school_id, payment_id, invoice_id, amount)
               VALUES (1, 1, 1, 1, 10)"""
        )

        db.execute(BASE_MIGRATION.read_text(encoding="utf-8"))
        base_names = {
            row[0] for row in db.execute(
                "SELECT conname FROM pg_constraint WHERE conname = ANY(%s)",
                (list(BASE_CONSTRAINTS),),
            ).fetchall()
        }
        assert base_names == set(BASE_CONSTRAINTS), (
            f"Base migration constraints missing: {set(BASE_CONSTRAINTS) - base_names}"
        )

        guard_sql = GUARD_MIGRATION.read_text(encoding="utf-8")

        # School-scoped FKs permit same-school, cross-student allocations.
        db.execute(
            """INSERT INTO payment_allocations
               (id, school_id, payment_id, invoice_id, amount)
               VALUES (2, 1, 1, 2, 5)"""
        )
        expect_preflight_failure(
            db, guard_sql, "Cross-school, cross-student, or orphaned"
        )
        db.execute("DELETE FROM payment_allocations WHERE id = 2")

        # Create orphan fixtures only inside this empty disposable database.
        db.execute(
            "ALTER TABLE payment_allocations "
            "DROP CONSTRAINT fk_payment_allocation_payment_school"
        )
        db.execute(
            "ALTER TABLE payment_allocations "
            "DROP CONSTRAINT fk_payment_allocation_invoice_school"
        )
        # The original schema also has single-column FKs. Drop those too,
        # otherwise PostgreSQL correctly rejects the orphan fixture before
        # the proposal's own preflight can be exercised.
        db.execute(
            "ALTER TABLE payment_allocations "
            "DROP CONSTRAINT payment_allocations_payment_id_fkey"
        )
        db.execute(
            "ALTER TABLE payment_allocations "
            "DROP CONSTRAINT payment_allocations_invoice_id_fkey"
        )
        db.execute(
            """INSERT INTO payment_allocations
               (id, school_id, payment_id, invoice_id, amount)
               VALUES (3, 1, 9999, 1, 5)"""
        )
        expect_preflight_failure(
            db, guard_sql, "Cross-school, cross-student, or orphaned"
        )
        db.execute("DELETE FROM payment_allocations WHERE id = 3")

        db.execute(
            """INSERT INTO payment_allocations
               (id, school_id, payment_id, invoice_id, amount)
               VALUES (4, 1, 1, 9999, 5)"""
        )
        expect_preflight_failure(
            db, guard_sql, "Cross-school, cross-student, or orphaned"
        )
        db.execute("DELETE FROM payment_allocations WHERE id = 4")

        # Restore base constraints before the successful migration run.
        db.execute(
            """ALTER TABLE payment_allocations
               ADD CONSTRAINT fk_payment_allocation_payment_school
               FOREIGN KEY (school_id, payment_id)
               REFERENCES payments (school_id, id)"""
        )
        db.execute(
            """ALTER TABLE payment_allocations
               ADD CONSTRAINT fk_payment_allocation_invoice_school
               FOREIGN KEY (school_id, invoice_id)
               REFERENCES invoices (school_id, id)"""
        )
        db.execute(
            """ALTER TABLE payment_allocations
               ADD CONSTRAINT payment_allocations_payment_id_fkey
               FOREIGN KEY (payment_id) REFERENCES payments (id)"""
        )
        db.execute(
            """ALTER TABLE payment_allocations
               ADD CONSTRAINT payment_allocations_invoice_id_fkey
               FOREIGN KEY (invoice_id) REFERENCES invoices (id)"""
        )

        before = financial_snapshot(db)
        db.execute(guard_sql)
        assert financial_snapshot(db) == before, (
            "Successful same-student migration rewrote financial values"
        )
        guard_names = {
            row[0] for row in db.execute(
                "SELECT conname FROM pg_constraint WHERE conname = ANY(%s)",
                (list(GUARD_CONSTRAINTS),),
            ).fetchall()
        }
        assert guard_names == set(GUARD_CONSTRAINTS), (
            f"Guard constraints missing: {set(GUARD_CONSTRAINTS) - guard_names}"
        )

        invalid = (
            (
                "same-school cross-student payment",
                """INSERT INTO payment_allocations
                   (id, school_id, payment_id, invoice_id, amount, student_id)
                   VALUES (10, 1, 1, 2, 1, 1)""",
            ),
            (
                "cross-school payment",
                """INSERT INTO payment_allocations
                   (id, school_id, payment_id, invoice_id, amount, student_id)
                   VALUES (11, 2, 1, 3, 1, 1)""",
            ),
            (
                "cross-school invoice",
                """INSERT INTO payment_allocations
                   (id, school_id, payment_id, invoice_id, amount, student_id)
                   VALUES (12, 1, 1, 3, 1, 1)""",
            ),
        )
        for label, statement in invalid:
            try:
                db.execute(statement)
            except psycopg.errors.IntegrityError:
                db.rollback()
            else:
                raise AssertionError(f"Database unexpectedly accepted {label}")

        # Use a fresh payment/invoice pair: the base migration intentionally
        # enforces one allocation per payment/invoice pair, so reusing (1, 1)
        # would test the older uniqueness guard rather than the new valid path.
        db.execute(
            """INSERT INTO invoices
               (id, school_id, student_id, term_id, invoice_number)
               VALUES (4, 1, 1, 2, 'INV-4')"""
        )
        db.execute(
            """INSERT INTO payments (id, school_id, student_id, amount, reference)
               VALUES (3, 1, 1, 15, 'PAY-3')"""
        )
        db.execute(
            """INSERT INTO payment_allocations
               (id, school_id, payment_id, invoice_id, amount, student_id)
               VALUES (20, 1, 3, 4, 5, 1)"""
        )

    print(
        "PASS: PostgreSQL 17 same-student allocation migration; "
        "cross-student and orphan preflights; rollback preservation; "
        "future composite-FK enforcement"
    )


if __name__ == "__main__":
    run()
