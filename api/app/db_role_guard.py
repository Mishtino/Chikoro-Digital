"""Runtime database identity checks used before serving application traffic."""


def assert_least_privilege_database_role(
    role_name: str,
    is_superuser: bool,
    bypass_rls: bool,
    has_privileged_membership: bool = False,
) -> None:
    """Reject direct or inherited PostgreSQL privileges that can bypass tenant RLS."""
    if not isinstance(role_name, str) or not role_name.strip():
        raise RuntimeError("Database connection did not report an effective role")
    if is_superuser:
        raise RuntimeError("Application database role must not be a PostgreSQL superuser")
    if bypass_rls:
        raise RuntimeError("Application database role must not have BYPASSRLS")
    if has_privileged_membership:
        raise RuntimeError(
            "Application database role must not belong to a superuser or BYPASSRLS role"
        )
