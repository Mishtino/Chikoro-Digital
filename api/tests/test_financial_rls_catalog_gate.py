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


def healthy_constraints():
    return [
        {
            "conname": name,
            "convalidated": True,
            "owning_table": expected["owning_table"],
            "referenced_table": expected["referenced_table"],
            "definition": expected["definition"],
        }
        for name, expected in GATE.REQUIRED_COMPOSITE_FKS.items()
    ]


def healthy_role():
    return {"bypass_rls": False, "superuser": False}

def healthy_unique_constraints():
    return [
        {"owning_table": table, "definition": definition}
        for table, definition in GATE.REQUIRED_COMPOSITE_UNIQUES.items()
    ]


def test_catalog_gate_accepts_rls_runtime_role_and_validated_same_school_keys():
    assert GATE.evaluate_catalog(healthy_rows(), healthy_role(), healthy_constraints()) == []


def test_catalog_gate_fails_closed_when_any_financial_policy_is_missing():
    rows = healthy_rows()
    target = next(row for row in rows if row["table_name"] == "payments")
    target["policy_count"] = 0
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.payments: no RLS policies are defined" in blockers


def test_catalog_gate_requires_force_rls_on_every_financial_table():
    rows = healthy_rows()
    target = next(row for row in rows if row["table_name"] == "students")
    target["force_rls"] = False
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.students: FORCE ROW LEVEL SECURITY is disabled" in blockers


def test_catalog_gate_rejects_missing_table_and_bypass_role():
    rows = [row for row in healthy_rows() if row["table_name"] != "receipts"]
    role = {"bypass_rls": True, "superuser": False}
    blockers = GATE.evaluate_catalog(rows, role, healthy_constraints())
    assert "public.receipts: table is missing" in blockers
    assert "role chikoro_runtime: BYPASSRLS is enabled" in blockers


def test_catalog_gate_rejects_superuser_runtime_role():
    role = {"bypass_rls": False, "superuser": True}
    blockers = GATE.evaluate_catalog(healthy_rows(), role, healthy_constraints())
    assert "role chikoro_runtime: SUPERUSER is enabled" in blockers


def test_catalog_gate_rejects_missing_runtime_role():
    blockers = GATE.evaluate_catalog(healthy_rows(), None, healthy_constraints())
    assert "role chikoro_runtime: role is missing" in blockers


def test_catalog_gate_rejects_missing_invoice_composite_foreign_key():
    rows = [row for row in healthy_constraints() if row["conname"] != "fk_invoice_student_school"]
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert "public constraint fk_invoice_student_school: missing" in blockers


def test_catalog_gate_rejects_unvalidated_payment_composite_foreign_key():
    rows = healthy_constraints()
    rows[1]["convalidated"] = False
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert "public constraint fk_payment_student_school: constraint is not validated" in blockers


def test_catalog_gate_accepts_schema_qualified_referenced_table_name():
    rows = healthy_constraints()
    rows[0]["definition"] = (
        "FOREIGN KEY (school_id, student_id) "
        "REFERENCES public.students(school_id, id)"
    )
    assert GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows) == []


def test_catalog_gate_rejects_foreign_key_with_wrong_tenant_columns():
    rows = healthy_constraints()
    rows[0]["definition"] = "FOREIGN KEY (student_id) REFERENCES students(id)"
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert any(
        item.startswith("public constraint fk_invoice_student_school: definition is not")
        for item in blockers
    )


def test_catalog_gate_rejects_correctly_named_fk_attached_to_wrong_table():
    rows = healthy_constraints()
    rows[0]["owning_table"] = "public.payment_allocations"
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_invoice_student_school: attached to "
        "public.payment_allocations, expected public.invoices"
    ) in blockers


def test_catalog_gate_rejects_fk_referencing_wrong_table():
    rows = healthy_constraints()
    rows[1]["referenced_table"] = "public.organizations"
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_payment_student_school: references "
        "public.organizations, expected public.students"
    ) in blockers


def test_catalog_gate_rejects_fk_attached_outside_public_schema():
    rows = healthy_constraints()
    rows[0]["owning_table"] = "archive.invoices"
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert any(
        "attached to archive.invoices, expected public.invoices" in item
        for item in blockers
    )



def test_catalog_gate_selects_expected_owner_when_fk_name_is_reused():
    healthy = healthy_constraints()[0]
    unrelated = dict(healthy)
    unrelated["owning_table"] = "public.payment_allocations"
    unrelated["referenced_table"] = "public.organizations"

    for rows in ([healthy, unrelated], [unrelated, healthy]):
        assert GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows + healthy_constraints()[1:]) == []


def test_catalog_gate_rejects_ambiguous_same_name_on_expected_owner():
    rows = healthy_constraints()
    duplicate = dict(rows[0])
    rows.append(duplicate)
    blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
    assert (
        "public constraint fk_invoice_student_school: multiple constraints found "
        "on public.invoices"
    ) in blockers


def test_catalog_gate_rejects_direct_membership_in_supabase_service_role():
    membership = [{"role_name": "service_role", "superuser": False, "bypass_rls": True}]
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), membership
    )
    assert blockers == [
        "role chikoro_runtime: member of elevated role service_role"
    ]


def test_catalog_gate_rejects_transitive_membership_in_superuser_role():
    membership = [{"role_name": "postgres", "superuser": True, "bypass_rls": True}]
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), membership
    )
    assert blockers == [
        "role chikoro_runtime: member of elevated role postgres"
    ]


def test_catalog_gate_accepts_runtime_role_without_elevated_memberships():
    assert GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(), []
    ) == []


def test_role_membership_query_walks_transitive_memberships():
    sql = str(GATE.ROLE_MEMBERSHIP_QUERY).lower()
    assert "with recursive role_closure" in sql
    assert "join pg_auth_members" in sql
    assert "not membership.roleid = any(closure.path)" in sql
    assert "granted.rolsuper" in sql
    assert "granted.rolbypassrls" in sql


def test_catalog_gate_rejects_missing_paynow_attempts_table():
    rows = [row for row in healthy_rows() if row["table_name"] != "paynow_attempts"]
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.paynow_attempts: table is missing" in blockers

def test_catalog_gate_rejects_each_missing_financial_tenant_composite_foreign_key():
    for required_name in (
        "fk_allocation_payment_school",
        "fk_allocation_invoice_school",
        "fk_receipt_payment_school",
        "fk_paynow_student_school",
        "fk_paynow_invoice_school",
    ):
        rows = [
            row for row in healthy_constraints()
            if row["conname"] != required_name
        ]
        blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
        assert f"public constraint {required_name}: missing" in blockers


def test_catalog_gate_rejects_allocation_or_receipt_fk_without_school_key():
    for required_name in (
        "fk_allocation_payment_school",
        "fk_allocation_invoice_school",
        "fk_receipt_payment_school",
        "fk_paynow_student_school",
        "fk_paynow_invoice_school",
    ):
        rows = healthy_constraints()
        target = next(row for row in rows if row["conname"] == required_name)
        target["definition"] = target["definition"].replace(
            "(school_id, ", "("
        ).replace("(school_id, id)", "(id)")
        blockers = GATE.evaluate_catalog(healthy_rows(), healthy_role(), rows)
        assert any(
            item.startswith(f"public constraint {required_name}: definition is not")
            for item in blockers
        )


def test_catalog_gate_accepts_all_referenced_composite_unique_prerequisites():
    assert GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(),
        unique_constraint_rows=healthy_unique_constraints(),
    ) == []


def test_catalog_gate_rejects_each_missing_referenced_composite_unique_prerequisite():
    for required_table, definition in GATE.REQUIRED_COMPOSITE_UNIQUES.items():
        rows = [
            row for row in healthy_unique_constraints()
            if row["owning_table"] != required_table
        ]
        blockers = GATE.evaluate_catalog(
            healthy_rows(), healthy_role(), healthy_constraints(),
            unique_constraint_rows=rows,
        )
        assert (
            f"{required_table}: required unique constraint {definition} is missing"
        ) in blockers


def test_catalog_gate_rejects_single_column_unique_instead_of_school_scoped_key():
    rows = healthy_unique_constraints()
    rows[0]["definition"] = "UNIQUE (id)"
    blockers = GATE.evaluate_catalog(
        healthy_rows(), healthy_role(), healthy_constraints(),
        unique_constraint_rows=rows,
    )
    assert (
        "public.students: required unique constraint UNIQUE (school_id, id) is missing"
    ) in blockers


def test_catalog_gate_requires_schools_tenant_root():
    rows = [
        row for row in healthy_rows()
        if row["table_name"] != "schools"
    ]
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.schools: table is missing" in blockers



def test_catalog_gate_requires_policy_on_schools_tenant_root():
    rows = healthy_rows()
    target = next(row for row in rows if row["table_name"] == "schools")
    target["policy_count"] = 0
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.schools: no RLS policies are defined" in blockers


def test_catalog_gate_requires_force_rls_on_schools_tenant_root():
    rows = healthy_rows()
    target = next(row for row in rows if row["table_name"] == "schools")
    target["force_rls"] = False
    blockers = GATE.evaluate_catalog(rows, healthy_role(), healthy_constraints())
    assert "public.schools: FORCE ROW LEVEL SECURITY is disabled" in blockers



def test_policy_inventory_query_exposes_predicates_for_manual_review():
    sql = str(GATE.POLICY_QUERY).lower()
    assert "from pg_policies" in sql
    assert "tablename = any" in sql
    assert "qual" in sql
    assert "with_check" in sql
    assert "order by tablename, policyname" in sql


def test_policy_audit_rejects_unconditional_financial_policy_predicates():
    blockers = GATE.evaluate_policy_definitions([
        {
            "tablename": "payments",
            "policyname": "broad_payments",
            "cmd": "ALL",
            "qual": "true",
            "with_check": "(true)",
        }
    ])
    assert blockers == [
        "public.payments: policy broad_payments has an unconditional USING predicate",
        "public.payments: policy broad_payments has an unconditional WITH CHECK predicate",
    ]


def test_policy_audit_accepts_school_scoped_predicates():
    blockers = GATE.evaluate_policy_definitions([
        {
            "tablename": "payments",
            "policyname": "school_payments",
            "cmd": "ALL",
            "qual": "school_id = current_setting('app.school_id')::uuid",
            "with_check": "school_id = current_setting('app.school_id')::uuid",
        }
    ])
    assert blockers == []


def test_policy_audit_ignores_unrelated_tables():
    blockers = GATE.evaluate_policy_definitions([
        {
            "tablename": "unrelated_table",
            "policyname": "public_read",
            "cmd": "SELECT",
            "qual": "true",
            "with_check": None,
        }
    ])
    assert blockers == []
