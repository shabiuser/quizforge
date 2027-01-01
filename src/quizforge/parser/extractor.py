"""Content extraction and encoding-fallback layer."""

from __future__ import annotations

import email
import io
import re
from dataclasses import dataclass
from email import policy
from pathlib import Path

import olefile
from docx import Document

from ..exceptions import CorruptedFileError, DecodingError, EmptyContentError, UnsupportedFormatError
from .detector import DetectedFormat, FileKind, detect_bytes

ENCODING_FALLBACK_ORDER = ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16")


@dataclass(frozen=True)
class ExtractedContent:
    """Decoded text/HTML content produced by the extractor."""

    text: str
    is_html: bool
    detected: DetectedFormat
    encoding: str
    source_name: str = ""


def _sniff_html_charset(data: bytes) -> str | None:
    """Try to extract declared charset from HTML meta tags."""
    head = data[:4096].decode("latin-1", errors="ignore")
    match = re.search(r'charset\s*=\s*["\']?([a-zA-Z0-9._-]+)', head, flags=re.IGNORECASE)
    if not match:
        return None
    charset = match.group(1).strip().lower()
    aliases = {
        "gb2312": "gb18030",
        "gb_2312": "gb18030",
        "gbk": "gb18030",
        "utf8": "utf-8",
        "utf-8": "utf-8",
    }
    return aliases.get(charset, charset)


def decode_bytes(data: bytes, preferred_encoding: str | None = None) -> tuple[str, str]:
    """Decode bytes using declared charset plus automatic CJK-safe fallback.

    Returns:
        (decoded_text, used_encoding)
    """
    if not data:
        return "", "utf-8"

    candidates: list[str] = []
    if preferred_encoding:
        candidates.append(preferred_encoding)

    # Check UTF-16 BOM first so we don't mis-decode UTF-16 as Latin/GBK
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates.append("utf-16")
    elif data.startswith(b"\xef\xbb\xbf"):
        candidates.append("utf-8-sig")

    sniffed = _sniff_html_charset(data)
    if sniffed and sniffed not in candidates:
        candidates.append(sniffed)

    for enc in ENCODING_FALLBACK_ORDER:
        if enc not in candidates:
            candidates.append(enc)

    errors: list[str] = []
    for enc in candidates:
        try:
            text = data.decode(enc)
            return text, enc
        except (UnicodeDecodeError, LookupError) as exc:
            errors.append(f"{enc}: {exc}")

    raise DecodingError(
        "无法使用 UTF-8 / UTF-8-SIG / GB18030 / GBK / UTF-16 解码文件内容。"
        f" 尝试详情：{' | '.join(errors[:3])}"
    )


def _extract_ole2_fake_doc(data: bytes) -> tuple[bytes, str]:
    """Extract embedded HTML/text stream from an OLE2 fake .doc file."""
    try:
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            for stream_name in ("WordDocument", "Contents", "HTML", "index.html", "Body"):
                if ole.exists(stream_name):
                    payload = ole.openstream(stream_name).read()
                    if payload:
                        return payload, stream_name
    except (OSError, getattr(olefile, "OleFileError", OSError)) as exc:
        raise CorruptedFileError(f"无法读取 OLE2 容器内的数据流：{exc}") from exc
    raise CorruptedFileError("OLE2 文件中未找到可提取的正文数据流。")


def _extract_ole2_binary_doc_text(data: bytes) -> tuple[str, str]:
    """Best-effort text fallback for genuine legacy binary .doc files.

    Note: Full legacy binary .doc formatting requires LibreOffice/antiword.
    """
    raw, _ = _extract_ole2_fake_doc(data)
    # Try UTF-16LE runs first (Word stores Unicode text as UTF-16LE)
    text_utf16 = raw.decode("utf-16-le", errors="ignore")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]+", "\n", text_utf16)
    lines = [line.strip() for line in cleaned.splitlines() if len(line.strip()) >= 2]
    joined = "\n".join(lines)
    if re.search(r"[\u4e00-\u9fff]{4,}|[A-D][\.、．]\s*", joined):
        return joined, "utf-16-le"
    raise UnsupportedFormatError(
        "检测到标准二进制 OLE2 `.doc` 文档，当前轻量级纯 Python 模式暂不支持完整解析二进制 Word 流。"
        "建议先用 LibreOffice 或 Microsoft Word 另存为 `.docx` / `.html` 后再转换。"
    )


def _extract_mht(data: bytes) -> tuple[str, str]:
    """Extract primary HTML part from an MHTML multipart/related archive."""
    msg = email.message_from_bytes(data, policy=policy.default)
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset()
                return decode_bytes(payload, preferred_encoding=charset)
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset()
                return decode_bytes(payload, preferred_encoding=charset)
    payload = msg.get_payload(decode=True) or data
    return decode_bytes(payload, preferred_encoding=msg.get_content_charset())


def _extract_docx_text(data: bytes) -> str:
    """Extract structured plain text from a standard .docx file."""
    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise CorruptedFileError(f"无法读取 .docx 文档内容：{exc}") from exc

    lines: list[str] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def extract_bytes(
    data: bytes,
    filename: str = "",
    detected: DetectedFormat | None = None,
) -> ExtractedContent:
    """Detect (if needed) and extract decoded HTML/text from raw bytes."""
    fmt = detected or detect_bytes(data, filename=filename)

    if fmt.kind == FileKind.OLE2_FAKE_DOC:
        payload, _stream = _extract_ole2_fake_doc(data)
        if b"mime-version:" in payload[:2048].lower():
            text, encoding = _extract_mht(payload)
            is_html = "<" in text and ">" in text
        else:
            text, encoding = decode_bytes(payload)
            is_html = bool(re.search(r"<(html|body|div|table|p|h[1-6]|li)\b", text[:4096], re.I))
    elif fmt.kind == FileKind.OLE2_DOC:
        text, encoding = _extract_ole2_binary_doc_text(data)
        is_html = False
    elif fmt.kind == FileKind.DOCX:
        text = _extract_docx_text(data)
        encoding = "utf-8"
        is_html = False
    elif fmt.kind == FileKind.MHT:
        text, encoding = _extract_mht(data)
        is_html = bool(re.search(r"<(html|body|div|table|p|h[1-6]|li)\b", text[:4096], re.I))
    elif fmt.kind == FileKind.HTML:
        text, encoding = decode_bytes(data)
        is_html = True
    elif fmt.kind == FileKind.JSON:
        text, encoding = decode_bytes(data)
        is_html = False
    else:
        text, encoding = decode_bytes(data)
        is_html = False

    if not text.strip():
        raise EmptyContentError(f"提取到的文件内容为空：{filename or '<memory>'}")

    return ExtractedContent(
        text=text,
        is_html=is_html,
        detected=fmt,
        encoding=encoding,
        source_name=filename,
    )


def extract_file(path: str | Path) -> ExtractedContent:
    """Read, detect, and extract content from a file path."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"找不到输入文件：{file_path}")
    return extract_bytes(file_path.read_bytes(), filename=file_path.name)
