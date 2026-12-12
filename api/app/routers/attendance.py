from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.deps_supabase import SupabasePrincipal, require_supabase_roles
from app.models.student import Student
from app.models.attendance import AttendanceRecord
from app.models.school_class import SchoolClass
from app.services.audit import write_audit

router = APIRouter(prefix="/attendance", tags=["attendance"])
VALID_STATUSES = {"present", "absent", "late", "excused"}

class AttendanceEntry(BaseModel):
    student_id: int
    status: str
    note: Optional[str] = Field(default=None, max_length=300)

class AttendanceBatch(BaseModel):
    attendance_date: date
    entries: List[AttendanceEntry] = Field(min_length=1, max_length=1000)

def _school(principal):
    if principal.is_admin or principal.school_id is None:
        raise HTTPException(status_code=403, detail="School staff account required")
    return principal.school_id

def _teacher_forms(db: Session, principal: SupabasePrincipal, sid: int):
    if principal.role != "teacher":
        return None
    rows = db.query(SchoolClass.name).filter(
        SchoolClass.school_id == sid,
        SchoolClass.class_teacher_user_id == principal.user_id,
        SchoolClass.is_active.is_(True),
    ).all()
    return {row[0] for row in rows}

@router.get("")
def attendance_register(attendance_date: date = Query(...), form: Optional[str] = None,
    principal: SupabasePrincipal = Depends(require_supabase_roles("owner","headmaster","teacher","bursar")),
    db: Session = Depends(get_db)):
    sid = _school(principal)
    allowed_forms = _teacher_forms(db, principal, sid)
    students_q = db.query(Student).filter(Student.school_id == sid, Student.status == "active")
    if allowed_forms is not None:
        if form and form not in allowed_forms:
            raise HTTPException(status_code=403, detail="You are not assigned to this class")
        students_q = students_q.filter(Student.form.in_(allowed_forms)) if allowed_forms else students_q.filter(Student.id == -1)
    if form:
        students_q = students_q.filter(Student.form == form)
    students = students_q.order_by(Student.student_number).all()
    records = db.query(AttendanceRecord).filter(
        AttendanceRecord.school_id == sid, AttendanceRecord.attendance_date == attendance_date
    ).all()
    by_student = {r.student_id: r for r in records}
    return {"attendance_date": attendance_date.isoformat(), "students": [
        {"student_id": s.id, "student_number": s.student_number, "first_name": s.first_name,
         "last_name": s.last_name, "form": s.form,
         "status": by_student[s.id].status if s.id in by_student else None,
         "note": by_student[s.id].note if s.id in by_student else None}
        for s in students
    ]}

@router.post("/bulk")
def save_attendance(payload: AttendanceBatch,
    principal: SupabasePrincipal = Depends(require_supabase_roles("owner","headmaster","teacher")),
    db: Session = Depends(get_db)):
    sid = _school(principal)
    ids = [entry.student_id for entry in payload.entries]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=422, detail="A student may only appear once in a register submission")
    if any(entry.status not in VALID_STATUSES for entry in payload.entries):
        raise HTTPException(status_code=422, detail="Attendance status must be present, absent, late or excused")
    students = db.query(Student).filter(Student.school_id == sid, Student.status == "active", Student.id.in_(ids)).all()
    if len(students) != len(ids):
        raise HTTPException(status_code=404, detail="One or more students were not found in this school")
    allowed_forms = _teacher_forms(db, principal, sid)
    if allowed_forms is not None and any(student.form not in allowed_forms for student in students):
        raise HTTPException(status_code=403, detail="You may only record attendance for classes assigned to you")
    saved = 0
    for entry in payload.entries:
        record = db.query(AttendanceRecord).filter(
            AttendanceRecord.school_id == sid, AttendanceRecord.student_id == entry.student_id,
            AttendanceRecord.attendance_date == payload.attendance_date
        ).with_for_update().first()
        if record is None:
            record = AttendanceRecord(school_id=sid, student_id=entry.student_id,
                attendance_date=payload.attendance_date, recorded_by_user_id=principal.user_id)
            db.add(record)
        record.status = entry.status
        record.note = entry.note.strip() if entry.note else None
        record.recorded_by_user_id = principal.user_id
        saved += 1
    db.commit()
    write_audit(db, principal, "attendance.save", "attendance_register", None,
        {"date": payload.attendance_date.isoformat(), "count": saved}, school_id=sid)
    return {"saved": saved, "attendance_date": payload.attendance_date.isoformat()}

@router.get("/summary")
def attendance_summary(start_date: date = Query(...), end_date: date = Query(...), form: Optional[str] = None,
    principal: SupabasePrincipal = Depends(require_supabase_roles("owner","headmaster","teacher","bursar")),
    db: Session = Depends(get_db)):
    sid = _school(principal)
    if end_date < start_date or (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Date range must be valid and no longer than 366 days")
    allowed_forms = _teacher_forms(db, principal, sid)
    if allowed_forms is not None and form and form not in allowed_forms:
        raise HTTPException(status_code=403, detail="You are not assigned to this class")
    q = db.query(AttendanceRecord.status, func.count(AttendanceRecord.id)).join(
        Student, Student.id == AttendanceRecord.student_id
    ).filter(AttendanceRecord.school_id == sid, Student.school_id == sid,
        AttendanceRecord.attendance_date >= start_date, AttendanceRecord.attendance_date <= end_date)
    if allowed_forms is not None:
        q = q.filter(Student.form.in_(allowed_forms)) if allowed_forms else q.filter(Student.id == -1)
    if form:
        q = q.filter(Student.form == form)
    rows = q.group_by(AttendanceRecord.status).all()
    totals = {status: count for status, count in rows}
    return {"start_date": start_date.isoformat(), "end_date": end_date.isoformat(),
        "totals": {status: totals.get(status, 0) for status in sorted(VALID_STATUSES)},
        "recorded": sum(totals.values())}
