import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.staging_non_rls_privilege_audit import (
    PRIVILEGE_SQL, evaluate, validate_target,
)

class StagingNonRlsPrivilegeAuditTests(unittest.TestCase):
    def setUp(self):
        self.url = "postgresql://audit:secret@db.ysshhqbemywakuahhazb.supabase.co:5432/postgres?sslmode=require"

    def row(self, name="invoices", **overrides):
        values = {"table_name": name}
        for role in ("anon", "authenticated", "runtime", "service"):
            for privilege in ("truncate", "references", "trigger"):
                values[f"{role}_{privilege}"] = False
        values.update(overrides)
        return values

    def test_accepts_only_exact_acknowledged_staging_target(self):
        self.assertTrue(validate_target(self.url, "staging-only")[0])
        self.assertFalse(validate_target(self.url, "")[0])
        prod = self.url.replace("ysshhqbemywakuahhazb", "xivzduvqpuqbecskxaoj")
        self.assertFalse(validate_target(prod, "staging-only")[0])
        self.assertFalse(validate_target(self.url + "&host=attacker.test", "staging-only")[0])

    def test_audits_all_non_rls_privileges_for_client_and_runtime_roles(self):
        for privilege in ("TRUNCATE", "REFERENCES", "TRIGGER"):
            self.assertIn(f"' {privilege}'".strip(), PRIVILEGE_SQL)
        self.assertIn("chikoro_runtime", PRIVILEGE_SQL)
        self.assertIn("c.relkind IN ('r','p')", PRIVILEGE_SQL)

    def test_client_truncate_fails_gate(self):
        result = evaluate([self.row(anon_truncate=True)])
        self.assertFalse(result["passed"])
        self.assertEqual(result["client_or_runtime_non_rls_privilege_tables"], ["invoices"])

    def test_runtime_trigger_and_authenticated_references_fail_gate(self):
        result = evaluate([
            self.row("invoices", runtime_trigger=True),
            self.row("payments", authenticated_references=True),
        ])
        self.assertFalse(result["passed"])
        self.assertEqual(result["client_or_runtime_non_rls_privilege_tables"], ["invoices", "payments"])

    def test_service_role_is_reported_but_not_misclassified_as_client(self):
        result = evaluate([self.row(service_truncate=True, service_trigger=True)])
        self.assertTrue(result["passed"])
        self.assertEqual(result["service_role_non_rls_privilege_tables"], ["invoices"])

    def test_empty_inventory_fails_closed(self):
        self.assertFalse(evaluate([])["passed"])

if __name__ == "__main__":
    unittest.main()
