"""Runtime database identity checks used before serving application traffic."""


def assert_least_privilege_database_role(
    role_name: str, is_superuser: bool, bypass_rls: bool
) -> None:
    """Reject PostgreSQL identities that can bypass tenant row-level security."""
    if not isinstance(role_name, str) or not role_name.strip():
        raise RuntimeError("Database connection did not report an effective role")
    if is_superuser:
        raise RuntimeError("Application database role must not be a PostgreSQL superuser")
    if bypass_rls:
        raise RuntimeError("Application database role must not have BYPASSRLS")
