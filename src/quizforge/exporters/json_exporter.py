"""Structured JSON exporter for QuestionBank IR."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..models import QuestionBank
from .base import BaseExporter


class JsonExporter(BaseExporter):
    """Export QuestionBank as UTF-8 formatted JSON."""

    format_name = "json"
    extension = ".json"

    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        indent = int(options.get("indent", 2))
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(bank.to_json(indent=indent), encoding="utf-8")
        return out
