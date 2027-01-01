"""Exporter registry for pluggable output formats."""

from __future__ import annotations

from .anki_exporter import AnkiApkgExporter, AnkiDelimitedExporter
from .base import BaseExporter
from .docx_exporter import DocxExporter
from .json_exporter import JsonExporter
from .markdown_exporter import MarkdownExporter
from .pdf_exporter import PdfExporter

EXPORTERS: dict[str, BaseExporter] = {
    "json": JsonExporter(),
    "md": MarkdownExporter(),
    "markdown": MarkdownExporter(),
    "docx": DocxExporter(),
    "pdf": PdfExporter(),
    "anki": AnkiApkgExporter(),
    "apkg": AnkiApkgExporter(),
    "anki-csv": AnkiDelimitedExporter(delimiter=",", format_name="anki-csv", extension=".csv"),
    "anki-tsv": AnkiDelimitedExporter(delimiter="\t", format_name="anki-tsv", extension=".tsv"),
}

CANONICAL_FORMATS = ("json", "md", "docx", "pdf", "anki", "anki-csv", "anki-tsv")


def get_exporter(format_name: str) -> BaseExporter:
    key = format_name.strip().lower()
    if key not in EXPORTERS:
        supported = ", ".join(CANONICAL_FORMATS)
        raise ValueError(f"不支持的导出格式：{format_name!r}。可选格式：{supported}")
    return EXPORTERS[key]


__all__ = [
    "AnkiApkgExporter",
    "AnkiDelimitedExporter",
    "BaseExporter",
    "CANONICAL_FORMATS",
    "DocxExporter",
    "EXPORTERS",
    "JsonExporter",
    "MarkdownExporter",
    "PdfExporter",
    "get_exporter",
]
