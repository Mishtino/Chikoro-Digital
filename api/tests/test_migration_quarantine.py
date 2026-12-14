"""Keep proposed migrations quarantined until staging and release approval.

These checks are static safety gates, not a substitute for running SQL against
an isolated PostgreSQL staging clone.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT / "supabase" / "migrations"
PROPOSED = ROOT / "supabase" / "proposed_migrations"

EXPECTED_APPLIED = {
    "20261104074727_create_profiles_identity_foundation.sql",
    "20261104082848_lock_down_public_data_api.sql",
    "20261104082933_add_verified_guardian_link_foundation.sql",
    "20261104083032_add_guardian_activation_fields.sql",
}
STAGING_PROPOSALS = {
    "20261105_add_attendance_registers.sql",
    "20261105_add_class_teacher_assignments.sql",
    "20261105_add_financial_uniqueness_backstops.sql",
    "20261105_add_homework_assignments.sql",
    "20261105_add_parent_teacher_messaging.sql",
    "20261105_add_profiles_platform_role_allowlist.sql",
    "20261105_add_timetable_entries.sql",
    "20261214_add_same_student_payment_allocation_guard.sql",
}


def test_canonical_migration_chain_has_only_reconciled_live_history():
    assert {p.name for p in CANONICAL.glob("*.sql")} == EXPECTED_APPLIED


def test_staging_proposals_are_not_in_canonical_chain():
    assert STAGING_PROPOSALS <= {p.name for p in PROPOSED.glob("*.sql")}
    assert not STAGING_PROPOSALS.intersection({p.name for p in CANONICAL.glob("*.sql")})


def test_staging_proposals_have_explicit_transaction_boundaries():
    for name in sorted(STAGING_PROPOSALS):
        sql = (PROPOSED / name).read_text(encoding="utf-8")
        statements = [
            line.strip().upper()
            for line in sql.splitlines()
            if line.strip() and not line.lstrip().startswith("--")
        ]
        assert statements[0] == "BEGIN;", name
        assert statements[-1] == "COMMIT;", name


def test_financial_migration_rejects_cross_student_allocations():
    sql = (PROPOSED / "20261105_add_financial_uniqueness_backstops.sql").read_text(
        encoding="utf-8"
    ).lower()
    assert "join public.payments p on p.id = pa.payment_id" in sql
    assert "join public.invoices i on i.id = pa.invoice_id" in sql
    assert "pa.school_id <> p.school_id" in sql
    assert "pa.school_id <> i.school_id" in sql
    assert "p.student_id <> i.student_id" in sql
    assert "raise exception 'cross-school or cross-student payment allocations exist" in sql


def test_same_student_allocation_guard_is_staging_only_and_forward_only():
    sql = (
        PROPOSED / "20261214_add_same_student_payment_allocation_guard.sql"
    ).read_text(encoding="utf-8").lower()

    assert "proposed for staging only" in sql
    assert "begin;" in sql
    assert sql.rstrip().endswith("commit;")
    assert "is distinct from" in sql
    assert "left join public.payments p on p.id = pa.payment_id" in sql
    assert "left join public.invoices i on i.id = pa.invoice_id" in sql
    assert "where p.id is null" in sql
    assert "or i.id is null" in sql
    assert "set student_id = p.student_id" in sql
    assert "alter column student_id set not null" in sql
    assert "unique (school_id, student_id, id)" in sql
    assert "foreign key (school_id, student_id, payment_id)" in sql
    assert "foreign key (school_id, student_id, invoice_id)" in sql
    assert "references public.payments (school_id, student_id, id)" in sql
    assert "references public.invoices (school_id, student_id, id)" in sql
    assert "update public.payment_allocations" in sql
    assert "delete from" not in sql
    assert "truncate " not in sql

def test_same_student_rehearsal_positive_fixture_uses_new_unique_pair():
    script = (
        ROOT / "scripts" / "rehearse_same_student_allocation_guard.py"
    ).read_text(encoding="utf-8")

    assert "VALUES (2, 1, 'Term 2', '2026')" in script
    assert "VALUES (4, 1, 1, 2, 'INV-4')" in script
    assert "VALUES (3, 1, 1, 15, 'PAY-3')" in script
    assert "VALUES (20, 1, 3, 4, 5, 1)" in script


def test_same_student_postgres_rehearsal_targets_only_disposable_loopback():
    script = (
        ROOT / "scripts" / "rehearse_same_student_allocation_guard.py"
    ).read_text(encoding="utf-8").lower()

    assert "validate_database_url(url)" in script
    assert 'os.environ.get("chikoro_rehearsal_empty_database") != "yes"' in script
    assert "public schema is not empty" in script
    assert "20261105_add_financial_uniqueness_backstops.sql" in script
    assert "20261214_add_same_student_payment_allocation_guard.sql" in script
    assert "cross-school, cross-student, or orphaned" in script
    assert "payment_allocations_payment_id_fkey" in script
    assert "payment_allocations_invoice_id_fkey" in script
    assert "financial_snapshot(db)" in script
    assert "failed preflight left payment_allocations.student_id behind" in script
    assert "information_schema.columns" in script
    assert "fk_payment_allocation_payment_school_student" in script
    assert "fk_payment_allocation_invoice_school_student" in script
