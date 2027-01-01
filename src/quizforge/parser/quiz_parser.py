"""Parse extracted HTML or plain text into QuestionBank IR."""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from ..exceptions import EmptyContentError
from ..models import Option, Question, QuestionBank, Section

# Regex patterns for Chinese & English teaching-platform question banks
SECTION_RE = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百0-9]+[部章节部分][\s、.]*)?"
    r"(?:([一二三四五六七八九十]+)[、．.\s]+)"
    r"(.{1,40}?)(?:[（(]([^）)]{1,40})[）)])?\s*$"
)
SECTION_TYPE_HINTS = (
    ("单选", "单选题"),
    ("单项选择", "单选题"),
    ("多选", "多选题"),
    ("多项选择", "多选题"),
    ("判断", "判断题"),
    ("是非", "判断题"),
    ("填空", "填空题"),
    ("简答", "简答题"),
    ("论述", "论述题"),
    ("名词解释", "名词解释"),
    ("计算", "计算题"),
    ("综合", "综合题"),
    ("案例", "案例分析"),
    ("应用", "应用题"),
)

QUESTION_START_RE = re.compile(
    r"^\s*(\d{1,4})\s*[.．、）)]\s*(.+)$"
)
OPTION_LINE_RE = re.compile(
    r"^\s*[\(（]?\s*([A-H])\s*[\)）\.．、:：]\s*(.+)$"
)
INLINE_OPTIONS_RE = re.compile(
    r"(?:^|\s)[\(（]?\s*([A-H])\s*[\)）\.．、:：]\s*"
)
ANSWER_RE = re.compile(
    r"^\s*(?:【?\s*(?:参考|标准|正确)?\s*答案\s*】?|Answer)\s*[:：]?\s*(.+?)\s*$",
    re.IGNORECASE,
)
INLINE_ANSWER_RE = re.compile(
    r"(?:【?\s*(?:参考|标准|正确)?\s*答案\s*】?|Answer)\s*[:：]\s*([A-H,\s]+|正确|错误|对|错|T|F|True|False|[^\n]+?)(?=\s*(?:【?\s*(?:答案)?解析|解析|Explanation|$))",
    re.IGNORECASE,
)
EXPLANATION_RE = re.compile(
    r"^\s*(?:【?\s*(?:答案|题目|参考)?\s*解析\s*】?|Explanation)\s*[:：]?\s*(.+?)\s*$",
    re.IGNORECASE,
)


def _infer_question_type(section_title: str, options: list[Option], answer: str) -> str:
    for hint, normalized in SECTION_TYPE_HINTS:
        if hint in section_title:
            return normalized
    if options:
        ans_letters = re.findall(r"[A-H]", answer.upper())
        if len(set(ans_letters)) > 1:
            return "多选题"
        return "单选题"
    if answer.strip() in {"正确", "错误", "对", "错", "√", "×", "T", "F", "True", "False"}:
        return "判断题"
    return "简答题"


def _clean_text(text: str) -> str:
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _extract_lines_from_html(html: str) -> tuple[str, list[str]]:
    """Extract document title and clean ordered logical text lines from messy HTML."""
    soup = BeautifulSoup(html, "lxml")

    for bad in soup(["script", "style", "noscript", "head"]):
        # Preserve <title> before removing <head>
        if bad.name == "head":
            continue
        bad.decompose()

    title = ""
    if soup.title and soup.title.string:
        title = _clean_text(soup.title.string)

    # First heading often gives a cleaner bank title than <title>
    h1 = soup.find(["h1", "h2"])
    if h1 and _clean_text(h1.get_text(" ", strip=True)):
        heading_text = _clean_text(h1.get_text(" ", strip=True))
        if not title or len(heading_text) >= 3:
            title = heading_text

    body = soup.body or soup
    lines: list[str] = []

    def emit(raw: str) -> None:
        for part in raw.splitlines():
            cleaned = _clean_text(part)
            if cleaned:
                lines.append(cleaned)

    block_tags = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "blockquote", "pre"}

    def walk(node: Tag) -> None:
        for child in node.children:
            if not isinstance(child, Tag):
                continue
            tag = child.name.lower()
            if tag in {"head", "script", "style", "noscript"}:
                continue
            if tag == "tr":
                cells = [
                    _clean_text(c.get_text(" ", strip=True))
                    for c in child.find_all(["th", "td"], recursive=False)
                ]
                row_text = " ".join(c for c in cells if c)
                if row_text:
                    emit(row_text)
                continue
            # If this block contains nested block elements, recurse instead of flattening
            has_nested_block = any(
                isinstance(sub, Tag) and sub.name.lower() in block_tags
                for sub in child.descendants
                if sub is not child
            )
            if tag in block_tags and not has_nested_block:
                # Preserve <br> as newline inside leaf block
                for br in child.find_all("br"):
                    br.replace_with("\n")
                emit(child.get_text("", strip=False))
            else:
                walk(child)

    walk(body)

    if not lines:
        emit(body.get_text("\n", strip=True))

    return title, lines


def _split_inline_options(text: str) -> tuple[str, list[Option]]:
    """Split lines like 'A. foo  B. bar  C. baz  D. qux' into Option objects."""
    matches = list(INLINE_OPTIONS_RE.finditer(text))
    if len(matches) < 2:
        m = OPTION_LINE_RE.match(text)
        if m:
            return "", [Option(label=m.group(1).upper(), text=_clean_text(m.group(2)))]
        return text, []

    stem_part = _clean_text(text[: matches[0].start()])
    options: list[Option] = []
    for idx, match in enumerate(matches):
        label = match.group(1).upper()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        opt_text = _clean_text(text[start:end])
        if opt_text:
            options.append(Option(label=label, text=opt_text))
    return stem_part, options


def _strip_inline_answer_and_explanation(
    stem: str,
) -> tuple[str, str, str]:
    """Handle teaching-platform lines where answer/explanation share the stem line."""
    answer = ""
    explanation = ""
    exp_match = re.search(r"【?\s*(?:答案|题目|参考)?\s*解析\s*】?\s*[:：]\s*(.+)$", stem)
    if exp_match:
        explanation = _clean_text(exp_match.group(1))
        stem = _clean_text(stem[: exp_match.start()])

    ans_match = INLINE_ANSWER_RE.search(stem)
    if ans_match:
        answer = _clean_text(ans_match.group(1))
        stem = _clean_text(stem[: ans_match.start()] + " " + stem[ans_match.end() :])

    return stem, answer, explanation


def _parse_lines_to_bank(
    lines: list[str],
    title: str = "",
    source_format: str = "text",
    source_encoding: str = "utf-8",
    source_file: str = "",
) -> QuestionBank:
    if not lines:
        raise EmptyContentError("未检测到可解析的文本行。")

    bank_title = title or (Path(source_file).stem if source_file else "未命名题库")
    sections: list[Section] = []
    current_section: Section | None = None
    current_question: Question | None = None
    last_field: str = ""  # "stem" | "option" | "answer" | "explanation"

    def ensure_section() -> Section:
        nonlocal current_section
        if current_section is None:
            current_section = Section(title="默认题型")
            sections.append(current_section)
        return current_section

    def finalize_question() -> None:
        nonlocal current_question
        if current_question is None:
            return
        sec = ensure_section()
        current_question.question_type = _infer_question_type(
            sec.title, current_question.options, current_question.answer
        )
        sec.questions.append(current_question)
        current_question = None

    for raw_line in lines:
        line = _clean_text(raw_line)
        if not line:
            continue

        # Skip duplicate bank title at the very top
        if not sections and current_question is None and line == bank_title:
            continue

        # 1. Answer line
        ans_match = ANSWER_RE.match(line)
        if ans_match and current_question is not None:
            val = _clean_text(ans_match.group(1))
            # Check if explanation is attached on same line
            exp_split = re.split(r"\s*【?\s*(?:答案|题目|参考)?\s*解析\s*】?\s*[:：]\s*", val, maxsplit=1)
            current_question.answer = _clean_text(exp_split[0])
            if len(exp_split) == 2 and exp_split[1].strip():
                current_question.explanation = _clean_text(exp_split[1])
                last_field = "explanation"
            else:
                last_field = "answer"
            continue

        # 2. Explanation line
        exp_match = EXPLANATION_RE.match(line)
        if exp_match and current_question is not None:
            exp_text = _clean_text(exp_match.group(1))
            if current_question.explanation:
                current_question.explanation += " " + exp_text
            else:
                current_question.explanation = exp_text
            last_field = "explanation"
            continue

        # 3. Section heading (e.g., 一、单项选择题（每题2分）)
        sec_match = SECTION_RE.match(line)
        if sec_match and not OPTION_LINE_RE.match(line):
            candidate_title = _clean_text(sec_match.group(2))
            if any(hint in candidate_title for hint, _ in SECTION_TYPE_HINTS) or len(candidate_title) <= 12:
                finalize_question()
                full_sec_title = f"{sec_match.group(1)}、{candidate_title}"
                desc = _clean_text(sec_match.group(3) or "")
                current_section = Section(title=full_sec_title, description=desc)
                sections.append(current_section)
                last_field = ""
                continue

        # 4. Option line (supports both single option per line and inline A..D on one line)
        if current_question is not None:
            stem_prefix, inline_opts = _split_inline_options(line)
            if inline_opts and not stem_prefix:
                current_question.options.extend(inline_opts)
                last_field = "option"
                continue

        # 5. Question start (e.g., 1. 下列关于...)
        q_match = QUESTION_START_RE.match(line)
        if q_match:
            finalize_question()
            q_num = q_match.group(1)
            q_body = _clean_text(q_match.group(2))

            q_body, inline_opts = _split_inline_options(q_body)
            q_body, inline_ans, inline_exp = _strip_inline_answer_and_explanation(q_body)

            current_question = Question(
                number=q_num,
                question_type="未知题型",
                stem=q_body,
                options=inline_opts,
                answer=inline_ans,
                explanation=inline_exp,
            )
            last_field = "option" if inline_opts else "stem"
            continue

        # 6. Continuation lines
        if current_question is not None:
            if last_field == "explanation":
                current_question.explanation += " " + line
            elif last_field == "option" and current_question.options:
                current_question.options[-1].text += " " + line
            elif last_field == "answer":
                current_question.answer += " " + line
            else:
                current_question.stem += " " + line

    finalize_question()

    # Drop completely empty sections (unless it's the only one)
    non_empty_sections = [s for s in sections if s.questions]
    if not non_empty_sections:
        raise EmptyContentError("未能从文件内容中解析出任何题目，请检查题号与格式是否规范。")

    return QuestionBank(
        title=bank_title,
        sections=non_empty_sections,
        source_format=source_format,
        source_encoding=source_encoding,
        source_file=source_file,
    )


def parse_html_to_bank(
    html: str,
    source_format: str = "html",
    source_encoding: str = "utf-8",
    source_file: str = "",
) -> QuestionBank:
    """Parse messy HTML content into a structured QuestionBank IR."""
    title, lines = _extract_lines_from_html(html)
    return _parse_lines_to_bank(
        lines,
        title=title,
        source_format=source_format,
        source_encoding=source_encoding,
        source_file=source_file,
    )


def parse_text_to_bank(
    text: str,
    title: str = "",
    source_format: str = "text",
    source_encoding: str = "utf-8",
    source_file: str = "",
) -> QuestionBank:
    """Parse plain text content into a structured QuestionBank IR."""
    lines = [_clean_text(line) for line in text.splitlines() if _clean_text(line)]
    detected_title = title
    if not detected_title and lines:
        first = lines[0]
        if not QUESTION_START_RE.match(first) and not SECTION_RE.match(first) and len(first) <= 80:
            detected_title = first
            lines = lines[1:]
    return _parse_lines_to_bank(
        lines,
        title=detected_title,
        source_format=source_format,
        source_encoding=source_encoding,
        source_file=source_file,
    )
