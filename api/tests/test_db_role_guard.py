import unittest

from app.db_role_guard import assert_least_privilege_database_role


class DatabaseRoleGuardTests(unittest.TestCase):
    def test_accepts_non_privileged_runtime_role(self):
        assert_least_privilege_database_role("chikoro_runtime", False, False, False)

    def test_rejects_missing_effective_role(self):
        with self.assertRaisesRegex(RuntimeError, "did not report"):
            assert_least_privilege_database_role("", False, False, False)

    def test_rejects_superuser_even_without_bypass_flag(self):
        with self.assertRaisesRegex(RuntimeError, "superuser"):
            assert_least_privilege_database_role("postgres", True, False, False)

    def test_rejects_bypass_rls_role(self):
        with self.assertRaisesRegex(RuntimeError, "BYPASSRLS"):
            assert_least_privilege_database_role("service_role", False, True, False)

    def test_rejects_membership_in_privileged_role(self):
        with self.assertRaisesRegex(RuntimeError, "belong to a superuser"):
            assert_least_privilege_database_role("chikoro_runtime", False, False, True)

    def test_rejects_createrole(self):
        with self.assertRaisesRegex(RuntimeError, "CREATEROLE"):
            assert_least_privilege_database_role(
                "chikoro_runtime", False, False, False, can_create_roles=True
            )

    def test_rejects_createdb(self):
        with self.assertRaisesRegex(RuntimeError, "CREATEDB"):
            assert_least_privilege_database_role(
                "chikoro_runtime", False, False, False, can_create_databases=True
            )

    def test_rejects_inherit_enabled_role(self):
        with self.assertRaisesRegex(RuntimeError, "NOINHERIT"):
            assert_least_privilege_database_role(
                "chikoro_runtime", False, False, False, inherits_roles=True
            )
