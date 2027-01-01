"""Contract tests for the read-only staging financial baseline query."""

import re
from pathlib import Path


SQL_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "diagnostics"
    / "staging_financial_baseline_reconciliation.sql"
)


def load_sql() -> str:
    return SQL_PATH.read_text(encoding="utf-8")


def extract_required_tables(sql: str) -> set[str]:
    """Extract the complete VALUES list, not just its first tuple."""
    match = re.search(
        r"WITH\s+required_tables\s*\(\s*table_name\s*\)"
        r"\s+AS\s*\(\s*VALUES(?P<values>.*?)"
        r"\n\),\s*table_inventory\s+AS\s*\(",
        sql,
        re.IGNORECASE | re.DOTALL,
    )
    if match is None:
        raise AssertionError("required_tables VALUES block not found")
    return set(re.findall(r"\('([a-z_]+)'\)", match.group("values")))


def test_baseline_inventory_covers_all_financial_relations() -> None:
    sql = load_sql()
    required = {
        "invoices",
        "invoice_lines",
        "payments",
        "payment_allocations",
        "receipts",
        "paynow_attempts",
    }
    assert extract_required_tables(sql) == required


def test_baseline_inventory_parser_fails_closed_when_cte_is_missing() -> None:
    try:
        extract_required_tables("SELECT 'invoices';")
    except AssertionError as exc:
        assert str(exc) == "required_tables VALUES block not found"
    else:
        raise AssertionError("missing required_tables CTE must fail closed")


def test_baseline_reports_applied_supabase_migration_ledger() -> None:
    sql = load_sql()
    assert "supabase_migrations.schema_migrations" in sql
    assert "count(*)::integer AS migration_count" in sql
    assert "string_agg(version || ':' || name" in sql


def test_baseline_query_contains_no_mutating_statements() -> None:
    sql_without_comments = re.sub(r"--[^\n]*", "", load_sql())
    mutating = re.compile(
        r"\b(CREATE|ALTER|GRANT|REVOKE|INSERT|UPDATE|DELETE|DROP|TRUNCATE)\b",
        re.IGNORECASE,
    )
    assert mutating.search(sql_without_comments) is None
    assert sql_without_comments.lstrip().upper().startswith("WITH ")
