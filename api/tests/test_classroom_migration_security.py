"""Static security contract for the proposed classroom migration.

These checks do not replace PostgreSQL rehearsal. They prevent accidental
removal of the migration's tenant-bound constraints and browser-role lockdown.
"""
from pathlib import Path
import re


MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "proposed_migrations"
    / "20261110_add_virtual_classroom_foundation.sql"
)


def _sql() -> str:
    return MIGRATION.read_text(encoding="utf-8")


def test_classroom_tables_enable_rls_and_revoke_browser_roles():
    sql = _sql().lower()
    for table in (
        "classroom_settings",
        "classroom_sessions",
        "classroom_attendance_events",
    ):
        assert re.search(
            rf"alter\s+table\s+public\.{table}\s+enable\s+row\s+level\s+security",
            sql,
        ), f"{table} must have RLS enabled"

    assert re.search(
        r"revoke\s+all\s+on\s+public\.classroom_settings\s*,\s*"
        r"public\.classroom_sessions\s*,\s*"
        r"public\.classroom_attendance_events\s+from\s+anon\s*,\s*authenticated",
        sql,
    ), "browser roles must not receive classroom table privileges"
    assert not re.search(r"^\s*grant\b", sql, flags=re.MULTILINE | re.IGNORECASE), (
        "the proposed migration must not grant classroom privileges"
    )


def test_classroom_relationships_are_tenant_bound():
    sql = _sql().lower()
    required_relationships = (
        r"foreign\s+key\s*\(\s*school_id\s*,\s*host_user_id\s*\)"
        r"\s*references\s+public\.users\s*\(\s*school_id\s*,\s*id\s*\)",
        r"foreign\s+key\s*\(\s*school_id\s*,\s*created_by_user_id\s*\)"
        r"\s*references\s+public\.users\s*\(\s*school_id\s*,\s*id\s*\)",
        r"foreign\s+key\s*\(\s*school_id\s*,\s*session_id\s*\)"
        r"\s*references\s+public\.classroom_sessions\s*\(\s*school_id\s*,\s*id\s*\)",
        r"foreign\s+key\s*\(\s*school_id\s*,\s*student_id\s*\)"
        r"\s*references\s+public\.students\s*\(\s*school_id\s*,\s*id\s*\)",
    )
    for relationship in required_relationships:
        assert re.search(relationship, sql), (
            f"missing tenant-bound relationship: {relationship}"
        )


def test_provider_event_identifier_is_idempotent_per_tenant_session():
    sql = _sql().lower()
    assert re.search(
        r"unique\s*\(\s*school_id\s*,\s*session_id\s*,\s*provider_event_id\s*\)",
        sql,
    ), "provider callback retries must be deduplicated per school and session"
