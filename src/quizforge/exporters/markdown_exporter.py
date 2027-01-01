"""GitHub / Obsidian friendly Markdown exporter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..models import QuestionBank
from .base import BaseExporter


class MarkdownExporter(BaseExporter):
    """Export QuestionBank as clean, readable Markdown."""

    format_name = "md"
    extension = ".md"

    def render(self, bank: QuestionBank, collapsible_answers: bool = True) -> str:
        lines: list[str] = [
            f"# {bank.title}",
            "",
            f"> 共 **{bank.total_questions}** 题 · 源文件格式：`{bank.source_format}` · 识别编码：`{bank.source_encoding}`",
            "",
        ]

        for section in bank.sections:
            header = f"## {section.title}"
            if section.description:
                header += f"（{section.description}）"
            lines.append(header)
            lines.append("")

            for q in section.questions:
                badge = f"`{q.question_type}`" if q.question_type else ""
                lines.append(f"### {q.number}. {q.stem}")
                if badge:
                    lines.append("")
                    lines.append(badge)
                lines.append("")

                if q.options:
                    for opt in q.options:
                        lines.append(f"- **{opt.label}.** {opt.text}")
                    lines.append("")

                if q.answer or q.explanation:
                    if collapsible_answers:
                        lines.append("<details>")
                        lines.append("<summary>查看答案与解析</summary>")
                        lines.append("")
                        if q.answer:
                            lines.append(f"**答案：** {q.answer}")
                        if q.explanation:
                            lines.append("")
                            lines.append(f"**解析：** {q.explanation}")
                        lines.append("")
                        lines.append("</details>")
                    else:
                        if q.answer:
                            lines.append(f"**答案：** {q.answer}")
                        if q.explanation:
                            lines.append(f"**解析：** {q.explanation}")
                    lines.append("")

        return "\n".join(lines).rstrip() + "\n"

    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        collapsible = bool(options.get("collapsible_answers", True))
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.render(bank, collapsible_answers=collapsible), encoding="utf-8")
        return out
