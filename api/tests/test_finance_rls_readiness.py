from pathlib import Path

from app.finance_rls_readiness import (
    FINANCIAL_TABLES,
    REQUIRED_RUNTIME_ROLE,
    evaluate_finance_rls_catalog,
    validate_staging_database_url,
)
from scripts.audit_finance_rls_readiness import ROLE_AUDIT_SQL


def catalog_rows(*, policies=1, enabled=True, forced=True):
    return [
        {"table_name": table, "rls_enabled": enabled, "rls_forced": forced, "policy_count": policies}
        for table in FINANCIAL_TABLES
    ]


def runtime_role_rows(*, superuser=False, bypassrls=False, canlogin=True,
                      member_of_superuser_role=False, member_of_bypassrls_role=False):
    return [{
        "rolname": REQUIRED_RUNTIME_ROLE,
        "rolsuper": superuser,
        "rolbypassrls": bypassrls,
        "rolcanlogin": canlogin,
        "member_of_superuser_role": member_of_superuser_role,
        "member_of_bypassrls_role": member_of_bypassrls_role,
    }]


def test_audit_accepts_financial_rls_only_after_tenant_scope_verification():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(),
    )
    assert report["ready"] is True
    assert report["blocking_findings"] == []
    assert report["warnings"] == []
    assert report["tenant_scope_verified"] is True
    assert report["runtime_role"] == {
        "name": REQUIRED_RUNTIME_ROLE, "present": True, "superuser": False,
        "bypass_rls": False, "can_login": True,
        "member_of_superuser_role": False, "member_of_bypassrls_role": False,
    }


def test_policy_presence_alone_does_not_prove_tenant_isolation():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, role_rows=runtime_role_rows()
    )
    assert report["ready"] is False
    assert any("policy presence is not proof" in item for item in report["blocking_findings"])
    assert report["tenant_scope_verified"] is False


def test_audit_blocks_when_any_financial_table_has_no_policy():
    rows = catalog_rows()
    rows[2]["policy_count"] = 0
    report = evaluate_finance_rls_catalog(
        rows, allocation_has_student_id=False, role_rows=runtime_role_rows()
    )
    assert report["ready"] is False
    assert "No RLS policies exist on payment_allocations" in report["blocking_findings"]
    assert any("no student_id column" in warning for warning in report["warnings"])


def test_audit_blocks_when_rls_is_disabled():
    report = evaluate_finance_rls_catalog(
        catalog_rows(enabled=False), allocation_has_student_id=True,
        role_rows=runtime_role_rows(),
    )
    assert report["ready"] is False
    assert len(report["blocking_findings"]) == len(FINANCIAL_TABLES) + 1


def test_audit_blocks_when_force_rls_is_not_enabled():
    report = evaluate_finance_rls_catalog(
        catalog_rows(forced=False), allocation_has_student_id=True,
        tenant_scope_verified=True, role_rows=runtime_role_rows(),
    )
    assert report["ready"] is False
    assert report["blocking_findings"] == [
        f"FORCE ROW LEVEL SECURITY is not enabled on {table}"
        for table in FINANCIAL_TABLES
    ]


def test_audit_accepts_force_rls_on_every_financial_table():
    report = evaluate_finance_rls_catalog(
        catalog_rows(forced=True), allocation_has_student_id=True,
        tenant_scope_verified=True, role_rows=runtime_role_rows(),
    )
    assert report["ready"] is True
    assert report["blocking_findings"] == []


def test_audit_blocks_missing_financial_table():
    report = evaluate_finance_rls_catalog(
        catalog_rows()[:-1], allocation_has_student_id=False, role_rows=runtime_role_rows()
    )
    assert report["ready"] is False
    assert "Missing financial table: payment_allocations" in report["blocking_findings"]


def test_audit_blocks_when_restricted_runtime_role_is_missing():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True, role_rows=()
    )
    assert report["ready"] is False
    assert f"Required restricted runtime role is missing: {REQUIRED_RUNTIME_ROLE}" in report["blocking_findings"]


def test_audit_blocks_runtime_role_that_bypasses_rls():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(bypassrls=True),
    )
    assert report["ready"] is False
    assert f"Runtime role {REQUIRED_RUNTIME_ROLE} must not bypass RLS" in report["blocking_findings"]


def test_audit_blocks_runtime_role_that_is_superuser():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(superuser=True),
    )
    assert report["ready"] is False
    assert f"Runtime role {REQUIRED_RUNTIME_ROLE} must not be a superuser" in report["blocking_findings"]


def test_audit_blocks_runtime_role_that_cannot_login():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(canlogin=False),
    )
    assert report["ready"] is False
    assert f"Runtime role {REQUIRED_RUNTIME_ROLE} must support login" in report["blocking_findings"]


def test_audit_blocks_indirect_membership_in_superuser_role():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(member_of_superuser_role=True),
    )
    assert report["ready"] is False
    assert any("inherit membership in a superuser role" in item for item in report["blocking_findings"])


def test_audit_blocks_indirect_membership_in_bypassrls_role():
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=runtime_role_rows(member_of_bypassrls_role=True),
    )
    assert report["ready"] is False
    assert any("inherit membership in a BYPASSRLS role" in item for item in report["blocking_findings"])


def test_role_audit_sql_checks_transitive_membership_of_elevated_roles():
    assert "pg_has_role" in ROLE_AUDIT_SQL
    assert "rolsuper" in ROLE_AUDIT_SQL
    assert "rolbypassrls" in ROLE_AUDIT_SQL
    assert "member_of_superuser_role" in ROLE_AUDIT_SQL
    assert "member_of_bypassrls_role" in ROLE_AUDIT_SQL


def test_target_guard_requires_explicit_opt_in_and_exact_staging_host():
    valid = "postgresql://audit_user:secret@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
    validate_staging_database_url(valid, "yes")


def test_target_guard_rejects_missing_opt_in():
    valid = "postgresql://audit_user:secret@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
    try:
        validate_staging_database_url(valid, "")
    except ValueError as exc:
        assert "CHIKORO_STAGING_RLS_AUDIT=yes" in str(exc)
    else:
        raise AssertionError("Audit must require explicit staging opt-in")


def test_target_guard_rejects_production_or_unknown_database_host():
    production = "postgresql://audit_user:secret@db.xivzduvqpuqbecskxaoj.supabase.co:5432/postgres?sslmode=require"
    try:
        validate_staging_database_url(production, "yes")
    except ValueError as exc:
        assert "outside the designated Chikoro staging project" in str(exc)
    else:
        raise AssertionError("Audit must refuse production database hosts")


def test_target_guard_requires_tls():
    insecure = "postgresql://audit_user:secret@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres"
    try:
        validate_staging_database_url(insecure, "yes")
    except ValueError as exc:
        assert "TLS" in str(exc)
    else:
        raise AssertionError("Audit must refuse non-TLS database URLs")


def test_audit_fails_closed_when_runtime_role_privilege_metadata_is_missing():
    role = runtime_role_rows()[0]
    del role["rolbypassrls"]
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=[role],
    )
    assert report["ready"] is False
    assert any("unverifiable privilege metadata: rolbypassrls" in item
               for item in report["blocking_findings"])


def test_audit_fails_closed_when_runtime_role_privilege_metadata_is_null():
    role = runtime_role_rows()[0]
    role["member_of_bypassrls_role"] = None
    report = evaluate_finance_rls_catalog(
        catalog_rows(), allocation_has_student_id=True, tenant_scope_verified=True,
        role_rows=[role],
    )
    assert report["ready"] is False
    assert any("unverifiable privilege metadata: member_of_bypassrls_role" in item
               for item in report["blocking_findings"])


def test_staging_acceptance_sql_reports_per_command_policy_coverage():
    sql_path = Path(__file__).resolve().parents[2] / "scripts" / "finance_rls_staging_acceptance.sql"
    sql = sql_path.read_text(encoding="utf-8").lower()
    for table in ("invoices", "payments", "payment_allocations"):
        assert f"('{table}')" in sql
    for command in ("select", "insert", "update", "delete"):
        assert f"('{command}'" in sql
    assert "policy.polcmd::text in (commands.command_code, '*')" in sql
    assert "unnest(policy.polroles) as target_role(role_oid)" in sql
    assert "target_role.role_oid = 0::oid" in sql
    assert "pg_has_role(" in sql
    assert "'member'" in sql
    assert "to_regrole('authenticated')::oid" in sql
    assert "0::oid = any(policy.polroles)" not in sql
    assert "using_expression" in sql
    assert "with_check_expression" in sql
