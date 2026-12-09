"""Stable identity for a news assertion; publication time is not event time."""
from __future__ import annotations

import hashlib
import re
from datetime import date

try:
    from relation_schema import is_symmetric
except ImportError:
    from extraction.relation_schema import is_symmetric


EVENT_RELS = {
    "CHU_TRI", "CHI_DAO", "BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM",
    "THANH_TRA", "KIEM_TRA", "KY_LUAT", "LAM_VIEC_VOI", "PHOI_HOP",
    "BAO_CAO_DE_XUAT", "TIEP_GAP_MAT", "THAM_DU_CUNG",
}
DATE_RE = re.compile(r"\b(?:ngày\s+)?(\d{1,2})\s*[/-]\s*(\d{1,2})\s*[/-]\s*(20\d{2}|19\d{2})\b|\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(20\d{2}|19\d{2})\b", re.I)
# "Ngày 5/11," / "Sáng 19/9," / "Chiều ngày 3/10" ở đầu câu (thiếu năm -> suy từ ngày đăng bài)
LEAD_DATE_RE = re.compile(r"^\W{0,3}(?:\(?[\w.]+\)?\s*[-–]\s*)?(?:(?:sáng|trưa|chiều|tối|đêm)\s+(?:nay\s+)?(?:ngày\s+)?|ngày\s+)"
                          r"(\d{1,2})\s*[/-]\s*(\d{1,2})(?!\s*[/-]\s*\d)", re.I)
# Ngày gắn với văn bản được viện dẫn: "Nghị định số 83/2014/NĐ-CP ngày 03/9/2014"
LEGAL_REF_RE = re.compile(r"(?:nghị định|nghị quyết|quyết định|thông tư|chỉ thị|kết luận|công văn|văn bản|thông báo|"
                          r"luật|pháp lệnh|tờ trình|kế hoạch|đề án|quy định|hướng dẫn)\b[^.;]{0,60}?(?:số\s*)?[\w.]*\d[\w./-]*\s*,?\s*$"
                          r"|\bsố\s+[\w./-]*\d[\w./-]*\s*,?\s*$", re.I)
DEADLINE_RE = re.compile(r"(?:trước|chậm nhất|muộn nhất|hạn|hết|đến|tới|từ)\s+(?:ngày\s+)?$", re.I)
# Ngày chỉ ngày lễ/kỷ niệm: "(27/7/1947 - 27/7/2025)", "kỷ niệm ... ngày 2/9/1945"
ANNIV_RE = re.compile(r"kỷ niệm|năm ngày|năm thành lập|truyền thống|\(\s*$", re.I)
PERSONNEL_RELS = {"BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT"}
MAX_PAST_DAYS = 400   # sự kiện được tường thuật không quá ~13 tháng trước ngày đăng
MAX_FUTURE_DAYS = 3   # cho phép lệch múi giờ/ngày đăng muộn


def _parse_pub(pub_date: str) -> date | None:
    try:
        return date.fromisoformat((pub_date or "")[:10])
    except ValueError:
        return None


def explicit_event_date(sentence: str, rel: str = "", pub_date: str = "") -> str:
    """Ngày diễn ra sự kiện được nêu trong câu, hoặc chuỗi rỗng.

    Bỏ qua ngày ban hành của văn bản được viện dẫn (trừ quan hệ nhân sự, nơi quyết định chính là sự kiện),
    hạn chót ("trước ngày …"), ngày kỷ niệm/lịch sử; ngày thiếu năm ở đầu câu được suy năm từ ngày đăng;
    khi biết ngày đăng, chỉ nhận ngày trong khoảng [đăng − 400 ngày, đăng + 3 ngày].
    """
    pub = _parse_pub(pub_date)

    def in_window(dt: date) -> bool:
        if pub is None:
            return 1990 <= dt.year <= 2100
        delta = (pub - dt).days
        return -MAX_FUTURE_DAYS <= delta <= MAX_PAST_DAYS

    for match in DATE_RE.finditer(sentence):
        d, m, y = match.group(1, 2, 3) if match.group(1) else match.group(4, 5, 6)
        try:
            dt = date(int(y), int(m), int(d))
        except ValueError:
            continue
        before = sentence[max(0, match.start() - 90):match.start()]
        if DEADLINE_RE.search(before) or ANNIV_RE.search(before[-40:]):
            continue
        if LEGAL_REF_RE.search(before) and rel not in PERSONNEL_RELS:
            continue
        if in_window(dt):
            return dt.isoformat()
    lead = LEAD_DATE_RE.search(sentence)
    if lead and pub is not None:
        d, m = int(lead.group(1)), int(lead.group(2))
        for y in (pub.year, pub.year - 1):
            try:
                dt = date(y, m, d)
            except ValueError:
                break
            if in_window(dt):
                return dt.isoformat()
    return ""


def assertion_id(doc_id: str, sent_idx: int, rel: str, src: str, dst: str, trigger: str) -> str:
    """Keep distinct source sentences; collapse exact reruns of the same assertion."""
    if is_symmetric(rel) and src > dst:
        src, dst = dst, src
    raw = "\x1f".join((doc_id, str(sent_idx), rel, src, dst, trigger))
    return "evt:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
