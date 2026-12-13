"""Static safety checks for the hosted RLS inventory query."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
AUDIT_SQL = ROOT / "scripts" / "audit_hosted_rls_readiness.sql"


def test_hosted_rls_audit_is_read_only():
    sql = AUDIT_SQL.read_text(encoding="utf-8")
    without_comments = re.sub(r"--[^\n]*", "", sql)
    normalized = without_comments.strip().lower()
    assert normalized.startswith("with public_tables as")
    assert normalized.count(";") == 1

    # SQL privilege names such as 'INSERT' are data arguments, not statements.
    # Remove quoted literals before checking statement-position keywords.
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", normalized)
    forbidden_statement = re.compile(
        r"(?:^|;|\bas\s*\()\s*"
        r"(insert|update|delete|merge|truncate|alter|drop|create|grant|revoke|"
        r"comment|vacuum|analyze|refresh|call|do|copy)\b",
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
        "has_table_privilege('anon'",
        "has_table_privilege('authenticated'",
        "has_table_privilege('service_role'",
        "table_owner",
    ):
        assert required in sql
