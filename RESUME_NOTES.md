# QuizForge 简历亮点与面试追问笔记（大二实习版）

## 1. 中文简历写法（推荐放在「项目经历」栏）

**QuizForge — 伪 `.doc` 题库修复与多格式转换平台** | *独立开发* | *Python, FastAPI, Docker, GitHub Actions*
- **问题与架构**：针对高校教学平台导出“伪 `.doc`（OLE2 容器内嵌 HTML/GBK）”难以解析复用的痛点，采用 `src/` 布局与**统一中间表示（IR）**设计，将核心转换管线（`pipeline.py`）与 Click CLI、FastAPI Web 层完全解耦，支持插件化扩展导出格式。
- **核心技术**：实现基于 **Magic Bytes** 的真实格式探测与 OLE2 `WordDocument` 流提取，支持多编码自动回退；完成 PDF（WeasyPrint + ReportLab 回退）、DOCX、Markdown、JSON 与 **Anki `.apkg`**（内置纯 Python `sqlite3` + `ZIP_DEFLATED` 回退，基于标准化题干 SHA-256 生成确定性 GUID 防重复导入）导出。
- **Web 安全与工程化**：基于 FastAPI + 原生零构建前端实现拖拽上传与实时预览下载；落地**纵深防御上传校验**（`Content-Length` 快速拦截 + 64 KB 分块流式限长防 OOM、扩展名白名单、防路径穿越净化与 `BackgroundTask` 请求级临时目录清理）；编写 **45 项单元与接口测试**，接入 Docker（内置 Noto CJK 字体、非 root 用户）与 GitHub Actions CI（Python 3.10–3.12 矩阵）。

> 提示：上方的测试数量请以你实际推送到 GitHub 并通过 CI 时的真实数字为准（当前版本为 45 项）。

## 2. 英文简历写法（English Resume Bullets）

**QuizForge — Question-Bank Repair & Multi-Format Conversion Platform** | *Python, FastAPI, Docker, GitHub Actions*
- Designed a decoupled ETL-style pipeline with a unified `QuestionBank` IR shared by both a Click CLI and a FastAPI web service, repairing malformed teaching-platform exports (HTML/GBK embedded inside OLE2 `.doc` containers) via magic-bytes sniffing and automatic CJK encoding fallback.
- Built pluggable exporters for PDF (WeasyPrint with ReportLab fallback), DOCX, Markdown, JSON, and Anki `.apkg` packages (pure-Python `sqlite3` + deflated zip fallback), using deterministic SHA-256 note GUIDs to prevent duplicate flashcards on re-import.
- Hardened file uploads with streaming chunked size caps (HTTP 413), extension allowlists (HTTP 415), path-traversal filename sanitization, XSS-safe preview rendering, and per-request temporary directory cleanup via Starlette `BackgroundTask`.
- Containerized with a non-root `python:3.11-slim` Dockerfile bundling Pango/Cairo and Noto CJK fonts for Render/Railway deployment, backed by a 45-test automated suite and GitHub Actions CI across Python 3.10–3.12.

## 3. 高频面试追问要点（提前准备）

1. **为什么不用 `file: bytes` 直接接收上传文件？**
   - `file: bytes` 会把整个上传体一次性读入内存，高并发或恶意大文件易触发 OOM。改用 Starlette `UploadFile`（基于 `SpooledTemporaryFile`，超过 1 MB 自动溢写磁盘），再配合分块流式读取与硬上限校验（HTTP 413），即使客户端伪造 `Content-Length` 或使用 chunked encoding 也能即时拦截。
2. **为什么要设计中间表示（IR）而不是直接 HTML 转 PDF/Anki？**
   - 直接做 $M \times N$ 两两转换维护成本高。引入 `QuestionBank` / `Section` / `Question` IR 后复杂度降为 $M + N$，新增解析源（如 Moodle XML、OCR）或导出目标只需新增单个模块，且天然支持 JSON 持久化与前端预览。
3. **Anki 重复导入为什么会产生重复卡片？你怎么解决的？**
   - 若每次导出随机生成 `model_id`、`deck_id` 或 `note guid`，Anki 会将其视为全新笔记。QuizForge 对 Model/Deck ID 做确定性派生，并基于标准化题干（去空白与标点）计算 SHA-256 哈希作为 GUID，保证同一题重复导出后可幂等更新而不重复建卡。
4. **临时文件如何确保不泄漏磁盘空间？**
   - 预览接口 `/api/preview` 全程在内存解析，零落盘；导出接口 `/api/convert` 为每次请求创建独立 `tempfile.mkdtemp(prefix="quizforge_")`，正常响应时通过 `BackgroundTask` 在流发送完毕后立即 `shutil.rmtree`，异常分支中同步清理。
5. **如果以后并发量上升，如何继续演进？**
   - WeasyPrint 渲染 PDF 属于 CPU 密集型同步操作：可将转换任务下沉到 Redis + Celery/RQ 异步 Worker，上传接口直接返回 `task_id` 由前端轮询，或改用对象存储（S3/R2 预签名 URL）直传，避免占用 ASGI Worker 线程。
