"""Magic-bytes format detector for question bank files."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import olefile

from ..exceptions import CorruptedFileError, UnsupportedFormatError

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"
ZIP_EMPTY_MAGIC = b"PK\x05\x06"
PDF_MAGIC = b"%PDF-"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"

HTML_MARKERS = (
    b"<html",
    b"<!doctype html",
    b"<head",
    b"<body",
    b"<meta ",
    b"<table",
    b"<div",
    b"<p ",
    b"<p>",
    b"xmlns:w=",
    b"urn:schemas-microsoft-com:office:word",
)

MHT_MARKERS = (
    b"mime-version:",
    b"multipart/related",
    b"content-location:",
)


class FileKind(str, Enum):
    """Canonical detected file kinds."""

    OLE2_FAKE_DOC = "ole2_fake_doc"
    OLE2_DOC = "ole2_doc"
    DOCX = "docx"
    HTML = "html"
    MHT = "mht"
    JSON = "json"
    TEXT = "text"


@dataclass(frozen=True)
class DetectedFormat:
    """Result of sniffing a file or byte payload."""

    kind: FileKind
    description: str
    mime_hint: str
    extension_hint: str
    is_fake_doc: bool = False
    details: str = ""


def _looks_like_html(sample: bytes) -> bool:
    lowered = sample.lower()
    if lowered.startswith(b"\xef\xbb\xbf"):
        lowered = lowered[3:]
    # Strip UTF-16 BOM/nulls heuristic
    if lowered.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            text = sample.decode("utf-16", errors="ignore").lower()
            return any(m.decode("ascii") in text for m in HTML_MARKERS)
        except Exception:
            return False
    hits = sum(1 for marker in HTML_MARKERS if marker in lowered)
    return hits >= 1


def _looks_like_mht(sample: bytes) -> bool:
    lowered = sample.lower()
    if lowered.startswith(b"\xef\xbb\xbf"):
        lowered = lowered[3:]
    hits = sum(1 for marker in MHT_MARKERS if marker in lowered)
    return hits >= 2 or (b"mime-version:" in lowered and b"multipart/related" in lowered)


def _looks_like_binary_garbage(data: bytes) -> bool:
    """Heuristic check for unsupported binary payloads."""
    if not data:
        return False
    sample = data[:4096]
    # UTF-16 text can have NULs at regular positions; allow if BOM present.
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    null_ratio = sample.count(0) / len(sample)
    if null_ratio > 0.15:
        return True
    return False


def _inspect_ole2(data: bytes, extension: str) -> DetectedFormat:
    try:
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            streams = ["/".join(entry) for entry in ole.listdir(streams=True, storages=False)]
            if ole.exists("WordDocument"):
                raw_word = ole.openstream("WordDocument").read()
                if _looks_like_html(raw_word[:8192]):
                    return DetectedFormat(
                        kind=FileKind.OLE2_FAKE_DOC,
                        description="OLE2/CDFV2 container with HTML embedded in WordDocument stream (fake .doc)",
                        mime_hint="application/msword",
                        extension_hint=extension or ".doc",
                        is_fake_doc=True,
                        details=f"streams={streams}",
                    )
                if _looks_like_mht(raw_word[:8192]):
                    return DetectedFormat(
                        kind=FileKind.MHT,
                        description="OLE2 container with MHT content embedded in WordDocument stream",
                        mime_hint="message/rfc822",
                        extension_hint=extension or ".mht",
                        is_fake_doc=True,
                        details=f"streams={streams}",
                    )
                # Check if raw_word is mostly plain readable text
                if raw_word and not _looks_like_binary_garbage(raw_word[:2048]):
                    return DetectedFormat(
                        kind=FileKind.OLE2_FAKE_DOC,
                        description="OLE2/CDFV2 container with text source in WordDocument stream (fake .doc)",
                        mime_hint="application/msword",
                        extension_hint=extension or ".doc",
                        is_fake_doc=True,
                        details=f"streams={streams}",
                    )
            # Check alternative streams that teaching platforms sometimes use
            for candidate in ("Contents", "HTML", "index.html", "Body"):
                if ole.exists(candidate):
                    raw_alt = ole.openstream(candidate).read()
                    if _looks_like_html(raw_alt[:8192]):
                        return DetectedFormat(
                            kind=FileKind.OLE2_FAKE_DOC,
                            description=f"OLE2/CDFV2 container with HTML in {candidate} stream (fake .doc)",
                            mime_hint="application/msword",
                            extension_hint=extension or ".doc",
                            is_fake_doc=True,
                            details=f"stream={candidate}; all={streams}",
                        )
            return DetectedFormat(
                kind=FileKind.OLE2_DOC,
                description="Standard binary OLE2 Microsoft Word (.doc) document",
                mime_hint="application/msword",
                extension_hint=extension or ".doc",
                is_fake_doc=False,
                details=f"streams={streams}",
            )
    except (OSError, getattr(olefile, "OleFileError", OSError)) as exc:
        raise CorruptedFileError(
            f"文件具有 OLE2 文件头，但容器结构已损坏，无法读取：{exc}"
        ) from exc


def _inspect_zip(data: bytes, extension: str) -> DetectedFormat:
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            names = set(zf.namelist())
    except zipfile.BadZipFile as exc:
        raise CorruptedFileError(
            f"文件具有 ZIP/DOCX 文件头，但压缩包已损坏：{exc}"
        ) from exc

    if "word/document.xml" in names:
        return DetectedFormat(
            kind=FileKind.DOCX,
            description="Standard Office Open XML Word (.docx) document",
            mime_hint="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            extension_hint=extension or ".docx",
        )
    raise UnsupportedFormatError(
        "检测到 ZIP 压缩包，但内部缺少 word/document.xml，不是受支持的 .docx 题库文件。"
    )


def detect_bytes(data: bytes, filename: str = "") -> DetectedFormat:
    """Detect real format from raw bytes using magic-bytes inspection."""
    if not data or not data.strip():
        raise CorruptedFileError("文件内容为空，无法探测格式。")

    ext = Path(filename).suffix.lower() if filename else ""
    head = data[:8192]

    if data.startswith(OLE2_MAGIC):
        return _inspect_ole2(data, ext)

    if data.startswith((ZIP_MAGIC, ZIP_EMPTY_MAGIC)):
        return _inspect_zip(data, ext)

    if data.startswith((PDF_MAGIC, PNG_MAGIC, JPEG_MAGIC)):
        raise UnsupportedFormatError(
            f"暂不支持直接解析此二进制格式（{ext or 'binary'}）。请提供伪 .doc、.docx、.html、.mht 或纯文本题库。"
        )

    if _looks_like_mht(head):
        return DetectedFormat(
            kind=FileKind.MHT,
            description="MHTML (multipart/related) web archive",
            mime_hint="message/rfc822",
            extension_hint=ext or ".mht",
            is_fake_doc=(ext == ".doc"),
        )

    if _looks_like_html(head):
        return DetectedFormat(
            kind=FileKind.HTML,
            description="HTML document" + (" disguised with .doc extension" if ext == ".doc" else ""),
            mime_hint="text/html",
            extension_hint=ext or ".html",
            is_fake_doc=(ext == ".doc"),
        )

    if _looks_like_binary_garbage(data):
        raise UnsupportedFormatError(
            "检测到无法识别的二进制内容，文件可能已损坏或不是受支持的题库格式。"
        )

    stripped = head.lstrip()
    if stripped.startswith(b"\xef\xbb\xbf"):
        stripped = stripped[3:].lstrip()
    if stripped.startswith(b"{") and (b'"sections"' in data[:16384] or b'"questions"' in data[:16384]):
        return DetectedFormat(
            kind=FileKind.JSON,
            description="QuizForge JSON Intermediate Representation",
            mime_hint="application/json",
            extension_hint=ext or ".json",
        )

    return DetectedFormat(
        kind=FileKind.TEXT,
        description="Plain text question bank",
        mime_hint="text/plain",
        extension_hint=ext or ".txt",
        is_fake_doc=(ext == ".doc"),
    )


def detect_file(path: str | Path) -> DetectedFormat:
    """Detect real format of a file on disk."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"找不到输入文件：{file_path}")
    if not file_path.is_file():
        raise UnsupportedFormatError(f"输入路径不是文件：{file_path}")
    return detect_bytes(file_path.read_bytes(), filename=file_path.name)
