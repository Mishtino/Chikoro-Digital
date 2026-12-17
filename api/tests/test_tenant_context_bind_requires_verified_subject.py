"""Regression tests for verified-subject gating of tenant context binding."""

from uuid import uuid4

import pytest

from app.tenant_context import TenantContext, TenantContextSession


def _context(subject):
    return TenantContext(
        auth_user_id=subject,
        local_user_id=17,
        school_id=4,
        role="teacher",
    )


def test_tenant_context_cannot_be_bound_without_verified_subject():
    session = TenantContextSession()
    with pytest.raises(RuntimeError, match="matching verified identity"):
        session.bind_tenant_context(_context(uuid4()))
    assert "tenant_context" not in session.info
    session.close()


def test_tenant_context_cannot_be_bound_for_different_verified_subject():
    session = TenantContextSession()
    session.begin_identity_resolution(uuid4())

    with pytest.raises(RuntimeError, match="matching verified identity"):
        session.bind_tenant_context(_context(uuid4()))

    assert "tenant_context" not in session.info
    session.close()


def test_tenant_context_binds_only_for_matching_verified_subject():
    session = TenantContextSession()
    subject = uuid4()
    context = _context(subject)
    session.begin_identity_resolution(subject)

    session.bind_tenant_context(context)

    assert session.info["tenant_context"] is context
    assert session.info["verified_subject"] == subject
    session.close()
    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info
