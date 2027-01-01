"""Decoupled core pipeline reusable by CLI, FastAPI, Flask, or scripts."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .exceptions import QuizForgeError, UnsupportedFormatError
from .exporters import get_exporter
from .models import QuestionBank
from .parser.detector import FileKind
from .parser.extractor import extract_bytes, extract_file
from .parser.quiz_parser import parse_html_to_bank, parse_text_to_bank

SUPPORTED_INPUT_SUFFIXES = {".doc", ".docx", ".html", ".htm", ".mht", ".mhtml", ".txt", ".json"}


@dataclass
class ConversionResult:
    """Result summary for converting a single question bank file."""

    source: Path
    bank: QuestionBank
    outputs: dict[str, Path] = field(default_factory=dict)


def parse_bytes(data: bytes, filename: str = "") -> QuestionBank:
    """Parse raw uploaded bytes into a QuestionBank IR.

    Designed for direct use inside FastAPI/Flask endpoints without touching disk.
    """
    extracted = extract_bytes(data, filename=filename)

    if extracted.detected.kind == FileKind.JSON:
        return QuestionBank.from_json(extracted.text)

    if extracted.is_html:
        return parse_html_to_bank(
            extracted.text,
            source_format=extracted.detected.kind.value,
            source_encoding=extracted.encoding,
            source_file=filename,
        )

    return parse_text_to_bank(
        extracted.text,
        source_format=extracted.detected.kind.value,
        source_encoding=extracted.encoding,
        source_file=filename,
    )


def parse_file(path: str | Path) -> QuestionBank:
    """Parse a question bank file from disk into a QuestionBank IR."""
    file_path = Path(path)
    extracted = extract_file(file_path)

    if extracted.detected.kind == FileKind.JSON:
        return QuestionBank.from_json(extracted.text)

    if extracted.is_html:
        return parse_html_to_bank(
            extracted.text,
            source_format=extracted.detected.kind.value,
            source_encoding=extracted.encoding,
            source_file=str(file_path.name),
        )

    return parse_text_to_bank(
        extracted.text,
        source_format=extracted.detected.kind.value,
        source_encoding=extracted.encoding,
        source_file=str(file_path.name),
    )


def export_bank(
    bank: QuestionBank,
    output_dir: str | Path,
    formats: Iterable[str],
    stem: str | None = None,
    deck_name: str | None = None,
    **options: Any,
) -> dict[str, Path]:
    """Export an already-parsed QuestionBank IR into one or more formats."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base_name = stem or (Path(bank.source_file).stem if bank.source_file else bank.title)

    outputs: dict[str, Path] = {}
    for fmt in formats:
        norm_fmt = fmt.strip().lower()
        if not norm_fmt:
            continue
        exporter = get_exporter(norm_fmt)
        out_path = out_dir / f"{base_name}{exporter.extension}"
        export_opts = dict(options)
        if deck_name:
            export_opts["deck_name"] = deck_name
        outputs[norm_fmt] = exporter.export(bank, out_path, **export_opts)
    return outputs


def convert_file(
    input_path: str | Path,
    output_dir: str | Path,
    formats: Iterable[str] = ("json", "md", "docx", "pdf", "anki"),
    deck_name: str | None = None,
    **options: Any,
) -> ConversionResult:
    """End-to-end conversion for a single input file."""
    src = Path(input_path)
    bank = parse_file(src)
    outputs = export_bank(
        bank,
        output_dir=output_dir,
        formats=formats,
        stem=src.stem,
        deck_name=deck_name,
        **options,
    )
    return ConversionResult(source=src, bank=bank, outputs=outputs)


def convert_batch(
    input_path: str | Path,
    output_dir: str | Path,
    formats: Iterable[str] = ("json", "md", "docx", "pdf", "anki"),
    deck_name: str | None = None,
    recursive: bool = False,
    **options: Any,
) -> tuple[list[ConversionResult], list[tuple[Path, Exception]]]:
    """Convert a single file or all supported files in a directory.

    Returns:
        (successes, failures) where failures is a list of (file_path, error).
    """
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"输入路径不存在：{src}")

    if src.is_file():
        return [convert_file(src, output_dir, formats=formats, deck_name=deck_name, **options)], []

    pattern = "**/*" if recursive else "*"
    candidates = sorted(
        p for p in src.glob(pattern) if p.is_file() and p.suffix.lower() in SUPPORTED_INPUT_SUFFIXES
    )
    if not candidates:
        raise UnsupportedFormatError(f"目录 {src} 中未找到受支持的题库文件。")

    successes: list[ConversionResult] = []
    failures: list[tuple[Path, Exception]] = []
    for file_path in candidates:
        try:
            target_dir = Path(output_dir) / file_path.stem if len(candidates) > 1 else Path(output_dir)
            result = convert_file(
                file_path,
                output_dir=target_dir,
                formats=formats,
                deck_name=deck_name,
                **options,
            )
            successes.append(result)
        except QuizForgeError as exc:
            failures.append((file_path, exc))
        except Exception as exc:
            failures.append((file_path, exc))

    return successes, failures
