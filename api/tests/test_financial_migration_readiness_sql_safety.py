from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
AUDIT_SQL = ROOT / "supabase" / "diagnostics" / "financial_migration_readiness.sql"


class FinancialMigrationReadinessSqlSafetyTests(unittest.TestCase):
    def test_audit_contains_select_statements_only(self):
        source = AUDIT_SQL.read_text(encoding="utf-8")
        without_comments = re.sub(r"--[^\\n]*", "", source)
        statements = [part.strip() for part in without_comments.split(";") if part.strip()]

        self.assertGreaterEqual(len(statements), 1)
        for statement in statements:
            self.assertRegex(statement, r"(?is)^(select|with)\\b")

    def test_audit_does_not_contain_mutating_sql_commands(self):
        source = AUDIT_SQL.read_text(encoding="utf-8")
        without_comments = re.sub(r"--[^\\n]*", "", source)
        forbidden = re.compile(
            r"(?i)\\b(insert|update|delete|merge|alter|drop|truncate|create|"
            r"grant|revoke|copy|call|do)\\b"
        )
        self.assertIsNone(forbidden.search(without_comments))

    def test_cross_tenant_audit_uses_null_safe_comparisons(self):
        source = AUDIT_SQL.read_text(encoding="utf-8")
        self.assertIn("pa.school_id IS DISTINCT FROM p.school_id", source)
        self.assertIn("pa.school_id IS DISTINCT FROM i.school_id", source)
        self.assertIn("p.student_id IS DISTINCT FROM i.student_id", source)
        self.assertNotRegex(
            source,
            r"(?i)(?:pa\\.school_id|p\\.student_id)\\s*<>",
        )

    def test_populated_fixture_gate_reports_each_financial_table(self):
        source = AUDIT_SQL.read_text(encoding="utf-8")
        self.assertIn("'populated_financial_tables'", source)
        self.assertIn("count(*) FILTER (WHERE row_count > 0)", source)
        self.assertIn("'invoices'::text AS table_name", source)
        self.assertIn("SELECT 'payments'", source)
        self.assertIn("SELECT 'payment_allocations'", source)
        self.assertIn("row_count::text", source)


if __name__ == "__main__":
    unittest.main()
