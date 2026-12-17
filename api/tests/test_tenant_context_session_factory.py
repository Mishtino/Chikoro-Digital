"""Regression tests for the opt-in tenant-aware database dependency."""

import app.database as database
from app.tenant_context import TenantContextSession
from sqlalchemy.orm import Session


def test_tenant_context_factory_is_opt_in():
    assert database.TenantContextSessionLocal.class_ is TenantContextSession
    assert database.SessionLocal.class_ is Session
    assert not issubclass(database.SessionLocal.class_, TenantContextSession)


def test_tenant_context_dependency_closes_and_clears_request_identity(monkeypatch):
    class TrackingSession(TenantContextSession):
        def __init__(self):
            super().__init__()
            self.close_called = False

        def close(self):
            self.close_called = True
            super().close()

    session = TrackingSession()
    session.info["verified_subject"] = "test-subject"
    session.info["tenant_context"] = "test-context"
    monkeypatch.setattr(database, "TenantContextSessionLocal", lambda: session)

    dependency = database.get_tenant_context_db()
    yielded = next(dependency)
    assert yielded is session

    dependency.close()

    assert session.close_called is True
    assert "verified_subject" not in session.info
    assert "tenant_context" not in session.info
