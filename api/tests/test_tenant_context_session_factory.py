""""Regression tests for the opt-in tenant-aware database dependency."""

from uuid import uuid4

import pytest
import app.database as database
from app.tenant_context import TenantContext, TenantContextSession
from sqlalchemy.orm import Session


def test_tenant_context_factory_is_opt_in():
    # sessionmaker may retain a distinct but equivalent Session class object;
    # verify the public inheritance contract, not Python object identity.
    assert issubclass(database.TenantContextSessionLocal.class_, TenantContextSession)
    assert issubclass(database.SessionLocal.class_, Session)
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


def test_identity_bootstrap_rejects_unverified_subject_type():
    session = TenantContextSession()
    with pytest.raises(ValueError, match="Verified Auth UUID required"):
        session.begin_identity_resolution("not-a-uuid")
    session.close()


def test_identity_resolution_cannot_be_restarted_on_same_session():
    session = TenantContextSession()
    subject = uuid4()
    session.begin_identity_resolution(subject)

    with pytest.raises(RuntimeError, match="fresh Session"):
        session.begin_identity_resolution(subject)
    session.close()


def test_profile_promotion_requires_same_verified_subject():
    session = TenantContextSession()
    verified_subject = uuid4()
    session.begin_identity_resolution(verified_subject)
    session.begin()
    other_subject = uuid4()
    context = TenantContext(
        auth_user_id=other_subject,
        local_user_id=7,
        school_id=3,
        role="teacher",
    )

    with pytest.raises(RuntimeError, match="match the bootstrapped identity"):
        session.complete_identity_resolution(context)

    session.reject_identity_resolution()
    assert "verified_subject" not in session.info
    assert "tenant_context" not in session.info
    session.close()
