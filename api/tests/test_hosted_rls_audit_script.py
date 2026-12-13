"""Static safety checks for the hosted RLS inventory query."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
AUDIT_SQL = ROOT / "scripts" / "audit_hosted_rls_readiness.sql"


def test_hosted_rls_audit_is_read_only():
    sql = AUDIT_SQL.read_text(encoding="utf-8")
    without_comments = re.sub(r"--[^\\n]*", "", sql)
    normalized = without_comments.strip().lower()
    assert normalized.startswith("with public_tables as")
    assert normalized.count(";") == 1

    # SQL privilege names are string literals, not executable statements.
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", normalized)
    forbidden_statement = re.compile(
        r"(?:^|;|\\bas\\s*\\()\\s*"
        r"(insert|update|delete|merge|truncate|alter|drop|create|grant|revoke|"
        r"comment|vacuum|analyze|refresh|call|do|copy)\\b",
        re.IGNORECASE,
    )
    assert forbidden_statement.search(without_literals) is None


def test_hosted_rls_audit_reports_tenant_security_controls():
    sql = AUDIT_SQL.read_text(encoding="utf-8").lower()
    for required in (
        "relrowsecurity",
        "relforcerowsecurity",
        "pg_policies",
        "policy_count",
        "table_owner",
    ):
        assert required in sql


def test_hosted_rls_audit_checks_all_table_privilege_classes():
    sql = AUDIT_SQL.read_text(encoding="utf-8").lower()
    for role in ("anon", "authenticated", "service_role"):
        for privilege in ("select", "insert", "update", "delete"):
            assert (
                f"has_table_privilege('{role}'" in sql
                and f"'{privilege}')" in sql
            ), f"missing {privilege} privilege audit for {role}"
