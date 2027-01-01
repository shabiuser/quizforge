"""Command-line interface for QuizForge (thin wrapper over pipeline.py)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click

from .exceptions import QuizForgeError
from .exporters import CANONICAL_FORMATS
from .pipeline import convert_batch

LOG = logging.getLogger("quizforge")


def _parse_formats(raw: str) -> list[str]:
    items = [part.strip().lower() for part in raw.split(",") if part.strip()]
    if not items:
        raise click.BadParameter("请至少指定一种导出格式。")
    return items


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "-i",
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="输入题库文件或目录（支持伪 .doc、.docx、.html、.mht、.txt、.json）。",
)
@click.option(
    "-o",
    "--output",
    "output_dir",
    default=Path("output"),
    show_default=True,
    type=click.Path(path_type=Path),
    help="导出文件输出目录。",
)
@click.option(
    "-f",
    "--formats",
    default="json,md,docx,pdf,anki",
    show_default=True,
    help=f"逗号分隔的导出格式列表。可选：{', '.join(CANONICAL_FORMATS)}",
)
@click.option(
    "--deck-name",
    default=None,
    help="自定义 Anki 牌组名称（默认使用题库标题）。",
)
@click.option(
    "--recursive",
    is_flag=True,
    default=False,
    help="批量处理目录时递归扫描子目录。",
)
@click.option(
    "--pdf-backend",
    type=click.Choice(["auto", "weasyprint", "reportlab"], case_sensitive=False),
    default="auto",
    show_default=True,
    help="PDF 渲染引擎选择（auto 优先 WeasyPrint，失败时回退 ReportLab）。",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    default=False,
    help="输出详细日志信息。",
)
def main(
    input_path: Path,
    output_dir: Path,
    formats: str,
    deck_name: str | None,
    recursive: bool,
    pdf_backend: str,
    verbose: bool,
) -> None:
    """QuizForge：修复教学平台导出的伪 .doc / 乱格式 HTML 题库，并导出多格式复习资料。"""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    try:
        fmt_list = _parse_formats(formats)
        successes, failures = convert_batch(
            input_path=input_path,
            output_dir=output_dir,
            formats=fmt_list,
            deck_name=deck_name,
            recursive=recursive,
            backend=pdf_backend,
        )
    except (QuizForgeError, ValueError, FileNotFoundError) as exc:
        click.secho(f"错误：{exc}", fg="red", err=True)
        sys.exit(1)

    for res in successes:
        click.secho(
            f"[OK] {res.source.name} ({res.bank.source_format}, {res.bank.source_encoding}) "
            f"-> {res.bank.total_questions} 题",
            fg="green",
        )
        for fmt, out_path in res.outputs.items():
            size = out_path.stat().st_size if out_path.exists() else 0
            click.echo(f"     - {fmt:<9} {out_path} ({size:,} bytes)")

    for path, err in failures:
        click.secho(f"[FAIL] {path.name}: {err}", fg="red", err=True)

    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
