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


def test_paynow_migration_creates_unique_index_targets_before_composite_foreign_keys():
    sql = MIGRATION.read_text(encoding="utf-8")

    required_indexes = (
        (
            r"CREATE\s+UNIQUE\s+INDEX\s+ux_students_school_id_id"
            r"\s+ON\s+public\.students\s*\(\s*school_id\s*,\s*id\s*\)"
        ),
        (
            r"CREATE\s+UNIQUE\s+INDEX\s+ux_invoices_school_student_id"
            r"\s+ON\s+public\.invoices\s*\(\s*school_id\s*,"
            r"\s*student_id\s*,\s*id\s*\)"
        ),
    )

    table_creation = re.search(r"CREATE\s+TABLE\s+public\.paynow_attempts", sql, re.IGNORECASE)
    assert table_creation, "Paynow attempts table definition is missing"

    for pattern in required_indexes:
        match = re.search(pattern, sql, re.IGNORECASE)
        assert match, f"Missing composite unique index required by a Paynow foreign key: {pattern}"
        assert match.start() < table_creation.start(), (
            "Composite unique index must exist before PostgreSQL creates the referencing foreign key"
        )


def test_paynow_rehearsal_pairs_composite_foreign_key_columns_by_ordinal():
    rehearsal = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "rehearse_financial_migration.py"
    ).read_text(encoding="utf-8")

    assert "unnest(fk.conkey)" in rehearsal
    assert "unnest(fk.confkey)" in rehearsal
    assert "WITH ORDINALITY" in rehearsal
    assert "target_key.position = source_key.position" in rehearsal
    assert '("school_id", "students", "school_id")' in rehearsal
    assert '("student_id", "students", "id")' in rehearsal
    assert '("school_id", "invoices", "school_id")' in rehearsal
    assert '("student_id", "invoices", "student_id")' in rehearsal
    assert '("invoice_id", "invoices", "id")' in rehearsal

    # Both baseline and post-migration checks must use ordinal-aware catalog
    # inspection; the baseline contract must not demand migration-only keys.
    assert rehearsal.count("WITH ORDINALITY") >= 2
    assert '("school_id", "schools", "id")' in rehearsal
    assert 'expected_baseline_paynow_foreign_keys = {' in rehearsal
    assert 'expected_repaired_paynow_foreign_keys = {' in rehearsal
    assert 'repaired_foreign_keys != expected_repaired_paynow_foreign_keys' in rehearsal
    assert 'actual_paynow_foreign_keys != expected_baseline_paynow_foreign_keys' in rehearsal
    assert "information_schema.constraint_column_usage" not in rehearsal
