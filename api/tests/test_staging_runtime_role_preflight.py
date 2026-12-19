import sys
import unittest
from pathlib import Path

# The API workflow runs from api/, while this preflight intentionally lives in
# scripts/ so operators can invoke it independently.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.staging_runtime_role_preflight import (
    STAGING_HOST,
    validate_staging_database_url,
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


if __name__ == "__main__":
    unittest.main()
