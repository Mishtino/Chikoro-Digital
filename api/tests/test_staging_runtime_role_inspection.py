import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.staging_runtime_role_preflight import ROLE_AUDIT_SQL, inspect_runtime_role


class StagingRuntimeRoleInspectionTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = MagicMock()
        self.connection.__enter__.return_value = self.connection
        self.connection.cursor.return_value.__enter__.return_value = self.cursor

    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_inspection_starts_read_only_and_runs_privilege_inventory(self, connect):
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, False, False, [], False, False, False, False, []
        )

        result = inspect_runtime_role(
            "postgresql://audit:secret@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"
        )

        self.assertEqual(self.cursor.execute.call_args_list[0].args[0], "SET TRANSACTION READ ONLY")
        self.assertEqual(self.cursor.execute.call_args_list[1].args[0], ROLE_AUDIT_SQL)
        self.connection.rollback.assert_called_once()
        self.assertTrue(result["least_privilege_pass"])
        self.assertEqual(result["effective_role"], "chikoro_runtime")
        self.assertNotIn("secret", repr(result))

    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_direct_bypass_flag_fails_least_privilege(self, connect):
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (
            "postgres", "postgres", False, True, True, False, [], False, False, False, False, []
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertFalse(result["least_privilege_pass"])
        self.assertTrue(result["bypasses_rls"])

    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_transitive_privileged_membership_fails_least_privilege(self, connect):
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, False, False,
            ["service_role"], False, False, False, False, []
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertFalse(result["least_privilege_pass"])
        self.assertEqual(result["privileged_memberships"], ["service_role"])


    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_role_with_inherit_enabled_fails_even_without_privileged_memberships(self, connect):
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, True, False, [], False, False, False, False, []
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertFalse(result["least_privilege_pass"])
        self.assertTrue(result["inherits_memberships"])
        self.assertEqual(result["privileged_memberships"], [])

    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_privileged_login_role_fails_even_when_effective_role_is_restricted(self, connect):
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, False, False, [],
            True, True, True, True, ["service_role"]
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertTrue(result["effective_role_least_privilege_pass"])
        self.assertFalse(result["login_role_least_privilege_pass"])
        self.assertFalse(result["least_privilege_pass"])
        self.assertTrue(result["login_is_superuser"])
        self.assertTrue(result["login_bypasses_rls"])
        self.assertEqual(result["login_privileged_memberships"], ["service_role"])

if __name__ == "__main__":
    unittest.main()
