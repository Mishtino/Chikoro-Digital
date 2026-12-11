from uuid import UUID
from unittest.mock import Mock

import pytest

from app.services import tenant_identity
from app.tenant_context import TenantContext, TenantContextSession


SUBJECT = UUID("00000000-0000-0000-0000-000000000001")


def make_session(monkeypatch):
    db = TenantContextSession()
    events = []
    monkeypatch.setattr(db, "begin_identity_resolution", lambda subject: events.append(("begin", subject)))
    monkeypatch.setattr(db, "complete_identity_resolution", lambda context: events.append(("complete", context)))
    monkeypatch.setattr(db, "reject_identity_resolution", lambda: events.append(("reject", None)))
    return db, events


def test_identity_bootstrap_uses_verified_subject_and_database_profile(monkeypatch):
    db, events = make_session(monkeypatch)
    profile = {"local_user_id": 41, "school_id": 7, "role": "teacher", "is_admin": False}
    claims = {"sub": str(SUBJECT), "user_metadata": {"school_id": 999, "role": "owner"}}
    verify = Mock(return_value=claims)
    resolve = Mock(return_value=profile)
    monkeypatch.setattr(tenant_identity, "verify_supabase_access_token", verify)
    monkeypatch.setattr(tenant_identity, "resolve_profile", resolve)

    result = tenant_identity.resolve_tenant_identity(db, "signed-access-token")

    assert result is profile
    verify.assert_called_once_with("signed-access-token")
    resolve.assert_called_once_with(db, claims)
    assert events[0] == ("begin", SUBJECT)
    context = events[1][1]
    assert isinstance(context, TenantContext)
    assert (context.auth_user_id, context.local_user_id, context.school_id, context.role) == (SUBJECT, 41, 7, "teacher")


def test_identity_bootstrap_rejects_unverified_token_and_clears_resolution(monkeypatch):
    db, events = make_session(monkeypatch)
    verify = Mock(side_effect=ValueError("invalid token"))
    monkeypatch.setattr(tenant_identity, "verify_supabase_access_token", verify)
    resolve = Mock()
    monkeypatch.setattr(tenant_identity, "resolve_profile", resolve)

    with pytest.raises(ValueError, match="invalid token"):
        tenant_identity.resolve_tenant_identity(db, "bad-token")

    verify.assert_called_once_with("bad-token")
    resolve.assert_not_called()
    assert events == [("reject", None)]


def test_identity_bootstrap_rejects_profile_failure_and_clears_context(monkeypatch):
    db, events = make_session(monkeypatch)
    monkeypatch.setattr(tenant_identity, "verify_supabase_access_token", Mock(return_value={"sub": str(SUBJECT)}))
    monkeypatch.setattr(tenant_identity, "resolve_profile", Mock(side_effect=PermissionError("inactive or mismatched profile")))

    with pytest.raises(PermissionError, match="inactive or mismatched profile"):
        tenant_identity.resolve_tenant_identity(db, "signed-access-token")

    assert events == [("begin", SUBJECT), ("reject", None)]


def test_identity_bootstrap_requires_fresh_session_before_verifying(monkeypatch):
    db = TenantContextSession()
    db.info["verified_subject"] = SUBJECT
    verify = Mock()
    monkeypatch.setattr(tenant_identity, "verify_supabase_access_token", verify)

    with pytest.raises(RuntimeError, match="fresh Session"):
        tenant_identity.resolve_tenant_identity(db, "signed-access-token")

    verify.assert_not_called()
