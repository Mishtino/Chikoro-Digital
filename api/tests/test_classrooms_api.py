"""Classroom scheduling API tests. Uses synthetic schools and overridden identity."""
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.deps_supabase import SupabasePrincipal, get_supabase_principal
from app.main import app
from app.models.class_assignment import ClassTeacherAssignment
from app.models.classroom import ClassroomSettings
from app.models.student import Student
from app.models.user import User
from app.routers.classrooms import ScheduleClassroom


def test_classroom_schedule_and_tenant_visibility(client, db_session, seed_two_schools):
    school1, school2 = seed_two_schools["s1"], seed_two_schools["s2"]
    teacher = User(email="vc-teacher@test.invalid", full_name="Teacher",
                   password_hash="unused", role="teacher", school_id=school1.id)
    learner = User(email="vc-student@test.invalid", full_name="Student",
                   password_hash="unused", role="student", school_id=school1.id)
    outsider = User(email="vc-outsider@test.invalid", full_name="Other",
                    password_hash="unused", role="student", school_id=school2.id)
    db_session.add_all([teacher, learner, outsider])
    db_session.flush()
    db_session.add_all([
        ClassTeacherAssignment(school_id=school1.id, class_name="Form 4A",
            teacher_user_id=teacher.id, assigned_by_user_id=seed_two_schools["u1"].id),
        Student(school_id=school1.id, student_number="VC-TEST-1",
            first_name="Learner", last_name="One", form="Form 4A",
            status="active", portal_user_id=learner.id),
        ClassroomSettings(school_id=school1.id, embedded_enabled=True),
    ])
    db_session.commit()

    current = [teacher]
    def authenticated():
        u = current[0]
        return SupabasePrincipal(UUID(int=u.id), u.id, u.school_id, u.role, bool(u.is_admin))
    app.dependency_overrides[get_supabase_principal] = authenticated
    try:
        now = datetime.now(timezone.utc) + timedelta(days=1)
        payload = {"class_name":"Form 4A", "mode":"embedded", "provider":"jitsi",
            "starts_at":now.isoformat(), "ends_at":(now + timedelta(hours=1)).isoformat()}
        created = client.post("/classrooms", json=payload)
        assert created.status_code == 201, created.text
        assert len(client.get("/classrooms").json()) == 1

        current[0] = learner
        assert len(client.get("/classrooms").json()) == 1
        assert client.post("/classrooms", json=payload).status_code == 403

        current[0] = outsider
        assert client.get("/classrooms").json() == []
        assert client.post("/classrooms", json=payload).status_code == 403

        current[0] = teacher
        payload["mode"] = "external"
        payload["provider"] = "zoom"
        assert client.post("/classrooms", json=payload).status_code == 403
    finally:
        app.dependency_overrides.pop(get_supabase_principal, None)


def _valid_classroom_schedule(**overrides):
    starts_at = datetime.now(timezone.utc) + timedelta(days=1)
    values = {
        "class_name": "Form 4A",
        "mode": "embedded",
        "provider": "jitsi",
        "starts_at": starts_at,
        "ends_at": starts_at + timedelta(hours=1),
    }
    values.update(overrides)
    return values


def test_schedule_rejects_naive_timestamps():
    values = _valid_classroom_schedule()
    values["starts_at"] = values["starts_at"].replace(tzinfo=None)
    with pytest.raises(ValidationError, match="Timezone-aware timestamps required"):
        ScheduleClassroom.model_validate(values)


def test_schedule_rejects_end_at_or_before_start():
    values = _valid_classroom_schedule()
    values["ends_at"] = values["starts_at"]
    with pytest.raises(ValidationError, match="End must follow start"):
        ScheduleClassroom.model_validate(values)


def test_schedule_rejects_sessions_longer_than_four_hours():
    values = _valid_classroom_schedule()
    values["ends_at"] = values["starts_at"] + timedelta(hours=4, seconds=1)
    with pytest.raises(ValidationError, match="Maximum session duration is four hours"):
        ScheduleClassroom.model_validate(values)


def test_schedule_accepts_exact_four_hour_boundary():
    values = _valid_classroom_schedule()
    values["ends_at"] = values["starts_at"] + timedelta(hours=4)
    scheduled = ScheduleClassroom.model_validate(values)
    assert scheduled.ends_at - scheduled.starts_at == timedelta(hours=4)


def test_embedded_schedule_rejects_non_jitsi_provider():
    values = _valid_classroom_schedule(provider="google_meet")
    with pytest.raises(ValidationError, match="Only the Jitsi embedded adapter is proposed"):
        ScheduleClassroom.model_validate(values)


def test_schedule_uses_elapsed_time_across_dst_fall_back():
    zone = ZoneInfo("America/New_York")
    values = _valid_classroom_schedule(
        starts_at=datetime(2027, 11, 7, 0, 30, tzinfo=zone),
        ends_at=datetime(2027, 11, 7, 4, 30, tzinfo=zone),
    )
    # The wall clock advances four hours, but the DST fallback makes this
    # five elapsed hours. The four-hour maximum must use absolute time.
    with pytest.raises(ValidationError, match="Maximum session duration is four hours"):
        ScheduleClassroom.model_validate(values)


def test_schedule_accepts_end_in_repeated_dst_hour_when_instant_is_later():
    zone = ZoneInfo("America/New_York")
    values = _valid_classroom_schedule(
        starts_at=datetime(2027, 11, 7, 1, 30, tzinfo=zone, fold=0),
        ends_at=datetime(2027, 11, 7, 1, 15, tzinfo=zone, fold=1),
    )
    scheduled = ScheduleClassroom.model_validate(values)
    assert scheduled.ends_at.astimezone(timezone.utc) > scheduled.starts_at.astimezone(timezone.utc)
