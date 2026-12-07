"""Preflight checks for a least-privilege API database connection.

Call this only after the dedicated runtime role has been provisioned in an
isolated environment. It performs a read-only role-catalog query.
"""
from dataclasses import dataclass

from sqlalchemy import text


@dataclass(frozen=True)
class RuntimeDatabaseRole:
    name: str
    is_superuser: bool
    bypasses_rls: bool


def inspect_runtime_database_role(connection) -> RuntimeDatabaseRole:
    """Return the effective PostgreSQL role flags; unknown metadata fails closed."""
    row = connection.execute(
        text(
            """
            SELECT rolname, rolsuper, rolbypassrls
            FROM pg_roles
            WHERE rolname = current_user
            """
        )
    ).one_or_none()
    if row is None:
        raise RuntimeError(
            "Unable to verify effective API database role in pg_roles"
        )
    return RuntimeDatabaseRole(
        name=str(row[0]),
        is_superuser=bool(row[1]),
        bypasses_rls=bool(row[2]),
    )


def require_least_privilege_runtime_role(connection) -> RuntimeDatabaseRole:
    """Fail closed unless the effective API role is neither superuser nor BYPASSRLS."""
    role = inspect_runtime_database_role(connection)
    violations = []
    if role.is_superuser:
        violations.append("SUPERUSER")
    if role.bypasses_rls:
        violations.append("BYPASSRLS")
    if violations:
        raise RuntimeError(
            "API database role is not least-privileged: "
            + ", ".join(violations)
            + f" (role={role.name})"
        )
    return role
