"""Trích xuất quan hệ từ tin tức bằng luật (trigger + ràng buộc kiểu thực thể + khoảng cách).

Đầu vào : data/interim/news_docs.jsonl (preprocess/build_corpus.py)
Đầu ra  : data/processed/edges_news.csv           sự kiện giữ từng event_id; cạnh chức vụ/cấu trúc được gộp
          data/processed/nodes_person_news.csv    người mới phát hiện từ tin tức
          data/processed/nodes_org_news.csv       cơ quan mới (chủ yếu cấp tỉnh)
          data/interim/relation_mentions.jsonl    từng lần trích (câu bằng chứng) – dùng để đánh giá
          data/eval/sample_to_label.csv           200 cạnh mẫu phân tầng theo loại để gán nhãn thủ công

Mỗi luật: trigger regex, kiểu chủ thể (trước trigger), kiểu đối tượng (sau trigger), khoảng cách tối đa,
khoảng trống hợp lệ giữa trigger và đối tượng, dạng bị động ("được/bị ... "), và các mẫu loại trừ.
Các quan hệ đối xứng (theo relation_schema.SYMMETRIC_RELS) được chuẩn hóa thứ tự (min(src, dst), max(src, dst)) khi lưu ở main().
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ner_link import (  # noqa: E402
    HISTORICAL_OR_FOREIGN, SURNAMES, DocContext, Linker, Mention, analyse_sentence, disambiguate_person,
)
from event_identity import EVENT_RELS, assertion_id, explicit_event_date  # noqa: E402
from relation_schema import is_symmetric  # noqa: E402
from textnorm import norm_text, slug  # noqa: E402
from title_chain import extract_giu  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
INTERIM = ROOT / "data" / "interim"
EVAL = ROOT / "data" / "eval"

P, O = "PER", "ORG"
LIST_RELS = {"BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT", "KIEM_TRA"}


def corpus_lines():
    with (INTERIM / "news_docs.jsonl").open(encoding="utf-8") as source:
        yield from source


@dataclass
class Rule:
    rel: str
    trigger: str
    subj: tuple            # kiểu chủ thể cho phép
    obj: tuple             # kiểu đối tượng cho phép
    subj_win: int = 160    # ký tự tối đa từ cuối chủ thể tới trigger
    obj_win: int = 60      # ký tự tối đa từ trigger tới đầu đối tượng
    obj_gap: str = r".*"   # regex fullmatch cho đoạn chữ giữa trigger và đối tượng
    subj_gap_bad: str = r"[;:]|\. "   # không vượt qua dấu này giữa chủ thể và trigger
    neg_before: str = ""   # loại nếu ngay trước trigger khớp (…$)
    neg_after: str = ""    # loại nếu ngay sau trigger khớp (^…)
    passive: bool = False  # cho phép "<đối tượng> được/bị <trigger>"
    conf: float = 0.9
    subj_gap: str = ""     # regex fullmatch cho đoạn giữa chủ thể và trigger (rỗng = không ràng buộc)


GAP_SHORT = r"\s*(?:cho |các |đối với |với |ngay |đồng chí |ông |bà |trực tiếp |lãnh đạo )*\s*"
RULES = [
    Rule("CHU_TRI", r"chủ trì", (P, O), (O,), obj_win=90,
         obj_gap=r"(?:(?!;|\. |, |nghị quyết|Nghị quyết|quyết định|chỉ thị|kết luận của).)*", neg_after=r"^,|^\s*(?:và|,)", neg_before=r"(?:giao|đơn vị|cơ quan|là|được)\s*$"),
    Rule("CHI_DAO", r"chỉ đạo|yêu cầu|đề nghị|giao", (P, O), (O, P), subj_win=45, obj_win=40, obj_gap=GAP_SHORT,
         neg_before=r"(?:Ban|sự|theo|Theo|phát biểu|Phát biểu|dự và|lãnh đạo,|lãnh đạo và|được|đã được|bàn|ngoại|Ngoại|Đoàn|Tổ|chuyển|trao|"
                    r"kết luận,|ý kiến|đúng|nội dung|các|những|nhiệm vụ được|thực hiện)\s*$",
         neg_after=r"^\s*(?:thông|dịch|lưu|ban|tiếp|thương|hữu|nhận|kết|nộp|đất|việc|của|tại|quyết liệt|,)", conf=0.85),
    Rule("BO_NHIEM", r"(?:trao )?(?:quyết định )?(?:bổ nhiệm(?: lại)?|phê chuẩn(?: việc)?(?: bổ nhiệm)?|chỉ định|phân công)",
         (P, O), (P,), subj_win=200, obj_win=120, obj_gap=r"(?:(?!;|\. | cho ).)*", passive=True,
         neg_before=r"(?:quy trình|công tác|việc|về|thẩm quyền|tiêu chuẩn|sự|được giao|nhiệm vụ|không|chưa)\s*$",
         neg_after=r"^\s*(?:kết quả\s+)?(?:miễn nhiệm|cho thôi|bãi nhiệm|miễn)"),
    Rule("DIEU_DONG", r"điều động(?:, bổ nhiệm)?|luân chuyển|biệt phái", (O, P), (P,), subj_win=200, obj_win=100,
         obj_gap=r"(?:(?!;|\. ).)*", passive=True, neg_before=r"(?:công tác|việc|về)\s*$",
         neg_after=r"^\s*(?:lực lượng|phương tiện|xe|máy|cán bộ,|các|nhân lực|\d)"),
    Rule("MIEN_NHIEM", r"miễn nhiệm|bãi nhiệm|cho thôi giữ chức(?: vụ)?|thôi giữ chức(?: vụ)?|cho thôi làm|cho nghỉ hưu|"
                       r"cho thôi tham gia", (O, P), (P,), subj_win=200, obj_win=80, obj_gap=r"(?:(?!;|\. ).)*",
         passive=True, neg_before=r"(?:việc|về|không|chưa|không thực hiện thủ tục|không thực hiện)\s*$"),
    Rule("THANH_TRA", r"[Kk]ết luận thanh tra|[Qq]uyết định thanh tra|thanh tra|kiểm toán", (O,), (O,), subj_win=150, obj_win=100,
         obj_gap=r"(?:(?!;|\. |chỉ đạo|theo |xử lý |năm \d).){0,140}?(?:tại|đối với|trách nhiệm của|trách nhiệm|của)\s*(?:các |Ban Thường vụ |Ban cán sự đảng |Ban Giám đốc )?", neg_before=r"(?:Thanh tra|Tổng|Phó Tổng|Đoàn|đoàn|Kiểm toán|cơ quan|Cơ quan|"
                                              r"Chánh|Phó Chánh|kết luận|Kết luận|công tác|ngành)\s*$",
         neg_after=r"^\s*(?:viên|Chính phủ|Nhà nước|nhà nước|tỉnh|thành phố|Bộ|bộ|khu vực)\b", conf=0.85),
    Rule("KIEM_TRA", r"kiểm tra|giám sát", (O, P), (O, P), subj_win=120, obj_win=110,
         obj_gap=r"(?:\s*(?:,\s*giám sát\s*)?|(?:(?!;|\. |chỉ đạo|theo |của ).){0,90}?(?:đối với|tại)\s*)(?:các |Ban Thường vụ |Ban cán sự đảng |Đảng đoàn |Thường trực |tổ chức đảng |đồng chí )?\s*", neg_before=r"(?:Ủy ban|Đoàn|đoàn|Ban|Tổ|Chủ nhiệm|Phó Chủ nhiệm|ủy ban|công tác|"
                                             r"cơ quan|và|,)\s*$",
         neg_after=r"^\s*(?:viên|,\s*làm việc|và làm việc)", conf=0.85),
    Rule("KY_LUAT", r"thi hành kỷ luật|kỷ luật|cảnh cáo|khiển trách|cách chức|cách tất cả các chức vụ|khai trừ(?: ra)?(?: khỏi Đảng)?",
          (O, P), (P, O), subj_win=200, obj_win=90, obj_gap=r"(?:(?!;|\. ).)*", passive=True,
         neg_before=r"(?:Hội đồng|hình thức|kỷ cương,|kỷ luật,|biện pháp|ý thức|tính|quy định|nội quy|chế tài|nguyên tắc)\s*$",
         neg_after=r"^\s*(?:,\s*kỷ cương|kỷ cương|lao động|tài chính|Đảng là|của Đảng|học sinh|sinh viên)"),
    Rule("LAM_VIEC_VOI", r"(?:thăm và |kiểm tra và |thăm, )?làm việc (?:với|tại)|hội kiến|tiếp xã giao", (P,), (O,),
         subj_win=200, obj_win=50, obj_gap=r"\s*(?:các |lãnh đạo |Ban Thường vụ |Ban cán sự đảng |Thường trực |Đảng ủy )*\s*",
         neg_before=r"(?:buổi|cuộc|khi|thời gian|chương trình|trong)\s*$"),
    Rule("PHOI_HOP", r"phối hợp(?: chặt chẽ)? với|ký kết quy chế phối hợp(?: công tác)?(?: với)?|ký kết chương trình phối hợp(?: với)?|"
                     r"ký quy chế phối hợp(?: với)?|ký kết thỏa thuận hợp tác(?: với)?", (O,), (O,), subj_win=70, obj_win=40,
         obj_gap=r"\s*(?:các |giữa )?\s*", neg_before=r"(?:sự|việc|cơ chế|được)\s*$",
         subj_gap=r"\s*,?\s*(?:(?:đã|sẽ|cần|tiếp tục|chủ động|có trách nhiệm|chủ trì,?|đang|cũng|thường xuyên|trực tiếp|"
                  r"tích cực|khẩn trương|và|đồng thời)\s*,?\s*)*"),
    Rule("BAO_CAO_DE_XUAT", r"báo cáo|kiến nghị|đề xuất với|trình", (P, O), (P, O), subj_win=80, obj_win=45,
         obj_gap=r"\s*(?:lên |tới |với |trước |các |đồng chí |ông |bà )*\s*",
         neg_before=r"(?:theo|Theo|nghe|xem xét|thông qua|dự thảo|bản|nội dung|kết quả|tại|trong|công tác|việc|tờ|Tờ)\s*$",
         neg_after=r"^\s*(?:tình hình|kết quả|công tác|chính trị|tổng kết|sơ kết|tài chính|kinh tế|nghị quyết|dự án|luật|đề án|phương án|về|với các|tại|,)",
         conf=0.85),
    Rule("TIEP_GAP_MAT", r"gặp mặt|trao đổi với|đối thoại với|chúc mừng|tiếp thân mật|tiếp xã giao|hội kiến", (P,), (P,),
         subj_win=110, obj_win=60, obj_gap=r"\s*(?:các |đồng chí |ông |bà |đoàn )*\s*",
         neg_before=r"(?:buổi|cuộc|chương trình|lời|thư|điện|phát biểu|nhân dịp)\s*$",
         neg_after=r"^\s*(?:năm mới|ngày|lễ|nhân dịp|thành công|,)", conf=0.85),
]
for r in RULES:
    r.trig_re = re.compile(r"(?<![\w])(?:" + r.trigger + r")(?![\w])")
    r.neg_b = re.compile(r.neg_before) if r.neg_before else None
    r.neg_a = re.compile(r.neg_after) if r.neg_after else None
    r.gap_re = re.compile(r.obj_gap)
    r.bad_re = re.compile(r.subj_gap_bad)

MEETING_RE = re.compile(r"\s*(?:(?:buổi|cuộc|phiên) )?(?:họp|hội nghị|Hội nghị|phiên họp|Phiên họp|cuộc họp|buổi làm việc|hội thảo|"
                        r"Hội thảo|tọa đàm|Tọa đàm|đối thoại|giao ban|phiên thảo luận|Phiên thảo luận|lễ|Lễ|"
                        r"buổi tiếp|cuộc làm việc|hội nghị trực tuyến|gặp mặt)")
PASSIVE_RE = re.compile(r"(?:được|bị|vừa được|vừa bị|đã được|đã bị|sẽ được|sẽ bị)\s*(?:Bộ Chính trị |Ban Bí thư |Thủ tướng )?$")
AGENT_RE = re.compile(r"^\s*(?:[^,;]{0,60}?)\b(?:bởi|do)\s*$")
DISCIPLINARY_ORG_RE = re.compile(
    r"^(?:Đảng ủy|Chi bộ|Đảng đoàn|Ban cán sự đảng|Tổ chức đảng|Đảng bộ|"
    r"Tỉnh ủy|Thành ủy|Ban Chấp hành Đảng bộ|Ban Thường vụ (?:Tỉnh ủy|Thành ủy))\b",
    re.IGNORECASE,
)
ORG_ACTION_TAIL_RE = re.compile(r"\s(?:hợp tác|phối hợp|làm việc|trao đổi)$", re.I)
WITH_RE = re.compile(r"\s+với\b", re.I)
NOT_SUBJ_RE = re.compile(r"(?:Theo|theo|của|với|cho|tại|Tại|trình|gửi|đối với|giữa|và|cùng)\s*$")
DECISION_OF_RE = re.compile(r"(?:[Qq]uyết định|[Nn]ghị quyết|[Tt]hông báo|[Kk]ết luận|[Cc]hỉ thị)(?: số [^ ,]+)?(?: ngày [^ ,]+)?(?: của)\s*$")
PRESENTER_RE = re.compile(r"trình bày|[Tt]ờ trình|dự thảo|công bố|trao|đọc|thông qua|đề nghị cấp có thẩm quyền|báo cáo")
NO_INTERVENE = {"CHI_DAO", "CHU_TRI", "LAM_VIEC_VOI", "PHOI_HOP", "BAO_CAO_DE_XUAT", "TIEP_GAP_MAT"}
AGENT_RELS = {"BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT", "KIEM_TRA"}
COATTEND_RE = re.compile(
    r"(?<![\w])(?:[Tt]ham dự|[Cc]ùng dự|[Dd]ự (?:buổi lễ|hội nghị|phiên họp|cuộc họp|kỳ họp|đại hội|lễ|buổi làm việc)|"
    r"[Tt]háp tùng|[Đđ]oàn công tác (?:của|do)[^.;:]{0,60}?gồm)\b"
)
COATTEND_LIST_RE = re.compile(r"\s*(?:[^;.!?]{0,115}?\s+)?có\b", re.I)
CONNECT_RE = re.compile(r"[\s,]*(?:(?:tiếp nhận|điều động|luân chuyển|phân công|quyết định|đồng ý|chuẩn y|phê chuẩn|bầu|chỉ định|"
                        r"giới thiệu|và|vừa|đã|chính thức)[\s,]*)*")
SPEECH_RE = re.compile(r"cho biết|cho rằng|nhấn mạnh|khẳng định|nói|chia sẻ|phát biểu|đánh giá|lưu ý|cho hay|thông tin")


def inside(pos: int, ms: list[Mention]) -> bool:
    return any((m.span[0] if m.kind == P and m.span else m.start) <= pos < (m.span[1] if m.kind == P and m.span else m.end)
               for m in ms)


def args(ms: list[Mention], kinds: tuple):
    return [m for m in ms if m.kind in kinds and not m.absorbed]


def extract_sentence(s: str, ms: list[Mention]):
    out = []
    for rule in RULES:
        for t in rule.trig_re.finditer(s):
            ta, tb = t.start(), t.end()
            if inside(ta, ms):  # trigger nằm trong tên cơ quan / cụm chức danh
                continue
            if rule.neg_b and rule.neg_b.search(s[max(0, ta - 30):ta]):
                continue
            if rule.neg_a and rule.neg_a.search(s[tb:tb + 30]):
                continue
            subj = obj = None
            is_passive = False
            target_mentions = args(ms, rule.obj)
            if rule.rel == "KY_LUAT":
                target_mentions = [
                    m for m in target_mentions if m.kind == P or DISCIPLINARY_ORG_RE.match(m.text)
                ]
            if rule.passive:
                pv = list(re.finditer(r"(?<![\w])(?:được|bị)(?![\w])", s[max(0, ta - 90):ta]))
                if pv:
                    pa = max(0, ta - 90) + pv[-1].end()
                    between = [m for m in ms if m.start >= pa and m.end <= ta and not m.absorbed]
                    rest = s[pa:ta]
                    for m in sorted(between, key=lambda x: -x.start):
                        rest = rest[:m.start - pa] + rest[(m.span[1] if m.kind == P and m.span else m.end) - pa:]
                    if CONNECT_RE.fullmatch(rest):
                        is_passive = True
                        agents = [m for m in between if m.kind in rule.subj]
            if is_passive:
                # "<P> (vừa) được [<tác nhân>] [điều động,] bổ nhiệm ..." -> đối tượng đứng trước "được"
                cands = [m for m in target_mentions if m.end <= pa and pa - (m.span[1] if m.kind == P and m.span else m.end) <= 120
                         and not rule.bad_re.search(s[m.end:pa])]
                if not cands:
                    continue
                obj = cands[-1]
                if agents:
                    subj = agents[-1]
                elif rule.rel == "KY_LUAT" and obj.kind == O:
                    # A preceding party organization can be another target in the list.
                    continue
                else:
                    ag = [m for m in args(ms, (O,)) if O in rule.subj and m.end <= obj.start and obj.start - m.end <= rule.subj_win
                          and m.id != obj.id and not rule.bad_re.search(s[m.end:obj.start])]
                    subj = ag[-1] if ag else None
                if subj is None:
                    continue
            else:
                cands = []
                for m in args(ms, rule.subj):
                    m_end = m.span[1] if m.kind == P and m.span else m.end
                    m_beg = m.span[0] if m.kind == P and m.span else m.start
                    if not (m.end <= ta and ta - m_end <= rule.subj_win and not rule.bad_re.search(s[m_end:ta])):
                        continue
                    pre = s[max(0, m_beg - 40):m_beg]
                    if NOT_SUBJ_RE.search(pre[-12:]) and not (rule.rel in AGENT_RELS and DECISION_OF_RE.search(pre)):
                        continue
                    if SPEECH_RE.search(s[m_end:ta]):
                        continue
                    if rule.rel in AGENT_RELS and PRESENTER_RE.search(s[m_end:ta]):
                        continue  # người trình bày / công bố quyết định không phải tác nhân
                    if rule.subj_gap and not re.fullmatch(rule.subj_gap, s[m_end:ta]):
                        continue
                    if rule.rel in NO_INTERVENE and any(o is not m and not o.absorbed and m_end <= o.start and o.end <= ta
                                                         for o in ms):
                        continue
                    if rule.rel == "CHU_TRI" and m.kind == O and m.via != "title":
                        continue
                    if rule.rel == "PHOI_HOP" and m.via == "title":
                        continue
                    if rule.rel == "CHI_DAO" and m.kind == O and m.via != "title" and m.id not in {
                        "org:chinh_phu", "org:quoc_hoi", "org:bo_chinh_tri", "org:ban_bi_thu",
                        "org:chu_tich_nuoc", "org:uy_ban_thuong_vu_quoc_hoi",
                    }:
                        continue
                    cands.append(m)
                if not cands:
                    continue
                subj = cands[-1]
                after = [m for m in target_mentions if m.start >= tb and m.start - tb <= rule.obj_win and m.id != subj.id]
                for m in after:
                    gap = s[tb:(m.span[0] if m.kind == P and m.span else m.start)]
                    if rule.gap_re.fullmatch(gap):
                        obj = m
                    break
                if obj is None and rule.rel == "CHU_TRI" and MEETING_RE.match(s[tb:tb + 40]):
                    if subj.kind == P and subj.roles:
                        # "X, Chủ tịch UBND tỉnh Y chủ trì cuộc họp ..." -> cơ quan của người chủ trì (ưu tiên chức vụ cụ thể)
                        GENERIC = {"org:ban_chap_hanh_trung_uong_dang", "org:bo_chinh_tri", "org:ban_bi_thu", "org:quoc_hoi"}
                        spec = [o for _, o in subj.roles if o not in GENERIC]
                        if spec:
                            obj = Mention(O, -1, -1, "", spec[0], conf=0.8, via="self_org")
                    elif subj.kind == O and subj.via == "title":
                        # "Thủ tướng Chính phủ đã chủ trì cuộc họp..." -> đối tượng chính là cơ quan gắn với chức danh
                        obj = Mention(O, -1, -1, "", subj.id, conf=0.8, via="self_org")
                if obj is None:
                    continue
            if subj.id == obj.id and not (rule.rel == "CHU_TRI" and obj.via == "self_org"):
                continue
            if rule.rel == "THANH_TRA" and not re.search(r"thanh_tra|kiem_toan|uy_ban_kiem_tra", subj.id):
                continue
            if rule.rel == "THANH_TRA" and re.match(r"(?:(?!trách nhiệm).)*của\s*$", s[tb:obj.start]) and "kết luận" not in t.group(0):
                continue
            # Lọc lỗi trạng thái mệnh đề cho PHOI_HOP: bỏ qua nhiệm vụ được giao ("Thủ tướng giao Bộ A phối hợp với Bộ B...")
            if rule.rel == "PHOI_HOP":
                pre_clause = s[max(0, subj.start - 140):subj.start]
                if re.search(r"(?<![\w])(?:giao|yêu cầu|đề nghị|chỉ đạo)(?![\w])(?![^.;]*[.;])", pre_clause, re.I):
                    continue
            # Vá lỗi precision BO_NHIEM: "phân công" chỉ tính bổ nhiệm khi gắn với chức vụ/nhiệm vụ tổ chức, không phải "đi chỉ đạo/kiểm tra"
            if rule.rel == "BO_NHIEM" and t.group(0).strip().lower() == "phân công":
                after_obj = s[max(obj.end, tb):][:100].lower()
                if re.search(r"\b(?:đi chỉ đạo|kiểm tra|đôn đốc|theo dõi|trực tiếp)\b", after_obj) and not re.search(r"\b(?:giữ chức|làm|tham gia|phụ trách)\b", after_obj):
                    continue
            props = {}
            if rule.rel == "KY_LUAT":
                pre_kl = s[max(0, ta - 65):ta]
                if re.search(r"(?:đề nghị|kiến nghị|trình)[^.;]{0,45}$", pre_kl, re.I):
                    props["factuality"] = "proposed"
                else:
                    props["factuality"] = "asserted"
            if rule.rel in ("BO_NHIEM", "DIEU_DONG"):
                tail = s[max(obj.end, tb):][:160]
                rm = re.search(r"(?:giữ chức(?: vụ)?|giữ chức danh|làm|đến nhận công tác tại|về công tác tại|đến công tác tại|tham gia)\s+", tail)
                if rm:
                    later = [m for m in ms if m.kind == O and m.start >= max(obj.end, tb) + rm.end()]
                    if later:
                        props["to_org"] = later[0].id
                        role = s[max(obj.end, tb) + rm.end():later[0].start].strip(" ,")
                        props["role"] = role if len(role) <= 40 and "," not in role else ""
            objs = [obj]
            if obj.kind == P and is_passive and rule.rel in LIST_RELS:
                nxt = obj
                for m in reversed([m for m in target_mentions if m.kind == P and m.end <= (obj.span[0] if obj.span else obj.start)]):
                    if m.id == subj.id:
                        break
                    if re.fullmatch(r"\s*(?:,|;|và|,\s*và)?\s*(?:ông|bà|đồng chí)?\s*", s[(m.span[1] if m.span else m.end):(nxt.span[0] if nxt.span else nxt.start)]):
                        objs.append(m); nxt = m
                    else:
                        break
            if obj.kind == P and not is_passive and rule.rel in LIST_RELS:
                prev = obj
                for m in [m for m in target_mentions if m.kind == P and m.start > obj.start]:
                    pe = prev.span[1] if prev.span else prev.end
                    if re.fullmatch(r"\s*(?:,|;|và|,\s*và)?\s*(?:ông|bà|đồng chí)?\s*", s[pe:(m.span[0] if m.span else m.start)]):
                        objs.append(m); prev = m
                    else:
                        break
            if rule.rel == "KY_LUAT" and obj.kind == O:
                adjacent = [m for m in target_mentions if m.kind == O and m.id != subj.id]
                previous = obj
                for m in (reversed(adjacent) if is_passive else adjacent):
                    left, right = (m, previous) if is_passive else (previous, m)
                    if left.end > right.start:
                        continue
                    gap = s[left.end:right.start]
                    if not re.fullmatch(r"\s*(?:nhiệm kỳ \d{4}\s*[-–]\s*\d{4}\s*)?(?:,\s*(?:và\s+)?|và\s+)", gap, re.I):
                        break
                    objs.append(m)
                    previous = m
            # Phân biệt chiều "đề nghị": đại biểu / cấp dưới đề nghị Quốc hội, Chính phủ, Bộ Chính trị, Ban Bí thư -> BAO_CAO_DE_XUAT
            out_rel = rule.rel
            if rule.rel == "CHI_DAO" and t.group(0).strip().lower() == "đề nghị":
                subj_beg = subj.span[0] if subj.kind == P and subj.span else subj.start
                pre_subj = s[max(0, subj_beg - 25):subj_beg]
                if re.search(r"(?:đại biểu|ĐBQH)\s*$", pre_subj, re.I) and obj.id in {
                    "org:quoc_hoi", "org:chinh_phu", "org:bo_chinh_tri", "org:ban_bi_thu", "org:uy_ban_thuong_vu_quoc_hoi",
                }:
                    out_rel = "BAO_CAO_DE_XUAT"
            for ob in objs:
                conf = min(subj.conf, ob.conf, rule.conf)
                out.append({"rel": out_rel, "src": subj.id, "src_label": "Person" if subj.kind == P else "Organization",
                            "dst": ob.id, "dst_label": "Person" if ob.kind == P else "Organization",
                            "trigger": t.group(0), "conf": round(conf, 2), "src_text": subj.text, "dst_text": ob.text,
                            "passive": bool(is_passive), **props})
    # KIEM_TRA dạng "Đoàn kiểm tra, giám sát số 24 của Bộ Chính trị, Ban Bí thư ... làm việc với Ban Thường vụ Tỉnh ủy X"
    for t in re.finditer(r"(?<![\w])[Đđ]oàn (?:[Kk]iểm tra|[Gg]iám sát|[Kk]iểm tra, giám sát)(?: (?:số )?\d+)?(?: của)?\s+", s):
        owners, pos = [], t.end()
        for m in [m for m in ms if m.kind == O and m.start >= pos]:
            if re.fullmatch(r"\s*(?:,|và)?\s*", s[pos:m.start]):
                owners.append(m); pos = m.end
            else:
                break
        if not owners:
            continue
        tgt = re.search(r"(?:làm việc với|kiểm tra|giám sát|công bố quyết định kiểm tra(?:, giám sát)? (?:đối với|tại)|"
                        r"(?:(?:tổ chức|chủ trì)\s+(?:hội nghị|buổi làm việc|phiên họp)\s+)?thông qua (?:dự thảo )?(?:báo cáo|thông báo)?\s*kết quả (?:kiểm tra|giám sát)(?:[^;.]{0,40}?)(?:đối với|tại))\s*"
                        r"(?:các |Ban Thường vụ |Ban cán sự đảng |Đảng đoàn |Thường trực )?", s[pos:], re.I)
        if not tgt:
            continue
        ta = pos + tgt.end()
        dst = next((m for m in ms if m.kind == O and m.start == ta), None)
        if dst is None:
            # Chấp nhận trường hợp Ban Thường vụ / Ban cán sự đảng bị nuốt vào cụm tên cơ quan đứng ngay sau "đối với/tại"
            m_after = re.search(r"(?:đối với|tại)\s+", s[pos + tgt.start():ta], re.I)
            if m_after:
                ta2 = pos + tgt.start() + m_after.end()
                dst = next((m for m in ms if m.kind == O and m.start == ta2), None)
        if dst is None:
            continue
        for ow in owners:
            if ow.id != dst.id:
                out.append({"rel": "KIEM_TRA", "src": ow.id, "src_label": "Organization", "dst": dst.id,
                            "dst_label": "Organization", "trigger": "doan_kiem_tra", "conf": 0.9, "src_text": ow.text,
                            "dst_text": dst.text, "passive": False})
        # Bổ sung Trưởng đoàn kiểm tra ("do <PER> làm Trưởng đoàn") làm chủ thể trực tiếp của KIEM_TRA
        head_m = re.search(r"\bdo\s+([^.;]{2,110}?)\s+làm\s+[Tt]rưởng\s+[Đđ]oàn\b", s[pos:pos + tgt.start()])
        if head_m:
            ha, hb = pos + head_m.start(1), pos + head_m.end(1)
            heads = [m for m in ms if m.kind == P and m.start >= ha and m.end <= hb and m.id != dst.id]
            for hd in heads:
                out.append({"rel": "KIEM_TRA", "src": hd.id, "src_label": "Person", "dst": dst.id,
                            "dst_label": "Organization", "trigger": "doan_kiem_tra", "conf": 0.9, "src_text": hd.text,
                            "dst_text": dst.text, "passive": False})
    # CHU_TRI dạng đảo ngữ ("dưới sự chủ trì của <PER>") và bị động ("<ORG> do <PER/ORG> chủ trì")
    for t in re.finditer(r"(?<![\w])dưới sự chủ trì của\s+", s, re.I):
        after_p = [m for m in args(ms, (P,)) if (m.span[0] if m.span else m.start) >= t.end() and (m.span[0] if m.span else m.start) - t.end() <= 45]
        if after_p:
            subj = after_p[0]
            GENERIC = {"org:ban_chap_hanh_trung_uong_dang", "org:bo_chinh_tri", "org:ban_bi_thu", "org:quoc_hoi"}
            spec = [o for _, o in subj.roles if o not in GENERIC]
            prev_orgs = [m for m in args(ms, (O,)) if m.end <= t.start()]
            dst_id = prev_orgs[-1].id if prev_orgs else (spec[0] if spec else (subj.roles[0][1] if subj.roles else None))
            dst_txt = prev_orgs[-1].text if prev_orgs else ""
            if dst_id and dst_id != subj.id:
                out.append({"rel": "CHU_TRI", "src": subj.id, "src_label": "Person", "dst": dst_id,
                            "dst_label": "Organization", "trigger": "duoi_su_chu_tri", "conf": 0.85,
                            "src_text": subj.text, "dst_text": dst_txt, "passive": False})
    for t in re.finditer(r"(?<![\w])do\s+([^.;,]{2,80}?)\s+chủ trì(?![\w])", s, re.I):
        ag_cands = [m for m in args(ms, (P, O)) if m.start >= t.start() + 3 and m.end <= t.end() - 7]
        obj_cands = [m for m in args(ms, (O,)) if m.end <= t.start() and t.start() - m.end <= 40]
        if ag_cands and obj_cands and ag_cands[-1].id != obj_cands[-1].id:
            ag, ob = ag_cands[-1], obj_cands[-1]
            out.append({"rel": "CHU_TRI", "src": ag.id, "src_label": "Person" if ag.kind == P else "Organization",
                        "dst": ob.id, "dst_label": "Organization", "trigger": "do_chu_tri", "conf": 0.85,
                        "src_text": ag.text, "dst_text": ob.text, "passive": True})
    # PHOI_HOP dạng "<O1> và <O2> ký kết quy chế phối hợp"
    for t in re.finditer(r"(?<![\w])ký kết (?:quy chế|chương trình|kế hoạch) phối hợp|ký kết thỏa thuận hợp tác", s):
        os_ = [m for m in args(ms, (O,)) if m.end <= t.start() and t.start() - m.end <= 120]
        if len(os_) >= 2 and re.fullmatch(r"\s*(?:và|với)\s*", s[os_[-2].end:os_[-1].start]):
            out.append({"rel": "PHOI_HOP", "src": os_[-2].id, "src_label": "Organization", "dst": os_[-1].id,
                        "dst_label": "Organization", "trigger": t.group(0), "conf": 0.9, "src_text": os_[-2].text,
                        "dst_text": os_[-1].text, "passive": False})
    # THAM_DU_CUNG: Đồng tham dự sự kiện / hội nghị / lễ / đoàn công tác thực tế trên báo chí (Person <-> Person)
    attendance = [t for t in COATTEND_RE.finditer(s) if not inside(t.start(), ms)]
    for index, t in enumerate(attendance):
        clause_start = s.rfind(";", 0, t.start()) + 1
        separator = s.find(";", t.end())
        clause_end = len(s) if separator == -1 else separator
        next_trigger = attendance[index + 1] if index + 1 < len(attendance) else None
        if next_trigger and next_trigger.start() < clause_end:
            continue  # Không gán người cho nhiều hoạt động chưa tách được trong cùng mệnh đề.
        if index and attendance[index - 1].start() >= clause_start:
            continue
        roster = COATTEND_LIST_RE.match(s, t.end(), clause_end)
        if roster or t.group(0).casefold().endswith("gồm"):
            people_start = roster.end() if roster else t.end()
            clause_end = s.rfind(";", t.end(), next_trigger.start()) if next_trigger else len(s)
            people_end = clause_end
        elif t.group(0).casefold() == "tháp tùng":
            people_start, people_end = clause_start, clause_end
        else:
            people_start, people_end = clause_start, t.start()
        pers = []
        seen_pid = set()
        for m in ms:
            if m.kind == P and m.via != "coref" and people_start <= m.start < people_end and m.id not in seen_pid:
                pers.append(m)
                seen_pid.add(m.id)
        if t.group(0).casefold() == "tháp tùng":
            left = [m for m in pers if m.end <= t.start()]
            right = [m for m in pers if m.start >= t.end()]
            pers = [left[-1], right[0]] if left and right else []
        if 2 <= len(pers) <= 6:
            for idx_a in range(len(pers)):
                for idx_b in range(idx_a + 1, len(pers)):
                    pa, pb = pers[idx_a], pers[idx_b]
                    out.append({
                        "rel": "THAM_DU_CUNG",
                        "src": pa.id, "src_label": "Person",
                        "dst": pb.id, "dst_label": "Person",
                        "trigger": "dong_tham_du",
                        "conf": round(min(pa.conf, pb.conf, 0.88), 2),
                        "src_text": pa.text, "dst_text": pb.text,
                        "passive": False,
                        "event_clause": s[clause_start:clause_end].strip(),
                        "event_trigger_pos": t.start() if index else None,
                    })
    return out


def person_evidence(sentence: str, name_start: int) -> str:
    start = max(0, min(name_start - 180, len(sentence) - 500))
    return sentence[start:start + 500]


def _append_title_chain_giu(
    s: str,
    prev_sents: list[str],
    ms: list[Mention],
    lk: Linker,
    wiki_pos: set[tuple[str, str]],
    rels: list[dict],
) -> None:
    """Bổ sung cạnh GIU_CHUC_VU từ bộ phân tích chuỗi chức danh (title_chain) cho các chức vụ/cơ quan ngoài gazetteer."""
    existing_pairs = {(r["src"], r["dst"]) for r in rels if r["rel"] == "GIU_CHUC_VU"}
    per_by_name = {m.text.lower(): m for m in ms if m.kind == P and m.via != "coref"}
    pers = [m.text for m in ms if m.kind == P and m.via != "coref"]
    for v in extract_giu(s, pers, prev_sents[-2:]):
        agent_name = (v.get("agent") or "").strip()
        org_name = (v.get("target") or "").strip()
        role = (v.get("role") or "").strip()
        if not agent_name or not org_name or not role:
            continue
        pm = per_by_name.get(agent_name.lower())
        if pm is None:
            continue  # Chỉ gắn vào người đã được liên kết định danh trong câu để giữ sạch nút
        oid = lk.org_lookup.get(org_name.lower())
        if not oid:
            continue  # Giữ đồng nhất ID cơ quan trong đồ thị
        if (pm.id, oid) in wiki_pos or (pm.id, oid) in existing_pairs:
            continue
        existing_pairs.add((pm.id, oid))
        former = "(nguyên)" in role.lower() or role.lower().startswith("nguyên ")
        clean_role = re.sub(r"\s*\(nguyên\)\s*$", "", role, flags=re.I).strip()
        if former and not clean_role.lower().startswith("nguyên "):
            clean_role = "nguyên " + clean_role
        rels.append({
            "rel": "GIU_CHUC_VU", "src": pm.id, "src_label": "Person", "dst": oid,
            "dst_label": "Organization", "trigger": "title_chain", "conf": round(min(pm.conf, 0.9), 2),
            "src_text": pm.text, "dst_text": lk.org_name.get(oid) or org_name,
            "role": clean_role, "former": former, "passive": False,
        })


def merge_vncorenlp_mentions(s: str, ms: list[Mention], toks: list[dict], lk: Linker) -> list[Mention]:
    """Bổ sung mention BIO đã lọc, neo vào vị trí từ nguyên văn của câu."""
    from ie_combine import org_ok
    from vncorenlp_wrapper import filter_vncorenlp_candidates

    enriched = list(ms)
    person_ids = {m.text.casefold(): m.id for m in ms if m.kind == P and m.via != "coref"}
    for cand in filter_vncorenlp_candidates(toks, set(SURNAMES), org_ok):
        kind = cand["type"]
        name = cand["text"]
        candidates = lk.per_lookup.get(name, set()) if kind == P else set()
        if kind == P and (name in HISTORICAL_OR_FOREIGN or (candidates and candidates <= lk.per_historical)):
            continue
        surface = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
        for match in re.finditer(surface, s, flags=re.IGNORECASE):
            a, b = match.span()
            if any(a < m.end and b > m.start for m in enriched):
                continue
            text = match.group()
            if kind == O:
                normalized = norm_text(text)
                # Reject an ORG span that swallowed the verb in “ngân hàng hợp tác với …”.
                if (normalized.lower() not in lk.org_lookup
                        and ORG_ACTION_TAIL_RE.search(normalized) and WITH_RE.match(s, b)):
                    continue
                oid = lk._org_by_name(normalized, "Cơ quan / Tổ chức", None)
                absorbed = any(m.kind == P and m.span and m.span[0] <= a and b <= m.span[1] for m in ms)
                enriched.append(Mention(O, a, b, text, oid, conf=0.85, absorbed=absorbed, via="vncorenlp"))
                continue
            pid = person_ids.get(text.casefold())
            if pid is None:
                if candidates:
                    pid, _ = disambiguate_person(name, [], set(), set(), candidates, len(name.split()), False, lk)
                if pid is None:
                    pid = "per:news:" + slug(name)
                    lk.new_persons.setdefault(pid, {
                        "id": pid, "name": name, "wiki_title": "", "wikidata": "",
                        "birth_year": "", "hometown": "", "source": "news:vncorenlp",
                    })
                person_ids[text.casefold()] = pid
            enriched.append(Mention(P, a, b, text, pid, conf=0.85, via="vncorenlp", span=(a, b)))
    return sorted(enriched, key=lambda mention: mention.start)


def _augment_selective_vncorenlp(
    pending: list[tuple[str, list[Mention]]],
    lk: Linker,
) -> list[list[Mention]]:
    """Chạy VnCoreNLP (wseg, pos, ner) theo lô cho các câu được Selective Router chọn."""
    if not pending:
        return []
    from vncorenlp_wrapper import VnCoreNLPBatch

    vn = VnCoreNLPBatch(annotators=("wseg", "pos", "ner"))
    toks_batch = vn.annotate_sentences([s for s, _ in pending])
    return [merge_vncorenlp_mentions(s, ms, toks, lk) for (s, ms), toks in zip(pending, toks_batch, strict=True)]


def main(mode: str = "fast", use_title_chain: bool = True, vn_batch_size: int = 4000):
    lk = Linker()
    wiki_pos = set()
    wiki_edges_path = PROC / "edges_wiki.csv"
    if wiki_edges_path.exists():
        for r in csv.DictReader(wiki_edges_path.open(encoding="utf-8")):
            if r["rel"] == "GIU_CHUC_VU":
                wiki_pos.add((r["src"], r["dst"]))
    mentions_out = (INTERIM / "relation_mentions.jsonl").open("w", encoding="utf-8")
    agg = {}
    n_docs = n_sents = n_vn_routed = 0
    ent_stats = Counter()
    person_mentions = {}

    def process_sentence_record(d, i, s, prev_sents, ms):
        for m in ms:
            ent_stats[(m.kind, m.via or "gaz")] += 1
            if m.kind == P and m.via != "coref":
                person_mentions.setdefault((m.id, d["doc_id"]), {
                    "person_id": m.id, "name": m.text, "doc_id": d["doc_id"],
                    "url": d["url"], "date": d["date"], "evidence": person_evidence(s, m.start),
                })
        rels = extract_sentence(s, ms)
        # GIU_CHUC_VU từ cụm chức danh (chỉ khi Wikipedia chưa có cặp người–cơ quan này)
        for m in ms:
            if m.kind == P and m.via != "coref":
                for role, oid in m.roles:
                    if (m.id, oid) in wiki_pos:
                        continue
                    rels.append({"rel": "GIU_CHUC_VU", "src": m.id, "src_label": "Person", "dst": oid,
                                 "dst_label": "Organization", "trigger": "appositive", "conf": round(min(m.conf, 0.9), 2),
                                 "src_text": m.text, "dst_text": lk.org_name.get(oid) or lk.new_orgs.get(oid, {}).get("name", oid),
                                 "role": role, "former": role.startswith("nguyên"), "passive": False})
        if use_title_chain:
            _append_title_chain_giu(s, prev_sents, ms, lk, wiki_pos, rels)
        for r in rels:
            if is_symmetric(r["rel"]) and r["src"] > r["dst"]:
                r["src"], r["dst"] = r["dst"], r["src"]
                r["src_label"], r["dst_label"] = r["dst_label"], r["src_label"]
                r["src_text"], r["dst_text"] = r["dst_text"], r["src_text"]
            r.update({"doc_id": d["doc_id"], "url": d["url"], "date": d["date"], "sent_idx": i, "sentence": s})
            evidence = r.get("event_clause", s)
            if r["rel"] in EVENT_RELS:
                r["event_date"] = explicit_event_date(evidence, r["rel"], d["date"])
                identity_trigger = r["trigger"]
                if r.get("event_trigger_pos") is not None:
                    identity_trigger = f"{identity_trigger}@{r['event_trigger_pos']}"
                r["event_id"] = assertion_id(d["doc_id"], i, r["rel"], r["src"], r["dst"], identity_trigger)
            mentions_out.write(json.dumps(r, ensure_ascii=False) + "\n")
            key = ((r["src"], r["rel"], r["dst"], r["event_id"])
                   if r["rel"] in EVENT_RELS else
                   (r["src"], r["rel"], r["dst"], r.get("role", "") if r["rel"] == "GIU_CHUC_VU" else ""))
            a = agg.get(key)
            if a is None:
                agg[key] = a = {"src": r["src"], "src_label": r["src_label"], "rel": r["rel"], "dst": r["dst"],
                                "dst_label": r["dst_label"], "role": r.get("role", "") if r["rel"] == "GIU_CHUC_VU" else "",
                                "start": r["date"], "end": "",
                                "current": "" if r["rel"] != "GIU_CHUC_VU" else str(not r.get("former")),
                                "source": r["url"], "confidence": r["conf"], "weight": 0, "evidence": evidence[:500],
                                "date": r["date"], "method": "rule:" + r["trigger"], "to_org": r.get("to_org", "")}
                if r["rel"] in EVENT_RELS:
                    a["event_id"] = r["event_id"]
                    a["event_date"] = r["event_date"]
                    a["review_status"] = "candidate"
            a["weight"] += 1
            a["confidence"] = max(a["confidence"], r["conf"])
            if r["date"] and (not a["start"] or r["date"] < a["start"]):
                a["start"] = r["date"]
            if r["date"] and r["date"] > (a["date"] or ""):
                a["date"] = r["date"]
            if r.get("to_org") and not a["to_org"]:
                a["to_org"] = r["to_org"]

    vn_buffer: list[tuple[dict, int, str, list[str], list[Mention]]] = []

    def flush_vn_buffer():
        if not vn_buffer:
            return
        enriched_batch = _augment_selective_vncorenlp([(s, ms) for _, _, s, _, ms in vn_buffer], lk)
        for (d, i, s, prev_sents, _), new_ms in zip(vn_buffer, enriched_batch):
            process_sentence_record(d, i, s, prev_sents, new_ms)
        vn_buffer.clear()

    vn_router = None
    if mode == "selective":
        from vnpol_ie.router import needs_vncorenlp as vn_router

    for line in corpus_lines():
        d = json.loads(line)
        n_docs += 1
        if n_docs % 3000 == 0:
            print(f"  processed {n_docs} docs ({n_sents} sents, {len(agg)} agg edges)...", flush=True)
        ctx = DocContext()
        sents = d["sents"]
        for i, s in enumerate(sents):
            n_sents += 1
            ms = analyse_sentence(s, lk, ctx, doc_date=d.get("date") or "")
            prev_sents = sents[max(0, i - 2):i]
            if vn_router is not None and vn_router(s, ms):
                n_vn_routed += 1
                vn_buffer.append((d, i, s, prev_sents, ms))
                if len(vn_buffer) >= vn_batch_size:
                    flush_vn_buffer()
            else:
                process_sentence_record(d, i, s, prev_sents, ms)
    flush_vn_buffer()
    mentions_out.close()
    if mode == "selective":
        print(f"Selective VnCoreNLP đã xử lý {n_vn_routed}/{n_sents} câu ({n_vn_routed/max(1, n_sents)*100:.1f}%)")

    # nút mới
    def write(path, rows, fields):
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    # A person mentioned in a news article stays discoverable even if no relation rule fired.
    new_p = list(lk.new_persons.values())
    write(PROC / "nodes_person_news.csv", new_p, ["id", "name", "wiki_title", "wikidata", "birth_year", "hometown", "source"])
    write(PROC / "person_mentions_news.csv", list(person_mentions.values()),
          ["person_id", "name", "doc_id", "url", "date", "evidence"])
    used = {a["src"] for a in agg.values()} | {a["dst"] for a in agg.values()}
    edge_srcs = {e[0] for e in lk.new_org_edges}
    new_o = [o for oid, o in lk.new_orgs.items() if oid in used or oid in edge_srcs]
    keep_o = {o["id"] for o in new_o}
    write(PROC / "nodes_org_news.csv", new_o, ["id", "name", "type", "level", "province"])
    prov_path = PROC / "nodes_province.csv"
    existing_prov = {r["id"] for r in csv.DictReader(prov_path.open(encoding="utf-8"))} if prov_path.exists() else set()
    missing_prov = []
    for name, pid in lk.prov_id.items():
        if pid not in existing_prov and pid not in {m["id"] for m in missing_prov}:
            missing_prov.append({"id": pid, "name": name, "status": lk.prov_status[name], "valid_from": ""})
    write(PROC / "nodes_province_news.csv", missing_prov, ["id", "name", "status", "valid_from"])

    # Người đã có trong Wikipedia: chỉ bổ sung chức vụ từ tin tức khi được nhắc >= 2 lần
    # (1 lần nhắc thường là lỗi gán chức danh trong câu liệt kê nhiều lãnh đạo)
    # Chức vụ cao nhất của Đảng/Nhà nước/Quốc hội/Chính phủ chỉ lấy từ Wikipedia (đầy đủ, đáng tin);
    # trong tin tức các chức danh này hay đứng thành chuỗi liệt kê nhiều lãnh đạo ("Tổng Bí thư, Chủ tịch nước X")
    TOP_ORGS = ("org:chinh_phu", "org:quoc_hoi", "org:chu_tich_nuoc", "org:ban_chap_hanh_trung_uong_dang", "org:bo_chinh_tri", "org:ban_bi_thu")
    TOP_ROLES = {"Tổng Bí thư", "Chủ tịch nước", "Phó Chủ tịch nước", "Thủ tướng", "Phó Thủ tướng",
                 "Phó Thủ tướng Thường trực", "Chủ tịch", "Phó Chủ tịch", "Phó Chủ tịch Thường trực",
                 "Thường trực Ban Bí thư", "Ủy viên Bộ Chính trị", "Ủy viên Thường vụ Bộ Chính trị",
                 "Bí thư Trung ương Đảng"}

    # "Chủ tịch"/"Phó Chủ tịch" trần chỉ là chức danh quốc gia khi cơ quan là Quốc hội, Chủ tịch nước...
    # Ở UBND, HĐND, MTTQ tỉnh/xã đây là chức vụ địa phương bình thường của người chỉ có trong báo.
    ORG_BOUND_ROLES = {"Chủ tịch", "Phó Chủ tịch", "Phó Chủ tịch Thường trực"}
    UNBOUND_ORGS = ("org:hoi_dong_quan_tri", "org:hoi_dong_thanh_vien")

    def top_office(a):
        r_clean = re.sub(r"^(nguyên|tân|quyền)\s+", "", a.get("role", ""), flags=re.I)
        if a["dst"].startswith(TOP_ORGS) and r_clean in TOP_ROLES:
            return True
        if a["src"].startswith("per:news:"):
            if r_clean in ORG_BOUND_ROLES:
                return a["dst"].startswith(UNBOUND_ORGS)
            if r_clean in TOP_ROLES or r_clean == "Bộ trưởng":
                return True
        return False

    n0 = len(agg)
    agg = {k: a for k, a in agg.items()
           if not (a["rel"] == "GIU_CHUC_VU" and (
               top_office(a)
               or (not a["src"].startswith("per:news:") and a["weight"] < 2)
           ))}
    print(f"bỏ {n0 - len(agg)} cạnh GIU_CHUC_VU 1 lần nhắc của người có trong Wikipedia")
    edges = list(agg.values())
    for src, rel, dst, dl in lk.new_org_edges:
        if src in keep_o:
            edges.append({"src": src, "src_label": "Organization", "rel": rel, "dst": dst, "dst_label": dl,
                          "source": "rule:org_name", "confidence": 1.0, "weight": 1, "method": "rule:org_name"})
    seen, uniq = set(), []
    for e in edges:
        k = (e["src"], e["rel"], e["dst"], e.get("event_id", e.get("role", "")))
        if k not in seen:
            seen.add(k); uniq.append(e)
    fields = ["src", "src_label", "rel", "dst", "dst_label", "role", "start", "end", "current", "source", "confidence",
              "weight", "evidence", "date", "method", "to_org", "event_id", "event_date", "review_status"]
    write(PROC / "edges_news.csv", uniq, fields)

    # mẫu đánh giá: 20 cạnh / loại cho 10 loại tin tức (+ GIU_CHUC_VU từ tin tức)
    EVAL.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(42)
    by_rel = defaultdict(list)
    for e in agg.values():
        by_rel[e["rel"]].append(e)
    sample = []
    for rel, lst in sorted(by_rel.items()):
        for e in rnd.sample(lst, min(20, len(lst))):
            sample.append({**e, "src_name": name_of(lk, e["src"]), "dst_name": name_of(lk, e["dst"]), "label": ""})
    write(EVAL / "sample_to_label.csv", sample, ["rel", "src_name", "dst_name", "role", "evidence", "source", "date",
                                                  "confidence", "src", "dst", "label"])

    c = Counter(e["rel"] for e in uniq)
    print(f"{n_docs} bài, {n_sents} câu")
    print("thực thể:", dict(ent_stats))
    print(f"nút mới: {len(new_p)} người, {len(new_o)} cơ quan, {len(missing_prov)} tỉnh")
    print(f"cạnh tin tức: {len(uniq)}")
    for k, v in c.most_common():
        print(f"  {k:18s} {v}")


def name_of(lk: Linker, i: str) -> str:
    return (lk.per_name.get(i) or lk.new_persons.get(i, {}).get("name") or lk.org_name.get(i)
            or lk.new_orgs.get(i, {}).get("name") or i)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Trích xuất thực thể & quan hệ tin tức theo kiến trúc vnpol_ie")
    ap.add_argument("--mode", choices=["fast", "selective"], default="fast",
                    help="fast: Gazetteer/Regex + TitleChain (0 JVM); selective: bổ trợ VnCoreNLP cho câu thiếu thực thể")
    ap.add_argument("--no-title-chain", action="store_true", help="Tắt tầng bổ trợ Title-Chain cho GIU_CHUC_VU")
    ap.add_argument("--vn-batch-size", type=int, default=4000, help="Kích thước lô gửi VnCoreNLP ở chế độ selective")
    cli_args = ap.parse_args()
    main(mode=cli_args.mode, use_title_chain=not cli_args.no_title_chain, vn_batch_size=cli_args.vn_batch_size)
