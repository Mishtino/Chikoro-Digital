"""Safety regressions for the destructive financial migration rehearsal entrypoint.

These tests prove refusal paths before any schema or fixture SQL can run.
They do not connect to a database.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import rehearse_financial_migration


LOCAL_URL = (
    "postgresql://chikoro_local:local_only_change_me@"
    "127.0.0.1:55432/chikoro_local"
)


class FinancialMigrationRehearsalGuardTests(unittest.TestCase):
    def test_requires_explicit_empty_database_opt_in_before_connecting(self):
        with patch.dict(os.environ, {"DATABASE_URL": LOCAL_URL}, clear=True):
            with patch.object(rehearse_financial_migration.psycopg, "connect") as connect:
                with self.assertRaisesRegex(RuntimeError, "CHIKORO_REHEARSAL_EMPTY_DATABASE=yes"):
                    rehearse_financial_migration.run()
                connect.assert_not_called()

    def test_rejects_remote_database_even_with_explicit_opt_in(self):
        remote = "postgresql://user:pass@db.example.invalid:5432/chikoro"
        with patch.dict(os.environ, {
            "DATABASE_URL": remote,
            "CHIKORO_REHEARSAL_EMPTY_DATABASE": "yes",
        }, clear=True):
            with patch.object(rehearse_financial_migration.psycopg, "connect") as connect:
                with self.assertRaisesRegex(RuntimeError, "Unsafe PostgreSQL rehearsal target"):
                    rehearse_financial_migration.run()
                connect.assert_not_called()

    def test_refuses_non_empty_public_schema_before_loading_fixture_schema(self):
        class Result:
            @staticmethod
            def fetchone():
                return (1,)

        class ExistingDatabase:
            def __init__(self):
                self.statements = []

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def execute(self, statement):
                self.statements.append(statement)
                return Result()

        database = ExistingDatabase()
        with patch.dict(os.environ, {
            "DATABASE_URL": LOCAL_URL,
            "CHIKORO_REHEARSAL_EMPTY_DATABASE": "yes",
        }, clear=True):
            with patch.object(
                rehearse_financial_migration.psycopg,
                "connect",
                return_value=database,
            ) as connect:
                with self.assertRaisesRegex(RuntimeError, "public schema is not empty"):
                    rehearse_financial_migration.run()
                connect.assert_called_once_with(LOCAL_URL, autocommit=True)
        self.assertEqual(len(database.statements), 1)
        self.assertIn("pg_class", database.statements[0])


if __name__ == "__main__":
    unittest.main()
