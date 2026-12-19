"""Runtime database identity checks used before serving application traffic."""

# Shared with the isolated PostgreSQL rehearsal so the tested query is the
# exact query used by FastAPI at startup.
DATABASE_ROLE_CHECK_SQL = """
    select current_user,
           coalesce((select rolsuper from pg_roles where rolname = current_user), false),
           coalesce((select rolbypassrls from pg_roles where rolname = current_user), false),
           exists (
               select 1
               from pg_roles as privileged
               where (privileged.rolsuper or privileged.rolbypassrls)
                 and privileged.rolname <> current_user
                 and pg_has_role(current_user, privileged.oid, 'MEMBER')
           )
"""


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
