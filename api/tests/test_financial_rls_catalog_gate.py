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


def test_catalog_gate_accepts_complete_rls_structure_and_non_bypass_runtime_role():
    role = {"bypass_rls": False, "superuser": False}
    assert GATE.evaluate_catalog(healthy_rows(), role) == []


def test_catalog_gate_fails_closed_when_any_financial_policy_is_missing():
    rows = healthy_rows()
    payments_row = next(row for row in rows if row["table_name"] == "payments")
    payments_row["policy_count"] = 0
    blockers = GATE.evaluate_catalog(rows, {"bypass_rls": False, "superuser": False})
    assert "public.payments: no RLS policies are defined" in blockers


def test_catalog_gate_requires_force_rls_on_every_financial_table():
    rows = healthy_rows()
    rows[0]["force_rls"] = False
    blockers = GATE.evaluate_catalog(rows, {"bypass_rls": False, "superuser": False})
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


def test_catalog_gate_inventory_includes_every_financial_relation():
    assert {
        "invoices",
        "invoice_lines",
        "payments",
        "payment_allocations",
        "receipts",
        "paynow_attempts",
    }.issubset(set(GATE.REQUIRED_TABLES))


def test_catalog_gate_fails_closed_when_new_financial_relations_are_missing():
    rows = [
        row for row in healthy_rows()
        if row["table_name"] not in {"invoice_lines", "paynow_attempts"}
    ]
    blockers = GATE.evaluate_catalog(
        rows, {"bypass_rls": False, "superuser": False}
    )
    assert "public.invoice_lines: table is missing" in blockers
    assert "public.paynow_attempts: table is missing" in blockers
