"""教务领域服务。

所有“我的数据”查询都只接收已经在服务端确认过的 student_id；
面向教师的跨学生查询会再次校验选课关系，避免越权。
"""
from __future__ import annotations

from datetime import datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.errors import ForbiddenError, InvalidInputError, NotFoundError
from app.models import (
    Assignment,
    Course,
    Enrollment,
    Exam,
    ExamSeat,
    Schedule,
    Student,
    Teacher,
    User,
)
from app.schemas import AssignmentCreate, ExamCreate
from app.utils import (
    now_local,
    parse_local_datetime,
    period_time_range,
    weekday_name,
    iso,
    WEEKDAY_NAMES,
)


# ---------------------------------------------------------------------------
# 用户与个人资料
# ---------------------------------------------------------------------------
def public_user(user: User) -> dict:
    profile = user.student or user.teacher
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "display_name": user.display_name,
        "student_no": user.student.student_no if user.student else None,
        "teacher_no": user.teacher.teacher_no if user.teacher else None,
        "name": profile.name if profile else user.display_name,
    }


def student_profile(student: Student) -> dict:
    return {
        "student_no": student.student_no,
        "name": student.name,
        "gender": student.gender,
        "major": student.major,
        "class_name": student.class_name,
        "grade": student.grade,
        "phone": student.phone,
        "email": student.email,
        "role": "student",
        "display_name": student.name,
    }


def teacher_profile(teacher: Teacher) -> dict:
    return {
        "teacher_no": teacher.teacher_no,
        "name": teacher.name,
        "title": teacher.title,
        "department": teacher.department,
        "office": teacher.office,
        "email": teacher.email,
        "role": "teacher",
        "display_name": teacher.name,
    }


# ---------------------------------------------------------------------------
# 课程与选课关系
# ---------------------------------------------------------------------------
def _count_enrollments(db: Session, course_id: int) -> int:
    return int(db.scalar(select(func.count(Enrollment.id)).where(Enrollment.course_id == course_id)) or 0)


def _schedule_summary(course: Course) -> str:
    if not course.schedules:
        return "待定"
    items = sorted(course.schedules, key=lambda s: (s.weekday, s.start_period))
    return "；".join(
        f"{weekday_name(s.weekday)} 第{s.start_period}-{s.end_period}节 · {s.location}" for s in items
    )


def _serialize_course(db: Session, course: Course) -> dict:
    return {
        "id": course.id,
        "code": course.code,
        "name": course.name,
        "credits": course.credits,
        "semester": course.semester,
        "description": course.description,
        "teacher_name": course.teacher.name if course.teacher else "",
        "student_count": _count_enrollments(db, course.id),
        "schedule_summary": _schedule_summary(course),
    }


def get_owned_course(db: Session, teacher_id: int, course_id: int) -> Course:
    course = db.scalar(
        select(Course)
        .where(Course.id == course_id, Course.teacher_id == teacher_id)
        .options(selectinload(Course.schedules), joinedload(Course.teacher))
    )
    if course is None:
        raise NotFoundError("课程不存在，或不属于当前教师")
    return course


def resolve_teacher_course(db: Session, teacher_id: int, course_ref: str | int) -> Course:
    """用课程 ID / 课程代码 / 课程名称（支持模糊匹配）定位教师自己的课程。"""
    courses = list(
        db.scalars(
            select(Course)
            .where(Course.teacher_id == teacher_id)
            .options(selectinload(Course.schedules), joinedload(Course.teacher))
            .order_by(Course.id)
        )
    )
    if not courses:
        raise NotFoundError("当前教师尚未配置任何课程")

    if isinstance(course_ref, int) or str(course_ref).strip().isdigit():
        wanted = int(course_ref)
        for course in courses:
            if course.id == wanted:
                return course
        raise NotFoundError(f"未找到编号为 {wanted} 的课程")

    needle = str(course_ref).strip().lower()
    if not needle:
        raise InvalidInputError("请提供课程名称或课程代码")

    exact = [c for c in courses if c.name.lower() == needle or c.code.lower() == needle]
    if len(exact) == 1:
        return exact[0]

    partial = [c for c in courses if needle in c.name.lower() or needle in c.code.lower()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = "、".join(c.name for c in partial)
        raise InvalidInputError(f"“{course_ref}”匹配到多门课程（{names}），请写得更具体一些")
    names = "、".join(f"{c.name}（{c.code}）" for c in courses)
    raise NotFoundError(f"没有找到课程“{course_ref}”。你当前的课程有：{names}")


def teacher_courses(db: Session, teacher_id: int) -> list[dict]:
    courses = db.scalars(
        select(Course)
        .where(Course.teacher_id == teacher_id)
        .options(selectinload(Course.schedules), joinedload(Course.teacher))
        .order_by(Course.code)
    ).all()
    return [_serialize_course(db, c) for c in courses]


def teacher_students(db: Session, teacher_id: int) -> list[dict]:
    students = db.scalars(
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(Course, Course.id == Enrollment.course_id)
        .where(Course.teacher_id == teacher_id)
        .order_by(Student.student_no)
        .distinct()
    ).all()
    return [student_profile(s) for s in students]


def teacher_course_students(db: Session, course: Course) -> list[dict]:
    students = db.scalars(
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .where(Enrollment.course_id == course.id)
        .order_by(Student.student_no)
    ).unique().all()
    return [student_profile(student) for student in students]


# ---------------------------------------------------------------------------
# 课表
# ---------------------------------------------------------------------------
def _serialize_schedule(schedule: Schedule) -> dict:
    start_time, end_time = period_time_range(schedule.start_period, schedule.end_period)
    course = schedule.course
    return {
        "id": schedule.id,
        "course_id": schedule.course_id,
        "course_name": course.name,
        "course_code": course.code,
        "teacher_name": course.teacher.name if course.teacher else "",
        "weekday": schedule.weekday,
        "weekday_label": weekday_name(schedule.weekday),
        "start_period": schedule.start_period,
        "end_period": schedule.end_period,
        "period_text": f"第{schedule.start_period}-{schedule.end_period}节",
        "start_time": start_time,
        "end_time": end_time,
        "location": schedule.location,
        "week_range": schedule.week_range,
        "semester": schedule.semester,
        "credits": course.credits,
    }


def timetable_for_student(
    db: Session,
    student_id: int,
    *,
    day: int | None = None,
    course_name: str | None = None,
) -> list[dict]:
    stmt = (
        select(Schedule)
        .join(Course, Course.id == Schedule.course_id)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(Enrollment.student_id == student_id)
        .options(joinedload(Schedule.course).joinedload(Course.teacher))
    )
    if day is not None:
        stmt = stmt.where(Schedule.weekday == day)
    if course_name:
        needle = f"%{course_name.strip()}%"
        stmt = stmt.where(or_(Course.name.ilike(needle), Course.code.ilike(needle)))
    stmt = stmt.order_by(Schedule.weekday, Schedule.start_period)
    schedules = db.scalars(stmt).unique().all()
    return [_serialize_schedule(s) for s in schedules]


# ---------------------------------------------------------------------------
# 考试
# ---------------------------------------------------------------------------
def _serialize_exam(exam: Exam, seat_no: str | None = None) -> dict:
    now = now_local()
    end_dt = datetime.combine(exam.exam_date, time.fromisoformat(exam.end_time))
    start_dt = datetime.combine(exam.exam_date, time.fromisoformat(exam.start_time))
    is_upcoming = end_dt > now
    today = now.date()
    course = exam.course
    return {
        "id": exam.id,
        "title": exam.title,
        "exam_type": exam.exam_type,
        "course_id": exam.course_id,
        "course_name": course.name,
        "course_code": course.code,
        "teacher_name": course.teacher.name if course.teacher else "",
        "exam_date": exam.exam_date.isoformat(),
        "weekday": exam.exam_date.isoweekday(),
        "weekday_label": weekday_name(exam.exam_date.isoweekday()),
        "start_time": exam.start_time,
        "end_time": exam.end_time,
        "location": exam.location,
        "seat_no": seat_no or "待定",
        "status": "upcoming" if is_upcoming else "past",
        "is_upcoming": is_upcoming,
        "is_ongoing": start_dt <= now < end_dt,
        "days_until": (exam.exam_date - today).days,
        "created_at": iso(exam.created_at),
    }


def exams_for_student(
    db: Session,
    student_id: int,
    *,
    course_name: str | None = None,
) -> list[dict]:
    stmt = (
        select(Exam, ExamSeat.seat_no)
        .join(Course, Course.id == Exam.course_id)
        .join(Enrollment, Enrollment.course_id == Exam.course_id)
        .outerjoin(
            ExamSeat,
            (ExamSeat.exam_id == Exam.id) & (ExamSeat.student_id == student_id),
        )
        .where(Enrollment.student_id == student_id)
        .options(joinedload(Exam.course).joinedload(Course.teacher))
    )
    if course_name:
        needle = f"%{course_name.strip()}%"
        stmt = stmt.where(or_(Course.name.ilike(needle), Course.code.ilike(needle)))
    stmt = stmt.order_by(Exam.exam_date, Exam.start_time)
    rows = db.execute(stmt).unique().all()
    return [_serialize_exam(exam, seat_no) for exam, seat_no in rows]


# ---------------------------------------------------------------------------
# 作业
# ---------------------------------------------------------------------------
def _serialize_assignment(assignment: Assignment) -> dict:
    now = now_local()
    is_open = assignment.due_date >= now
    today = now.date()
    course = assignment.course
    return {
        "id": assignment.id,
        "title": assignment.title,
        "description": assignment.description,
        "course_id": assignment.course_id,
        "course_name": course.name,
        "course_code": course.code,
        "teacher_name": course.teacher.name if course.teacher else "",
        "due_date": iso(assignment.due_date),
        "max_score": assignment.max_score,
        "status": "open" if is_open else "closed",
        "is_open": is_open,
        "days_until": (assignment.due_date.date() - today).days,
        "created_at": iso(assignment.created_at),
    }


def assignments_for_student(
    db: Session,
    student_id: int,
    *,
    course_name: str | None = None,
) -> list[dict]:
    stmt = (
        select(Assignment)
        .join(Course, Course.id == Assignment.course_id)
        .join(Enrollment, Enrollment.course_id == Assignment.course_id)
        .where(Enrollment.student_id == student_id)
        .options(joinedload(Assignment.course).joinedload(Course.teacher))
    )
    if course_name:
        needle = f"%{course_name.strip()}%"
        stmt = stmt.where(or_(Course.name.ilike(needle), Course.code.ilike(needle)))
    stmt = stmt.order_by(Assignment.due_date.asc())
    assignments = db.scalars(stmt).unique().all()
    return [_serialize_assignment(a) for a in assignments]


# ---------------------------------------------------------------------------
# 首页仪表盘数据
# ---------------------------------------------------------------------------
def _find_next_class(items: list[dict]) -> dict | None:
    now = now_local()
    today = now.date()
    best: tuple[datetime, datetime, bool, dict] | None = None
    for item in items:
        start_dt = datetime.combine(today, time.fromisoformat(item["start_time"]))
        end_dt = datetime.combine(today, time.fromisoformat(item["end_time"]))
        delta = (item["weekday"] - today.isoweekday()) % 7
        start_dt = start_dt + timedelta(days=delta)
        end_dt = end_dt + timedelta(days=delta)
        ongoing = False
        if start_dt <= now <= end_dt:
            ongoing = True
        elif end_dt < now:
            start_dt += timedelta(days=7)
            end_dt += timedelta(days=7)
        candidate = (start_dt, end_dt, ongoing, item)
        if best is None or candidate[0] < best[0]:
            best = candidate
    if best is None:
        return None
    start_dt, end_dt, ongoing, item = best
    days = (start_dt.date() - today).days
    if ongoing:
        label = f"正在上课 · {item['end_time']} 下课"
    else:
        day_label = "今天" if days == 0 else "明天" if days == 1 else "后天" if days == 2 else f"{start_dt.month}月{start_dt.day}日"
        label = f"{day_label} {item['start_time']}"
    result = dict(item)
    result.update(
        {
            "starts_at": iso(start_dt),
            "ends_at": iso(end_dt),
            "starts_label": label,
            "starts_in_minutes": max(0, int((start_dt - now).total_seconds() // 60)),
            "is_ongoing": ongoing,
        }
    )
    return result


def student_overview(db: Session, student: Student) -> dict:
    profile = student_profile(student)
    timetable = timetable_for_student(db, student.id)
    exams = exams_for_student(db, student.id)
    assignments = assignments_for_student(db, student.id)
    now = now_local()
    today = now.date()

    upcoming_exams = [e for e in exams if e["is_upcoming"]]
    open_assignments = [a for a in assignments if a["is_open"]]
    today_classes = [item for item in timetable if item["weekday"] == today.isoweekday()]
    course_count = int(
        db.scalar(select(func.count(Enrollment.id)).where(Enrollment.student_id == student.id)) or 0
    )

    return {
        "profile": profile,
        "semester": timetable[0]["semester"] if timetable else _semester_from_courses(db, student.id),
        "stats": {
            "course_count": course_count,
            "week_class_count": len(timetable),
            "today_class_count": len(today_classes),
            "upcoming_exam_count": len(upcoming_exams),
            "pending_assignment_count": len(open_assignments),
        },
        "next_class": _find_next_class(timetable),
        "today_classes": today_classes,
        "upcoming_exams": upcoming_exams[:3],
        "upcoming_assignments": open_assignments[:5],
    }


def _semester_from_courses(db: Session, student_id: int) -> str:
    semesters = db.scalars(
        select(Course.semester)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .where(Enrollment.student_id == student_id)
        .distinct()
    ).all()
    return semesters[0] if semesters else ""


# ---------------------------------------------------------------------------
# 教师：作业 / 考试管理
# ---------------------------------------------------------------------------
def teacher_assignments(db: Session, teacher_id: int) -> list[dict]:
    assignments = db.scalars(
        select(Assignment)
        .where(Assignment.teacher_id == teacher_id)
        .options(joinedload(Assignment.course).joinedload(Course.teacher))
        .order_by(Assignment.created_at.desc(), Assignment.due_date.asc())
    ).unique().all()
    result = []
    for assignment in assignments:
        item = _serialize_assignment(assignment)
        item["audience_count"] = _count_enrollments(db, assignment.course_id)
        result.append(item)
    return result


def teacher_exams(db: Session, teacher_id: int) -> list[dict]:
    exams = db.scalars(
        select(Exam)
        .where(Exam.teacher_id == teacher_id)
        .options(joinedload(Exam.course).joinedload(Course.teacher))
        .order_by(Exam.exam_date.asc(), Exam.start_time.asc())
    ).unique().all()
    result = []
    for exam in exams:
        item = _serialize_exam(exam)
        item["audience_count"] = _count_enrollments(db, exam.course_id)
        item["seat_count"] = int(db.scalar(select(func.count(ExamSeat.id)).where(ExamSeat.exam_id == exam.id)) or 0)
        result.append(item)
    return result


def teacher_overview(db: Session, teacher: Teacher) -> dict:
    courses = teacher_courses(db, teacher.id)
    assignments = teacher_assignments(db, teacher.id)
    exams = teacher_exams(db, teacher.id)
    students = teacher_students(db, teacher.id)
    open_assignments = [a for a in assignments if a["is_open"]]
    upcoming_exams = [e for e in exams if e["is_upcoming"]]
    return {
        "profile": teacher_profile(teacher),
        "stats": {
            "course_count": len(courses),
            "student_count": len(students),
            "open_assignment_count": len(open_assignments),
            "upcoming_exam_count": len(upcoming_exams),
        },
        "courses": courses,
        "students": students[:8],
        "recent_assignments": assignments[:4],
        "upcoming_exams": upcoming_exams[:3],
    }


def _teacher_can_access_student(db: Session, teacher_id: int, student_id: int) -> bool:
    found = db.scalar(
        select(Enrollment.id)
        .join(Course, Course.id == Enrollment.course_id)
        .where(Enrollment.student_id == student_id, Course.teacher_id == teacher_id)
        .limit(1)
    )
    return found is not None


def teacher_student_bundle(db: Session, teacher: Teacher, student_no: str) -> dict:
    student = db.scalar(
        select(Student)
        .where(Student.student_no == student_no.strip())
        .options(joinedload(Student.user))
    )
    if student is None:
        raise NotFoundError(f"未找到学号为 {student_no} 的学生")
    if not _teacher_can_access_student(db, teacher.id, student.id):
        raise ForbiddenError("该学生没有选修你所授的课程，无法查看其教务信息")
    return {
        "profile": student_profile(student),
        "timetable": timetable_for_student(db, student.id),
        "exams": exams_for_student(db, student.id),
        "assignments": assignments_for_student(db, student.id),
    }


def _assign_seats(db: Session, exam: Exam, course_id: int) -> list[Student]:
    students = list(
        db.scalars(
            select(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(Enrollment.course_id == course_id)
            .order_by(Student.student_no)
        ).unique()
    )
    for index, student in enumerate(students):
        prefix = chr(ord("A") + (index // 50) % 26)
        seat_no = f"{prefix}-{(index % 50) + 1:02d}"
        exam.seats.append(ExamSeat(student_id=student.id, seat_no=seat_no))
    return students


def publish_assignment(db: Session, teacher: Teacher, payload: AssignmentCreate) -> dict:
    course = get_owned_course(db, teacher.id, payload.course_id)
    due_date = parse_local_datetime(payload.due_date)
    if due_date <= now_local():
        raise InvalidInputError("作业截止时间必须晚于当前时间")
    assignment = Assignment(
        course_id=course.id,
        teacher_id=teacher.id,
        title=payload.title,
        description=payload.description,
        due_date=due_date,
        max_score=payload.max_score,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    assignment.course = course
    item = _serialize_assignment(assignment)
    item["audience_count"] = _count_enrollments(db, course.id)
    return item


def publish_exam(db: Session, teacher: Teacher, payload: ExamCreate) -> dict:
    course = get_owned_course(db, teacher.id, payload.course_id)
    end_dt = datetime.combine(payload.exam_date, time.fromisoformat(payload.end_time))
    if end_dt <= now_local():
        raise InvalidInputError("考试时间必须晚于当前时间")
    students = list(
        db.scalars(
            select(Student)
            .join(Enrollment, Enrollment.student_id == Student.id)
            .where(Enrollment.course_id == course.id)
            .order_by(Student.student_no)
        ).unique()
    )
    if not students:
        raise InvalidInputError("该课程暂无选课学生，无法发布考试")

    exam = Exam(
        course_id=course.id,
        teacher_id=teacher.id,
        title=payload.title,
        exam_type=payload.exam_type,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        location=payload.location,
    )
    db.add(exam)
    db.flush()
    _assign_seats(db, exam, course.id)
    db.commit()
    db.refresh(exam)
    exam.course = course
    item = _serialize_exam(exam)
    item["audience_count"] = len(students)
    item["seat_count"] = len(students)
    item["message"] = f"已发布考试并为 {len(students)} 名学生自动分配座位"
    return item


# 让外部显式看到查询边界，便于测试与审阅
__all__ = [
    "public_user",
    "student_profile",
    "teacher_profile",
    "resolve_teacher_course",
    "get_owned_course",
    "teacher_courses",
    "teacher_students",
    "teacher_course_students",
    "timetable_for_student",
    "exams_for_student",
    "assignments_for_student",
    "student_overview",
    "teacher_assignments",
    "teacher_exams",
    "teacher_overview",
    "teacher_student_bundle",
    "publish_assignment",
    "publish_exam",
    "WEEKDAY_NAMES",
]
