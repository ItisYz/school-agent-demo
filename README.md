# 知校 · 校园资料管理 Agent Demo

一个可以直接运行的校园资料管理智能体演示系统：

- **学生**：登录后按本人学号查看课表、考试安排（含座位号）、待交作业；还可以用自然语言问“我明天有什么课？”“图书馆借书能借多久？”。
- **教师**：查看授课课程与选课学生，按课程发布作业、发布考试（自动为选课学生分配座位）；通过自然语言或表单发布。
- **智能助手**：基于 **LangChain 1.x + 工具调用 + 中间件 + Chroma RAG**，能查个人数据、查学生数据、读校园资料，并在回答中给出资料来源。
- **没有大模型 API Key 也能演示**：系统会自动启用“本地规则引擎”，同样会调用工具、读写 SQLite、检索 Chroma。配置 `OPENAI_API_KEY` 后自动切换到大模型 Agent。

> 项目为教学 / 演示用途，所有学生、教师、课程、考试与校规文本均为虚构。截图与交互以实际运行页面为准。推荐 Python 3.11 / 3.12。

---

## 1. 快速开始

### 1.1 安装依赖

```bash
cd school-agent-demo

# Windows
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 1.2 配置环境变量

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

`.env` 中最重要的两个配置：

```dotenv
# 不填则使用本地规则引擎，仪表盘、工具、数据库、RAG 全部可用
OPENAI_API_KEY=

# 可选：OpenAI 兼容接口
OPENAI_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
```

### 1.3 启动

```bash
python run.py
# 或者
uvicorn app.main:app --reload --port 8000
```

打开 <http://127.0.0.1:8000>。

首次启动会自动：

1. 创建 `data/school_agent.db` 并写入演示数据（以当前日期为基准生成考试、作业时间）；
2. 读取 `data/knowledge/*.md`，切分文本、计算向量并写入 `data/chroma/`。

接口文档：<http://127.0.0.1:8000/api/docs>。

---

## 2. 演示账号

所有账号密码均为 `demo123`。

| 身份 | 姓名 | 学号 / 工号 | 说明 |
| --- | --- | --- | --- |
| 学生 | 林晓雨 | `20230101` | 选修 4 门课，数据最完整，推荐首选 |
| 学生 | 陈子昂 | `20230102` | 选修 3 门课 |
| 学生 | 周雨桐 | `20230103` | 计算机 2301 |
| 学生 | 赵一鸣 | `20230104` | 计算机 2301 |
| 学生 | 孙悦 | `20230105` | 计算机 2301 |
| 学生 | 吴浩然 | `20230201` | 软件 2301，仅选数据结构、数据库原理 |
| 教师 | 王建国 | `T1001` | 教授《数据结构》，6 人选课 |
| 教师 | 李慧敏 | `T1002` | 教授《数据库原理》 |
| 教师 | 张伟 | `T1003` | 教授《操作系统》，可用于验证“只能查自己课程学生” |
| 教师 | 刘芳 | `T1004` | 教授《计算机网络》 |

登录页提供一键填充演示账号的按钮。

### 推荐体验路径

1. 用 `20230101 / demo123` 以学生身份登录：查看学习概览、课表、考试座位、作业。
2. 进入「AI 学习助手」，点击建议问题：
   - “我明天有什么课？”
   - “最近有哪些考试？”
   - “图书馆借书能借多久？”（观察工具轨迹与知识库引用）
3. 退出，用 `T1001 / demo123` 以教师身份登录：
   - 在「发布作业」「发布考试」表单中提交；
   - 在「学生查询」中查 `20230101`；
   - 在「AI 教学助手」中发送：
     - `查一下 20230101 的课表和考试`
     - `给数据结构发布作业：第三章课后习题，说明：完成教材第三章习题，截止YYYY-MM-DD 23:59`
     - `给数据结构发布考试：期末考试，日期：YYYY-MM-DD，时间：09:00-11:00，地点：教一-101`
   - 在「知识库管理」中粘贴或上传资料，然后检索验证。
4. 再用学生账号登录，确认刚发布的作业 / 考试已经出现在学生端。

> 上面的 `YYYY-MM-DD` 请替换为未来日期。没有配置大模型时，这两句发布指令也能被本地规则引擎解析；配置大模型后，可以用更自然的表达让 Agent 自己收集参数并调用工具。

---

## 3. 技术栈

| 层次 | 技术 |
| --- | --- |
| Web 框架 | FastAPI、Jinja2、原生 HTML / CSS / JavaScript |
| 智能体 | **LangChain 1.x**：`create_agent`、`@tool`、`AgentMiddleware` 中间件、工具调用 |
| 大模型 | `langchain-openai`（兼容 DeepSeek、OpenAI、通义千问等 OpenAI 协议服务） |
| RAG | `langchain-chroma`、ChromaDB、`MarkdownHeaderTextSplitter` + `RecursiveCharacterTextSplitter` |
| Embedding | 默认离线字符 n-gram 哈希向量；可切换 `OpenAIEmbeddings` |
| 数据库 | SQLAlchemy 2.0 + SQLite（业务数据、聊天历史、知识库元数据、审计日志） |
| 认证 | JWT（HttpOnly Cookie）+ bcrypt 密码哈希 + RBAC |
| 文件解析 | Markdown、TXT、PDF（pypdf）、DOCX（python-docx） |
| 测试 | pytest + FastAPI TestClient |

> Windows 没有系统级 IANA 时区数据库，`requirements.txt` 里的 `tzdata` 用于保证 `ZoneInfo("Asia/Shanghai")` 可用。

前端没有使用任何 CDN 资源（Swagger UI 除外），不需要 Node.js 构建；界面中的图表、图标、动画全部由本地 CSS / JS / SVG 实现。

---

## 4. 系统架构

```mermaid
flowchart LR
    B[浏览器<br/>学生 / 教师工作台] -->|JWT Cookie| API[FastAPI 路由层]
    API --> AUTH[认证与角色校验]
    API --> ACAD[教务领域服务]
    API --> KB[知识库服务]
    API --> CHAT[聊天服务]

    CHAT --> AGENT[AgentService]
    AGENT -->|配置了 API Key| LC[LangChain Agent]
    AGENT -->|无 Key / 调用失败| RULE[本地规则引擎]

    subgraph LCBox[LangChain]
        LC --> LLM[ChatOpenAI<br/>DeepSeek / OpenAI]
        LC --> MW[Middleware<br/>权限闸门 · 工具审计 · 异常兜底]
        LC --> TOOLS[Tools]
    end

    subgraph RULEBox[规则兜底]
        RULE --> TOOLS
    end

    TOOLS --> ACAD
    TOOLS --> KB
    ACAD --> DB[(SQLite)]
    KB --> CHROMA[(Chroma 向量库)]
    KB --> DB
    MW -.记录工具轨迹.-> CHAT
```

### 一次对话的处理流程

1. 浏览器向 `POST /api/chat` 发送消息；
2. 聊天服务校验会话归属，保存用户消息，取出最近的历史消息；
3. `AgentService` 根据角色构建**绑定当前身份的工具集**：
   - 学生只拿到 `get_my_*` 四个个人工具 + 知识库检索，工具没有“学号”参数；
   - 教师拿到课程、名单、学生查询、发布作业、发布考试、知识库检索；
4. 配置了大模型时：`create_agent` 驱动模型调用工具；`ToolAccessMiddleware` 做角色白名单校验，`ToolAuditMiddleware` 收集工具轨迹与引用，`ToolErrorMiddleware` 把异常转成可读的 `ToolMessage`；
5. 未配置大模型或调用失败时：`FallbackRouter` 用确定性规则识别意图，**仍然调用同一套服务与 RAG**；
6. 助手回复、工具轨迹、引用、模式、耗时一起写入 `chat_messages`，前端展示消息气泡、可展开的工具轨迹和引用来源。

如果大模型已经成功调用了“发布作业 / 发布考试”但随后响应失败，系统**不会**再让规则引擎重复发布，而是提示用户去工作台核对。

---

## 5. 目录结构

```text
school-agent-demo/
├─ app/
│  ├─ main.py                 # FastAPI 入口、生命周期、HTTP 中间件、页面路由
│  ├─ config.py               # pydantic-settings 配置
│  ├─ database.py             # SQLAlchemy 引擎 / Session
│  ├─ models.py               # User/Student/Teacher/Course/... 数据模型
│  ├─ schemas.py              # 请求体校验模型
│  ├─ security.py             # bcrypt + JWT
│  ├─ dependencies.py         # 当前用户、角色依赖
│  ├─ errors.py               # 业务异常
│  ├─ utils.py                # 时区、学期、日期解析、节次时间
│  ├─ seed.py                 # 演示数据
│  ├─ api/
│  │  ├─ auth.py              # 登录 / 退出 / me
│  │  ├─ student.py           # 学生端接口
│  │  ├─ teacher.py           # 教师端接口
│  │  ├─ knowledge.py         # 检索、上传、删除
│  │  ├─ chat.py              # 会话与消息
│  │  └─ system.py            # 健康检查
│  ├─ services/
│  │  ├─ academic.py          # 教务领域服务（权限边界所在）
│  │  ├─ knowledge.py         # 文档入库、检索、文件解析
│  │  ├─ chat.py              # 会话持久化与 Agent 调用
│  │  └─ audit.py             # 审计日志
│  ├─ rag/
│  │  ├─ embeddings.py        # 本地哈希向量 / OpenAI Embeddings 工厂
│  │  └─ knowledge_base.py    # Chroma 封装与切分
│  ├─ agent/
│  │  ├─ context.py           # Agent 运行上下文
│  │  ├─ prompt.py            # 系统提示词
│  │  ├─ tools.py             # LangChain 工具
│  │  ├─ middleware.py        # Agent 中间件（角色闸门 / 审计 / 异常）
│  │  ├─ service.py           # 大模型 Agent 运行入口
│  │  ├─ router.py            # 本地规则兜底引擎
│  │  └─ types.py             # AgentResult
│  ├─ templates/
│  │  ├─ login.html
│  │  └─ dashboard.html
│  └─ static/
│     ├─ css/styles.css
│     ├─ js/login.js
│     ├─ js/dashboard.js
│     └─ favicon.svg
├─ data/
│  ├─ knowledge/              # 6 份内置校园资料（Markdown）
│  ├─ chroma/                 # 运行时生成
│  ├─ uploads/                # 运行时可写目录
│  └─ school_agent.db         # 运行时生成
├─ tests/
│  ├─ conftest.py
│  └─ test_api.py
├─ requirements.txt
├─ requirements-dev.txt
├─ .env.example
├─ Dockerfile
├─ run.py
└─ README.md
```

---

## 6. Agent 工具与中间件

### 6.1 学生工具

| 工具 | 作用 |
| --- | --- |
| `get_my_timetable(day?, course_name?)` | 查询**本人**整周 / 指定星期 / 指定课程的课表 |
| `get_my_exams(course_name?, include_past?)` | 查询**本人**考试、考场、座位号 |
| `get_my_assignments(course_name?, include_closed?)` | 查询**本人**作业及截止时间 |
| `get_my_profile()` | 查询**本人**学籍信息 |
| `search_school_knowledge(query, category?, top_k?)` | RAG 检索校园知识库并返回引用 |

学生侧工具**不接受 `student_no` 参数**，学号来自服务端会话，因此从工具签名上就不存在“改参数查别人”的入口。

### 6.2 教师工具

| 工具 | 作用 |
| --- | --- |
| `list_my_courses()` | 查询本人授课课程 |
| `list_my_students()` | 查询选修本人课程的全部学生（去重） |
| `get_my_course_students(course)` | 查询指定课程的学生名单 |
| `get_student_academic_info(student_no, sections?)` | 查询**选修了本人课程**的学生的信息、课表、考试、作业 |
| `publish_assignment(course, title, due_date, description?, max_score?)` | 发布作业，需校验课程归属 |
| `publish_exam(course, title, exam_date, start_time, end_time, location, exam_type?)` | 发布考试并自动分配座位 |
| `search_school_knowledge(...)` | 同上 |

### 6.3 中间件

**Agent 中间件**（`app/agent/middleware.py`，继承 LangChain `AgentMiddleware`）：

| 中间件 | 钩子 | 作用 |
| --- | --- | --- |
| `ToolAccessMiddleware` | `wrap_tool_call` | 角色工具白名单。即使模型试图调用不属于当前角色的工具，也会收到拒绝消息 |
| `ToolAuditMiddleware` | `wrap_tool_call` | 记录工具名、参数摘要、耗时、结果摘要；从知识库工具结果中提取引用 |
| `ToolErrorMiddleware` | `wrap_tool_call` | 将工具内部异常转换为 `ToolMessage`，让模型向用户解释而不是直接 500 |

**HTTP 中间件**（`app/main.py`）：

- 请求 ID（`X-Request-ID`）、处理耗时（`X-Process-Time`）与访问日志；
- 安全响应头：`X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`Content-Security-Policy`；
- `GZipMiddleware` 压缩响应；
- 可按 `CORS_ORIGINS` 开启 CORSMiddleware。

### 6.4 权限与数据隔离

1. **认证**：登录成功后签发 JWT，写入 HttpOnly + SameSite=Lax Cookie；也支持 `Authorization: Bearer`。
2. **接口层**：学生接口全部使用 `get_current_student`，教师接口使用 `get_current_teacher`；`student_id` 永远从登录态获取。
3. **服务层**：教师查询学生、查询名单、发布作业/考试都会再次校验课程归属；越权返回 403。
4. **Agent 层**：工具按角色构建，中间件再加一道白名单闸门；系统提示词明确禁止越权。
5. **会话层**：聊天会话只能被创建它的用户读取和删除，访问别人的会话返回 404。
6. **审计**：登录、发布作业/考试、知识库增删都会写入 `audit_logs`。

测试覆盖了：
- 学生不能访问教师接口；
- 学生问“查 20230102 的课表”最终只会查询本人；
- `T1003`（操作系统）查询只选了数据库/数据结构的学生会被 403 拒绝。

---

## 7. RAG 设计

### 7.1 文档入库

- 内置资料：`data/knowledge/*.md`，使用简单的 `--- title / category ---` 头信息；
- 支持教师粘贴文本，或上传 `.md` / `.txt` / `.pdf` / `.docx`（默认最大 8 MB）；
- 文档记录写入 `knowledge_documents`，正文按 Markdown 标题（`#`、`##`、`###`）粗切，再用递归字符切分器切成约 650 字、重叠 80 字的片段；
- 片段带 `doc_id`、`title`、`category`、`source`、`chunk_index` 元数据，连同向量 ID 列表一起保存，删除资料时同步删除 Chroma 中的向量；
- Chroma 使用 cosine 距离，`collection_configuration={"hnsw": {"space": "cosine"}}`；
- 如果 `data/chroma/` 被清空但数据库仍有资料，启动时会自动从 `knowledge_documents.content` 重建索引。

### 7.2 Embedding 选择

默认 `EMBEDDING_PROVIDER=local`，使用 `LocalHashingEmbeddings`：

- 中文 2-gram / 3-gram + 英文数字词哈希到 384 维并 L2 归一化；
- 完全离线、无需下载模型、速度快；
- **只擅长字面相近的检索**，语义理解有限，适合作为演示兜底。

需要更好的检索质量时，在 `.env` 中切换：

```dotenv
EMBEDDING_PROVIDER=openai
EMBEDDING_API_KEY=sk-...
EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_MODEL=text-embedding-3-small
```

> 更换 embedding 供应商或维度后，请删除 `data/chroma/` 再启动，系统会从数据库重新建立向量。也可以把 `build_embeddings` 替换为 BGE、通义千问等 LangChain Embeddings 实现。

### 7.3 检索与引用

- 相似度检索取 `top_k * 2` 个候选，按余弦相似度过滤 `< RAG_MIN_SCORE`（默认 0.08）的噪声，去重后返回 `top_k` 个片段；
- 工具返回 `results` 和 `citations`；
- Agent 被要求在回答知识库问题时只依据检索内容并标出来源；前端在消息下方展示“引用资料”标签；
- 没有检索结果时会明确说明没找到，不会编造。

### 7.4 内置知识资料

| 文件 | 分类 | 内容 |
| --- | --- | --- |
| `01-学籍与考试管理规定.md` | 学籍考试 | 证件、入场规则、缓考、补考、成绩复核、作弊处理、学籍异动 |
| `02-选课与重修办法.md` | 选课重修 | 选课轮次、学分要求、重修、免修、绩点、常见问题 |
| `03-图书馆与自习室指南.md` | 图书资源 | 开放时间、借阅与续借、逾期、自习室预约、电子资源 |
| `04-奖助学金与请假流程.md` | 奖助勤贷 | 国家奖学金/励志奖学金/助学金、贷款、勤工助学、请假审批 |
| `05-校园生活与安全指南.md` | 校园生活 | 宿舍、校园卡、网络、食堂、校医院、心理中心、安全 |
| `06-教务系统与证明办理.md` | 教务教学 | 教务系统、成绩单、在读证明、教室借用、调停课、办公时间 |

这些文本为虚构演示资料，不要当作真实学校规定使用。

---

## 8. 本地规则引擎说明

未配置 `OPENAI_API_KEY`，或大模型调用失败时，`FallbackRouter` 会按关键词识别意图并调用真实服务：

- 学生：课表、考试、作业、个人信息、知识库；
- 教师：授课课程、学生名单、学生查询、发布作业、发布考试、知识库；
- 发布类指令在缺少信息时会返回示例格式，不会部分写入。

支持的发布格式示例：

```text
给数据结构发布作业：第三章课后习题，说明：完成教材第三章习题，截止2027-01-02 23:59，满分100
给数据结构发布考试：期末考试，日期：2027-01-10，时间：09:00-11:00，地点：教一-101
```

- “标题”后的内容也可以显式写成 `标题：...`；
- 老师只有一门课时可以省略课程名；
- 截止时间只写日期时默认按当天 23:59 处理；
- 发布前仍会执行全部业务校验（课程归属、未来时间、满分范围等）。

如果想体验更自然的 Agent 规划、参数补全和多轮对话，请配置大模型 API Key。DeepSeek、OpenAI、通义千问兼容模式等均可，示例见 `.env.example`。

> 注意：本地规则引擎是确定性兜底，不等同于大模型。没有 Key 时，复杂、多轮的对话能力会明显弱于大模型模式；这也是项目保留的唯一“必要配置”。

---

## 9. 配置项

完整配置见 `.env.example`，关键项如下：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `SECRET_KEY` | 开发占位值 | JWT 签名密钥，生产必须替换 |
| `DATABASE_URL` | `sqlite:///data/school_agent.db` | SQLAlchemy 连接串 |
| `OPENAI_API_KEY` | 空 | 留空启用本地规则引擎 |
| `OPENAI_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `deepseek-chat` | 模型名 |
| `EMBEDDING_PROVIDER` | `local` | `local` 或 `openai` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI embedding 模型 |
| `RAG_TOP_K` | 4 | 检索返回片段数 |
| `RAG_MIN_SCORE` | 0.08 | 余弦相似度下限 |
| `MAX_UPLOAD_MB` | 8 | 上传大小上限 |
| `CHAT_HISTORY_LIMIT` | 12 | 发送给大模型的历史消息条数 |
| `COOKIE_SECURE` | false | HTTPS 部署时设为 true |
| `TIMEZONE` | `Asia/Shanghai` | 业务时间与展示时区 |
| `CORS_ORIGINS` | 空 | 前后端分离部署时的允许来源，逗号分隔 |

---

## 10. 主要接口

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | 公开 | 登录并写入 Cookie |
| POST | `/api/auth/logout` | 可选登录 | 退出 |
| GET | `/api/auth/me` | 登录 | 当前用户与档案 |
| GET | `/api/student/overview` | 学生 | 概览 |
| GET | `/api/student/timetable` | 学生 | 本人课表 |
| GET | `/api/student/exams` | 学生 | 本人考试 |
| GET | `/api/student/assignments` | 学生 | 本人作业 |
| GET | `/api/teacher/overview` | 教师 | 教学工作台 |
| GET | `/api/teacher/courses` | 教师 | 授课课程 |
| GET | `/api/teacher/students` | 教师 | 选课学生 |
| GET | `/api/teacher/students/{student_no}` | 教师 | 学生教务信息（校验选课关系） |
| POST | `/api/teacher/assignments` | 教师 | 发布作业 |
| POST | `/api/teacher/exams` | 教师 | 发布考试并分配座位 |
| GET | `/api/knowledge/search` | 登录 | RAG 检索 |
| GET | `/api/knowledge/documents` | 登录 | 资料列表 |
| POST | `/api/knowledge/documents` | 教师 | 粘贴文本入库 |
| POST | `/api/knowledge/documents/upload` | 教师 | 文件上传入库 |
| DELETE | `/api/knowledge/documents/{id}` | 教师 | 删除资料与向量 |
| GET | `/api/chat/sessions` | 登录 | 对话列表 |
| GET/POST/DELETE | `/api/chat`、`/api/chat/sessions/{id}` | 登录 | 发送消息 / 查看或删除对话 |
| GET | `/api/health` | 公开 | 服务状态、是否配置大模型、RAG 状态 |

在线接口文档：`/api/docs`。

---

## 11. 测试

```bash
pip install -r requirements-dev.txt
pytest -q
```

测试使用独立的临时 SQLite / Chroma 目录，不会污染 `data/`；会关闭大模型调用，验证本地规则引擎路径。

覆盖内容：

- 健康检查、登录保护；
- 学生只能读取本人数据；
- 学生 Agent 无法查询其他学号；
- RAG 回答携带引用与工具轨迹；
- 教师越权查询学生被拒绝；
- 教师通过 API 发布作业/考试后学生端可见；
- 教师通过对话（规则兜底）发布作业/考试；
- 知识库新增、检索、删除，以及学生写入被拒绝；
- 非法考试时间、过去截止时间被拒绝。

---

## 12. 设计取舍与已知限制

这是一个 Demo，不是生产级教务系统：

- **认证**：演示账号共用密码 `demo123`，没有接入学校统一身份认证、验证码、刷新令牌、登录限流；JWT 放在 HttpOnly Cookie，演示环境 `COOKIE_SECURE=false`。生产环境应替换默认 `SECRET_KEY`、启用 HTTPS、接入 SSO，并补充 CSRF 防护与限流。
- **数据**：SQLite 适合单机演示，生产建议 PostgreSQL；考试座位按学号顺序从 `A-01` 递增，未实现跨考场、按班级打乱等复杂编排。
- **作业**：实现了发布与查看截止时间，但没有提交作业、批改、成绩管理。
- **成绩**：当前数据模型不含成绩表；知识库中与“成绩”有关的内容是规则说明，不是个人成绩。
- **文件**：PDF/DOCX 仅提取文本，扫描件不提供 OCR；上传文件不提供下载与版本管理。
- **Embedding**：默认的本地哈希向量不能真正理解语义；用作演示时，查询最好包含资料中的关键词。
- **Agent**：同步调用、非流式返回；工具中间件目前为同步实现（使用 `invoke`），如需异步调用需补充 `awrap_tool_call`。
- **时间**：业务时间使用服务端 `TIMEZONE`（默认 Asia/Shanghai）的无时区本地时间写入 SQLite，浏览器按本地时区回显；跨时区场景需要改成 UTC 存储。
- **隐私**：演示数据均为虚构；知识库上传功能不要放入真实学生个人隐私信息。
- **安全**：Swagger UI 需要访问 `cdn.jsdelivr.net`，因此 CSP 对脚本和样式允许了该 CDN 与内联资源；生产环境可以关闭 `/api/docs` 并收紧 CSP。

---

## 13. Docker（可选）

```bash
docker build -t school-agent-demo .
docker run --rm -p 8000:8000 --env-file .env school-agent-demo
```

打开 <http://127.0.0.1:8000>。默认不挂载卷时，SQLite 与 Chroma 数据保存在容器内，容器删除后重置。

---

如果这个 Demo 对你有帮助，建议先从 `20230101 / demo123` 的学生视角和 `T1001 / demo123` 的教师视角各走一遍，再配置 DeepSeek 或 OpenAI 兼容接口体验完整的大模型 Agent。
