"""Unified Intermediate Representation (IR) dataclasses for QuizForge."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def normalize_for_hash(text: str) -> str:
    """Normalize text for deterministic question hashing and deduplication."""
    cleaned = re.sub(r"\s+", " ", text or "").strip().lower()
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", "", cleaned)
    return cleaned


@dataclass
class Option:
    """A single multiple-choice option."""

    label: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Option":
        return cls(label=str(data.get("label", "")).strip(), text=str(data.get("text", "")).strip())


@dataclass
class Question:
    """A single question item in the intermediate representation."""

    number: str
    question_type: str
    stem: str
    options: list[Option] = field(default_factory=list)
    answer: str = ""
    explanation: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def guid(self) -> str:
        """Deterministic 16-char hash GUID based on normalized stem and options."""
        basis = normalize_for_hash(self.stem)
        if not basis:
            basis = normalize_for_hash(f"{self.number}:{self.answer}")
        digest = hashlib.sha256(basis.encode("utf-8")).hexdigest()
        return digest[:16]

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "question_type": self.question_type,
            "stem": self.stem,
            "options": [opt.to_dict() for opt in self.options],
            "answer": self.answer,
            "explanation": self.explanation,
            "metadata": dict(self.metadata),
            "guid": self.guid,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Question":
        raw_options = data.get("options") or []
        options = [
            Option.from_dict(opt) if isinstance(opt, dict) else Option(label="", text=str(opt))
            for opt in raw_options
        ]
        return cls(
            number=str(data.get("number", "")).strip(),
            question_type=str(data.get("question_type", "未知题型")).strip() or "未知题型",
            stem=str(data.get("stem", "")).strip(),
            options=options,
            answer=str(data.get("answer", "")).strip(),
            explanation=str(data.get("explanation", "")).strip(),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class Section:
    """A logical section grouping questions (e.g., 单选题, 判断题)."""

    title: str
    description: str = ""
    questions: list[Question] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "questions": [q.to_dict() for q in self.questions],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Section":
        return cls(
            title=str(data.get("title", "题目")).strip() or "题目",
            description=str(data.get("description", "")).strip(),
            questions=[Question.from_dict(q) for q in (data.get("questions") or [])],
        )


@dataclass
class QuestionBank:
    """Top-level intermediate representation for a parsed question bank."""

    title: str
    sections: list[Section] = field(default_factory=list)
    source_format: str = "unknown"
    source_encoding: str = "utf-8"
    source_file: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def total_questions(self) -> int:
        return sum(len(section.questions) for section in self.sections)

    def iter_questions(self) -> list[tuple[Section, Question]]:
        """Return a flat list of (section, question) pairs in order."""
        items: list[tuple[Section, Question]] = []
        for section in self.sections:
            for question in section.questions:
                items.append((section, question))
        return items

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "source_format": self.source_format,
            "source_encoding": self.source_encoding,
            "source_file": self.source_file,
            "total_questions": self.total_questions,
            "metadata": dict(self.metadata),
            "sections": [sec.to_dict() for sec in self.sections],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "QuestionBank":
        return cls(
            title=str(data.get("title", "未命名题库")).strip() or "未命名题库",
            source_format=str(data.get("source_format", "unknown")).strip(),
            source_encoding=str(data.get("source_encoding", "utf-8")).strip(),
            source_file=str(data.get("source_file", "")).strip(),
            metadata=dict(data.get("metadata") or {}),
            sections=[Section.from_dict(s) for s in (data.get("sections") or [])],
        )

    @classmethod
    def from_json(cls, raw_json: str) -> "QuestionBank":
        return cls.from_dict(json.loads(raw_json))

    @classmethod
    def from_json_file(cls, path: str | Path) -> "QuestionBank":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))
