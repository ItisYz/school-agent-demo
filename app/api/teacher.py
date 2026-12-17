"""教师端接口：发布作业/考试、查看授课课程与学生。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_teacher
from app.models import User
from app.schemas import AssignmentCreate, ExamCreate
from app.services import academic
from app.services.audit import log_audit

router = APIRouter(prefix="/api/teacher", tags=["教师端"])


@router.get("/overview", summary="教学工作台概览")
def overview(user: User = Depends(get_current_teacher), db: Session = Depends(get_db)):
    return academic.teacher_overview(db, user.teacher)


@router.get("/courses", summary="我的授课课程")
def courses(user: User = Depends(get_current_teacher), db: Session = Depends(get_db)):
    items = academic.teacher_courses(db, user.teacher.id)
    return {"courses": items, "count": len(items)}


@router.get("/students", summary="我的学生")
def students(user: User = Depends(get_current_teacher), db: Session = Depends(get_db)):
    items = academic.teacher_students(db, user.teacher.id)
    return {"students": items, "count": len(items)}


@router.get("/students/{student_no}", summary="查询选课学生的教务信息")
def student_detail(
    student_no: str,
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    bundle = academic.teacher_student_bundle(db, user.teacher, student_no)
    return {"student": bundle}


@router.get("/assignments", summary="我发布的作业")
def assignments(user: User = Depends(get_current_teacher), db: Session = Depends(get_db)):
    items = academic.teacher_assignments(db, user.teacher.id)
    return {"assignments": items, "count": len(items)}


@router.post("/assignments", status_code=status.HTTP_201_CREATED, summary="发布作业")
def publish_assignment(
    payload: AssignmentCreate,
    request: Request,
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    item = academic.publish_assignment(db, user.teacher, payload)
    message = f"已为《{item['course_name']}》发布作业，共 {item.get('audience_count', 0)} 名学生可见"
    log_audit(
        db,
        "assignment.publish",
        {"assignment_id": item["id"], "course": item["course_name"], "title": item["title"]},
        user=user,
        request=request,
    )
    return {"message": message, "assignment": item}


@router.get("/exams", summary="我发布的考试")
def exams(user: User = Depends(get_current_teacher), db: Session = Depends(get_db)):
    items = academic.teacher_exams(db, user.teacher.id)
    return {"exams": items, "count": len(items)}


@router.post("/exams", status_code=status.HTTP_201_CREATED, summary="发布考试并分配座位")
def publish_exam(
    payload: ExamCreate,
    request: Request,
    user: User = Depends(get_current_teacher),
    db: Session = Depends(get_db),
):
    item = academic.publish_exam(db, user.teacher, payload)
    log_audit(
        db,
        "exam.publish",
        {
            "exam_id": item["id"],
            "course": item["course_name"],
            "title": item["title"],
            "exam_date": item["exam_date"],
            "seat_count": item.get("seat_count", 0),
        },
        user=user,
        request=request,
    )
    return {"message": item.get("message", "考试发布成功"), "exam": item}
