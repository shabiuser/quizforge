"""Tests for all exporters including JSON, Markdown, DOCX, PDF, and Anki."""

from __future__ import annotations

import csv
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_sample import SAMPLE_HTML  # noqa: E402
from quizforge.exporters import get_exporter  # noqa: E402
from quizforge.parser.quiz_parser import parse_html_to_bank  # noqa: E402


class TestExporters(unittest.TestCase):
    def setUp(self) -> None:
        self.bank = parse_html_to_bank(SAMPLE_HTML, source_format="ole2_fake_doc", source_encoding="utf-8")

    def test_json_exporter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = get_exporter("json").export(self.bank, Path(tmp) / "out.json")
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 100)
            self.assertIn("冯·诺依曼", out.read_text(encoding="utf-8"))

    def test_markdown_exporter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = get_exporter("md").export(self.bank, Path(tmp) / "out.md")
            content = out.read_text(encoding="utf-8")
            self.assertIn("# 计算机组成原理精选练习题库", content)
            self.assertIn("<details>", content)
            self.assertIn("**答案：** B", content)

    def test_docx_exporter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = get_exporter("docx").export(self.bank, Path(tmp) / "out.docx")
            self.assertTrue(zipfile.is_zipfile(out))
            doc = Document(str(out))
            full_text = "\n".join(p.text for p in doc.paragraphs)
            self.assertIn("冯·诺依曼", full_text)
            self.assertIn("答案：B", full_text)

    def test_pdf_exporter_weasyprint_and_reportlab(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_auto = get_exporter("pdf").export(self.bank, Path(tmp) / "auto.pdf")
            self.assertTrue(out_auto.exists())
            self.assertTrue(out_auto.read_bytes().startswith(b"%PDF-"))
            self.assertGreater(out_auto.stat().st_size, 1024)

            out_rl = get_exporter("pdf").export(self.bank, Path(tmp) / "rl.pdf", backend="reportlab")
            self.assertTrue(out_rl.exists())
            self.assertTrue(out_rl.read_bytes().startswith(b"%PDF-"))
            self.assertGreater(out_rl.stat().st_size, 1024)

    def test_anki_apkg_exporter_deterministic_guids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = get_exporter("anki").export(
                self.bank, Path(tmp) / "deck.apkg", deck_name="计组复习"
            )
            self.assertTrue(zipfile.is_zipfile(out))
            with zipfile.ZipFile(out, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("collection.anki2", names)
                self.assertIn("media", names)
                db_file = Path(tmp) / "extracted.anki2"
                db_file.write_bytes(zf.read("collection.anki2"))

            conn = sqlite3.connect(str(db_file))
            rows = conn.execute("SELECT guid FROM notes").fetchall()
            conn.close()
            self.assertEqual(len(rows), 7)
            guids = {r[0] for r in rows}
            expected = {q.guid for _, q in self.bank.iter_questions()}
            self.assertEqual(guids, expected)

    def test_anki_csv_and_tsv_exporter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_out = get_exporter("anki-csv").export(self.bank, Path(tmp) / "deck.csv")
            with csv_out.open("r", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 8)  # 1 header + 7 questions
            self.assertEqual(rows[0][0], "GUID")

            tsv_out = get_exporter("anki-tsv").export(self.bank, Path(tmp) / "deck.tsv")
            with tsv_out.open("r", encoding="utf-8") as fh:
                trows = list(csv.reader(fh, delimiter="\t"))
            self.assertEqual(len(trows), 8)


if __name__ == "__main__":
    unittest.main()
