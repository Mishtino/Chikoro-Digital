"""Classroom scheduling API tests. Uses synthetic schools and overridden identity."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.deps_supabase import SupabasePrincipal, get_supabase_principal
from app.main import app
from app.models.class_assignment import ClassTeacherAssignment
from app.models.classroom import ClassroomSession, ClassroomSettings
from app.models.student import Student
from app.models.user import User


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
            "starts_at":(now + timedelta(hours=200)).isoformat(),
            "ends_at":(now + timedelta(hours=201)).isoformat()}
        created = client.post("/classrooms", json=payload)
        assert created.status_code == 201, created.text
        authorized_session_id = created.json()["id"]

        # More than one page of earlier sessions for other classes must not
        # consume the 100-row limit before authorization filtering.
        db_session.add_all([
            ClassroomSession(
                school_id=school1.id, class_name=f"Unassigned {index:03d}",
                host_user_id=teacher.id, created_by_user_id=teacher.id,
                mode="embedded", provider="jitsi",
                starts_at=now + timedelta(hours=index),
                ends_at=now + timedelta(hours=index + 1), status="scheduled",
            )
            for index in range(1, 102)
        ])
        db_session.commit()

        teacher_rows = client.get("/classrooms").json()
        assert [row["id"] for row in teacher_rows] == [authorized_session_id]

        current[0] = learner
        student_rows = client.get("/classrooms").json()
        assert [row["id"] for row in student_rows] == [authorized_session_id]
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


def test_classroom_listing_rechecks_revoked_assignment_and_enrolment(
    client, db_session, seed_two_schools
):
    """A session disappears from listings as soon as current class access is revoked."""
    school = seed_two_schools["s1"]
    teacher = User(
        email="vc-revoked-teacher@test.invalid", full_name="Teacher",
        password_hash="unused", role="teacher", school_id=school.id,
        is_active=True,
    )
    learner = User(
        email="vc-revoked-student@test.invalid", full_name="Student",
        password_hash="unused", role="student", school_id=school.id,
        is_active=True,
    )
    db_session.add_all([teacher, learner])
    db_session.flush()
    assignment = ClassTeacherAssignment(
        school_id=school.id, class_name="Form 4B",
        teacher_user_id=teacher.id, assigned_by_user_id=seed_two_schools["u1"].id,
        is_active=True,
    )
    student = Student(
        school_id=school.id, student_number="VC-REVOKED-1",
        first_name="Learner", last_name="Two", form="Form 4B",
        status="active", portal_user_id=learner.id,
    )
    session = ClassroomSession(
        school_id=school.id, class_name="Form 4B",
        host_user_id=teacher.id, created_by_user_id=teacher.id,
        mode="embedded", provider="jitsi",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        ends_at=datetime.now(timezone.utc) + timedelta(days=2, hours=1),
        status="scheduled",
    )
    db_session.add_all([assignment, student, session])
    db_session.commit()

    current = [teacher]

    def authenticated():
        user = current[0]
        return SupabasePrincipal(
            UUID(int=user.id), user.id, user.school_id, user.role, bool(user.is_admin)
        )

    app.dependency_overrides[get_supabase_principal] = authenticated
    try:
        assert [row["id"] for row in client.get("/classrooms").json()] == [session.id]

        assignment.is_active = False
        db_session.commit()
        assert client.get("/classrooms").json() == []

        assignment.is_active = True
        db_session.commit()
        current[0] = learner
        assert [row["id"] for row in client.get("/classrooms").json()] == [session.id]

        student.status = "inactive"
        db_session.commit()
        assert client.get("/classrooms").json() == []
    finally:
        app.dependency_overrides.pop(get_supabase_principal, None)


def test_student_class_transfer_revokes_previous_class_sessions(
    client, db_session, seed_two_schools
):
    """A learner loses access to the old class sessions after a form transfer."""
    school = seed_two_schools["s1"]
    learner = User(
        email="vc-transfer-student@test.invalid", full_name="Transfer Student",
        password_hash="unused", role="student", school_id=school.id,
        is_active=True,
    )
    db_session.add(learner)
    db_session.flush()
    student = Student(
        school_id=school.id, student_number="VC-TRANSFER-1",
        first_name="Transfer", last_name="Learner", form="Form 4B",
        status="active", portal_user_id=learner.id,
    )
    session = ClassroomSession(
        school_id=school.id, class_name="Form 4B",
        host_user_id=seed_two_schools["u1"].id,
        created_by_user_id=seed_two_schools["u1"].id,
        mode="embedded", provider="jitsi",
        starts_at=datetime.now(timezone.utc) + timedelta(days=3),
        ends_at=datetime.now(timezone.utc) + timedelta(days=3, hours=1),
        status="scheduled",
    )
    db_session.add_all([student, session])
    db_session.commit()

    def authenticated():
        return SupabasePrincipal(
            UUID(int=learner.id), learner.id, learner.school_id,
            learner.role, bool(learner.is_admin)
        )

    app.dependency_overrides[get_supabase_principal] = authenticated
    try:
        assert [row["id"] for row in client.get("/classrooms").json()] == [session.id]

        student.form = "Form 4C"
        db_session.commit()

        assert client.get("/classrooms").json() == []
    finally:
        app.dependency_overrides.pop(get_supabase_principal, None)
