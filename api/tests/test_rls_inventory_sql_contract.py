"""Contract tests for the read-only PostgreSQL RLS inventory export."""
from pathlib import Path
import unittest

SQL_PATH = Path(__file__).resolve().parents[2] / "scripts" / "export_rls_inventory.sql"

class RlsInventorySqlContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = SQL_PATH.read_text(encoding="utf-8").lower()

    def test_exports_every_runtime_role_security_flag(self):
        for key, column in (("superuser", "rolsuper"), ("bypass_rls", "rolbypassrls"),
                            ("can_login", "rolcanlogin"), ("createdb", "rolcreatedb"),
                            ("createrole", "rolcreaterole")):
            with self.subTest(key=key):
                self.assertIn(f"'{key}', r.{column}", self.sql)

    def test_detects_direct_or_inherited_privileged_role_membership(self):
        self.assertIn("pg_has_role(r.oid, privileged.oid, 'member')", self.sql)
        self.assertIn("(privileged.rolsuper or privileged.rolbypassrls)", self.sql)

    def test_missing_runtime_role_is_explicit_and_metadata_is_null(self):
        self.assertIn("'exists', false", self.sql)
        for key in ("superuser", "bypass_rls", "can_login", "createdb", "createrole",
                    "member_of_privileged_role"):
            with self.subTest(key=key):
                self.assertIn(f"'{key}', null", self.sql)

    def test_browser_role_schema_and_table_privileges_remain_in_export(self):
        self.assertIn("has_schema_privilege('anon', 'public', 'create')", self.sql)
        self.assertIn("has_schema_privilege('authenticated', 'public', 'create')", self.sql)
        for privilege in ("select", "insert", "update", "delete"):
            self.assertIn(f"has_table_privilege('anon', t.oid, '{privilege}')", self.sql)
            self.assertIn(f"has_table_privilege('authenticated', t.oid, '{privilege}')", self.sql)

    def test_export_contains_no_mutating_sql_statements(self):
        uncommented = "\n".join(line.split("--", 1)[0] for line in self.sql.splitlines())
        mutating = {"insert", "update", "delete", "alter", "create", "drop", "grant", "revoke", "truncate"}
        for line in uncommented.splitlines():
            tokens = line.strip().split()
            if tokens:
                self.assertNotIn(tokens[0].rstrip("("), mutating)

if __name__ == "__main__":
    unittest.main()
