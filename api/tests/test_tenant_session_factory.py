from sqlalchemy.orm import Session

from app.database import (
    SessionLocal,
    TenantContextSessionLocal,
    get_db,
    get_tenant_context_db,
)
from app.tenant_context import TenantContextSession


def test_default_session_factory_remains_unmodified():
    # Existing routes must not silently switch to the staging-only session.
    assert SessionLocal.class_ is Session
    assert SessionLocal.class_ is not TenantContextSession


def test_opt_in_factory_uses_tenant_context_session():
    db = TenantContextSessionLocal()
    try:
        assert isinstance(db, TenantContextSession)
    finally:
        db.close()


def test_tenant_context_dependency_closes_and_clears_session():
    dependency = get_tenant_context_db()
    db = next(dependency)
    db.info["tenant_context"] = object()
    db.info["verified_subject"] = object()

    dependency.close()

    assert db.info.get("tenant_context") is None
    assert db.info.get("verified_subject") is None


def test_existing_get_db_still_uses_default_factory():
    dependency = get_db()
    db = next(dependency)
    try:
        assert isinstance(db, Session)
        assert not isinstance(db, TenantContextSession)
    finally:
        dependency.close()
