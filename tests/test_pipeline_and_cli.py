"""Tests for decoupled pipeline API and CLI entry point."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from click.testing import CliRunner

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from quizforge.cli import main  # noqa: E402
from quizforge.pipeline import convert_batch, convert_file, parse_bytes  # noqa: E402


class TestPipelineAndCli(unittest.TestCase):
    def setUp(self) -> None:
        self.sample = ROOT / "examples" / "sample_computer_org.doc"

    def test_parse_bytes_api(self) -> None:
        bank = parse_bytes(self.sample.read_bytes(), filename=self.sample.name)
        self.assertEqual(bank.total_questions, 7)
        self.assertEqual(bank.source_format, "ole2_fake_doc")

    def test_convert_file_all_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = convert_file(
                self.sample,
                output_dir=tmp,
                formats=("json", "md", "docx", "pdf", "anki", "anki-csv"),
                deck_name="组成原理合成牌组",
            )
            self.assertEqual(res.bank.total_questions, 7)
            for fmt in ("json", "md", "docx", "pdf", "anki", "anki-csv"):
                self.assertIn(fmt, res.outputs)
                self.assertTrue(res.outputs[fmt].exists())
                self.assertGreater(res.outputs[fmt].stat().st_size, 0)

    def test_convert_batch_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            in_dir.mkdir()
            (in_dir / "a.doc").write_bytes(self.sample.read_bytes())
            (in_dir / "b.txt").write_text(
                "测试题库\n1. 示例问题？\nA. 一\nB. 二\n答案：A\n", encoding="utf-8"
            )
            successes, failures = convert_batch(in_dir, Path(tmp) / "out", formats=("json", "md"))
            self.assertEqual(len(successes), 2)
            self.assertEqual(len(failures), 0)

    def test_cli_end_to_end(self) -> None:
        runner = CliRunner()
        with tempfile.TemporaryDirectory() as tmp:
            result = runner.invoke(
                main,
                [
                    "--input",
                    str(self.sample),
                    "--output",
                    tmp,
                    "--formats",
                    "pdf,docx,md,anki,json",
                    "--deck-name",
                    "CLI测试牌组",
                    "--verbose",
                ],
            )
            self.assertEqual(result.exit_code, 0, msg=result.output)
            self.assertIn("[OK]", result.output)
            for ext in (".pdf", ".docx", ".md", ".apkg", ".json"):
                matches = list(Path(tmp).glob(f"*{ext}"))
                self.assertEqual(len(matches), 1, f"Missing {ext} in CLI output")
                self.assertGreater(matches[0].stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
