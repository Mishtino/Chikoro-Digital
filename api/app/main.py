import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.db_role_guard import assert_least_privilege_database_role
from app.routers import auth, schools, users, students, fees, payments, portal, paynow, results, notifications, platform_audit, platform_access, platform_staff, school_staff, school_admin, attendance, timetable, classes, parent_teacher, homework

logger = logging.getLogger("chikoro.security")

# Production schema changes are applied only through reviewed migrations.
# Do not run metadata.create_all() at application startup.


# Record the effective DB role without exposing DATABASE_URL or credentials.
# When DATABASE_ROLE_GUARD_ENABLED is enabled, fail startup unless PostgreSQL
# confirms that the application connection cannot inherit privileged-role access.
try:
    if settings.database_role_guard_enabled and engine.dialect.name != "postgresql":
        raise RuntimeError("DATABASE_ROLE_GUARD_ENABLED requires PostgreSQL")
    with engine.connect() as connection:
        role = connection.execute(text("""
            select current_user,
                   coalesce((select rolsuper from pg_roles where rolname = current_user), false),
                   coalesce((select rolbypassrls from pg_roles where rolname = current_user), false),
                   exists (
                       select 1
                       from pg_roles as privileged
                       where (privileged.rolsuper or privileged.rolbypassrls)
                         and privileged.rolname <> current_user
                         and pg_has_role(current_user, privileged.oid, 'MEMBER')
                   ),
                   coalesce((select rolcreaterole from pg_roles where rolname = current_user), false),
                   coalesce((select rolcreatedb from pg_roles where rolname = current_user), false),
                   coalesce((select rolinherit from pg_roles where rolname = current_user), true)
        """)).one()
        logger.warning(
            "database_role_check user=%s superuser=%s bypass_rls=%s privileged_membership=%s create_role=%s create_database=%s inherit=%s",
            role[0], role[1], role[2], role[3], role[4], role[5], role[6],
        )
        if settings.database_role_guard_enabled:
            assert_least_privilege_database_role(
                role[0], role[1], role[2], role[3], role[4], role[5], role[6]
            )
except Exception as exc:
    if settings.database_role_guard_enabled:
        raise RuntimeError("Database role security guard rejected the application connection") from exc
    logger.exception("database_role_check_failed")


app = FastAPI(title=settings.app_name, debug=settings.debug)


@app.middleware("http")
async def security_response_headers(request, call_next):
    """Apply baseline browser-facing security headers to every API response."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.env.lower() == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.env}


app.include_router(auth.router)
app.include_router(schools.router)
app.include_router(users.router)
app.include_router(students.router)
app.include_router(fees.router)
app.include_router(payments.router)
app.include_router(payments.invoices_router)
app.include_router(portal.router)
app.include_router(paynow.router)
app.include_router(results.router)
app.include_router(notifications.router)
app.include_router(platform_audit.router)
app.include_router(platform_access.router)
app.include_router(platform_staff.router)
app.include_router(school_staff.router)
app.include_router(school_admin.router)
app.include_router(attendance.router)
app.include_router(timetable.router)
app.include_router(classes.router)
app.include_router(parent_teacher.router)
app.include_router(homework.router)
