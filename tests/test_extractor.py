"""Tests for extractor and encoding fallback."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_sample import SAMPLE_HTML, build_fake_ole2_doc  # noqa: E402
from quizforge.parser.detector import FileKind  # noqa: E402
from quizforge.parser.extractor import decode_bytes, extract_bytes  # noqa: E402


class TestExtractor(unittest.TestCase):
    def test_decode_utf8_sig(self) -> None:
        text, enc = decode_bytes("计算机组成原理".encode("utf-8-sig"))
        self.assertEqual(text, "计算机组成原理")
        self.assertEqual(enc, "utf-8-sig")

    def test_decode_gbk_fallback(self) -> None:
        text, enc = decode_bytes("一、单项选择题\n1. 测试题干".encode("gbk"))
        self.assertIn("单项选择题", text)
        self.assertIn(enc, ("gb18030", "gbk"))

    def test_decode_gb18030_fallback(self) -> None:
        text, enc = decode_bytes("<html><meta charset='gb2312'><body>中文测试</body></html>".encode("gb18030"))
        self.assertIn("中文测试", text)
        self.assertEqual(enc, "gb18030")

    def test_extract_ole2_fake_doc_gbk(self) -> None:
        raw = build_fake_ole2_doc(SAMPLE_HTML.encode("gbk"))
        extracted = extract_bytes(raw, filename="gbk_fake.doc")
        self.assertEqual(extracted.detected.kind, FileKind.OLE2_FAKE_DOC)
        self.assertTrue(extracted.is_html)
        self.assertIn("冯·诺依曼", extracted.text)

    def test_extract_docx(self) -> None:
        buf = io.BytesIO()
        doc = Document()
        doc.add_paragraph("测试题库")
        doc.add_paragraph("1. 什么是 CPU？")
        doc.save(buf)
        extracted = extract_bytes(buf.getvalue(), filename="demo.docx")
        self.assertEqual(extracted.detected.kind, FileKind.DOCX)
        self.assertFalse(extracted.is_html)
        self.assertIn("什么是 CPU？", extracted.text)

    def test_extract_mht(self) -> None:
        mht = (
            "MIME-Version: 1.0\r\n"
            "Content-Type: multipart/related; boundary=\"B\"\r\n\r\n"
            "--B\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
            "<html><body><h1>MHT题库</h1><p>1. 题干</p></body></html>\r\n--B--\r\n"
        ).encode("utf-8")
        extracted = extract_bytes(mht, filename="demo.mht")
        self.assertEqual(extracted.detected.kind, FileKind.MHT)
        self.assertTrue(extracted.is_html)
        self.assertIn("MHT题库", extracted.text)


if __name__ == "__main__":
    unittest.main()
