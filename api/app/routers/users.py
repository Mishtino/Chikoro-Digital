from typing import List, Optional
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps_supabase import get_supabase_principal, SupabasePrincipal
from app.models.user import User

router = APIRouter(prefix="/users", tags=["users"])


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str
    role: str = "staff"
    school_id: Optional[int] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    school_id: Optional[int] = None
    is_active: bool
    is_admin: bool

    model_config = ConfigDict(from_attributes=True)


def _can_manage(principal: SupabasePrincipal, school_id: Optional[int]) -> bool:
    if principal.is_admin:
        return True
    if school_id is not None and principal.school_id == school_id and principal.role in ("owner", "headmaster"):
        return True
    return False


@router.post("", status_code=status.HTTP_410_GONE)
def create_user():
    """Local-password provisioning is disabled; accounts must be created in Supabase Auth."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Local-password user creation is disabled. Use the verified Supabase invitation workflow.",
    )


@router.get("", response_model=List[UserOut])
def list_users(school_id: Optional[int] = None, principal: SupabasePrincipal = Depends(get_supabase_principal), db: Session = Depends(get_db)):
    if not principal.is_admin and principal.role not in ("owner", "headmaster"):
        raise HTTPException(status_code=403, detail="School administrator access required")
    q = db.query(User)
    if principal.is_admin:
        if school_id is not None:
            q = q.filter(User.school_id == school_id)
    else:
        q = q.filter(User.school_id == principal.school_id)
    return q.order_by(User.id).all()


class UserInvitationRequest(BaseModel):
    email: str
    full_name: str
    role: str = "teacher"

    model_config = ConfigDict(extra="forbid")

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value):
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Full name must contain at least two characters")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized

    @field_validator("role")
    @classmethod
    def validate_role(cls, value):
        if value not in {"teacher", "bursar"}:
            raise ValueError("Only teacher and bursar invitations are available")
        return value


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
def invite_school_staff(
    payload: UserInvitationRequest,
    principal: SupabasePrincipal = Depends(get_supabase_principal),
    db: Session = Depends(get_db),
):
    """Invite a teacher or bursar into the caller's own school tenant."""
    if principal.school_id is None or principal.role not in {"owner", "headmaster"} or principal.is_admin:
        raise HTTPException(status_code=403, detail="School owner or headmaster access required")
    email = str(payload.email).lower()
    if db.query(User).filter(User.email.ilike(email)).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    from app.services.supabase_admin import SupabaseAdminError, delete_auth_user, invite_auth_user
    from app.models.audit import AuditLog
    import secrets
    from app.services.auth import hash_password
    from sqlalchemy import text

    try:
        auth_user_id = invite_auth_user(email, payload.full_name)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="School staff invitations are not configured")
    except SupabaseAdminError as exc:
        if exc.status_code in {400, 409, 422}:
            raise HTTPException(status_code=409, detail="This email cannot be invited; it may already have an Auth account")
        raise HTTPException(status_code=502, detail="Supabase could not process the invitation")

    local_user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(secrets.token_urlsafe(48)),
        role=payload.role,
        school_id=principal.school_id,
        is_active=True,
        is_admin=False,
    )
    try:
        db.add(local_user)
        db.flush()
        db.execute(text("""
            INSERT INTO public.profiles
                (id, local_user_id, role, school_id, is_active, created_at, updated_at)
            VALUES
                (CAST(:auth_id AS uuid), :local_user_id, :role, :school_id, true, now(), now())
        """), {
            "auth_id": auth_user_id,
            "local_user_id": local_user.id,
            "role": payload.role,
            "school_id": principal.school_id,
        })
        db.add(AuditLog(
            school_id=principal.school_id,
            actor_user_id=principal.user_id,
            action="school.staff.invited",
            entity_type="user",
            entity_id=str(local_user.id),
            details={"role": payload.role, "email": email},
        ))
        db.commit()
    except Exception:
        db.rollback()
        try:
            delete_auth_user(auth_user_id)
        except (SupabaseAdminError, RuntimeError):
            import logging
            logging.getLogger("chikoro.security").exception(
                "school_staff_auth_compensation_failed auth_user_id=%s",
                auth_user_id,
            )
        raise HTTPException(
            status_code=503,
            detail="The invitation could not be linked to this school. The operation was rolled back.",
        )

    return {
        "message": "Invitation sent. The staff member must accept the email invitation before signing in.",
        "email": email,
        "role": payload.role,
        "school_id": principal.school_id,
    }
