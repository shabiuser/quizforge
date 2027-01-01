"""Tests for QuizForge FastAPI web layer and security boundaries."""

from __future__ import annotations

import importlib
import io
import os
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from quizforge.parser.detector import OLE2_MAGIC  # noqa: E402
from quizforge.web.app import create_app, sanitize_filename, sanitize_stem  # noqa: E402


class TestWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app())
        self.sample = ROOT / "examples" / "sample_computer_org.doc"

    def test_index_serves_html(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("QuizForge", resp.text)
        self.assertIn("text/html", resp.headers.get("content-type", ""))

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "quizforge")
        self.assertIn("pdf", data["supported_formats"])
        self.assertIn(".doc", data["supported_inputs"])

    def test_preview_sample_fake_doc(self) -> None:
        with self.sample.open("rb") as fh:
            resp = self.client.post(
                "/api/preview",
                files={"file": ("sample_computer_org.doc", fh, "application/msword")},
            )
        self.assertEqual(resp.status_code, 200, msg=resp.text)
        data = resp.json()
        self.assertEqual(data["source_format"], "ole2_fake_doc")
        self.assertEqual(data["total_questions"], 7)
        self.assertEqual(data["total_sections"], 3)
        self.assertEqual(len(data["preview_questions"]), 7)
        self.assertIn("冯·诺依曼", data["preview_questions"][0]["stem"])

    def test_convert_single_format_returns_file(self) -> None:
        with self.sample.open("rb") as fh:
            resp = self.client.post(
                "/api/convert",
                files={"file": ("sample_computer_org.doc", fh, "application/msword")},
                data={"formats": "md"},
            )
        self.assertEqual(resp.status_code, 200, msg=resp.text)
        self.assertEqual(resp.headers.get("x-quizforge-questions"), "7")
        self.assertIn("冯·诺依曼", resp.content.decode("utf-8"))

    def test_convert_multiple_formats_returns_zip(self) -> None:
        with self.sample.open("rb") as fh:
            resp = self.client.post(
                "/api/convert",
                files={"file": ("sample_computer_org.doc", fh, "application/msword")},
                data={"formats": "pdf,docx,md,anki,json", "deck_name": "Web测试牌组"},
            )
        self.assertEqual(resp.status_code, 200, msg=resp.text)
        self.assertIn("application/zip", resp.headers.get("content-type", ""))
        with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
            names = set(zf.namelist())
        for expected_ext in (".pdf", ".docx", ".md", ".apkg", ".json"):
            self.assertTrue(
                any(name.endswith(expected_ext) for name in names),
                f"Missing {expected_ext} in returned zip: {names}",
            )

    def test_reject_unsupported_extension(self) -> None:
        resp = self.client.post(
            "/api/preview",
            files={"file": ("script.exe", b"MZ\x90\x00", "application/octet-stream")},
        )
        self.assertEqual(resp.status_code, 415)

    def test_reject_corrupted_ole2_file(self) -> None:
        resp = self.client.post(
            "/api/preview",
            files={"file": ("broken.doc", OLE2_MAGIC + b"\x00" * 64, "application/msword")},
        )
        self.assertEqual(resp.status_code, 422)

    def test_reject_empty_file(self) -> None:
        resp = self.client.post(
            "/api/preview",
            files={"file": ("empty.doc", b"", "application/msword")},
        )
        self.assertEqual(resp.status_code, 400)

    def test_reject_oversized_upload(self) -> None:
        with mock.patch.dict(os.environ, {"QUIZFORGE_MAX_UPLOAD_MB": "1"}):
            big_payload = b"a" * (1024 * 1024 + 1024)
            resp = self.client.post(
                "/api/preview",
                files={"file": ("huge.txt", big_payload, "text/plain")},
            )
        self.assertEqual(resp.status_code, 413)

    def test_reject_invalid_format_param(self) -> None:
        with self.sample.open("rb") as fh:
            resp = self.client.post(
                "/api/convert",
                files={"file": ("sample.doc", fh, "application/msword")},
                data={"formats": "invalid_fmt"},
            )
        self.assertEqual(resp.status_code, 400)

    def test_path_traversal_sanitization(self) -> None:
        self.assertEqual(sanitize_filename("../../etc/passwd.doc"), "passwd.doc")
        self.assertEqual(sanitize_filename(r"..\..\secret\bank.html"), "bank.html")
        self.assertEqual(sanitize_filename(".."), "upload.doc")
        self.assertEqual(sanitize_stem("../../计组题库 (1).doc"), "计组题库_1")

    def test_temp_dir_cleaned_after_convert(self) -> None:
        # Use import_module so quizforge.web.__init__.app (FastAPI instance) does not
        # shadow the submodule during mock lookup on Python 3.10.
        web_app_module = importlib.import_module("quizforge.web.app")
        with self.sample.open("rb") as fh:
            with mock.patch.object(
                web_app_module.shutil, "rmtree", wraps=web_app_module.shutil.rmtree
            ) as spy:
                resp = self.client.post(
                    "/api/convert",
                    files={"file": ("cleanup.doc", fh, "application/msword")},
                    data={"formats": "json,md"},
                )
        self.assertEqual(resp.status_code, 200)
        self.assertGreaterEqual(spy.call_count, 1)


if __name__ == "__main__":
    unittest.main()
