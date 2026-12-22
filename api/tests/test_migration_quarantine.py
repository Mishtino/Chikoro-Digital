"""Keep proposed migrations quarantined until staging and release approval.

These checks are static safety gates, not a substitute for running SQL against
an isolated PostgreSQL staging clone.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT / "supabase" / "migrations"
PROPOSED = ROOT / "supabase" / "proposed_migrations"
PAYNOW_PREFLIGHT = ROOT / "supabase" / "rehearsal" / "paynow_baseline_inventory.sql"
ROLE_AUDIT = ROOT / "supabase" / "rehearsal" / "runtime_role_membership_audit.sql"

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


def test_paynow_baseline_inventory_is_catalog_only_and_covers_tenant_gates():
    sql = PAYNOW_PREFLIGHT.read_text(encoding="utf-8")
    uncommented = "\n".join(
        line for line in sql.splitlines() if not line.lstrip().startswith("--")
    )
    lowered = uncommented.lower()

    assert lowered.lstrip().startswith("with target_relations as")
    assert "to_regclass" in lowered
    assert "pg_constraint" in lowered
    assert "information_schema.columns" in lowered
    assert "pg_index" in lowered
    assert "relrowsecurity" in lowered
    assert "relforcerowsecurity" in lowered
    assert "has_table_privilege" in lowered
    for relation in (
        "public.paynow_attempts",
        "public.payments",
        "public.payment_allocations",
        "public.invoices",
        "public.students",
    ):
        assert relation in lowered

    mutating_statement = re.compile(
        r"(?im)^\s*(insert|update|delete|merge|alter|drop|create|grant|revoke|truncate|vacuum|call)\b"
    )
    assert not mutating_statement.search(uncommented)
    assert lowered.rstrip().endswith(";")


def test_runtime_role_membership_audit_covers_transitive_escalation_read_only():
    audit = ROLE_AUDIT.read_text(encoding="utf-8")
    lowered = audit.lower()

    assert lowered.startswith("-- read-only")
    assert "begin read only;" in lowered
    assert "rollback;" in lowered
    assert "pg_roles" in lowered
    assert "pg_auth_members" in lowered
    assert "with recursive membership_path" in lowered
    assert "membership.roleid = any(path.role_path)" in lowered
    assert "path.depth + 1" in lowered
    assert "inherit_option" in lowered
    assert "set_option" in lowered
    assert "admin_option" in lowered
    for attribute in (
        "rolcanlogin",
        "rolsuper",
        "rolcreaterole",
        "rolcreatedb",
        "rolinherit",
        "rolbypassrls",
        "rolreplication",
    ):
        assert attribute in lowered

    for role in ("chikoro_runtime", "chikoro_login"):
        assert role in lowered

    uncommented = "\n".join(
        line for line in audit.splitlines() if not line.lstrip().startswith("--")
    )
    mutating_statement = re.compile(
        r"(?im)^\s*(insert|update|delete|merge|alter|drop|create|grant|revoke|truncate|vacuum|call)\b"
    )
    assert not mutating_statement.search(uncommented)


def test_rls_zero_policy_audit_is_read_only_and_scoped_to_public_tables():
    audit_path = ROOT / "supabase" / "rehearsal" / "rls_enabled_no_policy_audit.sql"
    sql = audit_path.read_text(encoding="utf-8")
    lowered = sql.lower()

    assert "begin read only;" in lowered
    assert "rollback;" in lowered
    assert "pg_policy" in lowered
    assert "relrowsecurity" in lowered
    assert "relforcerowsecurity" in lowered
    assert "has_table_privilege" in lowered
    assert "n.nspname = 'public'" in lowered
    assert "c.relkind in ('r', 'p')" in lowered
    assert "having count(p.polname) = 0" in lowered

    uncommented = "\\n".join(
        line for line in sql.splitlines() if not line.lstrip().startswith("--")
    )
    mutating_statement = re.compile(
        r"(?im)^\\s*(insert|update|delete|merge|alter|drop|create|grant|revoke|truncate|vacuum|call)\\b"
    )
    assert not mutating_statement.search(uncommented)
