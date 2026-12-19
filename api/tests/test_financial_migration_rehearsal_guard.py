"""Fail-closed tests for the destructive financial migration rehearsal entrypoint.

These tests prove the rehearsal refuses remote targets and missing explicit
empty-database opt-in before opening any PostgreSQL connection.
"""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
SPEC = importlib.util.spec_from_file_location(
    "chikoro_financial_migration_rehearsal", SCRIPTS / "rehearse_financial_migration.py"
)
REHEARSAL = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(SCRIPTS))
try:
    SPEC.loader.exec_module(REHEARSAL)
finally:
    sys.path.remove(str(SCRIPTS))


class FinancialMigrationRehearsalGuardTests(unittest.TestCase):
    def test_remote_database_is_rejected_before_connect_even_with_opt_in(self):
        remote_url = "postgresql://fixture:fixture@db.example.invalid:5432/chikoro"
        with patch.dict(
            os.environ,
            {
                "DATABASE_URL": remote_url,
                "CHIKORO_REHEARSAL_EMPTY_DATABASE": "yes",
            },
            clear=True,
        ):
            with patch.object(REHEARSAL.psycopg, "connect") as connect:
                with self.assertRaisesRegex(RuntimeError, "Unsafe PostgreSQL rehearsal target"):
                    REHEARSAL.run()
                connect.assert_not_called()

    def test_local_database_requires_explicit_empty_database_opt_in(self):
        local_url = "postgresql://fixture:fixture@127.0.0.1:55432/chikoro_local"
        with patch.dict(os.environ, {"DATABASE_URL": local_url}, clear=True):
            with patch.object(REHEARSAL.psycopg, "connect") as connect:
                with self.assertRaisesRegex(RuntimeError, "CHIKORO_REHEARSAL_EMPTY_DATABASE=yes"):
                    REHEARSAL.run()
                connect.assert_not_called()

    def test_missing_database_url_is_rejected_before_connect(self):
        with patch.dict(
            os.environ,
            {"CHIKORO_REHEARSAL_EMPTY_DATABASE": "yes"},
            clear=True,
        ):
            with patch.object(REHEARSAL.psycopg, "connect") as connect:
                with self.assertRaisesRegex(RuntimeError, "Unsafe PostgreSQL rehearsal target"):
                    REHEARSAL.run()
                connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
