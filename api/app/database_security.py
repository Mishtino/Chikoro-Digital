"""Runtime database-role guard for production startup."""
from sqlalchemy import text


def verify_runtime_database_role(connection) -> tuple[str, bool, bool]:
    """Reject a runtime role that can bypass PostgreSQL row-level security."""
    role = connection.execute(text("""
        SELECT current_user,
               COALESCE((SELECT rolsuper FROM pg_roles WHERE rolname = current_user), false),
               COALESCE((SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user), false)
    """)).one()
    name, is_superuser, bypasses_rls = role
    if is_superuser or bypasses_rls:
        raise RuntimeError(
            "Runtime database role must not be a superuser or have BYPASSRLS"
        )
    return name, is_superuser, bypasses_rls
