import sys
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

# The API workflow runs from api/, while this preflight intentionally lives in
# scripts/ so operators can invoke it independently.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.staging_runtime_role_preflight import (
    STAGING_HOST,
    validate_staging_database_url,
    inspect_runtime_role,
)


class StagingRuntimeRolePreflightTests(unittest.TestCase):
    def setUp(self):
        self.staging_url = (
            f"postgresql://audit_user:secret@{STAGING_HOST}:5432/postgres?sslmode=require"
        )

    def test_accepts_only_explicitly_acknowledged_staging_target(self):
        allowed, message = validate_staging_database_url(self.staging_url, "staging-only")
        self.assertTrue(allowed, message)

    def test_requires_explicit_staging_acknowledgement(self):
        self.assertFalse(validate_staging_database_url(self.staging_url, "")[0])

    def test_rejects_production_host(self):
        production_url = self.staging_url.replace(
            STAGING_HOST, "db.xivzduvqpuqbecskxaoj.supabase.co"
        )
        self.assertFalse(validate_staging_database_url(production_url, "staging-only")[0])

    def test_rejects_arbitrary_remote_database(self):
        self.assertFalse(validate_staging_database_url(
            "postgresql://u:p@attacker.example:5432/postgres?sslmode=require",
            "staging-only",
        )[0])

    def test_rejects_wrong_database_or_port(self):
        wrong_database = self.staging_url.replace("/postgres?", "/other?")
        wrong_port = self.staging_url.replace(":5432/", ":6543/")
        self.assertFalse(validate_staging_database_url(wrong_database, "staging-only")[0])
        self.assertFalse(validate_staging_database_url(wrong_port, "staging-only")[0])

    def test_rejects_connection_parameter_overrides(self):
        unsafe = self.staging_url + "&host=production.example"
        self.assertFalse(validate_staging_database_url(unsafe, "staging-only")[0])

    def test_rejects_missing_credentials_and_malformed_urls(self):
        self.assertFalse(validate_staging_database_url(
            f"postgresql://{STAGING_HOST}:5432/postgres", "staging-only"
        )[0])
        self.assertFalse(validate_staging_database_url("not-a-url", "staging-only")[0])



class StagingRuntimeRolePrivilegeTests(unittest.TestCase):
    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_rejects_createrole_even_without_direct_bypassrls(self, connect):
        connection = MagicMock()
        cursor = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        connect.return_value = connection
        cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, False, True, [],
            False, False, False, False, []
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertTrue(result["can_create_roles"])
        self.assertFalse(result["bypasses_rls"])
        self.assertFalse(result["least_privilege_pass"])

    @patch("scripts.staging_runtime_role_preflight.psycopg.connect")
    def test_accepts_restricted_role_without_role_creation_privilege(self, connect):
        connection = MagicMock()
        cursor = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        connect.return_value = connection
        cursor.fetchone.return_value = (
            "chikoro_runtime", "chikoro_login", False, False, False, False, [],
            False, False, False, False, []
        )

        result = inspect_runtime_role("postgresql://placeholder")

        self.assertFalse(result["can_create_roles"])
        self.assertTrue(result["least_privilege_pass"])


if __name__ == "__main__":
    unittest.main()
