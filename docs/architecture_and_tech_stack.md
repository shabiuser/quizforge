# QuizForge 架构设计与技术选型说明（Phase 2）

本文档记录 QuizForge 从本地 CLI 演进为可零成本部署的 Web 应用时的调研结论、竞品对比、安全设计与技术选型理由。

## 1. 类似工具调研与差异化定位

| 工具 / 项目 | 核心定位 | 优势 | 局限性（相对 QuizForge） |
| --- | --- | --- | --- |
| **Markdown2Anki** | Markdown → Anki `.apkg` | 主题丰富、支持代码高亮与 Cloze | 要求输入已经是规整 Markdown，无法处理伪 `.doc` / 乱格式 HTML |
| **qbank2anki** | 医学题库 → Anki 牌组 | 针对标准化考试优化 | 面向特定领域 Markdown 输入，不解决 OLE2/GBK 中文导出问题 |
| **openedu-qconv** | Markdown ↔ Moodle XML | 采用中间 JSON IR，扩展清晰 | 缺少 Word/PDF/Anki 多格式导出与编码自动回退 |
| **QuizForge（本项目）** | 教学平台伪 `.doc` → 多格式复习资料 | Magic Bytes 探测、OLE2 流提取、CJK 编码回退、统一 IR、CLI/Web 解耦、零外部数据库 | 暂不处理复杂公式 OCR 或扫描版 PDF |

**设计验证**：`openedu-qconv` 等成熟工具均采用**中间表示（IR）解耦输入与输出**，这验证了 QuizForge 以 `QuestionBank` Dataclass 作为核心中间层的架构决策——新增格式只需实现一个 `BaseExporter` 或解析函数。

## 2. 技术栈选型与理由

| 层级 | 选型 | 理由 |
| --- | --- | --- |
| **核心语言与打包** | Python 3.10+ / `pyproject.toml` (`src/` 布局) | 生态成熟、符合现代 PEP 621 规范，便于 `pip install -e ".[web,pdf,dev]"` |
| **Web 框架** | **FastAPI** + Uvicorn | 原生异步、OpenAPI 文档自动生成、直接复用 `pipeline.py`；相较 Django 更轻量，适合无状态转换服务 |
| **前端界面** | **原生 HTML5 / CSS3 / Vanilla JS** | **零 npm/Node 构建依赖**、首屏极快、镜像体积小；通过 Fetch API 与后端 JSON/Blob 交互足够满足拖拽上传与预览下载 |
| **文档解析与导出** | `olefile` + `BeautifulSoup4` + `lxml` + `python-docx` + `WeasyPrint`（`ReportLab` 回退） | 全链路纯 Python/开源库，不依赖 Microsoft Word 或 LibreOffice 重型进程 |
| **Anki 导出** | 确定性 GUID + `genanki` 优先 / 内置 `sqlite3` + `zipfile`（`ZIP_DEFLATED`） | 调研发现 `genanki` 使用旧版 v11 schema 且默认不压缩 zip；QuizForge 内置 `ZIP_DEFLATED` 压缩并固定 Model/Deck ID 与基于题干 SHA-256 的 GUID，防止重复导入产生重复卡片（后续可平滑接入 `genanki2` v18 schema） |
| **部署与 CI** | Docker (`python:3.11-slim` + `fonts-noto-cjk`) + GitHub Actions | 可复现的中文字体与 Pango/Cairo 依赖，提交即跑自动化测试 |

## 3. FastAPI 文件上传安全与临时文件清理策略

基于 FastAPI / Starlette 官方文档与社区安全实践（纵深防御）：

1. **禁止 `file: bytes` 全量读入内存**：使用 `UploadFile`（Starlette 内部基于 `SpooledTemporaryFile`，超过 1 MB 自动溢写磁盘），降低并发 OOM 风险。
2. **双层大小限制（HTTP 413）**：
   - 第一层：若请求携带 `Content-Length` 且超过 `MAX_UPLOAD_BYTES`（默认 **10 MB**），直接快速拒绝。
   - 第二层：**分块流式读取**（64 KB/chunk）并累计实际字节数，防止 chunked transfer 伪造或绕过 `Content-Length`。
3. **严格扩展名白名单与 Magic Bytes 校验（HTTP 415）**：仅允许 `.doc`、`.docx`、`.html`、`.htm`、`.mht`、`.mhtml`、`.txt`、`.json`，并交由 `detector.py` 进行真实文件头探测。
4. **防路径穿越（Path Traversal）**：对上传文件名使用 `Path(raw).name` 剥离目录部分，再通过正则清理特殊字符与 `..`；所有导出产物仅写入服务端生成的独立随机临时目录（`tempfile.mkdtemp(prefix="quizforge_")`）。
5. **请求级临时目录自动清理**：
   - 预览接口（`/api/preview`）：纯内存解析，零落盘。
   - 转换下载接口（`/api/convert`）：使用 `starlette.background.BackgroundTask(shutil.rmtree, tmp_dir, ignore_errors=True)` 在响应发送完成后立即清理临时目录；若中途抛出异常则在 `except` 分支同步清理。

## 4. Docker 化与中文字体注意事项

- WeasyPrint 依赖系统级 Pango / Cairo / HarfBuzz / GDK-PixBuf 以及**至少一个本地字体**，否则在精简镜像中可能报错或中文显示为方块。
- 因此 `Dockerfile` 基于 `python:3.11-slim`，显式安装 `libpango-1.0-0`、`libpangoft2-1.0-0`、`libharfbuzz0b`、`libgdk-pixbuf-2.0-0`、`libcairo2` 与 `fonts-noto-cjk`，确保开箱即用渲染高质量中文 PDF。

## 5. 公网部署方案对比（2026 现状）

| 平台 | 免费/低成本方案 | 特点 | 推荐度 |
| --- | --- | --- | --- |
| **Render** | **750 free instance hours/月**（15 分钟无流量休眠，冷启动约 1 分钟）；常驻付费 `$7/mo` | 直接从 GitHub + Dockerfile 部署，自带托管 TLS，无数据库场景**零成本可用** | ⭐⭐⭐⭐⭐（首选 Demo） |
| **Railway** | 一次性 `$5`（30 天试用），之后 Free 计划每月 `$1` 额度；Hobby `$5/mo` | Docker 体验优秀、部署速度快、按秒计费 | ⭐⭐⭐⭐ |
| **Fly.io** | **新组织已无免费额度**（仅短期试用）；最小 256 MB 约 `$2.19/mo` | `fly launch` 体验好，适合极低价常驻学生项目 | ⭐⭐⭐ |
| **Google Cloud Run** | 按请求计费、空闲缩容到 0 | 适合突发流量的无状态转换 API，但需配置 GCP 账号 | ⭐⭐⭐⭐ |

对于大二学生的个人作品集与简历展示，**优先推荐 Render 免费 Docker Web Service**（零成本 + 公开 HTTPS 链接），需要常驻无冷启动时再升级或切换至 Railway / Fly.io。
