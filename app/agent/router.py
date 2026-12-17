"""本地规则兜底引擎。

未配置大模型（或大模型调用失败）时，用确定性的意图识别完成常见查询。
它不替代 LLM，但保证 demo 在没有 API Key 的情况下也能真实调用工具、访问数据库与 RAG。
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.agent.context import AgentContext
from app.agent.types import AgentResult
from app.errors import AppError
from app.schemas import AssignmentCreate, ExamCreate
from app.services import academic
from app.services.knowledge import search_knowledge
from app.utils import now_local, parse_weekday, weekday_name

logger = logging.getLogger(__name__)

# 只要出现这些词，就优先查校园知识库（规则/流程类问题）
POLICY_WORDS = (
    "规定", "规则", "办法", "流程", "政策", "校历", "学籍", "学分", "绩点", "选课", "重修",
    "免修", "缓考", "补考", "作弊", "考试纪律", "考场规则", "成绩复核", "成绩", "证件",
    "带什么", "迟到", "注意事项", "申请", "奖学金", "助学金", "助学贷款", "勤工助学",
    "请假", "宿舍", "校园卡", "挂失", "图书馆", "借书", "续借", "开放时间", "自习室",
    "校医院", "医保", "心理咨询", "转专业", "休学", "复学", "退学", "毕业", "学位",
    "就业", "保研", "考研", "实习", "挂科",
)

SCHEDULE_WORDS = (
    "课表", "课程表", "有什么课", "有哪些课", "什么课", "几点上课", "在哪上课", "上课地点",
    "我的课程", "选了哪些课", "几门课", "课程安排",
)
EXAM_WORDS = ("考试", "考场", "座位", "期末考试", "期中考试", "随堂测验", "考试安排", "考试时间")
ASSIGNMENT_WORDS = (
    "作业", "实验报告", "课程设计", "大作业", "截止", "ddl", "未交", "待交", "要交",
)
PROFILE_WORDS = ("我是谁", "我的学号", "个人信息", "学籍信息", "我的信息", "我的资料", "联系方式")
GREETING_RE = re.compile(r"^(你好|您好|嗨|hi|hello|早上好|上午好|下午好|晚上好|在吗)[!！。,.，\s]*$", re.I)

DATE_PATTERN = r"(?P<year>\d{4})\s*[-/.年]\s*(?P<month>\d{1,2})\s*[-/.月]\s*(?P<day>\d{1,2})\s*日?"
DATE_ONLY_RE = re.compile(DATE_PATTERN)
DATE_TIME_RE = re.compile(
    DATE_PATTERN + r"(?:\s*[T ]?\s*(?P<hour>\d{1,2})\s*[:：]\s*(?P<minute>\d{2}))?"
)
TIME_RANGE_RE = re.compile(
    r"(?<!\d)(?P<sh>\d{1,2})\s*[:：]\s*(?P<sm>\d{2})\s*(?:-|–|—|~|至|到)\s*(?P<eh>\d{1,2})\s*[:：]\s*(?P<em>\d{2})(?!\d)"
)
STUDENT_NO_RE = re.compile(r"(?<!\d)(\d{8,12})(?!\d)")

PUBLISH_ASSIGNMENT_RE = re.compile(r"(?:发布|布置|新增)(?:一份|一个|一次)?(?:新的)?作业")
PUBLISH_EXAM_RE = re.compile(r"(?:发布|安排|新增)(?:一场|一次|一个)?(?:新的)?考试")


# ---------------------------------------------------------------------------
# 格式化辅助
# ---------------------------------------------------------------------------
def _short_cn_date(value: str) -> str:
    try:
        parsed = datetime.strptime(value[:10], "%Y-%m-%d")
    except (ValueError, TypeError):
        return value
    return f"{parsed.month}月{parsed.day}日"


def _short_cn_datetime(value: str | None) -> str:
    if not value:
        return "时间待定"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    return f"{parsed.month}月{parsed.day}日 {parsed.strftime('%H:%M')}"


def _days_suffix(days: int) -> str:
    if days < 0:
        return f"已截止 {-days} 天"
    if days == 0:
        return "今天截止"
    return f"还剩 {days} 天"


def _exam_days_suffix(exam: dict) -> str:
    if exam.get("is_ongoing"):
        return "正在进行"
    days = exam.get("days_until", 0)
    if days < 0:
        return f"已结束 {-days} 天"
    if days == 0:
        return "今天举行"
    return f"还有 {days} 天"


class FallbackRouter:
    """把自然语言问题映射成业务服务调用，并生成带工具轨迹的回答。"""

    def __init__(self, db: Session, context: AgentContext):
        self.db = db
        self.context = context
        self.now = now_local()
        self.today = self.now.date()
        self.trace: list[dict] = []
        self.citations: list[dict] = []
        self.started_at = time.perf_counter()

    # ------------------------------------------------------------------
    # 入口
    # ------------------------------------------------------------------
    def answer(self, message: str) -> AgentResult:
        text = (message or "").strip()
        if self.context.role == "student":
            reply = self._answer_student(text)
        else:
            reply = self._answer_teacher(text)
        if not reply:
            reply = self._kb_answer(text)
        return AgentResult(
            reply=reply,
            mode="fallback",
            trace=self.trace,
            citations=self.citations,
            latency_ms=int((time.perf_counter() - self.started_at) * 1000),
        )

    def _add_trace(
        self,
        tool: str,
        args: dict,
        summary: str,
        started: float,
        *,
        ok: bool = True,
    ) -> None:
        self.trace.append(
            {
                "type": "tool",
                "tool": tool,
                "args": args,
                "ok": ok,
                "elapsed_ms": int((time.perf_counter() - started) * 1000),
                "summary": (summary or "")[:180],
            }
        )

    # ------------------------------------------------------------------
    # 学生问答
    # ------------------------------------------------------------------
    def _answer_student(self, q: str) -> str | None:
        if self._has_policy(q):
            return self._kb_answer(q)
        wants_schedule = any(word in q for word in SCHEDULE_WORDS) or (
            "课程" in q and any(word in q for word in ("我的", "哪些", "几门"))
        )
        wants_exam = any(word in q for word in EXAM_WORDS)
        wants_assignment = any(word in q.lower() for word in ASSIGNMENT_WORDS)
        wants_profile = any(word in q for word in PROFILE_WORDS)

        if not any((wants_schedule, wants_exam, wants_assignment, wants_profile)):
            if GREETING_RE.match(q):
                return (
                    f"你好，{self.context.display_name}！我是知校校园助手。\n\n"
                    "我可以帮你查课表、考试、作业，也可以回答校规校纪、图书馆、奖助学金等问题。"
                    "试试问我：“我明天有什么课？”"
                )
            return self._kb_answer(q)

        parts: list[str] = []
        if wants_profile:
            parts.append(self._student_profile_section())
        if wants_schedule:
            parts.append(self._student_schedule_section(q))
        if wants_exam:
            parts.append(self._student_exam_section())
        if wants_assignment:
            parts.append(self._student_assignment_section())
        if not parts:
            return self._kb_answer(q)
        body = "\n\n".join(part for part in parts if part)
        if wants_schedule and wants_exam and wants_assignment:
            body += "\n\n如需查询校历、考试规定或办事流程，可以继续问我。"
        return body

    def _student_profile_section(self) -> str:
        profile = self._get_student_profile()
        if profile is None:
            return "未找到你的学籍档案。"
        return (
            f"**你的个人信息**\n"
            f"- 姓名：{profile['name']}（学号 {profile['student_no']}）\n"
            f"- 专业班级：{profile['major']} · {profile['class_name']} · {profile['grade']}\n"
            f"- 联系方式：{profile.get('phone') or '未填写'} / {profile.get('email') or '未填写'}"
        )

    def _get_student_profile(self) -> dict | None:
        from app.models import Student

        student = self.db.get(Student, int(self.context.student_id)) if self.context.student_id else None
        if student is None:
            return None
        started = time.perf_counter()
        result = academic.student_profile(student)
        self._add_trace("get_my_profile", {}, "个人信息查询成功", started)
        return result

    def _student_schedule_section(self, q: str) -> str:
        day = self._extract_day(q)
        args = {"day": day} if day is not None else {}
        started = time.perf_counter()
        try:
            items = academic.timetable_for_student(self.db, int(self.context.student_id), day=day)
        except Exception as exc:  # 不应发生，保底给出可读错误
            logger.exception("查询课表失败")
            self._add_trace("get_my_timetable", args, str(exc), started, ok=False)
            return f"查询课表时遇到问题：{type(exc).__name__}，请稍后再试。"
        summary = f"共查询到 {len(items)} 条课程安排"
        self._add_trace("get_my_timetable", args, summary, started)
        return self._format_schedule(items, "你的课表")

    def _student_exam_section(self) -> str:
        started = time.perf_counter()
        try:
            items = academic.exams_for_student(self.db, int(self.context.student_id))
        except Exception as exc:
            logger.exception("查询考试失败")
            self._add_trace("get_my_exams", {}, str(exc), started, ok=False)
            return f"查询考试安排时遇到问题：{type(exc).__name__}。"
        upcoming = [item for item in items if item["is_upcoming"]]
        self._add_trace("get_my_exams", {}, f"共查询到 {len(upcoming)} 场尚未结束的考试", started)
        if not upcoming:
            return "**你的考试安排**\n\n目前没有即将举行的考试。"
        lines = ["**你的考试安排**"]
        for item in upcoming:
            lines.append(
                f"- **{item['course_name']} · {item['title']}**：{_short_cn_date(item['exam_date'])}"
                f"（{item['weekday_label']}）{item['start_time']}–{item['end_time']}，"
                f"{item['location']}，座位 {item['seat_no']}（{_exam_days_suffix(item)}）"
            )
        return "\n".join(lines)

    def _student_assignment_section(self) -> str:
        started = time.perf_counter()
        try:
            items = academic.assignments_for_student(self.db, int(self.context.student_id))
        except Exception as exc:
            logger.exception("查询作业失败")
            self._add_trace("get_my_assignments", {}, str(exc), started, ok=False)
            return f"查询作业时遇到问题：{type(exc).__name__}。"
        open_items = [item for item in items if item["is_open"]]
        self._add_trace("get_my_assignments", {}, f"共查询到 {len(open_items)} 项未截止作业", started)
        if not open_items:
            return "**你的作业**\n\n目前没有未截止的作业。"
        lines = ["**你的待交作业**"]
        for item in open_items:
            lines.append(
                f"- **{item['course_name']} · {item['title']}**：截止 {_short_cn_datetime(item['due_date'])}"
                f"（{_days_suffix(item['days_until'])}），满分 {item['max_score']} 分"
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 教师问答
    # ------------------------------------------------------------------
    def _answer_teacher(self, q: str) -> str | None:
        publish_reply = self._teacher_publish(q)
        if publish_reply is not None:
            return publish_reply

        student_no_match = STUDENT_NO_RE.search(q)
        student_no = student_no_match.group(1) if student_no_match else None
        if student_no:
            has_data_intent = self._teacher_student_intent(q)
            has_help_intent = any(
                word in q for word in ("规定", "规则", "办法", "流程", "如何", "怎么", "怎样", "申请", "补考", "缓考", "作弊", "成绩", "证件", "注意")
            )
            if has_data_intent and not has_help_intent:
                return self._teacher_student_info(q, student_no)
            if not self._has_policy(q):
                return self._teacher_student_info(q, student_no)

        if self._has_policy(q):
            return self._kb_answer(q)

        if any(word in q for word in ("我教", "我的课程", "所授", "授课课程", "课程列表", "教哪些课")):
            return self._teacher_courses_section()

        matched_course = self._match_teacher_course(q)
        if matched_course is not None and any(word in q for word in ("名单", "哪些学生", "谁选", "选课学生")):
            return self._teacher_roster_section(matched_course["id"])

        if any(word in q for word in ("我的学生", "学生名单", "哪些学生", "所有学生", "全部学生")):
            return self._teacher_students_section()

        if GREETING_RE.match(q):
            return (
                f"你好，{self.context.display_name}老师！我是知校校园助手。\n\n"
                "我可以帮你查看授课课程和学生名单，也可以发布作业、考试，或回答校内流程类问题。"
            )

        # 最后回退到知识库
        return self._kb_answer(q)

    def _teacher_courses_section(self) -> str:
        started = time.perf_counter()
        courses = academic.teacher_courses(self.db, int(self.context.teacher_id))
        self._add_trace("list_my_courses", {}, f"共查询到 {len(courses)} 门课程", started)
        if not courses:
            return "你目前没有授课课程。"
        lines = ["**我教授的课程**"]
        for course in courses:
            lines.append(
                f"- **{course['name']}**（{course['code']}）· {course['credits']:g} 学分 · "
                f"{course['student_count']} 人选课\n  {course['schedule_summary']}"
            )
        return "\n".join(lines)

    def _teacher_students_section(self) -> str:
        started = time.perf_counter()
        students = academic.teacher_students(self.db, int(self.context.teacher_id))
        self._add_trace("list_my_students", {}, f"共查询到 {len(students)} 名学生", started)
        if not students:
            return "你所授课程中暂无选课学生。"
        lines = ["**选修你课程的学生**"]
        for student in students:
            lines.append(
                f"- {student['name']}（{student['student_no']}）· {student['class_name']} · {student['major']}"
            )
        return "\n".join(lines)

    def _teacher_roster_section(self, course_id: int) -> str:
        started = time.perf_counter()
        try:
            course = academic.get_owned_course(self.db, int(self.context.teacher_id), course_id)
            students = academic.teacher_course_students(self.db, course)
        except AppError as exc:
            self._add_trace("get_my_course_students", {"course": course_id}, exc.message, started, ok=False)
            return f"查询课程名单失败：{exc.message}"
        self._add_trace(
            "get_my_course_students",
            {"course": course_id},
            f"《{course.name}》共有 {len(students)} 名学生",
            started,
        )
        lines = [f"**《{course.name}》选课名单（{len(students)} 人）**"]
        if not students:
            lines.append("暂无学生选课。")
        for student in students:
            lines.append(f"- {student['name']}（{student['student_no']}）· {student['class_name']}")
        return "\n".join(lines)

    def _teacher_student_info(self, q: str, student_no: str) -> str:
        wants_schedule = any(word in q for word in SCHEDULE_WORDS) or "课表" in q
        wants_exam = any(word in q for word in EXAM_WORDS)
        wants_assignment = any(word in q.lower() for word in ASSIGNMENT_WORDS)
        wants_profile = any(word in q for word in PROFILE_WORDS) or "信息" in q
        selected = [
            name
            for name, wanted in (
                ("profile", wants_profile),
                ("timetable", wants_schedule),
                ("exams", wants_exam),
                ("assignments", wants_assignment),
            )
            if wanted
        ]
        include_all = not selected
        sections = "all" if include_all else ",".join(selected)
        started = time.perf_counter()
        try:
            from app.models import Teacher

            teacher = self.db.get(Teacher, int(self.context.teacher_id))
            bundle = academic.teacher_student_bundle(self.db, teacher, student_no)
        except AppError as exc:
            self._add_trace(
                "get_student_academic_info",
                {"student_no": student_no, "sections": sections},
                exc.message,
                started,
                ok=False,
            )
            return f"无法查询学号 {student_no} 的学生：{exc.message}"
        except Exception as exc:
            logger.exception("教师查询学生信息失败")
            self._add_trace(
                "get_student_academic_info",
                {"student_no": student_no, "sections": sections},
                str(exc),
                started,
                ok=False,
            )
            return f"查询学号 {student_no} 时出现异常：{type(exc).__name__}。"
        self._add_trace(
            "get_student_academic_info",
            {"student_no": student_no, "sections": sections},
            f"已查询学生 {student_no} 的教务信息",
            started,
        )
        profile = bundle["profile"]
        parts = [
            f"**{profile['name']}（{profile['student_no']}）**\n"
            f"- 专业班级：{profile['major']} · {profile['class_name']} · {profile['grade']}\n"
            f"- 联系方式：{profile.get('phone') or '未填写'} / {profile.get('email') or '未填写'}"
        ]
        if include_all or wants_schedule:
            parts.append(self._format_schedule(bundle["timetable"], "课表"))
        if include_all or wants_exam:
            upcoming = [item for item in bundle["exams"] if item["is_upcoming"]]
            if upcoming:
                lines = ["**考试安排（尚未结束）**"]
                for item in upcoming:
                    lines.append(
                        f"- **{item['course_name']} · {item['title']}**：{_short_cn_date(item['exam_date'])}"
                        f"（{item['weekday_label']}）{item['start_time']}–{item['end_time']}，"
                        f"{item['location']}，座位 {item['seat_no']}"
                    )
                parts.append("\n".join(lines))
            else:
                parts.append("**考试安排**\n\n暂无即将举行的考试。")
        if include_all or wants_assignment:
            open_items = [item for item in bundle["assignments"] if item["is_open"]]
            if open_items:
                lines = ["**待交作业**"]
                for item in open_items:
                    lines.append(
                        f"- **{item['course_name']} · {item['title']}**：截止 "
                        f"{_short_cn_datetime(item['due_date'])}（{_days_suffix(item['days_until'])}）"
                    )
                parts.append("\n".join(lines))
            else:
                parts.append("**待交作业**\n\n没有未截止的作业。")
        return "\n\n".join(parts)

    # ------------------------------------------------------------------
    # 教师发布（规则兜底的结构化解析）
    # ------------------------------------------------------------------
    def _teacher_publish(self, q: str) -> str | None:
        is_assignment = bool(PUBLISH_ASSIGNMENT_RE.search(q))
        is_exam = bool(PUBLISH_EXAM_RE.search(q))
        if not is_assignment and not is_exam:
            return None
        if self._is_publish_question(q):
            return self._publish_help("assignment" if is_assignment else "exam")
        if is_assignment:
            return self._publish_assignment_fallback(q)
        return self._publish_exam_fallback(q)

    @staticmethod
    def _is_publish_question(q: str) -> bool:
        """区分“怎么发布”与“帮我发布”。只在提问词直接修饰发布动作时返回 True。"""
        return bool(
            re.search(r"(?:如何|怎么|怎样|可以吗|能否|需要哪些|需要什么)\s*(?:发布|布置|新增)", q)
            or re.search(r"(?:发布|布置|新增)(?:作业|考试)?(?:的)?(?:流程|步骤|需要什么|需要哪些)", q)
            or ("注意事项" in q and not re.search(DATE_PATTERN, q))
        )

    def _publish_assignment_fallback(self, q: str) -> str:
        courses = academic.teacher_courses(self.db, int(self.context.teacher_id))
        course = self._match_teacher_course(q, courses)
        title = self._extract_publish_title(q, "作业")
        due_date = self._extract_due_datetime(q)
        missing: list[str] = []
        if course is None:
            missing.append("课程名称")
        if not title:
            missing.append("作业标题")
        if not due_date:
            missing.append("截止时间")
        if missing:
            return self._publish_help("assignment", missing)

        description = self._extract_description(q)
        score_match = re.search(r"(?:满分|总分)\s*[：:]?\s*(\d{1,3})", q)
        max_score = int(score_match.group(1)) if score_match else 100
        started = time.perf_counter()
        try:
            payload = AssignmentCreate(
                course_id=course["id"],
                title=title,
                description=description,
                due_date=due_date,
                max_score=max_score,
            )
            item = academic.publish_assignment(self.db, self._teacher(), payload)
        except AppError as exc:
            self._add_trace(
                "publish_assignment",
                {"course": course["name"], "title": title},
                exc.message,
                started,
                ok=False,
            )
            return f"作业发布失败：{exc.message}"
        except Exception as exc:
            logger.exception("规则引擎发布作业失败")
            self._add_trace(
                "publish_assignment",
                {"course": course["name"], "title": title},
                f"{type(exc).__name__}: {exc}",
                started,
                ok=False,
            )
            from pydantic import ValidationError

            if isinstance(exc, ValidationError):
                first = exc.errors()[0] if exc.errors() else {}
                return f"作业发布失败：参数不正确（{first.get('msg', '请检查日期与满分）')}）"
            return f"作业发布失败：{type(exc).__name__}，请检查输入后重试。"
        self._add_trace(
            "publish_assignment",
            {"course": course["name"], "title": title, "due_date": due_date},
            f"已为《{course['name']}》发布作业《{item['title']}》",
            started,
        )
        return (
            f"**作业已发布**\n\n"
            f"- 课程：{course['name']}\n"
            f"- 标题：{item['title']}\n"
            f"- 截止时间：{_short_cn_datetime(item['due_date'])}\n"
            f"- 满分：{item['max_score']} 分\n"
            f"- 可见学生：{item.get('audience_count', 0)} 人\n\n"
            "学生刷新「我的作业」后即可看到。"
        )

    def _publish_exam_fallback(self, q: str) -> str:
        courses = academic.teacher_courses(self.db, int(self.context.teacher_id))
        course = self._match_teacher_course(q, courses)
        exam_date = self._extract_exam_date(q)
        time_range = self._extract_time_range(q)
        location = self._extract_location(q)
        missing: list[str] = []
        if course is None:
            missing.append("课程名称")
        if not exam_date:
            missing.append("考试日期")
        if not time_range:
            missing.append("考试起止时间")
        if not location:
            missing.append("考试地点")
        if missing:
            return self._publish_help("exam", missing)

        exam_type = self._extract_exam_type(q)
        title = self._extract_publish_title(q, "考试") or exam_type
        start_time, end_time = time_range
        started = time.perf_counter()
        try:
            payload = ExamCreate(
                course_id=course["id"],
                title=title,
                exam_type=exam_type,
                exam_date=exam_date,
                start_time=start_time,
                end_time=end_time,
                location=location,
            )
            item = academic.publish_exam(self.db, self._teacher(), payload)
        except AppError as exc:
            self._add_trace(
                "publish_exam",
                {"course": course["name"], "title": title},
                exc.message,
                started,
                ok=False,
            )
            return f"考试发布失败：{exc.message}"
        except Exception as exc:
            logger.exception("规则引擎发布考试失败")
            self._add_trace(
                "publish_exam",
                {"course": course["name"], "title": title},
                f"{type(exc).__name__}: {exc}",
                started,
                ok=False,
            )
            from pydantic import ValidationError

            if isinstance(exc, ValidationError):
                first = exc.errors()[0] if exc.errors() else {}
                return f"考试发布失败：参数不正确（{first.get('msg', '请检查日期与时间）')}）"
            return f"考试发布失败：{type(exc).__name__}，请检查输入后重试。"
        self._add_trace(
            "publish_exam",
            {
                "course": course["name"],
                "title": title,
                "exam_date": exam_date.isoformat(),
                "start_time": start_time,
                "end_time": end_time,
                "location": location,
            },
            f"已为《{course['name']}》发布考试《{item['title']}》",
            started,
        )
        return (
            f"**考试已发布**\n\n"
            f"- 课程：{course['name']}\n"
            f"- 考试：{item['title']}（{item['exam_type']}）\n"
            f"- 时间：{_short_cn_date(item['exam_date'])}（{item['weekday_label']}）"
            f" {item['start_time']}–{item['end_time']}\n"
            f"- 地点：{item['location']}\n"
            f"- 已为 {item.get('seat_count', item.get('audience_count', 0))} 名学生自动分配座位\n\n"
            "学生刷新「考试安排」后即可看到时间和座位号。"
        )

    def _publish_help(self, kind: str, missing: list[str] | None = None) -> str:
        example_date = (self.today + timedelta(days=5)).isoformat()
        if kind == "assignment":
            prefix = "还缺少：" + "、".join(missing) + "。\n\n" if missing else ""
            return (
                f"{prefix}**发布作业**请包含：课程、标题、截止时间。可以直接这样对我说：\n\n"
                f"给数据结构发布作业：实验五 最短路径，说明：提交代码与实验报告，截止{example_date} 23:59，满分100\n\n"
                "也可以使用左侧菜单中的「发布作业」表单。"
            )
        prefix = "还缺少：" + "、".join(missing) + "。\n\n" if missing else ""
        return (
            f"{prefix}**发布考试**请包含：课程、考试日期、起止时间、地点（标题可选）。可以直接这样对我说：\n\n"
            f"给数据结构发布考试：期末考试，日期：{example_date}，时间：09:00-11:00，地点：教一-101\n\n"
            "也可以使用左侧菜单中的「发布考试」表单。"
        )

    def _teacher(self):
        from app.models import Teacher

        teacher = self.db.get(Teacher, int(self.context.teacher_id))
        if teacher is None:
            raise AppError("教师档案不存在")
        return teacher

    # ------------------------------------------------------------------
    # 知识库兜底
    # ------------------------------------------------------------------
    def _kb_answer(self, q: str) -> str:
        started = time.perf_counter()
        try:
            results = search_knowledge(q, top_k=4)
        except AppError as exc:
            self._add_trace("search_school_knowledge", {"query": q}, exc.message, started, ok=False)
            return f"校园知识库暂时不可用：{exc.message}"
        except Exception as exc:
            logger.exception("知识库检索失败")
            self._add_trace("search_school_knowledge", {"query": q}, str(exc), started, ok=False)
            return "校园知识库暂时不可用，请稍后再试。"

        self._add_trace(
            "search_school_knowledge",
            {"query": q},
            f"找到 {len(results)} 条相关资料" if results else "知识库中未检索到相关资料",
            started,
        )
        for item in results:
            key = (item["title"], item["source"])
            if key not in {(c["title"], c["source"]) for c in self.citations}:
                self.citations.append(
                    {
                        "title": item["title"],
                        "category": item["category"],
                        "source": item["source"],
                        "relevance": item["relevance"],
                    }
                )
        if not results:
            return (
                "我在校园知识库中暂时没有找到与该问题直接相关的资料。\n\n"
                "你可以换一种问法，或尝试查询：课表、考试安排、待交作业。"
            )
        lines = ["我从校园知识库中找到了以下信息："]
        for item in results[:3]:
            content = item["content"].strip()
            if len(content) > 420:
                content = content[:420].rstrip() + "…"
            lines.append(f"\n**《{item['title']}》**（{item['category']}）\n{content}")
        lines.append("\n以上内容来自校园知识库，请以学校最新正式通知为准。")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 解析辅助
    # ------------------------------------------------------------------
    @staticmethod
    def _has_policy(q: str) -> bool:
        return any(word in q for word in POLICY_WORDS)

    @staticmethod
    def _teacher_student_intent(q: str) -> bool:
        return (
            any(word in q for word in SCHEDULE_WORDS)
            or "课表" in q
            or any(word in q for word in EXAM_WORDS)
            or any(word in q.lower() for word in ASSIGNMENT_WORDS)
            or any(word in q for word in PROFILE_WORDS)
            or "信息" in q
            or "学籍" in q
        )

    def _extract_day(self, q: str) -> int | None:
        if "今天" in q or "今日" in q:
            return self.now.isoweekday()
        if "明天" in q:
            return (self.now + timedelta(days=1)).isoweekday()
        if "后天" in q:
            return (self.now + timedelta(days=2)).isoweekday()
        match = re.search(r"(?:周|星期|礼拜)([一二三四五六日天])", q)
        if match:
            return parse_weekday(match.group(1))
        return None

    @staticmethod
    def _format_schedule(items: list[dict], title: str) -> str:
        if not items:
            return f"**{title}**\n\n没有查到课程安排。"
        lines = [f"**{title}**"]
        grouped: dict[int, list[dict]] = {}
        for item in items:
            grouped.setdefault(item["weekday"], []).append(item)
        for weekday in sorted(grouped):
            lines.append(f"\n**{weekday_name(weekday)}**")
            for item in sorted(grouped[weekday], key=lambda x: x["start_period"]):
                lines.append(
                    f"- {item['start_time']}–{item['end_time']} · **{item['course_name']}** · "
                    f"{item['period_text']} · {item['location']} · {item['teacher_name']} · {item['week_range']}"
                )
        return "\n".join(lines)

    def _match_teacher_course(self, q: str, courses: list[dict] | None = None) -> dict | None:
        courses = courses if courses is not None else academic.teacher_courses(self.db, int(self.context.teacher_id))
        if not courses:
            return None
        lowered = q.lower()
        matches = [
            course for course in courses
            if course["name"].lower() in lowered or course["code"].lower() in lowered
        ]
        if matches:
            return max(matches, key=lambda course: len(course["name"]))
        if len(courses) == 1 and re.search(r"给|为|作业|考试|课程", q):
            return courses[0]
        return None

    @staticmethod
    def _extract_publish_title(q: str, object_word: str) -> str | None:
        explicit = re.search(r"(?:标题|名称)\s*[：:]\s*([^\n，,。；;]+)", q)
        if explicit:
            return explicit.group(1).strip(" ：:，,。；;")
        match = re.search(rf"{object_word}\s*[：:]\s*([^\n]+)", q)
        if not match:
            return None
        tail = match.group(1)
        tail = re.split(
            r"(?:[，,；;。]|(?:说明|要求|截止时间|截止|满分|总分|日期|时间|地点|考场|考试类型)\s*[：:])",
            tail,
            maxsplit=1,
        )[0]
        title = tail.strip(" ：:，,。；;")
        return title or None

    def _extract_due_datetime(self, q: str) -> str | None:
        marker = re.search(r"(?:截止时间|截止日期|deadline|due|截止)", q, re.I)
        if not marker:
            return None
        match = DATE_TIME_RE.search(q, marker.start())
        if not match:
            return None
        year, month, day = int(match.group("year")), int(match.group("month")), int(match.group("day"))
        hour = int(match.group("hour")) if match.group("hour") is not None else 23
        minute = int(match.group("minute")) if match.group("minute") is not None else 59
        try:
            due = datetime(year, month, day, hour, minute)
        except ValueError:
            return None
        return due.strftime("%Y-%m-%dT%H:%M")

    def _extract_exam_date(self, q: str):
        marker = re.search(r"(?:考试日期|日期)\s*[：:]?\s*", q)
        match = DATE_ONLY_RE.search(q, marker.end()) if marker else DATE_ONLY_RE.search(q)
        if not match:
            return None
        try:
            from datetime import date

            return date(int(match.group("year")), int(match.group("month")), int(match.group("day")))
        except ValueError:
            return None

    @staticmethod
    def _extract_time_range(q: str) -> tuple[str, str] | None:
        match = TIME_RANGE_RE.search(q)
        if not match:
            return None
        try:
            start = datetime.strptime(f"{int(match.group('sh')):02d}:{match.group('sm')}", "%H:%M")
            end = datetime.strptime(f"{int(match.group('eh')):02d}:{match.group('em')}", "%H:%M")
        except ValueError:
            return None
        if end <= start:
            return None
        return start.strftime("%H:%M"), end.strftime("%H:%M")

    @staticmethod
    def _extract_location(q: str) -> str | None:
        match = re.search(r"(?:考试地点|地点|考场|教室)\s*[：:]?\s*([^\n，,。；;]+)", q)
        if not match:
            return None
        location = match.group(1).strip()
        location = re.split(r"\s*(?:考试类型|类型|时间|日期|监考)\s*[：:]", location, maxsplit=1)[0]
        location = location.strip(" ：:，,。；;")
        return location or None

    @staticmethod
    def _extract_exam_type(q: str) -> str:
        if "期中" in q:
            return "期中考试"
        if "补考" in q:
            return "补考"
        if "随堂" in q or "测验" in q:
            return "随堂测验"
        return "期末考试"

    @staticmethod
    def _extract_description(q: str) -> str:
        match = re.search(r"(?:说明|描述|要求)\s*[：:]\s*(.+)", q, re.S)
        if not match:
            return ""
        tail = match.group(1)
        tail = re.split(
            r"(?:[，,；;。]\s*)?(?:截止时间|截止日期|截止|满分|总分)\s*[：:]?",
            tail,
            maxsplit=1,
        )[0]
        return tail.strip(" ：:，,。；;")


__all__ = ["FallbackRouter", "POLICY_WORDS"]
