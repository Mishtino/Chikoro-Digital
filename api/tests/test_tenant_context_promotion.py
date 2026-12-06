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
