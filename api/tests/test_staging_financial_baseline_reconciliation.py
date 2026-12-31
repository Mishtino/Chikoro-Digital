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
    values = sql.split("WITH required_tables(table_name) AS (", 1)[1].split(
        "),", 1
    )[0]
    discovered = set(re.findall(r"\('([a-z_]+)'\)", values))
    assert discovered == required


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
