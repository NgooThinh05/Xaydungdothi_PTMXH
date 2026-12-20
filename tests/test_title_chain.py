"""Kiểm thử bộ phân tích chuỗi chức danh (extraction/title_chain.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction"))
from title_chain import extract_giu  # noqa: E402


def triples(sentence, persons=(), context=()):
    return {(e["agent"], e["role"], e["target"]) for e in extract_giu(sentence, persons, context)}


def test_chain_before_name_shares_province():
    got = triples("Phó Bí thư Tỉnh ủy, Chủ tịch HĐND tỉnh Phú Thọ Bùi Đức Hinh nhấn mạnh, việc triển khai ...")
    assert got == {("Bùi Đức Hinh", "Phó Bí thư", "Tỉnh ủy Phú Thọ"),
                   ("Bùi Đức Hinh", "Chủ tịch", "HĐND tỉnh Phú Thọ")}


def test_chain_after_name_with_term_filler():
    got = triples("Ông Mai Sơn, Ủy viên Ban Thường vụ Tỉnh ủy Bắc Giang nhiệm kỳ 2020 - 2025, "
                  "Phó Chủ tịch Thường trực Ủy ban nhân dân tỉnh Bắc Giang nhiệm kỳ 2021 - 2026.")
    assert got == {("Mai Sơn", "Ủy viên Ban Thường vụ", "Tỉnh ủy Bắc Giang"),
                   ("Mai Sơn", "Phó Chủ tịch Thường trực", "Ủy ban nhân dân tỉnh Bắc Giang")}


def test_lowercase_title_and_unknown_org():
    assert triples("Chị Tô Thị Tuyết Ngân, Phó Bí thư Tỉnh đoàn Khánh Hòa cho rằng: “Thanh thiếu niên ...") == \
        {("Tô Thị Tuyết Ngân", "Phó Bí thư", "Tỉnh đoàn Khánh Hòa")}
    assert triples("Sáng 24/9, Phó bí thư Thường trực Thành ủy Hà Nội Nguyễn Trọng Đông chủ trì hội nghị.") == \
        {("Nguyễn Trọng Đông", "Phó Bí thư Thường trực", "Thành ủy Hà Nội")}


def test_parenthesis_and_former():
    got = triples("HĐXX tuyên phạt bị cáo Nguyễn Bá Hoan (SN 1967, cựu Thứ trưởng Bộ Lao động - Thương binh và "
                  "Xã hội) mức án 12 năm tù.")
    assert got == {("Nguyễn Bá Hoan", "Thứ trưởng (nguyên)", "Bộ Lao động - Thương binh và Xã hội")}


def test_abbreviated_org_names():
    assert triples("Bộ trưởng Công Thương Lê Mạnh Hùng cho biết chương trình sẽ tiếp tục.") == \
        {("Lê Mạnh Hùng", "Bộ trưởng", "Bộ Công Thương")}
    assert ("Lê Minh Hưng", "Trưởng Ban", "Ban Tổ chức Trung ương") in triples(
        "Tham dự có các đồng chí: Lê Minh Hưng, Trưởng Ban Tổ chức Trung ương; Phạm Gia Túc, "
        "Chánh Văn phòng Trung ương Đảng.")


def test_list_does_not_leak_title_to_previous_person():
    got = triples("Tham dự có Thủ tướng Phạm Minh Chính, Chủ tịch Quốc hội Trần Thanh Mẫn.")
    assert got == {("Phạm Minh Chính", "Thủ tướng", "Chính phủ"),
                   ("Trần Thanh Mẫn", "Chủ tịch Quốc hội", "Quốc hội")}


def test_plural_title():
    got = triples("Thành phố hiện có 3 Phó bí thư gồm các ông Nguyễn Văn Phong, Nguyễn Ngọc Tuấn và Trần Sỹ Thanh.")
    assert {a for a, _, _ in got} == {"Nguyễn Văn Phong", "Nguyễn Ngọc Tuấn", "Trần Sỹ Thanh"}
    assert all(t == "Thành ủy" for _, _, t in got)


def test_pronoun_history_uses_context_person():
    ctx = ["Tân Chủ tịch UBND tỉnh Cao Bằng Lê Hải Hòa quê ở huyện Đô Lương, tỉnh Nghệ An."]
    got = triples("Trước đó, ông từng kinh qua nhiều vị trí như Chánh Văn phòng UBND tỉnh, Phó chủ tịch UBND tỉnh "
                  "và Bí thư Thành ủy Cao Bằng.", context=ctx)
    assert got == {("Lê Hải Hòa", "Chánh Văn phòng (nguyên)", "Văn phòng UBND tỉnh Cao Bằng"),
                   ("Lê Hải Hòa", "Phó Chủ tịch (nguyên)", "UBND tỉnh Cao Bằng"),
                   ("Lê Hải Hòa", "Bí thư (nguyên)", "Thành ủy Cao Bằng")}


def test_named_history_with_years():
    got = triples("Ông Vũ Hải Quang từng công tác tại Tổng cục An ninh - Bộ Công an (1992-1998); Phó Tổng Giám đốc "
                  "Tổng công ty Emico (1998-2014); Giám đốc Trung tâm kỹ thuật Phát thanh Truyền hình (từ 2014).")
    assert got == {("Vũ Hải Quang", "Phó Tổng Giám đốc (nguyên)", "Tổng công ty Emico"),
                   ("Vũ Hải Quang", "Giám đốc", "Trung tâm kỹ thuật Phát thanh Truyền hình")}


def test_foreign_and_place_names_are_not_agents():
    assert triples("Thủ tướng Lawrence Wong khẳng định Việt Nam luôn là đối tác quan trọng.",
                   persons=["Lawrence Wong"]) == set()
    got = triples("Tổng Bí thư, Chủ tịch nước Tô Lâm và Thủ tướng Vương quốc Thái Lan Anutin Charnvirakul ấn nút.")
    assert {a for a, _, _ in got} == {"Tô Lâm"}
    # tên người trùng địa danh vẫn được giữ
    assert triples("Phó Thủ tướng Thường trực Chính phủ Nguyễn Hòa Bình cho biết.") == \
        {("Nguyễn Hòa Bình", "Phó Thủ tướng Thường trực", "Chính phủ")}


def test_org_stops_before_verb_and_dotted_province():
    got = triples("Ông Nguyễn Tiến Hưng, Phó chủ tịch Ủy ban MTTQ Việt Nam TP.Hà Nội, Bí thư Thành đoàn Hà Nội.")
    assert got == {("Nguyễn Tiến Hưng", "Phó Chủ tịch", "Ủy ban MTTQ Việt Nam TP.Hà Nội"),
                   ("Nguyễn Tiến Hưng", "Bí thư", "Thành đoàn Hà Nội")}
    got = triples("Đồng chí Nguyễn Phước Lộc, Phó bí thư Thành ủy, Chủ tịch Ủy ban Mặt trận Tổ quốc Việt Nam "
                  "TP Hồ Chí Minh dự và chủ trì chương trình.")
    assert ("Nguyễn Phước Lộc", "Chủ tịch", "Ủy ban Mặt trận Tổ quốc Việt Nam TP Hồ Chí Minh") in got
    assert ("Trần Quang Huy", "Vụ trưởng", "Vụ Tổ chức cán bộ") in triples(
        "Có sự tham dự của đồng chí Trần Quang Huy - Ủy viên Ban Thường vụ Đảng ủy Bộ Công Thương, "
        "Vụ trưởng Vụ Tổ chức cán bộ cùng các đồng chí Bí thư.")


def test_no_title_no_event():
    assert triples("Tăng trưởng kinh tế của Nguyễn Văn An đạt cao.") == set()
    assert triples("Người sử dụng lao động có trách nhiệm đóng bảo hiểm xã hội.") == set()


def test_cross_clause_does_not_steal_previous_person_titles():
    s = ("Tại buổi lễ, đồng chí Vũ Hồng Văn, Ủy viên Trung ương Đảng, Bí thư Thành ủy, "
         "Trưởng Đoàn đại biểu Quốc hội thành phố Đồng Nai khẳng định Đảng bộ thành phố Đồng Nai "
         "sẽ thực hiện cho bằng được ý kiến chỉ đạo của Tổng Bí thư, Chủ tịch nước Tô Lâm.")
    got = triples(s)
    assert ("Vũ Hồng Văn", "Bí thư", "Thành ủy Đồng Nai") in got
    assert ("Tô Lâm", "Tổng Bí thư", "Ban Chấp hành Trung ương Đảng") in got
    assert ("Tô Lâm", "Chủ tịch nước", "Chủ tịch nước") in got
    assert not any(a == "Tô Lâm" and "Đồng Nai" in t for a, _, t in got)

