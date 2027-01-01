"""Anki exporter supporting .apkg (genanki or pure-Python fallback) and .csv/.tsv."""

from __future__ import annotations

import csv
import hashlib
import html
import json
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

from ..models import Question, QuestionBank
from .base import BaseExporter

FIELD_SEP = "\x1f"


def _deterministic_int_id(name: str) -> int:
    """Derive a stable positive 31-bit integer ID from a string."""
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFFFFFF or 100001


def _format_front(question: Question) -> str:
    badge = f"[{html.escape(question.question_type)}] " if question.question_type else ""
    parts = [f"<div><strong>{badge}{html.escape(question.stem)}</strong></div>"]
    if question.options:
        opts_html = "".join(
            f"<li><strong>{html.escape(opt.label)}.</strong> {html.escape(opt.text)}</li>"
            for opt in question.options
        )
        parts.append(f'<ul style="list-style:none;padding-left:1em;margin-top:0.6em;">{opts_html}</ul>')
    return "".join(parts)


def _format_back(question: Question) -> str:
    parts: list[str] = []
    if question.answer:
        parts.append(
            f'<div style="color:#047857;font-weight:bold;font-size:1.1em;">'
            f"答案：{html.escape(question.answer)}</div>"
        )
    if question.explanation:
        parts.append(
            f'<div style="margin-top:0.6em;color:#334155;">'
            f"<strong>解析：</strong>{html.escape(question.explanation)}</div>"
        )
    return "".join(parts) or "<div>（暂无答案）</div>"


def _checksum_sha1_int(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _export_apkg_with_genanki(
    bank: QuestionBank,
    out: Path,
    deck_name: str,
) -> Path:
    import genanki  # type: ignore

    model_id = _deterministic_int_id("quizforge-basic-model-v1")
    deck_id = _deterministic_int_id(f"quizforge-deck:{deck_name}")

    model = genanki.Model(
        model_id,
        "QuizForge Question Card",
        fields=[{"name": "Front"}, {"name": "Back"}, {"name": "QuestionType"}],
        templates=[
            {
                "name": "Card 1",
                "qfmt": "{{Front}}",
                "afmt": "{{FrontSide}}<hr id=answer>{{Back}}",
            }
        ],
        css=(
            ".card { font-family: 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif; "
            "font-size: 16px; line-height: 1.5; color: #0f172a; }"
        ),
    )

    deck = genanki.Deck(deck_id, deck_name)
    for section, question in bank.iter_questions():
        note = genanki.Note(
            model=model,
            fields=[_format_front(question), _format_back(question), question.question_type],
            guid=question.guid,
            tags=[section.title.replace(" ", "_"), question.question_type.replace(" ", "_")],
        )
        deck.add_note(note)

    genanki.Package(deck).write_to_file(str(out))
    return out


def _export_apkg_pure_python(
    bank: QuestionBank,
    out: Path,
    deck_name: str,
) -> Path:
    """Create a valid Anki 2.1 .apkg archive using only stdlib sqlite3 + zipfile."""
    now_sec = int(time.time())
    model_id = _deterministic_int_id("quizforge-basic-model-v1")
    deck_id = _deterministic_int_id(f"quizforge-deck:{deck_name}")

    models_json = {
        str(model_id): {
            "id": model_id,
            "name": "QuizForge Question Card",
            "type": 0,
            "mod": now_sec,
            "usn": -1,
            "sortf": 0,
            "did": deck_id,
            "tmpls": [
                {
                    "name": "Card 1",
                    "ord": 0,
                    "qfmt": "{{Front}}",
                    "afmt": "{{FrontSide}}<hr id=answer>{{Back}}",
                    "bqfmt": "",
                    "bafmt": "",
                    "did": None,
                }
            ],
            "flds": [
                {"name": "Front", "ord": 0, "sticky": False, "rtl": False, "font": "Arial", "size": 16},
                {"name": "Back", "ord": 1, "sticky": False, "rtl": False, "font": "Arial", "size": 16},
                {"name": "QuestionType", "ord": 2, "sticky": False, "rtl": False, "font": "Arial", "size": 14},
            ],
            "css": (
                ".card { font-family: 'Microsoft YaHei', 'Noto Sans CJK SC', sans-serif; "
                "font-size: 16px; line-height: 1.5; color: #0f172a; }"
            ),
            "latexPre": "",
            "latexPost": "",
            "tags": [],
        }
    }

    decks_json = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": now_sec,
            "usn": -1,
            "lrnToday": [0, 0],
            "revToday": [0, 0],
            "newToday": [0, 0],
            "timeToday": [0, 0],
            "collapsed": False,
            "desc": "",
            "dyn": 0,
            "conf": 1,
            "extendNew": 10,
            "extendRev": 50,
        },
        str(deck_id): {
            "id": deck_id,
            "name": deck_name,
            "mod": now_sec,
            "usn": -1,
            "lrnToday": [0, 0],
            "revToday": [0, 0],
            "newToday": [0, 0],
            "timeToday": [0, 0],
            "collapsed": False,
            "desc": f"Generated by QuizForge ({bank.total_questions} questions)",
            "dyn": 0,
            "conf": 1,
            "extendNew": 10,
            "extendRev": 50,
        },
    }

    dconf_json = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": 0,
            "usn": 0,
            "maxTaken": 60,
            "autoplay": True,
            "timer": 0,
            "replayq": True,
            "new": {"bury": True, "delays": [1, 10], "initialFactor": 2500, "ints": [1, 4, 7], "order": 1, "perDay": 20},
            "rev": {"bury": True, "ease4": 1.3, "fuzz": 0.05, "ivlFct": 1, "maxIvl": 36500, "minSpace": 1, "perDay": 200},
            "lapse": {"delays": [10], "leechAction": 0, "leechFails": 8, "minInt": 1, "mult": 0},
        }
    }

    conf_json = {
        "activeDecks": [deck_id],
        "curDeck": deck_id,
        "newSpread": 0,
        "collapseTime": 1200,
        "timeLim": 0,
        "estTimes": True,
        "dueCounts": True,
        "curModel": str(model_id),
        "nextPos": 1,
        "sortType": "noteFld",
        "sortBackwards": False,
        "addToCur": True,
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "collection.anki2"
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE col (
                id integer primary key,
                crt integer not null,
                mod integer not null,
                scm integer not null,
                ver integer not null,
                dty integer not null,
                usn integer not null,
                ls integer not null,
                conf text not null,
                models text not null,
                decks text not null,
                dconf text not null,
                tags text not null
            );
            CREATE TABLE notes (
                id integer primary key,
                guid text not null,
                mid integer not null,
                mod integer not null,
                usn integer not null,
                tags text not null,
                flds text not null,
                sfld integer not null,
                csum integer not null,
                flags integer not null,
                data text not null
            );
            CREATE TABLE cards (
                id integer primary key,
                nid integer not null,
                did integer not null,
                ord integer not null,
                mod integer not null,
                usn integer not null,
                type integer not null,
                queue integer not null,
                due integer not null,
                ivl integer not null,
                factor integer not null,
                reps integer not null,
                lapses integer not null,
                left integer not null,
                odue integer not null,
                odid integer not null,
                flags integer not null,
                data text not null
            );
            CREATE TABLE revlog (
                id integer primary key,
                cid integer not null,
                usn integer not null,
                ease integer not null,
                ivl integer not null,
                lastIvl integer not null,
                factor integer not null,
                time integer not null,
                type integer not null
            );
            CREATE TABLE graves (
                usn integer not null,
                oid integer not null,
                type integer not null
            );
            """
        )

        cur.execute(
            "INSERT INTO col VALUES (1, ?, ?, ?, 11, 0, 0, 0, ?, ?, ?, ?, '{}')",
            (
                now_sec,
                now_sec * 1000,
                now_sec * 1000,
                json.dumps(conf_json, ensure_ascii=False),
                json.dumps(models_json, ensure_ascii=False),
                json.dumps(decks_json, ensure_ascii=False),
                json.dumps(dconf_json, ensure_ascii=False),
            ),
        )

        base_ms = now_sec * 1000
        for idx, (section, question) in enumerate(bank.iter_questions(), start=1):
            note_id = base_ms + idx
            card_id = base_ms + 100000 + idx
            front = _format_front(question)
            back = _format_back(question)
            flds = FIELD_SEP.join([front, back, question.question_type])
            tags = f" {section.title.replace(' ', '_')} {question.question_type.replace(' ', '_')} "
            cur.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?, -1, ?, ?, ?, ?, 0, '')",
                (
                    note_id,
                    question.guid,
                    model_id,
                    now_sec,
                    tags,
                    flds,
                    front,
                    _checksum_sha1_int(front),
                ),
            )
            cur.execute(
                "INSERT INTO cards VALUES (?, ?, ?, 0, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
                (card_id, note_id, deck_id, now_sec, idx),
            )

        conn.commit()
        conn.close()

        with zipfile.ZipFile(str(out), "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(str(db_path), arcname="collection.anki2")
            zf.writestr("media", "{}")

    return out


class AnkiApkgExporter(BaseExporter):
    """Export QuestionBank as an Anki .apkg deck package.

    Uses `genanki` if installed; otherwise builds a valid pure-Python .apkg
    archive using stdlib `sqlite3` and `zipfile`. Every note uses a
    deterministic SHA-256 GUID derived from the normalized question stem so
    re-importing updated decks does not create duplicate cards.
    """

    format_name = "anki"
    extension = ".apkg"

    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        deck_name = str(options.get("deck_name") or bank.title).strip() or bank.title
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        try:
            import genanki  # noqa: F401
        except ImportError:
            return _export_apkg_pure_python(bank, out, deck_name)
        return _export_apkg_with_genanki(bank, out, deck_name)


class AnkiDelimitedExporter(BaseExporter):
    """Export QuestionBank as Anki-importable UTF-8 CSV or TSV."""

    def __init__(self, delimiter: str = ",", format_name: str = "anki-csv", extension: str = ".csv") -> None:
        self.delimiter = delimiter
        self.format_name = format_name
        self.extension = extension

    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, delimiter=self.delimiter)
            writer.writerow(["GUID", "Front", "Back", "QuestionType", "Tags"])
            for section, question in bank.iter_questions():
                tags = f"{section.title.replace(' ', '_')} {question.question_type.replace(' ', '_')}"
                writer.writerow(
                    [
                        question.guid,
                        _format_front(question),
                        _format_back(question),
                        question.question_type,
                        tags,
                    ]
                )
        return out
