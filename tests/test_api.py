"""接口与 Agent 行为的验收测试（不依赖真实大模型，走本地规则引擎）。"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from app.utils import now_local, today_local


def _future_date(days: int) -> str:
    return (today_local() + timedelta(days=days)).isoformat()


def test_health_reports_local_mode_and_rag_ready(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["llm_enabled"] is False
    assert data["mode"] == "fallback"
    assert data["rag_ready"] is True
    assert (data["knowledge_chunks"] or 0) > 0


def test_unauthenticated_requests_are_rejected(client):
    assert client.get("/api/student/overview").status_code == 401
    assert client.get("/api/teacher/overview").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_student_can_only_read_own_data(client, login):
    login(client, "20230101", "student")

    overview = client.get("/api/student/overview")
    assert overview.status_code == 200
    data = overview.json()
    assert data["profile"]["student_no"] == "20230101"
    assert data["stats"]["course_count"] == 4

    timetable = client.get("/api/student/timetable").json()
    assert timetable["count"] == 9
    assert all(item["course_name"] for item in timetable["items"])

    exams = client.get("/api/student/exams").json()
    upcoming = [item for item in exams["items"] if item["is_upcoming"]]
    assert upcoming
    assert all(item["seat_no"] != "待定" for item in upcoming)

    # 学生访问教师接口必须被拒绝
    assert client.get("/api/teacher/overview").status_code == 403
    assert client.get("/api/teacher/students").status_code == 403
    assert client.get("/api/teacher/assignments").status_code == 403


def test_student_agent_cannot_read_another_student(client, login):
    login(client, "20230101", "student")
    response = client.post(
        "/api/chat",
        json={"message": "帮我查一下 20230102 的课表"},
    )
    assert response.status_code == 200
    message = response.json()["message"]
    # 本地规则引擎也会把“课表”请求映射到当前登录学生本人
    assert "20230102" not in message["content"]
    assert "你的课表" in message["content"]
    tool_names = [event["tool"] for event in message["meta"]["trace"]]
    assert "get_my_timetable" in tool_names


def test_student_chat_rag_returns_citations(client, login):
    login(client, "20230101", "student")
    response = client.post("/api/chat", json={"message": "图书馆借书能借多久？"})
    assert response.status_code == 200
    payload = response.json()
    message = payload["message"]
    assert message["role"] == "assistant"
    assert "30" in message["content"] or "三十" in message["content"]
    assert message["meta"]["mode"] == "fallback"
    assert message["meta"]["citations"], "回答应该附带知识库来源"
    assert any(event["tool"] == "search_school_knowledge" for event in message["meta"]["trace"])

    session_id = payload["session_id"]
    detail = client.get(f"/api/chat/sessions/{session_id}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2
    sessions = client.get("/api/chat/sessions").json()
    assert any(item["id"] == session_id for item in sessions["sessions"])


def test_student_schedule_chat_uses_tool(client, login):
    login(client, "20230101", "student")
    response = client.post("/api/chat", json={"message": "我明天有什么课？"})
    assert response.status_code == 200
    message = response.json()["message"]
    assert "你的课表" in message["content"]
    trace = message["meta"]["trace"]
    assert trace and trace[0]["tool"] == "get_my_timetable"
    assert trace[0]["ok"] is True


def test_teacher_access_is_limited_to_own_courses(client, login):
    login(client, "T1003", "teacher")  # 操作系统

    allowed = client.get("/api/teacher/students/20230101")
    assert allowed.status_code == 200
    assert allowed.json()["student"]["profile"]["student_no"] == "20230101"

    # 20230201 只选了数据结构、数据库原理，没有选操作系统
    denied = client.get("/api/teacher/students/20230201")
    assert denied.status_code == 403
    assert "没有选修" in denied.json()["detail"]

    missing = client.get("/api/teacher/students/20999999")
    assert missing.status_code == 404


def test_teacher_publish_assignment_and_exam_visible_to_student(client, login):
    teacher_login = login(client, "T1001", "teacher")
    assert teacher_login["user"]["role"] == "teacher"
    courses = client.get("/api/teacher/courses").json()["courses"]
    course = next(item for item in courses if item["code"] == "CS201")

    title = f"自动化测试作业-{uuid4().hex[:6]}"
    due = (now_local() + timedelta(days=4)).replace(hour=23, minute=59, second=0, microsecond=0)
    create = client.post(
        "/api/teacher/assignments",
        json={
            "course_id": course["id"],
            "title": title,
            "description": "验证发布后学生端可见",
            "due_date": due.isoformat(),
            "max_score": 100,
        },
    )
    assert create.status_code == 201, create.text
    assert create.json()["message"]
    assert create.json()["assignment"]["audience_count"] == 6

    exam_date = _future_date(25)
    exam_create = client.post(
        "/api/teacher/exams",
        json={
            "course_id": course["id"],
            "title": "自动化测试考试",
            "exam_type": "期末考试",
            "exam_date": exam_date,
            "start_time": "09:00",
            "end_time": "11:00",
            "location": "教一-101",
        },
    )
    assert exam_create.status_code == 201, exam_create.text
    exam = exam_create.json()["exam"]
    assert exam["seat_count"] == 6
    assert exam["audience_count"] == 6

    student = login(client, "20230101", "student")
    assert student["user"]["role"] == "student"
    assignments = client.get("/api/student/assignments").json()["items"]
    assert any(item["title"] == title for item in assignments)

    exams = client.get("/api/student/exams").json()["items"]
    matched = next(item for item in exams if item["title"] == "自动化测试考试" and item["exam_date"] == exam_date)
    assert matched["seat_no"] != "待定"
    assert matched["location"] == "教一-101"


def test_teacher_chat_can_publish_assignment_with_rule_fallback(client, login):
    login(client, "T1001", "teacher")
    title = f"对话发布作业-{uuid4().hex[:6]}"
    due = _future_date(6)
    response = client.post(
        "/api/chat",
        json={
            "message": (
                f"给数据结构发布作业：{title}，说明：由智能助手按规则发布，截止{due} 23:59"
            )
        },
    )
    assert response.status_code == 200, response.text
    message = response.json()["message"]
    assert "作业已发布" in message["content"]
    trace = message["meta"]["trace"]
    publish_event = next((event for event in trace if event["tool"] == "publish_assignment"), None)
    assert publish_event is not None and publish_event["ok"] is True

    client.post("/api/auth/logout")
    login(client, "20230101", "student")
    assignments = client.get("/api/student/assignments").json()["items"]
    assert any(item["title"] == title for item in assignments)


def test_teacher_chat_can_publish_exam_with_rule_fallback(client, login):
    login(client, "T1001", "teacher")
    exam_date = _future_date(28)
    response = client.post(
        "/api/chat",
        json={
            "message": (
                f"给数据结构发布考试：期末考试，日期：{exam_date}，时间：09:00-11:00，地点：教一-101"
            )
        },
    )
    assert response.status_code == 200, response.text
    message = response.json()["message"]
    assert "考试已发布" in message["content"]
    trace = message["meta"]["trace"]
    publish_event = next((event for event in trace if event["tool"] == "publish_exam"), None)
    assert publish_event is not None and publish_event["ok"] is True


def test_knowledge_create_search_and_delete(client, login):
    login(client, "T1001", "teacher")
    keyword = f"星舰实验室预约码{uuid4().hex[:5]}"
    title = f"测试资料-{uuid4().hex[:6]}"
    create = client.post(
        "/api/knowledge/documents",
        json={
            "title": title,
            "category": "校园生活",
            "content": f"## 星舰实验室\n\n{keyword}：请提前一天在智慧校园预约，每次使用两小时。",
        },
    )
    assert create.status_code == 201, create.text
    doc = create.json()["document"]
    assert doc["chunk_count"] >= 1

    # 当前教师可以检索到刚入库的资料
    search = client.get("/api/knowledge/search", params={"q": keyword, "category": "校园生活"})
    assert search.status_code == 200, search.text
    results = search.json()["results"]
    assert results and any(item["title"] == title for item in results)

    # 学生不能写入/删除知识库
    client.post("/api/auth/logout")
    login(client, "20230101", "student")
    forbidden = client.post(
        "/api/knowledge/documents",
        json={"title": "学生不可上传", "category": "其他", "content": "x"},
    )
    assert forbidden.status_code == 403
    assert client.delete(f"/api/knowledge/documents/{doc['id']}").status_code == 403

    # 教师可以删除
    client.post("/api/auth/logout")
    login(client, "T1001", "teacher")
    deleted = client.delete(f"/api/knowledge/documents/{doc['id']}")
    assert deleted.status_code == 200
    remaining = client.get("/api/knowledge/search", params={"q": keyword}).json()["results"]
    assert not any(item["title"] == title for item in remaining)


def test_invalid_publish_payload_is_rejected(client, login):
    login(client, "T1001", "teacher")
    courses = client.get("/api/teacher/courses").json()["courses"]
    response = client.post(
        "/api/teacher/exams",
        json={
            "course_id": courses[0]["id"],
            "title": "时间倒置",
            "exam_type": "期末考试",
            "exam_date": _future_date(10),
            "start_time": "11:00",
            "end_time": "09:00",
            "location": "教一-101",
        },
    )
    assert response.status_code == 422
    assert "结束时间" in response.json()["detail"]

    past_assignment = client.post(
        "/api/teacher/assignments",
        json={
            "course_id": courses[0]["id"],
            "title": "过去截止的作业",
            "description": "",
            "due_date": (now_local() - timedelta(days=1)).isoformat(),
            "max_score": 100,
        },
    )
    assert past_assignment.status_code == 422
    assert "截止时间" in past_assignment.json()["detail"]
