"""Exercise the proposed same-learner allocation triggers on isolated PostgreSQL 17.

Run only after rehearse_financial_migration.py has populated the disposable CI DB.
The local target guard and an independent opt-in are mandatory.
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg

from local_db_guard import validate_database_url

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "supabase" / "proposed_migrations" / "20261211_guard_financial_allocation_student_integrity.sql"


def expect_check_violation(db, statement: str, params: dict, label: str) -> None:
    try:
        with db.transaction():
            db.execute(statement, params)
    except psycopg.errors.CheckViolation as exc:
        if exc.sqlstate != "23514":
            raise AssertionError(f"{label}: expected SQLSTATE 23514, got {exc.sqlstate}") from exc
    else:
        raise AssertionError(f"Database unexpectedly accepted {label}")


def run() -> None:
    url = os.environ.get("DATABASE_URL", "")
    allowed, reason = validate_database_url(url)
    if not allowed:
        raise RuntimeError(f"Unsafe allocation-guard rehearsal target: {reason}")
    if os.environ.get("CHIKORO_REHEARSAL_ALLOCATION_GUARD") != "yes":
        raise RuntimeError("Explicit CHIKORO_REHEARSAL_ALLOCATION_GUARD=yes required")
    if not MIGRATION.is_file():
        raise RuntimeError("Proposed allocation guard migration is missing")

    with psycopg.connect(url, autocommit=True) as db:
        # This script depends on the preceding financial migration rehearsal's
        # deterministic synthetic fixtures; fail closed if they are absent.
        fixtures = db.execute("""
            SELECT
              (SELECT count(*) FROM public.payments WHERE id IN (20,21,22)),
              (SELECT count(*) FROM public.invoices WHERE id IN (1,2,3)),
              (SELECT count(*) FROM public.payment_allocations WHERE id = 10)
        """).fetchone()
        if fixtures != (3, 3, 1):
            raise RuntimeError(f"Expected isolated financial rehearsal fixtures, got {fixtures}")
        if db.execute("""
            SELECT to_regprocedure('public.chikoro_assert_allocation_student_match()')
        """).fetchone()[0] is not None:
            raise RuntimeError("Allocation guard already installed; use a fresh disposable database")

        db.execute(MIGRATION.read_text(encoding="utf-8"))

        trigger_count = db.execute("""
            SELECT count(*) FROM pg_trigger
             WHERE NOT tgisinternal
               AND tgname IN (
                 'trg_payment_allocation_student_match',
                 'trg_payment_learner_reassignment_guard',
                 'trg_invoice_learner_reassignment_guard'
               )
        """).fetchone()[0]
        if trigger_count != 3:
            raise AssertionError(f"Expected three allocation integrity triggers, found {trigger_count}")

        # All behavioural fixtures are enclosed in one transaction and rolled
        # back, leaving only the trigger DDL in this disposable CI database.
        with db.transaction():
            db.execute("""
                INSERT INTO public.payment_allocations
                    (id, school_id, payment_id, invoice_id, amount)
                VALUES (900, 1, 21, 1, 5)
            """)
            db.execute("""
                UPDATE public.payment_allocations
                   SET amount = 6
                 WHERE id = 900
            """)

            expect_check_violation(
                db,
                """INSERT INTO public.payment_allocations
                     (id, school_id, payment_id, invoice_id, amount)
                   VALUES (901, 1, 21, 2, 5)""",
                {},
                "same-school cross-learner allocation",
            )
            expect_check_violation(
                db,
                """INSERT INTO public.payment_allocations
                     (id, school_id, payment_id, invoice_id, amount)
                   VALUES (902, 2, 21, 3, 5)""",
                {},
                "cross-school allocation",
            )
            expect_check_violation(
                db,
                "UPDATE public.payment_allocations SET invoice_id = 2 WHERE id = 900",
                {},
                "allocation reassignment to another learner",
            )
            expect_check_violation(
                db,
                "UPDATE public.payments SET student_id = 2 WHERE id = 21",
                {},
                "payment learner reassignment after allocation",
            )
            expect_check_violation(
                db,
                "UPDATE public.invoices SET student_id = 2 WHERE id = 1",
                {},
                "invoice learner reassignment after allocation",
            )

    print(
        "PASS: PostgreSQL 17 allocation guard rehearsal; valid same-learner allocation "
        "accepted; cross-learner, cross-school and allocated-parent reassignment rejected"
    )


if __name__ == "__main__":
    run()
