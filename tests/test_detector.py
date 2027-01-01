"""Tests for magic-bytes format detector."""

from __future__ import annotations

import io
import sys
import unittest
import zipfile
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_sample import SAMPLE_HTML, build_fake_ole2_doc  # noqa: E402
from quizforge.exceptions import CorruptedFileError, UnsupportedFormatError  # noqa: E402
from quizforge.parser.detector import OLE2_MAGIC, FileKind, detect_bytes, detect_file  # noqa: E402


class TestDetector(unittest.TestCase):
    def test_detect_ole2_fake_doc_html(self) -> None:
        raw = build_fake_ole2_doc(SAMPLE_HTML.encode("utf-8"))
        fmt = detect_bytes(raw, filename="bank.doc")
        self.assertEqual(fmt.kind, FileKind.OLE2_FAKE_DOC)
        self.assertTrue(fmt.is_fake_doc)

    def test_detect_ole2_fake_doc_sample_file(self) -> None:
        sample = ROOT / "examples" / "sample_computer_org.doc"
        fmt = detect_file(sample)
        self.assertEqual(fmt.kind, FileKind.OLE2_FAKE_DOC)
        self.assertTrue(fmt.is_fake_doc)

    def test_detect_html_disguised_as_doc(self) -> None:
        raw = "<html><body><p>1. 测试题目</p></body></html>".encode("utf-8")
        fmt = detect_bytes(raw, filename="export.doc")
        self.assertEqual(fmt.kind, FileKind.HTML)
        self.assertTrue(fmt.is_fake_doc)

    def test_detect_docx(self) -> None:
        buf = io.BytesIO()
        doc = Document()
        doc.add_paragraph("1. 测试题目")
        doc.save(buf)
        fmt = detect_bytes(buf.getvalue(), filename="quiz.docx")
        self.assertEqual(fmt.kind, FileKind.DOCX)

    def test_detect_mht(self) -> None:
        mht = (
            "MIME-Version: 1.0\r\n"
            "Content-Type: multipart/related; boundary=\"BOUND\"\r\n\r\n"
            "--BOUND\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
            "<html><body><p>1. Q</p></body></html>\r\n--BOUND--\r\n"
        ).encode("utf-8")
        fmt = detect_bytes(mht, filename="export.mht")
        self.assertEqual(fmt.kind, FileKind.MHT)

    def test_detect_json_ir(self) -> None:
        raw = b'{"title": "demo", "sections": []}'
        fmt = detect_bytes(raw, filename="bank.json")
        self.assertEqual(fmt.kind, FileKind.JSON)

    def test_detect_plain_text(self) -> None:
        raw = "计算机基础\n1. 测试题\nA. 1\nB. 2\n答案：A".encode("utf-8")
        fmt = detect_bytes(raw, filename="notes.txt")
        self.assertEqual(fmt.kind, FileKind.TEXT)

    def test_empty_bytes_raises_corrupted(self) -> None:
        with self.assertRaises(CorruptedFileError):
            detect_bytes(b"", filename="empty.doc")

    def test_corrupted_ole2_raises_corrupted(self) -> None:
        with self.assertRaises(CorruptedFileError):
            detect_bytes(OLE2_MAGIC + b"\x00" * 64, filename="broken.doc")

    def test_corrupted_zip_raises_corrupted(self) -> None:
        with self.assertRaises(CorruptedFileError):
            detect_bytes(b"PK\x03\x04not_a_real_zip", filename="broken.docx")

    def test_zip_without_word_xml_unsupported(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("hello.txt", "world")
        with self.assertRaises(UnsupportedFormatError):
            detect_bytes(buf.getvalue(), filename="archive.zip")

    def test_pdf_binary_unsupported(self) -> None:
        with self.assertRaises(UnsupportedFormatError):
            detect_bytes(b"%PDF-1.7\n%binary", filename="scan.pdf")


if __name__ == "__main__":
    unittest.main()
