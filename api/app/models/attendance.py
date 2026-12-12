from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, Date, ForeignKey, UniqueConstraint
from app.database import Base

def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    attendance_date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False)  # present, absent, late, excused
    note = Column(String(300), nullable=True)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)
    __table_args__ = (UniqueConstraint("school_id", "student_id", "attendance_date", name="uq_attendance_school_student_date"),)
