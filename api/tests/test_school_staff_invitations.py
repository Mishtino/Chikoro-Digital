from uuid import uuid4

from app.deps_supabase import SupabasePrincipal, get_supabase_principal
from app.main import app


def test_student_cannot_invite_school_staff(client):
    principal = SupabasePrincipal(
        auth_user_id=uuid4(),
        user_id=501,
        school_id=12,
        role="student",
        is_admin=False,
    )
    app.dependency_overrides[get_supabase_principal] = lambda: principal

    response = client.post("/users/invitations", json={
        "email": "teacher@example.com",
        "full_name": "Example Teacher",
        "role": "teacher",
    })

    assert response.status_code == 403


def test_school_staff_invitation_rejects_privileged_or_unknown_roles(client):
    principal = SupabasePrincipal(
        auth_user_id=uuid4(),
        user_id=502,
        school_id=12,
        role="headmaster",
        is_admin=False,
    )
    app.dependency_overrides[get_supabase_principal] = lambda: principal

    response = client.post("/users/invitations", json={
        "email": "another@example.com",
        "full_name": "Another Person",
        "role": "owner",
    })

    assert response.status_code == 422
