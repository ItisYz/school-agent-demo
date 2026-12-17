"""学生 / 教师工具集。

安全设计：工具在创建时就绑定了当前登录身份，学生侧工具不接受 student_no 参数，
因此不存在“改个学号查别人”的入口；教师工具会通过服务层验证选课关系。
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from langchain_core.tools import tool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.agent.context import AgentContext
from app.errors import AppError
from app.models import Teacher
from app.schemas import AssignmentCreate, ExamCreate
from app.services import academic
from app.services.knowledge import search_knowledge
from app.utils import parse_weekday

logger = logging.getLogger(__name__)


def _dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _ok(message: str, **extra) -> str:
    return _dumps({"ok": True, "message": message, **extra})


def _error(message: str) -> str:
    return _dumps({"ok": False, "error": message})


def _validation_error(exc: ValidationError) -> str:
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(part) for part in first.get("loc", ()))
    return f"参数校验失败：{location} {first.get('msg', '格式不正确')}" if location else "参数格式不正确"


def _handle_exception(exc: Exception) -> str:
    if isinstance(exc, AppError):
        return _error(exc.message)
    if isinstance(exc, ValidationError):
        return _error(_validation_error(exc))
    if isinstance(exc, ValueError):
        return _error(str(exc))
    logger.exception("工具执行出现未预期异常")
    raise exc


# ---------------------------------------------------------------------------
# 学生工具
# ---------------------------------------------------------------------------
def _build_student_tools(db: Session, context: AgentContext) -> list:
    student_id = int(context.student_id)

    @tool
    def get_my_timetable(day: Optional[str] = None, course_name: Optional[str] = None) -> str:
        """查询当前登录学生的个人课表。day 可填 周一/星期一/1 等，不填返回整周；course_name 可按课程名或课程代码筛选。"""
        try:
            weekday = parse_weekday(day)
            if day and weekday is None:
                return _error("无法识别星期，请使用“周一”到“周日”或 1-7")
            items = academic.timetable_for_student(
                db, student_id, day=weekday, course_name=(course_name or "").strip() or None
            )
            return _ok(f"共查询到 {len(items)} 条课程安排", items=items, count=len(items))
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def get_my_exams(course_name: Optional[str] = None, include_past: bool = False) -> str:
        """查询当前登录学生的考试安排（时间、地点、座位号）。默认只返回尚未结束的考试；include_past=true 时包含已结束考试；可按课程名筛选。"""
        try:
            items = academic.exams_for_student(
                db, student_id, course_name=(course_name or "").strip() or None
            )
            if not include_past:
                items = [item for item in items if item["is_upcoming"]]
            return _ok(f"共查询到 {len(items)} 场考试", items=items, count=len(items))
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def get_my_assignments(course_name: Optional[str] = None, include_closed: bool = False) -> str:
        """查询当前登录学生的课程作业及截止时间。默认只返回未截止的作业；include_closed=true 时包含已截止作业；可按课程名筛选。"""
        try:
            items = academic.assignments_for_student(
                db, student_id, course_name=(course_name or "").strip() or None
            )
            if not include_closed:
                items = [item for item in items if item["is_open"]]
            return _ok(f"共查询到 {len(items)} 项作业", items=items, count=len(items))
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def get_my_profile() -> str:
        """查询当前登录学生的个人学籍信息（姓名、学号、专业、班级、联系方式）。"""
        try:
            from app.models import Student

            student = db.get(Student, student_id)
            if student is None:
                return _error("未找到当前学生档案")
            return _ok("个人信息查询成功", profile=academic.student_profile(student))
        except Exception as exc:
            return _handle_exception(exc)

    tools = [get_my_timetable, get_my_exams, get_my_assignments, get_my_profile]
    tools.append(_build_knowledge_tool())
    return tools


# ---------------------------------------------------------------------------
# 知识库工具（两种角色共用）
# ---------------------------------------------------------------------------
def _build_knowledge_tool():
    @tool
    def search_school_knowledge(
        query: str,
        category: Optional[str] = None,
        top_k: int = 4,
    ) -> str:
        """检索校园知识库（RAG），适用于校规校纪、考试规定、选课重修、图书馆、奖助学金、请假流程等非个人数据问题。query 为检索问题；category 可选：学籍考试、选课重修、教务教学、图书资源、奖助勤贷、校园生活、就业升学、其他。"""
        try:
            clean_query = (query or "").strip()
            if not clean_query:
                return _error("检索问题不能为空")
            take = max(1, min(int(top_k or 4), 8))
            results = search_knowledge(clean_query, category=category, top_k=take)
            citations = [
                {
                    "title": item["title"],
                    "category": item["category"],
                    "source": item["source"],
                    "relevance": item["relevance"],
                }
                for item in results
            ]
            message = f"找到 {len(results)} 条相关资料" if results else "知识库中未检索到相关资料"
            return _ok(message, query=clean_query, results=results, citations=citations)
        except Exception as exc:
            return _handle_exception(exc)

    return search_school_knowledge


# ---------------------------------------------------------------------------
# 教师工具
# ---------------------------------------------------------------------------
def _build_teacher_tools(db: Session, context: AgentContext) -> list:
    teacher = db.get(Teacher, int(context.teacher_id)) if context.teacher_id else None
    if teacher is None:
        raise RuntimeError("教师档案不存在，无法创建教师工具")

    @tool
    def list_my_courses() -> str:
        """列出当前教师所授的全部课程，包含课程代码、学分、选课人数和上课时间地点。"""
        try:
            courses = academic.teacher_courses(db, teacher.id)
            return _ok(f"共查询到 {len(courses)} 门课程", courses=courses, count=len(courses))
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def list_my_students() -> str:
        """列出选修了当前教师所授课程的全部学生（去重），包含学号、姓名、专业和班级。"""
        try:
            students = academic.teacher_students(db, teacher.id)
            return _ok(f"共查询到 {len(students)} 名学生", students=students, count=len(students))
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def get_my_course_students(course: str) -> str:
        """查询当前教师某门课程的选课学生名单。course 可填课程名称、课程代码或课程 ID。"""
        try:
            target = academic.resolve_teacher_course(db, teacher.id, course)
            students = academic.teacher_course_students(db, target)
            return _ok(
                f"《{target.name}》共有 {len(students)} 名学生",
                course={"id": target.id, "code": target.code, "name": target.name},
                students=students,
                count=len(students),
            )
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def get_student_academic_info(
        student_no: str,
        sections: Optional[str] = "all",
    ) -> str:
        """查询某位学生的教务信息（专业班级、课表、考试、作业）。仅能查询选修了当前教师课程的学生。student_no 为学号；sections 可填 all、timetable、exams、assignments、profile，多个用逗号分隔。"""
        try:
            clean_no = (student_no or "").strip()
            if not clean_no:
                return _error("请提供学生学号")
            bundle = academic.teacher_student_bundle(db, teacher, clean_no)
            wanted = {
                part.strip().lower() for part in (sections or "all").split(",") if part.strip()
            } or {"all"}
            include_all = "all" in wanted
            payload = {}
            if include_all or "profile" in wanted:
                payload["profile"] = bundle["profile"]
            if include_all or "timetable" in wanted:
                payload["timetable"] = bundle["timetable"]
            if include_all or "exams" in wanted:
                payload["exams"] = bundle["exams"]
            if include_all or "assignments" in wanted:
                payload["assignments"] = bundle["assignments"]
            return _ok(f"已查询到学生 {student_no} 的教务信息", **payload)
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def publish_assignment(
        course: str,
        title: str,
        due_date: str,
        description: str = "",
        max_score: int = 100,
    ) -> str:
        """为当前教师的一门课程发布作业。course 可填课程名称、课程代码或课程 ID；due_date 为截止时间（ISO 格式，如 2026-12-28T23:59）；description 为作业说明；max_score 为满分（默认 100）。"""
        try:
            target = academic.resolve_teacher_course(db, teacher.id, course)
            payload = AssignmentCreate(
                course_id=target.id,
                title=title,
                description=description or "",
                due_date=due_date,
                max_score=int(max_score or 100),
            )
            item = academic.publish_assignment(db, teacher, payload)
            item["course_name"] = target.name
            return _ok(
                f"已为《{target.name}》发布作业《{item['title']}》，共 {item.get('audience_count', 0)} 名学生可见",
                assignment=item,
            )
        except Exception as exc:
            return _handle_exception(exc)

    @tool
    def publish_exam(
        course: str,
        title: str,
        exam_date: str,
        start_time: str,
        end_time: str,
        location: str,
        exam_type: str = "期末考试",
    ) -> str:
        """为当前教师的一门课程发布考试，并自动为选课学生分配座位。course 可填课程名称、课程代码或课程 ID；exam_date 为日期（如 2026-12-28）；start_time/end_time 为 HH:MM；location 为考场；exam_type 可为期末考试、期中考试、补考、随堂测验。"""
        try:
            target = academic.resolve_teacher_course(db, teacher.id, course)
            payload = ExamCreate(
                course_id=target.id,
                title=title,
                exam_type=exam_type or "期末考试",
                exam_date=exam_date,
                start_time=start_time,
                end_time=end_time,
                location=location,
            )
            item = academic.publish_exam(db, teacher, payload)
            item["course_name"] = target.name
            return _ok(item.get("message", "考试发布成功"), exam=item)
        except Exception as exc:
            return _handle_exception(exc)

    return [
        list_my_courses,
        list_my_students,
        get_my_course_students,
        get_student_academic_info,
        publish_assignment,
        publish_exam,
        _build_knowledge_tool(),
    ]


def build_tools(db: Session, context: AgentContext) -> list:
    if context.role == "student":
        return _build_student_tools(db, context)
    return _build_teacher_tools(db, context)
