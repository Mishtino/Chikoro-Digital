"""Read-only RLS/policy coverage audit for Chikoro Digital STAGING.

The audit accepts only the known staging Supabase endpoint and requires an
explicit acknowledgement. It performs catalog SELECTs inside a READ ONLY
transaction; it never changes roles, grants, policies, schema, or data.

A passing inventory is not proof that policy predicates enforce tenant
boundaries. Cross-school authorization still requires separate integration
tests using the actual application identity.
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

RLS_COVERAGE_SQL = """
SELECT
    c.relname::text AS table_name,
    owner.rolname::text AS table_owner,
    c.relrowsecurity AS rls_enabled,
    c.relforcerowsecurity AS force_rls,
    (SELECT count(*)::integer
       FROM pg_policies AS p
      WHERE p.schemaname = n.nspname AND p.tablename = c.relname
    ) AS policy_count,
    (
        has_table_privilege('anon', c.oid, 'SELECT')
        OR has_table_privilege('anon', c.oid, 'INSERT')
        OR has_table_privilege('anon', c.oid, 'UPDATE')
        OR has_table_privilege('anon', c.oid, 'DELETE')
        OR has_table_privilege('anon', c.oid, 'TRUNCATE')
        OR has_table_privilege('anon', c.oid, 'REFERENCES')
        OR has_table_privilege('anon', c.oid, 'TRIGGER')
        OR has_table_privilege('anon', c.oid, 'MAINTAIN')
    ) AS anon_has_table_privileges,
    (
        has_table_privilege('authenticated', c.oid, 'SELECT')
        OR has_table_privilege('authenticated', c.oid, 'INSERT')
        OR has_table_privilege('authenticated', c.oid, 'UPDATE')
        OR has_table_privilege('authenticated', c.oid, 'DELETE')
        OR has_table_privilege('authenticated', c.oid, 'TRUNCATE')
        OR has_table_privilege('authenticated', c.oid, 'REFERENCES')
        OR has_table_privilege('authenticated', c.oid, 'TRIGGER')
        OR has_table_privilege('authenticated', c.oid, 'MAINTAIN')
    ) AS authenticated_has_table_privileges,
    (
        has_table_privilege('service_role', c.oid, 'SELECT')
        OR has_table_privilege('service_role', c.oid, 'INSERT')
        OR has_table_privilege('service_role', c.oid, 'UPDATE')
        OR has_table_privilege('service_role', c.oid, 'DELETE')
        OR has_table_privilege('service_role', c.oid, 'TRUNCATE')
        OR has_table_privilege('service_role', c.oid, 'REFERENCES')
        OR has_table_privilege('service_role', c.oid, 'TRIGGER')
        OR has_table_privilege('service_role', c.oid, 'MAINTAIN')
    ) AS service_role_has_table_privileges,
    EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chikoro_runtime')
        AS runtime_role_exists,
    (owner.rolname = 'chikoro_runtime') AS runtime_role_owns_table,
    COALESCE((
        SELECT rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb
        FROM pg_roles WHERE rolname = 'chikoro_runtime'
    ), true) AS runtime_role_has_elevated_privileges,
    EXISTS (
        SELECT 1
        FROM pg_roles AS runtime
        CROSS JOIN pg_roles AS elevated
        WHERE runtime.rolname = 'chikoro_runtime'
          AND elevated.rolname <> runtime.rolname
          AND (elevated.rolsuper OR elevated.rolbypassrls
               OR elevated.rolcreaterole OR elevated.rolcreatedb)
          AND pg_has_role(runtime.oid, elevated.oid, 'USAGE')
    ) AS runtime_role_has_elevated_membership,
    EXISTS (
        SELECT 1
        FROM pg_roles AS runtime
        CROSS JOIN pg_roles AS elevated
        WHERE runtime.rolname = 'chikoro_runtime'
          AND elevated.rolname <> runtime.rolname
          AND (elevated.rolsuper OR elevated.rolbypassrls
               OR elevated.rolcreaterole OR elevated.rolcreatedb)
          AND pg_has_role(runtime.oid, elevated.oid, 'SET')
    ) AS runtime_role_can_set_elevated_membership,
    CASE WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chikoro_runtime')
         THEN (
            has_table_privilege('chikoro_runtime', c.oid, 'SELECT')
            OR has_table_privilege('chikoro_runtime', c.oid, 'INSERT')
            OR has_table_privilege('chikoro_runtime', c.oid, 'UPDATE')
            OR has_table_privilege('chikoro_runtime', c.oid, 'DELETE')
            OR has_table_privilege('chikoro_runtime', c.oid, 'TRUNCATE')
            OR has_table_privilege('chikoro_runtime', c.oid, 'REFERENCES')
            OR has_table_privilege('chikoro_runtime', c.oid, 'TRIGGER')
            OR has_table_privilege('chikoro_runtime', c.oid, 'MAINTAIN')
         )
         ELSE false
    END AS runtime_role_has_table_privileges
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
JOIN pg_roles AS owner ON owner.oid = c.relowner
WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
ORDER BY c.relname
"""

# Views can execute with their owner's privileges by default, bypassing the
# caller's table privileges and potentially bypassing tenant RLS. Materialized
# views do not support RLS. Audit them separately from tables because their
# relrowsecurity/force_rls flags are not meaningful tenant safeguards.
PUBLIC_VIEW_PRIVILEGE_SQL = """
SELECT
    c.relname::text AS relation_name,
    c.relkind::text AS relation_kind,
    COALESCE(c.reloptions @> ARRAY['security_invoker=true'], false)
        AS security_invoker,
    has_table_privilege('anon', c.oid, 'SELECT') AS anon_can_select,
    has_table_privilege('authenticated', c.oid, 'SELECT')
        AS authenticated_can_select
FROM pg_class AS c
JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind IN ('v', 'm')
ORDER BY c.relname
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



DEFAULT_TABLE_PRIVILEGE_SQL = """
SELECT owner.rolname::text AS owner_role,
       COALESCE(grantee.rolname, 'PUBLIC')::text AS grantee,
       acl.privilege_type::text AS privilege_type,
       acl.is_grantable
FROM pg_default_acl AS defaults
JOIN pg_namespace AS namespace ON namespace.oid = defaults.defaclnamespace
JOIN pg_roles AS owner ON owner.oid = defaults.defaclrole
CROSS JOIN LATERAL aclexplode(defaults.defaclacl) AS acl
LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
WHERE namespace.nspname = 'public'
  AND defaults.defaclobjtype = 'r'
  AND (acl.grantee = 0 OR grantee.rolname IN ('anon', 'authenticated'))
ORDER BY owner.rolname, grantee.rolname NULLS FIRST, acl.privilege_type
"""


DEFAULT_FUNCTION_PRIVILEGE_SQL = """
SELECT owner.rolname::text AS owner_role,
       COALESCE(grantee.rolname, 'PUBLIC')::text AS grantee,
       acl.privilege_type::text AS privilege_type,
       acl.is_grantable
FROM pg_default_acl AS defaults
JOIN pg_namespace AS namespace ON namespace.oid = defaults.defaclnamespace
JOIN pg_roles AS owner ON owner.oid = defaults.defaclrole
CROSS JOIN LATERAL aclexplode(defaults.defaclacl) AS acl
LEFT JOIN pg_roles AS grantee ON grantee.oid = acl.grantee
WHERE namespace.nspname = 'public'
  AND defaults.defaclobjtype = 'f'
  AND (acl.grantee = 0 OR grantee.rolname IN ('anon', 'authenticated'))
ORDER BY owner.rolname, grantee.rolname NULLS FIRST, acl.privilege_type
"""


def evaluate_default_table_privileges(rows: list[dict]) -> dict:
    grants = sorted({f"{row['grantee']}:{row['privilege_type']}" for row in rows})
    return {
        "browser_default_table_privileges": grants,
        "passed": not grants,
        "limitations": [
            "Existing object grants are audited separately.",
            "Schema USAGE and function EXECUTE defaults are separate privilege surfaces.",
        ],
    }


def evaluate_default_function_privileges(rows: list[dict]) -> dict:
    """Fail when browser roles or PUBLIC inherit EXECUTE on future public functions."""
    grants = sorted({f"{row['grantee']}:{row['privilege_type']}" for row in rows})
    return {
        "browser_default_function_privileges": grants,
        "passed": not grants,
        "limitations": [
            "Existing function ACLs and SECURITY DEFINER search_path safety are audited separately.",
        ],
    }


PUBLIC_SECURITY_DEFINER_FUNCTION_SQL = """
SELECT
    n.nspname::text AS schema_name,
    p.proname::text AS function_name,
    pg_get_function_identity_arguments(p.oid)::text AS identity_arguments,
    p.proconfig AS function_settings,
    has_function_privilege('anon', p.oid, 'EXECUTE') AS anon_can_execute,
    has_function_privilege('authenticated', p.oid, 'EXECUTE')
        AS authenticated_can_execute
FROM pg_proc AS p
JOIN pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
  AND p.prokind = 'f'
  AND p.prosecdef
ORDER BY n.nspname, p.proname, identity_arguments
"""


def evaluate_public_security_definer_functions(rows: list[dict]) -> dict:
    """Fail browser-callable SECURITY DEFINER functions without a pinned safe path."""
    exposed = []
    unsafe_search_path = []
    for row in rows:
        if not (row["anon_can_execute"] or row["authenticated_can_execute"]):
            continue
        identity = "{}.{}({})".format(row["schema_name"], row["function_name"], row["identity_arguments"])
        exposed.append(identity)
        settings = row.get("function_settings") or []
        paths = [item.split("=", 1)[1].strip() for item in settings
                 if item.lower().startswith("search_path=")]
        if not paths:
            unsafe_search_path.append(identity)
            continue
        path = paths[-1].lower().replace(" ", "")
        if "public" in path.split(",") or "$user" in path or not path.endswith("pg_temp"):
            unsafe_search_path.append(identity)
    return {
        "browser_executable_security_definer_functions": sorted(exposed),
        "security_definer_functions_without_safe_search_path": sorted(unsafe_search_path),
        "passed": not unsafe_search_path,
        "limitations": [
            "Only SECURITY DEFINER functions in the exposed public schema are inventoried.",
            "Function body authorization and dynamic SQL require separate code review.",
        ],
    }


def evaluate_coverage(rows: list[dict]) -> dict:
    """Summarize catalog rows without treating service_role as a tenant role."""
    rls_disabled = sorted(row["table_name"] for row in rows if not row["rls_enabled"])
    force_rls_disabled = sorted(row["table_name"] for row in rows if not row["force_rls"])
    without_policies = sorted(row["table_name"] for row in rows if row["policy_count"] == 0)
    client_grants_without_policies = sorted(
        row["table_name"] for row in rows
        if row["policy_count"] == 0 and (
            row["anon_has_table_privileges"] or row["authenticated_has_table_privileges"]
        )
    )
    runtime_grants_without_policies = sorted(
        row["table_name"] for row in rows
        if row["policy_count"] == 0 and row["runtime_role_has_table_privileges"]
    )
    runtime_role_exists = bool(rows) and all(row["runtime_role_exists"] for row in rows)
    runtime_role_has_elevated_privileges = bool(rows) and any(
        row["runtime_role_has_elevated_privileges"] for row in rows
    )
    runtime_owned_without_force = sorted(
        row['table_name'] for row in rows
        if row['runtime_role_owns_table'] and not row['force_rls']
    )
    runtime_role_has_elevated_membership = bool(rows) and any(
        row["runtime_role_has_elevated_membership"] for row in rows
    )
    runtime_role_can_set_elevated_membership = bool(rows) and any(
        row["runtime_role_can_set_elevated_membership"] for row in rows
    )
    runtime_identity_blockers = []
    if not runtime_role_exists:
        runtime_identity_blockers.append(
            "Dedicated chikoro_runtime role is missing; provision and validate it "
            "in staging before configuring the application database connection."
        )
    if runtime_role_has_elevated_privileges or runtime_role_has_elevated_membership or runtime_role_can_set_elevated_membership:
        runtime_identity_blockers.append(
            "chikoro_runtime has direct or inherited elevated privileges; remove "
            "unsafe attributes and memberships before release."
        )
    if runtime_owned_without_force:
        runtime_identity_blockers.append(
            "Runtime-owned tables lack FORCE ROW LEVEL SECURITY: "
            + ", ".join(runtime_owned_without_force)
        )
    return {
        "table_count": len(rows),
        "rls_disabled_tables": rls_disabled,
        "force_rls_disabled_tables": force_rls_disabled,
        "tables_without_policies": without_policies,
        "client_grants_without_policies": client_grants_without_policies,
        "runtime_grants_without_policies": runtime_grants_without_policies,
        "service_role_grant_tables": sorted(
            row["table_name"] for row in rows if row["service_role_has_table_privileges"]
        ),
        "runtime_role_exists": runtime_role_exists,
        "runtime_role_has_elevated_privileges": runtime_role_has_elevated_privileges,
        "runtime_owned_tables_without_force_rls": runtime_owned_without_force,
        "runtime_role_has_elevated_membership": runtime_role_has_elevated_membership,
        "runtime_role_can_set_elevated_membership": runtime_role_can_set_elevated_membership,
        "runtime_identity_blockers": runtime_identity_blockers,
        "runtime_role_grant_tables": sorted(
            row["table_name"] for row in rows if row["runtime_role_has_table_privileges"]
        ),
        "passed": bool(rows) and runtime_role_exists and not rls_disabled
        and not client_grants_without_policies and not runtime_grants_without_policies
        and not runtime_role_has_elevated_privileges
        and not runtime_role_has_elevated_membership
        and not runtime_role_can_set_elevated_membership
        and not runtime_owned_without_force,
        "limitations": [
            "Policy count does not validate policy predicates or cross-school isolation.",
            "service_role bypasses RLS; its grants do not establish a safe tenant runtime.",
            "Runtime-owned tables require FORCE ROW LEVEL SECURITY because table owners otherwise bypass RLS.",
        ],
    }


def evaluate_public_view_privileges(rows: list[dict]) -> dict:
    """Fail on browser-readable owner-context views and all browser-readable materialized views."""
    unsafe = sorted(
        row["relation_name"] for row in rows
        if (row["anon_can_select"] or row["authenticated_can_select"])
        and (row["relation_kind"] == "m" or not row["security_invoker"])
    )
    invoker_views = sorted(
        row["relation_name"] for row in rows
        if row["relation_kind"] == "v" and row["security_invoker"]
        and (row["anon_can_select"] or row["authenticated_can_select"])
    )
    return {
        "view_count": len(rows),
        "unsafe_browser_readable_views": unsafe,
        "security_invoker_views_requiring_predicate_validation": invoker_views,
        "passed": not unsafe,
        "limitations": [
            "Security-invoker views still require separate tenant-predicate integration tests.",
            "Materialized views do not enforce row-level security.",
        ],
    }


def inspect_rls_coverage(database_url: str) -> dict:
    with psycopg.connect(database_url, connect_timeout=8) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(RLS_COVERAGE_SQL)
            columns = [column.name for column in cursor.description]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            cursor.execute(PUBLIC_VIEW_PRIVILEGE_SQL)
            view_columns = [column.name for column in cursor.description]
            view_rows = [dict(zip(view_columns, row)) for row in cursor.fetchall()]
            cursor.execute(DEFAULT_TABLE_PRIVILEGE_SQL)
            default_columns = [column.name for column in cursor.description]
            default_rows = [dict(zip(default_columns, row)) for row in cursor.fetchall()]
            cursor.execute(DEFAULT_FUNCTION_PRIVILEGE_SQL)
            function_columns = [column.name for column in cursor.description]
            function_rows = [dict(zip(function_columns, row)) for row in cursor.fetchall()]
            cursor.execute(PUBLIC_SECURITY_DEFINER_FUNCTION_SQL)
            definer_columns = [column.name for column in cursor.description]
            definer_rows = [dict(zip(definer_columns, row)) for row in cursor.fetchall()]
        connection.rollback()
    result = evaluate_coverage(rows)
    view_result = evaluate_public_view_privileges(view_rows)
    default_result = evaluate_default_table_privileges(default_rows)
    function_result = evaluate_default_function_privileges(function_rows)
    definer_result = evaluate_public_security_definer_functions(definer_rows)
    result["public_view_audit"] = view_result
    result["default_table_privilege_audit"] = default_result
    result["default_function_privilege_audit"] = function_result
    result["public_security_definer_function_audit"] = definer_result
    result["passed"] = (result["passed"] and view_result["passed"]
                        and default_result["passed"] and function_result["passed"]
                        and definer_result["passed"])
    return result


def main() -> int:
    allowed, reason = validate_staging_database_url(
        os.environ.get("DATABASE_URL", ""),
        os.environ.get("CHIKORO_STAGING_AUDIT_ACK", ""),
    )
    if not allowed:
        print(f"BLOCKED: {reason}", file=sys.stderr)
        return 2
    try:
        result = inspect_rls_coverage(os.environ["DATABASE_URL"])
    except Exception as exc:
        print(f"ERROR: staging RLS coverage inspection failed ({type(exc).__name__}).", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    if not result["passed"]:
        print("FAIL: staging RLS coverage release gate is not satisfied.", file=sys.stderr)
        return 1
    print("PASS: table and public-view inventory gates satisfied; tenant predicate validation remains separate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
