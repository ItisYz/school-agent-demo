"""智能体运行上下文。"""
from __future__ import annotations

from dataclasses import dataclass

from app.models import User


@dataclass(frozen=True)
class AgentContext:
    user_id: int
    role: str
    display_name: str
    student_id: int | None = None
    student_no: str | None = None
    teacher_id: int | None = None
    teacher_no: str | None = None

    @property
    def identity_label(self) -> str:
        if self.role == "student":
            return f"学生 {self.display_name}（学号 {self.student_no}）"
        return f"教师 {self.display_name}（工号 {self.teacher_no}）"


def build_context(user: User) -> AgentContext:
    if user.role == "student" and user.student is not None:
        return AgentContext(
            user_id=user.id,
            role="student",
            display_name=user.display_name,
            student_id=user.student.id,
            student_no=user.student.student_no,
        )
    return AgentContext(
        user_id=user.id,
        role="teacher",
        display_name=user.display_name,
        teacher_id=user.teacher.id if user.teacher else None,
        teacher_no=user.teacher.teacher_no if user.teacher else None,
    )
