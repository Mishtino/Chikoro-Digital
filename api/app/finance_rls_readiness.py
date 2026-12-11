"""Read-only financial RLS catalog audit and staging-target guard."""
from urllib.parse import parse_qs, urlsplit

FINANCIAL_TABLES = ("invoices", "payments", "payment_allocations")
STAGING_DB_HOST = "db.ysshhqbemywakuahhazb.supabase.co"
REQUIRED_RUNTIME_ROLE = "chikoro_api"


def validate_staging_database_url(database_url: str, approval: str) -> None:
    """Reject non-staging, non-TLS, or unapproved audit targets."""
    if approval != "yes":
        raise ValueError("Set CHIKORO_STAGING_RLS_AUDIT=yes to approve this read-only audit")
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("A PostgreSQL DATABASE_URL is required")
    if parsed.hostname != STAGING_DB_HOST:
        raise ValueError("Refusing database host outside the designated Chikoro staging project")
    if not parsed.username or not parsed.password:
        raise ValueError("DATABASE_URL must contain database credentials")
    sslmode = parse_qs(parsed.query).get("sslmode", [""])[0].lower()
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ValueError("Staging audit requires PostgreSQL TLS (sslmode=require or stronger)")


def evaluate_finance_rls_catalog(
    rows,
    allocation_has_student_id: bool,
    tenant_scope_verified: bool = False,
    role_rows=(),
) -> dict:
    """Evaluate catalog state; policy presence alone never proves tenant isolation."""
    by_name = {row["table_name"]: row for row in rows}
    roles_by_name = {row["rolname"]: row for row in role_rows}
    blocking = []
    warnings = []
    tables = []

    for table in FINANCIAL_TABLES:
        row = by_name.get(table)
        if row is None:
            blocking.append(f"Missing financial table: {table}")
            continue
        enabled = bool(row.get("rls_enabled"))
        forced = bool(row.get("rls_forced"))
        policies = int(row.get("policy_count") or 0)
        tables.append({
            "table": table,
            "rls_enabled": enabled,
            "rls_forced": forced,
            "policy_count": policies,
        })
        if not enabled:
            blocking.append(f"RLS is disabled on {table}")
        if policies == 0:
            blocking.append(f"No RLS policies exist on {table}")
        if enabled and not forced:
            warnings.append(f"FORCE ROW LEVEL SECURITY is not enabled on {table}")

    if not allocation_has_student_id:
        warnings.append(
            "payment_allocations has no student_id column; verify same-student "
            "integrity is enforced by immutable/validated database constraints"
        )

    runtime_role = roles_by_name.get(REQUIRED_RUNTIME_ROLE)
    if runtime_role is None:
        blocking.append(f"Required restricted runtime role is missing: {REQUIRED_RUNTIME_ROLE}")
    else:
        required_flags = (
            "rolsuper", "rolbypassrls", "rolcanlogin",
            "member_of_superuser_role", "member_of_bypassrls_role",
        )
        unknown_flags = [flag for flag in required_flags if not isinstance(runtime_role.get(flag), bool)]
        if unknown_flags:
            blocking.append(
                f"Runtime role {REQUIRED_RUNTIME_ROLE} has unverifiable privilege metadata: "
                + ", ".join(unknown_flags)
            )
        else:
            if runtime_role["rolsuper"]:
                blocking.append(f"Runtime role {REQUIRED_RUNTIME_ROLE} must not be a superuser")
            if runtime_role["rolbypassrls"]:
                blocking.append(f"Runtime role {REQUIRED_RUNTIME_ROLE} must not bypass RLS")
            if not runtime_role["rolcanlogin"]:
                blocking.append(f"Runtime role {REQUIRED_RUNTIME_ROLE} must support login")
            if runtime_role["member_of_superuser_role"]:
                blocking.append(
                    f"Runtime role {REQUIRED_RUNTIME_ROLE} must not inherit membership in a superuser role"
                )
            if runtime_role["member_of_bypassrls_role"]:
                blocking.append(
                    f"Runtime role {REQUIRED_RUNTIME_ROLE} must not inherit membership in a BYPASSRLS role"
                )

    if not tenant_scope_verified and not any(
        finding.startswith("No RLS policies exist on ") for finding in blocking
    ):
        blocking.append(
            "Tenant scope is unverified: policy presence is not proof of school isolation; "
            "run two-school restricted-role access tests"
        )

    return {
        "ready": not blocking,
        "blocking_findings": blocking,
        "warnings": warnings,
        "tenant_scope_verified": bool(tenant_scope_verified),
        "runtime_role": {
            "name": REQUIRED_RUNTIME_ROLE,
            "present": runtime_role is not None,
            "superuser": runtime_role.get("rolsuper") if runtime_role else None,
            "bypass_rls": runtime_role.get("rolbypassrls") if runtime_role else None,
            "can_login": runtime_role.get("rolcanlogin") if runtime_role else None,
            "member_of_superuser_role": runtime_role.get("member_of_superuser_role") if runtime_role else None,
            "member_of_bypassrls_role": runtime_role.get("member_of_bypassrls_role") if runtime_role else None,
        },
        "tables": tables,
    }
