import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.migration_ledger_audit import audit_migration_ledger, main


PRODUCTION_LEDGER = [
    {"version": "20261104074727", "name": "create_profiles_identity_foundation"},
    {"version": "20261104082848", "name": "lock_down_public_data_api"},
    {"version": "20261104082933", "name": "add_verified_guardian_link_foundation"},
    {"version": "20261104083032", "name": "add_guardian_activation_fields"},
]

# Read-only snapshot returned by Supabase for Chikoro Digital Staging.
STAGING_LEDGER = [
    {"version": "20261118061807", "name": "staging_baseline_schema_from_repo"},
    {"version": "20261118061814", "name": "create_profiles_identity_foundation"},
    {"version": "20261118061818", "name": "lock_down_public_data_api"},
    {"version": "20261118061823", "name": "add_verified_guardian_link_foundation"},
    {"version": "20261118061827", "name": "add_guardian_activation_fields"},
]

STAGING_VERSION_MAP = {
    "20261118061814": "20261104074727",
    "20261118061818": "20261104082848",
    "20261118061823": "20261104082933",
    "20261118061827": "20261104083032",
}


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

    def test_staging_restamped_versions_require_explicit_mapping_and_baseline(self):
        unconfigured = audit_migration_ledger(self.root, STAGING_LEDGER)
        self.assertFalse(unconfigured["clean"])
        self.assertEqual(
            unconfigured["unknown_applied_versions"],
            [item["version"] for item in STAGING_LEDGER],
        )
        self.assertEqual(unconfigured["pending_repository_versions"], [
            "20261104074727", "20261104082848", "20261104082933", "20261104083032"
        ])

        acknowledged = audit_migration_ledger(
            self.root,
            STAGING_LEDGER,
            allowed_baseline_versions=("20261118061807",),
            version_aliases=STAGING_VERSION_MAP,
        )
        self.assertTrue(acknowledged["clean"])
        self.assertEqual(
            acknowledged["allowed_baseline_versions_applied"], ["20261118061807"]
        )
        self.assertEqual(acknowledged["pending_repository_versions"], [])
        self.assertEqual(len(acknowledged["version_aliases_applied"]), 4)

    def test_missing_repository_migration_is_reported_as_pending(self):
        result = audit_migration_ledger(self.root, PRODUCTION_LEDGER[:-1])
        self.assertFalse(result["clean"])
        self.assertEqual(result["pending_repository_versions"], ["20261104083032"])

    def test_duplicate_applied_version_fails_closed(self):
        result = audit_migration_ledger(self.root, PRODUCTION_LEDGER + [PRODUCTION_LEDGER[0]])
        self.assertFalse(result["clean"])
        self.assertEqual(result["duplicate_applied_versions"], ["20261104074727"])


    def test_applied_migration_name_mismatch_fails_closed(self):
        ledger = [dict(item) for item in PRODUCTION_LEDGER]
        ledger[1]["name"] = "unexpected_migration_name"
        result = audit_migration_ledger(self.root, ledger)
        self.assertFalse(result["clean"])
        self.assertEqual(result["migration_name_mismatches"], [{
            "applied_version": "20261104082848",
            "repository_version": "20261104082848",
            "applied_name": "unexpected_migration_name",
            "repository_name": "lock_down_public_data_api",
        }])

    def test_missing_applied_migration_name_fails_closed(self):
        ledger = [dict(item) for item in PRODUCTION_LEDGER]
        del ledger[2]["name"]
        result = audit_migration_ledger(self.root, ledger)
        self.assertFalse(result["clean"])
        self.assertEqual(result["missing_applied_migration_names"], ["20261104082933"])

    def test_version_only_ledger_entries_remain_supported(self):
        result = audit_migration_ledger(
            self.root, [item["version"] for item in PRODUCTION_LEDGER]
        )
        self.assertTrue(result["clean"])
        self.assertEqual(result["missing_applied_migration_names"], [])

    def test_strict_name_mode_rejects_version_only_ledger_entries(self):
        result = audit_migration_ledger(
            self.root,
            [item["version"] for item in PRODUCTION_LEDGER],
            require_migration_names=True,
        )
        self.assertFalse(result["clean"])
        self.assertEqual(
            result["missing_applied_migration_names"],
            [item["version"] for item in PRODUCTION_LEDGER],
        )

    def test_strict_name_mode_requires_names_for_environment_baselines(self):
        ledger = [dict(item) for item in STAGING_LEDGER]
        del ledger[0]["name"]
        result = audit_migration_ledger(
            self.root,
            ledger,
            allowed_baseline_versions=("20261118061807",),
            version_aliases=STAGING_VERSION_MAP,
            require_migration_names=True,
        )
        self.assertFalse(result["clean"])
        self.assertEqual(
            result["missing_applied_migration_names"], ["20261118061807"]
        )

    def test_restamped_staging_name_must_match_mapped_repository_migration(self):
        ledger = [dict(item) for item in STAGING_LEDGER]
        ledger[2]["name"] = "different_migration"
        result = audit_migration_ledger(
            self.root,
            ledger,
            allowed_baseline_versions=("20261118061807",),
            version_aliases=STAGING_VERSION_MAP,
        )
        self.assertFalse(result["clean"])
        self.assertEqual(result["migration_name_mismatches"][0]["applied_version"], "20261118061818")

    def test_non_monotonic_ledger_order_fails_closed(self):
        result = audit_migration_ledger(self.root, [PRODUCTION_LEDGER[1], PRODUCTION_LEDGER[0]])
        self.assertFalse(result["clean"])
        self.assertFalse(result["applied_repository_order_is_monotonic"])

    def test_duplicate_mapping_targets_fail_closed(self):
        aliases = {
            "20261118061814": "20261104074727",
            "20261118061818": "20261104074727",
        }
        result = audit_migration_ledger(
            self.root, STAGING_LEDGER,
            allowed_baseline_versions=("20261118061807",),
            version_aliases=aliases,
        )
        self.assertFalse(result["clean"])
        self.assertEqual(result["duplicate_repository_targets"], ["20261104074727"])

    def test_unused_mapping_fails_closed(self):
        result = audit_migration_ledger(
            self.root, PRODUCTION_LEDGER,
            version_aliases={"20261118061814": "20261104074727"},
        )
        self.assertFalse(result["clean"])
        self.assertEqual(result["unused_version_mappings"], ["20261118061814"])

    def test_invalid_migration_version_is_rejected(self):
        with self.assertRaises(ValueError):
            audit_migration_ledger(self.root, [{"version": "not-a-version"}])

    def test_mapping_target_must_exist_in_repository(self):
        with self.assertRaisesRegex(ValueError, "target must exist"):
            audit_migration_ledger(
                self.root, STAGING_LEDGER,
                allowed_baseline_versions=("20261118061807",),
                version_aliases={"20261118061814": "20261201000000"},
            )

    def test_duplicate_repository_versions_are_rejected(self):
        migrations = self.root / "supabase" / "migrations"
        (migrations / "20261104074727_duplicate.sql").write_text("-- duplicate\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate repository migration versions"):
            audit_migration_ledger(self.root, PRODUCTION_LEDGER)

    def test_baseline_cannot_shadow_repository_migration(self):
        with self.assertRaisesRegex(ValueError, "Baseline versions cannot overlap"):
            audit_migration_ledger(
                self.root, PRODUCTION_LEDGER,
                allowed_baseline_versions=("20261104074727",),
            )

    def test_duplicate_baseline_versions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate baseline versions"):
            audit_migration_ledger(
                self.root, STAGING_LEDGER,
                allowed_baseline_versions=("20261118061807", "20261118061807"),
                version_aliases=STAGING_VERSION_MAP,
            )

    def test_mapping_source_cannot_shadow_repository_migration(self):
        with self.assertRaisesRegex(ValueError, "Mapping sources cannot overlap"):
            audit_migration_ledger(
                self.root, PRODUCTION_LEDGER,
                version_aliases={"20261104074727": "20261104082848"},
            )

    def _run_cli(self, ledger_payload, *extra_args):
        ledger_path = self.root / "ledger.json"
        ledger_path.write_text(json.dumps(ledger_payload), encoding="utf-8")
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = main([
                "--repository-root", str(self.root),
                "--ledger-json", str(ledger_path),
                *extra_args,
            ])
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_cli_returns_zero_and_json_for_clean_production_ledger(self):
        exit_code, stdout, stderr = self._run_cli({"migrations": PRODUCTION_LEDGER})
        self.assertEqual(exit_code, 0)
        self.assertTrue(json.loads(stdout)["clean"])
        self.assertEqual(stderr, "")

    def test_cli_returns_one_for_valid_but_incomplete_ledger(self):
        exit_code, stdout, _ = self._run_cli({"migrations": PRODUCTION_LEDGER[:-1]})
        self.assertEqual(exit_code, 1)
        self.assertFalse(json.loads(stdout)["clean"])

    def test_cli_strict_mode_rejects_version_only_ledger_entries(self):
        exit_code, stdout, _ = self._run_cli(
            [item["version"] for item in PRODUCTION_LEDGER],
            "--require-migration-names",
        )
        self.assertEqual(exit_code, 1)
        result = json.loads(stdout)
        self.assertFalse(result["clean"])
        self.assertEqual(
            result["missing_applied_migration_names"],
            [item["version"] for item in PRODUCTION_LEDGER],
        )

    def test_cli_returns_two_for_invalid_mapping_arguments(self):
        exit_code, stdout, stderr = self._run_cli(
            {"migrations": STAGING_LEDGER},
            "--map-version", "not-a-valid-mapping",
        )
        self.assertEqual(exit_code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("Invalid --map-version value", stderr)

    def test_cli_rejects_duplicate_baseline_arguments(self):
        exit_code, stdout, stderr = self._run_cli(
            {"migrations": STAGING_LEDGER},
            "--allow-baseline-version", "20261118061807",
            "--allow-baseline-version", "20261118061807",
        )
        self.assertEqual(exit_code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("Duplicate baseline versions", stderr)

    def test_cli_returns_two_for_malformed_ledger_json(self):
        ledger_path = self.root / "ledger.json"
        ledger_path.write_text("{invalid json", encoding="utf-8")
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = main([
                "--repository-root", str(self.root),
                "--ledger-json", str(ledger_path),
            ])
        self.assertEqual(exit_code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("error", json.loads(stderr.getvalue()))


if __name__ == "__main__":
    unittest.main()
