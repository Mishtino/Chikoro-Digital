"""Contract tests for financial allocation trigger constraint diagnostics."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MIGRATION = (
    ROOT
    / "supabase"
    / "proposed_migrations"
    / "20261105_add_financial_uniqueness_backstops.sql"
)


def test_cross_school_payment_and_invoice_errors_name_the_composite_foreign_key():
    sql = " ".join(MIGRATION.read_text(encoding="utf-8").lower().split())

    assert (
        "using errcode = '23503', "
        "constraint = 'fk_payment_allocation_payment_school';"
    ) in sql
    assert (
        "using errcode = '23503', "
        "constraint = 'fk_payment_allocation_invoice_school';"
    ) in sql
    assert "payment_student_id is null or invoice_student_id is null" not in sql
