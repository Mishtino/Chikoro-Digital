"""Runtime database-role guard for production startup."""
from sqlalchemy import text


def verify_runtime_database_role(connection) -> tuple[str, bool, bool, bool]:
    """Reject direct or inherited membership paths that can bypass PostgreSQL RLS."""
    role = connection.execute(text("""
        SELECT current_user,
               COALESCE((SELECT rolsuper FROM pg_roles WHERE rolname = current_user), false),
               COALESCE((SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user), false),
               EXISTS (
                   SELECT 1
                   FROM pg_roles AS privileged
                   WHERE (privileged.rolsuper OR privileged.rolbypassrls)
                     AND privileged.rolname <> current_user
                     AND pg_has_role(current_user, privileged.oid, 'MEMBER')
               )
    """)).one()
    name, is_superuser, bypasses_rls, has_privileged_membership = role
    if is_superuser or bypasses_rls or has_privileged_membership:
        raise RuntimeError(
            "Runtime database role must not be superuser, have BYPASSRLS, "
            "or belong to a privileged role"
        )
    return name, is_superuser, bypasses_rls, has_privileged_membership
