"""FastAPI web application wrapping QuizForge's decoupled pipeline.

Key security & engineering features:
- Defense-in-depth upload size limits (Content-Length check + chunked streaming read).
- Extension allowlist + magic-bytes probing via `pipeline.parse_bytes`.
- Path-traversal-safe filename sanitization.
- Per-request isolated temporary directories cleaned up immediately via BackgroundTask.
- Zero-build static HTML/CSS/JS frontend served directly from `/`.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from .. import __version__
from ..exceptions import (
    CorruptedFileError,
    DecodingError,
    EmptyContentError,
    ExportError,
    QuizForgeError,
    UnsupportedFormatError,
)
from ..exporters import CANONICAL_FORMATS, get_exporter
from ..pipeline import SUPPORTED_INPUT_SUFFIXES, export_bank, parse_bytes

DEFAULT_MAX_UPLOAD_MB = 10
CHUNK_SIZE = 64 * 1024
STATIC_DIR = Path(__file__).parent / "static"


def _get_max_upload_bytes() -> int:
    raw = os.getenv("QUIZFORGE_MAX_UPLOAD_MB", str(DEFAULT_MAX_UPLOAD_MB)).strip()
    try:
        mb = max(1, min(100, int(raw)))
    except ValueError:
        mb = DEFAULT_MAX_UPLOAD_MB
    return mb * 1024 * 1024


def sanitize_filename(raw_name: str | None) -> str:
    """Strip directory components and dangerous characters to prevent path traversal."""
    if not raw_name:
        return "upload.doc"
    # Replace Windows backslashes before taking basename so `..\..\evil.doc` is stripped on Linux too
    base = Path(raw_name.replace("\\", "/")).name
    base = base.replace("\x00", "").strip()
    if not base or base in {".", ".."}:
        return "upload.doc"
    # Preserve CJK, ASCII alphanumerics, dots, hyphens, underscores
    cleaned = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", base)
    cleaned = re.sub(r"\.{2,}", ".", cleaned).lstrip(".")
    return cleaned or "upload.doc"


def sanitize_stem(filename: str) -> str:
    stem = Path(sanitize_filename(filename)).stem
    stem = re.sub(r"[^\w\-\u4e00-\u9fff]+", "_", stem).strip("_")
    return (stem[:60] if stem else "quizforge_export")


def _parse_format_list(raw_formats: str) -> list[str]:
    items = [part.strip().lower() for part in raw_formats.split(",") if part.strip()]
    if not items:
        raise HTTPException(status_code=400, detail="请至少选择一种导出格式。")
    validated: list[str] = []
    for fmt in items:
        try:
            get_exporter(fmt)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if fmt not in validated:
            validated.append(fmt)
    return validated


async def _read_upload_safely(request: Request, file: UploadFile, max_bytes: int) -> tuple[bytes, str]:
    """Validate extension and stream-read upload bytes with a strict size cap."""
    safe_name = sanitize_filename(file.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_INPUT_SUFFIXES:
        allowed = ", ".join(sorted(SUPPORTED_INPUT_SUFFIXES))
        raise HTTPException(
            status_code=415,
            detail=f"不支持的文件扩展名：{suffix or '(无)'}。仅支持：{allowed}",
        )

    # Fast-fail Content-Length check (untrusted header, still backed by streaming check below)
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            # Multipart overhead adds small bytes beyond file size; allow 256 KB slack on header check
            if int(content_length) > max_bytes + 256 * 1024:
                max_mb = max_bytes // (1024 * 1024)
                raise HTTPException(status_code=413, detail=f"上传文件过大，最大允许 {max_mb} MB。")
        except ValueError:
            pass

    buffer = io.BytesIO()
    total = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"上传文件超过 {max_mb} MB 上限，已中止处理。")
        buffer.write(chunk)

    await file.close()
    if total == 0:
        raise HTTPException(status_code=400, detail="上传的文件为空。")
    return buffer.getvalue(), safe_name


def _map_quizforge_error(exc: QuizForgeError) -> HTTPException:
    if isinstance(exc, UnsupportedFormatError):
        return HTTPException(status_code=415, detail=str(exc))
    if isinstance(exc, (CorruptedFileError, DecodingError, EmptyContentError)):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, ExportError):
        return HTTPException(status_code=500, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _build_preview_payload(bank, safe_name: str, max_preview: int = 20) -> dict:
    preview_questions = []
    for sec, q in bank.iter_questions()[:max_preview]:
        preview_questions.append(
            {
                "section": sec.title,
                "number": q.number,
                "question_type": q.question_type,
                "stem": q.stem,
                "options": [opt.to_dict() for opt in q.options],
                "answer": q.answer,
                "explanation": q.explanation,
                "guid": q.guid,
            }
        )
    return {
        "filename": safe_name,
        "title": bank.title,
        "source_format": bank.source_format,
        "source_encoding": bank.source_encoding,
        "total_sections": len(bank.sections),
        "total_questions": bank.total_questions,
        "sections": [
            {"title": s.title, "description": s.description, "count": len(s.questions)}
            for s in bank.sections
        ],
        "preview_count": len(preview_questions),
        "preview_questions": preview_questions,
    }


def _cleanup_dir(path: str | Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def create_app() -> FastAPI:
    """Application factory for QuizForge FastAPI service."""
    app = FastAPI(
        title="QuizForge API",
        version=__version__,
        description="修复并转换教学平台导出的伪 .doc / 乱格式 HTML 题库为 PDF、DOCX、Markdown、Anki 与 JSON。",
    )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index() -> Response:
        index_file = STATIC_DIR / "index.html"
        if not index_file.exists():
            return JSONResponse({"service": "quizforge", "version": __version__, "docs": "/docs"})
        return HTMLResponse(index_file.read_text(encoding="utf-8"))

    @app.get("/health")
    async def health() -> dict:
        return {
            "status": "ok",
            "service": "quizforge",
            "version": __version__,
            "supported_formats": list(CANONICAL_FORMATS),
            "supported_inputs": sorted(SUPPORTED_INPUT_SUFFIXES),
            "max_upload_mb": _get_max_upload_bytes() // (1024 * 1024),
        }

    @app.post("/api/preview")
    async def preview_question_bank(
        request: Request,
        file: UploadFile = File(...),
    ) -> dict:
        """Parse an uploaded question bank purely in memory and return structured preview JSON."""
        data, safe_name = await _read_upload_safely(request, file, _get_max_upload_bytes())
        try:
            bank = parse_bytes(data, filename=safe_name)
        except QuizForgeError as exc:
            raise _map_quizforge_error(exc) from exc
        return _build_preview_payload(bank, safe_name)

    @app.post("/api/convert")
    async def convert_question_bank(
        request: Request,
        file: UploadFile = File(...),
        formats: str = Form("pdf,docx,md,anki,json"),
        deck_name: str = Form(""),
        pdf_backend: str = Form("auto"),
    ) -> FileResponse:
        """Convert an uploaded question bank and return a single file or ZIP archive.

        The per-request temporary directory is automatically removed after the
        response finishes streaming (or immediately if an error occurs).
        """
        fmt_list: list[str] = _parse_format_list(formats)
        backend = pdf_backend.strip().lower()
        if backend not in {"auto", "weasyprint", "reportlab"}:
            raise HTTPException(status_code=400, detail="pdf_backend 仅支持 auto、weasyprint 或 reportlab。")

        data, safe_name = await _read_upload_safely(request, file, _get_max_upload_bytes())
        stem = sanitize_stem(safe_name)

        try:
            bank = parse_bytes(data, filename=safe_name)
        except QuizForgeError as exc:
            raise _map_quizforge_error(exc) from exc

        tmp_dir = Path(tempfile.mkdtemp(prefix="quizforge_"))
        try:
            outputs = export_bank(
                bank,
                output_dir=tmp_dir,
                formats=fmt_list,
                stem=stem,
                deck_name=deck_name.strip() or None,
                backend=backend,
            )

            # Deduplicate paths if alias formats (e.g. md + markdown) were requested
            unique_paths: list[Path] = []
            seen: set[Path] = set()
            for p in outputs.values():
                if p not in seen:
                    seen.add(p)
                    unique_paths.append(p)

            if len(unique_paths) == 1:
                target = unique_paths[0]
                return FileResponse(
                    path=str(target),
                    filename=target.name,
                    media_type="application/octet-stream",
                    headers={
                        "X-QuizForge-Questions": str(bank.total_questions),
                        "X-QuizForge-Format": bank.source_format,
                    },
                    background=BackgroundTask(_cleanup_dir, tmp_dir),
                )

            zip_path = tmp_dir / f"{stem}_quizforge.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for p in unique_paths:
                    zf.write(p, arcname=p.name)

            return FileResponse(
                path=str(zip_path),
                filename=zip_path.name,
                media_type="application/zip",
                headers={
                    "X-QuizForge-Questions": str(bank.total_questions),
                    "X-QuizForge-Format": bank.source_format,
                },
                background=BackgroundTask(_cleanup_dir, tmp_dir),
            )
        except QuizForgeError as exc:
            _cleanup_dir(tmp_dir)
            raise _map_quizforge_error(exc) from exc
        except Exception as exc:
            _cleanup_dir(tmp_dir)
            raise HTTPException(status_code=500, detail=f"转换过程中发生内部错误：{exc}") from exc

    return app


app = create_app()
