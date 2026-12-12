from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, ForeignKey, UniqueConstraint, Boolean
from app.database import Base

def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class SchoolClass(Base):
    __tablename__ = "school_classes"
    id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("schools.id"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    academic_year = Column(String(9), nullable=False)
    class_teacher_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=now_utc, onupdate=now_utc, nullable=False)
    __table_args__ = (UniqueConstraint("school_id", "name", "academic_year", name="uq_school_class_year"),)
