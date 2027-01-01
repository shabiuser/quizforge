"""Abstract base class for QuizForge exporters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..models import QuestionBank


class BaseExporter(ABC):
    """Pluggable exporter interface."""

    format_name: str = ""
    extension: str = ""

    @abstractmethod
    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        """Write the QuestionBank IR to output_path and return the final Path."""
