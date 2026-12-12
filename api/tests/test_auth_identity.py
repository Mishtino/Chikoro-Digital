from uuid import uuid4

from app.deps_supabase import SupabasePrincipal
from app.main import app


def test_supabase_identity_exposes_platform_staff_flag(client):
    principal = SupabasePrincipal(
        auth_user_id=uuid4(),
        user_id=101,
        school_id=None,
        role="vortex_support",
        is_admin=False,
    )
    from app.deps_supabase import get_supabase_principal
    app.dependency_overrides[get_supabase_principal] = lambda: principal

    response = client.get("/auth/supabase/me")

    assert response.status_code == 200
    assert response.json()["is_platform_staff"] is True
    assert response.json()["is_platform_admin"] is False


def test_school_admin_identity_is_not_platform_staff(client):
    principal = SupabasePrincipal(
        auth_user_id=uuid4(),
        user_id=102,
        school_id=9,
        role="headmaster",
        is_admin=False,
    )
    from app.deps_supabase import get_supabase_principal
    app.dependency_overrides[get_supabase_principal] = lambda: principal

    response = client.get("/auth/supabase/me")

    assert response.status_code == 200
    assert response.json()["is_platform_staff"] is False
    assert response.json()["school_id"] == 9
