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
    "students",
    "invoices",
    "payments",
    "payment_allocations",
    "receipts",
)
BROWSER_ROLES = ("anon", "authenticated")
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")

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
ROLE_QUERY = text("""
    SELECT rolbypassrls AS bypass_rls, rolsuper AS superuser
      FROM pg_roles
     WHERE rolname = :role_name
""")
BROWSER_PRIVILEGE_QUERY = text("""
    SELECT c.relname AS table_name,
           r.rolname AS role_name,
           has_table_privilege(r.rolname, c.oid, 'SELECT') AS can_select,
           has_table_privilege(r.rolname, c.oid, 'INSERT') AS can_insert,
           has_table_privilege(r.rolname, c.oid, 'UPDATE') AS can_update,
           has_table_privilege(r.rolname, c.oid, 'DELETE') AS can_delete,
           has_table_privilege(r.rolname, c.oid, 'TRUNCATE') AS can_truncate,
           has_table_privilege(r.rolname, c.oid, 'REFERENCES') AS can_references,
           has_table_privilege(r.rolname, c.oid, 'TRIGGER') AS can_trigger
      FROM pg_class AS c
      JOIN pg_namespace AS n ON n.oid = c.relnamespace
      CROSS JOIN pg_roles AS r
     WHERE n.nspname = 'public'
       AND c.relkind = 'r'
       AND c.relname = ANY(CAST(:table_names AS text[]))
       AND r.rolname = ANY(CAST(:browser_roles AS text[]))
     ORDER BY c.relname, r.rolname
""")


def evaluate_catalog(table_rows, role_row, browser_privilege_rows=()):
    """Return deterministic structural and browser-privilege blockers."""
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

    for row in browser_privilege_rows:
        for privilege in PRIVILEGES:
            key = f"can_{privilege.lower()}"
            if row[key]:
                blockers.append(
                    f"public.{row['table_name']}: browser role {row['role_name']} "
                    f"has effective {privilege} privilege"
                )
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
    # libpq starts every connection read-only; this tool issues SELECT only.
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
                params = {"table_names": list(REQUIRED_TABLES)}
                table_rows = connection.execute(TABLE_QUERY, params).mappings().all()
                role_row = connection.execute(
                    ROLE_QUERY, {"role_name": RUNTIME_ROLE}
                ).mappings().first()
                browser_rows = connection.execute(
                    BROWSER_PRIVILEGE_QUERY,
                    {**params, "browser_roles": list(BROWSER_ROLES)},
                ).mappings().all()
            blockers = evaluate_catalog(table_rows, role_row, browser_rows)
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
        "browser_roles_checked": list(BROWSER_ROLES),
        "blockers": blockers,
        "scope_note": (
            "Structural and effective browser-table privileges only; policy semantics, "
            "role membership escalation, tenant context, and cross-tenant isolation "
            "require separate rehearsal tests."
        ),
    }
    print(json.dumps(result, indent=2))
    return 1 if blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
