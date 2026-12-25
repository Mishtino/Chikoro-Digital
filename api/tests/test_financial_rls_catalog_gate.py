"""Unit tests for the read-only hosted staging financial RLS gate."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_staging_financial_rls_catalog",
    ROOT / "scripts" / "check_staging_financial_rls_catalog.py",
)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def healthy_rows():
    return [
        {
            "table_name": name,
            "rls_enabled": True,
            "force_rls": True,
            "policy_count": 2,
        }
        for name in GATE.REQUIRED_TABLES
    ]


def healthy_role():
    return {"bypass_rls": False, "superuser": False}


def test_catalog_gate_accepts_complete_rls_structure_and_non_bypass_runtime_role():
    assert GATE.evaluate_catalog(healthy_rows(), healthy_role()) == []


def test_catalog_gate_fails_closed_when_any_financial_policy_is_missing():
    rows = healthy_rows()
    rows[2]["policy_count"] = 0
    blockers = GATE.evaluate_catalog(rows, healthy_role())
    assert "public.payments: no RLS policies are defined" in blockers


def test_catalog_gate_requires_force_rls_on_every_financial_table():
    rows = healthy_rows()
    rows[0]["force_rls"] = False
    blockers = GATE.evaluate_catalog(rows, healthy_role())
    assert "public.students: FORCE ROW LEVEL SECURITY is disabled" in blockers


def test_catalog_gate_rejects_missing_table_and_bypass_role():
    rows = [row for row in healthy_rows() if row["table_name"] != "receipts"]
    blockers = GATE.evaluate_catalog(rows, {"bypass_rls": True, "superuser": False})
    assert "public.receipts: table is missing" in blockers
    assert "role chikoro_runtime: BYPASSRLS is enabled" in blockers


def test_catalog_gate_rejects_superuser_runtime_role():
    blockers = GATE.evaluate_catalog(healthy_rows(), {"bypass_rls": False, "superuser": True})
    assert "role chikoro_runtime: SUPERUSER is enabled" in blockers


def test_catalog_gate_rejects_missing_runtime_role():
    blockers = GATE.evaluate_catalog(healthy_rows(), None)
    assert "role chikoro_runtime: role is missing" in blockers


def test_catalog_gate_rejects_effective_anon_select_privilege():
    row = {
        "table_name": "payments", "role_name": "anon",
        "can_select": True, "can_insert": False, "can_update": False,
        "can_delete": False, "can_truncate": False, "can_references": False,
        "can_trigger": False,
    }
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), [row])
    assert blockers == [
        "public.payments: browser role anon has effective SELECT privilege"
    ]


def test_catalog_gate_rejects_inherited_authenticated_write_privilege():
    row = {
        "table_name": "payment_allocations", "role_name": "authenticated",
        "can_select": False, "can_insert": True, "can_update": True,
        "can_delete": False, "can_truncate": False, "can_references": False,
        "can_trigger": False,
    }
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), [row])
    assert blockers == [
        "public.payment_allocations: browser role authenticated has effective INSERT privilege",
        "public.payment_allocations: browser role authenticated has effective UPDATE privilege",
    ]


def test_catalog_gate_allows_no_effective_browser_table_privileges():
    rows = [
        {
            "table_name": table, "role_name": role,
            **{f"can_{privilege.lower()}": False for privilege in GATE.PRIVILEGES},
        }
        for table in GATE.REQUIRED_TABLES
        for role in GATE.BROWSER_ROLES
    ]
    assert GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows) == []


def test_catalog_gate_rejects_unconditional_permissive_select_policy():
    policy = {
        "table_name": "payments", "policy_name": "allow_all_payments",
        "permissive": "PERMISSIVE", "cmd": "SELECT",
        "qual": "true", "with_check": None,
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), policy_rows=[policy]
    )
    assert blockers == [
        "public.payments: permissive policy allow_all_payments has unconditional USING (true)"
    ]


def test_catalog_gate_rejects_unconditional_permissive_insert_check():
    policy = {
        "table_name": "payment_allocations", "policy_name": "insert_any",
        "permissive": "PERMISSIVE", "cmd": "INSERT",
        "qual": None, "with_check": "( true )",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), policy_rows=[policy]
    )
    assert blockers == [
        "public.payment_allocations: permissive policy insert_any has unconditional WITH CHECK (true)"
    ]


def test_catalog_gate_does_not_flag_unconditional_restrictive_policy():
    policy = {
        "table_name": "payments", "policy_name": "restrictive_true",
        "permissive": "RESTRICTIVE", "cmd": "SELECT",
        "qual": "true", "with_check": None,
    }
    assert GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), policy_rows=[policy]
    ) == []


def test_catalog_gate_keeps_scoped_permissive_policy_for_semantic_rehearsal():
    policy = {
        "table_name": "payments", "policy_name": "school_scope",
        "permissive": "PERMISSIVE", "cmd": "SELECT",
        "qual": "(school_id = current_setting('app.school_id')::uuid)",
        "with_check": None,
    }
    assert GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), policy_rows=[policy]
    ) == []


def test_catalog_gate_rejects_public_default_sequence_privileges():
    row = {
        "schema_name": "public", "object_type": "sequence",
        "grantee": "PUBLIC", "privilege_type": "USAGE",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=[row]
    )
    assert blockers == [
        "default privileges: public sequence grants USAGE to PUBLIC"
    ]


def test_catalog_gate_rejects_browser_default_function_execute():
    row = {
        "schema_name": "public", "object_type": "function",
        "grantee": "authenticated", "privilege_type": "EXECUTE",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=[row]
    )
    assert blockers == [
        "default privileges: public function grants EXECUTE to authenticated"
    ]


def test_catalog_gate_rejects_public_default_table_select_for_anon():
    row = {
        "schema_name": "public", "object_type": "table",
        "grantee": "anon", "privilege_type": "SELECT",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=[row]
    )
    assert blockers == [
        "default privileges: public table grants SELECT to anon"
    ]


def test_catalog_gate_rejects_global_default_table_write_for_authenticated():
    row = {
        "schema_name": "<all schemas>", "object_type": "table",
        "grantee": "authenticated", "privilege_type": "INSERT",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=[row]
    )
    assert blockers == [
        "default privileges: <all schemas> table grants INSERT to authenticated"
    ]


def test_catalog_gate_rejects_browser_privilege_on_non_financial_public_table():
    row = {
        "table_name": "audit_logs", "role_name": "authenticated",
        "can_select": True, "can_insert": False, "can_update": False,
        "can_delete": False, "can_truncate": False, "can_references": False,
        "can_trigger": False,
    }
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), [row])
    assert blockers == [
        "public.audit_logs: browser role authenticated has effective SELECT privilege"
    ]



def test_catalog_gate_reports_complete_default_acl_matrix():
    rows = [
        {
            "schema_name": "<all schemas>", "object_type": "sequence",
            "grantee": "anon", "privilege_type": "USAGE",
        },
        {
            "schema_name": "public", "object_type": "sequence",
            "grantee": "authenticated", "privilege_type": "UPDATE",
        },
        {
            "schema_name": "<all schemas>", "object_type": "function",
            "grantee": "PUBLIC", "privilege_type": "EXECUTE",
        },
        {
            "schema_name": "public", "object_type": "function",
            "grantee": "anon", "privilege_type": "EXECUTE",
        },
        {
            "schema_name": "<all schemas>", "object_type": "table",
            "grantee": "authenticated", "privilege_type": "INSERT",
        },
        {
            "schema_name": "public", "object_type": "table",
            "grantee": "anon", "privilege_type": "SELECT",
        },
    ]
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=rows
    )
    assert blockers == [
        "default privileges: <all schemas> sequence grants USAGE to anon",
        "default privileges: public sequence grants UPDATE to authenticated",
        "default privileges: <all schemas> function grants EXECUTE to PUBLIC",
        "default privileges: public function grants EXECUTE to anon",
        "default privileges: <all schemas> table grants INSERT to authenticated",
        "default privileges: public table grants SELECT to anon",
    ]



def test_catalog_gate_rejects_public_default_table_select():
    row = {
        "schema_name": "public", "object_type": "table",
        "grantee": "PUBLIC", "privilege_type": "SELECT",
    }
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), default_acl_rows=[row]
    )
    assert blockers == [
        "default privileges: public table grants SELECT to PUBLIC"
    ]
