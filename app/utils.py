"""通用的小工具：统一时区、当前学期、日期解析等。"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.config import get_settings

WEEKDAY_NAMES = {
    1: "周一",
    2: "周二",
    3: "周三",
    4: "周四",
    5: "周五",
    6: "周六",
    7: "周日",
}

PERIOD_TIMES: dict[int, tuple[str, str]] = {
    1: ("08:00", "08:45"),
    2: ("08:55", "09:40"),
    3: ("10:00", "10:45"),
    4: ("10:55", "11:40"),
    5: ("14:00", "14:45"),
    6: ("14:55", "15:40"),
    7: ("16:00", "16:45"),
    8: ("16:55", "17:40"),
    9: ("19:00", "19:45"),
    10: ("19:55", "20:40"),
    11: ("20:50", "21:35"),
}


def now_local() -> datetime:
    """返回指定时区的本地时间（naive，便于存入 SQLite）。"""
    return datetime.now(ZoneInfo(get_settings().timezone)).replace(tzinfo=None)


def today_local() -> date:
    return now_local().date()


def current_semester_name(day: date | None = None) -> str:
    """根据日期推算学年学期名称。"""
    day = day or today_local()
    if day.month >= 8:
        return f"{day.year}-{day.year + 1}学年第一学期"
    if day.month >= 2:
        return f"{day.year - 1}-{day.year}学年第二学期"
    return f"{day.year - 1}-{day.year}学年第一学期"


def weekday_name(day: int) -> str:
    return WEEKDAY_NAMES.get(day, "")


def parse_weekday(value: str | int | None) -> int | None:
    """把 周一/星期一/1 等写法解析成 1-7。"""
    if value is None:
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 7 else None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        number = int(text)
        return number if 1 <= number <= 7 else None
    mapping = {
        "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7,
        "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 7,
    }
    cleaned = text.replace("星期", "").replace("礼拜", "").replace("周", "").lower()
    return mapping.get(cleaned)


def parse_local_datetime(value: str | datetime) -> datetime:
    """解析 ISO / 常见中文日期时间。带时区的时间会转换到系统时区后去掉 tzinfo。"""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            aware = value.astimezone(ZoneInfo(get_settings_timezone()))
            return aware.replace(tzinfo=None)
        return value

    raw = str(value or "").strip()
    if not raw:
        raise ValueError("日期时间不能为空")

    text = (
        raw.replace("年", "-").replace("月", "-").replace("日", " ")
        .replace("/", "-").replace("：", ":").replace("T", " ")
    )
    text = re.sub(r"\s+", " ", text).strip()

    # 只有日期时，默认按当天的 23:59 处理（更适合作为截止时间）
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            parsed = datetime.strptime(text, fmt)
            if fmt == "%Y-%m-%d":
                parsed = parsed.replace(hour=23, minute=59)
            return parsed
        except ValueError:
            continue

    # 最后尝试 ISO 解析（含时区）
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"无法识别日期时间：{value}") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(ZoneInfo(get_settings_timezone())).replace(tzinfo=None)
    return parsed


def parse_local_date(value: str | date) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    parsed = parse_local_datetime(value)
    return parsed.date()


def parse_clock(value: str) -> time:
    """解析 HH:MM（也接受 H:MM / HH：MM）。"""
    raw = str(value or "").strip().replace("：", ":")
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", raw)
    if not match:
        raise ValueError(f"时间格式应为 HH:MM，收到：{value}")
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"时间超出范围：{value}")
    return time(hour=hour, minute=minute)


def period_time_range(start_period: int, end_period: int) -> tuple[str, str]:
    start = PERIOD_TIMES.get(start_period, ("08:00", "08:45"))[0]
    end = PERIOD_TIMES.get(end_period, ("08:00", "08:45"))[1]
    return start, end


def get_settings_timezone() -> str:
    return get_settings().timezone


def dumps_json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()

