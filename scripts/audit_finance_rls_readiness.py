"""Read-only audit of financial RLS state and effective role in staging.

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
    evaluate_runtime_role,
    evaluate_privileged_role_memberships,
    validate_staging_database_url,
)


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "")
    validate_staging_database_url(
        database_url, os.environ.get("CHIKORO_STAGING_RLS_AUDIT", "")
    )

    # The API dependency set installs psycopg v3, not psycopg2.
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
            role_row = connection.execute(text("""
                SELECT current_user AS role_name,
                       r.rolsuper AS is_superuser,
                       r.rolbypassrls AS bypass_rls,
                       r.rolcanlogin AS can_login
                FROM pg_roles AS r
                WHERE r.rolname = current_user
            """)).mappings().one_or_none()
            privileged_memberships = connection.execute(text("""
                SELECT r.rolname AS role_name,
                       r.rolsuper AS is_superuser,
                       r.rolbypassrls AS bypass_rls
                FROM pg_roles AS r
                WHERE r.rolname <> current_user
                  AND (r.rolsuper OR r.rolbypassrls)
                  AND pg_has_role(current_user, r.oid, 'MEMBER')
                ORDER BY r.rolname
            """)).mappings().all()

        report = evaluate_finance_rls_catalog(rows, allocation_has_student_id)
        role_report = evaluate_runtime_role(dict(role_row) if role_row else {})
        membership_report = evaluate_privileged_role_memberships(
            [dict(row) for row in privileged_memberships]
        )
        report["effective_database_role"] = role_report
        report["privileged_role_memberships"] = membership_report
        report["blocking_findings"].extend(role_report["blocking_findings"])
        report["blocking_findings"].extend(membership_report["blocking_findings"])
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["ready"] and role_report["ready"] and membership_report["ready"] else 2
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
