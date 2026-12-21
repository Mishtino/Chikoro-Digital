import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.staging_rls_policy_coverage_audit import (
    PUBLIC_VIEW_PRIVILEGE_SQL,
    DEFAULT_TABLE_PRIVILEGE_SQL,
    DEFAULT_FUNCTION_PRIVILEGE_SQL,
    RLS_COVERAGE_SQL,
    evaluate_coverage,
    evaluate_public_view_privileges,
    evaluate_default_table_privileges,
    evaluate_default_function_privileges,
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
            service=True, runtime=False, runtime_grant=False, elevated=False, elevated_membership=False, runtime_set_membership=False, runtime_owns=False, rls=True, force=False):
        return {
            "table_name": name,
            "rls_enabled": rls,
            "force_rls": force,
            "policy_count": policies,
            "anon_has_table_privileges": anon,
            "authenticated_has_table_privileges": authenticated,
            "service_role_has_table_privileges": service,
            "runtime_role_exists": runtime,
            "runtime_role_owns_table": runtime_owns,
            "runtime_role_has_table_privileges": runtime_grant,
            "runtime_role_has_elevated_privileges": elevated,
            "runtime_role_has_elevated_membership": elevated_membership,
            "runtime_role_can_set_elevated_membership": runtime_set_membership,
        }

    def view_row(self, name, *, kind="v", invoker=False, anon=False, authenticated=False):
        return {
            "relation_name": name,
            "relation_kind": kind,
            "security_invoker": invoker,
            "anon_can_select": anon,
            "authenticated_can_select": authenticated,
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
        self.assertIn(
            "Dedicated chikoro_runtime role is missing",
            missing_role["runtime_identity_blockers"][0],
        )
        self.assertFalse(disabled_rls["passed"])
        self.assertEqual(disabled_rls["rls_disabled_tables"], ["profiles"])

    def test_elevated_runtime_role_fails_gate(self):
        result = evaluate_coverage([
            self.row("profiles", policies=1, runtime=True, elevated=True),
        ])
        self.assertFalse(result["passed"])
        self.assertTrue(result["runtime_role_has_elevated_privileges"])

    def test_inherited_elevated_runtime_membership_fails_gate(self):
        result = evaluate_coverage([
            self.row("profiles", policies=1, runtime=True, elevated_membership=True),
        ])
        self.assertFalse(result["passed"])
        self.assertTrue(result["runtime_role_has_elevated_membership"])

    def test_catalog_query_detects_effective_inherited_elevated_roles(self):
        self.assertIn("runtime.rolname = 'chikoro_runtime'", RLS_COVERAGE_SQL)
        self.assertIn(
            "pg_has_role(runtime.oid, elevated.oid, 'USAGE')",
            RLS_COVERAGE_SQL,
        )

    def test_settable_elevated_runtime_membership_fails_gate(self):
        result = evaluate_coverage([
            self.row("profiles", policies=1, runtime=True, runtime_set_membership=True),
        ])
        self.assertFalse(result["passed"])
        self.assertTrue(result["runtime_role_can_set_elevated_membership"])

    def test_runtime_owned_table_requires_force_rls(self):
        unsafe = evaluate_coverage([
            self.row("payments", policies=1, runtime=True, runtime_owns=True, force=False),
        ])
        self.assertFalse(unsafe["passed"])
        self.assertEqual(unsafe["runtime_owned_tables_without_force_rls"], ["payments"])

        protected = evaluate_coverage([
            self.row("payments", policies=1, runtime=True, runtime_owns=True, force=True),
        ])
        self.assertTrue(protected["passed"])
        self.assertEqual(protected["runtime_owned_tables_without_force_rls"], [])

    def test_catalog_query_detects_runtime_table_ownership(self):
        self.assertIn("owner.rolname = 'chikoro_runtime'", RLS_COVERAGE_SQL)
        self.assertIn("JOIN pg_roles AS owner ON owner.oid = c.relowner", RLS_COVERAGE_SQL)

    def test_catalog_query_detects_settable_elevated_roles(self):
        self.assertIn(
            "pg_has_role(runtime.oid, elevated.oid, 'SET')",
            RLS_COVERAGE_SQL,
        )

    def test_default_browser_table_privileges_fail_gate(self):
        result = evaluate_default_table_privileges([
            {"grantee": "anon", "privilege_type": "SELECT"},
            {"grantee": "authenticated", "privilege_type": "UPDATE"},
            {"grantee": "PUBLIC", "privilege_type": "INSERT"},
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["browser_default_table_privileges"],
                         ["PUBLIC:INSERT", "anon:SELECT", "authenticated:UPDATE"])

    def test_empty_default_browser_table_privileges_pass(self):
        result = evaluate_default_table_privileges([])
        self.assertTrue(result["passed"])
        self.assertEqual(result["browser_default_table_privileges"], [])

    def test_default_acl_query_only_audits_public_table_defaults(self):
        self.assertIn("defaults.defaclobjtype = 'r'", DEFAULT_TABLE_PRIVILEGE_SQL)
        self.assertIn("acl.grantee = 0", DEFAULT_TABLE_PRIVILEGE_SQL)
        self.assertIn("grantee.rolname IN ('anon', 'authenticated')", DEFAULT_TABLE_PRIVILEGE_SQL)

    def test_default_browser_function_execute_fails_gate(self):
        result = evaluate_default_function_privileges([
            {"grantee": "anon", "privilege_type": "EXECUTE"},
            {"grantee": "authenticated", "privilege_type": "EXECUTE"},
            {"grantee": "PUBLIC", "privilege_type": "EXECUTE"},
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["browser_default_function_privileges"], [
            "PUBLIC:EXECUTE", "anon:EXECUTE", "authenticated:EXECUTE",
        ])

    def test_empty_default_function_privileges_pass(self):
        result = evaluate_default_function_privileges([])
        self.assertTrue(result["passed"])
        self.assertEqual(result["browser_default_function_privileges"], [])

    def test_default_function_acl_query_only_audits_public_function_defaults(self):
        self.assertIn("defaults.defaclobjtype = 'f'", DEFAULT_FUNCTION_PRIVILEGE_SQL)
        self.assertIn("acl.grantee = 0", DEFAULT_FUNCTION_PRIVILEGE_SQL)
        self.assertIn("grantee.rolname IN ('anon', 'authenticated')", DEFAULT_FUNCTION_PRIVILEGE_SQL)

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

    def test_public_owner_context_view_with_browser_select_fails_gate(self):
        result = evaluate_public_view_privileges([
            self.view_row("learner_directory", authenticated=True),
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["unsafe_browser_readable_views"], ["learner_directory"])

    def test_security_invoker_view_is_reported_for_predicate_validation(self):
        result = evaluate_public_view_privileges([
            self.view_row("school_summary", kind="v", invoker=True, authenticated=True),
        ])
        self.assertTrue(result["passed"])
        self.assertEqual(
            result["security_invoker_views_requiring_predicate_validation"],
            ["school_summary"],
        )

    def test_browser_readable_materialized_view_fails_even_without_rls(self):
        result = evaluate_public_view_privileges([
            self.view_row("learner_export", kind="m", authenticated=True),
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["unsafe_browser_readable_views"], ["learner_export"])

    def test_view_inventory_query_checks_only_public_views_and_materialized_views(self):
        self.assertIn("c.relkind IN ('v', 'm')", PUBLIC_VIEW_PRIVILEGE_SQL)
        self.assertIn("security_invoker=true", PUBLIC_VIEW_PRIVILEGE_SQL)
        self.assertIn("has_table_privilege('anon', c.oid, 'SELECT')", PUBLIC_VIEW_PRIVILEGE_SQL)
        self.assertIn("has_table_privilege('authenticated', c.oid, 'SELECT')", PUBLIC_VIEW_PRIVILEGE_SQL)

    @patch("scripts.staging_rls_policy_coverage_audit.psycopg.connect")
    def test_inventory_fails_when_future_public_tables_inherit_browser_grants(self, connect):
        connection = MagicMock()
        cursor = MagicMock()
        connect.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        table_row = self.row("profiles", policies=1, runtime=True)
        view_row = self.view_row("learner_summary")
        default_row = {
            "owner_role": "postgres",
            "grantee": "authenticated",
            "privilege_type": "INSERT",
            "is_grantable": False,
        }
        cursor.execute.side_effect = lambda query: setattr(
            cursor, "description",
            [type("Column", (), {"name": key}) for key in (
                table_row if query == RLS_COVERAGE_SQL else
                view_row if query == PUBLIC_VIEW_PRIVILEGE_SQL else default_row
            )],
        )
        cursor.fetchall.side_effect = [
            [tuple(table_row.values())],
            [],
            [tuple(default_row.values())],
            [],
            [],
        ]

        result = inspect_rls_coverage(self.url)

        self.assertFalse(result["default_table_privilege_audit"]["passed"])
        self.assertEqual(
            result["default_table_privilege_audit"]["browser_default_table_privileges"],
            ["authenticated:INSERT"],
        )
        self.assertFalse(result["passed"])
        self.assertEqual(cursor.execute.call_args_list[0].args[0], "SET TRANSACTION READ ONLY")
        connection.rollback.assert_called_once()

    @patch("scripts.staging_rls_policy_coverage_audit.psycopg.connect")
    def test_inventory_runs_read_only_and_audits_views_before_rollback(self, connect):
        connection = MagicMock()
        cursor = MagicMock()
        connect.return_value.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        table_row = self.row("profiles", policies=1, authenticated=True, runtime=True)
        view_row = self.view_row("learner_summary", authenticated=True)
        default_row = {"owner_role": "postgres", "grantee": "anon", "privilege_type": "SELECT", "is_grantable": False}
        cursor.execute.side_effect = lambda query: setattr(
            cursor, "description",
            [type("Column", (), {"name": key}) for key in (
                table_row if query == RLS_COVERAGE_SQL else view_row if query == PUBLIC_VIEW_PRIVILEGE_SQL else default_row
            )],
        )
        cursor.fetchall.side_effect = [
            [tuple(table_row.values())],
            [tuple(view_row.values())],
            [],
            [],
            [],
        ]

        result = inspect_rls_coverage(self.url)

        self.assertEqual(cursor.execute.call_args_list[0].args[0], "SET TRANSACTION READ ONLY")
        self.assertEqual(cursor.execute.call_args_list[1].args[0], RLS_COVERAGE_SQL)
        self.assertEqual(cursor.execute.call_args_list[2].args[0], PUBLIC_VIEW_PRIVILEGE_SQL)
        self.assertEqual(cursor.execute.call_args_list[3].args[0], DEFAULT_TABLE_PRIVILEGE_SQL)
        self.assertEqual(cursor.execute.call_args_list[4].args[0], DEFAULT_FUNCTION_PRIVILEGE_SQL)
        connection.rollback.assert_called_once()
        self.assertFalse(result["public_view_audit"]["passed"])
        self.assertFalse(result["passed"])
        self.assertNotIn("secret", repr(result))


if __name__ == "__main__":
    unittest.main()
