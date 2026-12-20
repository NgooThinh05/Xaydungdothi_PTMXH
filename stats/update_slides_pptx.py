# -*- coding: utf-8 -*-
"""Cập nhật toàn bộ số liệu, thanh biểu đồ, hình ảnh, ghi chú trình bày và bổ sung 2 slide
Phân tích mạng theo thời gian (2021–2026) & Diễn giải ý nghĩa xã hội học định lượng
cho MXH_Detai19.pptx và report/MXH_Detai19.pptx.pptx.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SRC_PPTX = ROOT / "MXH_Detai19.pptx"
DUP_PPTX = ROOT / "report" / "MXH_Detai19.pptx.pptx"
FIG_DIR = ROOT / "report" / "figures"


def set_shape_text(shape, new_text: str) -> None:
    """Replace text inside a shape (or first text child of a GroupShape) preserving run formatting."""
    target = shape
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for ch in shape.shapes:
            if ch.has_text_frame and ch.text_frame.text.strip():
                target = ch
                break
    if not target.has_text_frame:
        return
    tf = target.text_frame
    lines = new_text.split("\n")
    # Preserve first run formatting of first paragraph
    p0 = tf.paragraphs[0]
    if p0.runs:
        r0 = p0.runs[0]
        r0.text = lines[0]
        for extra_r in p0.runs[1:]:
            extra_r.text = ""
    else:
        p0.text = lines[0]
    # Handle additional paragraphs if multi-line
    for idx_l, ln in enumerate(lines[1:], start=1):
        if idx_l < len(tf.paragraphs):
            p = tf.paragraphs[idx_l]
            if p.runs:
                p.runs[0].text = ln
                for er in p.runs[1:]:
                    er.text = ""
            else:
                p.text = ln
        else:
            p = tf.add_paragraph()
            p.text = ln
    # Clear leftover paragraphs if fewer lines than before
    for idx_extra in range(len(lines), len(tf.paragraphs)):
        p = tf.paragraphs[idx_extra]
        for r in p.runs:
            r.text = ""


def find_and_replace_in_slide(slide, replacements: list[tuple[str, str]]) -> None:
    """Walk all shapes (including nested groups) and replace matching text strings while preserving styling."""
    def _walk(shapes):
        for sh in shapes:
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                _walk(sh.shapes)
                continue
            if sh.has_text_frame:
                full = sh.text_frame.text
                for old, new in replacements:
                    if old in full:
                        # Try per-paragraph/run replacement first to keep mixed styles
                        replaced_any = False
                        for p in sh.text_frame.paragraphs:
                            if old in p.text:
                                p_new = p.text.replace(old, new)
                                if p.runs:
                                    p.runs[0].text = p_new
                                    for r in p.runs[1:]:
                                        r.text = ""
                                else:
                                    p.text = p_new
                                replaced_any = True
                        if not replaced_any:
                            set_shape_text(sh, full.replace(old, new))
                        full = sh.text_frame.text
            if sh.has_table:
                for row in sh.table.rows:
                    for cell in row.cells:
                        for old, new in replacements:
                            if old in cell.text:
                                for p in cell.text_frame.paragraphs:
                                    if old in p.text:
                                        p_new = p.text.replace(old, new)
                                        if p.runs:
                                            p.runs[0].text = p_new
                                            for r in p.runs[1:]:
                                                r.text = ""
                                        else:
                                            p.text = p_new
    _walk(slide.shapes)


def set_notes(slide, notes_text: str) -> None:
    ns = slide.notes_slide
    tf = ns.notes_text_frame
    tf.text = notes_text


def add_standard_chart_slide(
    prs: Presentation,
    kicker: str,
    title: str,
    subtitle: str,
    img_path: Path,
    bullets: list[str],
    footer: str,
    notes_text: str,
):
    """Create a clean slide matching the exact minimalist typography & geometry of Slide 26."""
    blank_layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]
    sl = prs.slides.add_slide(blank_layout)

    # Kicker
    tb0 = sl.shapes.add_textbox(Inches(1.02), Inches(0.42), Inches(17.25), Inches(0.35))
    p0 = tb0.text_frame.paragraphs[0]
    r0 = p0.add_run()
    r0.text = kicker
    r0.font.name = "Arial"
    r0.font.size = Pt(15)
    r0.font.bold = True
    r0.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    # Title
    tb1 = sl.shapes.add_textbox(Inches(1.02), Inches(0.85), Inches(18.00), Inches(0.95))
    p1 = tb1.text_frame.paragraphs[0]
    r1 = p1.add_run()
    r1.text = title
    r1.font.name = "Arial"
    r1.font.size = Pt(46)
    r1.font.bold = True
    r1.font.color.rgb = RGBColor(0x00, 0x00, 0x00)

    # Subtitle
    tb2 = sl.shapes.add_textbox(Inches(1.02), Inches(1.88), Inches(18.00), Inches(0.55))
    p2 = tb2.text_frame.paragraphs[0]
    r2 = p2.add_run()
    r2.text = subtitle
    r2.font.name = "Arial"
    r2.font.size = Pt(21.5)
    r2.font.color.rgb = RGBColor(0x3C, 0x41, 0x4B)

    # Centered figure preserving aspect ratio within (1.02, 2.58, 17.96 x 5.65)
    pic = sl.shapes.add_picture(str(img_path), Inches(1.02), Inches(2.58), width=Inches(17.96))
    if pic.height > Inches(5.70):
        scale = Inches(5.70) / pic.height
        pic.height = Inches(5.70)
        pic.width = int(pic.width * scale)
        pic.left = int(Inches(1.02) + (Inches(17.96) - pic.width) / 2)

    # Bullets below chart
    tb4 = sl.shapes.add_textbox(Inches(1.02), Inches(8.62), Inches(17.96), Inches(1.70))
    tb4.text_frame.word_wrap = True
    for i, btxt in enumerate(bullets):
        p = tb4.text_frame.paragraphs[0] if i == 0 else tb4.text_frame.add_paragraph()
        p.space_after = Pt(6)
        r = p.add_run()
        r.text = btxt
        r.font.name = "Arial"
        r.font.size = Pt(18.5)
        r.font.color.rgb = RGBColor(0x14, 0x19, 0x23)

    # Subtle bottom divider line
    line = sl.shapes.add_shape(1, Inches(1.01), Inches(10.50), Inches(17.98), Inches(0.012))  # MSO_SHAPE.RECTANGLE
    line.fill.solid()
    line.fill.fore_color.rgb = RGBColor(0xD8, 0xDC, 0xE2)
    line.line.fill.background()

    # Footer
    tb5 = sl.shapes.add_textbox(Inches(1.02), Inches(10.58), Inches(16.80), Inches(0.32))
    p5 = tb5.text_frame.paragraphs[0]
    r5 = p5.add_run()
    r5.text = footer
    r5.font.name = "Arial"
    r5.font.size = Pt(13.5)
    r5.font.italic = True
    r5.font.color.rgb = RGBColor(0x5A, 0x5F, 0x69)

    # Slide number box (filled cleanly during final renumbering pass)
    tb6 = sl.shapes.add_textbox(Inches(18.15), Inches(10.58), Inches(0.82), Inches(0.34))
    p6 = tb6.text_frame.paragraphs[0]
    p6.alignment = PP_ALIGN.RIGHT
    r6 = p6.add_run()
    r6.text = "00"
    r6.font.name = "Arial"
    r6.font.size = Pt(15)
    r6.font.bold = True
    r6.font.color.rgb = RGBColor(0x14, 0x19, 0x23)

    set_notes(sl, notes_text)
    return sl


def move_slide(prs: Presentation, old_index: int, new_index: int) -> None:
    """Move slide in XML sldIdLst cleanly from old_index to new_index (0-based)."""
    sldIdLst = prs.slides._sldIdLst
    el = sldIdLst[old_index]
    sldIdLst.remove(el)
    sldIdLst.insert(new_index, el)


def renumber_slides(prs: Presentation) -> None:
    """Set sequential 2-digit slide numbers on bottom-right corner across all numbered slides."""
    for idx, sl in enumerate(prs.slides, start=1):
        if idx in (1, len(prs.slides)):
            continue
        num_str = f"{idx:02d}"
        # Find bottom-right slide number shape (left > 17.5 in, top > 10.2 in)
        def _update_num(shapes):
            for sh in shapes:
                if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                    if sh.left.inches > 17.5 and sh.top.inches > 10.2:
                        for ch in sh.shapes:
                            if ch.has_text_frame and ch.text_frame.text.strip().isdigit():
                                set_shape_text(ch, num_str)
                                return True
                elif sh.has_text_frame and sh.left.inches > 17.5 and sh.top.inches > 10.2:
                    if sh.text_frame.text.strip().isdigit():
                        set_shape_text(sh, num_str)
                        return True
            return False
        _update_num(sl.shapes)


def main() -> None:
    prs = Presentation(str(SRC_PPTX))
    assert len(prs.slides) == 29, f"Expected 29 slides, got {len(prs.slides)}"

    # --- SLIDE 2: Mục lục ---
    find_and_replace_in_slide(
        prs.slides[1],
        [
            ("Khoảng cách, thế giới nhỏ, PageRank, Louvain và k-Core",
             "Thế giới nhỏ, PageRank, Louvain, k-Core, tiến hóa thời gian & xã hội học"),
        ],
    )

    # --- SLIDE 5: Tập ngữ liệu ---
    find_and_replace_in_slide(
        prs.slides[4],
        [("Tập báo đã làm sạch, bản dữ liệu 09/12/2026", "Tập báo đã làm sạch, bản dữ liệu 20/12/2026")],
    )

    # --- SLIDE 8: NER table + fix wrapped title & centered 2-line ORG cell ---
    sl8 = prs.slides[7]
    for sh in sl8.shapes:
        if sh.has_text_frame and "Chất lượng các phương pháp" in sh.text_frame.text:
            sh.width = Inches(18.00)
            sh.top = Inches(1.15)
            set_shape_text(sh, "Đánh giá trích xuất thực thể (150 câu)")
        if sh.has_table:
            tbl = sh.table
            # Update last row cleanly with exact centered paragraphs
            c_per = tbl.cell(5, 1)
            c_per.text_frame.paragraphs[0].runs[0].text = "1.00 / 0.92 / 0.96"
            for er in c_per.text_frame.paragraphs[0].runs[1:]:
                er.text = ""
            c_org = tbl.cell(5, 2)
            p0 = c_org.text_frame.paragraphs[0]
            p0.alignment = PP_ALIGN.CENTER
            f_name = p0.runs[0].font.name if p0.runs else "Arial"
            f_sz = p0.runs[0].font.size if p0.runs else Pt(20)
            f_bold = p0.runs[0].font.bold if p0.runs else True
            if p0.runs:
                p0.runs[0].text = "Overlap: 0.99 / 0.91 / 0.95"
                for er in p0.runs[1:]:
                    er.text = ""
            p1 = c_org.text_frame.add_paragraph()
            p1.alignment = PP_ALIGN.CENTER
            r1 = p1.add_run()
            r1.text = "Exact: 0.93 / 0.86 / 0.90"
            r1.font.name = f_name
            r1.font.size = f_sz
            r1.font.bold = f_bold
    set_notes(
        sl8,
        "Ghi chú trình bày\n"
        "Đối chuẩn trên 150 câu đa đầu báo (48 câu holdout bài độc lập): hệ thống luật + từ điển + VnCoreNLP đạt PER F1 = 0,96 (holdout 1,00), "
        "ORG Overlap F1 = 0,95 và báo cáo nghiêm ngặt ORG Exact-Match F1 = 0,90 (holdout 0,85), vượt trội GLiNER (0,44/0,56) và Qwen2.5-7B zero-shot (0,64/0,58).\n\n"
        "Nguồn: extraction/ie_pilot_eval.py (150 câu); report/eval_precision_self_review.md (104 cạnh).",
    )

    # --- SLIDE 9: ViGov-EventBench-600 ---
    sl9 = prs.slides[8]
    find_and_replace_in_slide(
        sl9,
        [
            ("ViGov-EventBench-600: 600 câu từ 30 đầu báo (520 sự kiện + 80 mẫu âm tính khó; 208 câu Test độc lập)",
             "ViGov-EventBench-600: 600 câu từ 28 đầu báo (520 sự kiện + 80 âm tính [28 mẫu có từ khóa]; 211 Test độc lập)"),
            ("Báo cáo ViGov-EventBench-600 (1.972 câu/s · Test độc lập F1 98,6% · Báo ngoài CP F1 99,6%)",
             "Báo cáo ViGov-EventBench-600 (606 câu/s · Human-Gold 78 F1 98,7% · Test độc lập F1 98,9% · Báo ngoài CP F1 99,6%)"),
            ("506 / 520", "508 / 520"),
            ("F1 98,6%", "F1 98,8%"),
            ("489 / 502", "471 / 502"),
            ("97,4%", "93,8%"),
            ("456 / 496", "460 / 496"),
            ("91,9%", "92,7%"),
            ("Chặn đúng 80/80 câu âm tính (100%). Ablation: bỏ Gazetteer F1 còn 21,9%; bỏ Title-Coref còn 82,6%.",
             "Chặn đúng 80/80 câu âm tính (100%, gồm 28 mẫu khó có từ khóa). Ablation: bỏ Gazetteer F1 còn 21,9%; bỏ Title-Coref còn 82,9%."),
        ],
    )
    set_notes(
        sl9,
        "SLIDE 9 — Benchmark mở rộng ViGov-EventBench-600 (bản siết chặt không tautology)\n"
        "- 600 câu từ 28 tên miền báo chí (520 câu sự kiện 11 quan hệ + 80 mẫu âm tính gồm 28 mẫu khó chứa từ khóa kích hoạt nhưng không phải sự kiện; tốc độ CPU 605,9 câu/giây).\n"
        "- Nhận diện sự kiện đạt F1 = 98,83% (508/520, P = 100%, R = 97,69%), Specificity chặn âm tính đạt 80/80 (100%).\n"
        "- Tập thuần Human-Gold 78 câu: F1 = 98,68% (Agent 97,4%, Target 97,2%).\n"
        "- Sau khi loại bỏ tautology ở chấm Chủ thể: Agent = 93,82% (471/502), Target = 92,74% (460/496).\n"
        "- Tổng quát hóa: Test độc lập (n=211) F1 = 98,88%; Báo ngoài CP (n=153) F1 = 99,56%; 100 câu phức hợp F1 = 98,99%.\n"
        "- Ablation: Bỏ Gazetteer rơi xuống 21,92%; bỏ Title-Coref còn 82,88%.",
    )

    # --- SLIDE 10: Edge Quality & Structural Integrity ---
    sl10 = prs.slides[9]
    find_and_replace_in_slide(
        sl10,
        [
            ("86,5%", "84,5%"),
            ("Hai lượt chấm AI trên 104 mẫu", "Kiểm toán phụ Qwen2.5-7B (n=103 · AC1 = 0,81)"),
            ("Kiểm tra đầu mút tồn tại, cạnh tự nối, ngày và bằng chứng. Bản CSV có 0 cạnh lỗi đầu mút và 0 cạnh tự nối.",
             "0 cạnh lỗi đầu mút, 0 cạnh tự nối, 0% nghịch lý 2 chiều trên cả 10 quan hệ có hướng ngoài KE_NHIEM; 151 nhiệm kỳ tự đóng."),
        ],
    )
    set_notes(
        sl10,
        "Ghi chú trình bày\n"
        "- Precision trên mẫu phân tầng 104 cạnh: 99/104 = 95,2% (Wilson 95% CI: 89,2–97,9%).\n"
        "- Kiểm toán phụ LLM-as-a-judge (Qwen2.5-7B mù nhãn, kèm hồ sơ chức vụ từ nodes_person.csv, loại 1 mẫu JSON lỗi -> n=103): đồng thuận quan sát 84,47%, Gwet's AC1 = 0,8116, PABAK = 0,6893, Cohen's κ = 0,1372.\n"
        "- Toàn vẹn cấu trúc (graph/validate_graph.py & stats/audit_edge_direction.py): 0 cạnh treo, 0 khuyên, 0% đảo chiều mâu thuẫn trên toàn bộ 10 quan hệ có hướng ngoài KE_NHIEM (chỉ giữ 13 cặp hoán đổi hợp lệ 2,5% trên KE_NHIEM).\n"
        "- Lưu ý trung thực: cần 2 người chấm độc lập trên văn bản thô để đo Recall cấp tài liệu và IAA người–người.\n"
        "Nguồn: report/eval_precision_self_review.md; report/edge_direction_audit.md.",
    )

    # --- SLIDE 11: Section 02 Divider ---
    find_and_replace_in_slide(
        prs.slides[10],
        [
            ("Khoảng cách, thế giới nhỏ, PageRank, Louvain và k-Core",
             "Thế giới nhỏ, PageRank, Louvain, k-Core, tiến hóa thời gian & xã hội học"),
        ],
    )

    # --- SLIDE 12: Quy mô và độ phủ của mạng ---
    sl12 = prs.slides[11]
    find_and_replace_in_slide(
        sl12,
        [
            ("Báo cáo SNA và CSV đồ thị, bản dữ liệu 09/12/2026", "Báo cáo SNA và CSV đồ thị, bản dữ liệu 20/12/2026"),
            ("6.471", "6.401"),
            ("30.302", "29.685"),
            ("8,37", "8,17"),
            ("1 TPLT · 0 nút cô lập · 27.066 cạnh đơn", "1 TPLT · 0 nút cô lập · 26.146 cạnh đơn"),
            ("Phân bố 30.302 cạnh theo nhóm quan hệ chính", "Phân bố 29.685 cạnh theo nhóm quan hệ chính"),
            ("20.784 (68,6%)", "20.579 (69,3%)"),
            ("7.265 (24,0%)", "7.040 (23,7%)"),
            ("2.253 (7,4%)", "2.066 (7,0%)"),
            ("cạnh Cơ quan (2.209) & Địa phương (44)", "cạnh Cơ quan (2.023) & Địa phương (43)"),
        ],
    )
    # Rescale stacked horizontal bar segments [30], [31], [32] (total span 1.01 -> 18.99 = 17.98 in)
    tot_w = 17.98
    w1 = tot_w * (20579 / 29685)
    w2 = tot_w * (7040 / 29685)
    w3 = tot_w - w1 - w2
    sl12.shapes[30].left = Inches(1.01)
    sl12.shapes[30].width = Inches(w1)
    sl12.shapes[31].left = Inches(1.01 + w1)
    sl12.shapes[31].width = Inches(w2)
    sl12.shapes[32].left = Inches(1.01 + w1 + w2)
    sl12.shapes[32].width = Inches(w3)
    set_notes(
        sl12,
        "Ghi chú trình bày\n"
        "Đồ thị đồng nhất 1 loại nút Person sau làm sạch nhiễu doanh nghiệp tư nhân (Công ty TNHH) và lỗi đồng vị ngữ gồm 6.401 hồ sơ linked "
        "(1.029 Wikipedia + 5.372 báo chí; 89,05% GCC từ 7.188 ứng viên sau khi cắt 787 nút cô lập/đảo nhỏ). "
        "Tổng 29.685 cạnh theo loại thuộc 17 loại quan hệ (8.188 có hướng, 21.497 đối xứng; 26.146 cạnh đơn vô hướng, bậc TB 8,17): "
        "20.579 Sự kiện (69,3%), 7.040 Chức vụ (23,7%), 2.023 Cơ quan và 43 Địa phương (7,0%).\n"
        "Nguồn: report/sna_summary.json; data/processed/graph/nodes_person.csv & edges.csv.",
    )

    # --- SLIDE 13: Khoảng cách ngắn nhất toàn mạng ---
    sl13 = prs.slides[12]
    find_and_replace_in_slide(
        sl13,
        [
            ("Tính lại chính xác từ CSV đồ thị, bản dữ liệu 09/12/2026", "Tính chính xác bằng CSR-BFS từ CSV đồ thị, bản 20/12/2026"),
            ("1.333.679", "1.308.686"),
            ("6,37% (gồm 27.066 cạnh trực tiếp)", "6,39% (gồm 26.146 cạnh trực tiếp)"),
            ("15.954.918", "15.725.127"),
            ("76,22% (tổng ≤ 4 bước đạt 82,59%)", "76,77% (tổng ≤ 4 bước đạt 83,16%)"),
            ("3.645.088", "3.449.387"),
            ("17,41% (chỉ 0,06% từ 8 bước trở lên)", "16,84% (chỉ 0,06% từ 8 bước trở lên)"),
            ("Trung bình 3,7049 bước trên 20.933.685 cặp (liên thông 100%)",
             "Trung bình 3,6923 bước trên 20.483.200 cặp (liên thông 100%)"),
            ("Trung vị 4 bước, đường kính 11 bước; trong lõi 27-Core (66 người) chỉ 1,39 bước. Toàn mạng 100% liên thông (0 cặp ∞).",
             "Trung vị 4 bước, đường kính 11 bước; trong lõi 29-Core (47 người) chỉ 1,22 bước (đường kính 2). Toàn mạng 100% liên thông (0 cặp ∞)."),
        ],
    )
    set_notes(
        sl13,
        "Ghi chú trình bày\n"
        "Toàn bộ 6.401 nút thuộc 1 thành phần liên thông duy nhất (6.401 × 6.400 / 2 = 20.483.200 cặp), 0 cặp bất liên thông (∞). "
        "Phân bố chính xác: d=1 (26.146), d=2 (1.282.540), d=3 (7.927.923), d=4 (7.797.204), d≥5 (3.449.387), tối đa 11 bước. "
        "L chính xác = 3,6923 bước (trung vị 4, 83,16% cặp ≤ 4 bước); trong lõi 29-Core (47 lãnh đạo) chỉ 1,2229 bước (đường kính 2).\n"
        "Nguồn: report/sna_summary.json & report/eval_sna_robustness.json.",
    )

    # --- SLIDE 14: Thế giới nhỏ & Null Model (fix title overlap!) ---
    sl14 = prs.slides[13]
    find_and_replace_in_slide(
        sl14,
        [
            ("Tính chất thế giới nhỏ & kiểm định Null Model", "Tính chất thế giới nhỏ & Null Model"),
            ("Đối chiếu toàn mạng 6.471 nút, 27.066 cạnh đơn với mạng ngẫu nhiên Erdős–Rényi",
             "Đối chiếu 6.401 nút, 26.146 cạnh đơn với Erdős–Rényi & Maslov–Sneppen (30 lượt MC)"),
            ("Báo cáo SNA (sna_summary.json), bản dữ liệu 09/12/2026",
             "Báo cáo SNA & Kiểm định Null Model (eval_sna_robustness.md), bản 20/12/2026"),
            ("Đường đi ngắn hơn chuẩn ngẫu nhiên khoảng 10% (0,90×), trong khi mức phân cụm cao gấp 389,4 lần.",
             "Đường đi ngắn hơn chuẩn ngẫu nhiên 11,5% (0,88×), trong khi mức phân cụm cao gấp 396,1 lần."),
            ("3,705 bước", "3,692 bước"),
            ("4,131 bước", "4,173 bước"),
            ("0,90×", "0,88×"),
            ("0,5033", "0,5055"),
            ("0,00129", "0,00128"),
            ("389,4×", "396,1×"),
            ("σ = 434,16", "σ = 447,61"),
            ("Monte Carlo (10 lượt): ER σ = 449,98 ± 34,33; Maslov–Sneppen bảo toàn bậc σ_DP = 6,83 ± 0,17 ≫ 1 (bỏ THAM_DU_CUNG: C = 0,4261, σ = 100,34).",
             "MC (30 lượt): ER σ = 471,56 ± 55,12; Maslov–Sneppen σ_DP = 6,57 ± 0,17 ≫ 1; bỏ hết chiếu clique (Pure Dyadic): σ_DP = 1,57 ± 0,03 > 1."),
        ],
    )
    set_notes(
        sl14,
        "SLIDE 14 — Tính chất thế giới nhỏ & Kiểm định 2 mô hình Null Model + 4 chế độ cắt chiếu clique\n"
        "- Đối chiếu Erdős–Rényi lý thuyết: L = 3,692 vs 4,173 (0,88×), C = 0,5055 vs 0,00128 (396,1×) -> σ_ER = 447,61 (30 lượt MC ER: σ = 471,56 ± 55,12).\n"
        "- Kiểm soát bảo toàn chính xác dãy bậc Maslov–Sneppen (30 lượt, 52.292 phép tráo/lượt): C_DP = 0,0701 ± 0,0019, L_DP = 3,362 ± 0,006 -> σ_DP = 6,57 ± 0,17 ≫ 1 (C thực tế gấp 7,21× kỳ vọng bảo toàn bậc!).\n"
        "- Kiểm chứng 4 chế độ cắt chiếu clique (Latapy et al. 2008): A. Chỉ cấu trúc (σ_DP = 8,51); B. Bỏ THAM_DU_CUNG (σ_DP = 4,71); "
        "C. Pure Dyadic — loại BỎ TOÀN BỘ 4 loại cạnh chiếu clique (THAM_DU_CUNG, CUNG_CHUC_VU, CUNG_CO_QUAN, CUNG_DIA_PHUONG): vẫn đạt C = 0,2837, σ_DP = 1,57 ± 0,03 > 1 (giữ 15/20 Top PageRank).",
    )

    # --- SLIDE 15: PageRank (update top-6 order, scores & bar widths!) ---
    sl15 = prs.slides[14]
    find_and_replace_in_slide(
        sl15,
        [
            ("Báo cáo SNA và CSV đồ thị, bản dữ liệu 09/12/2026", "Báo cáo SNA và CSV đồ thị, bản dữ liệu 20/12/2026"),
            ("Hạng 1 theo PageRank, với 962 láng giềng trên đồ thị đơn.",
             "Hạng 1 theo PageRank, với 942 láng giềng trên đồ thị đơn."),
            ("Cùng nhân vật đứng đầu với 0,25068 trên toàn mạng (6.471 nút).",
             "Cùng nhân vật đứng đầu với 0,25043 trên toàn mạng (6.401 nút); hạng 2: Tô Lâm (0,10923)."),
            ("Thứ hạng phản ánh các quan hệ đã ghi nhận và trọng số trong dữ liệu của dự án.",
             "Thứ hạng phản ánh kết nối quan sát trên báo chí (Gini lượt nhắc = 0,8248; baochinhphu.vn 61,5%)."),
        ],
    )
    # Set exact Top-6 names, values, and proportional bar widths (max bar = 5.86 in)
    pr_rows = [
        (12, 14, 16, "Phạm Minh Chính", "0,02964", 0.02964),
        (18, 20, 22, "Lê Minh Hưng", "0,01611", 0.01611),
        (24, 26, 28, "Tô Lâm", "0,01558", 0.01558),
        (30, 32, 34, "Trần Thanh Mẫn", "0,01139", 0.01139),
        (36, 38, 40, "Trần Hồng Hà", "0,00796", 0.00796),
        (42, 44, 46, "Trần Cẩm Tú", "0,00672", 0.00672),
    ]
    max_pr = 0.02964
    for nm_idx, bar_idx, val_idx, nm, vs, vf in pr_rows:
        set_shape_text(sl15.shapes[nm_idx], nm)
        set_shape_text(sl15.shapes[val_idx], vs)
        sl15.shapes[bar_idx].width = Inches(5.86 * (vf / max_pr))
    set_notes(
        sl15,
        "Ghi chú trình bày\n"
        "PageRank vô hướng có trọng số (α = 0,85) tích lũy giai đoạn 2021–2026: "
        "1. Phạm Minh Chính (0,02964; bậc 942; Betweenness 0,25043), 2. Lê Minh Hưng (0,01611; bậc 451), 3. Tô Lâm (0,01558; bậc 608; Betweenness 0,10923), "
        "4. Trần Thanh Mẫn (0,01139; bậc 505), 5. Trần Hồng Hà (0,00796), 6. Trần Cẩm Tú (0,00672).\n"
        "Lưu ý phương pháp luận: chỉ số phản ánh kết nối hành chính quan sát qua truyền thông (Gini lượt nhắc 0,8248; baochinhphu.vn 61,5% cạnh sự kiện), không phải quyền lực chính trị tiềm ẩn.\n"
        "Nguồn: report/sna_summary.json & report/eval_sna_robustness.md.",
    )

    # --- SLIDE 16: Louvain Communities (update 55 comms, Q=0.4728, top-5 & bar widths!) ---
    sl16 = prs.slides[15]
    find_and_replace_in_slide(
        sl16,
        [
            ("Louvain phát hiện 52 cộng đồng", "Louvain phát hiện 55 cộng đồng"),
            ("Báo cáo SNA và CSV đồ thị, bản dữ liệu 09/12/2026", "Báo cáo SNA và CSV đồ thị, bản dữ liệu 20/12/2026"),
            ("Q = 0,4691", "Q = 0,4728"),
            ("Modularity của phân hoạch Louvain.", "Modularity toàn mạng; hậu sáp nhập 7/2025 tăng lên Q = 0,5564."),
            ("C0 có Phạm Minh Chính, Trần Thanh Mẫn. C1 có Tô Lâm, Trần Cẩm Tú. C2 có Lê Minh Hưng, Phạm Gia Túc.",
             "C5–C9 tách rõ các cụm địa phương: TP.HCM (388), Hà Nội (288), Ngoại giao/Bộ ngành (260), Đồng Tháp–Tây Ninh (255), Cà Mau–Cần Thơ (236)."),
        ],
    )
    comm_rows = [
        (14, 16, 18, "C0   Quốc hội (Trần Thanh Mẫn)", "634", 634),
        (20, 22, 24, "C1   CP & Bộ (L.M. Hưng, Tô Lâm)", "618", 618),
        (26, 28, 30, "C2   Đảng TW & QĐ–CA (P.V. Giang)", "453", 453),
        (32, 34, 36, "C3   Đảng TW & Công an (N.P. Trọng)", "429", 429),
        (38, 40, 42, "C4   CP & Bộ ngành (Phạm Minh Chính)", "424", 424),
    ]
    max_c = 634
    for nm_idx, bar_idx, val_idx, nm, vs, vf in comm_rows:
        set_shape_text(sl16.shapes[nm_idx], nm)
        set_shape_text(sl16.shapes[val_idx], vs)
        sl16.shapes[bar_idx].width = Inches(4.95 * (vf / max_c))
    set_notes(
        sl16,
        "Ghi chú trình bày\n"
        "Thuật toán Louvain có trọng số (γ = 1,0, seed=42) phát hiện 55 cộng đồng với Modularity Q = 0,4728 (tăng +0,0987 từ 0,4577 trước sáp nhập 7/2025 lên 0,5564 hậu sáp nhập). "
        "5 cụm lớn nhất là các khối trung ương (C0: Quốc hội 634; C1: Chính phủ & Bộ ngành — Lê Minh Hưng, Tô Lâm 618; C2: Đảng TW & QĐ–CA 453; C3: Đảng TW & Công an 429; C4: Chính phủ — Phạm Minh Chính 424), "
        "tiếp theo là các cụm địa phương rõ nét (TP.HCM 388, Hà Nội 288, Đồng Tháp–Tây Ninh 255, Cà Mau–Cần Thơ 236).\n"
        "Nguồn: report/sna_summary.json & report/eval_sna_robustness.md.",
    )

    # --- SLIDE 17: k-Core (29-Core, 47 nodes, 840 edges, replace image!) ---
    sl17 = prs.slides[16]
    find_and_replace_in_slide(
        sl17,
        [
            ("Hạt nhân sâu nhất có 66 người", "Hạt nhân sâu nhất có 47 người"),
            ("Báo cáo SNA và CSV đồ thị, bản dữ liệu 09/12/2026", "Báo cáo SNA và CSV đồ thị, bản dữ liệu 20/12/2026"),
            ("kmax = 27", "kmax = 29"),
            ("Mỗi người có ít nhất 27 láng giềng ngay trong lõi.",
             "Mỗi người có ít nhất 29 láng giềng ngay trong lõi (L = 1,22 bước; đường kính 2)."),
            ("1.305 cặp liên kết", "840 cặp liên kết"),
            ("Trong đồ thị con gồm 66 thành viên của 27-core.",
             "Mật độ nội lõi 77,71% (840/1.081 cặp) trong đồ thị con 47 thành viên 29-core."),
        ],
    )
    # Remove old 27-core graphic shape [6] and insert clean 29-Core PNG preserving aspect ratio
    old_img_grp = sl17.shapes[6]
    old_img_grp._element.getparent().remove(old_img_grp._element)
    sl17.shapes.add_picture(str(FIG_DIR / "kcore_29_network_vi.png"), Inches(1.02), Inches(2.68), width=Inches(11.15))
    set_notes(
        sl17,
        "Ghi chú trình bày\n"
        "Phân rã k-Core đệ quy bóc tách ra lõi sâu nhất k_max = 29 gồm đúng 47 lãnh đạo trung tâm (0,73% tổng số nút) chia sẻ tới 840/1.081 liên kết nội lõi "
        "(mật độ 77,71%, gấp 1.340 lần mật độ tầng ngoại vi 0,058%), khoảng cách trung bình chỉ 1,22 bước và đường kính bằng 2 — nắm giữ 21,62% tổng PageRank toàn mạng.\n"
        "Nguồn: report/sna_summary.json & report/eval_sociological_temporal.md.",
    )

    # --- ORIGINAL SLIDE 18 (Qwen2.5 SLM — fix title overlap!) ---
    sl18 = prs.slides[17]
    find_and_replace_in_slide(
        sl18,
        [
            ("Mô hình ngôn ngữ nhỏ Qwen2.5 (3B & 7B ≤ 9B)", "Mô hình ngôn ngữ nhỏ Qwen2.5 (≤ 9B)"),
            ("Chạy cục bộ Qwen2.5-3B (Q4_K_M ~1,9 GB, ~1–2s) & Qwen2.5-7B qua Ollama",
             "Chạy cục bộ Qwen2.5-3B (Q4_K_M ~1,9 GB, 1,1s) & Qwen2.5-7B (5,3s) qua Ollama"),
            ("7,61 tỷ", "3B / 7,6B"),
        ],
    )

    # --- ORIGINAL SLIDE 21 (Demo 2-hop) ---
    sl21 = prs.slides[20]
    find_and_replace_in_slide(
        sl21,
        [
            ("Ca truy vấn trên đồ thị liên thông 6.471 nút và 30.302 cạnh",
             "Minh họa suy luận nhiều bước trên đồ thị liên thông 6.401 nút và 29.685 cạnh"),
            ("Báo cáo đánh giá Hybrid GraphRAG (eval_graphrag_comparison.md), bản 6.471 nút",
             "Báo cáo Hybrid GraphRAG (eval_graphrag_comparison.md), bản sạch 6.401 nút · 17.847 vectors"),
        ],
    )
    set_notes(
        sl21,
        "[LỜI DẪN — ~35s]\n"
        "Minh họa cơ chế suy luận nhiều bước (2-hop) và khôi phục cạnh gốc kèm bằng chứng trên hệ thống GraphRAG (bản đồ thị sạch 6.401 nút, 29.685 cạnh, 17.847 vectors).\n"
        "• Trên ca minh họa 2-hop qua cầu nối Tổng Bí thư Tô Lâm, hệ thống tự động tra lại loại quan hệ, chiều tác nhân, ngày và câu báo gốc cho từng hop.\n"
        "• Lưu ý cập nhật trên bản đồ thị sạch 20/12/2026: Lê Minh Hưng và Trần Hồng Hà còn có thêm cạnh trực tiếp 1-hop (BAO_CAO_DE_XUAT ngày 15/11/2025, hoàn thành trong 1,50s); "
        "khi demo 2-hop trực tiếp trên Web App có thể hỏi cặp 'Chủ tịch UBND tỉnh Cao Bằng – Chủ tịch UBND tỉnh Cà Mau' (2-hop qua Thủ tướng Phạm Minh Chính).",
    )

    # --- ORIGINAL SLIDES 22, 23, 24 (Web App tabs) ---
    for s_idx in (21, 22, 23):
        find_and_replace_in_slide(
            prs.slides[s_idx],
            [
                ("6.471 nút và 30.302 cạnh", "6.401 nút và 29.685 cạnh"),
                ("6.471 nút (Graph Nexus WebGL)", "6.401 nút (Graph Nexus WebGL)"),
                ("6.471 nút · 30.302 cạnh · 18.375 vectors", "6.401 nút · 29.685 cạnh · 17.847 vectors"),
                ("6.471 nút · 30.302 cạnh · Graph Nexus 1.0", "6.401 nút · 29.685 cạnh · Graph Nexus 1.0"),
            ],
        )

    def _fit_picture_in_box(slide, img_path: Path, box_l: float, box_t: float, box_w: float, box_h: float):
        pic = slide.shapes.add_picture(str(img_path), Inches(box_l), Inches(box_t), width=Inches(box_w))
        if pic.height > Inches(box_h):
            sc = Inches(box_h) / pic.height
            pic.height = Inches(box_h)
            pic.width = int(pic.width * sc)
        pic.left = int(Inches(box_l) + (Inches(box_w) - pic.width) / 2)
        pic.top = int(Inches(box_t) + (Inches(box_h) - pic.height) / 2)
        return pic

    # Replace Slide 23 (now Slide 25): Tab 1 Overview fresh screenshot
    sl_ov = prs.slides[22]
    for sh in list(sl_ov.shapes):
        if sh.left.inches < 2.0 and sh.top.inches > 2.3 and sh.width.inches > 10.0 and sh.height.inches > 6.0:
            sh._element.getparent().remove(sh._element)
            break
    if (FIG_DIR / "app_overview.png").exists():
        _fit_picture_in_box(sl_ov, FIG_DIR / "app_overview.png", 1.01, 2.78, 12.45, 7.15)

    # Replace Slide 24 (now Slide 26): Stack fresh Tab 2 Profile (top) + Tab 4 Simulator (bottom)
    sl_ps = prs.slides[23]
    for sh in list(sl_ps.shapes):
        if sh.left.inches < 2.0 and sh.top.inches > 2.3 and sh.width.inches > 10.0 and sh.height.inches > 6.0:
            sh._element.getparent().remove(sh._element)
            break
    if (FIG_DIR / "app_profile.png").exists() and (FIG_DIR / "app_simulator.png").exists():
        _fit_picture_in_box(sl_ps, FIG_DIR / "app_profile.png", 1.01, 2.66, 12.45, 3.68)
        _fit_picture_in_box(sl_ps, FIG_DIR / "app_simulator.png", 1.01, 6.50, 12.45, 3.68)
    elif (FIG_DIR / "app_profile.png").exists():
        _fit_picture_in_box(sl_ps, FIG_DIR / "app_profile.png", 1.01, 2.75, 12.45, 7.20)

    # Optionally replace Slide 22 (now Slide 24) Tab 3 Chat when a fresh app_chat.png (>210 KB or explicitly refreshed) exists
    sl_ch = prs.slides[21]
    chat_fresh = FIG_DIR / "app_chat_fresh.png"
    if chat_fresh.exists():
        for sh in list(sl_ch.shapes):
            if sh.left.inches < 2.0 and sh.top.inches > 2.3 and sh.width.inches > 10.0 and sh.height.inches > 6.0:
                sh._element.getparent().remove(sh._element)
                break
        _fit_picture_in_box(sl_ch, chat_fresh, 1.01, 2.78, 12.45, 7.25)
    set_notes(
        prs.slides[21],
        "[LỜI DẪN — ~40s]\n"
        "Đây là ảnh chụp giao diện Tab 3 — Trợ lý Hỏi đáp GraphRAG (hệ thống đã nâng cấp lên đồ thị sạch 6.401 nút, 29.685 cạnh và 17.847 vectors):\n"
        "• Bên trái là khung chat: câu trả lời của qwen2.5:3b (hoặc 7B) được gắn bằng chứng báo chí gốc, chống ảo giác và tự động đồng bộ tên bộ ngành sau sáp nhập 2025.\n"
        "• Bên phải là đồ thị đường đi suy luận dựng bằng Graph Nexus WebGL: hai nút nguồn/đích tô cam, nút trung gian tô xanh; hỗ trợ đổi bố cục Organic/Sequential, chế độ 3D và xem câu lệnh Cypher.\n"
        "• Khi demo trực tiếp: thử ngay câu 'mối quan hệ chủ tịch tỉnh Cao Bằng với chủ tịch tỉnh Cà Mau' để minh họa liên kết 2-hop qua Thủ tướng Phạm Minh Chính.",
    )
    set_notes(
        prs.slides[22],
        "[LỜI DẪN — ~35s]\n"
        "Tab 1 là Bảng điều khiển Toàn cảnh Mạng lưới (SNA) trực quan hóa toàn bộ kết quả 6.401 nút, 29.685 cạnh, 17.847 vectors:\n"
        "• Thanh trạng thái hiển thị chính xác chế độ Dual-Backend (Neo4j Bolt hoặc NetworkX RAM) và SLM qwen2.5:3b Online.\n"
        "• Bảng Thế giới nhỏ 3 cột đối chiếu Đồ thị thực vs Erdős–Rényi MC (σ = 471,56) vs Maslov–Sneppen DP (σ_DP = 6,57 ≫ 1), biểu đồ 17 loại quan hệ và phân rã k-Core đến k_max = 29 (47 lãnh đạo).",
    )

    # --- ORIGINAL SLIDE 25 (Kết quả thử nghiệm hỏi đáp) ---
    sl25 = prs.slides[24]
    find_and_replace_in_slide(
        sl25,
        [
            ("Bộ ViGov-GraphRAG-200 (200 câu, 5 nhóm) & kiểm thử SLM trên đồ thị 6.471 nút",
             "Bộ ViGov-GraphRAG-200 (200 câu mù nhãn, 5 nhóm) & kiểm thử SLM trên đồ thị 6.401 nút"),
            ("0% (R@5: 24,4%)", "0% (R@5: 22,2%)"),
            ("100% (R@5: 85,6%)", "100% (R@5: 92,2% · SubR 93,4%)"),
            ("37,3 ms (Vec)", "92,2 ms (Vec)"),
            ("30,3 ms (Hybrid)", "48,5 ms (Hybrid · MRR 0,813)"),
            ("98,8% Evid · 90% Guardrail", "98,1% Evid · 100% Guardrail (40/40)"),
            ("100% Grounding · 2,1s (3B)", "100% Ent. Grd · 2,0s (3B)"),
            ("15/15 câu dữ kiện đạt bộ chấm tự động",
             "15/15 (mẫu cấu trúc) · 14/15 trên cả Qwen2.5-3B & 7B"),
            ("Qwen2.5-7B đạt 15/15 (trung vị 4,5s). Ablation 200 câu: Vector 24,4% → Bỏ Router 76,9% → Graph-Only 83,1% → Full Hybrid 85,6%.",
             "Qwen2.5-3B: 14/15 (1,1s, 2,16 GB VRAM); Qwen2.5-7B: 14/15 (5,3s). Ablation 200 câu: Vector 22,2% → Bỏ Router 86,6% → Graph-Only 90,3% → Full Hybrid 92,2% (P@5: 67,0%)."),
        ],
    )
    set_notes(
        sl25,
        "SLIDE 25 — Kết quả thử nghiệm hỏi đáp mù nhãn ViGov-GraphRAG-200 & Bộ kiểm thử SLM\n"
        "1. ViGov-GraphRAG-200 (200 câu mù nhãn, không rò rỉ tên nhóm, tách Strict Top-5 R@5 vs Subgraph Recall, đo trễ sau warm-up):\n"
        "   - Vector-Only Top-5: Strict R@5 = 22,19% (SubR 26,87%, P@5 5,88%, MRR 0,144), 0/40 chặn ngoài miền, trễ 92,2 ms.\n"
        "   - Hybrid bỏ Router & Guardrail: R@5 = 86,56% (SubR 89,06%, P@5 41,46%, MRR 0,745), 0/40 chặn ngoài miền.\n"
        "   - Graph-Only (bỏ Vector): R@5 = 90,31% (SubR 92,81%), nhưng độ phủ bằng chứng tụt xuống 85,0% và Cat 4 còn 67,5%.\n"
        "   - Full Hybrid GraphRAG: R@5 = 92,19%, Subgraph Recall = 93,44%, P@5 = 66,96%, MRR = 0,813, Phủ bằng chứng 98,1%, Chặn Guardrail 100% (40/40), trễ 48,5 ms.\n"
        "2. Bộ 10 câu Multi-hop SLM (qwen2.5:3b): 10/10 đường đi cấu trúc, 100% Entity Grounding (20/20), 62,5% Date Grounding (5/8), trễ 2,0s.\n"
        "3. Bộ 15 câu lịch sử nhiệm kỳ: Mẫu cấu trúc 15/15 (0,05s); Qwen2.5-3B 14/15 (1,1s, 2,16 GB VRAM); Qwen2.5-7B 14/15 (5,3s, 2,30 GB VRAM).",
    )

    # --- ORIGINAL SLIDE 26 (Expanded benchmarks chart + text) ---
    sl26 = prs.slides[25]
    # Replace old Picture 4 with newly generated expanded_benchmarks_vi.png
    for sh in list(sl26.shapes):
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            left, top, w = sh.left, sh.top, sh.width
            sh._element.getparent().remove(sh._element)
            pic = sl26.shapes.add_picture(str(FIG_DIR / "expanded_benchmarks_vi.png"), left, top, width=w)
            if pic.height > Inches(5.70):
                sc = Inches(5.70) / pic.height
                pic.height = Inches(5.70)
                pic.width = int(pic.width * sc)
                pic.left = int(left + (w - pic.width) / 2)
            break
    find_and_replace_in_slide(
        sl26,
        [
            ("• ViGov-EventBench-600 (30 đầu báo, 1.972 câu/s): F1 = 98,64%, chặn 80/80 mẫu âm tính (100%); Test bài độc lập F1 = 98,59%; Báo ngoài CP F1 = 99,56%.",
             "• ViGov-EventBench-600 (28 đầu báo, 606 câu/s): F1 = 98,83% (Human-Gold 78: 98,68%), chặn 80/80 âm tính (28 mẫu khó); Test độc lập 98,88%; Báo ngoài CP 99,56%."),
            ("• ViGov-GraphRAG-200 (5 nhóm × 40 câu): Full Hybrid nâng Recall@5 từ 24,4% (Vector) lên 85,6%, phủ bằng chứng 98,8% (+13,2% so với Graph-Only), chặn Guardrail 90%.",
             "• ViGov-GraphRAG-200 (mù nhãn, 5×40 câu): Full Hybrid nâng Strict R@5 từ 22,2% lên 92,2% (SubR 93,4%), phủ bằng chứng 98,1% (+13,1% vs Graph-Only), chặn Guardrail 100%."),
            ("Báo cáo eval_event_benchmark_600.md, eval_graphrag_200.md & eval_sna_robustness.md (19/12/2026)",
             "Báo cáo eval_event_benchmark_600.md, eval_graphrag_200.md & eval_sna_robustness.md (20/12/2026)"),
        ],
    )
    # Add clean bottom divider + slide number box to original Slide 26 (will become Slide 28)
    line26 = sl26.shapes.add_shape(1, Inches(1.01), Inches(10.50), Inches(17.98), Inches(0.012))
    line26.fill.solid()
    line26.fill.fore_color.rgb = RGBColor(0xD8, 0xDC, 0xE2)
    line26.line.fill.background()
    tb_num26 = sl26.shapes.add_textbox(Inches(18.15), Inches(10.58), Inches(0.82), Inches(0.34))
    p_n26 = tb_num26.text_frame.paragraphs[0]
    p_n26.alignment = PP_ALIGN.RIGHT
    r_n26 = p_n26.add_run()
    r_n26.text = "28"
    r_n26.font.name = "Arial"
    r_n26.font.size = Pt(15)
    r_n26.font.bold = True
    r_n26.font.color.rgb = RGBColor(0x14, 0x19, 0x23)
    set_notes(
        sl26,
        "SLIDE 28 — Biểu đồ Tổng hợp Thực nghiệm Mở rộng & Ablation (bản siết chặt mù nhãn)\n"
        "- Biểu đồ A (trái): ViGov-EventBench-600 đạt F1 = 98,83% toàn bộ, 98,68% trên 78 câu Human-Gold thuần, 98,88% trên 211 câu Test bài độc lập, 99,56% báo ngoài CP, 98,99% 100 câu lỗ hổng cú pháp; "
        "bỏ Title-Coref rơi xuống 82,88% và bỏ Gazetteer còn 21,92%.\n"
        "- Biểu đồ B (phải): ViGov-GraphRAG-200 mù nhãn chứng minh 3 trụ cột không thể tách rời: Đồ thị nâng Strict R@5 gấp 4,15× Vector-Only (92,2% vs 22,2%); "
        "Router & Guardrail nâng chặn truy vấn ngoài miền/thực thể giả lên 100% (40/40); Vector Store nâng phủ bằng chứng từ 85,0% lên 98,1%.",
    )

    # --- ORIGINAL SLIDE 27 (Kết luận) ---
    sl27 = prs.slides[26]
    find_and_replace_in_slide(
        sl27,
        [
            ("25.247 bài báo tạo đồ thị liên thông 100% gồm 6.471 chính trị gia và 30.302 cạnh (0 nút cô lập).",
             "25.247 bài báo tạo đồ thị liên thông 100% gồm 6.401 chính trị gia và 29.685 cạnh (0 nút cô lập; 0% nghịch lý 2 chiều)."),
            ("L = 3,705, σ_ER = 434,16 (Maslov–Sneppen σ_DP = 6,83 ≫ 1), 52 cụm Louvain (Q = 0,4691), lõi 27-Core (66 người).",
             "L = 3,692, σ_ER = 447,61 (σ_DP = 6,57; Pure Dyadic 1,57), 55 cụm Louvain (Q = 0,4728 → 0,5564 hậu 7/2025), 29-Core (47 người, 77,7%), Liaison 34,2%."),
            ("Hybrid GraphRAG đạt 85,6% Recall@5 trên 200 câu (Vector: 24,4%), 100% Grounding, tích hợp Graph Nexus WebGL/WASM.",
             "Hybrid GraphRAG đạt 92,2% Strict R@5 (Vector: 22,2%), 100% Guardrail, 14/15 trên Qwen2.5-3B/7B, tích hợp Graph Nexus WebGL/WASM."),
            ("Độ phủ báo chí nghiêng về khối TW (Gini lượt nhắc = 0,824); 784 nút cô lập cần thêm báo tỉnh để nối lại. Hướng tới mở rộng gán nhãn Recall đa người chấm trên toàn bài báo.",
             "Độ phủ báo chí nghiêng về khối TW (Gini = 0,825; baochinhphu.vn 61,5% — 'sân khấu trước' Goffman); 787 nút cô lập cần thêm báo tỉnh. Hướng tới gán nhãn Recall đa người chấm và ràng buộc trích ngày SLM."),
        ],
    )
    set_notes(
        sl27,
        "[LỜI DẪN — ~45s]\n"
        "Tóm lại, nhóm đã hoàn thành trọn vẹn và nâng cấp chặt chẽ toàn bộ Đề tài 19:\n"
        "• Dữ liệu & Trích xuất: Từ 25.247 bài báo dựng đồ thị liên thông 100% gồm 6.401 chính trị gia và 29.685 cạnh (0 nút cô lập, 0% nghịch lý hai chiều, Precision 95,2%, EventBench-600 F1 = 98,83%).\n"
        "• Phân tích mạng, Thời gian & Xã hội học: Chứng minh Thế giới nhỏ qua 3 lớp kiểm soát (σ_ER = 447,61; σ_DP = 6,57; Pure Dyadic 1,57 > 1), theo dõi 3 pha biến động 2021–2026 (Q hậu sáp nhập tăng lên 0,5564) "
        "và định lượng cấu trúc xã hội học (Lõi–Ngoại vi 1.340×, môi giới Liaison 34,2%, luân chuyển cán bộ chiếm 51,1% lõi 29-Core).\n"
        "• Ứng dụng: Hybrid GraphRAG đạt 92,2% Strict R@5, 100% Guardrail, 14/15 trên cả Qwen2.5-3B (1,1s) & 7B (5,3s) với 90/90 test pytest vượt qua.",
    )

    # --- ORIGINAL SLIDE 28 (Nguồn số liệu và tài liệu tham khảo) ---
    sl28 = prs.slides[27]
    find_and_replace_in_slide(
        sl28,
        [
            ("Ngữ liệu và bản đồ thị 09/12/2026", "Ngữ liệu và bản đồ thị 20/12/2026"),
            ("ViGov-EventBench-600 (600 câu, 30 báo), 150 câu NER & 104 cạnh (AC1 = 0,84).",
             "ViGov-EventBench-600 (600 câu, 28 báo), 150 câu NER (Exact ORG 90%) & 104 cạnh (AC1 = 0,81)."),
            ("ViGov-GraphRAG-200 (200 câu, 4 kiến trúc), SLM 10+15 câu & Null-Model SNA.",
             "ViGov-GraphRAG-200 (200 câu mù nhãn), SLM 10+15 câu, Null-Model, Thời gian & Xã hội học (90 test pytest)."),
            ("Chỉ số thế giới nhỏ", "Thế giới nhỏ & Maslov–Sneppen (2002), Latapy (2008)"),
            ("Phân cụm Louvain", "Louvain, Borgatti–Everett (2000), Burt (1992), Gould–Fernandez (1989)"),
            ("Thông số Qwen2.5-3B-Instruct & Graph Nexus 1.0",
             "Qwen2.5-3B/7B-Instruct, Krackhardt (1988), Goffman (1959) & Graph Nexus 1.0"),
        ],
    )

    # =========================================================================
    # ADD 2 NEW MATCHING-DESIGN SLIDES & MOVE THEM RIGHT AFTER SLIDE 17 (idx 17 & 18)
    # =========================================================================
    add_standard_chart_slide(
        prs,
        kicker="02 / PHÂN TÍCH MẠNG THEO THỜI GIAN",
        title="Tiến hóa mạng lưới giai đoạn 2021–2026",
        subtitle="Theo dõi 4 giai đoạn thể chế, 5 lát cắt sự kiện hàng năm và quỹ đạo chuyển giao lãnh đạo chủ chốt",
        img_path=FIG_DIR / "sna_temporal_evolution_vi.png",
        bullets=[
            "• 3 pha quản trị tách biệt: 2024 chuyển giao & kỷ luật (MIEN_NHIEM ×4, KY_LUAT đỉnh 150, r = −0,137) → 2025 NQ 18 & sáp nhập 63→34 tỉnh (BO_NHIEM ×3,5, DIEU_DONG ×6,1) → 2026 củng cố hậu sáp nhập (Q: 0,4577 → 0,5564; PHOI_HOP ×5,3).",
            "• Luân chuyển đỉnh lãnh đạo: Tỷ lệ giữ vị trí Top-20 PageRank giảm từ 16/20 (2023→2024) xuống 9/20 (2024→2025) và 7/20 (2025→2026), khớp sát chuyển giao nhân sự thực tế (Lê Minh Hưng #15→#1, Trần Thanh Mẫn #16→#2).",
        ],
        footer="Báo cáo phân tích dọc đa mốc (stats/sociological_temporal_analysis.py · eval_sociological_temporal.md, 20/12/2026)",
        notes_text=(
            "SLIDE 18 (MỚI) — Phân tích tiến hóa mạng theo thời gian (2021–2026) (~50s)\n"
            "• Biểu đồ A: Chỉ ra 3 chế độ sự kiện rõ nét khớp lịch sử thể chế Việt Nam — đỉnh kỷ luật/miễn nhiệm năm 2024 (MIEN_NHIEM 11→47, KY_LUAT 150), "
            "cơn sóng bổ nhiệm/điều động năm 2025 theo NQ 18 và sáp nhập 1/7/2025 (BO_NHIEM 669, DIEU_DONG 276), và bùng nổ phối hợp/đề xuất hậu sáp nhập năm 2026 (PHOI_HOP 651, BAO_CAO_DE_XUAT 729).\n"
            "• Biểu đồ B: Qua 4 giai đoạn thể chế, Modularity Q tạm hạ năm 2024 (0,473) do điều hành tập trung rồi nhảy vọt lên 0,546 (cắt nhị phân 1/7/2025: 0,4577 → 0,5564, +0,0987) cùng độ phân cụm C tăng lên 0,510.\n"
            "• Biểu đồ C: Quỹ đạo xếp hạng PageRank theo năm phản ánh tức thời sự thăng hạng của Trần Thanh Mẫn, Tô Lâm, Lê Minh Hưng và sự rời nhóm đỉnh của Nguyễn Phú Trọng, Vương Đình Huệ sau giữa 2024."
        ),
    )

    add_standard_chart_slide(
        prs,
        kicker="02 / XÃ HỘI HỌC MẠNG ĐỊNH LƯỢNG",
        title="Diễn giải ý nghĩa xã hội học & cấu trúc thể chế",
        subtitle="Phân tầng Lõi–Ngoại vi Borgatti–Everett, Lỗ hổng cấu trúc Burt, Môi giới Gould–Fernandez & Krackhardt E–I",
        img_path=FIG_DIR / "sna_sociological_structure_vi.png",
        bullets=[
            "• Cố kết tinh hoa & thứ bậc Weber: Chênh lệch mật độ Lõi (29-Core: 77,7%) / Ngoại vi (0,058%) gấp 1.340×; phi-đồng đẳng bậc (r = −0,198 dyadic); môi giới Liaison (34,2%) áp đảo trên 206.526 bộ ba mở; Trần Cẩm Tú có Burt Constraint thấp thứ 2 toàn mạng (0,0063).",
            "• Tích hợp 2 tầng & tầm với kỷ luật: Đảng TW mở liên ngành cao nhất (EI = +0,62), khắc phục địa phương hóa (TW–ĐP EI = −0,44) bằng luân chuyển cán bộ (51,1% lõi 29-Core; 56,0% Top-50 PR); 216 cá nhân bị KY_LUAT có bậc TB cao hơn 52,6% (12,25 vs 8,03).",
        ],
        footer="Báo cáo Xã hội học mạng (Borgatti–Everett 2000; Burt 1992; Gould–Fernandez 1989; Krackhardt 1988; Goffman 1959)",
        notes_text=(
            "SLIDE 19 (MỚI) — Diễn giải ý nghĩa xã hội học định lượng (~55s)\n"
            "1. Cố kết Lõi–Ngoại vi (Borgatti–Everett & Coleman): 47 lãnh đạo trong 29-Core (0,73% nút) nắm 21,62% PageRank với mật độ nội lõi 77,71% (gấp 1.340× ngoại vi 0,058%) — phản ánh nguyên tắc lãnh đạo tập thể kết hợp tia chỉ đạo dọc.\n"
            "2. Thứ bậc Weber & Môi giới (Newman, Burt, Gould–Fernandez): Mạng phi-đồng đẳng bậc rõ rệt (r = -0,1982 trên cạnh dyadic thuần). Độ chênh tự chủ Burt đạt 25,5× (ràng buộc trung vị 0,0155 ở Lõi vs 0,3958 ở Ngoại vi). "
            "Liaison (34,2%) dẫn đầu 206.526 bộ ba môi giới mở, phân hóa siêu cầu nối liên nhánh (Phạm Minh Chính, Tô Lâm, Lê Minh Hưng, Trần Thanh Mẫn) với người gác cổng chuyên ngành (Vương Đình Huệ, Phan Văn Giang — Gatekeeper).\n"
            "3. Đồng nhất thể chế 2 tầng & Luân chuyển cán bộ (Krackhardt E–I): Đảng TW là hạt nhân tích hợp liên khối (EI = +0,62), trong khi ranh giới TW–Địa phương có tính địa phương hóa cao (EI = -0,44) được kết nối bằng điều động dọc và luân chuyển cán bộ (51,1% trong 29-Core).\n"
            "4. Tầm với kỷ luật & 'Sân khấu trước' (Goffman): 216 cá nhân bị KY_LUAT có bậc TB cao hơn 52,6% (12,25 vs 8,03, gồm 3 người trong 29-Core); đồng thời Gini báo chí 0,825 nhắc rằng mạng báo chí phản ánh quản trị công khai ('front-stage')."
        ),
    )

    # Move the two newly appended slides (currently indices 29 and 30) right after Slide 17 (indices 17 and 18)
    move_slide(prs, 29, 17)
    move_slide(prs, 30, 18)

    # Clean sequential slide numbering across all 31 slides
    renumber_slides(prs)

    prs.save(str(SRC_PPTX))
    shutil.copy2(SRC_PPTX, DUP_PPTX)
    print(f"SUCCESS! Saved updated 31-slide deck to {SRC_PPTX} and {DUP_PPTX} ({SRC_PPTX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
