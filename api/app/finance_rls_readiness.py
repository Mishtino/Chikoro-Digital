"""Read-only financial RLS catalog audit and staging-target guard."""
from urllib.parse import parse_qs, urlsplit

FINANCIAL_TABLES = ("invoices", "payments", "payment_allocations")
STAGING_DB_HOST = "db.ysshhqbemywakuahhazb.supabase.co"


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


def evaluate_runtime_role(row: dict) -> dict:
    """Fail closed unless the effective database identity is non-privileged."""
    role = str(row.get("role_name") or "")
    is_superuser = bool(row.get("is_superuser"))
    bypass_rls = bool(row.get("bypass_rls"))
    can_login = bool(row.get("can_login"))
    blocking = []
    if not role:
        blocking.append("Effective database role could not be identified")
    if is_superuser:
        blocking.append(f"Effective database role {role!r} is SUPERUSER")
    if bypass_rls:
        blocking.append(f"Effective database role {role!r} has BYPASSRLS")
    if not can_login:
        blocking.append(f"Effective database role {role!r} cannot LOGIN")
    return {
        "role_name": role or None,
        "is_superuser": is_superuser,
        "bypass_rls": bypass_rls,
        "can_login": can_login,
        "ready": bool(role) and not blocking,
        "blocking_findings": blocking,
    }


def evaluate_finance_rls_catalog(rows, allocation_has_student_id: bool) -> dict:
    """Evaluate catalog state without claiming to prove tenant isolation.

    Catalog metadata cannot establish that policy expressions isolate schools.
    This read-only evaluator therefore never accepts a caller-supplied Boolean
    as proof. A separate, authenticated two-school integration test must be
    designed and reviewed before this gate can ever report READY.
    """
    by_name = {row["table_name"]: row for row in rows}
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

    blocking.append(
        "Tenant isolation is NOT verified by this catalog-only audit; "
        "a separately reviewed two-school restricted-role integration test is required"
    )

    return {
        "ready": False,
        "blocking_findings": blocking,
        "warnings": warnings,
        "tenant_scope_verified": False,
        "tables": tables,
    }



def evaluate_privileged_role_memberships(rows) -> dict:
    """Fail closed when the effective role can SET ROLE to a privileged role.

    The query feeding this evaluator uses pg_has_role(..., 'MEMBER'), which
    includes indirect memberships. Memberships are treated conservatively:
    even when a privileged role is not currently active, its availability to
    the application identity is an avoidable escalation path.
    """
    blocking = []
    memberships = []
    for row in rows:
        role = str(row.get("role_name") or "")
        is_superuser = bool(row.get("is_superuser"))
        bypass_rls = bool(row.get("bypass_rls"))
        memberships.append({
            "role_name": role or None,
            "is_superuser": is_superuser,
            "bypass_rls": bypass_rls,
        })
        if not role:
            blocking.append("A privileged role membership has no identifiable role name")
        if is_superuser:
            blocking.append(f"Effective database identity is a member of SUPERUSER role {role!r}")
        if bypass_rls:
            blocking.append(f"Effective database identity is a member of BYPASSRLS role {role!r}")
    return {
        "ready": not blocking,
        "privileged_memberships": memberships,
        "blocking_findings": blocking,
    }
