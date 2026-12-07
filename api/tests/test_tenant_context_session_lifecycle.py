from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.tenant_context import TenantContext, TenantContextSession


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    value = TenantContextSession(bind=engine)
    try:
        yield value
    finally:
        value.close()
        engine.dispose()


def context(subject=None):
    return TenantContext(
        auth_user_id=subject or uuid4(),
        local_user_id=17,
        school_id=4,
        role="bursar",
    )


def test_close_clears_verified_tenant_context(session):
    session.bind_tenant_context(context())

    session.close()

    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info


def test_close_clears_unfinished_identity_bootstrap(session):
    session.begin_identity_resolution(uuid4())

    session.close()

    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info


def test_rejected_identity_resolution_rolls_back_and_clears_subject(session):
    subject = uuid4()
    session.begin_identity_resolution(subject)
    session.begin()

    session.reject_identity_resolution()

    assert not session.in_transaction()
    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info


def test_resolved_context_must_match_verified_subject(session):
    session.begin_identity_resolution(uuid4())
    session.begin()

    with pytest.raises(RuntimeError, match="must match"):
        session.complete_identity_resolution(context())

    session.rollback()
