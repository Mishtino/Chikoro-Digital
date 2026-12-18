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
            rf"alter\\s+table\\s+public\\.{table}\\s+enable\\s+row\\s+level\\s+security",
            sql,
        ), f"{table} must have RLS enabled"

    assert re.search(
        r"revoke\\s+all\\s+on\\s+public\\.classroom_settings\\s*,\\s*"
        r"public\\.classroom_sessions\\s*,\\s*"
        r"public\\.classroom_attendance_events\\s+from\\s+anon\\s*,\\s*authenticated",
        sql,
    ), "browser roles must not receive classroom table privileges"
    assert not re.search(r"^\\s*grant\\b", sql, flags=re.MULTILINE | re.IGNORECASE), (
        "the proposed migration must not grant classroom privileges"
    )


def test_classroom_relationships_are_tenant_bound():
    sql = _sql().lower()
    required_relationships = (
        r"foreign\\s+key\\s*\\(\\s*school_id\\s*,\\s*host_user_id\\s*\\)"
        r"\\s*references\\s+public\\.users\\s*\\(\\s*school_id\\s*,\\s*id\\s*\\)",
        r"foreign\\s+key\\s*\\(\\s*school_id\\s*,\\s*created_by_user_id\\s*\\)"
        r"\\s*references\\s+public\\.users\\s*\\(\\s*school_id\\s*,\\s*id\\s*\\)",
        r"foreign\\s+key\\s*\\(\\s*school_id\\s*,\\s*session_id\\s*\\)"
        r"\\s*references\\s+public\\.classroom_sessions\\s*\\(\\s*school_id\\s*,\\s*id\\s*\\)",
        r"foreign\\s+key\\s*\\(\\s*school_id\\s*,\\s*student_id\\s*\\)"
        r"\\s*references\\s+public\\.students\\s*\\(\\s*school_id\\s*,\\s*id\\s*\\)",
    )
    for relationship in required_relationships:
        assert re.search(relationship, sql), (
            f"missing tenant-bound relationship: {relationship}"
        )


def test_provider_event_identifier_is_idempotent_per_tenant_session():
    sql = _sql().lower()
    assert re.search(
        r"unique\\s*\\(\\s*school_id\\s*,\\s*session_id\\s*,\\s*provider_event_id\\s*\\)",
        sql,
    ), "provider callback retries must be deduplicated per school and session"


def test_classroom_settings_are_disabled_by_default_and_tenant_bound():
    sql = _sql().lower()
    for setting in ("embedded_enabled", "external_enabled", "recordings_enabled"):
        assert re.search(
            rf"{setting}\\s+boolean\\s+not\\s+null\\s+default\\s+false",
            sql,
        ), f"{setting} must fail closed by default"
    assert re.search(
        r"foreign\\s+key\\s*\\(\\s*school_id\\s*,\\s*updated_by_user_id\\s*\\)"
        r"\\s*references\\s+public\\.users\\s*\\(\\s*school_id\\s*,\\s*id\\s*\\)",
        sql,
    ), "settings actor must belong to the same school"


def test_classroom_sessions_enforce_valid_state_and_time_window():
    sql = _sql().lower()
    required_checks = (
        r"check\\s*\\(\\s*mode\\s+in\\s*\\('embedded'\\s*,\\s*'external'\\s*\\)\\s*\\)",
        r"check\\s*\\(\\s*status\\s+in\\s*\\('scheduled'\\s*,\\s*'live'\\s*,\\s*'ended'\\s*,\\s*'cancelled'\\s*\\)\\s*\\)",
        r"check\\s*\\(\\s*starts_at\\s*<\\s*ends_at\\s*\\)",
        r"check\\s*\\(\\s*length\\s*\\(\\s*trim\\s*\\(\\s*class_name\\s*\\)\\s*\\)\\s*>\\s*0\\s*\\)",
    )
    for check in required_checks:
        assert re.search(check, sql), f"missing classroom invariant: {check}"


def test_provider_credentials_are_not_persisted_in_classroom_schema():
    sql = _sql().lower()
    forbidden_columns = (
        "join_token",
        "meeting_password",
        "bearer_token",
        "provider_secret",
        "access_token",
        "refresh_token",
    )
    for column in forbidden_columns:
        assert not re.search(
            rf"^\\s*{column}\\s+[a-z]",
            sql,
            flags=re.MULTILINE,
        ), f"{column} must not be stored in classroom tables"
