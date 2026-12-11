from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings
from app.tenant_context import TenantContextSession

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.database_url, connect_args=connect_args, future=True)

# Keep the existing application factory unchanged until the tenant-context
# dependency is explicitly adopted by reviewed staging routes.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

# Opt-in factory for staging-only routes that resolve a verified identity
# before performing tenant-scoped work. This does not change get_db().
TenantContextSessionLocal = sessionmaker(
    class_=TenantContextSession,
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_tenant_context_db():
    """Yield an isolated tenant-aware Session; caller must resolve identity."""
    db = TenantContextSessionLocal()
    try:
        yield db
    finally:
        db.close()
