import unittest

from app.db_role_guard import assert_least_privilege_database_role


class DatabaseRoleGuardTests(unittest.TestCase):
    def test_accepts_non_privileged_runtime_role(self):
        assert_least_privilege_database_role("chikoro_runtime", False, False)

    def test_rejects_missing_effective_role(self):
        with self.assertRaisesRegex(RuntimeError, "did not report"):
            assert_least_privilege_database_role("", False, False)

    def test_rejects_superuser_even_without_bypass_flag(self):
        with self.assertRaisesRegex(RuntimeError, "superuser"):
            assert_least_privilege_database_role("postgres", True, False)

    def test_rejects_bypass_rls_role(self):
        with self.assertRaisesRegex(RuntimeError, "BYPASSRLS"):
            assert_least_privilege_database_role("service_role", False, True)
