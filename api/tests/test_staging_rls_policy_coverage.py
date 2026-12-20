import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.staging_rls_policy_coverage_audit import (
    RLS_COVERAGE_SQL,
    evaluate_coverage,
    inspect_rls_coverage,
    validate_staging_database_url,
)


class StagingRlsPolicyCoverageTests(unittest.TestCase):
    def setUp(self):
        self.url = (
            "postgresql://audit_user:secret@db.ysshhqbemywakuahhazb.supabase.co:"
            "5432/postgres?sslmode=require"
        )

    def row(self, name, *, policies=0, anon=False, authenticated=False,
            service=True, runtime=False, runtime_grant=False, elevated=False, rls=True, force=False):
        return {
            "table_name": name,
            "rls_enabled": rls,
            "force_rls": force,
            "policy_count": policies,
            "anon_has_table_privileges": anon,
            "authenticated_has_table_privileges": authenticated,
            "service_role_has_table_privileges": service,
            "runtime_role_exists": runtime,
            "runtime_role_has_table_privileges": runtime_grant,
            "runtime_role_has_elevated_privileges": elevated,
        }

    def test_requires_exact_staging_target_and_acknowledgement(self):
        self.assertTrue(validate_staging_database_url(self.url, "staging-only")[0])
        self.assertFalse(validate_staging_database_url(self.url, "")[0])
        production = self.url.replace(
            "ysshhqbemywakuahhazb", "xivzduvqpuqbecskxaoj"
        )
        self.assertFalse(validate_staging_database_url(production, "staging-only")[0])
        self.assertFalse(validate_staging_database_url(
            self.url + "&host=attacker.example", "staging-only"
        )[0])

    def test_service_role_only_table_is_reported_not_misclassified_as_client_exposed(self):
        rows = [
            self.row("profiles", policies=1, authenticated=True, service=False, runtime=True),
            self.row("payments", policies=0, service=True, runtime=True),
        ]
        result = evaluate_coverage(rows)
        self.assertTrue(result["passed"])
        self.assertEqual(result["tables_without_policies"], ["payments"])
        self.assertEqual(result["client_grants_without_policies"], [])
        self.assertEqual(result["service_role_grant_tables"], ["payments"])

    def test_client_grant_without_policy_fails_gate(self):
        result = evaluate_coverage([
            self.row("profiles", policies=1, authenticated=True, runtime=True),
            self.row("payments", policies=0, authenticated=True, runtime=True),
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["client_grants_without_policies"], ["payments"])

    def test_runtime_grant_without_policy_fails_gate(self):
        rows = [
            self.row("profiles", policies=1, runtime=True),
            self.row("payments", policies=0, runtime=True, runtime_grant=True),
        ]
        result = evaluate_coverage(rows)
        self.assertFalse(result["passed"])
        self.assertEqual(result["runtime_grants_without_policies"], ["payments"])

    def test_missing_runtime_role_or_disabled_rls_fails_gate(self):
        missing_role = evaluate_coverage([self.row("profiles", policies=1, runtime=False)])
        disabled_rls = evaluate_coverage([self.row("profiles", policies=1, runtime=True, rls=False)])
        self.assertFalse(missing_role["passed"])
        self.assertFalse(disabled_rls["passed"])
        self.assertEqual(disabled_rls["rls_disabled_tables"], ["profiles"])

    def test_elevated_runtime_role_fails_gate(self):
        result = evaluate_coverage([
            self.row("profiles", policies=1, runtime=True, elevated=True),
        ])
        self.assertFalse(result["passed"])
        self.assertTrue(result["runtime_role_has_elevated_privileges"])

    def test_catalog_query_includes_partitioned_parent_tables(self):
        self.assertIn("c.relkind IN ('r', 'p')", RLS_COVERAGE_SQL)

    def test_catalog_query_checks_non_rls_privileges_for_tenant_roles(self):
        for role in ("anon", "authenticated", "chikoro_runtime"):
            for privilege in ("TRUNCATE", "REFERENCES", "TRIGGER", "MAINTAIN"):
                with self.subTest(role=role, privilege=privilege):
                    self.assertIn(
                        f"has_table_privilege('{role}', c.oid, '{privilege}')",
                        RLS_COVERAGE_SQL,
                    )
        self.assertIn("rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb", RLS_COVERAGE_SQL)

    @patch("scripts.staging_rls_policy_coverage_audit.psycopg.connect")
    def test_inventory_runs_in_read_only_transaction_and_rolls_back(self, connect):
        connection = MagicMock()
        cursor = MagicMock()
        connect.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.description = [type("Column", (), {"name": key}) for key in self.row(
            "profiles", policies=1, authenticated=True, runtime=True
        )]
        cursor.fetchall.return_value = [tuple(self.row(
            "profiles", policies=1, authenticated=True, runtime=True
        ).values())]

        result = inspect_rls_coverage(self.url)

        self.assertEqual(cursor.execute.call_args_list[0].args[0], "SET TRANSACTION READ ONLY")
        self.assertEqual(cursor.execute.call_args_list[1].args[0], RLS_COVERAGE_SQL)
        connection.rollback.assert_called_once()
        self.assertTrue(result["passed"])
        self.assertNotIn("secret", repr(result))


if __name__ == "__main__":
    unittest.main()
