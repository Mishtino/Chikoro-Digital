from datetime import date
from uuid import uuid4

from app.deps_supabase import SupabasePrincipal, get_supabase_principal
from app.main import app
from app.models.student import Student
from app.models.school_class import SchoolClass


def test_attendance_register_is_school_scoped_and_can_be_saved(client, db_session, seed_two_schools):
    s1, s2 = seed_two_schools["s1"], seed_two_schools["s2"]
    learner = Student(school_id=s1.id, student_number="S1-001", first_name="Test", last_name="Learner", form="Form 1")
    other = Student(school_id=s2.id, student_number="S2-001", first_name="Other", last_name="Learner", form="Form 1")
    db_session.add_all([learner, other])
    db_session.add(SchoolClass(school_id=s1.id, name="Form 1", academic_year="2026", class_teacher_user_id=seed_two_schools["u1"].id))
    db_session.commit()
    principal = SupabasePrincipal(auth_user_id=uuid4(), user_id=seed_two_schools["u1"].id,
        school_id=s1.id, role="teacher", is_admin=False)
    app.dependency_overrides[get_supabase_principal] = lambda: principal
    day = date(2026, 12, 12).isoformat()

    response = client.get("/attendance", params={"attendance_date": day})
    assert response.status_code == 200
    assert [row["student_id"] for row in response.json()["students"]] == [learner.id]

    response = client.post("/attendance/bulk", json={"attendance_date": day, "entries": [
        {"student_id": learner.id, "status": "present", "note": "On time"}
    ]})
    assert response.status_code == 200
    assert response.json()["saved"] == 1

    response = client.get("/attendance", params={"attendance_date": day})
    assert response.json()["students"][0]["status"] == "present"

    cross_school = client.post("/attendance/bulk", json={"attendance_date": day, "entries": [
        {"student_id": other.id, "status": "present"}
    ]})
    assert cross_school.status_code == 404


def test_teacher_cannot_access_unassigned_class(client, db_session, seed_two_schools):
    s1 = seed_two_schools["s1"]
    learner = Student(school_id=s1.id, student_number="S1-003", first_name="Restricted", last_name="Learner", form="Form 3")
    db_session.add(learner)
    db_session.commit()
    principal = SupabasePrincipal(auth_user_id=uuid4(), user_id=seed_two_schools["u1"].id,
        school_id=s1.id, role="teacher", is_admin=False)
    app.dependency_overrides[get_supabase_principal] = lambda: principal
    day = date(2026, 12, 12).isoformat()
    response = client.post("/attendance/bulk", json={"attendance_date": day, "entries": [
        {"student_id": learner.id, "status": "present"}
    ]})
    assert response.status_code == 403
    response = client.get("/attendance", params={"attendance_date": day, "form": "Form 3"})
    assert response.status_code == 403


def test_attendance_rejects_duplicate_students_and_invalid_status(client, db_session, seed_two_schools):
    s1 = seed_two_schools["s1"]
    learner = Student(school_id=s1.id, student_number="S1-002", first_name="Test", last_name="Learner", form="Form 2")
    db_session.add(learner)
    db_session.commit()
    principal = SupabasePrincipal(auth_user_id=uuid4(), user_id=seed_two_schools["u1"].id,
        school_id=s1.id, role="teacher", is_admin=False)
    app.dependency_overrides[get_supabase_principal] = lambda: principal
    day = date(2026, 12, 12).isoformat()

    duplicate = client.post("/attendance/bulk", json={"attendance_date": day, "entries": [
        {"student_id": learner.id, "status": "present"},
        {"student_id": learner.id, "status": "absent"}
    ]})
    assert duplicate.status_code == 422

    invalid = client.post("/attendance/bulk", json={"attendance_date": day, "entries": [
        {"student_id": learner.id, "status": "holiday"}
    ]})
    assert invalid.status_code == 422
