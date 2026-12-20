"""Bộ phân tích chuỗi chức danh -> sự kiện GIU_CHUC_VU (người, chức danh, cơ quan), thuần luật, không cần gazetteer.

Khác appositive_before/after trong ner_link.py (chỉ giữ chức vụ khi cơ quan đã có trong gazetteer), module này
lấy tên cơ quan trực tiếp từ văn bản nên bắt được cơ quan lạ ("Tỉnh đoàn Khánh Hòa", "UBND TP.Đồng Nai").

Các dạng được xử lý:
  A. chức danh trước tên, có thể nhiều đoạn:  "Phó Bí thư Tỉnh ủy, Chủ tịch HĐND tỉnh Phú Thọ Bùi Đức Hinh"
  B. chức danh sau tên / trong ngoặc:        "ông X, Ủy viên BCH Đảng bộ ... nhiệm kỳ 2025-2030, Phó Chủ tịch ..."
                                              "Nguyễn Bá Hoan (SN 1967, cựu Thứ trưởng Bộ ...)"
  C. nhiều người cùng chức danh:              "3 Phó bí thư gồm các ông A, B và C"
  D. quá trình công tác:                      "ông từng kinh qua ... Chánh Văn phòng UBND tỉnh, ... và Bí thư Thành ủy Cao Bằng"
                                              "Ông X từng công tác tại ...; Phó Tổng Giám đốc Y (1998-2014); ..."
     (chủ thể là đại từ -> người được nêu tên gần nhất trong 2 câu ngữ cảnh)
Chỉ nhận chủ thể có họ Việt (người nước ngoài bỏ qua).
Ngoài ra: chức danh viết thường ("Phó bí thư"), tên cơ quan rút gọn ("Bộ trưởng Công Thương" -> "Bộ Công Thương",
"Trưởng Ban Tổ chức Trung ương" -> "Ban Tổ chức Trung ương"), cơ quan trơn được bổ sung tỉnh từ cùng chuỗi/câu/ngữ cảnh
("Tỉnh ủy" -> "Tỉnh ủy Phú Thọ").

  extract_giu(sentence, persons, context=()) -> [{"type","agent","target","role","src"}]
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ner_link import ALL_TITLES, COUNTRY_RE, IMPLICIT, NAME_RE, SURNAMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GIU = "GIU_CHUC_VU"

EXTRA_TITLES = ["Ủy viên Bộ Chính trị", "Ủy viên Ban Bí thư", "Ủy viên Ban Chấp hành", "Ủy viên Trung ương",
                "Chủ tịch Quốc hội", "Phó Chủ tịch Quốc hội", "Tổng Thư ký Quốc hội", "Đại biểu HĐND",
                "Trưởng phòng", "Phó Trưởng phòng", "Hiệu trưởng", "Phó Hiệu trưởng", "Đại biểu"]
# chức danh đã chứa tên cơ quan -> cơ quan khi không có cơ quan đi kèm
EMBEDDED_ORG = {"Ủy viên Bộ Chính trị": "Bộ Chính trị", "Ủy viên Ban Bí thư": "Ban Bí thư",
                "Ủy viên Trung ương": "Ban Chấp hành Trung ương Đảng", "Chủ tịch Quốc hội": "Quốc hội",
                "Phó Chủ tịch Quốc hội": "Quốc hội", "Tổng Thư ký Quốc hội": "Quốc hội",
                "Đại biểu Quốc hội": "Quốc hội"}
TITLES = sorted(set(ALL_TITLES) | set(EXTRA_TITLES), key=lambda x: (-len(x), x.swapcase()))
_CANON = {t.lower(): t for t in TITLES}
PRE = r"(?:(?P<pre>nguyên|cựu|quyền|tân|cố)\s+)?"
TITLE_RE = re.compile(rf"(?<![\w]){PRE}(?P<t>{'|'.join(map(re.escape, TITLES))})(?![\w])", re.I)
TITLE_AT_START = re.compile(rf"^\s*(?:(?:ông|bà|đồng chí|anh|chị)\s+)?{PRE}(?P<t>{'|'.join(map(re.escape, TITLES))})(?![\w])", re.I)
HON_END = re.compile(r"(?:\s|^)(?:ông|bà|anh|chị|đồng chí|các đồng chí|các ông|các bà|đại biểu|"
                     r"đại tướng|thượng tướng|trung tướng|thiếu tướng|đại tá|thượng tá|trung tá|thiếu tá|"
                     r"tiến sĩ|thạc sĩ|giáo sư|phó giáo sư|TS\.?|ThS\.?|GS\.?|PGS\.?(?:\s*TS\.?)?)\s*$", re.I)
FILLER_RE = re.compile(r"\s*(?:nhiệm kỳ\s*\d{4}\s*[-–]\s*\d{4}|khóa\s+[IVXLC]+|khoá\s+[IVXLC]+|\(?\s*SN\s*\d{4}\s*\)?)\s*$",
                       re.I)

# âm tiết viết thường được phép nằm trong tên cơ quan; gặp âm tiết thường khác -> hết tên cơ quan
ORG_LOWER = set("""và nhân dân tỉnh thành phố huyện xã phường quận thị trấn đặc khu trung ương nhà nước cấp khu
công nghiệp quản lý thường vụ trực chấp hành đảng bộ ủy kiểm tra sát tòa án chính trị quốc phòng an ninh đại biểu
hội đồng mặt trận tổ việt nam văn xã phát triển nông thôn môi trường đầu tư kế hoạch giáo dục đào tạo y tế khoa học
công nghệ thông tin truyền tài chính ngân sách hóa thể thao du lịch lao động thương binh dự giao vận tải sự
nghiệp đoàn thanh niên liên hiệp phụ nữ hội tuyên giáo dân tộc tôn ngoại vụ tư pháp nội xây dựng chỉ huy quân
cảnh sát điều hình tổng cục vụ viện ban phòng sở chuyên trách kinh tế pháp chế thường trực ngân hàng phủ cán
lực lượng vũ trang biên giới hải quan thuế kho bạc bảo hiểm báo đài tiếng nói thông tấn học trường đại bệnh quy
kiến trúc đô thị sắt đường thủy hàng không năng điện dầu khí khoáng sản cứu hộ nạn phòng chống thiên tai chức
ty cổ phần tập tâm kỹ thuật kinh doanh sản xuất khai thác dịch""".split())
# âm tiết hành chính được đứng trước một động từ ("UBND tỉnh cho biết"); âm tiết khác của ORG_LOWER đứng trước
# âm tiết thường ngoài ORG_LOWER thì coi là động từ ("... Hà Nội phát biểu", "... Hồ Chí Minh dự và chủ trì")
ADMIN_WORDS = {"tỉnh", "phố", "xã", "phường", "huyện", "quận", "ương", "trấn", "khu", "nước", "phủ", "hội", "dân",
               "bộ", "ủy", "đảng", "tế", "sát", "án", "binh", "nghiệp", "tộc", "niên", "nữ", "vụ", "cục", "sở"}
ORG_JOIN = {"-", "–", "&"}
ORG_BEFORE_NAME = re.compile(r"(?:tỉnh|thành phố|TP\.?|[Tt]ỉnh ủy|[Tt]hành ủy|UBND|HĐND|Sở|Bộ|Ban|Cục|Hội|"
                             r"Trường|Đại học|đường|phố|sông|xã|phường|huyện|quận)\s*$")
BARE_TAIL = re.compile(r"(?:^|\s)(?:tỉnh|thành phố|TP\.?|Tỉnh ủy|Thành ủy|tỉnh ủy|thành ủy)$")
PLURAL_RE = re.compile(rf"(?:\d+|các|hai|ba|bốn|năm)\s+(?P<t>{'|'.join(map(re.escape, TITLES))})(?P<org>[^,;:.]*?)\s+"
                       r"(?:gồm|là)\s+(?:các\s+)?(?:ông|bà|đồng chí)?\s*", re.I)
HIST_RE = re.compile(r"(?P<subj>(?:^|[\s,])(?:ông|bà|đồng chí)\s+)?(?:đã\s+)?(?:từng|lần lượt)\s+"
                     r"(?:công tác|kinh qua|giữ|đảm nhiệm|đảm nhận|làm|là)", re.I)
YEARS_RE = re.compile(r"\(\s*(?:từ\s+)?(?:năm\s+)?\d{4}[^)]*\)")
VN_SURNAMES = set(SURNAMES) | {"Lữ", "Khổng", "Mẫn", "Ông", "La", "Ma", "Phí", "Cù", "Đồng", "Hàn", "Hán", "Văn", "Yên"}


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


@lru_cache(maxsize=1)
def _provinces() -> list[str]:
    pc = json.loads((ROOT / "config" / "provinces_2025.json").read_text(encoding="utf-8"))
    names = set(pc["central_cities"]) | set(pc["merge"]) | {o for v in pc["merge"].values() for o in v}
    names |= {"TP.HCM", "TPHCM", "TP HCM", "Hồ Chí Minh"}
    return sorted(names, key=len, reverse=True)


@lru_cache(maxsize=1)
def _prov_re():
    return re.compile(r"(?<![\w])(?P<p>" + "|".join(map(re.escape, _provinces())) + r")(?![\w])")


def _last_province(texts) -> str:
    for t in reversed([x for x in texts if x]):
        ms = list(_prov_re().finditer(t))
        if ms:
            return ms[-1].group("p")
    return ""


def _canon_title(t: str) -> str:
    return _CANON.get(t.lower(), t)


def _org_prefix(text: str) -> str:
    """Phần đầu của text còn là tên cơ quan: âm tiết viết hoa / có chữ số / thuộc ORG_LOWER / dấu nối."""
    out = []
    toks = text.split()

    def ok(c: str) -> bool:
        return bool(c) and (c[0].isupper() or c[0].isdigit() or c.lower() in ORG_LOWER or c in ORG_JOIN)

    for i, tok in enumerate(toks):
        core = tok.strip(",;:()\"“”")
        if not core:
            break
        if ok(core) and core[0].islower() and core not in ADMIN_WORDS:
            nxt = toks[i + 1].strip(",;:()\"“”") if i + 1 < len(toks) and tok == core else ""
            if core == "dự" and nxt != "án":
                break
            if nxt and nxt[0].islower() and not ok(nxt):
                break  # âm tiết thường + động từ phía sau -> đã hết tên cơ quan
        if ok(core):
            out.append(tok)
            if tok != core and tok[-1] in ",;:)":  # dấu câu dính cuối token
                break
        else:
            break
    while out and (out[-1].lower() in {"và", "-", "–", "của", "các"}):
        out.pop()
    return " ".join(out).strip(" ,;:()\"“”")


def _expand_org(title: str, org: str) -> str:
    """Bộ trưởng + 'Công Thương' -> 'Bộ Công Thương'; Trưởng Ban + 'Tổ chức TW' -> 'Ban Tổ chức TW'."""
    tl, ol = title.lower(), org.lower()
    if not org:
        return IMPLICIT.get(title) or EMBEDDED_ORG.get(title, "")
    for head, tails in (("Bộ", ("bộ trưởng", "thứ trưởng")), ("Ban", ("trưởng ban",)),
                        ("Văn phòng", ("chánh văn phòng",)), ("Cục", ("cục trưởng",)),
                        ("Vụ", ("vụ trưởng",)), ("Viện", ("viện trưởng",)), ("Phòng", ("trưởng phòng",)),
                        ("Đảng ủy", ("bí thư đảng ủy",)), ("Đảng đoàn", ("bí thư đảng đoàn",)),
                        ("Ban cán sự đảng", ("bí thư ban cán sự đảng", "ủy viên ban cán sự đảng"))):
        if any(tl.endswith(x) for x in tails) and not ol.startswith(head.lower()):
            return f"{head} {org}"
    return org


def _role(m) -> tuple[str, str]:
    t = _canon_title(m.group("t"))
    pre = (m.group("pre") or "").lower()
    pre = {"cựu": "nguyên", "cố": "nguyên"}.get(pre, pre)
    return t, pre


def _parse_segment(seg: str, at_start: bool, full_match: bool = False):
    """Đoạn 'chức danh + cơ quan' -> (title, pre, org) hoặc None.

    at_start: chức danh phải đứng đầu đoạn (sau kính ngữ); ngược lại lấy chức danh đầu tiên mà phần sau nó
    toàn là tên cơ quan (đoạn chức danh trước tên người, ví dụ 'Sáng 24/9 Phó bí thư ... Hà Nội').
    full_match: khi duyệt ngược chuỗi chức danh trước tên người, bắt buộc toàn bộ đoạn phải là chức danh + cơ quan
    (không được bỏ qua mệnh đề động từ phía sau như 'Trưởng Đoàn ĐBQH ... khẳng định ... chỉ đạo của Tổng Bí thư')."""
    seg = FILLER_RE.sub("", seg.strip())
    if at_start:
        m = TITLE_AT_START.match(seg)
        if not m:
            return None
        cands = [m]
    else:
        cands = list(TITLE_RE.finditer(seg))
    for m in cands:
        if not m.group("t")[0].isupper():
            continue  # "tăng trưởng", "đại biểu" viết thường -> không phải chức danh
        rest = FILLER_RE.sub("", seg[m.end():]).strip()
        org = _org_prefix(rest)
        if (not at_start or full_match) and org != rest.strip(" ,;:()"):
            continue  # còn chữ khác sau cơ quan -> không phải cụm chức danh thuần túy
        t, pre = _role(m)
        # chức danh dài hơn có thể đã nuốt một phần tên cơ quan ("Chủ nhiệm Ủy ban Kiểm tra" + "Tỉnh ủy X")
        return t, pre, _expand_org(t, org)
    return None


def _split_segments(text: str) -> list[str]:
    """Tách theo , ; và theo ' và ' khi phía sau bắt đầu bằng chức danh."""
    parts = re.split(r"\s*[,;]\s*", text)
    out = []
    for p in parts:
        while True:
            m = re.search(r"\s+và\s+(?=" + TITLE_AT_START.pattern.lstrip("^") + ")", p, re.I)
            if not m:
                break
            out.append(p[:m.start()])
            p = p[m.end():]
        out.append(p)
    return out


def _fill_province(org: str, chain_orgs: list[str], sentence: str, context) -> str:
    if not org or not BARE_TAIL.search(org):
        return org
    prov = _last_province(chain_orgs) or _last_province([sentence]) or _last_province(list(context))
    if not prov:
        return org
    return f"{org} {prov}"


def _person_spans(sentence: str, persons) -> list[tuple[int, int, str]]:
    spans = []
    for name in {nfc(p).strip() for p in persons if p and p.strip()}:
        if name.split()[0] not in VN_SURNAMES:
            continue  # chỉ người Việt Nam (Lawrence Wong, Sonexay Siphandone ... bỏ)
        for m in re.finditer(rf"(?<![\w]){re.escape(name)}(?![\w])", sentence):
            spans.append((m.start(), m.end(), name))
    # Đánh dấu các khoảng địa danh đứng sau từ chỉ đơn vị hành chính ("tỉnh An Giang", "TP. Tây Ninh", "Thành ủy Bắc Ninh")
    # để âm tiết cuối của tỉnh ("Giang", "Ninh", "Bình"...) không dính vào họ tên người đứng ngay sau ("Giang Lê Văn Phước").
    prov_re = _prov_re()
    admin_prov_spans = []
    for pm in prov_re.finditer(sentence):
        before_p = sentence[max(0, pm.start() - 22):pm.start()]
        if ORG_BEFORE_NAME.search(before_p):
            admin_prov_spans.append((pm.start(), pm.end()))
    pos = 0
    while True:
        m = NAME_RE.search(sentence, pos)
        if not m:
            break
        # Nếu bắt đầu bên trong một cụm địa danh hành chính ("tỉnh An [Giang] Lê Văn Phước"), nhảy qua hết địa danh để dò tên người thật
        hit_ap = next((pe for ps, pe in admin_prov_spans if ps <= m.start() < pe), None)
        if hit_ap is not None:
            pos = hit_ap
            continue
        pm = prov_re.match(sentence, m.start()) or COUNTRY_RE.match(sentence, m.start())
        if pm and pm.end() < m.end():
            pos = pm.end()
            continue
        pos = m.end()
        if pm or m.group(0).split()[0] not in VN_SURNAMES or \
                ORG_BEFORE_NAME.search(sentence[max(0, m.start() - 15):m.start()]):
            continue  # "Thành ủy Cao Bằng", "tỉnh Hà Tĩnh": địa danh trùng dạng họ tên
        if not any(a <= m.start() < b for a, b, _ in spans):
            spans.append((m.start(), m.end(), m.group(0)))
    spans.sort()
    # bỏ span nằm trong span dài hơn
    keep = [s for s in spans if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in spans)]
    return keep


def _has_name(text: str, spans, lo: int, hi: int) -> bool:
    return any(lo <= a < hi or lo < b <= hi for a, b, _ in spans)


def _ev(agent, title, pre, org, src):
    role = f"{title} ({pre})" if pre else title
    return {"type": GIU, "agent": agent, "target": org, "role": role, "src": src}


def extract_giu(sentence: str, persons=(), context=()) -> list[dict]:
    s = nfc(sentence)
    context = [nfc(c) for c in context or []]
    spans = _person_spans(s, persons)
    out = []

    def add(agent, parsed, chain_orgs, src):
        t, pre, org = parsed
        if not org and t in ("Bí thư", "Phó Bí thư", "Phó Bí thư Thường trực"):
            org = "Thành ủy" if re.search(r"(?<![\w])thành phố(?![\w])", s, re.I) else                 "Tỉnh ủy" if re.search(r"(?<![\w])tỉnh(?![\w])", s, re.I) else ""
        org = _fill_province(org, chain_orgs, s, context)
        key = (agent, t.lower(), org.lower())
        if key not in {(e["agent"], e["role"].split(" (")[0].lower(), e["target"].lower()) for e in out}:
            out.append(_ev(agent, t, pre, org, src))

    for i, (a, b, name) in enumerate(spans):
        prev_end = spans[i - 1][1] if i else 0
        next_start = spans[i + 1][0] if i + 1 < len(spans) else len(s)
        got_before = []
        # ---- A. chức danh trước tên
        left = s[prev_end:a]
        hm = HON_END.search(left)
        had_hon_before_name = bool(hm)
        if hm:
            left = left[:hm.start()]
        # Kiểm tra xem tên hiện tại có chuỗi chức danh đồng vị ngữ theo sau (", Chức danh ...") hay không
        right_peek = s[b:next_start]
        m_rp = re.match(r"\s*,\s*", right_peek)
        has_after_title = bool(m_rp and _parse_segment(_split_segments(right_peek[m_rp.end():])[0], at_start=True))
        if left.strip() and not re.search(r"[,;:(]\s*$", left) and not re.search(r"\s(?:và|với|cùng)\s*$", left):
            segs = re.split(r"\s*([,;:(])\s*", left)
            # segs = [text, delim, text, delim, ..., last]
            texts, delims = segs[0::2], segs[1::2]
            # Chặn ăn nhầm appositive phía sau người đứng trước trong danh sách kiểu:
            # "Thượng tướng Vũ Hải Sản, Thứ trưởng Bộ Quốc phòng, Thượng tướng Lương Tam Quang, Thứ trưởng Bộ Công an"
            steals_prev_post_title = (
                prev_end > 0
                and len(texts) == 2
                and not texts[0].strip()
                and delims[0] == ","
                and (has_after_title or had_hon_before_name)
            )
            last = None if steals_prev_post_title else _parse_segment(texts[-1], at_start=False)
            if last:
                got_before.append(last)
                k = len(texts) - 2
                while k >= 0 and delims[k] == ",":
                    # Nếu k == 0 và prev_end > 0 mà texts[0] rỗng (", Chức danh1, Chức danh2 Tên2" ngay sau Tên1),
                    # đây là appositive phía sau Tên1 chứ không phải phía trước Tên2 -> dừng ở đoạn cuối!
                    if k == 0 and prev_end > 0 and not texts[0].strip():
                        break
                    p_full = _parse_segment(texts[k], at_start=True, full_match=True)
                    if p_full:
                        if k == 1 and prev_end > 0 and not texts[0].strip():
                            # Chuỗi mở đầu ngay bằng dấu phẩy sau tên người trước (", UVTW, Bí thư ... Tên2") -> thuộc người trước
                            break
                        got_before.insert(0, p_full)
                        k -= 1
                        continue
                    # Đoạn có mệnh đề phía trước nhưng kết thúc bằng chức danh đứng trước dấu phẩy ("... chỉ đạo của Tổng Bí thư, Chủ tịch nước Tô Lâm")
                    p_tail = _parse_segment(texts[k], at_start=False)
                    if p_tail:
                        got_before.insert(0, p_tail)
                    break
        chain_orgs = [p[2] for p in got_before]
        for p in got_before:
            add(name, p, chain_orgs, "before")
        # ---- B. chức danh sau tên: ", T O, T O" / " - T O, T O" / "(…, T O)"
        right = s[b:next_start]
        m = re.match(r"\s*([,(])\s*|\s+[–-]\s+", right)
        if m:
            paren = m.group(1) == "("
            body = right[m.end():]
            if paren:
                body = body.split(")")[0]
                segs = _split_segments(body)
            else:
                # chấm cuối câu (không phải "TP.Hà Nội"); "2020 - 2025" không phải chỗ ngắt
                cut = re.search(r"\.(?=\s|$)|[:;)]|(?<!\d)\s[–-]\s(?!\d)", body)
                segs = _split_segments(body[:cut.start()] if cut else body)
                if not cut and next_start < len(s):
                    segs = segs[:-1]  # đoạn cuối chạy thẳng tới tên người sau -> chức danh của người sau
            got_after = []
            for seg in segs:
                p = _parse_segment(seg, at_start=True)
                if not p:
                    if paren:
                        continue  # "(SN 1967, cựu Thứ trưởng ...)": bỏ đoạn không phải chức danh trong ngoặc
                    break
                got_after.append(p)
            # chuỗi sau tên mà đi liền tên người khác ("Thủ tướng X, Chủ tịch QH Y") đã bị cắt bởi next_start
            chain_orgs = [p[2] for p in got_after]
            for p in got_after:
                add(name, p, chain_orgs, "after")

    # ---- C. nhiều người cùng chức danh
    for m in PLURAL_RE.finditer(s):
        t = _canon_title(m.group("t"))
        org = _expand_org(t, _org_prefix(m.group("org").strip()))
        tail = s[m.end():]
        names = []
        for a, b, name in spans:
            if a >= m.end() and re.fullmatch(r"[\s,]*(?:và\s+)?(?:(?:ông|bà|đồng chí)\s+)?",
                                             s[(names[-1][1] if names else m.end()):a]):
                names.append((a, b, name))
        for _, _, name in names:
            add(name, (t, "", org), [org], "plural")

    # ---- D. "X từng công tác / kinh qua ...": chủ thể là tên đứng ngay trước, hoặc đại từ -> người gần nhất trong ngữ cảnh
    for hm in HIST_RE.finditer(s):
        before = s[:hm.start()].rstrip()
        agent = next((n for a, b, n in spans if before.endswith(n)), "")
        if not agent and (hm.group("subj") or re.match(r"\s*(?:Ông|Bà|Đồng chí)\s", s)):
            for c in reversed(context):
                ns = [(a, n) for a, _, n in _person_spans(c, persons)]
                if ns:
                    agent = max(ns)[1]
                    break
        if not agent:
            continue
        body = re.split(r"\.(?:\s|$)", s[hm.end():])[0]
        body = re.sub(r"^.*?(?:\bnhư|\bgồm|:)\s+", "", body, count=1)
        parsed = []
        for seg in _split_segments(body):
            current = bool(re.search(r"\(\s*từ\s+(?:năm\s+)?\d{4}\s*\)|đến nay", seg))
            p = _parse_segment(YEARS_RE.sub("", seg), at_start=True)
            if p:
                parsed.append((p[0], p[1] or ("" if current else "nguyên"), p[2]))
        chain_orgs = [p[2] for p in parsed]
        for p in parsed:
            add(agent, p, chain_orgs, "history")
    return out


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(extract_giu(line.strip()), ensure_ascii=False))
