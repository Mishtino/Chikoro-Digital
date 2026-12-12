from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.database import get_db
from app.deps_supabase import SupabasePrincipal, require_supabase_roles
from app.models.school_class import SchoolClass
from app.models.user import User
from app.models.student import Student
from app.services.audit import write_audit

router=APIRouter(prefix="/classes",tags=["classes"])
class ClassCreate(BaseModel):
 name:str=Field(min_length=1,max_length=80)
 academic_year:str=Field(pattern=r"^\d{4}(-\d{4})?$",max_length=9)
 class_teacher_user_id:Optional[int]=None
class ClassUpdate(BaseModel):
 name:Optional[str]=Field(default=None,min_length=1,max_length=80)
 class_teacher_user_id:Optional[int]=None
 is_active:Optional[bool]=None
class ClassOut(BaseModel):
 id:int
 name:str
 academic_year:str
 class_teacher_user_id:Optional[int]
 is_active:bool
 model_config=ConfigDict(from_attributes=True)
def school_context(p):
 if p.is_admin or p.school_id is None: raise HTTPException(403,"School-scoped access required")
 return p.school_id
def validate_teacher(db,sid,uid):
 if uid is None:return
 teacher=db.query(User).filter(User.id==uid,User.school_id==sid,User.role=="teacher",User.is_active.is_(True)).first()
 if teacher is None:raise HTTPException(422,"Teacher must be an active teacher at this school")
@router.get("")
def list_classes(p:SupabasePrincipal=Depends(require_supabase_roles("owner","headmaster","teacher","bursar")),db:Session=Depends(get_db)):
 sid=school_context(p)
 rows=db.query(SchoolClass).filter(SchoolClass.school_id==sid).order_by(SchoolClass.academic_year.desc(),SchoolClass.name).all()
 return [{"id":c.id,"name":c.name,"academic_year":c.academic_year,"class_teacher_user_id":c.class_teacher_user_id,"is_active":c.is_active} for c in rows]
@router.post("",response_model=ClassOut,status_code=201)
def create_class(payload:ClassCreate,p:SupabasePrincipal=Depends(require_supabase_roles("owner","headmaster")),db:Session=Depends(get_db)):
 sid=school_context(p);validate_teacher(db,sid,payload.class_teacher_user_id)
 row=SchoolClass(school_id=sid,name=payload.name.strip(),academic_year=payload.academic_year,class_teacher_user_id=payload.class_teacher_user_id)
 db.add(row)
 try:db.commit()
 except Exception:
  db.rollback();raise HTTPException(409,"A class with this name already exists for that academic year")
 db.refresh(row);write_audit(db,p,"class.create","school_class",row.id,{"name":row.name,"year":row.academic_year},school_id=sid);return row
@router.patch("/{class_id}",response_model=ClassOut)
def update_class(class_id:int,payload:ClassUpdate,p:SupabasePrincipal=Depends(require_supabase_roles("owner","headmaster")),db:Session=Depends(get_db)):
 sid=school_context(p);row=db.query(SchoolClass).filter(SchoolClass.id==class_id,SchoolClass.school_id==sid).first()
 if row is None:raise HTTPException(404,"Class not found")
 changes=payload.model_dump(exclude_unset=True)
 if "class_teacher_user_id" in changes:validate_teacher(db,sid,changes["class_teacher_user_id"])
 for k,v in changes.items():
  if k=="name" and v is not None:v=v.strip()
  setattr(row,k,v)
 db.commit();db.refresh(row);write_audit(db,p,"class.update","school_class",row.id,{"fields":list(changes)},school_id=sid);return row
@router.get("/{class_id}/students")
def class_students(class_id:int,p:SupabasePrincipal=Depends(require_supabase_roles("owner","headmaster","teacher","bursar")),db:Session=Depends(get_db)):
 sid=school_context(p);row=db.query(SchoolClass).filter(SchoolClass.id==class_id,SchoolClass.school_id==sid).first()
 if row is None:raise HTTPException(404,"Class not found")
 students=db.query(Student).filter(Student.school_id==sid,Student.form==row.name,Student.status=="active").order_by(Student.last_name,Student.first_name).all()
 return [{"id":s.id,"student_number":s.student_number,"first_name":s.first_name,"last_name":s.last_name} for s in students]
