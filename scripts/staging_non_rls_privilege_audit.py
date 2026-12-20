"""Read-only audit for PostgreSQL privileges that bypass row-level policies.

TRUNCATE is not governed by RLS. REFERENCES and TRIGGER are not row-filtered
operations either. This audit inventories these grants on public tables and
fails if anon, authenticated, or chikoro_runtime has any of them.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import parse_qs, urlparse

import psycopg

STAGING_HOST = "db.ysshhqbemywakuahhazb.supabase.co"
PRIVILEGE_SQL = """
SELECT c.relname::text AS table_name,
       has_table_privilege('anon', c.oid, 'TRUNCATE') AS anon_truncate,
       has_table_privilege('anon', c.oid, 'REFERENCES') AS anon_references,
       has_table_privilege('anon', c.oid, 'TRIGGER') AS anon_trigger,
       has_table_privilege('authenticated', c.oid, 'TRUNCATE') AS authenticated_truncate,
       has_table_privilege('authenticated', c.oid, 'REFERENCES') AS authenticated_references,
       has_table_privilege('authenticated', c.oid, 'TRIGGER') AS authenticated_trigger,
       CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname='chikoro_runtime')
            THEN has_table_privilege('chikoro_runtime', c.oid, 'TRUNCATE') ELSE false END
            AS runtime_truncate,
       CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname='chikoro_runtime')
            THEN has_table_privilege('chikoro_runtime', c.oid, 'REFERENCES') ELSE false END
            AS runtime_references,
       CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname='chikoro_runtime')
            THEN has_table_privilege('chikoro_runtime', c.oid, 'TRIGGER') ELSE false END
            AS runtime_trigger,
       has_table_privilege('service_role', c.oid, 'TRUNCATE') AS service_truncate,
       has_table_privilege('service_role', c.oid, 'REFERENCES') AS service_references,
       has_table_privilege('service_role', c.oid, 'TRIGGER') AS service_trigger
FROM pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind IN ('r','p')
ORDER BY c.relname
"""

def validate_target(url: str, acknowledgement: str) -> tuple[bool, str]:
    if acknowledgement != "staging-only":
        return False, "Explicit staging acknowledgement is required."
    try:
        parsed = urlparse(url)
        query = parse_qs(parsed.query, keep_blank_values=True)
        port = parsed.port
    except ValueError:
        return False, "DATABASE_URL is malformed."
    if parsed.scheme not in {"postgres", "postgresql"} or parsed.hostname != STAGING_HOST:
        return False, "Only the exact Chikoro staging PostgreSQL host is accepted."
    if port != 5432 or parsed.path.lstrip("/") != "postgres" or parsed.fragment:
        return False, "Unexpected staging database, port, or URL fragment."
    if any(k != "sslmode" for k in query) or query.get("sslmode", ["require"]) != ["require"]:
        return False, "Only sslmode=require is permitted."
    if not parsed.username or not parsed.password:
        return False, "Database credentials are required."
    return True, "Exact staging target verified."

def evaluate(rows: list[dict]) -> dict:
    privilege_columns = (
        "anon_truncate", "anon_references", "anon_trigger",
        "authenticated_truncate", "authenticated_references", "authenticated_trigger",
        "runtime_truncate", "runtime_references", "runtime_trigger",
    )
    unsafe = sorted(
        row["table_name"] for row in rows
        if any(bool(row[column]) for column in privilege_columns)
    )
    service = sorted(
        row["table_name"] for row in rows
        if any(bool(row[column]) for column in
               ("service_truncate", "service_references", "service_trigger"))
    )
    return {
        "table_count": len(rows),
        "client_or_runtime_non_rls_privilege_tables": unsafe,
        "service_role_non_rls_privilege_tables": service,
        "passed": bool(rows) and not unsafe,
        "limitations": [
            "This checks TRUNCATE, REFERENCES, and TRIGGER only; ordinary DML grants and RLS predicates require separate audits.",
            "service_role is reported separately because it is privileged and bypasses RLS; it is not an acceptable tenant runtime identity.",
        ],
    }

def inspect(url: str) -> dict:
    with psycopg.connect(url, connect_timeout=8) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(PRIVILEGE_SQL)
            columns = [column.name for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        connection.rollback()
    return evaluate(rows)

def main() -> int:
    allowed, reason = validate_target(
        os.environ.get("DATABASE_URL", ""),
        os.environ.get("CHIKORO_STAGING_AUDIT_ACK", ""),
    )
    if not allowed:
        print(f"BLOCKED: {reason}", file=sys.stderr)
        return 2
    try:
        result = inspect(os.environ["DATABASE_URL"])
    except Exception as exc:
        print(f"ERROR: privilege audit failed ({type(exc).__name__}).", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    if not result["passed"]:
        print("FAIL: non-RLS privilege gate is not satisfied.", file=sys.stderr)
        return 1
    print("PASS: no non-RLS privileges granted to client or runtime roles.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
