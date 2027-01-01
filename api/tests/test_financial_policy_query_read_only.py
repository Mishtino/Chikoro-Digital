"""Read-only contract tests for the hosted financial policy inventory query."""
import importlib.util
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_staging_financial_rls_catalog_policy_contract",
    ROOT / "scripts" / "check_staging_financial_rls_catalog.py",
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def test_policy_inventory_query_is_select_only_and_uses_bound_table_names():
    sql = str(GATE.POLICY_QUERY).lower()

    assert re.match(r"^\s*select\b", sql)
    assert "from pg_policies" in sql
    assert "schemaname = 'public'" in sql
    assert "tablename = any(cast(:table_names as text[]))" in sql

    mutating_statement = re.compile(
        r"\b(insert|update|delete|merge|alter|drop|grant|revoke|truncate|create)\b",
        re.IGNORECASE,
    )
    assert mutating_statement.search(sql) is None
