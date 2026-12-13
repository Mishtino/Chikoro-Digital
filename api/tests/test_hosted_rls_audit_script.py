"""Static safety checks for the hosted RLS inventory query."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
AUDIT_SQL = ROOT / "scripts" / "audit_hosted_rls_readiness.sql"


def test_hosted_rls_audit_is_read_only():
    sql = AUDIT_SQL.read_text(encoding="utf-8")
    normalized = re.sub(r"--[^\n]*", "", sql).strip().lower()
    assert normalized.startswith("with public_tables as")
    assert normalized.count(";") == 1
    forbidden = re.compile(
        r"\b(insert|update|delete|merge|truncate|alter|drop|create|grant|revoke|"
        r"comment|vacuum|analyze|refresh|call|do|copy)\b",
        re.IGNORECASE,
    )
    assert forbidden.search(normalized) is None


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
