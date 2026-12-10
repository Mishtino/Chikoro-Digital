"""Read-only audit of financial RLS state in the designated staging database.

Requires CHIKORO_STAGING_RLS_AUDIT=yes and a TLS-protected DATABASE_URL whose
host is the known Chikoro Digital staging database. This script issues SELECTs
only; it never creates roles, policies, tables, or migrations.
"""
import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.finance_rls_readiness import (  # noqa: E402
    evaluate_finance_rls_catalog,
    validate_staging_database_url,
)

ROLE_AUDIT_SQL = """
    SELECT runtime.rolname, runtime.rolsuper, runtime.rolbypassrls, runtime.rolcanlogin,
           EXISTS (
               SELECT 1 FROM pg_roles AS elevated
               WHERE elevated.oid <> runtime.oid
                 AND elevated.rolsuper
                 AND pg_has_role(runtime.oid, elevated.oid, 'MEMBER')
           ) AS member_of_superuser_role,
           EXISTS (
               SELECT 1 FROM pg_roles AS elevated
               WHERE elevated.oid <> runtime.oid
                 AND elevated.rolbypassrls
                 AND pg_has_role(runtime.oid, elevated.oid, 'MEMBER')
           ) AS member_of_bypassrls_role
    FROM pg_roles AS runtime
    WHERE runtime.rolname = 'chikoro_api'
"""


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "")
    validate_staging_database_url(
        database_url, os.environ.get("CHIKORO_STAGING_RLS_AUDIT", "")
    )
    engine_url = make_url(database_url).set(drivername="postgresql+psycopg")
    engine = create_engine(engine_url, pool_pre_ping=True, connect_args={"connect_timeout": 8})
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("""
                SELECT requested.table_name,
                       COALESCE(c.relrowsecurity, false) AS rls_enabled,
                       COALESCE(c.relforcerowsecurity, false) AS rls_forced,
                       COUNT(DISTINCT p.policyname) AS policy_count
                FROM (VALUES ('invoices'), ('payments'), ('payment_allocations'))
                     AS requested(table_name)
                LEFT JOIN pg_class c
                  ON c.relname = requested.table_name
                 AND c.relnamespace = 'public'::regnamespace
                LEFT JOIN pg_policies p
                  ON p.schemaname = 'public'
                 AND p.tablename = requested.table_name
                GROUP BY requested.table_name, c.relrowsecurity, c.relforcerowsecurity
                ORDER BY requested.table_name
            """)).mappings().all()
            allocation_has_student_id = connection.execute(text("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'payment_allocations'
                      AND column_name = 'student_id'
                )
            """)).scalar_one()
            role_rows = connection.execute(text(ROLE_AUDIT_SQL)).mappings().all()

        report = evaluate_finance_rls_catalog(
            rows, allocation_has_student_id, role_rows=role_rows
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["ready"] else 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
