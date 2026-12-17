"""学生端接口：所有数据都由登录态绑定，不接受外部传入学号。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_student
from app.models import User
from app.services import academic

router = APIRouter(prefix="/api/student", tags=["学生端"])


@router.get("/overview", summary="学习概览")
def overview(user: User = Depends(get_current_student), db: Session = Depends(get_db)):
    return academic.student_overview(db, user.student)


@router.get("/profile", summary="个人学籍信息")
def profile(user: User = Depends(get_current_student)):
    return {"profile": academic.student_profile(user.student)}


@router.get("/timetable", summary="我的课表")
def timetable(
    day: Optional[int] = Query(default=None, ge=1, le=7, description="1=周一 ... 7=周日"),
    course_name: Optional[str] = Query(default=None, max_length=80),
    user: User = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    items = academic.timetable_for_student(db, user.student.id, day=day, course_name=course_name)
    return {"items": items, "count": len(items)}


@router.get("/exams", summary="我的考试")
def exams(
    course_name: Optional[str] = Query(default=None, max_length=80),
    include_past: bool = Query(default=True),
    user: User = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    items = academic.exams_for_student(db, user.student.id, course_name=course_name)
    if not include_past:
        items = [item for item in items if item["is_upcoming"]]
    return {"items": items, "count": len(items), "upcoming_count": sum(1 for item in items if item["is_upcoming"])}


@router.get("/assignments", summary="我的作业")
def assignments(
    course_name: Optional[str] = Query(default=None, max_length=80),
    include_closed: bool = Query(default=True),
    user: User = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    items = academic.assignments_for_student(db, user.student.id, course_name=course_name)
    if not include_closed:
        items = [item for item in items if item["is_open"]]
    return {"items": items, "count": len(items), "open_count": sum(1 for item in items if item["is_open"])}
