"""请求体模型。响应统一使用普通 dict，方便前端按需消费。"""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.utils import parse_clock

Role = Literal["student", "teacher"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)
    role: Optional[Role] = None

    @field_validator("username")
    @classmethod
    def _strip_username(cls, value: str) -> str:
        return value.strip()


class AssignmentCreate(BaseModel):
    course_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=5000)
    due_date: datetime
    max_score: int = Field(default=100, ge=1, le=200)

    @field_validator("title", "description")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return value.strip()


class ExamCreate(BaseModel):
    course_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=150)
    exam_type: str = Field(default="期末考试", max_length=40)
    exam_date: date
    start_time: str
    end_time: str
    location: str = Field(min_length=1, max_length=120)

    @field_validator("title", "exam_type", "location")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("start_time", "end_time")
    @classmethod
    def _normalize_time(cls, value: str) -> str:
        return parse_clock(value).strftime("%H:%M")

    @model_validator(mode="after")
    def _check_time_range(self) -> "ExamCreate":
        if self.start_time >= self.end_time:
            raise ValueError("考试结束时间必须晚于开始时间")
        return self


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("message")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("问题不能为空")
        return cleaned


class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default="其他", max_length=50)
    content: str = Field(min_length=1, max_length=300_000)
    source: str = Field(default="", max_length=255)

    @field_validator("title", "category", "source")
    @classmethod
    def _strip_fields(cls, value: str) -> str:
        return value.strip()
