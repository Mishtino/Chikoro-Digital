"""Read-only preflight for the Chikoro Digital STAGING database identity.

This deliberately accepts only the known staging Supabase database host.
It never executes DDL/DML and exits non-zero when the connected identity can
allow either the effective or login role to bypass tenant RLS, inherit role privileges, or create roles. Do not use this script with production credentials.
"""
from __future__ import annotations

import json
import os
import sys
from urllib.parse import parse_qs, urlparse

import psycopg

STAGING_HOST = "db.ysshhqbemywakuahhazb.supabase.co"
STAGING_DATABASE = "postgres"
ALLOWED_SCHEMES = {"postgres", "postgresql"}
ROLE_AUDIT_SQL = """
SELECT
    current_user AS effective_role,
    session_user AS login_role,
    role.rolsuper AS is_superuser,
    role.rolbypassrls AS bypasses_rls,
    role.rolinherit AS inherits_memberships,
    role.rolcreaterole AS can_create_roles,
    COALESCE((
        SELECT array_agg(privileged.rolname::text ORDER BY privileged.rolname)
        FROM pg_roles AS privileged
        WHERE (privileged.rolsuper OR privileged.rolbypassrls)
          AND pg_has_role(current_user, privileged.oid, 'MEMBER')
    ), ARRAY[]::text[]) AS privileged_memberships,
    login_role.rolsuper AS login_is_superuser,
    login_role.rolbypassrls AS login_bypasses_rls,
    login_role.rolinherit AS login_inherits_memberships,
    login_role.rolcreaterole AS login_can_create_roles,
    COALESCE((
        SELECT array_agg(privileged.rolname::text ORDER BY privileged.rolname)
        FROM pg_roles AS privileged
        WHERE (privileged.rolsuper OR privileged.rolbypassrls)
          AND pg_has_role(session_user, privileged.oid, 'MEMBER')
    ), ARRAY[]::text[]) AS login_privileged_memberships
FROM pg_roles AS role
JOIN pg_roles AS login_role ON login_role.rolname = session_user
WHERE role.rolname = current_user
"""


def validate_staging_database_url(database_url: str, acknowledgement: str) -> tuple[bool, str]:
    if acknowledgement != "staging-only":
        return False, "Explicit CHIKORO_STAGING_AUDIT_ACK=staging-only is required."
    if not database_url:
        return False, "DATABASE_URL is not set."
    try:
        parsed = urlparse(database_url)
        port = parsed.port
        query = parse_qs(parsed.query, keep_blank_values=True)
    except ValueError:
        return False, "DATABASE_URL is malformed."
    if parsed.scheme not in ALLOWED_SCHEMES:
        return False, "Only PostgreSQL URLs are accepted."
    if parsed.hostname != STAGING_HOST:
        return False, "Refusing any database host other than the exact Chikoro staging host."
    if port != 5432 or parsed.path.lstrip("/") != STAGING_DATABASE:
        return False, "Refusing unexpected staging database or port."
    if parsed.fragment:
        return False, "DATABASE_URL fragments are not allowed."
    if any(key != "sslmode" for key in query) or (
        "sslmode" in query and query["sslmode"] != ["require"]
    ):
        return False, "Only the sslmode=require connection option is permitted."
    if not parsed.username or not parsed.password:
        return False, "A database username and password are required."
    return True, "Exact Chikoro staging database target verified."


def inspect_runtime_role(database_url: str) -> dict:
    # READ ONLY is enforced by PostgreSQL for this transaction. The script has
    # no code path that issues DDL, DML, role changes, or migration commands.
    with psycopg.connect(database_url, connect_timeout=8) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(ROLE_AUDIT_SQL)
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("PostgreSQL did not return the effective connection role.")
            result = {
                "effective_role": row[0],
                "login_role": row[1],
                "is_superuser": bool(row[2]),
                "bypasses_rls": bool(row[3]),
                "inherits_memberships": bool(row[4]),
                "can_create_roles": bool(row[5]),
                "privileged_memberships": list(row[6] or []),
                "login_is_superuser": bool(row[7]),
                "login_bypasses_rls": bool(row[8]),
                "login_inherits_memberships": bool(row[9]),
                "login_can_create_roles": bool(row[10]),
                "login_privileged_memberships": list(row[11] or []),
            }
        connection.rollback()
    result["effective_role_least_privilege_pass"] = not (
        result["is_superuser"] or result["bypasses_rls"] or result["can_create_roles"]
        or result["inherits_memberships"] or result["privileged_memberships"]
    )
    result["login_role_least_privilege_pass"] = not (
        result["login_is_superuser"] or result["login_bypasses_rls"]
        or result["login_can_create_roles"] or result["login_inherits_memberships"]
        or result["login_privileged_memberships"]
    )
    result["least_privilege_pass"] = (
        result["effective_role_least_privilege_pass"]
        and result["login_role_least_privilege_pass"]
    )
    return result


def main() -> int:
    url = os.environ.get("DATABASE_URL", "")
    acknowledgement = os.environ.get("CHIKORO_STAGING_AUDIT_ACK", "")
    allowed, reason = validate_staging_database_url(url, acknowledgement)
    if not allowed:
        print(f"BLOCKED: {reason}", file=sys.stderr)
        return 2
    try:
        result = inspect_runtime_role(url)
    except Exception as exc:
        # Do not print connection strings or provider error payloads.
        print(f"ERROR: staging role inspection failed ({type(exc).__name__}).", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    if not result["least_privilege_pass"]:
        print("FAIL: staging login/effective role chain violates the least-privilege contract.", file=sys.stderr)
        return 1
    print("PASS: staging login/effective role chain cannot bypass RLS or inherit/create privileged roles.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
