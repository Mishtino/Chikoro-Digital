import tempfile
import unittest
from pathlib import Path

from scripts.migration_ledger_audit import audit_migration_ledger


PRODUCTION_LEDGER = [
    {"version": "20261104074727", "name": "create_profiles_identity_foundation"},
    {"version": "20261104082848", "name": "lock_down_public_data_api"},
    {"version": "20261104082933", "name": "add_verified_guardian_link_foundation"},
    {"version": "20261104083032", "name": "add_guardian_activation_fields"},
]

STAGING_LEDGER = [
    {"version": "20261118061807", "name": "staging_baseline_schema_from_repo"},
    *PRODUCTION_LEDGER,
]


class MigrationLedgerAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        migrations = self.root / "supabase" / "migrations"
        migrations.mkdir(parents=True)
        for version, name in (
            ("20261104074727", "create_profiles_identity_foundation"),
            ("20261104082848", "lock_down_public_data_api"),
            ("20261104082933", "add_verified_guardian_link_foundation"),
            ("20261104083032", "add_guardian_activation_fields"),
        ):
            (migrations / f"{version}_{name}.sql").write_text("-- fixture\n", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_current_production_ledger_matches_repository(self):
        result = audit_migration_ledger(self.root, PRODUCTION_LEDGER)
        self.assertTrue(result["clean"])
        self.assertEqual(result["pending_repository_versions"], [])
        self.assertEqual(result["unknown_applied_versions"], [])

    def test_current_staging_baseline_requires_explicit_allowlist(self):
        result = audit_migration_ledger(self.root, STAGING_LEDGER)
        self.assertFalse(result["clean"])
        self.assertEqual(result["unknown_applied_versions"], ["20261118061807"])

        acknowledged = audit_migration_ledger(
            self.root, STAGING_LEDGER, allowed_baseline_versions=("20261118061807",)
        )
        self.assertTrue(acknowledged["clean"])
        self.assertEqual(
            acknowledged["allowed_baseline_versions_applied"], ["20261118061807"]
        )

    def test_missing_repository_migration_is_reported_as_pending(self):
        result = audit_migration_ledger(self.root, PRODUCTION_LEDGER[:-1])
        self.assertFalse(result["clean"])
        self.assertEqual(result["pending_repository_versions"], ["20261104083032"])

    def test_duplicate_applied_version_fails_closed(self):
        result = audit_migration_ledger(self.root, PRODUCTION_LEDGER + [PRODUCTION_LEDGER[0]])
        self.assertFalse(result["clean"])
        self.assertEqual(result["duplicate_applied_versions"], ["20261104074727"])

    def test_non_monotonic_ledger_order_fails_closed(self):
        result = audit_migration_ledger(self.root, [PRODUCTION_LEDGER[1], PRODUCTION_LEDGER[0]])
        self.assertFalse(result["clean"])
        self.assertFalse(result["applied_order_is_monotonic"])

    def test_invalid_migration_version_is_rejected(self):
        with self.assertRaises(ValueError):
            audit_migration_ledger(self.root, [{"version": "not-a-version"}])

    def test_duplicate_repository_versions_are_rejected(self):
        migrations = self.root / "supabase" / "migrations"
        (migrations / "20261104074727_duplicate.sql").write_text("-- duplicate\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate repository migration versions"):
            audit_migration_ledger(self.root, PRODUCTION_LEDGER)


if __name__ == "__main__":
    unittest.main()
