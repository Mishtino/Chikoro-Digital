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
    "invoice_lines",
    "payments",
    "payment_allocations",
    "receipts",
    "paynow_attempts",
)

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


def evaluate_catalog(table_rows, role_row):
    """Return a deterministic list of structural blockers from catalog rows."""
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
                table_rows = connection.execute(
                    TABLE_QUERY, {"table_names": list(REQUIRED_TABLES)}
                ).mappings().all()
                role_row = connection.execute(
                    ROLE_QUERY, {"role_name": RUNTIME_ROLE}
                ).mappings().first()
            blockers = evaluate_catalog(table_rows, role_row)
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
