# quizforge：学习通严父

[![CI](https://github.com/shabiuser/quizforge/actions/workflows/ci.yml/badge.svg)](https://github.com/shabiuser/quizforge/actions/workflows/ci.yml)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?logo=render&logoColor=white)](https://quizforge-4azo.onrender.com)

**学习通严父——专治教学平台伪 `.doc` / 乱码 HTML 题库的修复与多格式转换工具（PDF / DOCX / Markdown / Anki / JSON，支持 CLI 与 FastAPI Web 部署）。**

> **在线演示（Render Free）**：<https://quizforge-4azo.onrender.com> · [API 文档 (`/docs`)](https://quizforge-4azo.onrender.com/docs) · [健康检查 (`/health`)](https://quizforge-4azo.onrender.com/health)
> （免费实例空闲 15 分钟后会自动休眠，首次访问冷启动约 1 分钟。）

现已完成 **Phase 2（Web 版与工程化）**：在保留全部 CLI 功能的前提下，新增解耦的 **FastAPI 后端**、零构建原生 HTML/CSS/JS 前端、Docker 镜像与 GitHub Actions CI，已部署至公网。

## 为什么需要 QuizForge？

不少高校教学平台与在线考试系统导出的 `.doc` 题库存在典型“踩坑”问题：

- **伪 `.doc` 容器**：后缀是 `.doc` 且具备合法 OLE2/CDFV2 文件头，但内部 `WordDocument` 数据流实际存放的是乱格式 HTML/UTF-8/GBK 源码，导致普通脚本直接报损坏。
- **编码混乱**：混合使用 `UTF-8`、`UTF-8-SIG`、`GB18030`、`GBK`、`GB2312`，中文易乱码。
- **排版与复用困难**：HTML 标签冗余、题干与选项黏连，难以打印复习、导入 Obsidian/GitHub 或制作 Anki 记忆卡片。

## 架构设计

```mermaid
flowchart LR
    A["CLI (Click)"] --> P["pipeline.py<br/>核心解耦管线"]
    W["Web 前端 (原生 HTML/CSS/JS)"] --> API["FastAPI (web/app.py)<br/>流式限长 + 临时目录自动清理"]
    API --> P
    P --> B["detector.py<br/>Magic Bytes 探测"]
    B --> C["extractor.py<br/>OLE2 流提取 + 编码回退"]
    C --> D["quiz_parser.py<br/>大题分区 / 题干 / 选项 / 答案解析"]
    D --> E["models.py<br/>QuestionBank IR (Dataclass + JSON)"]
    E --> F["exporters/ (PDF / DOCX / MD / Anki / JSON)"]
```

详见 [架构设计与技术选型说明 (`docs/architecture_and_tech_stack.md`)](./docs/architecture_and_tech_stack.md)。

## 快速开始

### 1. 安装

```bash
git clone https://github.com/shabiuser/quizforge.git
cd quizforge
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 核心 + Web + PDF + 测试
pip install -e ".[pdf,web,dev]" httpx
```

### 2. CLI 使用

```bash
quizforge \
  --input examples/sample_computer_org.doc \
  --output output \
  --formats pdf,docx,md,anki,json \
  --deck-name "计算机组成原理" \
  --verbose
```

| 参数 | 简写 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `--input` | `-i` | 必填 | 输入题库文件或批量目录路径 |
| `--output` | `-o` | `output` | 导出文件输出目录 |
| `--formats` | `-f` | `json,md,docx,pdf,anki` | 逗号分隔格式（另支持 `anki-csv`、`anki-tsv`） |
| `--deck-name` | - | 题库标题 | 自定义 Anki 牌组名称 |
| `--recursive` | - | `false` | 批量处理目录时递归扫描子目录 |
| `--pdf-backend` | - | `auto` | PDF 引擎：`auto` / `weasyprint` / `reportlab` |
| `--verbose` | `-v` | `false` | 输出详细日志 |

### 3. Web 服务本地启动

```bash
uvicorn quizforge.web.app:app --reload --port 8000
```

打开浏览器访问：
- Web 界面：<http://127.0.0.1:8000>
- 自动生成的 OpenAPI 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

主要接口：
- `GET /health`：返回服务状态、版本号、支持格式与最大上传限制。
- `POST /api/preview`：纯内存解析上传文件，返回真实格式、编码、大题统计与题干预览 JSON。
- `POST /api/convert`：按勾选格式转换，单格式直接返回文件流，多格式自动打包 ZIP 返回，并在响应完成后通过 `BackgroundTask` 自动清理临时目录。

## Docker 本地部署

```bash
docker compose up --build
```

镜像基于 `python:3.11-slim`，已内置 WeasyPrint 所需的 Pango/Cairo/HarfBuzz 系统库与 `fonts-noto-cjk` 中文字体，并以非 root 用户 `appuser` 运行。

## 零成本公网部署（Render / Railway）

### 方案 A：Render（推荐，零成本演示）
1. 将本项目推送到 GitHub。
2. 登录 [Render](https://render.com/)，点击 **New → Web Service**，连接你的 GitHub 仓库。
3. **Environment** 选择 **Docker**（Render 会自动识别根目录 `Dockerfile`）。
4. **Instance Type** 选择 **Free**（750 free instance hours/月，15 分钟无流量自动休眠，冷启动约 1 分钟）。
5. （可选）添加环境变量 `QUIZFORGE_MAX_UPLOAD_MB=10`。
6. 点击 **Create Web Service**，几分钟后即可获得公开 HTTPS 链接。

### 方案 B：Railway
1. 登录 [Railway](https://railway.app/)，点击 **New Project → Deploy from GitHub repo**。
2. Railway 会自动检测 `Dockerfile` 并构建部署。
3. 在 **Settings → Networking** 点击 **Generate Domain** 获取公网域名。
4. 费用说明：一次性 `$5`（30 天试用），之后 Free 计划每月提供 `$1` 额度，常驻推荐 Hobby（`$5/mo`）。

## 运行测试

```bash
# 推荐（安装 dev 依赖后）
pytest -v

# 或零额外依赖运行
python3 -m unittest discover -s tests -v
```

GitHub Actions 工作流（`.github/workflows/ci.yml`）会在每次 push / PR 时自动在 Python 3.10、3.11、3.12 上安装 CJK 字体依赖并运行全套测试。

## 技术亮点

- **Magic Bytes + OLE2 伪 `.doc` 修复**：不轻信文件后缀，深入解析复合文档 `WordDocument` 流并支持 `UTF-8-SIG` / `UTF-8` / `GB18030` / `GBK` / `UTF-16` 自动回退。
- **统一中间表示（IR）与插件化导出**：`QuestionBank` Dataclass 解耦解析与输出，CLI 与 FastAPI 共享同一 `pipeline.py`。
- **防御式 Web 上传设计**：双层上传大小限制（`Content-Length` 快速拦截 + 64 KB 分块流式校验防伪造）、扩展名白名单、防路径穿越文件名净化、请求级隔离临时目录与 `BackgroundTask` 自动清理。
- **确定性 Anki 去重**：基于标准化题干 SHA-256 哈希生成固定 GUID，内置 `ZIP_DEFLATED` 纯 Python `.apkg` 导出回退，避免重复导入产生重复卡片。
- **零重型构建工具前端**：原生 HTML/CSS/JS 实现拖拽上传、XSS 转义预览与一键下载，保持容器镜像精简。

## License

[MIT](./LICENSE)
