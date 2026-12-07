from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

CANONICAL_MIGRATIONS = {
    "20261104074727_create_profiles_identity_foundation.sql",
    "20261104082848_lock_down_public_data_api.sql",
    "20261104082933_add_verified_guardian_link_foundation.sql",
    "20261104083032_add_guardian_activation_fields.sql",
}


def test_staging_baseline_is_documented_separately_from_canonical_chain():
    migrations = ROOT / "supabase" / "migrations"
    names = {path.name for path in migrations.glob("*.sql")}
    assert CANONICAL_MIGRATIONS <= names
    assert "20261118061807_staging_baseline_schema_from_repo.sql" not in names

    reconciliation = (
        ROOT / "docs" / "STAGING_MIGRATION_LEDGER_RECONCILIATION.md"
    ).read_text(encoding="utf-8")
    assert "20261118061807" in reconciliation
    assert "staging_baseline_schema_from_repo" in reconciliation
    assert "must not be silently copied into the canonical production migration chain" in reconciliation
    assert "Do not insert, delete, rename, or edit migration-history rows" in reconciliation

    for filename in CANONICAL_MIGRATIONS:
        version, migration_name = filename.removesuffix(".sql").split("_", 1)
        assert f"`{version}`" in reconciliation
        assert f"`{migration_name}`" in reconciliation
