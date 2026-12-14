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
    "20261105_add_profiles_platform_role_allowlist.sql",
    "20261105_add_timetable_entries.sql",
    "20261105_add_parent_teacher_messaging.sql",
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


def test_same_student_preflight_checks_each_ownership_edge_null_safely():
    sql = (
        PROPOSED / "20261214_add_same_student_payment_allocation_guard.sql"
    ).read_text(encoding="utf-8").lower()
    preflight_start = sql.index("-- left join is essential")
    preflight_end = sql.index("    end if;", preflight_start)
    preflight = sql[preflight_start:preflight_end]

    # Both referenced rows must exist; then all three ownership dimensions
    # must match. IS DISTINCT FROM treats NULL as a mismatch, unlike <>.
    required_predicates = (
        "where p.id is null",
        "or i.id is null",
        "pa.school_id is distinct from p.school_id",
        "pa.school_id is distinct from i.school_id",
        "p.student_id is distinct from i.student_id",
    )
    for predicate in required_predicates:
        assert predicate in preflight, predicate

    assert "pa.school_id <> p.school_id" not in preflight
    assert "pa.school_id <> i.school_id" not in preflight
    assert "p.student_id <> i.student_id" not in preflight
