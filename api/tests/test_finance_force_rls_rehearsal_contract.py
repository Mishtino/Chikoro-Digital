from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
READ_INSTALLER = ROOT / "scripts" / "staging_finance_read_policies.py"
WRITE_INSTALLER = ROOT / "scripts" / "staging_finance_write_policies.py"


def test_read_policy_installer_forces_and_verifies_rls_for_every_finance_table():
    source = READ_INSTALLER.read_text(encoding="utf-8")

    assert "ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY" in source
    assert "relforcerowsecurity" in source
    assert "if not forced:" in source

    expected_tables = {
        "students",
        "invoices",
        "payments",
        "invoice_lines",
        "payment_allocations",
        "receipts",
    }
    predicate_block = source.split("predicates = {", 1)[1].split(
        "for table, predicate in predicates.items():", 1
    )[0]
    for table in expected_tables:
        assert f'"{table}"' in predicate_block


def test_write_policy_installer_forces_and_verifies_school_and_audit_rls():
    source = WRITE_INSTALLER.read_text(encoding="utf-8")

    assert "ALTER TABLE public.schools FORCE ROW LEVEL SECURITY" in source
    assert "ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY" in source
    assert "relforcerowsecurity" in source
    assert "FORCE ROW LEVEL SECURITY missing for schools" in source
    assert "FORCE ROW LEVEL SECURITY missing for audit_logs" in source


def test_finance_policy_installers_reject_non_generated_runtime_role_names():
    read_source = READ_INSTALLER.read_text(encoding="utf-8")
    write_source = WRITE_INSTALLER.read_text(encoding="utf-8")

    guard = r"finance_rehearsal_[0-9a-f]{32}"
    assert guard in read_source
    assert guard in write_source
    assert "Generated local finance rehearsal role required" in read_source
    assert "Generated local finance rehearsal role required" in write_source
