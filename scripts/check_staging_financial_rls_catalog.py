"""Read-only structural release gate for the hosted Chikoro staging database.

This reports catalog state only. It does not create roles, policies, grants,
change table settings, or apply migrations. A green result is not proof that
policy predicates are semantically correct; those still require isolation tests.
"""
from __future__ import annotations

import json
import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

STAGING_PROJECT_REF = "ysshhqbemywakuahhazb"
STAGING_DB_HOST = f"db.{STAGING_PROJECT_REF}.supabase.co"
RUNTIME_ROLE = "chikoro_runtime"
REQUIRED_TABLES = (
    "schools",
    "students",
    "invoices",
    "payments",
    "payment_allocations",
    "receipts",
    "paynow_attempts",
)
REQUIRED_COMPOSITE_UNIQUES = {
    "public.students": "UNIQUE (school_id, id)",
    "public.invoices": "UNIQUE (school_id, id)",
    "public.payments": "UNIQUE (school_id, id)",
}

REQUIRED_COMPOSITE_FKS = {
    "fk_invoice_student_school": {
        "owning_table": "public.invoices",
        "referenced_table": "public.students",
        "definition": "FOREIGN KEY (school_id, student_id) REFERENCES students(school_id, id)",
    },
    "fk_payment_student_school": {
        "owning_table": "public.payments",
        "referenced_table": "public.students",
        "definition": "FOREIGN KEY (school_id, student_id) REFERENCES students(school_id, id)",
    },
    "fk_allocation_payment_school": {
        "owning_table": "public.payment_allocations",
        "referenced_table": "public.payments",
        "definition": "FOREIGN KEY (school_id, payment_id) REFERENCES payments(school_id, id)",
    },
    "fk_allocation_invoice_school": {
        "owning_table": "public.payment_allocations",
        "referenced_table": "public.invoices",
        "definition": "FOREIGN KEY (school_id, invoice_id) REFERENCES invoices(school_id, id)",
    },
    "fk_receipt_payment_school": {
        "owning_table": "public.receipts",
        "referenced_table": "public.payments",
        "definition": "FOREIGN KEY (school_id, payment_id) REFERENCES payments(school_id, id)",
    },
    "fk_paynow_student_school": {
        "owning_table": "public.paynow_attempts",
        "referenced_table": "public.students",
        "definition": "FOREIGN KEY (school_id, student_id) REFERENCES students(school_id, id)",
    },
    "fk_paynow_invoice_school": {
        "owning_table": "public.paynow_attempts",
        "referenced_table": "public.invoices",
        "definition": "FOREIGN KEY (school_id, invoice_id) REFERENCES invoices(school_id, id)",
    },
}

TABLE_QUERY = text("""
    SELECT c.relname AS table_name,
           c.relrowsecurity AS rls_enabled,
           c.relforcerowsecurity AS force_rls,
           COUNT(p.policyname)::integer AS policy_count
      FROM pg_class AS c
      JOIN pg_namespace AS n ON n.oid = c.relnamespace
      LEFT JOIN pg_policies AS p
        ON p.schemaname = n.nspname AND p.tablename = c.relname
     WHERE n.nspname = 'public'
       AND c.relkind = 'r'
       AND c.relname = ANY(CAST(:table_names AS text[]))
     GROUP BY c.relname, c.relrowsecurity, c.relforcerowsecurity
     ORDER BY c.relname
""")
POLICY_QUERY = text("""
    SELECT schemaname,
           tablename,
           policyname,
           permissive,
           roles,
           cmd,
           qual,
           with_check
      FROM pg_policies
     WHERE schemaname = 'public'
       AND tablename = ANY(CAST(:table_names AS text[]))
     ORDER BY tablename, policyname
""")

ROLE_QUERY = text("""
    SELECT rolbypassrls AS bypass_rls, rolsuper AS superuser
      FROM pg_roles
     WHERE rolname = :role_name
""")
ROLE_MEMBERSHIP_QUERY = text("""
    WITH RECURSIVE role_closure(role_oid, path) AS (
        SELECT r.oid, ARRAY[r.oid]
          FROM pg_roles AS r
         WHERE r.rolname = :role_name
        UNION ALL
        SELECT membership.roleid, closure.path || membership.roleid
          FROM role_closure AS closure
          JOIN pg_auth_members AS membership
            ON membership.member = closure.role_oid
         WHERE NOT membership.roleid = ANY(closure.path)
    )
    SELECT DISTINCT granted.rolname AS role_name,
           granted.rolsuper AS superuser,
           granted.rolbypassrls AS bypass_rls
      FROM role_closure AS closure
      JOIN pg_roles AS granted ON granted.oid = closure.role_oid
     WHERE granted.rolname <> :role_name
       AND (
           granted.rolsuper
           OR granted.rolbypassrls
           OR granted.rolname = ANY(CAST(:elevated_role_names AS text[]))
       )
     ORDER BY granted.rolname
""")
ELEVATED_ROLE_NAMES = (
    "service_role", "supabase_admin", "postgres",
    "pg_read_all_data", "pg_write_all_data",
    "pg_read_server_files", "pg_write_server_files",
    "pg_execute_server_program", "pg_read_all_settings",
    "pg_read_all_stats", "pg_monitor", "pg_signal_backend",
    "pg_database_owner",
)
CONSTRAINT_QUERY = text("""
    SELECT con.conname,
           con.convalidated,
           owning_ns.nspname || '.' || owning.relname AS owning_table,
           referenced_ns.nspname || '.' || referenced.relname AS referenced_table,
           pg_get_constraintdef(con.oid) AS definition
      FROM pg_constraint AS con
      JOIN pg_class AS owning ON owning.oid = con.conrelid
      JOIN pg_namespace AS owning_ns ON owning_ns.oid = owning.relnamespace
      JOIN pg_class AS referenced ON referenced.oid = con.confrelid
      JOIN pg_namespace AS referenced_ns ON referenced_ns.oid = referenced.relnamespace
     WHERE con.connamespace = 'public'::regnamespace
       AND con.conname = ANY(CAST(:constraint_names AS text[]))
       AND con.contype = 'f'
     ORDER BY con.conname, owning_ns.nspname, owning.relname
""")


UNIQUE_QUERY = text("""
    SELECT con.conname,
           owning_ns.nspname || '.' || owning.relname AS owning_table,
           pg_get_constraintdef(con.oid) AS definition
      FROM pg_constraint AS con
      JOIN pg_class AS owning ON owning.oid = con.conrelid
      JOIN pg_namespace AS owning_ns ON owning_ns.oid = owning.relnamespace
     WHERE con.connamespace = 'public'::regnamespace
       AND con.contype = 'u'
       AND owning_ns.nspname || '.' || owning.relname = ANY(CAST(:table_names AS text[]))
     ORDER BY owning_ns.nspname, owning.relname, con.conname
""")

def _normalized_definition(definition):
    return " ".join(str(definition).lower().replace("public.", "").split())


def evaluate_policy_definitions(policy_rows):
    """Reject explicitly unconditional predicates on protected financial tables.

    This is a conservative structural guard, not a SQL policy proof. Complex
    expressions still require manual review and cross-tenant integration tests.
    """
    blockers = []
    for row in policy_rows or ():
        table = row.get("tablename")
        if table not in REQUIRED_TABLES:
            continue
        command = str(row.get("cmd") or "").upper()
        policy_name = row.get("policyname") or "<unnamed>"
        using = " ".join(str(row.get("qual") or "").strip().lower().split())
        check = " ".join(str(row.get("with_check") or "").strip().lower().split())
        if command in ("SELECT", "UPDATE", "DELETE", "ALL") and using in ("true", "(true)"):
            blockers.append(
                f"public.{table}: policy {policy_name} has an unconditional USING predicate"
            )
        if command in ("INSERT", "UPDATE", "ALL") and check in ("true", "(true)"):
            blockers.append(
                f"public.{table}: policy {policy_name} has an unconditional WITH CHECK predicate"
            )
    return blockers


def evaluate_catalog(
    table_rows, role_row, constraint_rows, elevated_membership_rows=(),
    unique_constraint_rows=None, policy_rows=None,
):
    """Return deterministic structural and same-school FK blockers."""
    by_name = {row["table_name"]: row for row in table_rows}
    blockers = []
    for table in REQUIRED_TABLES:
        row = by_name.get(table)
        if row is None:
            blockers.append(f"public.{table}: table is missing")
            continue
        if not row["rls_enabled"]:
            blockers.append(f"public.{table}: RLS is disabled")
        if not row["force_rls"]:
            blockers.append(f"public.{table}: FORCE ROW LEVEL SECURITY is disabled")
        if int(row["policy_count"]) < 1:
            blockers.append(f"public.{table}: no RLS policies are defined")
    if role_row is None:
        blockers.append(f"role {RUNTIME_ROLE}: role is missing")
    else:
        if role_row["bypass_rls"]:
            blockers.append(f"role {RUNTIME_ROLE}: BYPASSRLS is enabled")
        if role_row["superuser"]:
            blockers.append(f"role {RUNTIME_ROLE}: SUPERUSER is enabled")

    for membership in elevated_membership_rows:
        blockers.append(
            f"role {RUNTIME_ROLE}: member of elevated role {membership['role_name']}"
        )

    if unique_constraint_rows is not None:
        unique_definitions = {
            (row["owning_table"], _normalized_definition(row["definition"]))
            for row in unique_constraint_rows
        }
        for table, definition in REQUIRED_COMPOSITE_UNIQUES.items():
            expected_definition = _normalized_definition(definition)
            if (table, expected_definition) not in unique_definitions:
                blockers.append(
                    f"{table}: required unique constraint {definition} is missing"
                )

    constraints_by_name = {}
    for row in constraint_rows:
        constraints_by_name.setdefault(row["conname"], []).append(row)

    for name, expected in REQUIRED_COMPOSITE_FKS.items():
        named_rows = constraints_by_name.get(name, [])
        if not named_rows:
            blockers.append(f"public constraint {name}: missing")
            continue

        # PostgreSQL constraint names are scoped to a relation, not a schema.
        # Select by the expected owning relation instead of letting a dict
        # comprehension arbitrarily discard same-named constraints elsewhere.
        owner_matches = [
            candidate for candidate in named_rows
            if candidate["owning_table"] == expected["owning_table"]
        ]
        if len(owner_matches) > 1:
            blockers.append(
                f"public constraint {name}: multiple constraints found on "
                f"{expected['owning_table']}"
            )
            continue
        if owner_matches:
            row = owner_matches[0]
        else:
            row = sorted(
                named_rows,
                key=lambda candidate: (
                    candidate["owning_table"],
                    candidate["referenced_table"],
                    candidate["definition"],
                ),
            )[0]
        if not row["convalidated"]:
            blockers.append(f"public constraint {name}: constraint is not validated")
        if row["owning_table"] != expected["owning_table"]:
            blockers.append(
                f"public constraint {name}: attached to {row['owning_table']}, "
                f"expected {expected['owning_table']}"
            )
        if row["referenced_table"] != expected["referenced_table"]:
            blockers.append(
                f"public constraint {name}: references {row['referenced_table']}, "
                f"expected {expected['referenced_table']}"
            )
        actual = _normalized_definition(row["definition"])
        definition = _normalized_definition(expected["definition"])
        if definition not in actual:
            blockers.append(
                f"public constraint {name}: definition is not the required same-school foreign key"
            )
    blockers.extend(evaluate_policy_definitions(policy_rows))
    return blockers


def _staging_engine():
    project_ref = os.environ.get("CHIKORO_STAGING_PROJECT_REF", "")
    database_url = os.environ.get("CHIKORO_STAGING_DATABASE_URL", "")
    if project_ref != STAGING_PROJECT_REF:
        raise RuntimeError("CHIKORO_STAGING_PROJECT_REF must identify the approved staging project")
    if not database_url:
        raise RuntimeError("CHIKORO_STAGING_DATABASE_URL is required")
    url = make_url(database_url)
    if url.host != STAGING_DB_HOST:
        raise RuntimeError("Refusing database host that is not the approved staging project")
    if url.database not in ("postgres", "postgresql"):
        raise RuntimeError("Refusing unexpected staging database name")
    return create_engine(
        url,
        connect_args={"options": "-c default_transaction_read_only=on"},
        pool_pre_ping=True,
    )


def main():
    try:
        engine = _staging_engine()
        try:
            with engine.connect() as connection:
                table_rows = connection.execute(
                    TABLE_QUERY, {"table_names": list(REQUIRED_TABLES)}
                ).mappings().all()
                policy_rows = connection.execute(
                    POLICY_QUERY,
                    {"table_names": list(REQUIRED_TABLES)},
                ).mappings().all()
                role_row = connection.execute(
                    ROLE_QUERY, {"role_name": RUNTIME_ROLE}
                ).mappings().first()
                constraint_rows = connection.execute(
                    CONSTRAINT_QUERY,
                    {"constraint_names": list(REQUIRED_COMPOSITE_FKS)},
                ).mappings().all()
                unique_constraint_rows = connection.execute(
                    UNIQUE_QUERY,
                    {"table_names": list(REQUIRED_COMPOSITE_UNIQUES)},
                ).mappings().all()
                elevated_membership_rows = connection.execute(
                    ROLE_MEMBERSHIP_QUERY,
                    {
                        "role_name": RUNTIME_ROLE,
                        "elevated_role_names": list(ELEVATED_ROLE_NAMES),
                    },
                ).mappings().all()
            blockers = evaluate_catalog(
                table_rows, role_row, constraint_rows, elevated_membership_rows,
                unique_constraint_rows, policy_rows,
            )
        finally:
            engine.dispose()
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}, indent=2))
        return 2

    result = {
        "status": "BLOCKED" if blockers else "STRUCTURAL_CHECK_PASSED",
        "project_ref": STAGING_PROJECT_REF,
        "tables_checked": list(REQUIRED_TABLES),
        "runtime_role": RUNTIME_ROLE,
        "composite_foreign_keys_checked": list(REQUIRED_COMPOSITE_FKS),
        "composite_unique_constraints_checked": list(REQUIRED_COMPOSITE_UNIQUES),
        "policy_definitions": [dict(row) for row in policy_rows],
        "blockers": blockers,
        "scope_note": (
            "Catalog structure only; policy semantics, grants, effective role behavior, "
            "and cross-tenant isolation require separate rehearsal tests."
        ),
    }
    print(json.dumps(result, indent=2))
    return 1 if blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
