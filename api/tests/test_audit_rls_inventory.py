import unittest

from scripts.audit_rls_inventory import audit_inventory


def table(name="students", **overrides):
    row = {
        "table_name": name,
        "rls_enabled": True,
        "force_rls": True,
        "policy_count": 1,
        "anon_privileges": {"select": False, "insert": False, "update": False, "delete": False},
        "authenticated_privileges": {"select": False, "insert": False, "update": False, "delete": False},
    }
    row.update(overrides)
    return row


class RlsInventoryAuditTests(unittest.TestCase):
    def test_clean_inventory_requires_non_bypass_runtime_role(self):
        result = audit_inventory({
            "tables": [table()],
            "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
        })
        self.assertTrue(result["clean"])
        self.assertEqual(result["critical_findings"], 0)

    def test_disabled_rls_is_critical(self):
        result = audit_inventory({
            "tables": [table(rls_enabled=False)],
            "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
        })
        self.assertFalse(result["clean"])
        self.assertIn("rls_disabled", [item["code"] for item in result["findings"]])

    def test_browser_role_table_grant_is_critical(self):
        grants = {"select": True, "insert": False, "update": False, "delete": False}
        result = audit_inventory({
            "tables": [table(anon_privileges=grants)],
            "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
        })
        self.assertIn("anon_select_grant", [item["code"] for item in result["findings"]])

    def test_missing_policies_and_force_rls_are_warnings(self):
        result = audit_inventory({
            "tables": [table(force_rls=False, policy_count=0)],
            "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
        })
        codes = {item["code"] for item in result["findings"]}
        self.assertEqual(codes, {"force_rls_disabled", "no_policies"})
        self.assertEqual(result["critical_findings"], 0)
        self.assertEqual(result["warning_findings"], 2)

    def test_missing_or_bypass_runtime_role_is_critical(self):
        for runtime, expected in (
            ({"exists": False, "bypass_rls": None}, "runtime_role_missing"),
            ({"exists": True, "bypass_rls": True}, "runtime_role_bypass_or_unverified"),
            ({"exists": True, "bypass_rls": None}, "runtime_role_bypass_or_unverified"),
        ):
            with self.subTest(runtime=runtime):
                result = audit_inventory({"tables": [table()], "runtime_role": runtime, "schema_privileges": {"anon_create": False, "authenticated_create": False}})
                self.assertIn(expected, [item["code"] for item in result["findings"]])

    def test_public_schema_create_grant_is_critical(self):
        result = audit_inventory({
            "tables": [table()],
            "schema_privileges": {"anon_create": False, "authenticated_create": True},
            "runtime_role": {"exists": True, "bypass_rls": False},
        })
        self.assertIn("authenticated_schema_create_grant", [item["code"] for item in result["findings"]])
        self.assertEqual(result["critical_findings"], 1)

    def test_missing_schema_privilege_export_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "schema privileges"):
            audit_inventory({
                "tables": [table()],
                "runtime_role": {"exists": True, "bypass_rls": False},
            })

    def test_duplicate_tables_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate table_name"):
            audit_inventory({
                "tables": [table(), table()],
                "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
            })

    def test_malformed_privilege_inventory_is_rejected(self):
        result = table()
        result["authenticated_privileges"] = {"select": False}
        with self.assertRaisesRegex(ValueError, "must define four boolean privileges"):
            audit_inventory({
                "tables": [result],
                "runtime_role": {"exists": True, "bypass_rls": False},
            "schema_privileges": {"anon_create": False, "authenticated_create": False},
            })


if __name__ == "__main__":
    unittest.main()
