from pathlib import Path
import re


MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "proposed_migrations"
    / "20261215_create_paynow_attempts_staging.sql"
)


def test_paynow_attempts_enforces_school_and_student_composite_foreign_keys():
    sql = MIGRATION.read_text(encoding="utf-8")

    assert re.search(
        r"FOREIGN\s+KEY\s*\(\s*school_id\s*,\s*student_id\s*\)"
        r"\s*REFERENCES\s+public\.students\s*\(\s*school_id\s*,\s*id\s*\)",
        sql,
        re.IGNORECASE,
    )
    assert re.search(
        r"FOREIGN\s+KEY\s*\(\s*school_id\s*,\s*student_id\s*,\s*invoice_id\s*\)"
        r"\s*REFERENCES\s+public\.invoices\s*\(\s*school_id\s*,\s*student_id\s*,\s*id\s*\)",
        sql,
        re.IGNORECASE,
    )


def test_paynow_invoice_cannot_be_created_without_its_student():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert re.search(
        r"CHECK\s*\(\s*invoice_id\s+IS\s+NULL\s+OR\s+student_id\s+IS\s+NOT\s+NULL\s*\)",
        sql,
        re.IGNORECASE,
    )


def test_paynow_migration_keeps_browser_roles_denied_until_policies_are_reviewed():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert re.search(r"ENABLE\s+ROW\s+LEVEL\s+SECURITY", sql, re.IGNORECASE)
    assert re.search(r"FORCE\s+ROW\s+LEVEL\s+SECURITY", sql, re.IGNORECASE)
    assert not re.search(
        r"GRANT\s+.+?\s+ON\s+(?:TABLE\s+)?public\.paynow_attempts\s+TO\s+"
        r"(?:PUBLIC|anon|authenticated)\b",
        sql,
        re.IGNORECASE | re.DOTALL,
    )
