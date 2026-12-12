"""Regression tests for fail-closed tenant identity promotion."""
from unittest.mock import Mock, patch
from uuid import uuid4

from app.tenant_context import TenantContext, TenantContextSession


def test_failed_identity_promotion_rolls_back_and_clears_session_identity():
    subject = uuid4()
    context = TenantContext(subject, 7, 3, "owner")
    session = TenantContextSession()
    session.info["verified_subject"] = subject
    session.in_transaction = Mock(return_value=True)
    session.connection = Mock(return_value=object())
    session.rollback = Mock()

    with patch("app.tenant_context._apply_context", side_effect=RuntimeError("SET LOCAL failed")):
        try:
            session.complete_identity_resolution(context)
        except RuntimeError as exc:
            assert str(exc) == "SET LOCAL failed"
        else:
            raise AssertionError("Failed PostgreSQL context installation was accepted")

    session.rollback.assert_called_once_with()
    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info


def test_identity_promotion_rejects_context_for_another_verified_subject():
    session = TenantContextSession()
    session.info["verified_subject"] = uuid4()
    session.in_transaction = Mock(return_value=True)

    try:
        session.complete_identity_resolution(TenantContext(uuid4(), 7, 3, "owner"))
    except RuntimeError as exc:
        assert "match the bootstrapped identity" in str(exc)
    else:
        raise AssertionError("A different Auth identity was promoted")

    assert "tenant_context" not in session.info


def test_direct_context_binding_cannot_replace_an_existing_tenant():
    first = TenantContext(uuid4(), 7, 3, "owner")
    second = TenantContext(uuid4(), 8, 4, "owner")
    session = TenantContextSession()
    session.bind_tenant_context(first)

    try:
        session.bind_tenant_context(second)
    except RuntimeError as exc:
        assert "fresh Session" in str(exc)
    else:
        raise AssertionError("A second tenant identity replaced the first")

    assert session.info["tenant_context"] is first


def test_direct_context_binding_cannot_bypass_pending_identity_resolution():
    subject = uuid4()
    session = TenantContextSession()
    session.begin_identity_resolution(subject)

    try:
        session.bind_tenant_context(TenantContext(subject, 7, 3, "owner"))
    except RuntimeError as exc:
        assert "fresh Session" in str(exc)
    else:
        raise AssertionError("Direct binding bypassed identity resolution")

    assert "tenant_context" not in session.info
    assert session.info["verified_subject"] == subject


def test_reject_identity_resolution_clears_markers_even_if_rollback_fails():
    session = TenantContextSession()
    session.info["verified_subject"] = uuid4()
    session.info["tenant_context"] = TenantContext(uuid4(), 7, 3, "owner")
    session.rollback = Mock(side_effect=RuntimeError("rollback failed"))

    try:
        session.reject_identity_resolution()
    except RuntimeError as exc:
        assert str(exc) == "rollback failed"
    else:
        raise AssertionError("Rollback failure was not propagated")

    assert "tenant_context" not in session.info
    assert "verified_subject" not in session.info
