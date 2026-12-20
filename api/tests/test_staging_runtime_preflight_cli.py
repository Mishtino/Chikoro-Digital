"""CLI boundary tests for the staging-only runtime role preflight."""
import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from scripts import staging_runtime_role_preflight as preflight


class StagingRuntimePreflightCliTests(unittest.TestCase):
    def test_production_target_is_rejected_before_any_database_connection(self):
        production_url = (
            "postgresql://audit_user:secret@"
            "db.xivzduvqpuqbecskxaoj.supabase.co:5432/postgres?sslmode=require"
        )
        stderr = io.StringIO()
        with patch.dict(os.environ, {
            "DATABASE_URL": production_url,
            "CHIKORO_STAGING_AUDIT_ACK": "staging-only",
        }, clear=True), patch.object(preflight.psycopg, "connect") as connect:
            with redirect_stderr(stderr):
                exit_code = preflight.main()

        self.assertEqual(exit_code, 2)
        connect.assert_not_called()
        self.assertNotIn("secret", stderr.getvalue())
        self.assertIn("exact Chikoro staging host", stderr.getvalue())

    def test_provider_connection_error_does_not_echo_database_credentials(self):
        staging_url = (
            "postgresql://audit_user:secret@"
            "db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
        )
        stderr = io.StringIO()
        with patch.dict(os.environ, {
            "DATABASE_URL": staging_url,
            "CHIKORO_STAGING_AUDIT_ACK": "staging-only",
        }, clear=True), patch.object(
            preflight, "inspect_runtime_role",
            side_effect=RuntimeError("connection failed for password=secret"),
        ):
            with redirect_stderr(stderr):
                exit_code = preflight.main()

        self.assertEqual(exit_code, 2)
        self.assertNotIn("secret", stderr.getvalue())
        self.assertIn("RuntimeError", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
