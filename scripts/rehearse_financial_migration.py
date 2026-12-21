"""Rehearse a proposed financial migration against an EMPTY local PostgreSQL DB.

Only the isolated Chikoro loopback target is accepted. Destructive test fixtures
must never be run against an existing database, staging, or production.
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg

from local_db_guard import validate_database_url

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "db" / "schema.sql"
MIGRATION = ROOT / "supabase" / "proposed_migrations" / "20261105_add_financial_uniqueness_backstops.sql"
PAYNOW_STAGING_MIGRATION = ROOT / "supabase" / "proposed_migrations" / "20261215_create_paynow_attempts_staging.sql"


def run():
    url = os.environ.get("DATABASE_URL", "")
    allowed, reason = validate_database_url(url)
    if not allowed:
        raise RuntimeError(f"Unsafe PostgreSQL rehearsal target: {reason}")

    # A second explicit opt-in protects any existing local development data.
    if os.environ.get("CHIKORO_REHEARSAL_EMPTY_DATABASE") != "yes":
        raise RuntimeError("Set CHIKORO_REHEARSAL_EMPTY_DATABASE=yes for an EMPTY local test database")

    with psycopg.connect(url, autocommit=True) as db:
        non_system = db.execute(
            """SELECT count(*) FROM pg_class c
               JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')"""
        ).fetchone()[0]
        if non_system:
            raise RuntimeError("Refusing rehearsal: public schema is not empty")

        db.execute(SCHEMA.read_text(encoding="utf-8"))

        # The staging baseline is generated from db/schema.sql. Assert that
        # every PaynowAttempt ORM column exists before financial DDL proceeds;
        # this catches a baseline that is missing a production financial table.
        expected_paynow_columns = {
            "id", "school_id", "student_id", "invoice_id", "reference",
            "amount", "currency", "status", "poll_url", "paynow_reference",
            "browser_url", "hash_verified", "created_at", "updated_at",
        }
        actual_paynow_columns = {
            row[0] for row in db.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paynow_attempts'"""
            ).fetchall()
        }
        missing_paynow_columns = expected_paynow_columns - actual_paynow_columns
        if missing_paynow_columns:
            raise AssertionError(
                "Canonical baseline is missing paynow_attempts columns: "
                + ", ".join(sorted(missing_paynow_columns))
            )

        expected_paynow_column_contract = {
            "school_id": ("integer", "NO"),
            "student_id": ("integer", "YES"),
            "invoice_id": ("integer", "YES"),
            "amount": ("numeric", "NO"),
            "currency": ("character varying", "NO"),
            "status": ("character varying", "NO"),
            "hash_verified": ("boolean", "NO"),
            "created_at": ("timestamp with time zone", "NO"),
            "updated_at": ("timestamp with time zone", "NO"),
        }
        actual_paynow_column_contract = {
            row[0]: (row[1], row[2]) for row in db.execute(
                """SELECT column_name, data_type, is_nullable
                   FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paynow_attempts'"""
            ).fetchall()
        }
        for column, expected in expected_paynow_column_contract.items():
            actual = actual_paynow_column_contract.get(column)
            if actual != expected:
                raise AssertionError(
                    f"paynow_attempts.{column} type/nullability mismatch: "
                    f"expected={expected}, actual={actual}"
                )

        expected_paynow_numeric_contract = {"amount": (12, 2)}
        actual_paynow_numeric_contract = {
            row[0]: (row[1], row[2]) for row in db.execute(
                """SELECT column_name, numeric_precision, numeric_scale
                   FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paynow_attempts'
                     AND data_type = 'numeric'"""
            ).fetchall()
        }
        if actual_paynow_numeric_contract != expected_paynow_numeric_contract:
            raise AssertionError(
                "paynow_attempts numeric precision/scale mismatch: "
                f"expected={expected_paynow_numeric_contract}, actual={actual_paynow_numeric_contract}"
            )

        expected_paynow_varchar_lengths = {
            "reference": 120, "currency": 3, "status": 20, "paynow_reference": 120,
        }
        actual_paynow_varchar_lengths = {
            row[0]: row[1] for row in db.execute(
                """SELECT column_name, character_maximum_length
                   FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paynow_attempts'
                     AND data_type = 'character varying'"""
            ).fetchall()
        }
        for column, expected in expected_paynow_varchar_lengths.items():
            actual = actual_paynow_varchar_lengths.get(column)
            if actual != expected:
                raise AssertionError(
                    f"paynow_attempts.{column} length mismatch: expected={expected}, actual={actual}"
                )

        # Verify the relationship and lookup contract as well as column names.
        # Compare complete FK constraints as ordered column tuples. Flattening
        # composite keys into independent triples loses the constraint boundary
        # and can make a partial relationship look equivalent to the intended one.
        # The canonical repository schema is the legacy baseline: it has
        # independent single-column references. The proposed additive staging
        # migration creates the stronger composite tenant references below.
        # Keep these contracts separate so the rehearsal proves the migration
        # actually upgrades the relationships instead of assuming it already did.
        expected_paynow_baseline_foreign_keys = {
            ("schools", ("school_id",), ("id",)),
            ("students", ("student_id",), ("id",)),
            ("invoices", ("invoice_id",), ("id",)),
        }
        expected_paynow_foreign_keys = {
            ("schools", ("school_id",), ("id",)),
            ("students", ("school_id", "student_id"), ("school_id", "id")),
            ("invoices", ("school_id", "student_id", "invoice_id"),
             ("school_id", "student_id", "id")),
        }
        actual_paynow_foreign_keys = {
            (row[0], tuple(row[1]), tuple(row[2]))
            for row in db.execute(
                """SELECT target_relation.relname,
                          array_agg(source_attribute.attname ORDER BY source_key.ordinal_position),
                          array_agg(target_attribute.attname ORDER BY target_key.ordinal_position)
                   FROM pg_constraint constraint_row
                   JOIN pg_class source_relation
                     ON source_relation.oid = constraint_row.conrelid
                   JOIN pg_namespace source_namespace
                     ON source_namespace.oid = source_relation.relnamespace
                   JOIN pg_class target_relation
                     ON target_relation.oid = constraint_row.confrelid
                   JOIN LATERAL unnest(constraint_row.conkey)
                     WITH ORDINALITY AS source_key(attnum, ordinal_position) ON TRUE
                   JOIN LATERAL unnest(constraint_row.confkey)
                     WITH ORDINALITY AS target_key(attnum, ordinal_position)
                     ON target_key.ordinal_position = source_key.ordinal_position
                   JOIN pg_attribute source_attribute
                     ON source_attribute.attrelid = source_relation.oid
                    AND source_attribute.attnum = source_key.attnum
                   JOIN pg_attribute target_attribute
                     ON target_attribute.attrelid = target_relation.oid
                    AND target_attribute.attnum = target_key.attnum
                   WHERE constraint_row.contype = 'f'
                     AND source_namespace.nspname = 'public'
                     AND source_relation.relname = 'paynow_attempts'
                   GROUP BY constraint_row.oid, target_relation.relname"""
            ).fetchall()
        }
        if actual_paynow_foreign_keys != expected_paynow_baseline_foreign_keys:
            raise AssertionError(
                "canonical paynow_attempts baseline foreign-key mismatch: "
                f"missing={expected_paynow_baseline_foreign_keys - actual_paynow_foreign_keys}, "
                f"unexpected={actual_paynow_foreign_keys - expected_paynow_baseline_foreign_keys}"
            )

        # The two composite target indexes are created by the proposed
        # migration, so they must not be required in the canonical baseline.
        expected_paynow_indexes = {
            "ix_paynow_attempts_school_id", "ix_paynow_attempts_student_id",
            "ix_paynow_attempts_invoice_id", "ix_paynow_attempts_reference",
        }
        expected_paynow_repaired_indexes = expected_paynow_indexes | {
            "ux_students_school_id_id", "ux_invoices_school_student_id",
        }
        actual_paynow_indexes = {
            row[0] for row in db.execute(
                """SELECT indexname FROM pg_indexes
                   WHERE schemaname = 'public' AND indexname = ANY(%s)""",
                (list(expected_paynow_indexes),)
            ).fetchall()
        }
        missing_paynow_indexes = expected_paynow_indexes - actual_paynow_indexes
        if missing_paynow_indexes:
            raise AssertionError(
                "paynow_attempts is missing lookup indexes: "
                + ", ".join(sorted(missing_paynow_indexes))
            )

        db.execute("""INSERT INTO schools (id, code, name) VALUES
                      (1, 'S1', 'School One'), (2, 'S2', 'School Two');
                      INSERT INTO students (id, school_id, student_number, first_name, last_name)
                      VALUES (1, 1, 'A', 'A', 'A'), (2, 1, 'B', 'B', 'B'),
                             (3, 2, 'C', 'C', 'C');
                      INSERT INTO terms (id, school_id, name, academic_year)
                      VALUES (1, 1, 'Term 1', '2026');
                      INSERT INTO invoices (id, school_id, student_id, term_id, invoice_number)
                      VALUES (1, 1, 1, 1, 'INV-1'), (2, 1, 2, 1, 'INV-2'),
                             (3, 2, 3, NULL, 'INV-3');
                      INSERT INTO payments (id, school_id, student_id, amount, reference)
                      VALUES (1, 1, 1, 30, 'PAY-1'), (2, 2, 3, 20, 'PAY-2');
                      INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount)
                      VALUES (1, 1, 1, 2, 10);""")

        migration = MIGRATION.read_text(encoding="utf-8")
        expected = (
            "uq_invoice_student_term_per_school", "uq_payment_reference_per_school",
            "uq_payment_allocation_per_invoice", "fk_payment_allocation_payment_school",
            "fk_payment_allocation_invoice_school", "uq_invoice_school_id_id",
            "uq_payment_school_id_id",
        )

        def financial_snapshot():
            # Compare every column, not just row counts: failed DDL must not
            # silently repair, delete or rewrite the conflicting evidence.
            return tuple(db.execute(f"SELECT * FROM public.{table} ORDER BY id").fetchall()
                for table in ("invoices", "payments", "payment_allocations"))

        def expect_preflight_failure(message):
            before = financial_snapshot()
            try:
                db.execute(migration)
            except psycopg.errors.RaiseException as exc:
                assert message in str(exc), str(exc)
                db.rollback()
            else:
                raise AssertionError(f"Migration incorrectly accepted: {message}")
            assert financial_snapshot() == before, "Failed migration altered financial evidence"
            names = db.execute(
                "SELECT conname FROM pg_constraint WHERE conname = ANY(%s)", (list(expected),)
            ).fetchall()
            assert not names, f"Failed preflight left partially applied constraints: {names}"

        expect_preflight_failure("Cross-school or cross-student")
        db.execute("DELETE FROM payment_allocations WHERE id = 1")
        # Each case has its own valid IDs, so the intended preflight rather
        # than an unrelated primary-key violation is what must reject it.
        cases = (
            ("Duplicate learner/term invoices", "invoices",
             "INSERT INTO invoices (id,school_id,student_id,term_id,invoice_number) VALUES (99,1,1,1,'DUP-TERM')"),
            ("Duplicate payment references", "payments",
             "INSERT INTO payments (id,school_id,student_id,amount,reference) VALUES (99,1,1,5,'PAY-1')"),
            ("Duplicate payment/invoice allocation pairs", "payment_allocations",
             "INSERT INTO payment_allocations (id,school_id,payment_id,invoice_id,amount) VALUES (98,1,1,1,5),(99,1,1,1,5)"),
            ("Cross-school or cross-student", "payment_allocations",
             "INSERT INTO payment_allocations (id,school_id,payment_id,invoice_id,amount) VALUES (99,2,1,3,5)"),
            ("Cross-school or cross-student", "payment_allocations",
             "INSERT INTO payment_allocations (id,school_id,payment_id,invoice_id,amount) VALUES (99,1,1,3,5)"),
        )
        for message, table, setup in cases:
            db.execute(setup)
            expect_preflight_failure(message)
            db.execute(f"DELETE FROM public.{table} WHERE id IN (98,99)")

        before = financial_snapshot()
        db.execute(migration)
        assert financial_snapshot() == before, "Successful migration rewrote financial data"
        # The proposal deliberately fails closed on repeat application; verify
        # that this preserves all existing constraints and financial records.
        try:
            db.execute(migration)
        except psycopg.errors.RaiseException as exc:
            assert "already exists; inspect it" in str(exc), str(exc)
            db.rollback()
        else:
            raise AssertionError("Repeated proposal should require inspection")
        assert financial_snapshot() == before
        names = {row[0] for row in db.execute(
            "SELECT conname FROM pg_constraint WHERE conname = ANY(%s)", (list(expected),)
        )}
        assert names == set(expected), f"Missing constraints: {set(expected) - names}"

        # The stronger tenant-aware composite keys replace, rather than merely
        # supplement, the canonical single-column allocation foreign keys.
        legacy_allocation_foreign_keys = {
            "payment_allocations_payment_id_fkey",
            "payment_allocations_invoice_id_fkey",
        }
        remaining_legacy_foreign_keys = {
            row[0] for row in db.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'public.payment_allocations'::regclass AND conname = ANY(%s)",
                (list(legacy_allocation_foreign_keys),),
            )
        }
        assert not remaining_legacy_foreign_keys, (
            "Legacy allocation foreign keys remain alongside tenant-aware keys: "
            f"{remaining_legacy_foreign_keys}"
        )

        # Seed a valid allocation, then verify the uniqueness backstop rejects a repeat.
        db.execute("INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (10, 1, 1, 1, 5)")
        rejected = (
            ("duplicate payment allocation", "uq_payment_allocation_per_invoice", "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (11, 1, 1, 1, 5)"),
            ("duplicate payment reference", "uq_payment_reference_per_school", "INSERT INTO payments (id, school_id, student_id, amount, reference) VALUES (11, 1, 1, 5, 'PAY-1')"),
            ("duplicate learner term invoice", "uq_invoice_student_term_per_school", "INSERT INTO invoices (id, school_id, student_id, term_id, invoice_number) VALUES (11, 1, 1, 1, 'INV-NEW')"),
            ("cross-school payment", "fk_payment_allocation_payment_school", "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (12, 2, 1, 3, 5)"),
            ("cross-school invoice", "fk_payment_allocation_invoice_school", "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (13, 1, 1, 3, 5)"),
            ("missing payment", "fk_payment_allocation_payment_school", "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (15, 1, 999, 1, 5)"),
            ("missing invoice", "fk_payment_allocation_invoice_school", "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) VALUES (16, 1, 1, 999, 5)"),
        )
        for label, constraint, sql in rejected:
            try:
                db.execute(sql)
            except psycopg.errors.IntegrityError as exc:
                db.rollback()
                assert exc.diag.constraint_name == constraint, (
                    f"{label}: expected {constraint}, got {exc.diag.constraint_name}"
                )
            else:
                raise AssertionError(f"Database unexpectedly allowed {label}")


        # School-scoped composite foreign keys alone still permit a payment
        # for one learner to be allocated to another learner in the same school.
        # The migration's trigger must reject that write and protect existing
        # allocations from later payment/invoice learner reassignment.
        def expect_student_match_rejection(label, sql):
            try:
                db.execute(sql)
            except psycopg.errors.CheckViolation as exc:
                db.rollback()
                assert "same student" in str(exc) or "invalidate an existing learner allocation" in str(exc), (
                    f"{label}: unexpected trigger error: {exc}"
                )
            else:
                raise AssertionError(f"Database unexpectedly allowed {label}")

        expect_student_match_rejection(
            "same-school cross-student allocation",
            "INSERT INTO payment_allocations (id, school_id, payment_id, invoice_id, amount) "
            "VALUES (14, 1, 1, 2, 5)",
        )
        expect_student_match_rejection(
            "payment learner reassignment with an existing allocation",
            "UPDATE payments SET student_id = 2 WHERE id = 1",
        )
        expect_student_match_rejection(
            "invoice learner reassignment with an existing allocation",
            "UPDATE invoices SET student_id = 2 WHERE id = 1",
        )

        # References are school-scoped, and NULL references remain repeatable.
        db.execute("""INSERT INTO payments (id, school_id, student_id, amount, reference)
                      VALUES (20, 2, 3, 5, 'PAY-1'), (21, 1, 1, 5, NULL),
                             (22, 1, 1, 5, NULL)""")

        # Rehearse the additive hosted-staging repair on this disposable database.
        # The canonical schema already created the table, so remove only that
        # empty test fixture and prove the proposed migration reconstructs it.
        db.execute("DROP TABLE public.paynow_attempts")
        paynow_migration = PAYNOW_STAGING_MIGRATION.read_text(encoding="utf-8")
        db.execute(paynow_migration)

        # The additive table must not become an RLS-off island in an otherwise
        # locked-down schema. FORCE RLS also protects against accidental owner
        # access; BYPASSRLS roles remain a separately audited exception.
        rls_state = db.execute(
            """SELECT relrowsecurity, relforcerowsecurity
               FROM pg_class WHERE oid = 'public.paynow_attempts'::regclass"""
        ).fetchone()
        assert rls_state == (True, True), f"Paynow table RLS/FORCE RLS mismatch: {rls_state}"

        browser_grants = db.execute(
            """SELECT grantee, privilege_type
               FROM information_schema.table_privileges
               WHERE table_schema = 'public'
                 AND table_name = 'paynow_attempts'
                 AND grantee IN ('PUBLIC', 'anon', 'authenticated')"""
        ).fetchall()
        assert not browser_grants, f"Paynow table exposes browser privileges: {browser_grants}"

        repaired_columns = {
            row[0] for row in db.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'paynow_attempts'"""
            ).fetchall()
        }
        if repaired_columns != expected_paynow_columns:
            raise AssertionError(
                "Paynow staging migration column mismatch: "
                f"missing={expected_paynow_columns - repaired_columns}, "
                f"unexpected={repaired_columns - expected_paynow_columns}"
            )

        # Use the same grouped constraint contract for the post-migration
        # verification as for the canonical baseline. A flattened set of
        # (source column, target table, target column) triples cannot distinguish
        # a composite FK from several independent single-column FKs.
        repaired_foreign_keys = {
            (row[0], tuple(row[1]), tuple(row[2]))
            for row in db.execute(
                """SELECT target_relation.relname,
                          array_agg(source_attribute.attname ORDER BY source_key.ordinal_position),
                          array_agg(target_attribute.attname ORDER BY target_key.ordinal_position)
                   FROM pg_constraint constraint_row
                   JOIN pg_class source_relation
                     ON source_relation.oid = constraint_row.conrelid
                   JOIN pg_namespace source_namespace
                     ON source_namespace.oid = source_relation.relnamespace
                   JOIN pg_class target_relation
                     ON target_relation.oid = constraint_row.confrelid
                   JOIN LATERAL unnest(constraint_row.conkey)
                     WITH ORDINALITY AS source_key(attnum, ordinal_position) ON TRUE
                   JOIN LATERAL unnest(constraint_row.confkey)
                     WITH ORDINALITY AS target_key(attnum, ordinal_position)
                     ON target_key.ordinal_position = source_key.ordinal_position
                   JOIN pg_attribute source_attribute
                     ON source_attribute.attrelid = source_relation.oid
                    AND source_attribute.attnum = source_key.attnum
                   JOIN pg_attribute target_attribute
                     ON target_attribute.attrelid = target_relation.oid
                    AND target_attribute.attnum = target_key.attnum
                   WHERE constraint_row.contype = 'f'
                     AND source_namespace.nspname = 'public'
                     AND source_relation.relname = 'paynow_attempts'
                   GROUP BY constraint_row.oid, target_relation.relname"""
            ).fetchall()
        }
        if repaired_foreign_keys != expected_paynow_foreign_keys:
            raise AssertionError(
                "Paynow staging migration foreign-key mismatch: "
                f"expected={expected_paynow_foreign_keys}, actual={repaired_foreign_keys}"
            )

        repaired_indexes = {
            row[0] for row in db.execute(
                """SELECT indexname FROM pg_indexes
                   WHERE schemaname = 'public' AND indexname = ANY(%s)""",
                (list(expected_paynow_repaired_indexes),)
            ).fetchall()
        }
        if not expected_paynow_repaired_indexes.issubset(repaired_indexes):
            raise AssertionError(
                "Paynow staging migration missing indexes: "
                f"{expected_paynow_repaired_indexes - repaired_indexes}"
            )

        inserted = db.execute(
            """INSERT INTO public.paynow_attempts (school_id, amount)
               VALUES (1, 12.34)
               RETURNING id, amount, currency, status, hash_verified"""
        ).fetchone()
        assert inserted[0] > 0 and str(inserted[1]) == "12.34", inserted
        assert inserted[2:] == ("USD", "created", False), inserted
        sequence = db.execute(
            "SELECT pg_get_serial_sequence('public.paynow_attempts', 'id')"
        ).fetchone()[0]
        assert sequence == "public.paynow_attempts_id_seq", sequence

        before_repeat = db.execute(
            "SELECT id, school_id, amount, currency, status FROM public.paynow_attempts ORDER BY id"
        ).fetchall()
        try:
            db.execute(paynow_migration)
        except psycopg.errors.RaiseException as exc:
            assert "already exists; inspect" in str(exc), str(exc)
            db.rollback()
        else:
            raise AssertionError("Repeated Paynow staging migration should fail closed")
        after_repeat = db.execute(
            "SELECT id, school_id, amount, currency, status FROM public.paynow_attempts ORDER BY id"
        ).fetchall()
        assert after_repeat == before_repeat, "Repeated migration changed Paynow records"

    print("PASS: isolated PostgreSQL financial-migration rehearsal plus Paynow staging repair rehearsal")


if __name__ == "__main__":
    run()
