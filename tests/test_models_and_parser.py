"""Tests for IR models and quiz parser."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from generate_sample import SAMPLE_HTML  # noqa: E402
from quizforge.exceptions import EmptyContentError  # noqa: E402
from quizforge.models import Option, Question, QuestionBank, Section  # noqa: E402
from quizforge.parser.quiz_parser import parse_html_to_bank, parse_text_to_bank  # noqa: E402


class TestModelsAndParser(unittest.TestCase):
    def test_parse_sample_html(self) -> None:
        bank = parse_html_to_bank(SAMPLE_HTML, source_format="ole2_fake_doc", source_encoding="utf-8")
        self.assertIn("计算机组成原理", bank.title)
        self.assertEqual(len(bank.sections), 3)
        self.assertEqual(bank.total_questions, 7)

        q1 = bank.sections[0].questions[0]
        self.assertEqual(q1.number, "1")
        self.assertEqual(q1.question_type, "单选题")
        self.assertEqual(len(q1.options), 4)
        self.assertEqual(q1.answer, "B")
        self.assertIn("存储程序", q1.explanation)

        q5 = bank.sections[1].questions[0]
        self.assertEqual(q5.question_type, "判断题")
        self.assertEqual(q5.answer, "正确")

        q7 = bank.sections[2].questions[0]
        self.assertEqual(q7.question_type, "简答题")
        self.assertIn("DMA", q7.stem)

    def test_inline_options_and_text_parsing(self) -> None:
        raw = (
            "数据结构小测\n"
            "一、单项选择题（共1题）\n"
            "1. 栈遵循的原则是？\n"
            "A. 先进先出  B. 后进先出  C. 随机访问  D. 按优先级\n"
            "答案：B\n"
            "解析：栈是 LIFO 结构。\n"
        )
        bank = parse_text_to_bank(raw)
        self.assertEqual(bank.total_questions, 1)
        q = bank.sections[0].questions[0]
        self.assertEqual(len(q.options), 4)
        self.assertEqual(q.options[1].text, "后进先出")
        self.assertEqual(q.answer, "B")

    def test_deterministic_guid(self) -> None:
        q1 = Question(number="1", question_type="单选题", stem="什么是冯·诺依曼结构？")
        q2 = Question(number="99", question_type="单选题", stem="  什么是冯·诺依曼结构  ")
        self.assertEqual(q1.guid, q2.guid)

    def test_json_roundtrip(self) -> None:
        bank = QuestionBank(
            title="往返测试题库",
            source_format="html",
            source_encoding="utf-8",
            sections=[
                Section(
                    title="一、单选题",
                    questions=[
                        Question(
                            number="1",
                            question_type="单选题",
                            stem="1+1=?",
                            options=[Option("A", "1"), Option("B", "2")],
                            answer="B",
                            explanation="基本加法",
                        )
                    ],
                )
            ],
        )
        reloaded = QuestionBank.from_json(bank.to_json())
        self.assertEqual(reloaded.title, bank.title)
        self.assertEqual(reloaded.total_questions, 1)
        self.assertEqual(reloaded.sections[0].questions[0].guid, bank.sections[0].questions[0].guid)

    def test_empty_html_raises(self) -> None:
        with self.assertRaises(EmptyContentError):
            parse_html_to_bank("<html><body><p>   </p></body></html>")


if __name__ == "__main__":
    unittest.main()
