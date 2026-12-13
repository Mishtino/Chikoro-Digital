"""Regression tests for request-scoped tenant identity lifecycle.

These tests exercise Session state without connecting to a hosted database.
"""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from app.tenant_context import TenantContext, TenantContextSession


def make_session():
    return TenantContextSession(bind=create_engine("sqlite:///:memory:"))


def test_close_clears_tenant_context_before_session_reuse():
    session = make_session()
    context = TenantContext(
        auth_user_id=uuid4(),
        local_user_id=11,
        school_id=7,
        role="owner",
    )

    session.bind_tenant_context(context)
    assert session.info["tenant_context"] is context

    session.close()

    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info


def test_identity_resolution_requires_fresh_session_state():
    session = make_session()
    subject = uuid4()
    session.info["tenant_context"] = TenantContext(
        auth_user_id=uuid4(),
        local_user_id=12,
        school_id=8,
        role="bursar",
    )

    with pytest.raises(RuntimeError, match="fresh Session"):
        session.begin_identity_resolution(subject)

    session.close()
    session.begin_identity_resolution(subject)
    assert session.info["verified_subject"] == subject

    with pytest.raises(RuntimeError, match="fresh Session"):
        session.begin_identity_resolution(subject)

    session.reject_identity_resolution()
    assert "verified_subject" not in session.info
    assert "tenant_context" not in session.info
    session.close()


def test_identity_resolution_cannot_start_inside_existing_transaction():
    session = make_session()
    session.begin()

    with pytest.raises(RuntimeError, match="fresh Session"):
        session.begin_identity_resolution(uuid4())

    session.rollback()
    session.close()


@pytest.mark.parametrize(
    "local_user_id,school_id",
    [
        (True, 7),
        (11, False),
    ],
)
def test_tenant_context_rejects_boolean_identifiers(local_user_id, school_id):
    with pytest.raises(ValueError):
        TenantContext(
            auth_user_id=uuid4(),
            local_user_id=local_user_id,
            school_id=school_id,
            role="owner",
        )
