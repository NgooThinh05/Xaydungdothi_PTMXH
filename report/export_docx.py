"""Chuyển đổi report/bao_cao.md sang report/bao_cao.docx có định dạng chuẩn học thuật & nhúng biểu đồ SNA."""
from __future__ import annotations

import re
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

ROOT = Path(__file__).resolve().parents[1]


def set_cell_background(cell, fill_hex: str):
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=100, bottom=100, left=140, right=140):
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(
        parse_xml(
            f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/>'
            f'<w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>'
        )
    )


def set_table_borders(table, color="CBD5E1", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f"</w:tblBorders>"
        )
    )


def clean_latex(s: str) -> str:
    s = re.sub(r"\$\$([^$]+)\$\$", r"\1", s)
    s = re.sub(r"\$([^$]+)\$", r"\1", s)
    replacements = {
        r"\ge": "≥", r"\le": "≤", r"\gg": ">>", r"\approx": "≈", r"\neq": "≠",
        r"\Rightarrow": "⇒", r"\rightarrow": "→", r"\leftrightarrow": "↔",
        r"\times": "×", r"\sigma": "σ", r"\kappa": "κ", r"\lambda": "λ", r"\gamma": "γ",
        r"\langle": "⟨", r"\rangle": "⟩", r"\max": "max", r"\ln": "ln", r"\sum": "Σ",
        r"\text": "", r"\mathbf": "", r"\qquad": "   ", r"\quad": "  ",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
    s = s.replace("{", "").replace("}", "")
    return s


def add_formatted_text(paragraph, text: str, default_bold=False, default_italic=False, default_color=None, font_size=None, font_name="Times New Roman"):
    text = clean_latex(text)
    pattern = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|https?://[^\s)]+|<br\s*/?>)")
    for token in pattern.split(text):
        if not token:
            continue
        if token in ("<br>", "<br/>", "<br />"):
            paragraph.add_run().add_break()
            continue
        bold = default_bold
        italic = default_italic
        is_code = False
        color = default_color
        t = token
        if token.startswith("**") and token.endswith("**") and len(token) >= 4:
            bold = True
            t = token[2:-2]
        elif token.startswith("*") and token.endswith("*") and len(token) >= 2:
            italic = True
            t = token[1:-1]
        elif token.startswith("`") and token.endswith("`") and len(token) >= 2:
            is_code = True
            t = token[1:-1]
            color = RGBColor(180, 40, 40)
        elif token.startswith("http://") or token.startswith("https://"):
            color = RGBColor(0, 102, 204)

        run = paragraph.add_run(t)
        run.bold = bold
        run.italic = italic
        run.font.name = "Consolas" if is_code else font_name
        if font_size:
            run.font.size = font_size
        if color:
            run.font.color.rgb = color


def convert_md_to_docx(md_path: Path, docx_path: Path):
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.9)
        section.bottom_margin = Inches(0.9)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    lines = [line.rstrip("\r\n") for line in md_path.read_text(encoding="utf-8").splitlines()]
    i = 0
    in_code_block = False
    code_lines: list[str] = []

    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            if in_code_block:
                table = doc.add_table(rows=1, cols=1)
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                cell = table.cell(0, 0)
                cell.width = Inches(6.6)
                set_cell_background(cell, "F1F5F9")
                set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
                p = cell.paragraphs[0]
                run = p.add_run("\n".join(code_lines))
                run.font.name = "Consolas"
                run.font.size = Pt(9.5)
                doc.add_paragraph().paragraph_format.space_after = Pt(3)
                in_code_block = False
                code_lines = []
            else:
                in_code_block = True
                code_lines = []
            i += 1
            continue

        if in_code_block:
            code_lines.append(line)
            i += 1
            continue

        if not line.strip():
            i += 1
            continue

        if re.match(r"^\s*[-*_]{3,}\s*$", line):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="1" w:color="CBD5E1"/></w:pBdr>')
            )
            i += 1
            continue

        if line.startswith("# ") and not line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(4)
            add_formatted_text(p, line[2:].strip(), default_bold=True, default_color=RGBColor(15, 23, 42), font_size=Pt(17))
            i += 1
            continue

        if line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(4)
            add_formatted_text(p, line[3:].strip(), default_bold=True, default_color=RGBColor(29, 78, 216), font_size=Pt(14.5))
            i += 1
            continue

        if line.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(9)
            p.paragraph_format.space_after = Pt(3)
            add_formatted_text(p, line[4:].strip(), default_bold=True, default_color=RGBColor(30, 41, 59), font_size=Pt(13))
            i += 1
            continue

        if line.startswith("#### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(7)
            p.paragraph_format.space_after = Pt(2)
            add_formatted_text(p, line[5:].strip(), default_bold=True, default_italic=True, default_color=RGBColor(51, 65, 85), font_size=Pt(12))
            i += 1
            continue

        if line.strip().startswith(">"):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            add_formatted_text(p, line.strip()[1:].strip(), default_italic=True, default_color=RGBColor(51, 65, 85), font_size=Pt(11.5))
            i += 1
            continue

        if line.strip().startswith("|") and "|" in line.strip()[1:]:
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            if len(table_lines) >= 2:
                raw_rows = []
                for tline in table_lines:
                    tc = tline.strip().strip("|")
                    raw_rows.append([c.strip() for c in tc.split("|")])
                header_row = raw_rows[0]
                align_row = raw_rows[1] if len(raw_rows) > 1 and all(set(c).issubset({"-", ":", " "}) for c in raw_rows[1]) else None
                body_rows = raw_rows[2:] if align_row else raw_rows[1:]
                num_cols = len(header_row)
                table = doc.add_table(rows=len(body_rows) + 1, cols=num_cols)
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_borders(table)
                for col_idx, text in enumerate(header_row):
                    if col_idx < len(table.rows[0].cells):
                        cell = table.rows[0].cells[col_idx]
                        set_cell_background(cell, "1E293B")
                        set_cell_margins(cell, top=100, bottom=100, left=100, right=100)
                        add_formatted_text(cell.paragraphs[0], text, default_bold=True, default_color=RGBColor(255, 255, 255), font_size=Pt(10))
                for row_idx, rdata in enumerate(body_rows):
                    bg = "F8FAFC" if row_idx % 2 == 1 else "FFFFFF"
                    for col_idx in range(num_cols):
                        cell = table.rows[row_idx + 1].cells[col_idx]
                        set_cell_background(cell, bg)
                        set_cell_margins(cell, top=70, bottom=70, left=90, right=90)
                        txt = rdata[col_idx] if col_idx < len(rdata) else ""
                        add_formatted_text(cell.paragraphs[0], txt, font_size=Pt(10))
                doc.add_paragraph().paragraph_format.space_after = Pt(4)
            continue

        if re.match(r"^\s*[\*\-]\s+", line):
            text = re.sub(r"^\s*[\*\-]\s+", "", line)
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            add_formatted_text(p, text, font_size=Pt(11.5))
            i += 1
            continue

        m_num = re.match(r"^\s*(\d+)\.\s+(.*)", line)
        if m_num:
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(2)
            add_formatted_text(p, m_num.group(2), font_size=Pt(11.5))
            i += 1
            continue

        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        add_formatted_text(p, line, font_size=Pt(11.5))
        i += 1

    # Đính kèm 4 biểu đồ phân tích SNA ở cuối báo cáo Word
    fig_dir = ROOT / "report" / "figures"
    figs = [
        ("sna_small_world.png", "Hình 1: Kiểm chứng tính chất Thế giới nhỏ (Small-World) trên đồ thị 1 loại nút Person."),
        ("sna_top_rankings.png", "Hình 2: Top 10 Chính trị gia theo PageRank, Betweenness Centrality, Out-Degree và In-Degree."),
        ("sna_communities_kcore.png", "Hình 3: Top 10 Cộng đồng Chính trị gia (Louvain) và phân rã hạt nhân k-Core."),
        ("sna_degree_distribution.png", "Hình 4: Phân phối bậc mạng lưới (Log-Log) và phân bố 17 loại quan hệ Person <-> Person."),
    ]
    existing_figs = [(fig_dir / fn, cap) for fn, cap in figs if (fig_dir / fn).exists()]
    if existing_figs:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14)
        add_formatted_text(p, "PHỤ LỤC BIỂU ĐỒ PHÂN TÍCH MẠNG XÃ HỘI (SNA)", default_bold=True, default_color=RGBColor(29, 78, 216), font_size=Pt(14))
        for fpath, caption in existing_figs:
            doc.add_picture(str(fpath), width=Inches(6.4))
            cap_p = doc.add_paragraph()
            cap_p.paragraph_format.space_after = Pt(10)
            add_formatted_text(cap_p, caption, default_italic=True, font_size=Pt(10.5))

    doc.save(docx_path)
    print(f"Đã xuất thành công file Word: {docx_path} ({docx_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    convert_md_to_docx(ROOT / "report" / "bao_cao.md", ROOT / "report" / "bao_cao.docx")
