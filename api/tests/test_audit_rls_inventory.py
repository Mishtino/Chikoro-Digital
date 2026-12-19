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


def runtime(**overrides):
    result = {
        "exists": True,
        "superuser": False,
        "bypass_rls": False,
        "can_login": True,
        "createdb": False,
        "createrole": False,
        "member_of_privileged_role": False,
    }
    result.update(overrides)
    return result


def inventory(*tables, runtime_role=None):
    return {
        "tables": list(tables) or [table()],
        "runtime_role": runtime_role if runtime_role is not None else runtime(),
        "schema_privileges": {"anon_create": False, "authenticated_create": False},
    }


class RlsInventoryAuditTests(unittest.TestCase):
    def test_clean_inventory_requires_non_privileged_login_runtime_role(self):
        result = audit_inventory(inventory(table()))
        self.assertTrue(result["clean"])
        self.assertEqual(result["critical_findings"], 0)

    def test_disabled_rls_is_critical(self):
        result = audit_inventory(inventory(table(rls_enabled=False)))
        self.assertFalse(result["clean"])
        self.assertIn("rls_disabled", [item["code"] for item in result["findings"]])

    def test_browser_role_table_grant_is_critical(self):
        grants = {"select": True, "insert": False, "update": False, "delete": False}
        result = audit_inventory(inventory(table(anon_privileges=grants)))
        self.assertIn("anon_select_grant", [item["code"] for item in result["findings"]])

    def test_missing_policies_and_force_rls_are_warnings(self):
        result = audit_inventory(inventory(table(force_rls=False, policy_count=0)))
        codes = {item["code"] for item in result["findings"]}
        self.assertEqual(codes, {"force_rls_disabled", "no_policies"})
        self.assertEqual(result["critical_findings"], 0)
        self.assertEqual(result["warning_findings"], 2)

    def test_missing_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role={
            "exists": False,
            "superuser": None,
            "bypass_rls": None,
            "can_login": None,
            "member_of_privileged_role": None,
        }))
        self.assertIn("runtime_role_missing", [item["code"] for item in result["findings"]])

    def test_superuser_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(superuser=True)))
        self.assertIn("runtime_role_superuser", [item["code"] for item in result["findings"]])

    def test_bypass_rls_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(bypass_rls=True)))
        self.assertIn("runtime_role_bypass_rls", [item["code"] for item in result["findings"]])

    def test_non_login_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(can_login=False)))
        self.assertIn("runtime_role_cannot_login", [item["code"] for item in result["findings"]])

    def test_createdb_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(createdb=True)))
        self.assertIn("runtime_role_createdb", [item["code"] for item in result["findings"]])

    def test_createrole_runtime_role_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(createrole=True)))
        self.assertIn("runtime_role_createrole", [item["code"] for item in result["findings"]])

    def test_privileged_role_membership_is_critical(self):
        result = audit_inventory(inventory(runtime_role=runtime(member_of_privileged_role=True)))
        self.assertIn("runtime_role_privileged_membership", [item["code"] for item in result["findings"]])

    def test_incomplete_runtime_role_metadata_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "runtime_role.superuser"):
            audit_inventory(inventory(runtime_role={"exists": True, "bypass_rls": False}))

    def test_public_schema_create_grant_is_critical(self):
        payload = inventory(table())
        payload["schema_privileges"]["authenticated_create"] = True
        result = audit_inventory(payload)
        self.assertIn("authenticated_schema_create_grant", [item["code"] for item in result["findings"]])
        self.assertEqual(result["critical_findings"], 1)

    def test_missing_schema_privilege_export_is_rejected(self):
        payload = inventory(table())
        payload.pop("schema_privileges")
        with self.assertRaisesRegex(ValueError, "schema privileges"):
            audit_inventory(payload)

    def test_duplicate_tables_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate table_name"):
            audit_inventory(inventory(table(), table()))

    def test_malformed_privilege_inventory_is_rejected(self):
        row = table()
        row["authenticated_privileges"] = {"select": False}
        with self.assertRaisesRegex(ValueError, "must define four boolean privileges"):
            audit_inventory(inventory(row))


if __name__ == "__main__":
    unittest.main()
