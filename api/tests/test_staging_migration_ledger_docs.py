from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_staging_baseline_is_documented_separately_from_canonical_chain():
    migrations = ROOT / "supabase" / "migrations"
    names = {path.name for path in migrations.glob("*.sql")}
    assert "20261118061807_staging_baseline_schema_from_repo.sql" not in names
    assert len(names) == 4

    reconciliation = (
        ROOT / "docs" / "STAGING_MIGRATION_LEDGER_RECONCILIATION.md"
    ).read_text(encoding="utf-8")
    assert "20261118061807" in reconciliation
    assert "staging_baseline_schema_from_repo" in reconciliation
    assert "must not be silently copied into the canonical production migration chain" in reconciliation
    assert "Do not insert, delete, rename, or edit migration-history rows" in reconciliation
