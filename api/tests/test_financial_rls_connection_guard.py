"""Connection-safety tests for the read-only staging financial RLS gate."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_staging_financial_rls_catalog",
    ROOT / "scripts" / "check_staging_financial_rls_catalog.py",
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def configure_staging(monkeypatch, *, project_ref=None, database_url=None):
    monkeypatch.setenv(
        "CHIKORO_STAGING_PROJECT_REF",
        project_ref if project_ref is not None else GATE.STAGING_PROJECT_REF,
    )
    monkeypatch.setenv(
        "CHIKORO_STAGING_DATABASE_URL",
        database_url
        if database_url is not None
        else f"postgresql://readonly:placeholder@{GATE.STAGING_DB_HOST}:5432/postgres",
    )


def test_connection_guard_rejects_missing_or_wrong_project_reference(monkeypatch):
    configure_staging(monkeypatch, project_ref="wrong-project")
    with pytest.raises(RuntimeError, match="approved staging project"):
        GATE._staging_engine()


def test_connection_guard_rejects_production_or_unapproved_database_host(monkeypatch):
    configure_staging(
        monkeypatch,
        database_url="postgresql://readonly:placeholder@db.xivzduvqpuqbecskxaoj.supabase.co:5432/postgres",
    )
    with pytest.raises(RuntimeError, match="database host"):
        GATE._staging_engine()


def test_connection_guard_rejects_unexpected_database_name(monkeypatch):
    configure_staging(
        monkeypatch,
        database_url=f"postgresql://readonly:placeholder@{GATE.STAGING_DB_HOST}:5432/other",
    )
    with pytest.raises(RuntimeError, match="database name"):
        GATE._staging_engine()


def test_connection_is_created_with_postgres_read_only_default(monkeypatch):
    configure_staging(monkeypatch)
    captured = {}

    def fake_create_engine(url, **kwargs):
        captured["host"] = url.host
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(GATE, "create_engine", fake_create_engine)
    engine = GATE._staging_engine()

    assert engine is not None
    assert captured["host"] == GATE.STAGING_DB_HOST
    assert captured["connect_args"] == {
        "options": "-c default_transaction_read_only=on"
    }
    assert captured["pool_pre_ping"] is True
