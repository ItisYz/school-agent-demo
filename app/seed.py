"""首次启动时写入演示数据。

数据全部为虚构，仅用于演示。时间都相对于“今天”生成，所以无论哪天演示，
都存在即将举行的考试和未截止的作业。
"""
from __future__ import annotations

from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
from app.security import hash_password
from app.utils import current_semester_name, today_local


def _at(day_offset: int, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(today_local() + timedelta(days=day_offset), time(hour, minute))


def _date(day_offset: int):
    return today_local() + timedelta(days=day_offset)


def seed_database(db: Session) -> bool:
    """写入种子数据；如果已经存在用户则跳过。返回是否执行了初始化。"""
    if int(db.scalar(select(func.count(User.id))) or 0) > 0:
        return False

    semester = current_semester_name()
    password_hash = hash_password("demo123")

    # ---------------- 教师 ----------------
    teacher_rows = [
        ("T1001", "王建国", "教授", "计算机学院", "信息楼 A-402", "wangjg@demo.edu.cn"),
        ("T1002", "李慧敏", "副教授", "计算机学院", "信息楼 A-415", "lihm@demo.edu.cn"),
        ("T1003", "张伟", "讲师", "计算机学院", "信息楼 B-307", "zhangw@demo.edu.cn"),
        ("T1004", "刘芳", "副教授", "计算机学院", "信息楼 A-421", "liuf@demo.edu.cn"),
    ]
    teachers: dict[str, Teacher] = {}
    for teacher_no, name, title, department, office, email in teacher_rows:
        user = User(
            username=teacher_no,
            password_hash=password_hash,
            role="teacher",
            display_name=name,
        )
        teacher = Teacher(
            teacher_no=teacher_no,
            name=name,
            title=title,
            department=department,
            office=office,
            email=email,
            user=user,
        )
        db.add(teacher)
        teachers[teacher_no] = teacher

    # ---------------- 学生 ----------------
    student_rows = [
        ("20230101", "林晓雨", "女", "计算机科学与技术", "计算机2301", "2023级", "13800000001", "linxy@demo.edu.cn"),
        ("20230102", "陈子昂", "男", "计算机科学与技术", "计算机2301", "2023级", "13800000002", "chenza@demo.edu.cn"),
        ("20230103", "周雨桐", "女", "计算机科学与技术", "计算机2301", "2023级", "13800000003", "zhouyt@demo.edu.cn"),
        ("20230104", "赵一鸣", "男", "计算机科学与技术", "计算机2301", "2023级", "13800000004", "zhaoym@demo.edu.cn"),
        ("20230105", "孙悦", "女", "计算机科学与技术", "计算机2301", "2023级", "13800000005", "suny@demo.edu.cn"),
        ("20230201", "吴浩然", "男", "软件工程", "软件2301", "2023级", "13800000006", "wuhr@demo.edu.cn"),
    ]
    students: dict[str, Student] = {}
    for no, name, gender, major, class_name, grade, phone, email in student_rows:
        user = User(username=no, password_hash=password_hash, role="student", display_name=name)
        student = Student(
            student_no=no,
            name=name,
            gender=gender,
            major=major,
            class_name=class_name,
            grade=grade,
            phone=phone,
            email=email,
            user=user,
        )
        db.add(student)
        students[no] = student

    db.flush()

    # ---------------- 课程与教学班 ----------------
    course_rows = [
        ("CS201", "数据结构", "T1001", 4.0, "线性表、树、图、查找与排序，配套上机实验。"),
        ("CS202", "数据库原理", "T1002", 3.0, "关系模型、SQL、事务与数据库设计。"),
        ("CS203", "操作系统", "T1003", 4.0, "进程与线程、内存管理、文件系统与并发。"),
        ("CS204", "计算机网络", "T1004", 3.0, "网络体系结构、TCP/IP、路由与网络安全基础。"),
    ]
    courses: dict[str, Course] = {}
    for code, name, teacher_no, credits, description in course_rows:
        course = Course(
            code=code,
            name=name,
            teacher_id=teachers[teacher_no].id,
            credits=credits,
            semester=semester,
            description=description,
        )
        db.add(course)
        courses[code] = course

    db.flush()

    # ---------------- 课表 ----------------
    schedule_rows = [
        ("CS201", 1, 1, 2, "教一-201", "1-16周"),
        ("CS201", 3, 3, 4, "教一-201", "1-16周"),
        ("CS201", 5, 5, 6, "实验楼-305", "2-16周"),
        ("CS202", 2, 3, 4, "教二-205", "1-16周"),
        ("CS202", 4, 1, 2, "教二-205", "1-16周"),
        ("CS203", 1, 5, 6, "教一-302", "1-16周"),
        ("CS203", 3, 1, 2, "教一-302", "1-16周"),
        ("CS204", 2, 1, 2, "教三-301", "1-16周"),
        ("CS204", 4, 3, 4, "教三-301", "1-16周"),
    ]
    for code, weekday, start_period, end_period, location, week_range in schedule_rows:
        db.add(
            Schedule(
                course_id=courses[code].id,
                weekday=weekday,
                start_period=start_period,
                end_period=end_period,
                location=location,
                week_range=week_range,
                semester=semester,
            )
        )

    # ---------------- 选课关系 ----------------
    enrollments_by_course = {
        "CS201": ["20230101", "20230102", "20230103", "20230104", "20230105", "20230201"],
        "CS202": ["20230101", "20230102", "20230103", "20230104", "20230201"],
        "CS203": ["20230101", "20230102", "20230104", "20230105"],
        "CS204": ["20230101", "20230103", "20230104", "20230105"],
    }
    for code, student_nos in enrollments_by_course.items():
        course = courses[code]
        for student_no in student_nos:
            db.add(
                Enrollment(
                    student_id=students[student_no].id,
                    course_id=course.id,
                    semester=semester,
                )
            )

    db.flush()

    # ---------------- 考试（含自动座位号） ----------------
    exam_rows = [
        ("CS201", "期中考试", "期中考试", -7, "14:30", "16:30", "教一-201"),
        ("CS201", "算法设计随堂测验", "随堂测验", 4, "16:00", "17:00", "教一-201"),
        ("CS201", "期末考试", "期末考试", 12, "09:00", "11:00", "教一-101"),
        ("CS202", "SQL 查询随堂测验", "随堂测验", 7, "10:00", "11:00", "实验楼-B204"),
        ("CS202", "期末考试", "期末考试", 15, "14:30", "16:30", "教二-205"),
        ("CS203", "期末考试", "期末考试", 19, "09:00", "11:00", "教一-102"),
        ("CS204", "期末考试", "期末考试", 22, "14:30", "16:30", "教三-301"),
    ]
    for code, title, exam_type, day_offset, start_time, end_time, location in exam_rows:
        course = courses[code]
        exam = Exam(
            course_id=course.id,
            teacher_id=course.teacher_id,
            title=title,
            exam_type=exam_type,
            exam_date=_date(day_offset),
            start_time=start_time,
            end_time=end_time,
            location=location,
        )
        db.add(exam)
        db.flush()
        for index, student_no in enumerate(sorted(enrollments_by_course[code])):
            prefix = chr(ord("A") + (index // 50) % 26)
            db.add(
                ExamSeat(
                    exam_id=exam.id,
                    student_id=students[student_no].id,
                    seat_no=f"{prefix}-{index % 50 + 1:02d}",
                )
            )

    # ---------------- 作业 ----------------
    assignment_rows = [
        ("CS201", "实验三：二叉树遍历与线索化", "完成二叉树的先序、中序、后序遍历，并实现中序线索二叉树。提交源代码与实验报告。", 3, 23, 59, 100),
        ("CS201", "实验四：图的存储与最短路径", "用邻接表实现图的存储，并完成 Dijkstra 与 Floyd 算法。", 9, 23, 59, 100),
        ("CS201", "课程设计选题报告", "以小组为单位提交课程设计选题、需求分析与分工表。", 16, 23, 59, 100),
        ("CS202", "SQL 综合查询练习", "完成教务数据库的 10 道综合查询题，并提交 SQL 脚本。", 2, 23, 59, 100),
        ("CS202", "数据库课程设计（第一阶段）", "提交 E-R 图与关系模式，说明范式化过程。", 12, 23, 59, 100),
        ("CS203", "进程调度实验报告", "实现 FCFS、SJF 与时间片轮转调度，比较平均周转时间。", 5, 23, 59, 100),
        ("CS203", "第一次书面作业：进程与线程", "完成教材第 3 章课后习题 3、5、8。", -2, 23, 59, 100),
        ("CS204", "子网划分与路由配置实验", "完成 VLSM 子网划分，并在模拟器中配置静态路由与 RIP。", 6, 23, 59, 100),
        ("CS204", "网络协议分析报告", "使用抓包工具分析一次 HTTP 请求的完整过程，撰写分析报告。", 13, 23, 59, 100),
    ]
    for code, title, description, day_offset, hour, minute, max_score in assignment_rows:
        course = courses[code]
        db.add(
            Assignment(
                course_id=course.id,
                teacher_id=course.teacher_id,
                title=title,
                description=description,
                due_date=_at(day_offset, hour, minute),
                max_score=max_score,
            )
        )

    db.commit()
    return True
