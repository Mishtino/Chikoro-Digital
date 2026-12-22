"""Static release contract for the private Auth profile bootstrap trigger."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MIGRATION = (
    ROOT
    / "supabase"
    / "proposed_migrations"
    / "20261222_harden_profile_bootstrap_trigger_search_path.sql"
)


def test_profile_bootstrap_trigger_uses_catalog_only_search_path():
    sql = MIGRATION.read_text(encoding="utf-8").lower()
    # Ignore leading SQL comments when checking transaction boundaries.
    executable_sql = "\n".join(
        line for line in sql.splitlines() if not line.lstrip().startswith("--")
    ).strip()

    assert executable_sql.startswith("begin;")
    assert executable_sql.endswith("commit;")
    assert (
        "alter function private.handle_new_auth_user() "
        "set search_path = pg_catalog;"
    ) in " ".join(sql.split())
    assert "search_path = pg_catalog, public" not in sql


def test_profile_bootstrap_trigger_is_not_browser_executable():
    sql = " ".join(MIGRATION.read_text(encoding="utf-8").lower().split())

    assert (
        "revoke all on function private.handle_new_auth_user() "
        "from public, anon, authenticated;"
    ) in sql


def test_private_schema_remains_unavailable_to_browser_roles():
    sql = " ".join(MIGRATION.read_text(encoding="utf-8").lower().split())

    assert (
        "revoke all on schema private from public, anon, authenticated;"
    ) in sql
