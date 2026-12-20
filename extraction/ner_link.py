"""NER + liên kết thực thể dựa trên gazetteer và luật (không dùng mô hình).

Thực thể trong một câu:
  ORG  – cơ quan: tên/alias trong gazetteer Wikipedia + mẫu cơ quan cấp tỉnh ("UBND tỉnh X", "Tỉnh ủy X", "Sở ... tỉnh X")
  PER  – người: chuỗi bắt đầu bằng họ tiếng Việt + 1–3 âm tiết viết hoa
         * khớp duy nhất 1 người trong gazetteer -> id Wikipedia
         * không có trong gazetteer nhưng đi kèm chức danh + cơ quan -> nút người mới (per:news:...)
  Chức danh đứng ngay trước/sau tên ("Bí thư Tỉnh ủy Nghệ An Nguyễn Đức Trung", "ông X, Chủ tịch UBND tỉnh Y")
  được phân tích thành các cặp (chức danh, cơ quan) -> cạnh GIU_CHUC_VU; cơ quan nằm trong cụm chức danh
  bị "hấp thụ" (không làm đối số quan hệ).
  Chức danh đứng một mình ("Thủ tướng yêu cầu ...") -> đồng tham chiếu tới người cuối cùng giữ chức danh đó trong bài.
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from textnorm import norm_text, slug

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
CFG = ROOT / "config"

UP = "A-ZĐÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ"
LO = "a-zđàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
SYL = rf"[{UP}][{LO}]+"
B = r"(?<![\w])"   # biên trái
E = r"(?![\w])"    # biên phải

SURNAMES = ("Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đinh Đoàn Lương Trịnh Mai Đào "
            "Cao Lâm Tô Hà Tạ Chu Vương Thái Châu Kiều Lại Lưu Quách Triệu Đàm Hầu Giang Nông Lò Tống Thân Khuất "
            "Kim Từ Phùng Mạc Lã Nghiêm Doãn Bế Chẩu Sùng Hứa Diệp Quan Đậu Âu Tăng Lục Trương Lăng "
            "Danh Thạch Ksor Siu Rơ Y Nay Bạch Bành Ninh Khúc Mã Tôn Vi Lò Lường Cầm Giàng Mùa "
            "Thào Hờ Vàng Lầu Sầm Viên Ứng Thiều Kha Lỗ Tiêu Trình Uông Lữ Khổng Mẫn Phí Cù Đồng Hàn La Ma").split()
NAME_RE = re.compile(B + r"(?:" + "|".join(sorted(set(SURNAMES), key=len, reverse=True)) + rf")(?: {SYL}){{1,3}}" + E)

# Chức danh (dài trước ngắn sau). Ánh xạ -> cơ quan ngầm định khi không có cơ quan theo sau.
IMPLICIT = {
    "Tổng Bí thư": "Ban Chấp hành Trung ương Đảng", "Thường trực Ban Bí thư": "Ban Bí thư",
    "Chủ tịch nước": "Chủ tịch nước", "Phó Chủ tịch nước": "Chủ tịch nước",
    "Chủ tịch Quốc hội": "Quốc hội", "Phó Chủ tịch Quốc hội": "Quốc hội",
    "Phó Chủ tịch Thường trực Quốc hội": "Quốc hội",
    "Thủ tướng": "Chính phủ", "Phó Thủ tướng Thường trực": "Chính phủ", "Phó Thủ tướng": "Chính phủ",
    "Bí thư Trung ương Đảng": "Ban Bí thư", "Ủy viên Trung ương Đảng": "Ban Chấp hành Trung ương Đảng",
    "Ủy viên dự khuyết Trung ương Đảng": "Ban Chấp hành Trung ương Đảng",
    "Tổng Thanh tra Chính phủ": "Thanh tra Chính phủ", "Phó Tổng Thanh tra Chính phủ": "Thanh tra Chính phủ",
    "Tổng Kiểm toán Nhà nước": "Kiểm toán Nhà nước", "Phó Tổng Kiểm toán Nhà nước": "Kiểm toán Nhà nước",
    "Thống đốc Ngân hàng Nhà nước": "Ngân hàng Nhà nước Việt Nam", "Phó Thống đốc Ngân hàng Nhà nước": "Ngân hàng Nhà nước Việt Nam",
}
BASE_TITLES = [
    "Ủy viên Thường vụ", "Ủy viên Ban Thường vụ", "Ủy viên Ủy ban Thường vụ", "Ủy viên", "Ủy viên Ban cán sự đảng",
    "Bí thư Đảng đoàn", "Bí thư Ban cán sự đảng", "Bí thư Đảng ủy", "Phó Bí thư Thường trực", "Phó Bí thư", "Bí thư",
    "Chủ tịch Hội đồng quản trị", "Chủ tịch HĐQT", "Phó Chủ tịch Thường trực", "Phó Chủ tịch", "Chủ tịch",
    "Chủ nhiệm", "Phó Chủ nhiệm Thường trực", "Phó Chủ nhiệm", "Trưởng ban", "Phó Trưởng ban Thường trực",
    "Phó Trưởng ban", "Trưởng Ban", "Phó Trưởng Ban", "Bộ trưởng", "Thứ trưởng Thường trực", "Thứ trưởng",
    "Quyền Bộ trưởng", "Tổng Giám đốc", "Phó Tổng Giám đốc", "Giám đốc", "Phó Giám đốc", "Chánh án", "Phó Chánh án",
    "Viện trưởng", "Phó Viện trưởng", "Tổng cục trưởng", "Phó Tổng cục trưởng", "Cục trưởng", "Phó Cục trưởng",
    "Vụ trưởng", "Phó Vụ trưởng", "Chánh Văn phòng", "Phó Chánh Văn phòng", "Tổng Thư ký", "Tổng Biên tập",
    "Phó Tổng Biên tập", "Chủ nhiệm Ủy ban Kiểm tra", "Phó Chủ nhiệm Ủy ban Kiểm tra", "Chánh Thanh tra",
    "Trưởng đoàn", "Phó Trưởng đoàn", "Trưởng Đoàn", "Phó Trưởng Đoàn", "Tư lệnh", "Phó Tư lệnh", "Chính ủy",
    "Phó Chính ủy", "Tham mưu trưởng", "Chỉ huy trưởng", "Đại biểu Quốc hội", "Người phát ngôn", "Đại sứ",
    "Thống đốc", "Phó Thống đốc", "Tổng Kiểm toán", "Phó Tổng Kiểm toán", "Tổng Thanh tra", "Phó Tổng Thanh tra",
    "Trưởng Công an", "Phó Trưởng Công an", "Thủ trưởng", "Trưởng", "Phó Trưởng", "Phó Chủ tịch nước",
]
RANKS = ["Đại tướng", "Thượng tướng", "Trung tướng", "Thiếu tướng", "Đô đốc", "Phó Đô đốc", "Chuẩn Đô đốc",
         "Đại tá", "Thượng tá", "Trung tá", "Thiếu tá", "Đại úy", "Giáo sư", "Phó Giáo sư", "GS", "PGS", "TS",
         "ThS", "GS.TS", "PGS.TS", "PGS. TS", "GS. TS", "Tiến sĩ", "Thạc sĩ", "Luật sư", "Bác sĩ", "Nhà báo",
         "Anh hùng Lao động", "Anh hùng Lực lượng vũ trang nhân dân"]
HONOR = r"(?:đồng chí|Đồng chí|ông|Ông|bà|Bà|các đồng chí|Các đồng chí|các ông,?\s*bà|Các ông,?\s*bà|các ông|Các ông|các bà|Các bà)"
ALL_TITLES = sorted(set(BASE_TITLES) | set(IMPLICIT), key=lambda x: (-len(x), x))
TITLE_ALT = "|".join(map(re.escape, ALL_TITLES))
RANK_ALT = "|".join(map(re.escape, sorted(RANKS, key=len, reverse=True)))
PRE = r"(?P<pre>(?:[Nn]guyên|[Qq]uyền|[Tt]ân|[Cc]ựu|[Cc]ố) )?"
TITLE_END_RE = re.compile(rf"(?:^|[\s,(]){PRE}(?P<t>{TITLE_ALT})\s*$", re.I)
TITLE_START_RE = re.compile(rf"^\s*{PRE}(?P<t>{TITLE_ALT}){E}", re.I)
RANK_HON_END_RE = re.compile(rf"(?:^|[\s,(])(?P<t>{RANK_ALT}|{HONOR})\s*:?\s*$")
TITLE_ANY_RE = re.compile(rf"{B}(?P<t>{TITLE_ALT}){E}")
# Cụm "Thứ nhất", "khóa XV", "nhiệm kỳ 2020-2025" có thể chen giữa cơ quan và tên
WITH_BEFORE_RE = re.compile(r"(?:^|[.;:]\s*|\s)(?:[Vv]ới|[Đđ]ối với)\s+(?:(?:ông|bà|đồng chí|đại tá|thượng tá|trung tá|thiếu tá|thiếu tướng|trung tướng)\s+)?$")
SPEAKER_AFTER_RE = re.compile(
    r"\s+(?:đề nghị|yêu cầu|chúc mừng|mong muốn|nhấn mạnh|lưu ý|giao|chỉ đạo|đánh giá|ghi nhận|khẳng định|cho rằng|"
    r"tin tưởng|đề xuất|bày tỏ|gửi lời|trao|tặng|biểu dương|khen ngợi|động viên)\b"
)
LIST_DASH_BEFORE_RE = re.compile(r"[A-ZĐ][^\s,;.]*\s+[-–]\s*$")
SUBUNIT_AFTER_RE = re.compile(
    r"\s*(?:[-–]\s*)?(?:[Cc]hi nhánh|CN\b|[Kk]hu vực|[Cc]ông ty|[Tt]rung tâm|[Pp]hòng giao dịch|"
    r"Asset|Telecom|Global|Post|Solutions|Construction|IDC|Digital|Commerce|Cyber|Network|Software|"
    r"High Tech|Investment)"
)
FILLER_END_RE = re.compile(r"(?:,?\s*(?:khóa [IVXLC]+|nhiệm kỳ \d{4}\s*[-–]\s*\d{4}))\s*$")

PROV_KIND_WORD = r"(?:tỉnh|thành phố|Thành phố|TP\.?|Tp\.?)"
# Danh mục sở chuẩn (cũ + sau sắp xếp 2025); biến thể gạch nối được chuẩn hoá về dạng "và"
SO_NAMES = ["Nội vụ", "Tư pháp", "Tài chính", "Công Thương", "Công thương", "Nông nghiệp và Môi trường", "Xây dựng",
            "Khoa học và Công nghệ", "Khoa học - Công nghệ", "Khoa học-Công nghệ", "Giáo dục và Đào tạo", "Giáo dục - Đào tạo",
            "Y tế", "Văn hóa, Thể thao và Du lịch", "Văn hóa - Thể thao và Du lịch", "Văn hóa - Thể thao - Du lịch",
            "Văn hóa và Thể thao", "Du lịch", "Ngoại vụ", "Dân tộc và Tôn giáo", "Tài nguyên và Môi trường",
            "Tài nguyên - Môi trường", "Kế hoạch và Đầu tư", "Kế hoạch - Đầu tư", "Giao thông vận tải", "Giao thông Vận tải",
            "Thông tin và Truyền thông", "Lao động - Thương binh và Xã hội", "Lao động, Thương binh và Xã hội",
            "Nông nghiệp và Phát triển nông thôn", "Nông nghiệp - Phát triển nông thôn", "Quy hoạch - Kiến trúc",
            "Quy hoạch và Kiến trúc", "An toàn thực phẩm", "Giao thông công chính"]
SO_ALT = "|".join(map(re.escape, sorted(SO_NAMES, key=len, reverse=True)))
SO_CANON = {"Công thương": "Công Thương", "Khoa học - Công nghệ": "Khoa học và Công nghệ", "Khoa học-Công nghệ": "Khoa học và Công nghệ",
            "Giáo dục - Đào tạo": "Giáo dục và Đào tạo", "Văn hóa - Thể thao và Du lịch": "Văn hóa, Thể thao và Du lịch",
            "Văn hóa - Thể thao - Du lịch": "Văn hóa, Thể thao và Du lịch", "Tài nguyên - Môi trường": "Tài nguyên và Môi trường",
            "Kế hoạch - Đầu tư": "Kế hoạch và Đầu tư", "Giao thông Vận tải": "Giao thông vận tải",
            "Lao động, Thương binh và Xã hội": "Lao động - Thương binh và Xã hội",
            "Nông nghiệp - Phát triển nông thôn": "Nông nghiệp và Phát triển nông thôn", "Quy hoạch và Kiến trúc": "Quy hoạch - Kiến trúc"}
COUNTRIES = ("Nhật Bản|Hy Lạp|Lào|Campuchia|Trung Quốc|Hàn Quốc|Triều Tiên|Hoa Kỳ|Mỹ|Nga|Liên bang Nga|Pháp|Đức|Anh|Ấn Độ|"
             "Singapore|Thái Lan|Indonesia|Malaysia|Philippines|Australia|Úc|Cuba|Brazil|Ba Lan|Hungary|Séc|Italy|Italia|"
             "Tây Ban Nha|Bồ Đào Nha|Hà Lan|Bỉ|Thụy Sĩ|Thụy Điển|Na Uy|Phần Lan|Đan Mạch|Áo|Ukraine|Belarus|Kazakhstan|"
             "Mông Cổ|Myanmar|Brunei|Timor-Leste|Bangladesh|Pakistan|Iran|Israel|Ai Cập|Nam Phi|Nigeria|Algeria|Mozambique|"
             "Venezuela|Argentina|Chile|Mexico|Canada|New Zealand|Panama|Peru|Colombia|Thổ Nhĩ Kỳ|Saudi Arabia|UAE|Qatar|"
             "Kuwait|Angola|Uzbekistan|Azerbaijan|Armenia|Slovakia|Bulgaria|Romania|Serbia|Croatia|Slovenia|"
             "Luxembourg|Ireland|Sri Lanka|Nepal|Bhutan|Maldives|hai nước|nước bạn|các nước|ASEAN|EU|Liên minh châu Âu")
COUNTRY_RE = re.compile(rf"(?<![\w])(?:nước |Vương quốc |Cộng hòa |Liên bang )?(?:{COUNTRIES}|châu Âu|Châu Âu|châu Á|Châu Á|châu Mỹ|Châu Mỹ|châu Phi|Châu Phi)(?![\w])", re.I)
FOREIGN_AFTER_RE = re.compile(rf"\s+(?:nước |Vương quốc |Cộng hòa |Liên bang )?(?:{COUNTRIES})(?![\w])")
NOT_PERSON_BEFORE_RE = re.compile(r"(?:đường|Đường|phố|tuyến|cầu|Cầu|[Tt]rường|quảng trường|[Ll]ăng|[Bb]ảo tàng|tư tưởng|"
                                  r"di sản|[Tt]hành phố|TP\.?|Huân chương|[Gg]iải thưởng|[Kk]hu di tích|[Nn]hà văn hóa|"
                                  r"[Cc]ông viên|[Bb]ến|[Kk]hu|Sân vận động|Bệnh viện|Đại lộ|đại lộ|châu|Châu|"
                                  r"Học viện|học viện|Học viện Chính trị|học viện chính trị|"
                                  r"tượng đài|Tượng đài|khu lưu niệm|Khu lưu niệm|ngày sinh|Ngày sinh|ngày mất|Ngày mất)\s*$")
HISTORICAL_OR_FOREIGN = {
    "Hồ Chí Minh", "Hồ Chí Mình", "Tôn Đức Thắng", "Võ Nguyên Giáp", "Trường Chinh", "Lê Duẩn", "Phạm Văn Đồng",
    "Vương Nghị", "Lý Cường", "Hà Vĩ", "Tập Cận Bình", "Lý Khắc Cường", "Hồ Cẩm Đào", "Giang Trạch Dân"
}
INITIAL_AFTER_RE = re.compile(r"^\s+[A-ZĐ](\.|\b)")
FOREIGN_NAME_CHAR_RE = re.compile(r"[fwzFWZ]|(?<!\b)[jJ]")
COUNTRY_BEFORE_RE = re.compile(rf"(?:{COUNTRIES}|nước ngoài)\s*$", re.I)
BARE_UNIT = r"(?:Tỉnh ủy|Thành ủy|Ủy ban nhân dân tỉnh|Ủy ban nhân dân thành phố|UBND tỉnh|UBND thành phố|HĐND tỉnh|HĐND thành phố|Hội đồng nhân dân tỉnh|Đoàn ĐBQH tỉnh|Đoàn đại biểu Quốc hội tỉnh|Công an tỉnh|UBND|HĐND|tỉnh|thành phố)"
BARE_END_RE = re.compile(rf"(?<![\w])(?P<u>{BARE_UNIT})\s*$")
BARE_START_RE = re.compile(rf"^\s*(?P<u>{BARE_UNIT})(?![\w])")
PARTY_BASE_PREFIXES = {"Ban Thường vụ", "Ban Chấp hành Đảng bộ", "Thường trực"}
PARTY_NAME_PREFIX_RE = re.compile(r"^(?:Ban Thường vụ|Ban Chấp hành|Thường trực)\s+(?=Đảng bộ|Tỉnh ủy|Thành ủy)")
FRONT_STANDING_RE = re.compile(r"(?<!\w)Ban Thường trực\s+$")


@dataclass
class Mention:
    kind: str           # PER | ORG
    start: int
    end: int
    text: str
    id: str
    conf: float = 1.0
    absorbed: bool = False         # ORG nằm trong cụm chức danh của một người
    roles: list = field(default_factory=list)   # [(chức danh, org_id)] với PER
    via: str = ""                  # gazetteer | news | coref | title
    span: tuple = ()               # PER: phạm vi gồm cả cụm chức danh
    name_span: tuple[int, int] | None = None  # ORG: tên hiển thị trong span đầy đủ dùng bởi luật


def _trie_regex(words: list[str]) -> str:
    """Biên dịch danh sách chuỗi thành regex prefix-trie (tương đương '|'.join nhưng nhanh hơn 10-20x)."""
    trie: dict = {}
    for w in sorted(set(words), key=len, reverse=True):
        node = trie
        for ch in w:
            node = node.setdefault(ch, {})
        node[""] = True

    def build(node: dict) -> str:
        end = "" in node
        items = [(k, v) for k, v in node.items() if k != ""]
        if not items:
            return ""
        parts = []
        for ch, sub in sorted(items):
            tail = build(sub)
            parts.append(re.escape(ch) + tail)
        body = parts[0] if len(parts) == 1 else "(?:" + "|".join(parts) + ")"
        if end:
            return f"(?:{body})?" if len(parts) > 1 or len(body) > 2 else f"{body}?"
        return body

    return build(trie)


class Linker:
    def __init__(self):
        # ---- tỉnh
        pc = json.loads((CFG / "provinces_2025.json").read_text(encoding="utf-8"))
        self.central = set(pc["central_cities"]) | {"Thành phố Hồ Chí Minh"}
        new_names = set(pc["merge"])
        old_names = {o for olds in pc["merge"].values() for o in olds}
        self.prov_alias = {norm_text(k): norm_text(v) for k, v in pc["aliases"].items()}
        self.prov_alias.update({"Hồ Chí Minh": "Thành phố Hồ Chí Minh", "HCM": "Thành phố Hồ Chí Minh",
                                "TP. HCM": "Thành phố Hồ Chí Minh", "TP. Hồ Chí Minh": "Thành phố Hồ Chí Minh",
                                "TP Hồ Chí Minh": "Thành phố Hồ Chí Minh", "Thừa Thiên-Huế": "Thừa Thiên Huế"})
        self.prov_id = {}
        for n in old_names:
            self.prov_id[n] = "prov:" + slug(n) + ("" if n in new_names else "_cu")
        for n in new_names:
            self.prov_id[n] = "prov:" + slug(n)
        self.prov_id["Thành phố Hồ Chí Minh"] = "prov:thanh_pho_ho_chi_minh"
        self.prov_status = {n: ("hiện hành" if n in new_names else "đã sáp nhập") for n in self.prov_id}
        names = set(self.prov_id) | set(self.prov_alias)
        self.prov_alt = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
        self.prov_names_2syl = {n for n in names if len(n.split()) == 2}
        self.prov_any_re = re.compile(r"(?<![\w])(?:tỉnh|thành phố|Thành phố|TP\.?|Tp\.?|tại|ở|về|đến|của|và|Tỉnh|Tại)\s+(" + self.prov_alt + ")" + E)

        # ---- cơ quan (gazetteer từ Wiki nếu có, tự sinh nếu chưa có)
        g_org_path = PROC / "gazetteer_org.json"
        g_org = json.loads(g_org_path.read_text(encoding="utf-8")) if g_org_path.exists() else {}
        self.org_name = {}   # id -> tên hiển thị
        self.org_prov = {}
        nodes_org_path = PROC / "nodes_org.csv"
        if nodes_org_path.exists():
            with nodes_org_path.open(encoding="utf-8") as source:
                for r in csv.DictReader(source):
                    self.org_name[r["id"]] = r["name"]
                    self.org_prov[r["id"]] = r.get("province") or ""
        self.org_lookup = {}  # tên chuẩn hoá (lower) -> id
        for name, oid in g_org.items():
            self.org_lookup[norm_text(name).lower()] = oid
        oc = json.loads((CFG / "org_mergers_2025.json").read_text(encoding="utf-8"))
        aliases = {norm_text(k): norm_text(v) for k, v in oc["aliases"].items()}
        aliases.update({
            "UBKT Trung ương": "Ủy ban Kiểm tra Trung ương", "MTTQ Việt Nam": "Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam",
            "Ủy ban Trung ương MTTQ Việt Nam": "Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam",
            "Mặt trận Tổ quốc Việt Nam": "Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam",
            "Bộ GD-ĐT": "Bộ Giáo dục và Đào tạo", "Bộ GD&ĐT": "Bộ Giáo dục và Đào tạo", "Bộ KH-CN": "Bộ Khoa học và Công nghệ",
            "Bộ KH&CN": "Bộ Khoa học và Công nghệ", "Bộ NN-MT": "Bộ Nông nghiệp và Môi trường",
            "Bộ NN&MT": "Bộ Nông nghiệp và Môi trường", "Bộ VH-TT-DL": "Bộ Văn hóa, Thể thao và Du lịch",
            "Bộ VHTT&DL": "Bộ Văn hóa, Thể thao và Du lịch", "Bộ DT-TG": "Bộ Dân tộc và Tôn giáo",
            "Bộ DT&TG": "Bộ Dân tộc và Tôn giáo", "TAND tối cao": "Tòa án nhân dân tối cao",
            "TAND Tối cao": "Tòa án nhân dân tối cao", "VKSND tối cao": "Viện kiểm sát nhân dân tối cao",
            "VKSND Tối cao": "Viện kiểm sát nhân dân tối cao", "Thường trực Chính phủ": "Chính phủ",
            "Thường vụ Quốc hội": "Ủy ban Thường vụ Quốc hội", "Thanh tra Chính phủ": "Thanh tra Chính phủ",
            "Ngân hàng Nhà nước": "Ngân hàng Nhà nước Việt Nam", "Đảng ủy Chính phủ": "Đảng ủy Chính phủ",
            "Đảng ủy Quốc hội": "Đảng ủy Quốc hội", "Văn phòng Trung ương Đảng": "Văn phòng Trung ương Đảng",
            "Ban Chấp hành Trung ương": "Ban Chấp hành Trung ương Đảng", "Trung ương Đảng": "Ban Chấp hành Trung ương Đảng",
            "Bộ Công Thương": "Bộ Công Thương", "Ủy ban Kiểm tra Trung ương Đảng": "Ủy ban Kiểm tra Trung ương",
            "KTNN": "Kiểm toán Nhà nước", "TTCP": "Thanh tra Chính phủ", "UBKTTW": "Ủy ban Kiểm tra Trung ương",
            "ĐHQG Hà Nội": "Đại học Quốc gia Hà Nội", "ĐHQGHN": "Đại học Quốc gia Hà Nội", "VPCP": "Văn phòng Chính phủ",
            "Đài TNVN": "Đài Tiếng nói Việt Nam", "VOV": "Đài Tiếng nói Việt Nam",
            "VTV": "Đài Truyền hình Việt Nam", "TTXVN": "Thông tấn xã Việt Nam",
            "ASEAN": "ASEAN", "APEC": "APEC", "EU": "Liên minh châu Âu",
        })
        self.org_mergers: dict[str, tuple[str, str]] = {}  # old_lower -> (new_name, date)
        for m_item in oc.get("mergers", []):
            old_n = norm_text(m_item["old"])
            new_n = norm_text(m_item["new"])
            self.org_mergers[old_n.lower()] = (new_n, m_item.get("date", ""))
            for nm in (old_n, new_n):
                aliases.setdefault(nm, nm)
        self.new_orgs: dict[str, dict] = {}       # id -> {name,type,level,province}
        self.new_org_edges: list[tuple] = []      # (src, rel, dst, dst_label)
        soe_set = {norm_text(x).lower() for x in oc.get("soes", [])}
        for k, v in aliases.items():
            vid = self.org_lookup.get(v.lower())
            if not vid:
                vid = "org:" + slug(v)
                self.org_lookup[v.lower()] = vid
                self.org_name[vid] = v
                if vid not in self.org_prov:
                    typ = "Doanh nghiệp nhà nước" if v.lower() in soe_set else "Cơ quan TW"
                    self.new_orgs[vid] = {"id": vid, "name": v, "type": typ, "level": "TW", "province": ""}
            self.org_lookup[k.lower()] = vid
        for soe in oc.get("soes", []):
            sn = norm_text(soe)
            vid = self.org_lookup.get(sn.lower())
            if not vid:
                vid = "org:" + slug(sn)
                self.org_lookup[sn.lower()] = vid
                self.org_name[vid] = sn
                self.new_orgs[vid] = {"id": vid, "name": sn, "type": "Doanh nghiệp nhà nước", "level": "TW", "province": ""}
        # tên quá chung chung -> bỏ
        bad = re.compile(r"^(Sở [^ ]+( [^ ]+)?|Ủy ban Kiểm tra( Đảng ủy)?|Đảng ủy|Ủy ban|Ban [^ ]+|Văn phòng|Hội đồng|"
                         r"Tổng cục [^ ]+|Cục [^ ]+|Vụ [^ ]+|Ủy ban nhân dân|Hội đồng nhân dân|Công an|Trường .*|"
                         r"Chủ tịch nước|Bộ đội.*)$")
        bad2 = re.compile(r"^(?:Tổng cục|Ủy ban nhân dân (?:tỉnh|thành phố)|Hội đồng nhân dân (?:tỉnh|thành phố)|Học viện Chính trị|"
                          r"(?:Bộ trưởng|Thứ trưởng|Chủ tịch|Phó Chủ tịch|Giám đốc|Phó Giám đốc|Trưởng|Phó|Tổng|Chánh|Bí thư|Ủy viên)\b(?! (?:Liên|Kiểm toán|Thanh tra|cục|Công ty|Tham mưu))).*$")
        all_disp = self._display_names(g_org, aliases) | set(aliases.values()) | {norm_text(s) for s in oc.get("soes", [])}
        org_names = [n for n in all_disp if len(n) >= 6 and not bad.match(n) and not bad2.match(n)
                     and ("," not in n or n.startswith(("Bộ ", "Sở ", "Ủy ban ", "Ban ")))]
        org_names.sort(key=len, reverse=True)
        self.org_re = re.compile(B + "(" + _trie_regex(org_names) + ")" + E, re.IGNORECASE)
        # Viết tắt cơ quan/tập đoàn (2-5 ký tự): khớp phân biệt hoa thường để tránh nhiễu
        short_abbrs = sorted({k for k in aliases if 2 <= len(k) < 6 and k.isupper()}, key=len, reverse=True)
        self.short_org_re = re.compile(B + "(" + "|".join(map(re.escape, short_abbrs)) + ")" + E) if short_abbrs else None

        # ---- cơ quan cấp tỉnh theo mẫu
        P = rf"(?P<p>{self.prov_alt})"
        self.prov_body_re = re.compile(
            B + r"(?P<body>Ủy ban nhân dân|UBND|Hội đồng nhân dân|HĐND|Công an|Bộ Chỉ huy Quân sự|"
                r"Ủy ban Mặt trận Tổ quốc Việt Nam|Ủy ban MTTQ Việt Nam|Ủy ban MTTQ|Đoàn đại biểu Quốc hội|Đoàn ĐBQH|"
                r"Hội Liên hiệp Phụ nữ|Hội LHPN|Tòa án nhân dân|TAND|Viện kiểm sát nhân dân|VKSND|Thanh tra|"
                r"Văn phòng UBND|Văn phòng Ủy ban nhân dân|"
                r"Sở (?:" + SO_ALT + r")|Ban Quản lý (?:Khu kinh tế|các [Kk]hu công nghiệp|[Kk]hu công nghệ cao|[Dd]ự án (?:(?!được|trình|là|để|làm|và U|và Ủ|của|cho|tại|đề nghị|đề xuất|báo cáo|gửi|phối hợp|khu vực [A-ZĐ])[^,.;:()]){3,45}?))"
            + rf"\s+{PROV_KIND_WORD}\s*{P}" + E + r"|"
            + B + r"(?P<body2>UBND|HĐND|Công an|Thành ủy|Ủy ban Kiểm tra Thành ủy|Hội LHPN)\s+(?P<p2>TP\.? ?HCM|TPHCM)" + E)
        self.ext_org_hint_re = re.compile(
            r"Đại sứ quán|Thương vụ|Tiểu ban|Ban Chỉ đạo|Đảng ủy Cơ quan|Đại học|Giao dịch chứng|"
            r"Tổng cục|Tổng công ty|Công ty (?:Cổ phần|TNHH)|Ban Chỉ huy Quân sự|Phòng Cảnh sát"
        )
        # ---- mẫu cơ quan mở rộng ngoài gazetteer (tuyến tính, tránh catastrophic backtracking)
        WORD_CAP = rf"[{UP}][{LO}{UP}\-]*"
        WORD_ANY = rf"[{UP}{LO}0-9\-]+"
        named_head = (
            r"Trung tâm|Hiệp hội|Liên minh|Học viện|Viện|Nhà xuất bản|Chi bộ|"
            r"Đảng ủy Cơ quan|Tiểu ban|Ủy ban (?:sông|quốc gia)"
        )
        # Vietnamese organization names can contain lowercase functional and administrative terms.
        # Stop at prose or a coordinator introducing a new organization.
        named_part = rf"(?:Pháp luật|Tác quyền|Quyền sao chép|Nhà văn|Nhà báo|Phát thanh|Truyền hình|An ninh|{WORD_CAP})"
        name_part = (
            rf"(?:{named_part}|kỹ thuật|sao chép|xuất bản|phát thanh|truyền hình|"
            r"châu|lâm|ninh|tế|quyền|tác quyền|khoa học|công nghệ|văn hóa|xã hội|ngân sách)"
        )
        join = rf"(?:[–-] |và )?(?!(?:và )?(?:{named_head}|Bộ|Sở|UBND|HĐND)\b)"
        self.named_org_re = re.compile(
            B + rf"(?:(?:{named_head}) (?:kỹ thuật |khoa học )?{named_part}"
            + rf"(?: {join}{name_part}){{0,9}}"
            + r"|Đội [A-ZĐ][A-ZĐ0-9]{1,9}(?: đường (?:bộ|thủy|sắt))? số \d+"
            + r"|Tổ công tác số \d+)" + E
        )
        self.youth_org_re = re.compile(B + rf"(?P<body>Tỉnh đoàn|Thành đoàn) {P}" + E)
        self.ext_org_re = re.compile(
            B + r"(?:"
                rf"(?:Đại sứ quán|Thương vụ)(?: Việt Nam)? tại {WORD_CAP}(?: {WORD_CAP}){{0,2}}"
                rf"|(?:Tiểu ban|Ban Chỉ đạo) (?:[0-9]+|{WORD_CAP})(?: (?:và|-|–|của|về|[0-9]+|{WORD_CAP})){{1,6}}"
                rf"|Đảng ủy Cơ quan {WORD_CAP}(?: (?:và|của|{WORD_CAP})){{1,5}}"
                rf"|(?:Trường )?Đại học {WORD_CAP}(?: (?:TP\.? ?HCM|TPHCM|{WORD_ANY})){{1,5}}"
                rf"|Sở Giao dịch chứng khoán {WORD_CAP}(?: {WORD_CAP}){{0,3}}"
                rf"|Tổng cục {named_part}(?: (?:và|nhân dân|{named_part})){{0,4}}"
                rf"|(?:Tổng công ty|Công ty Cổ phần|Công ty TNHH) [^,.;:()\-\–\n]{{3,55}}"
                rf"|Ban Chỉ huy Quân sự (?:xã|phường|huyện|quận|thị xã|thị trấn) {WORD_CAP}(?: {WORD_CAP}){{0,2}}"
                rf"|Phòng Cảnh sát [{LO}]+(?: [{LO}]+){{0,3}}(?: \([A-Z0-9]+\))? Công an (?:tỉnh|thành phố|TP\.?|Tp\.?) *" + P
            + r")" + E
        )
        self.party_re = re.compile(
            B + r"(?P<pre>Ủy ban Kiểm tra |Ban Tổ chức |Ban Tuyên giáo và Dân vận |Ban Tuyên giáo |Ban Dân vận |"
                r"Ban Nội chính |Văn phòng |Ban Thường vụ |Ban Chấp hành Đảng bộ |Thường trực )?"
            + rf"(?P<k>Tỉnh ủy|Thành ủy|Đảng bộ tỉnh|Đảng bộ thành phố)\s+{P}" + E)

        # ---- người (tùy chọn gazetteer Wiki nếu có)
        g_per_path = PROC / "gazetteer_person.json"
        g_per = json.loads(g_per_path.read_text(encoding="utf-8")) if g_per_path.exists() else {}
        self.per_lookup = {}
        for name, lst in g_per.items():
            n = norm_text(name)
            ids = {x["id"] for x in lst}
            self.per_lookup.setdefault(n, set()).update(ids)
        nodes_per_path = PROC / "nodes_person.csv"
        self.per_name: dict[str, str] = {}
        self.per_provs: dict[str, set[str]] = {}
        self.per_roles: dict[str, set[str]] = {}
        self.per_historical: set[str] = set()
        if nodes_per_path.exists():
            with nodes_per_path.open(encoding="utf-8") as source:
                for r in csv.DictReader(source):
                    pid = r["id"]
                    self.per_name[pid] = r["name"]
                    for col in ("hometown", "birth_place"):
                        val = norm_text(r.get(col) or "")
                        if val:
                            self.per_provs.setdefault(pid, set()).add(val.lower())
                    wt = r.get("wiki_title") or ""
                    # Nhận diện tỉnh/địa phương ngay trong ngoặc tiêu đề Wikipedia (vd: "Hoàng Quốc Khánh (Sơn La)")
                    for p_cand in self.prov_id:
                        if p_cand.lower() in wt.lower():
                            self.per_provs.setdefault(pid, set()).add(p_cand.lower())
                    by = (r.get("birth_year") or "").strip()
                    if by.isdigit() and int(by) < 1930:
                        self.per_historical.add(pid)
        self.per_orgs: dict[str, set] = {}
        self.per_org_tenures: dict[str, dict[str, list[tuple[int | None, int | None, bool]]]] = {}
        edges_wiki_path = PROC / "edges_wiki.csv"
        if edges_wiki_path.exists():
            with edges_wiki_path.open(encoding="utf-8") as source:
                for r in csv.DictReader(source):
                    if r["rel"] == "GIU_CHUC_VU":
                        pid, oid = r["src"], r["dst"]
                        self.per_orgs.setdefault(pid, set()).add(oid)
                        s_raw = (r.get("start") or "")[:4]
                        e_raw = (r.get("end") or "")[:4]
                        s_yr = int(s_raw) if s_raw.isdigit() else None
                        e_yr = int(e_raw) if e_raw.isdigit() else None
                        is_cur = str(r.get("current") or "").strip().lower() == "true"
                        self.per_org_tenures.setdefault(pid, {}).setdefault(oid, []).append((s_yr, e_yr, is_cur))
                        role_low = norm_text(r.get("role") or "").lower()
                        if role_low:
                            self.per_roles.setdefault(pid, set()).add(role_low)
                        op = self.org_prov.get(oid, "")
                        if op:
                            self.per_provs.setdefault(pid, set()).add(op.lower())
                        oname = self.org_name.get(oid, "")
                        if "việt nam cộng hòa" in oname.lower() or "quốc gia việt nam" in oname.lower():
                            self.per_historical.add(pid)
        self.new_persons: dict[str, dict] = {}
        self.disambig_log: dict[str, dict] = {}

    @staticmethod
    def _display_names(g_org, aliases):
        names = {norm_text(n) for n in g_org}
        names |= set(aliases)
        return names

    # ------------------------------------------------------------ helpers
    def canon_prov(self, p: str) -> str:
        p = re.sub(r"\s+", " ", p.strip())
        if re.fullmatch(r"TP\.? ?HCM|TPHCM", p):
            return "Thành phố Hồ Chí Minh"
        return self.prov_alias.get(p, p)

    def _org_by_name(self, name: str, typ: str, prov: str | None, parent: str | None = None) -> str:
        oid = self.org_lookup.get(name.lower())
        if oid:
            return oid
        oid = "org:" + slug(name)
        if oid not in self.new_orgs and oid not in self.org_name:
            self.new_orgs[oid] = {"id": oid, "name": name, "type": typ, "level": "Tỉnh" if prov else "TW",
                                  "province": prov or ""}
            if prov:
                self.new_org_edges.append((oid, "THUOC_DIA_PHUONG", self.prov_id.get(prov, "prov:" + slug(prov)), "Province"))
            if parent and parent != oid:
                self.new_org_edges.append((oid, "TRUC_THUOC", parent, "Organization"))
        self.org_lookup[name.lower()] = oid
        return oid

    def _prov_org(self, body: str, prov: str) -> tuple[str, str]:
        kind = "thành phố" if prov in self.central else "tỉnh"
        pname = prov if prov != "Thành phố Hồ Chí Minh" else "Hồ Chí Minh"
        body = {"UBND": "Ủy ban nhân dân", "HĐND": "Hội đồng nhân dân", "Ủy ban MTTQ Việt Nam": "Ủy ban Mặt trận Tổ quốc Việt Nam",
                "Ủy ban MTTQ": "Ủy ban Mặt trận Tổ quốc Việt Nam", "Đoàn ĐBQH": "Đoàn đại biểu Quốc hội",
                "TAND": "Tòa án nhân dân", "VKSND": "Viện kiểm sát nhân dân",
                "Văn phòng UBND": "Văn phòng Ủy ban nhân dân"}.get(body, body)
        if body.startswith("Sở "):
            body = "Sở " + SO_CANON.get(body[3:], body[3:])
        body = body.replace("Ban Quản lý các Khu công nghiệp", "Ban Quản lý các khu công nghiệp").replace("Ban Quản lý dự án Đầu tư", "Ban Quản lý dự án đầu tư")
        name = f"{body} {kind} {pname}"
        typ = {"Ủy ban nhân dân": "UBND tỉnh", "Hội đồng nhân dân": "HĐND tỉnh", "Công an": "Công an tỉnh",
               "Đoàn đại biểu Quốc hội": "Đoàn ĐBQH tỉnh", "Tòa án nhân dân": "Cơ quan tư pháp",
               "Viện kiểm sát nhân dân": "Cơ quan tư pháp", "Bộ Chỉ huy Quân sự": "Lực lượng vũ trang",
               "Ủy ban Mặt trận Tổ quốc Việt Nam": "Mặt trận & đoàn thể"}.get(body, "Sở" if body.startswith("Sở ") else "Cơ quan cấp tỉnh")
        parent = None
        if body.startswith("Sở ") or body.startswith("Văn phòng") or body.startswith("Ban Quản lý") or body == "Thanh tra":
            parent = self._prov_org("Ủy ban nhân dân", prov)[0]
        elif body == "Công an":
            parent = self.org_lookup.get("bộ công an")
        elif body == "Bộ Chỉ huy Quân sự":
            parent = self.org_lookup.get("bộ quốc phòng")
        return self._org_by_name(name, typ, prov, parent), name

    def _party_org(self, pre: str, k: str, prov: str) -> tuple[str, str]:
        unit = "Thành ủy" if prov in self.central else "Tỉnh ủy"
        pname = prov if prov != "Thành phố Hồ Chí Minh" else "Thành phố Hồ Chí Minh"
        base = f"{unit} {pname}"
        pre = (pre or "").strip()
        if not pre or pre in PARTY_BASE_PREFIXES:
            return self._org_by_name(base, "Cấp ủy tỉnh", prov), base
        parent = self._org_by_name(base, "Cấp ủy tỉnh", prov)
        name = f"{pre} {base}"
        return self._org_by_name(name, "Cơ quan Đảng tỉnh", prov, parent), name

    # ------------------------------------------------------------ nhận diện
    def find_orgs(self, s: str) -> list[Mention]:
        ms = []
        for m in re.finditer(r"(?<![\w])Thanh tra (Bộ [^,.;:()]{2,45}?)(?=[,.;:()]|\s+(?:đã|vừa|ban hành|công bố|kết luận|thanh tra|tiến hành|cho biết|và|có|sẽ|tổ chức)\b)", s):
            parent = self.org_lookup.get(norm_text(m.group(1)).lower())
            if parent:
                pname = self.org_name.get(parent) or m.group(1)
                oid = self._org_by_name("Thanh tra " + re.sub(r" Việt Nam$", "", pname), "Đơn vị thuộc bộ", None, parent)
                ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid))
        for m in self.party_re.finditer(s):
            prov = self.canon_prov(m.group("p"))
            oid, name = self._party_org(m.group("pre"), m.group("k"), prov)
            prefix = PARTY_NAME_PREFIX_RE.match(m.group(0))
            name_span = (m.start() + prefix.end(), m.end()) if prefix else None
            ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid, name_span=name_span))
        for m in self.prov_body_re.finditer(s):
            if m.group("body"):
                body, prov = m.group("body").strip(), self.canon_prov(m.group("p"))
                kind_word = s[m.start("p") - 12:m.start("p")].lower()
                if re.search(r"(?:thành phố|tp\.?)\s*$", kind_word) and prov not in self.central:
                    # "HĐND thành phố Hà Tĩnh" = cấp thành phố thuộc tỉnh, không phải HĐND tỉnh Hà Tĩnh
                    continue
            else:
                body, prov = m.group("body2"), "Thành phố Hồ Chí Minh"
                if body == "Ủy ban Kiểm tra Thành ủy":
                    oid, _ = self._party_org("Ủy ban Kiểm tra ", "Thành ủy", prov)
                    ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid)); continue
                if body == "Thành ủy":
                    oid, _ = self._party_org("", "Thành ủy", prov)
                    ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid)); continue
            oid, name = self._prov_org(body, prov)
            ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid))
        for m in self.org_re.finditer(s):
            if not m.group(1)[0].isupper():
                continue
            oid = self.org_lookup.get(m.group(1).lower())
            if FOREIGN_AFTER_RE.match(s[m.end():]):
                continue  # Quốc hội Nhật Bản, Chính phủ Lào ...
            if re.match(r"\s+(?:phường|xã|huyện|quận|thị xã|thị trấn|cấp|các|tỉnh|thành phố|TP|[A-ZĐ][a-zđ]+ [A-ZĐ])", s[m.end():]) \
                    and oid and not oid.startswith(("org:bo_", "org:ban_", "org:chinh_phu", "org:quoc_hoi")):
                continue  # đơn vị cấp dưới / cơ quan khác cùng tiền tố (Hội LHPN phường X, Công an xã Y)
            if oid:
                # The standing committee of a named Fatherland Front has its own identity.
                start = m.start()
                if oid == "org:uy_ban_trung_uong_mat_tran_to_quoc_viet_nam":
                    left = max(0, start - 24)
                    standing = FRONT_STANDING_RE.search(s[left:start])
                    if standing:
                        start = left + standing.start()
                        parent_name = self.org_name.get(oid, m.group(0))
                        oid = self._org_by_name("Ban Thường trực " + parent_name, "Mặt trận & đoàn thể", None, oid)
                ms.append(Mention("ORG", start, m.end(), s[start:m.end()], oid))
        if self.short_org_re is not None:
            for m in self.short_org_re.finditer(s):
                # Tránh khớp nhầm viết tắt cơ quan nằm trong số hiệu văn bản (vd: 9425/VPCP-KGVX)
                if (m.start() > 0 and s[m.start() - 1] in "/-") or (m.end() < len(s) and s[m.end()] in "/-"):
                    continue
                oid = self.org_lookup.get(m.group(1).lower())
                if oid and not FOREIGN_AFTER_RE.match(s[m.end():]):
                    # An acronym in parentheses after its full name is an alias of the same mention.
                    if s[m.start() - 1:m.start()] == "(" and s[m.end():m.end() + 1] == ")" and any(
                        o.id == oid and o.end <= m.start() - 1 and not s[o.end:m.start() - 1].strip()
                        for o in ms
                    ):
                        continue
                    ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid))
        for m in self.youth_org_re.finditer(s):
            prov = self.canon_prov(m.group("p"))
            name = m.group("body") + " " + ("Hồ Chí Minh" if prov == "Thành phố Hồ Chí Minh" else prov)
            oid = self._org_by_name(name, "Đoàn thể", prov)
            ms.append(Mention("ORG", m.start(), m.end(), m.group(0), oid, conf=0.9, via="named_org"))
        for m in self.named_org_re.finditer(s):
            text = m.group(0)
            oid = self._org_by_name(norm_text(text), "Cơ quan / Tổ chức", None)
            ms.append(Mention("ORG", m.start(), m.end(), text, oid, conf=0.85, via="named_org"))
        # Nhận diện cơ quan mở rộng ngoài gazetteer (chỉ quét khi có từ khóa neo để giữ tốc độ cao)
        if self.ext_org_hint_re.search(s):
            s_norm = norm_text(s)
            scan_s = s_norm if len(s_norm) == len(s) else s
            for m in self.ext_org_re.finditer(scan_s):
                txt = m.group(0).strip(" ,;:-–")
                if len(txt) < 6 or FOREIGN_AFTER_RE.match(scan_s[m.end():]):
                    continue
                # With diplomatic missions, “tại” is part of the name matched by the specific pattern.
                if not txt.startswith(("Đại sứ quán ", "Thương vụ ")):
                    txt = re.sub(
                        r"\s+(?:xây dựng|tổ chức|phối hợp|thực hiện|triển khai|đề xuất|đề nghị|kiến nghị|cho rằng|cho biết|"
                        r"nhấn mạnh|chia sẻ|phát biểu|khẳng định|bày tỏ|nêu|đánh giá|thông tin|báo cáo|trao đổi|giải thích|"
                        r"đã|vừa|sẽ|đang|có|là|cho|về|tại)\b.*$", "", txt).strip()
                if len(txt) < 6:
                    continue
                oid = self._org_by_name(txt, "Cơ quan / Tổ chức", None)
                ms.append(Mention("ORG", m.start(), m.start() + len(txt), s[m.start():m.start() + len(txt)], oid, conf=0.85, via="ext_org"))
        return _dedup(ms)

    def find_persons_raw(self, s: str, blocked: list[Mention]) -> list[tuple[int, int, str]]:
        masked = list(s)
        for o in blocked:
            masked[o.start:o.end] = "#" * (o.end - o.start)
        for m in self.prov_any_re.finditer(s):
            masked[m.start(1):m.end(1)] = "#" * (m.end(1) - m.start(1))
        for m in COUNTRY_RE.finditer(s):
            # Không che âm tiết cuối tên người Việt trùng tên quốc gia (vd: Lê Thị Nga, Trần Tuấn Anh, Nguyễn Văn Đức)
            if m.group(0) in ("Nga", "Mỹ", "Đức", "Anh", "Pháp", "Áo", "Úc") and re.search(rf"[{UP}][{LO}]+\s+$", s[max(0, m.start() - 15):m.start()]):
                continue
            masked[m.start():m.end()] = "#" * (m.end() - m.start())
        masked = "".join(masked)
        out = []
        for m in NAME_RE.finditer(masked):
            a, b = m.start(), m.end()
            # Bỏ qua đối tượng viết tắt chữ cái đơn lẻ trong bản án / phóng sự (vd: "ông Nguyễn Văn A.", "Bà Nguyễn Thị L,")
            if INITIAL_AFTER_RE.match(s[b:]):
                continue
            # Bỏ qua tên chứa ký tự ngoại lai không có trong tiếng Việt
            if FOREIGN_NAME_CHAR_RE.search(m.group(0)):
                continue
            parts = m.group(0).split()
            # "Chủ tịch Hà Nội Vũ Đại Thắng": tên tỉnh (Hà Nội, Hà Tĩnh...) đứng liền trước tên người, âm "Hà" bị nhận là họ
            # -> bỏ phần tên tỉnh, giữ phần tên người phía sau (cần >= 2 âm tiết bắt đầu bằng họ)
            if len(parts) >= 4 and " ".join(parts[:2]) in self.prov_names_2syl and m.group(0) not in self.per_lookup:
                sub = NAME_RE.match(masked, a + len(" ".join(parts[:2])) + 1)
                if not sub:
                    continue
                a = sub.start()
                parts = sub.group(0).split()
            # Bỏ qua tên cụt 2 âm tiết chỉ gồm họ + đệm nữ ("Thị") hoặc âm tiết hành chính ("Đoàn Kiểm", "Võ Sở")
            if len(parts) == 2 and (parts[1] == "Thị" or (m.group(0) not in self.per_lookup and parts[1] in {
                "Kiểm", "Sở", "Cục", "Vụ", "Ban", "Phòng", "Ủy", "Đoàn", "Bộ", "Hội", "Tổ", "Viện", "Tòa",
            })):
                continue
            # Chỉ cắt khi phần sau bắt đầu một chức danh, như "Phạm Minh Chính Chủ tịch".
            # Một tiền tố có trong gazetteer vẫn có thể là phần đầu của họ tên đầy đủ.
            if m.group(0) not in self.per_lookup:
                for k in range(len(parts) - 1, 1, -1):
                    prefix = " ".join(parts[:k])
                    if prefix in self.per_lookup and TITLE_START_RE.match(s[a + len(prefix):]):
                        parts = parts[:k]
                        break
            name = " ".join(parts)
            # Khắc phục lỗi chính tả phóng viên viết thường âm tiết cuối (ví dụ "Hồ Văn niên" -> "Hồ Văn Niên")
            if name not in self.per_lookup and len(parts) in (2, 3):
                m_low = re.match(r"^\s+([a-zđàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]+)", s[a + len(name):])
                if m_low:
                    cand = name + " " + m_low.group(1).capitalize()
                    if cand in self.per_lookup:
                        name = cand
            out.append((a, a + len(name), name))
        return out

    def appositive_before(self, s: str, pos: int, orgs_by_end: dict[int, Mention]):
        """Phân tích ngược cụm chức danh trước tên tại pos -> (vị trí bắt đầu cụm, [(chức danh, org_id, mention)])."""
        roles, cur, start, chain = [], pos, pos, False
        for _ in range(8):
            seg = s[:cur]
            m = RANK_HON_END_RE.search(seg)
            if m:
                cur = start = m.start("t"); chain = True
                continue
            core = seg.rstrip()
            if chain and core.endswith(","):
                core = core[:-1].rstrip()
            fm = FILLER_END_RE.search(core)
            if fm:
                core = core[:fm.start()].rstrip()
            org = orgs_by_end.get(len(core))
            t_end = org.start if org else len(core)
            bare = None
            if not org:
                bm = BARE_END_RE.search(core)
                if bm:
                    bare, t_end = bm.group("u"), bm.start("u")
            tm = TITLE_END_RE.search(s[:t_end])
            if not tm or not tm.group("t")[0].isupper() or (not org and not bare and len(core) != tm.end("t") and s[tm.end("t"):len(core)].strip()):
                break
            t_start = tm.start("pre") if tm.group("pre") else tm.start("t")
            if LIST_DASH_BEFORE_RE.search(s[:t_start]):
                # "ông A - Giám đốc Sở X, ông B": chức danh là đồng vị ngữ của A (người trước), không phải của B
                break
            if org is not None and SUBUNIT_AFTER_RE.match(s[org.end:]):
                break
            roles.append((_role(tm, org), org.id if org else None, org) if not bare else (_role(tm, None), "BARE:" + bare, None))
            cur = start = tm.start("pre") if tm.group("pre") else tm.start("t"); chain = True
        return start, roles

    def appositive_after(self, s: str, end: int, orgs_by_start: dict[int, Mention]):
        roles, cur = [], end
        for k in range(5):
            # dấu phẩy, hoặc gạch nối trong danh sách "ông A - Giám đốc Sở X" (chỉ ở vị trí đầu tiên)
            m = re.match(r"\s*,\s*", s[cur:]) or (re.match(r"\s+[-–]\s+", s[cur:]) if k == 0 else None)
            if not m:
                break
            p = cur + m.end()
            tm = TITLE_START_RE.match(s[p:])
            if not tm or not tm.group("t")[0].isupper():
                break
            t_end = p + tm.end("t")
            sp = re.match(r"\s*", s[t_end:]).end()
            org = orgs_by_start.get(t_end + sp)
            if org:
                if SUBUNIT_AFTER_RE.match(s[org.end:]):
                    # "Giám đốc NHNN Chi nhánh Khu vực 2", "Giám đốc Viettel Asset": đơn vị con, không phải cơ quan mẹ
                    break
                roles.append((_role(tm, org), org.id, org)); cur = org.end
                continue
            bm = BARE_START_RE.match(s[t_end:])
            if bm:
                roles.append((_role(tm, None), "BARE:" + bm.group("u"), None)); cur = t_end + bm.end()
                continue
            roles.append((_role(tm, None), None, None)); cur = t_end
        # cụm chức danh sau tên mà ngay sau đó là tên người khác -> thuộc người sau (danh sách), bỏ
        if roles and NAME_RE.match(s[cur:].lstrip(" ")) and not s[cur:].lstrip(" ").startswith((",", ";")):
            return end, []
        return cur, roles


def _role(tm, org) -> str:
    """Chức danh hiển thị: 'Trưởng' + 'Ban Tổ chức TW' -> 'Trưởng ban'; giữ tiền tố 'nguyên'."""
    t = tm.group("t")
    if t in ("Trưởng", "Phó Trưởng") and org is not None:
        t = t + " " + org.text.split()[0].lower()
    pre = (tm.group("pre") or "").strip().lower()
    pre = {"cựu": "nguyên", "cố": "nguyên"}.get(pre, pre)
    return (pre + " " + t) if pre else t


def _dedup(ms: list[Mention]) -> list[Mention]:
    """Giữ mention dài nhất khi chồng lấn."""
    ms.sort(key=lambda m: (-(m.end - m.start), m.start))
    keep = []
    for m in ms:
        if all(m.end <= k.start or m.start >= k.end for k in keep):
            keep.append(m)
    keep.sort(key=lambda m: m.start)
    return keep


class DocContext:
    """Trạng thái theo bài: tên người đã thấy -> id; (chức danh, cơ quan) -> người gần nhất."""

    def __init__(self):
        self.name2pid: dict[str, str] = {}
        self.title2pid: dict[tuple[str, str | None], str] = {}


def resolve_role_org(title: str, org_id: str | None, lk: Linker) -> str | None:
    if org_id == "org:ban_chap_hanh_trung_uong_dang" and title.endswith("Bí thư") and "Phó" not in title \
            and "Tổng" not in title:
        return lk.org_lookup.get("ban bí thư", org_id)
    if org_id:
        return org_id
    imp = IMPLICIT.get(title)
    if imp:
        return lk.org_lookup.get(imp.lower())
    return None


CENTRAL_ROLE_HINTS = (
    "tổng bí thư", "chủ tịch nước", "thủ tướng", "phó thủ tướng", "chủ tịch quốc hội",
    "phó chủ tịch quốc hội", "bộ trưởng", "thứ trưởng", "ủy viên bộ chính trị",
    "bí thư trung ương đảng", "trưởng ban", "chánh án", "viện trưởng", "tổng kiểm toán",
    "tổng thanh tra", "thống đốc",
)


def _temporal_org_score(
    tenures: list[tuple[int | None, int | None, bool]],
    doc_year: int | None,
    is_former: bool,
) -> tuple[float, str]:
    """Đánh giá mức độ tương thích thời gian giữa ngày bài báo (doc_year) và khoảng nhiệm kỳ (start, end, current)."""
    if doc_year is None or not tenures:
        return 0.0, ""
    dated = [t for t in tenures if t[0] is not None or t[1] is not None or t[2]]
    if not dated:
        return 0.0, ""
    for s_yr, e_yr, is_cur in dated:
        eff_s = s_yr if s_yr is not None else 1990
        eff_e = 2027 if is_cur else (e_yr if e_yr is not None else eff_s + 5)
        if not is_former and (eff_s - 1) <= doc_year <= (eff_e + 1):
            return 2.5, "time_ok"
        if is_former and e_yr is not None and doc_year >= e_yr:
            return 1.5, "time_former"
    # Bài báo ghi đương nhiệm tại năm doc_year nhưng mọi nhiệm kỳ tại cơ quan này của ứng viên đều lệch hẳn
    if not is_former:
        return -3.0, "time_conflict"
    return 0.0, ""


def disambiguate_person(
    name: str,
    roles: list[tuple[str, str | None, Mention | None]],
    role_orgs: set[str],
    role_provs: set[str],
    cands: set[str],
    n_syl: int,
    has_title: bool,
    lk: Linker,
    doc_date: str = "",
) -> tuple[str | None, str]:
    """Phân giải đồng âm (nhiều nhân vật trùng tên) dựa trên chức vụ + cơ quan + địa phương + thời gian bài báo.

    Nguyên tắc:
      1. Loại ứng viên lịch sử (sinh trước 1930 / VNCH).
      2. Chấm điểm từng ứng viên theo:
         - Khớp chính xác cơ quan (org_id): +4.0
         - Khớp thời gian nhiệm kỳ tại cơ quan đó theo ngày bài báo: +2.5 (đương nhiệm) / +1.5 (nguyên) / -3.0 (xung đột thời gian)
         - Khớp chức vụ trung ương / chức danh cụ thể: +2.5 / +1.5
         - Khớp địa bàn tỉnh/thành phố: +2.5
         - Phạt xung đột mạnh (-4.0) nếu bài báo nêu chức vụ cấp tỉnh ở tỉnh A,
           trong khi ứng viên chỉ có lịch sử cấp tỉnh ở tỉnh B -> phân tách 2 người khác nhau!
      3. Chọn ứng viên duy nhất đạt ngưỡng điểm rõ ràng; nếu không có ứng viên nào đạt -> tạo nút người mới tách biệt.
    """
    active_cands = [c for c in sorted(cands) if c not in lk.per_historical]
    if not active_cands:
        return None, ""

    doc_year = int(doc_date[:4]) if (doc_date and len(doc_date) >= 4 and doc_date[:4].isdigit()) else None
    role_titles_low = [norm_text(t).lower() for t, _, _ in roles if t]
    is_former = any(rt.startswith(("nguyên ", "cựu ", "cố ")) for rt in role_titles_low)
    role_provs_low = {p.lower() for p in role_provs if p}
    has_central_role = any(any(h in rt for h in CENTRAL_ROLE_HINTS) for rt in role_titles_low)

    scored: list[tuple[float, str, str]] = []
    for c in active_cands:
        c_orgs = lk.per_orgs.get(c, set())
        c_roles = lk.per_roles.get(c, set())
        c_provs = lk.per_provs.get(c, set())
        c_has_central = any(any(h in cr for h in CENTRAL_ROLE_HINTS) for cr in c_roles)

        score = 0.0
        reasons = []
        matched_orgs = (c_orgs & role_orgs) if role_orgs else set()
        if matched_orgs:
            score += 4.0
            reasons.append("org")
            # Đánh giá tương thích thời gian trên các cơ quan trùng khớp
            t_scores = [
                _temporal_org_score(lk.per_org_tenures.get(c, {}).get(oid, []), doc_year, is_former)
                for oid in matched_orgs
            ]
            if t_scores:
                best_t, t_tag = max(t_scores, key=lambda x: x[0])
                if best_t != 0.0:
                    score += best_t
                    reasons.append(t_tag)
        if role_provs_low and (c_provs & role_provs_low):
            score += 2.5
            reasons.append("prov")
        if role_titles_low and c_roles:
            for rt in role_titles_low:
                if any(rt in cr or cr in rt for cr in c_roles if len(cr) >= 5):
                    score += 2.5 if has_central_role else 1.5
                    reasons.append("role")
                    break
        # Phạt xung đột tỉnh: bài báo ghi rõ chức vụ tỉnh X, ứng viên chỉ gắn với tỉnh Y (không phải lãnh đạo TW)
        if role_provs_low and c_provs and not (role_provs_low & c_provs) and not (has_central_role and c_has_central):
            score -= 4.0
            reasons.append("prov_conflict")

        scored.append((score, c, "+".join(reasons) or "base"))

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_id, best_reason = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else -99.0

    if len(active_cands) == 1:
        if best_score < 0 or ("time_conflict" in best_reason and best_score < 2.5):
            # Có xung đột tỉnh hoặc xung đột thời gian rõ ràng -> người khác trùng tên
            return None, "homonym_conflict"
        if best_score >= 1.5 or n_syl >= 3 or has_title:
            return best_id, f"gazetteer:{best_reason}"
        return None, ""

    # Nhiều ứng viên trùng tên: yêu cầu bằng chứng ngữ cảnh rõ ràng (chức vụ / cơ quan / tỉnh / thời gian)
    if best_score >= 2.5 and (best_score - second_score) >= 1.5:
        return best_id, f"gazetteer+disambig:{best_reason}"
    return None, "homonym_ambiguous"


def analyse_sentence(s: str, lk: Linker, ctx: DocContext, doc_date: str = "") -> list[Mention]:
    orgs = lk.find_orgs(s)
    by_end = {o.end: o for o in orgs}
    by_start = {o.start: o for o in orgs}
    raw = lk.find_persons_raw(s, orgs)
    persons = []
    for a, b, name in raw:
        if (NOT_PERSON_BEFORE_RE.search(s[max(0, a - 25):a]) or
            name in HISTORICAL_OR_FOREIGN or
            (name not in lk.per_lookup and COUNTRY_BEFORE_RE.search(s[max(0, a - 35):a]))):
            continue
        start, roles_b = lk.appositive_before(s, a, by_end)
        end, roles_a = lk.appositive_after(s, b, by_start)
        if name not in lk.per_lookup and re.search(rf"\b(?:{COUNTRIES})\b", s[b:end]):
            continue
        if roles_a and not roles_b and SPEAKER_AFTER_RE.match(s[end:]) and WITH_BEFORE_RE.search(s[max(0, a - 30):a]):
            # "Với ông X, Bí thư Tỉnh ủy Y đề nghị ...": chức danh là của người phát biểu (chủ ngữ), không phải của X
            end, roles_a = b, []
        if roles_b:
            # đã có chức danh đứng trước tên -> cụm sau tên là của người khác trong danh sách
            # ("Tổng Bí thư Tô Lâm, Thủ tướng Chính phủ, Chủ tịch Quốc hội ...")
            end, roles_a = b, []
        roles = roles_b + roles_a
        chain_prov = next((lk.org_prov.get(oid) or lk.new_orgs.get(oid, {}).get("province")
                           for _, oid, _ in roles if oid and not oid.startswith("BARE:")
                           and (lk.org_prov.get(oid) or lk.new_orgs.get(oid, {}).get("province"))), "")
        fixed = []
        for t, oid, om in roles:
            if oid and oid.startswith("BARE:"):
                u = oid[5:]
                oid = None
                if chain_prov:
                    if u == "Thành ủy" and chain_prov not in lk.central:
                        # "Bí thư Thành ủy" ở tỉnh không phải TP trực thuộc TW = Thành ủy thành phố thuộc tỉnh, không phải Tỉnh ủy
                        oid = None
                    elif u in ("Tỉnh ủy", "Thành ủy"):
                        oid = lk._party_org("", u, chain_prov)[0]
                    elif u not in ("tỉnh", "thành phố"):
                        body = re.sub(r"\s*(tỉnh|thành phố)$", "", u)
                        oid = lk._prov_org(body, chain_prov)[0]
            fixed.append((t, resolve_role_org(t, oid, lk), om))
        # Một cơ quan chỉ giữ chức danh gần tên nhất: "... và Trưởng Ban Tổ chức TW, Phó Trưởng Ban Tổ chức TW Hà Minh Hải"
        # (chuỗi trước dấu phẩy là của người khác; không ai vừa là cấp trưởng vừa là cấp phó cùng cơ quan)
        seen_org, dedup = set(), []
        for t, oid, om in fixed:
            if oid and oid in seen_org:
                continue
            seen_org.add(oid)
            dedup.append((t, oid, om))
        roles = dedup
        has_title = bool(roles) or bool(RANK_HON_END_RE.search(s[:a]))
        # Danh sách nhiều người nối tiếp nhau sau cùng một kính ngữ/chức danh ("các ông, bà A và B", "các đồng chí A, B và C")
        if not has_title and persons:
            prev_p = persons[-1]
            between_p = s[prev_p.end:a]
            if re.fullmatch(r"\s*(?:,|;|và|,\s*và)\s*", between_p):
                has_title = True
        n_syl = len(name.split())
        pid, via, conf = None, "", 1.0
        cands = lk.per_lookup.get(name)
        role_orgs = {r[1] for r in roles if r[1]}
        role_provs = {lk.org_prov.get(o) or lk.new_orgs.get(o, {}).get("province", "") for o in role_orgs} - {""}
        if name in ctx.name2pid:
            pid, via = ctx.name2pid[name], "doc"
        elif cands:
            pid, via = disambiguate_person(name, roles, role_orgs, role_provs, cands, n_syl, has_title, lk, doc_date=doc_date)
        if not pid and (role_orgs or has_title) and n_syl >= 2 and name not in ctx.name2pid:
            prov = next(iter(sorted(role_provs)), "")
            pid = "per:news:" + slug(name) + ("__" + slug(prov) if prov else "")
            via = "news:homonym_split" if cands else "news"
            conf = 0.9 if role_orgs else 0.85
            lk.new_persons.setdefault(pid, {"id": pid, "name": name, "wiki_title": "", "wikidata": "",
                                            "birth_year": "", "hometown": "", "source": "news"})
        if not pid:
            continue
        ctx.name2pid[name] = pid
        for t, oid, om in roles:
            if om is not None:
                om.absorbed = True
            ctx.title2pid[(t, oid)] = pid
            if oid:
                ctx.title2pid.setdefault((t, None), pid)
        persons.append(Mention("PER", a, b, name, pid, conf=conf,
                               roles=[(t, oid) for t, oid, _ in roles if oid], via=via, span=(start, end)))
    # chức danh đứng một mình -> đồng tham chiếu
    covered = [p.span for p in persons]
    for m in TITLE_ANY_RE.finditer(s):
        a, b = m.start("t"), m.end("t")
        if any(x <= a < y for x, y in covered):
            continue
        t = m.group("t")
        if a > 0 and s[max(0, a - 7):a].strip().lower() in ("nguyên", "quyền", "tân", "cựu", "cố", "các", "những", "hai", "ba"):
            continue
        if re.search(r"(?:giữ chức|chức vụ|chức danh|các chức|chức|làm|vị trí|cương vị|bầu|bầu giữ chức|ứng cử|đề cử|"
                     r"phê chuẩn|bổ nhiệm|miễn nhiệm|thôi giữ chức|danh sách|là|nhiệm vụ|nguyên|và|hàm)\s*(?:đồng chí\s*)?$",
                     s[max(0, a - 25):a]):
            continue  # chức danh là nội dung (giữ chức Thủ tướng), không phải người
        sp = re.match(r"\s*", s[b:]).end()
        org = by_start.get(b + sp)
        nxt = s[(org.end if org else b):][:40]
        if NAME_RE.match(nxt.lstrip()) or re.match(r"\s*(các|những|cấp|của|hai|ba|nước)\b", nxt):
            continue
        if not org and re.match(rf"\s+[{UP}]", nxt) and not by_start.get(b + sp):
            continue  # "Thủ tướng Lào ...", "Chủ tịch Tập Cận Bình" -> không phải chức danh VN đứng một mình
        oid = resolve_role_org(t, org.id if org else None, lk)
        pid = ctx.title2pid.get((t, oid)) or (ctx.title2pid.get((t, None)) if not org else None)
        if pid and (t in IMPLICIT or org):
            if org:
                org.absorbed = True
            e = org.end if org else b
            persons.append(Mention("PER", a, e, s[a:e], pid, conf=0.85, via="coref", span=(a, e)))
            covered.append((a, e))
        elif not pid and t in IMPLICIT and not org and oid:
            # "Thủ tướng Chính phủ ban hành..." không rõ người -> coi là cơ quan ngầm định
            orgs.append(Mention("ORG", a, b, t, oid, conf=0.8, via="title"))
    for o in orgs:
        if any(p.span[0] <= o.start and o.end <= p.span[1] for p in persons):
            o.absorbed = True
    ments = sorted(orgs + persons, key=lambda x: x.start)
    return ments


def _org_prov(lk: Linker, oid: str) -> str:
    return lk.org_prov.get(oid, "")
