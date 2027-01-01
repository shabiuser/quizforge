"""Clean Word (.docx) exporter using python-docx with CJK font compatibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from ..models import QuestionBank
from .base import BaseExporter

DEFAULT_CJK_FONT = "Microsoft YaHei"
FALLBACK_LATIN_FONT = "Calibri"


def _set_run_font(
    run,
    font_name: str = DEFAULT_CJK_FONT,
    size_pt: float = 10.5,
    bold: bool = False,
    color: RGBColor | None = None,
) -> None:
    run.font.name = FALLBACK_LATIN_FONT
    run.font.size = Pt(size_pt)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    r_pr = run._r.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), font_name)
    r_fonts.set(qn("w:ascii"), FALLBACK_LATIN_FONT)
    r_fonts.set(qn("w:hAnsi"), FALLBACK_LATIN_FONT)


def _shade_paragraph(paragraph, fill_hex: str = "EEF6FF") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    p_pr.append(shd)


def _set_left_border(paragraph, color_hex: str = "2563EB", sz: str = "18") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:left w:val="single" w:sz="{sz}" w:space="8" w:color="{color_hex}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)


class DocxExporter(BaseExporter):
    """Export QuestionBank as a cleanly formatted Word (.docx) document."""

    format_name = "docx"
    extension = ".docx"

    def export(
        self,
        bank: QuestionBank,
        output_path: str | Path,
        **options: Any,
    ) -> Path:
        cjk_font = str(options.get("cjk_font", DEFAULT_CJK_FONT))
        doc = Document()

        # Page setup (A4 with balanced margins)
        section_props = doc.sections[0]
        section_props.page_width = Cm(21.0)
        section_props.page_height = Cm(29.7)
        section_props.top_margin = Cm(2.0)
        section_props.bottom_margin = Cm(2.0)
        section_props.left_margin = Cm(2.2)
        section_props.right_margin = Cm(2.2)

        # Base Normal style
        normal_style = doc.styles["Normal"]
        normal_style.font.name = FALLBACK_LATIN_FONT
        normal_style.font.size = Pt(10.5)
        normal_style.paragraph_format.line_spacing = 1.25

        # Document title
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_p.paragraph_format.space_before = Pt(6)
        title_p.paragraph_format.space_after = Pt(4)
        title_run = title_p.add_run(bank.title)
        _set_run_font(title_run, cjk_font, size_pt=18, bold=True, color=RGBColor(0x0F, 0x17, 0x2A))

        # Subtitle metadata
        meta_p = doc.add_paragraph()
        meta_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        meta_p.paragraph_format.space_after = Pt(14)
        meta_run = meta_p.add_run(
            f"共 {bank.total_questions} 题  |  源格式：{bank.source_format}  |  编码：{bank.source_encoding}"
        )
        _set_run_font(meta_run, cjk_font, size_pt=9.5, bold=False, color=RGBColor(0x64, 0x74, 0x8B))

        for sec in bank.sections:
            sec_title = sec.title + (f"（{sec.description}）" if sec.description else "")
            h = doc.add_paragraph()
            h.paragraph_format.space_before = Pt(12)
            h.paragraph_format.space_after = Pt(6)
            h.paragraph_format.keep_with_next = True
            _set_left_border(h, color_hex="1D4ED8", sz="24")
            h_run = h.add_run(f" {sec_title}")
            _set_run_font(h_run, cjk_font, size_pt=13, bold=True, color=RGBColor(0x1E, 0x3A, 0x8A))

            for q in sec.questions:
                stem_p = doc.add_paragraph()
                stem_p.paragraph_format.space_before = Pt(8)
                stem_p.paragraph_format.space_after = Pt(3)
                stem_p.paragraph_format.keep_with_next = True
                num_run = stem_p.add_run(f"{q.number}. ")
                _set_run_font(num_run, cjk_font, size_pt=10.5, bold=True, color=RGBColor(0x1D, 0x4E, 0xD8))
                if q.question_type:
                    tag_run = stem_p.add_run(f"[{q.question_type}] ")
                    _set_run_font(tag_run, cjk_font, size_pt=9.5, bold=True, color=RGBColor(0x47, 0x55, 0x69))
                stem_run = stem_p.add_run(q.stem)
                _set_run_font(stem_run, cjk_font, size_pt=10.5, bold=True, color=RGBColor(0x0F, 0x17, 0x2A))

                for opt in q.options:
                    opt_p = doc.add_paragraph()
                    opt_p.paragraph_format.left_indent = Cm(0.8)
                    opt_p.paragraph_format.space_before = Pt(1)
                    opt_p.paragraph_format.space_after = Pt(1)
                    opt_p.paragraph_format.keep_with_next = True
                    lbl_run = opt_p.add_run(f"{opt.label}. ")
                    _set_run_font(lbl_run, cjk_font, size_pt=10, bold=True, color=RGBColor(0x33, 0x41, 0x55))
                    txt_run = opt_p.add_run(opt.text)
                    _set_run_font(txt_run, cjk_font, size_pt=10, bold=False, color=RGBColor(0x1E, 0x29, 0x3B))

                if q.answer or q.explanation:
                    ans_p = doc.add_paragraph()
                    ans_p.paragraph_format.left_indent = Cm(0.5)
                    ans_p.paragraph_format.space_before = Pt(4)
                    ans_p.paragraph_format.space_after = Pt(6)
                    _shade_paragraph(ans_p, fill_hex="ECFDF5")
                    _set_left_border(ans_p, color_hex="059669", sz="12")
                    if q.answer:
                        lbl = ans_p.add_run("答案：")
                        _set_run_font(lbl, cjk_font, size_pt=9.5, bold=True, color=RGBColor(0x04, 0x78, 0x57))
                        val = ans_p.add_run(q.answer)
                        _set_run_font(val, cjk_font, size_pt=9.5, bold=True, color=RGBColor(0x06, 0x5F, 0x46))
                    if q.explanation:
                        if q.answer:
                            sep = ans_p.add_run("\n")
                            _set_run_font(sep, cjk_font, size_pt=9.5)
                        exp_lbl = ans_p.add_run("解析：")
                        _set_run_font(exp_lbl, cjk_font, size_pt=9.5, bold=True, color=RGBColor(0x33, 0x41, 0x55))
                        exp_val = ans_p.add_run(q.explanation)
                        _set_run_font(exp_val, cjk_font, size_pt=9.5, bold=False, color=RGBColor(0x33, 0x41, 0x55))

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out))
        return out
