"""Regression tests for the strict local-only database tooling guard."""
import importlib.util
from pathlib import Path

_MODULE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local_db_guard.py"
_SPEC = importlib.util.spec_from_file_location("local_db_guard", _MODULE_PATH)
assert _SPEC and _SPEC.loader
local_db_guard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(local_db_guard)


def test_accepts_only_the_expected_local_rehearsal_target():
    allowed, message = local_db_guard.validate_database_url(
        "postgresql://chikoro:secret@127.0.0.1:55432/chikoro_local"
    )
    assert allowed is True
    assert "Local Chikoro PostgreSQL" in message


def test_rejects_cloud_database_hosts():
    for host in (
        "db.example.supabase.co",
        "ep-example.eu-central-1.aws.neon.tech",
        "10.0.0.12",
    ):
        allowed, message = local_db_guard.validate_database_url(
            f"postgresql://user:secret@{host}:55432/chikoro_local"
        )
        assert allowed is False
        assert "non-local" in message


def test_rejects_libpq_query_parameter_host_overrides():
    allowed, message = local_db_guard.validate_database_url(
        "postgresql://user:secret@localhost:55432/chikoro_local?host=db.example.supabase.co"
    )
    assert allowed is False
    assert "Query parameters" in message


def test_rejects_uri_fragments_and_wrong_database_or_port():
    cases = (
        "postgresql://user:secret@localhost:55432/chikoro_local#remote",
        "postgresql://user:secret@localhost:5432/chikoro_local",
        "postgresql://user:secret@localhost:55432/postgres",
    )
    for url in cases:
        allowed, _ = local_db_guard.validate_database_url(url)
        assert allowed is False


def test_rejects_missing_and_malformed_urls():
    for url in ("", "not-a-database-url", "postgresql://localhost:notaport/chikoro_local"):
        allowed, _ = local_db_guard.validate_database_url(url)
        assert allowed is False
