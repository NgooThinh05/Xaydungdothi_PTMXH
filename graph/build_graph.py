"""Dựng đồ thị mạng xã hội đồng nhất 1 loại nút duy nhất (:Person) và 4 nhóm cạnh chính (Person -> Person).

Mô hình đồ thị tối ưu cho Phân tích Mạng xã hội (SNA) & GraphRAG Multi-hop:
  - Duy nhất 1 loại nút: Person. Giữ người qua bước lọc định danh, kể cả khi chưa trích được quan hệ.
  - Mỗi nút Person lưu đầy đủ hồ sơ: chuc_vu, co_quan, tinh_thanh, danh_sach_chuc_vu, birth_year, birth_place, hometown...
  - 4 thực thể (Chức vụ, Cơ quan, Địa phương, Sự kiện) được chuyển hóa thành 4 nhóm cạnh chính (15 loại quan hệ Person -> Person):
      1. Nhóm CHUC_VU    : CUNG_CHUC_VU, LANH_DAO_TRUC_TIEP, KE_NHIEM, CAP_PHO
      2. Nhóm CO_QUAN    : CUNG_CO_QUAN, PHOI_HOP
      3. Nhóm DIA_PHUONG : CUNG_DIA_PHUONG, DONG_HUONG
      4. Nhóm SU_KIEN    : CHI_DAO, CHU_TRI, BO_NHIEM, DIEU_DONG, KY_LUAT, LAM_VIEC_VOI, MIEN_NHIEM, KIEM_TRA
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from ner_link import (  # noqa: E402
    ALL_TITLES, HISTORICAL_OR_FOREIGN, RANK_HON_END_RE, TITLE_END_RE, TITLE_START_RE,
)
from event_extractor import extract_event_arguments  # noqa: E402
from event_identity import EVENT_RELS  # noqa: E402
from relation_schema import is_symmetric  # noqa: E402
from textnorm import norm_text, slug  # noqa: E402
from title_chain import extract_giu  # noqa: E402

PROC = ROOT / "data" / "processed"
OUT = PROC / "graph"
MIN_PERSON_COUNT = 2000

EDGE_GROUP_MAP = {
    "CUNG_CHUC_VU": "CHUC_VU",
    "LANH_DAO_TRUC_TIEP": "CHUC_VU",
    "KE_NHIEM": "CHUC_VU",
    "CAP_PHO": "CHUC_VU",
    "CUNG_CO_QUAN": "CO_QUAN",
    "PHOI_HOP": "CO_QUAN",
    "CUNG_DIA_PHUONG": "DIA_PHUONG",
    "DONG_HUONG": "DIA_PHUONG",
    "CHI_DAO": "SU_KIEN",
    "CHU_TRI": "SU_KIEN",
    "BO_NHIEM": "SU_KIEN",
    "DIEU_DONG": "SU_KIEN",
    "KY_LUAT": "SU_KIEN",
    "LAM_VIEC_VOI": "SU_KIEN",
    "MIEN_NHIEM": "SU_KIEN",
    "KIEM_TRA": "SU_KIEN",
    "BAO_CAO_DE_XUAT": "SU_KIEN",
    "TIEP_GAP_MAT": "SU_KIEN",
    "THAM_DU_CUNG": "SU_KIEN",
}

HISTORICAL_ORG_RE = re.compile(r"việt nam cộng hòa|quốc gia việt nam|đế quốc việt nam|đông dương thuộc pháp", re.I)
PRIVATE_COMPANY_RE = re.compile(
    r"^(?:công ty\s+(?:tnhh(?!\s+nhà nước)|một thành viên|mtv\b|cổ phần|cp\b|liên doanh|tư nhân|hợp danh)|"
    r"doanh nghiệp tư nhân\b|hợp tác xã\b|nhà hàng\b|khách sạn\b|hộ kinh doanh\b)",
    re.I,
)
ACADEMIC_PREFIX_RE = re.compile(r"^(?:GS\.?\s*TS\.?|PGS\.?\s*TS\.?|TS\.?|ThS\.?|Đại tướng|Thượng tướng|Trung tướng|Thiếu tướng)\s+", re.I)


def clean_person_name(name: str) -> str:
    """Làm sạch tên hiển thị: bỏ học hàm/học vị, ngoặc định danh Wikipedia và năm sinh dính đuôi."""
    n = norm_text(name or "").strip()
    n = ACADEMIC_PREFIX_RE.sub("", n).strip()
    n = re.sub(r"\s*\([^)]*\)\s*", " ", n).strip()
    n = re.sub(r"\s+(?:19|20)\d{2}$", "", n).strip()
    return re.sub(r"\s+", " ", n).strip()


def resolve_duplicate_persons(persons: dict[str, dict], edges: list[dict], orgs: dict[str, dict]) -> tuple[dict[str, dict], list[dict], dict[str, str]]:
    """Entity Resolution 3 tầng: gộp các nút bị tách do thiếu tỉnh/nguồn báo nhưng BẢO VỆ người thật trùng tên.

    Xuất báo cáo kiểm toán: data/eval/entity_resolution_audit.csv
    """
    p_orgs: dict[str, set[str]] = defaultdict(set)
    p_provs: dict[str, set[str]] = defaultdict(set)
    p_active_yr_prov: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for e in edges:
        if e["rel"] == "GIU_CHUC_VU" and e["src"] in persons and e["dst"] in orgs:
            p_orgs[e["src"]].add(e["dst"])
            op = prov_of_org(orgs[e["dst"]])
            if op:
                p_provs[e["src"]].add(op.lower())
                dt_y = (e.get("date") or e.get("start") or "")[:4]
                if dt_y.isdigit() and str(e.get("current", "")).lower() != "false":
                    p_active_yr_prov[e["src"]][dt_y].add(op.lower())

    def has_temporal_conflict(u: str, v: str) -> bool:
        """Khóa chống gộp nếu cùng 1 năm hai nút giữ chức vụ đương nhiệm ở 2 tỉnh khác hẳn nhau."""
        yu, yv = p_active_yr_prov.get(u, {}), p_active_yr_prov.get(v, {})
        for yr in set(yu) & set(yv):
            if yu[yr] and yv[yr] and not (yu[yr] & yv[yr]):
                return True
        return False
    for pid, p in persons.items():
        for col in ("hometown", "birth_place"):
            val = norm_text(p.get(col) or "").lower()
            if val:
                p_provs[pid].add(val)
        if "__" in pid:
            p_provs[pid].add(pid.split("__", 1)[1].replace("_", " ").lower())

    by_clean_name: dict[str, list[str]] = defaultdict(list)
    for pid, p in persons.items():
        by_clean_name[clean_person_name(p.get("name", ""))].append(pid)

    p_deg = Counter()
    for e in edges:
        p_deg[e["src"]] += 1
        p_deg[e["dst"]] += 1

    remap: dict[str, str] = {}
    audit_rows: list[dict] = []

    for cname, pids in sorted(by_clean_name.items()):
        if not cname or len(pids) < 2:
            continue
        wiki_ids = [i for i in pids if not i.startswith("per:news:")]
        news_ids = [i for i in pids if i.startswith("per:news:")]

        # Tầng 1 & 2: Đối chiếu từng nút news với ứng viên wiki cùng tên hoặc nút news có hậu tố tỉnh
        news_with_prov = [i for i in news_ids if "__" in i]
        news_bare = [i for i in news_ids if "__" not in i]

        for nid in news_bare:
            n_o, n_p = p_orgs[nid], p_provs[nid]
            # Ưu tiên khớp về nút Wikipedia cùng cơ quan hoặc cùng tỉnh (và không xung đột thời gian cùng năm khác tỉnh)
            wiki_hits = [
                w for w in wiki_ids
                if ((n_o and (n_o & p_orgs[w])) or (n_p and (n_p & p_provs[w]))) and not has_temporal_conflict(nid, w)
            ]
            if len(wiki_hits) == 1:
                remap[nid] = wiki_hits[0]
                audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": wiki_hits[0], "reason": "news_bare_to_wiki_context_match"})
                continue
            # Nếu chỉ có 1 nút news_with_prov cùng tên và không xung đột tỉnh / thời gian -> gộp nút trần về nút có tỉnh
            if len(news_with_prov) == 1 and not wiki_ids:
                tgt = news_with_prov[0]
                if not (n_p and p_provs[tgt] and not (n_p & p_provs[tgt])) and not has_temporal_conflict(nid, tgt):
                    remap[nid] = tgt
                    audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": tgt, "reason": "news_bare_to_news_with_prov"})
                    continue
            # Nếu có nhiều news_with_prov, khớp chính xác theo cơ quan/tỉnh
            np_hits = [t for t in news_with_prov if (n_o and (n_o & p_orgs[t])) or (n_p and (n_p & p_provs[t]))]
            if len(np_hits) == 1:
                remap[nid] = np_hits[0]
                audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": np_hits[0], "reason": "news_bare_to_news_context_match"})
                continue
            if len(wiki_ids) == 1 and not n_p:
                remap[nid] = wiki_ids[0]
                audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": wiki_ids[0], "reason": "news_bare_no_prov_to_unique_wiki"})

        GENERIC_SHARED_ORGS = {"org:ban_chap_hanh_trung_uong_dang", "org:quoc_hoi", "org:chinh_phu", "org:bo_chinh_tri"}
        for nid in news_with_prov:
            if nid in remap:
                continue
            n_o, n_p = p_orgs[nid], p_provs[nid]
            n_o_spec = n_o - GENERIC_SHARED_ORGS
            wiki_hits = [w for w in wiki_ids if (n_o_spec and (n_o_spec & p_orgs[w])) and not has_temporal_conflict(nid, w)]
            if len(wiki_hits) == 1:
                remap[nid] = wiki_hits[0]
                audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": wiki_hits[0], "reason": "news_prov_to_wiki_org_match"})
            elif len(wiki_ids) == 1 and not has_temporal_conflict(nid, wiki_ids[0]):
                w = wiki_ids[0]
                w_has_central = any(o in orgs and not prov_of_org(orgs[o]) for o in p_orgs[w])
                if (n_p and (n_p & p_provs[w])) or w_has_central:
                    remap[nid] = w
                    audit_rows.append({"name": cname, "action": "MERGED", "from_id": nid, "to_id": w, "reason": "news_prov_to_unique_wiki_central_or_prov"})
                else:
                    audit_rows.append({"name": cname, "action": "KEPT_SEPARATE", "from_id": nid, "to_id": w, "reason": "distinct_homonym_different_prov_or_org"})
            elif wiki_ids:
                audit_rows.append({"name": cname, "action": "KEPT_SEPARATE", "from_id": nid, "to_id": "|".join(wiki_ids), "reason": "distinct_homonym_different_prov_or_org"})

        if len(wiki_ids) >= 2:
            audit_rows.append({"name": cname, "action": "KEPT_SEPARATE", "from_id": wiki_ids[0], "to_id": "|".join(wiki_ids[1:]), "reason": "distinct_wikipedia_homonyms"})

    if remap:
        for src_id, dst_id in remap.items():
            if src_id in persons and dst_id in persons:
                for k in ("birth_year", "hometown", "birth_place"):
                    if not persons[dst_id].get(k) and persons[src_id].get(k):
                        persons[dst_id][k] = persons[src_id][k]
                persons.pop(src_id, None)
        new_edges = []
        for e in edges:
            e = dict(e)
            e["src"] = remap.get(e["src"], e["src"])
            e["dst"] = remap.get(e["dst"], e["dst"])
            if e["src"] != e["dst"]:
                new_edges.append(e)
        edges = new_edges

    eval_dir = ROOT / "data" / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)
    with (eval_dir / "entity_resolution_audit.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name", "action", "from_id", "to_id", "reason"])
        w.writeheader()
        w.writerows(audit_rows)

    print(f"Entity Resolution: đã gộp {len(remap)} nút tách trùng người, bảo vệ các cặp đồng âm khác người -> data/eval/entity_resolution_audit.csv")
    return persons, edges, remap

# Cơ quan cấp trên: "X đề nghị <cơ quan này>" (X không lãnh đạo cơ quan đó) là kiến nghị/đề xuất lên trên.
UPWARD_ORGS = {
    "org:chinh_phu", "org:quoc_hoi", "org:uy_ban_thuong_vu_quoc_hoi", "org:bo_chinh_tri",
    "org:ban_bi_thu", "org:ban_chap_hanh_trung_uong_dang",
}

CANON_ORG_HEADS = {
    "org:chinh_phu": ["per:le_minh_hung", "per:pham_minh_chinh"],
    "org:bo_chinh_tri": ["per:to_lam", "per:le_minh_hung"],
    "org:ban_bi_thu": ["per:to_lam", "per:tran_cam_tu", "per:le_minh_hung"],
    "org:ban_chap_hanh_trung_uong_dang": ["per:to_lam"],
    "org:quoc_hoi": ["per:tran_thanh_man"],
    "org:uy_ban_thuong_vu_quoc_hoi": ["per:tran_thanh_man"],
    "org:uy_ban_kiem_tra_trung_uong": ["per:tran_cam_tu"],
    "org:ban_to_chuc_trung_uong": ["per:le_minh_hung"],
    "org:bo_cong_an": ["per:luong_tam_quang", "per:to_lam"],
    "org:bo_quoc_phong": ["per:phan_van_giang"],
    "org:bo_tai_chinh": ["per:ngo_van_tuan", "per:nguyen_van_thang_chinh_khach", "per:ho_duc_phoc"],
    "org:bo_xay_dung": ["per:tran_hong_minh", "per:nguyen_thanh_nghi"],
    "org:bo_noi_vu": ["per:nguyen_tien_hai_chinh_khach", "per:do_thanh_binh", "per:pham_thi_thanh_tra"],
    "org:bo_ngoai_giao": ["per:le_hoai_trung", "per:bui_thanh_son"],
    "org:bo_tu_phap": ["per:hoang_thanh_tung_chinh_khach", "per:nguyen_hai_ninh", "per:le_thanh_long"],
    "org:bo_giao_duc_va_dao_tao": ["per:hoang_minh_son", "per:nguyen_kim_son"],
}


def read(name: str) -> list[dict]:
    p = PROC / name
    return list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []


def write(name: str, rows: list[dict], fields: list[str]):
    with (OUT / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


GENERIC_ORG_KEYS = {
    "ủy ban nhân dân tỉnh", "ủy ban nhân dân thành phố", "hội đồng nhân dân tỉnh",
    "hội đồng nhân dân thành phố", "ủy ban nhân dân", "hội đồng nhân dân", "tổng cục", "ủy ban kiểm tra",
    "đảng ủy", "ủy ban kiểm tra đảng ủy", "sở", "công an", "ủy ban", "ban chỉ đạo", "ủy ban nhân dân tỉnh việt nam",
}
KEEP_LONG = (
    "Hội ", "Ngân hàng", "Bộ đội", "Tập đoàn", "Tổng Liên đoàn", "Thông tấn", "Đài ", "Liên hiệp", "Học viện",
    "Tổng công ty", "Mặt trận", "Bảo hiểm", "Kho bạc",
)


def org_key(name: str) -> str:
    n = norm_text(name).lower().replace("–", "-")
    n = re.sub(r"\s+khóa\s+[ivxlc]+(?:\s*\(.*\))?$", "", n)  # "BCH TƯ Đảng ... khóa X" ≡ BCH TƯ Đảng
    n = re.sub(r"\s*\((?:việt nam|nước|tỉnh|thành phố)\)", "", n)
    n = re.sub(r"\s+nước cộng hòa xã hội chủ nghĩa việt nam$", "", n)
    n = re.sub(r"\s+(?:đảng cộng sản việt nam|việt nam)$", "", n)
    n = re.sub(r"^ban chấp hành trung ương$", "ban chấp hành trung ương đảng", n)
    n = re.sub(r"^((?:ủy ban|hội đồng) .+?)\s+(?:của|thuộc)\s+quốc hội$", r"\1", n)
    n = re.sub(r"^(ban bí thư|bộ chính trị)\s+(?:ban chấp hành\s+)?trung ương(?:\s+đảng)?$", r"\1", n)
    n = re.sub(r"\s*-\s*", " ", n)
    n = re.sub(r"(?<!\w)tp\.?\s*(?=\w)", "thành phố ", n)
    n = re.sub(r"thành phố (?:hcm|thành phố hồ chí minh)\b", "thành phố hồ chí minh", n)
    n = re.sub(r"^(?:ban chấp hành\s+)?trung ương đoàn thanh niên cộng sản hồ chí minh$", "trung ương đoàn", n)
    # "Sở GD&ĐT thành phố Hà Nội" ≡ "Sở GD&ĐT Hà Nội": bỏ cấp hành chính đứng trước tên tỉnh ở cuối tên cơ quan
    n = _PROV_TAIL_RE().sub(r" \1", n)
    return re.sub(r"\s+", " ", n).strip()


_prov_tail_cache: list = []


def _PROV_TAIL_RE():  # noqa: N802 - dựng muộn vì PROV_NAMES khai báo sau
    if not _prov_tail_cache:
        names = sorted({norm_text(x).lower() for x in PROV_NAMES}, key=len, reverse=True)
        _prov_tail_cache.append(re.compile(r"\s(?:tỉnh|thành phố)\s+(" + "|".join(map(re.escape, names)) + r")$"))
    return _prov_tail_cache[0]


_PC = json.loads((ROOT / "config" / "provinces_2025.json").read_text(encoding="utf-8"))
CENTRAL = set(_PC["central_cities"]) | {"Thành phố Hồ Chí Minh"}
PROV_ALIAS = {
    **_PC["aliases"],
    "Hồ Chí Minh": "Thành phố Hồ Chí Minh",
    "TP.HCM": "Thành phố Hồ Chí Minh",
    "TPHCM": "Thành phố Hồ Chí Minh",
    "HCM": "Thành phố Hồ Chí Minh",
}
PROV_NAMES = sorted({n for v in _PC["merge"].values() for n in v} | set(_PC["merge"]) | set(PROV_ALIAS), key=len, reverse=True)
PROV_RE = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, PROV_NAMES)) + r")(?!\w)")
GENERIC_LOCAL = re.compile(
    r"^(?:Sở .+|Ban .+ (?:Tỉnh ủy|Thành ủy)|Ủy ban Kiểm tra (?:Tỉnh ủy|Thành ủy)|"
    r"Văn phòng (?:Tỉnh ủy|Thành ủy|Ủy ban nhân dân)|Tỉnh ủy|Thành ủy|"
    r"Công an (?:tỉnh|thành phố|cấp tỉnh)|Bộ Chỉ huy Quân sự(?: tỉnh| thành phố)?|"
    r"Đoàn đại biểu Quốc hội(?: tỉnh| thành phố)?)$"
)


def prov_of_org(o: dict) -> str:
    m = PROV_RE.search(o.get("name", ""))
    p = m.group(1) if m else (o.get("province") or "")
    return PROV_ALIAS.get(p, p)


def is_generic_local(o: dict) -> bool:
    return bool(GENERIC_LOCAL.match(o["name"])) and not PROV_RE.search(o["name"])


EXTRA_TITLES = [
    "Tư lệnh", "Phó Tư lệnh", "Chính ủy", "Phó Chính ủy", "Tổng Tham mưu trưởng", "Phó Tổng Tham mưu trưởng",
    "Đại sứ", "Chủ nhiệm", "Phó Chủ nhiệm", "Bí thư thứ nhất", "Thủ trưởng", "Trợ lý", "Thư ký",
    "Phó Chủ tịch Thường trực", "Phó Bí thư Thường trực", "Phó Trưởng ban Thường trực", "Thứ trưởng Thường trực",
]
TITLES = sorted(set(ALL_TITLES) | set(EXTRA_TITLES), key=len, reverse=True)
ORG_START = re.compile(
    r"^(?:Bộ|Ủy ban|Ban|Tỉnh ủy|Thành ủy|Huyện ủy|Hội đồng|Văn phòng|Cục|Tổng cục|Vụ|Quốc hội|Chính phủ|"
    r"Tòa|Viện|Sở|Đảng|Học viện|Đại học|Ngân hàng|Tập đoàn|Tổng công ty|Kiểm toán|Thanh tra|Quân|Bộ đội|"
    r"Công an|Đoàn|Trung ương|UBND|HĐND|Mặt trận|Liên|Hội|Thông tấn|Đài|Báo|Kho bạc|Bảo hiểm|Nhà nước|"
    r"nước|tỉnh|thành phố|huyện|Tổng)\b"
)

SPECIAL = {
    ("org:ban_bi_thu", "Bí thư"): "Bí thư Trung ương Đảng",
    ("org:ban_bi_thu", "Thường trực"): "Thường trực Ban Bí thư",
    ("org:chu_tich_nuoc", "Chủ tịch"): "Chủ tịch nước",
    ("org:quoc_hoi", "Đại biểu"): "Đại biểu Quốc hội",
    ("org:bo_chinh_tri", "Ủy viên"): "Ủy viên Bộ Chính trị",
    ("org:chu_tich_nuoc", "Phó Chủ tịch"): "Phó Chủ tịch nước",
    ("org:ban_chap_hanh_trung_uong_dang", "Ủy viên"): "Ủy viên Trung ương Đảng",
    ("org:ban_chap_hanh_trung_uong_dang", "Ủy viên Ban Chấp hành Trung ương Đảng"): "Ủy viên Trung ương Đảng",
    ("org:ban_chap_hanh_trung_uong_dang", "Ủy viên dự khuyết"): "Ủy viên dự khuyết Trung ương Đảng",
}


def norm_role(role: str, org_name: str = "", org_id: str = "") -> tuple[str, str]:
    r = norm_text(role or "").strip(" ,;")
    pre = ""
    m = re.match(r"^(nguyên|tân|cựu|cố|quyền)\s+", r, re.I)
    if m:
        pre = {"cựu": "nguyên", "cố": "nguyên"}.get(m.group(1).lower(), m.group(1).lower())
        r = r[m.end() :]
    for on in {norm_text(org_name), re.sub(r" Việt Nam$", "", norm_text(org_name))} - {""}:
        i = r.lower().find(" " + on.lower())
        if i > 0 and i + 1 + len(on) >= len(r) - 12:
            head = r[:i].strip(" ,")
            if re.fullmatch(r"(?:Phó\s+)?Tổng", head, re.I):
                # "Tổng Thanh tra Chính phủ" / "Tổng Kiểm toán Nhà nước": tên chức danh chứa tên cơ quan
                core = re.sub(r"\s+(?:Chính phủ|Nhà nước)$", "", on)
                head = f"{head} {core}"
            r = head
            break
    r = re.sub(r"\bTrưởng Ban\b", "Trưởng ban", r)
    r = re.sub(r"\b([Tt])hường trực\b", "Thường trực", r)
    r = re.sub(r"^Phó (\w)", lambda x: "Phó " + x.group(1).upper(), r)
    r = re.sub(r"^Phó Trưởng Ban\b", "Phó Trưởng ban", r)
    for t in TITLES:
        tl = re.sub(r"\bTrưởng Ban\b", "Trưởng ban", t)
        if r.lower().startswith(tl.lower()) and len(r) > len(tl):
            rest = r[len(tl) :].strip(" ,")
            if ORG_START.match(rest) and t not in ("Ủy viên", "Bí thư", "Trưởng", "Phó Trưởng") or not rest:
                r = tl
            break
    if r == "Phó":
        r = "Cấp phó"
    r = (r[:1].upper() + r[1:]) if r else ""
    on_low = norm_text(org_name).lower()
    if on_low.startswith(("đảng ủy", "tỉnh ủy", "thành ủy", "huyện ủy", "quận ủy", "thị ủy", "đảng bộ")):
        rl = r.lower()
        if rl in ("bí thư đảng ủy", "bí thư tỉnh ủy", "bí thư thành ủy", "bí thư huyện ủy", "bí thư quận ủy", "bí thư thị ủy"):
            r = "Bí thư"
        elif rl in ("phó bí thư đảng ủy", "phó bí thư tỉnh ủy", "phó bí thư thành ủy", "phó bí thư huyện ủy"):
            r = "Phó Bí thư"
        elif rl in ("phó bí thư thường trực đảng ủy", "phó bí thư thường trực tỉnh ủy", "phó bí thư thường trực thành ủy"):
            r = "Phó Bí thư Thường trực"
    return SPECIAL.get((org_id, r), r), pre


def role_kind(r: str) -> str:
    if r.startswith(("Ủy viên", "Đại biểu", "Thành viên", "Thẩm phán", "Kiểm sát viên", "Trợ lý", "Thư ký")):
        return "Thành viên"
    if r.startswith(("Phó", "Cấp phó", "Thứ trưởng")) or " phó" in r.lower():
        return "Cấp phó"
    return "Cấp trưởng"


MULTI_SEAT_ROLE_PREFIXES = (
    "Phó",
    "Cấp phó",
    "Thứ trưởng",
    "Ủy viên",
    "Đại biểu",
    "Thành viên",
    "Thẩm phán",
    "Trợ lý",
    "Thư ký",
    "Bí thư Trung ương Đảng",
    "Kiểm sát viên",
)


MULTI_SEAT_AT_ORG = {("Bí thư", "org:trung_uong_doan"), ("Bí thư", "org:trung_uong_doan_thanh_nien_cong_san_ho_chi_minh")}


def is_multi_seat_role(role: str, org_id: str = "") -> bool:
    """Chỉ các chức vụ tập thể/nhiều ghế mới có thể có 2 người cùng đương nhiệm đồng thời trong 1 đơn vị."""
    return role.startswith(MULTI_SEAT_ROLE_PREFIXES) or " phó" in role.lower() or (role, org_id) in MULTI_SEAT_AT_ORG


def parse_tenure_bound(val: str, is_end: bool) -> tuple[date | None, int]:
    """Chuyển chuỗi thời gian (YYYY / YYYY-MM / YYYY-MM-DD) sang mốc ngày và độ chính xác (1/2/3)."""
    s = (val or "").strip()
    if not s:
        return None, 0
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m:
        y, mo, d = int(m.group(1)), min(12, max(1, int(m.group(2)))), min(28, max(1, int(m.group(3))))
        return date(y, mo, d), 3
    m = re.match(r"^(\d{4})-(\d{1,2})$", s)
    if m:
        y, mo = int(m.group(1)), min(12, max(1, int(m.group(2))))
        return date(y, mo, 28 if is_end else 1), 2
    m = re.match(r"^(\d{4})$", s)
    if m:
        y = int(m.group(1))
        return (date(y, 12, 31) if is_end else date(y, 1, 1)), 1
    return None, 0


def find_tenure_overlap(
    ivs1: list[tuple[date, date, int, int]],
    ivs2: list[tuple[date, date, int, int]],
    min_days: int = 30,
) -> tuple[date, date] | None:
    """Trả về khoảng thời gian giao nhau dài nhất (ít nhất min_days ngày), bỏ qua ranh giới bàn giao cùng năm."""
    best: tuple[date, date] | None = None
    best_days = min_days - 1
    for s1, e1, sp1, ep1 in ivs1:
        for s2, e2, sp2, ep2 in ivs2:
            if (ep1 == 1 and sp2 == 1 and e1.year == s2.year) or (ep2 == 1 and sp1 == 1 and e2.year == s1.year):
                continue
            ov_s = max(s1, s2)
            ov_e = min(e1, e2)
            days = (ov_e - ov_s).days
            if days > best_days:
                best_days = days
                best = (ov_s, ov_e)
    return best


TOP_ROLES = (
    "Tổng Bí thư", "Chủ tịch nước", "Thủ tướng", "Chủ tịch Quốc hội", "Thường trực Ban Bí thư",
    "Chủ tịch · Ủy ban Trung ương Mặt trận", "Phó Chủ tịch nước", "Phó Thủ tướng", "Phó Chủ tịch Quốc hội",
)
STALE_OPEN_DAYS = 5 * 365  # nhiệm kỳ "đến nay" mở quá 5 năm trước một quan sát mâu thuẫn -> coi là lỗi thời
PERSONNEL_EXIT_RELS = ("MIEN_NHIEM", "DIEU_DONG", "KY_LUAT", "BO_NHIEM")


def consolidate_positions(
    edges: list[dict], orgs: dict, today: date, person_names: dict[str, str] | None = None,
    audit_path: Path | None = None,
) -> tuple[list[dict], Counter]:
    """Hợp nhất lịch sử chức vụ (cạnh GIU_CHUC_VU) trước khi chiếu sang Person.

    Cạnh chức vụ từ tin tức chỉ là MỘT lần quan sát tại ngày đăng bài (start = ngày bài, current=True),
    không phải một nhiệm kỳ đã biết điểm kết thúc. Nếu để nguyên, mọi chức vụ từng được nhắc sẽ
    mang nhãn "đến nay" vĩnh viễn. Các bước:
      1. Chuẩn hóa (chức danh, cơ quan): norm_role + nâng "Tổng Thanh tra @ Chính phủ" -> "@ Thanh tra Chính phủ".
      2. Quan sát tin tức nằm trong một nhiệm kỳ đã biết của cùng chức vụ -> hấp thụ vào nhiệm kỳ đó.
         Nhiều quan sát tin tức của cùng chức vụ -> gộp thành một bản ghi mở bắt đầu từ lần sớm nhất.
      3. Gộp các nhiệm kỳ chồng lấn của cùng (người, chức danh, cơ quan).
      4. Đóng nhiệm kỳ "đến nay" của chức vụ một ghế khi (a) người khác bắt đầu giữ đúng chức vụ đó sau
         ít nhất 30 ngày, hoặc (b) có sự kiện miễn nhiệm/điều động/bổ nhiệm sau đó mà bằng chứng nêu
         đúng chức danh và cơ quan/địa phương của chức vụ.
    """
    stats: Counter = Counter()
    name_to_org = {norm_text(o["name"]).lower(): oid for oid, o in orgs.items()}
    pos_edges, other = [], []
    for e in edges:
        (pos_edges if e["rel"] == "GIU_CHUC_VU" and e["dst"] in orgs else other).append(e)

    def bound(v: str, is_end: bool) -> date | None:
        return parse_tenure_bound(v, is_end)[0]

    # 1. Chuẩn hóa chức danh/cơ quan
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for e in pos_edges:
        e = dict(e)
        d = e["dst"]
        role, pre = norm_role(e.get("role", ""), orgs[d]["name"], d)
        role = role or "Thành viên"
        m = re.match(r"^(?:Phó\s+)?Tổng\s+(.+)$", role)
        if m:
            lifted = name_to_org.get(f"{m.group(1)} {norm_text(orgs[d]['name'])}".lower())
            if lifted and lifted != d:
                d = lifted
                stats["org_lifted"] += 1
        if role != e.get("role") or d != e["dst"]:
            stats["role_or_org_canonicalized"] += 1
        e["role"], e["dst"], e["org_name"] = role, d, orgs[d]["name"]
        is_news = (e.get("source") or "").startswith("http")
        e["_news"] = is_news and not e.get("end")
        if pre == "nguyên":
            e["current"] = "False"
            if e["_news"]:
                # "nguyên X" trong bài ngày t: chỉ biết nhiệm kỳ đã kết thúc trước t
                e["end"], e["start"], e["_news"] = e.get("start", ""), "", False
                stats["news_former_obs"] += 1
        elif not is_news and not e.get("end") and e.get("current") not in ("True", True):
            # Infobox Wikipedia không ghi ô "kết thúc" -> thường là đang đương nhiệm; chỉ tin với nhiệm kỳ gần đây,
            # bước 4 sẽ đóng lại nếu có người kế nhiệm.
            s_dt = bound(e.get("start", ""), False)
            if s_dt and (today - s_dt).days <= 5 * 365:
                e["current"] = "True"
                stats["wiki_open_reactivated"] += 1
        groups[(e["src"], role, d)].append(e)

    # 1b. Cơ quan chung chung (vd "Sở Giáo dục và Đào tạo" thiếu địa phương) -> hấp thụ vào cơ quan cụ thể cùng chức danh
    by_person_role: dict[tuple[str, str], list[str]] = defaultdict(list)
    for (pid, role, d) in groups:
        by_person_role[(pid, role)].append(d)
    for (pid, role), ds in by_person_role.items():
        for d in ds:
            if orgs[d].get("cu_the") != "False":
                continue
            gname = orgs[d]["name"].lower()
            target = next((x for x in ds if x != d and orgs[x]["name"].lower().startswith(gname + " ")), None)
            if target:
                for r in groups.pop((pid, role, d)):
                    r["dst"], r["org_name"] = target, orgs[target]["name"]
                    groups[(pid, role, target)].append(r)
                stats["generic_org_absorbed"] += 1

    # 2 + 3. Hấp thụ quan sát tin tức và gộp nhiệm kỳ chồng lấn
    merged: list[dict] = []
    for key, recs in groups.items():
        spans = [r for r in recs if not r["_news"]]
        if len(spans) > 1 and any(r.get("start") for r in spans):
            before = len(spans)
            spans = [r for r in spans if r.get("start") or not r.get("end")]
            stats["former_obs_absorbed"] += before - len(spans)
        news = sorted((r for r in recs if r["_news"]), key=lambda r: r.get("start") or "9999")
        keep_news = []
        for r in news:
            t = bound(r.get("start", ""), False)
            covered = t is not None and any(
                (bound(x.get("start", ""), False) or date.min) <= t <= (bound(x.get("end", ""), True) or today)
                for x in spans + keep_news
            )
            if covered:
                stats["news_obs_absorbed"] += 1
                for x in keep_news:
                    if (bound(x.get("start", ""), False) or date.min) <= t:
                        x["_nobs"] = x.get("_nobs", 1) + 1
                continue
            closed_ends = [bound(x.get("end", ""), True) for x in spans if x.get("end")]
            if (t is not None and spans and len(closed_ends) == len(spans) and not is_multi_seat_role(key[1], key[2])
                    and all(ce and ce < t for ce in closed_ends)):
                # Chức vụ một ghế mà nhiệm kỳ (nguồn có cấu trúc) đã kết thúc trước ngày bài báo:
                # bài nhắc lại chức vụ cũ ("Với vai trò Bộ trưởng Bộ Y tế, bà X đã ...") -> không mở nhiệm kỳ mới
                stats["news_obs_historical"] += 1
                continue
            r["_nobs"] = 1
            keep_news.append(r)
        recs = spans + keep_news
        recs.sort(key=lambda r: (bound(r.get("start", ""), False) or date.min))
        out: list[dict] = []
        for r in recs:
            if out:
                prev = out[-1]
                ps, pe = bound(prev.get("start", ""), False), bound(prev.get("end", ""), True)
                rs = bound(r.get("start", ""), False)
                prev_open = not prev.get("end")
                if ps and rs and (prev_open or (pe and rs <= pe)):
                    re_ = bound(r.get("end", ""), True)
                    if prev_open and not prev["_news"]:
                        pass  # nhiệm kỳ mở từ nguồn có cấu trúc đã bao trùm
                    elif not r.get("end"):
                        prev["end"] = ""
                        prev["current"] = r.get("current", "")
                    elif not prev_open and re_ and re_ > pe:
                        prev["end"] = r["end"]
                    stats["overlap_merged"] += 1
                    continue
            out.append(r)
        merged.extend(out)

    # 4. Đóng nhiệm kỳ mở đã lỗi thời (ghi nhật ký kiểm toán vào data/eval/position_closures_audit.csv)
    closure_log: list[dict] = []
    by_pos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in merged:
        by_pos[(r["role"], r["dst"])].append(r)
    exits: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for e in other:
        if e["rel"] in PERSONNEL_EXIT_RELS and e["dst"].startswith("per:"):
            t = bound(e.get("event_date") or e.get("date") or "", False)
            if t:
                src_name = orgs.get(e["src"], {}).get("name", "")
                exits[e["dst"]].append((t, f"{e.get('evidence', '')} {src_name}".lower()))
    for r in merged:
        if r.get("end") or r.get("current") not in ("True", True):
            continue
        rs = bound(r.get("start", ""), False)
        if rs is None:
            continue
        close_at = None
        if not is_multi_seat_role(r["role"], r["dst"]) and orgs[r["dst"]].get("cu_the") != "False":
            later = []
            r_structured = not (r.get("source") or "").startswith("http")
            for x in by_pos[(r["role"], r["dst"])]:
                xs = bound(x.get("start", ""), False)
                if x["src"] == r["src"] or xs is None:
                    continue
                gap = (xs - rs).days
                structured = not (x.get("source") or "").startswith("http")
                if r_structured and not structured and x.get("_nobs", 1) < 2 and (xs - rs).days < STALE_OPEN_DAYS:
                    continue  # một bài báo đơn lẻ không đủ để đóng nhiệm kỳ Wikipedia còn mới (< 5 năm)
                # người kế nhiệm bắt đầu sau >= 30 ngày; hoặc nguồn có cấu trúc (Wikipedia) bắt đầu cùng/sau ngày
                # quan sát tin tức (vd bài "điều động ông X, Bí thư Tỉnh ủy Sơn La" đúng ngày người mới nhận chức)
                if gap >= 30 or (gap >= 0 and structured and (r.get("source") or "").startswith("http")):
                    later.append(xs)
            if later:
                close_at = max(min(later), rs)
                stats["closed_by_successor"] += 1
                succ = next(x["src"] for x in by_pos[(r["role"], r["dst"])] if bound(x.get("start", ""), False) == min(later))
                closure_log.append({"person": r["src"], "role": r["role"], "org": orgs[r["dst"]]["name"], "start": r.get("start", ""),
                                    "closed_at": close_at.isoformat(), "rule": f"successor:{succ}", "evidence": ""})
        # 4a-bis. Tự thăng chức trong cùng cơ quan: khi cùng 1 người nhậm chức Cấp trưởng (Bộ trưởng, Chủ tịch, Bí thư, Giám đốc...)
        # tại đúng cơ quan đó sau >= 1 ngày, tự động đóng nhiệm kỳ Cấp phó (Thứ trưởng, Phó...) đang mở của chính họ tại cơ quan đó.
        if close_at is None and role_kind(r["role"]) == "Cấp phó" and orgs[r["dst"]].get("cu_the") != "False":
            later_self_head = [
                bound(x.get("start", ""), False)
                for x in merged
                if x["src"] == r["src"]
                and x["dst"] == r["dst"]
                and role_kind(x["role"]) == "Cấp trưởng"
                and (bound(x.get("start", ""), False) or date.min) > rs
            ]
            later_self_head = [dt_h for dt_h in later_self_head if dt_h is not None]
            if later_self_head:
                close_at = min(later_self_head)
                stats["closed_by_self_promotion"] += 1
                closure_log.append({
                    "person": r["src"], "role": r["role"], "org": orgs[r["dst"]]["name"],
                    "start": r.get("start", ""), "closed_at": close_at.isoformat(),
                    "rule": "self_promotion_to_head", "evidence": "",
                })
        if (close_at is None and (r.get("source") or "").startswith("http") and r.get("_nobs", 1) < 2
                and not is_multi_seat_role(r["role"], r["dst"]) and orgs[r["dst"]].get("cu_the") != "False"):
            # Một bài báo đơn lẻ mâu thuẫn với người đương nhiệm theo nguồn có cấu trúc (Wikipedia) đã nhận chức trước đó
            holder = next((x for x in by_pos[(r["role"], r["dst"])] if x["src"] != r["src"]
                           and not (x.get("source") or "").startswith("http") and not x.get("end")
                           and x.get("current") in ("True", True)
                           and (bound(x.get("start", ""), False) or date.max) <= rs
                           and (rs - (bound(x.get("start", ""), False) or rs)).days < STALE_OPEN_DAYS), None)
            if holder:
                r["current"] = "False"
                stats["news_conflicts_structured_holder"] += 1
                closure_log.append({"person": r["src"], "role": r["role"], "org": orgs[r["dst"]]["name"], "start": r.get("start", ""),
                                    "closed_at": "", "rule": f"conflict_structured:{holder['src']}", "evidence": r.get("evidence", "")[:300]})
                continue
        if close_at is None and role_kind(r["role"]) != "Thành viên":
            o = orgs[r["dst"]]
            so = short_org(o["name"]).lower()
            cues = {so, o["name"].lower()}
            if o.get("province"):
                cues.add(o["province"].lower().replace("thành phố ", ""))
            m_type = re.match(r"(ubnd|hđnd|ubmttq|tỉnh ủy|thành ủy|đảng ủy|\S+)", so)
            type_tok = m_type.group(1) if m_type else so
            type_alt = {"ubnd": "ủy ban nhân dân", "hđnd": "hội đồng nhân dân"}.get(type_tok, type_tok)
            role_pat = r"(?<!phó )" + re.escape(r["role"].lower()) + r"\W{1,3}(?:" + re.escape(type_tok) + "|" + re.escape(type_alt) + ")"
            # nhóm "old" = cụm chức vụ bị thôi/rời; tên cơ quan/địa bàn phải nằm TRONG cụm này (không phải ở chức vụ mới)
            exit_re = re.compile(
                r"(?:miễn nhiệm|thôi giữ|thôi chức|thôi làm|thôi đảm nhiệm|cách chức|bãi nhiệm)[^.;]{0,25}?(?P<old>"
                + role_pat + r"[^,.;]{0,45})"
            )
            move_re = re.compile(
                r"(?:điều động|luân chuyển)[^.;]{0,60}?(?:ông|bà|đồng chí)\s+[^,.;]{3,30},\s*(?:[^,.;]{0,60},\s*)?(?P<old>"
                + role_pat + r"[^,.;]{0,45}),[^.;]{0,30}?(?:giữ chức|làm|nhận nhiệm vụ)"
            )
            for t, ev in sorted(exits.get(r["src"], [])):
                if (t - rs).days < 1:
                    continue
                pname = (person_names or {}).get(r["src"], "").lower()
                m_ex = exit_re.search(ev)
                if m_ex and pname:
                    # người bị miễn nhiệm = người ĐẦU TIÊN được nêu sau mệnh đề ("... đối với ông X")
                    m_who = re.search(r"(?:ông|bà|đồng chí)\s+(.{3,40})", ev[m_ex.start("old"): m_ex.end() + 150])
                    if not (m_who and m_who.group(1).startswith(pname)):
                        m_ex = None
                if m_ex is None:
                    m_ex = move_re.search(ev)
                    if m_ex and pname and pname not in m_ex.group(0):
                        m_ex = None  # mệnh đề điều động nói về người khác trong cùng câu
                if m_ex and any(c and c in m_ex.group("old") for c in cues | {short_org(o["name"]).lower().split(" ", 1)[-1]}):
                    close_at = t
                    stats["closed_by_exit_event"] += 1
                    closure_log.append({"person": r["src"], "role": r["role"], "org": o["name"], "start": r.get("start", ""),
                                        "closed_at": t.isoformat(), "rule": "exit_event", "evidence": ev[:300]})
                    break
        if close_at:
            r["end"] = close_at.isoformat()
            r["current"] = "False"
    for r in merged:
        r.pop("_news", None)
        r.pop("_nobs", None)
    stats["positions_in"], stats["positions_out"] = len(pos_edges), len(merged)
    audit = audit_path
    if closure_log and audit is not None and audit.parent.exists():
        with audit.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(closure_log[0]))
            w.writeheader()
            w.writerows(closure_log)
    return other + merged, stats


def short_org(name: str) -> str:
    return (
        name.replace("Ủy ban nhân dân", "UBND")
        .replace("Hội đồng nhân dân", "HĐND")
        .replace("Ủy ban Mặt trận Tổ quốc Việt Nam", "UBMTTQ")
        .replace("Ban Chấp hành Trung ương Đảng", "BCH Trung ương Đảng")
    )


def load_event_attributes() -> dict[str, dict]:
    """Đọc các tham số sự kiện chi tiết từ nodes_event.csv (nếu đã sinh) để gắn lên cạnh Person -> Person."""
    ev_path = OUT / "nodes_event.csv"
    if not ev_path.exists():
        return {}
    ev_map = {}
    with ev_path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ev_map[r["id"]] = r
    return ev_map


def corroborated_people(raw_mentions: list[dict], person_remap: dict[str, str], pending: set[str]) -> set[str]:
    """Tìm hồ sơ có tên kèm chức danh hoặc cấp hàm ở nhiều nguồn báo."""
    sources = defaultdict(set)
    evidence = defaultdict(set)
    for mention in raw_mentions:
        pid = person_remap.get(mention["person_id"], mention["person_id"])
        if pid not in pending:
            continue
        name = norm_text(mention.get("name", ""))
        sentence = norm_text(mention.get("evidence", ""))
        if not name or not sentence:
            continue
        hit = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence, re.IGNORECASE)
        if not hit:
            continue
        before = sentence[max(0, hit.start() - 100):hit.start()]
        after = sentence[hit.end():hit.end() + 100].lstrip(" ,–-")
        rank = RANK_HON_END_RE.search(before)
        has_rank = rank and rank["t"].casefold() not in {"ông", "bà", "đồng chí", "các đồng chí"}
        if TITLE_END_RE.search(before) or TITLE_START_RE.match(after) or has_rank:
            host = (urlsplit(mention.get("url", "")).hostname or "").removeprefix("www.").removeprefix("m.")
            if host:
                sources[pid].add(host)
                evidence[pid].add(sentence.casefold())
    return {pid for pid, hosts in sources.items() if len(hosts) >= 2 and len(evidence[pid]) >= 2}


def main(news_first: bool = True, min_people: int = MIN_PERSON_COUNT):
    OUT.mkdir(parents=True, exist_ok=True)
    persons = {r["id"]: r for f in ("nodes_person.csv", "nodes_person_news.csv") for r in read(f)}
    orgs = {r["id"]: r for f in ("nodes_org.csv", "nodes_org_news.csv") for r in read(f)}
    provs = {r["id"]: r for f in ("nodes_province.csv", "nodes_province_news.csv") for r in read(f)}
    news_edges = read("edges_news.csv")
    edges = read("edges_wiki.csv") + news_edges + read("edges_family.csv")
    ev_attr_map = load_event_attributes()
    for edge in news_edges:
        event_id = edge.get("event_id")
        if event_id and edge["rel"] in EVENT_RELS and edge.get("evidence"):
            details = extract_event_arguments(
                edge["evidence"], edge["rel"], edge.get("method", "").removeprefix("rule:")
            )
            stored = ev_attr_map.get(event_id, {})
            ev_attr_map[event_id] = {**details, **{k: v for k, v in stored.items() if v}}

    for edge in edges:
        if edge["rel"] == "QUE_QUAN" and edge.get("source") == "wikipedia:nơi sinh":
            edge["rel"] = "NOI_SINH"
    prov_name_lower = {norm_text(n).lower() for n in PROV_NAMES}
    extra_bad_names = {
        # Nguyên thủ / lãnh đạo nước ngoài lọt từ tin đối ngoại
        "Chu Ân Lai", "Đinh Tiết Tường", "Doãn Lực", "Lý Thư Lỗi", "Thái Kỳ",
        "Triệu Lạc Tế", "Vương Hộ Ninh", "Vương Tiểu Hồng", "Lý Cường", "Hàn Chính",
        "Vương Nghị", "Tập Cận Bình", "Lý Hiển Long", "Lý Quang Diệu", "Lý Khắc Cường",
        "Ôn Gia Bảo", "Hồ Cẩm Đào", "Giang Trạch Dân", "Mao Trạch Đông", "Đặng Tiểu Bình",
        "Kim Jong", "Kim Jong Il", "Kim Jong Un", "Kim Hourn", "Kim Hak",
        # Nhân vật lịch sử / cố lãnh đạo (đã qua đời từ lâu, không thuộc mạng đương đại)
        "Trần Hưng Đạo", "Trần Phú", "Lê Hồng Phong", "Hà Huy Tập", "Nguyễn Văn Cừ",
        "Đỗ Mười", "Lê Đức Anh", "Võ Văn Kiệt", "Lê Duẩn", "Trường Chinh",
        "Phạm Văn Đồng", "Tôn Đức Thắng", "Lê Quang Đạo", "Bùi Thiện Ngộ",
        "Đặng Quân Thụy", "Trương Vĩnh Trọng", "Trần Quốc Hoàn", "Phạm Hùng",
        "Nguyễn Văn Linh", "Lê Khả Phiêu",
        # Địa danh / sông hồ / cụm cắt cụt bị NER nhận nhầm thành người
        "Hồ Gươm", "Hồ Tây", "Hồ Hoàn Kiếm", "Hồ Nam", "Thái Bình Dương",
        "Ninh Cơ", "Hoàng Long", "Lâm Đông", "Cao Lãnh", "Châu Thành", "Hà Tiên",
        "Phạm Minh", "Đoàn Chủ", "Đoàn Đại", "Đoàn Luật", "Đoàn Ngoại",
        "Đoàn Thanh", "Đoàn Thư", "Đoàn Thường", "Đoàn Bắc Ninh", "Đoàn Nguyễn Minh Triết",
    }
    extra_bad_lower = {norm_text(n).lower() for n in extra_bad_names}
    junk_person_re = re.compile(
        r"^(?:Đoàn\s+(?:Kiểm|Công|Đại\s+biểu|Giám\s+sát|Thanh\s+tra|Chủ|Đại|Luật|Ngoại|Thanh|Thư|Thường)(?:\s|$)|"
        r"Ban\s+(?:Chỉ|Tổ|Nội|Tuyên|Dân|Kinh|Đối|Thường|Chấp|Bí|Quản|Cán)|"
        r"Ủy\s+ban|Văn\s+phòng|Hội\s+đồng|Tổng\s+cục|Tỉnh\s+ủy|Thành\s+ủy|Đảng\s+ủy|"
        r"Thanh\s+tra|Kiểm\s+toán|Quốc\s+hội|Chính\s+phủ|Trung\s+ương|Bộ\s+|Sở\s+|Cục\s+|Vụ\s+)",
        re.IGNORECASE,
    )
    bad_pids = {
        pid for pid, p in persons.items()
        if p.get("name") in HISTORICAL_OR_FOREIGN
        or norm_text(p.get("name", "")).lower() in extra_bad_lower
        or pid == "per:news:ho_chi_minh"
        or norm_text(p.get("name", "")).lower() in prov_name_lower
        or bool(junk_person_re.search(norm_text(p.get("name", ""))))
        or ((p.get("birth_year") or "").strip().isdigit() and int(p["birth_year"]) < 1930)
    }
    priv_oids = {oid for oid, o in orgs.items() if PRIVATE_COMPANY_RE.search(norm_text(o.get("name", "")))}
    bad_oids = {oid for oid, o in orgs.items() if HISTORICAL_ORG_RE.search(o.get("name", ""))} | priv_oids
    if priv_oids:
        priv_pos_holders = {
            e["src"] for e in edges
            if e["rel"] == "GIU_CHUC_VU" and e["dst"] in priv_oids and e["src"].startswith("per:news:")
        }
        state_pos_holders = {
            e["src"] for e in edges
            if e["rel"] == "GIU_CHUC_VU" and e["dst"] not in bad_oids
        }
        bad_pids |= (priv_pos_holders - state_pos_holders)
    persons = {pid: p for pid, p in persons.items() if pid not in bad_pids}
    orgs = {oid: o for oid, o in orgs.items() if oid not in bad_oids}
    edges = [e for e in edges if e["src"] not in bad_pids and e["dst"] not in bad_pids and e["src"] not in bad_oids and e["dst"] not in bad_oids]
    for p in persons.values():
        p["name"] = clean_person_name(p.get("name", "")) or p.get("name", "")

    # Gộp các nút per:news:* bị lỗi dấu chính tả rõ ràng về nút Wikipedia chuẩn cùng ASCII slug (VD: Bùi Thành Sơn -> Bùi Thanh Sơn, Phạm Thi Thanh Trà -> Phạm Thị Thanh Trà, Trần Thanh Mấn -> Trần Thanh Mẫn)
    typo_remaps = {
        "per:news:bui_thanh_son": "per:bui_thanh_son",
        "per:news:pham_thi_thanh_tra": "per:pham_thi_thanh_tra",
        "per:news:tran_thanh_man": "per:tran_thanh_man",
        "per:news:tran_duc_thang": "per:tran_duc_thang",
    }
    active_typo = {k: v for k, v in typo_remaps.items() if k in persons and v in persons}
    if active_typo:
        for k in active_typo:
            persons.pop(k, None)
        for e in edges:
            if e["src"] in active_typo:
                e["src"] = active_typo[e["src"]]
            if e["dst"] in active_typo:
                e["dst"] = active_typo[e["dst"]]

    # Chặn gán nhầm chức vụ cấp quốc gia / Bộ trưởng cho nút per:news:* từ câu báo nhiễu (VD: Trần Thanh Vân bị gán nhầm Thủ tướng)
    # và chặn lỗi infobox Trợ lý bị tách thành Tổng Bí thư / Chủ tịch nước (VD: Tô Ân Xô)
    _NEWS_FORBIDDEN_TOP_ROLES = {
        "Tổng Bí thư", "Chủ tịch nước", "Phó Chủ tịch nước",
        "Thủ tướng", "Phó Thủ tướng", "Phó Thủ tướng Thường trực",
        "Chủ tịch Quốc hội", "Phó Chủ tịch Quốc hội", "Thường trực Ban Bí thư",
        "Ủy viên Bộ Chính trị", "Ủy viên Thường vụ Bộ Chính trị",
        "Bí thư Trung ương Đảng", "Bộ trưởng",
    }
    _TOP_NATIONAL_ORGS = {"org:chinh_phu", "org:quoc_hoi", "org:chu_tich_nuoc", "org:ban_chap_hanh_trung_uong_dang", "org:bo_chinh_tri", "org:ban_bi_thu"}
    assistant_pids = {
        e["src"] for e in edges
        if e["rel"] == "GIU_CHUC_VU" and "trợ lý" in (e.get("role") or "").lower()
    }
    cleaned_edges = []
    for e in edges:
        if e["rel"] == "GIU_CHUC_VU":
            r_raw = re.sub(r"^(nguyên|tân|quyền)\s+", "", norm_text(e.get("role") or ""), flags=re.I).strip()
            src_id = e["src"]
            dst_id = e["dst"]
            is_news_edge = not str(e.get("source", "")).startswith("wikipedia")
            # 1) Chặn nút per:news:* nhận chức vụ cấp quốc gia / Bộ trưởng từ báo chí
            if src_id.startswith("per:news:") and (
                r_raw in _NEWS_FORBIDDEN_TOP_ROLES
                or (dst_id in _TOP_NATIONAL_ORGS and r_raw in ("Chủ tịch", "Phó Chủ tịch", "Thủ tướng", "Phó Thủ tướng", "Tổng Bí thư"))
            ):
                continue
            # 2) Chặn lỗi tách infobox "Trợ lý Tổng Bí thư, Chủ tịch nước" thành chức Tổng Bí thư / Chủ tịch nước / Thủ tướng
            if src_id in assistant_pids and dst_id in _TOP_NATIONAL_ORGS and r_raw in ("Tổng Bí thư", "Chủ tịch nước", "Thủ tướng"):
                continue
            # 3) Chặn cạnh tin tức gán chức vụ đỉnh cho nút Wikipedia (chỉ tin Wikipedia cho Tứ trụ / Bộ Chính trị)
            if is_news_edge and dst_id in _TOP_NATIONAL_ORGS and r_raw in _NEWS_FORBIDDEN_TOP_ROLES:
                continue
            # 4) Kiểm chứng bằng chứng câu gốc cho cạnh GIU_CHUC_VU từ báo chí: loại bỏ lỗi đồng tham chiếu sai người
            #    và lỗi gán nhầm chức danh của nhân vật khác đứng cùng câu (VD: Vũ Hồng Văn -> Tô Lâm, Vũ Hải Sản -> Lương Tam Quang)
            if is_news_edge:
                o_raw_name = orgs.get(dst_id, {}).get("name", "")
                if o_raw_name and org_key(o_raw_name) in GENERIC_ORG_KEYS:
                    continue
                ev_txt = norm_text(e.get("evidence") or "")
                pname = persons.get(src_id, {}).get("name", "")
                w_obs = int(float(e.get("weight") or 1))
                if ev_txt and pname and w_obs <= 5:
                    if pname.lower() not in ev_txt.lower():
                        continue
                    on_norm = org_key(o_raw_name)
                    all_g = extract_giu(ev_txt, [pname])
                    mine = [g for g in all_g if g["agent"].lower() == pname.lower()]
                    others = [
                        g for g in all_g
                        if g["agent"].lower() != pname.lower() and pname.lower() not in g["agent"].lower()
                    ]

                    def _matches_org(g_item: dict) -> bool:
                        go = org_key(g_item.get("target", ""))
                        return bool(len(go) >= 8 and len(on_norm) >= 8 and (go in on_norm or on_norm in go))

                    if not any(_matches_org(g) for g in mine) and any(_matches_org(g) for g in others):
                        continue
                    r_head = r_raw.lower().split()[0] if r_raw else ""
                    if mine and not any(_matches_org(g) or (r_head and r_head in g["role"].lower()) for g in mine):
                        continue
                    # Chặn mẫu giới từ kết thúc bằng dấu phẩy trước kính ngữ + tên người:
                    # "Theo quyết định của Chủ tịch UBND TP.HCM, ông/bà X..." (Chủ tịch không phải là X!)
                    if not mine and re.search(
                        rf",\s*(?:ông|bà|đồng\s+chí|anh|chị)\s+{re.escape(pname)}\b",
                        ev_txt,
                        flags=re.IGNORECASE,
                    ):
                        continue
        cleaned_edges.append(e)
    edges = cleaned_edges
    persons, edges, person_remap = resolve_duplicate_persons(persons, edges, orgs)
    for k, v in active_typo.items():
        person_remap[k] = person_remap.get(v, v)

    raw_mentions = read("person_mentions_news.csv")
    if news_first:
        # KIẾN TRÚC BÁO CHÍ LÀM GỐC (News-Primary): chỉ giữ các chính trị gia thực sự xuất hiện trong báo chí!
        mentioned = {person_remap.get(r["person_id"], r["person_id"]) for r in raw_mentions if r["person_id"] not in bad_pids}
        persons = {pid: p for pid, p in persons.items() if pid in mentioned}
        edges = [
            e for e in edges
            if (e["src_label"] != "Person" or e["src"] in persons)
            and (e["dst_label"] != "Person" or e["dst"] in persons)
        ]

    # ---- 1. Chuẩn hóa & khử trùng cơ quan nội bộ (để làm thuộc tính cạnh & chiếu sang Person)
    deg = Counter()
    for e in edges:
        deg[e["src"]] += 1
        deg[e["dst"]] += 1
    groups = defaultdict(list)
    for oid, o in orgs.items():
        groups[org_key(o["name"])].append(oid)
    remap, dropped = {}, set()
    for key, ids in groups.items():
        if key in GENERIC_ORG_KEYS:
            dropped.update(ids)
            continue
        keep = max(ids, key=lambda i: (deg[i], -len(i)))
        names = [orgs[i]["name"] for i in ids]
        abbr = lambda n: bool(re.search(r"(?<!\w)(?:Tp|TP|UBND|HĐND)\.?(?!\w)| - ", n))  # noqa: E731
        long_ = any(n.startswith(KEEP_LONG) for n in names)
        orgs[keep]["name"] = min(names, key=lambda n: (abbr(n), -len(n) if long_ else len(n)))
        for i in ids:
            if i != keep:
                remap[i] = keep
                for k in ("type", "level", "province"):
                    if not orgs[keep].get(k) or orgs[keep].get(k) == "Khác":
                        orgs[keep][k] = orgs[i].get(k) or orgs[keep].get(k)
    for i in list(remap) + list(dropped):
        orgs.pop(i, None)
    for o in orgs.values():
        o["province"] = prov_of_org(o)
        o["cu_the"] = "False" if is_generic_local(o) else "True"

    def fix(e):
        e = dict(e)
        e["src"] = remap.get(e["src"], e["src"])
        e["dst"] = remap.get(e["dst"], e["dst"])
        if e.get("to_org"):
            e["to_org"] = remap.get(e["to_org"], e["to_org"])
        return e

    edges = [fix(e) for e in edges if e["src"] not in dropped and e["dst"] not in dropped and e["src"] != e["dst"]]
    edges, pos_stats = consolidate_positions(
        edges, orgs, date.today(), {k: v.get("name", "") for k, v in persons.items()},
        audit_path=ROOT / "data" / "eval" / "position_closures_audit.csv",
    )
    print("Hợp nhất lịch sử chức vụ:", dict(pos_stats))

    # ---- 2. Gom thông tin Chức vụ, Cơ quan, Địa phương của từng Person
    today = date.today()
    positions = {}
    by_pos: dict[str, list[str]] = defaultdict(list)
    by_pos_tenures: dict[str, dict[str, list[tuple[date, date, int, int]]]] = defaultdict(lambda: defaultdict(list))
    by_org: dict[str, list[str]] = defaultdict(list)
    by_org_tenures: dict[str, dict[str, list[tuple[date, date, int, int]]]] = defaultdict(lambda: defaultdict(list))
    org_leaders: dict[str, list[str]] = defaultdict(list)
    org_leader_records: dict[str, list[tuple[str, date | None, date | None, bool, str]]] = defaultdict(list)
    by_prov_work: dict[str, list[str]] = defaultdict(list)
    by_prov_born: dict[str, list[str]] = defaultdict(list)
    person_pos_history: dict[str, list[dict]] = defaultdict(list)
    person_provs: dict[str, list[str]] = defaultdict(list)

    for e in edges:
        s, d, rel = e["src"], e["dst"], e["rel"]
        if rel == "GIU_CHUC_VU" and s in persons and d in orgs:
            o = orgs[d]
            role, pre = norm_role(e.get("role", ""), o["name"], d)
            if not role:
                role = "Thành viên"
            pos_id = "pos:" + slug(role) + "__" + d[4:]
            so = short_org(o["name"])
            hien_thi = role if so.lower() in role.lower() or role in SPECIAL.values() else f"{role} · {so}"
            kind = role_kind(role)
            positions[pos_id] = {
                "id": pos_id, "name": role, "org_id": d, "org_name": o["name"],
                "hien_thi": hien_thi, "kind": kind, "province": o.get("province", ""),
                "cu_the": o.get("cu_the", "True"),
            }
            by_pos[pos_id].append(s)
            is_cur = e.get("current", "") in ("True", True) and pre != "nguyên"
            s_dt, s_p = parse_tenure_bound(e.get("start", ""), is_end=False)
            e_dt, e_p = parse_tenure_bound(e.get("end", ""), is_end=True)
            if is_cur and e_dt is None:
                e_dt, e_p = today, 3
            if s_dt and e_dt and s_dt <= e_dt:
                by_pos_tenures[pos_id][s].append((s_dt, e_dt, s_p, e_p))
                by_org_tenures[d][s].append((s_dt, e_dt, s_p, e_p))
            by_org[d].append(s)
            if kind in ("Cấp trưởng", "Cấp phó") and pre != "nguyên":
                org_leader_records[d].append((s, s_dt, e_dt, is_cur, kind))
            if kind == "Cấp trưởng" and is_cur and pre != "nguyên":
                org_leaders[d].append(s)
            if o.get("province"):
                by_prov_work[o["province"]].append(s)
                if o["province"] not in person_provs[s]:
                    person_provs[s].append(o["province"])
            person_pos_history[s].append({
                "role": role, "hien_thi": hien_thi, "org_id": d, "org_name": o["name"],
                "kind": kind, "start": e.get("start", ""), "end": e.get("end", ""),
                "current": is_cur,
                "source": e.get("source", ""),
            })
        elif rel in ("NOI_SINH", "QUE_QUAN") and s in persons and d in provs:
            pname = provs[d]["name"]
            by_prov_born[pname].append(s)
            if pname not in person_provs[s]:
                person_provs[s].append(pname)

    # Bổ sung người đại diện chuẩn cho các cơ quan Trung ương lớn (chỉ giữ người đương nhiệm/hiện đại)
    for oid, hlist in CANON_ORG_HEADS.items():
        valid = [h for h in hlist if h in persons]
        org_leaders[oid] = valid + [x for x in org_leaders[oid] if x not in valid]

    def leads_org_at(pid: str, oid: str, ev_date_str: str) -> bool:
        """pid có giữ vị trí cấp trưởng/cấp phó tại oid ở ngày sự kiện (hoặc đương nhiệm nếu thiếu ngày)?"""
        t_ev, _ = parse_tenure_bound(ev_date_str, is_end=False)
        for r in org_leader_records.get(oid, []):
            if r[0] != pid:
                continue
            if t_ev is None:
                if r[3]:
                    return True
            elif (r[1] is None or r[1] <= t_ev) and t_ev <= (r[2] or today):
                return True
        return False

    def resolve_org_leaders(oid: str, ev_date_str: str = "", limit: int = 2) -> list[str]:
        """Time-Scoped Org→Person Projection: chỉ chiếu sự kiện ngày t_ev tới lãnh đạo đương nhiệm tại đúng thời điểm t_ev."""
        t_ev, _ = parse_tenure_bound(ev_date_str, is_end=False)
        recs = org_leader_records.get(oid, [])
        chosen: list[str] = []

        def _add_sorted(cands: list[tuple[str, date | None, date | None, bool, str]]) -> None:
            cands.sort(
                key=lambda x: (
                    1 if x[4] == "Cấp trưởng" else 0,
                    1 if x[3] else 0,
                    x[1] or date(1900, 1, 1),
                    deg[x[0]],
                ),
                reverse=True,
            )
            for pid, *_ in cands:
                if pid in persons and pid not in chosen:
                    chosen.append(pid)
                    if len(chosen) >= limit:
                        return

        if t_ev is not None:
            # 1) Khớp chính xác khoảng nhiệm kỳ [s_dt, e_dt] chứa ngày sự kiện t_ev (ưu tiên Cấp trưởng)
            exact_head = [
                r for r in recs
                if r[4] == "Cấp trưởng"
                and r[1] is not None
                and r[1] <= t_ev <= (r[2] or today)
            ]
            # Một cơ quan chỉ có một người đứng đầu tại một thời điểm: khi đã biết chính xác ai đương nhiệm
            # ở ngày sự kiện thì chỉ chiếu về đúng người đó (tránh chiếu thêm người tiền nhiệm/kế nhiệm).
            _add_sorted(exact_head)
            if chosen:
                return chosen[:1]

            # 2) Nếu thiếu mốc start/end, ưu tiên Cấp trưởng đang đương nhiệm (is_cur=True) và không kết thúc trước t_ev
            cur_head = [
                r for r in recs
                if r[4] == "Cấp trưởng" and r[3] and (r[2] is None or r[2] >= t_ev)
            ]
            _add_sorted(cur_head)
            if len(chosen) >= limit:
                return chosen

        # 3) Fallback sang CANON_ORG_HEADS (những đầu mối TW lớn) hoặc Cấp trưởng đương nhiệm
        for pid in org_leaders.get(oid, []):
            if pid in persons and pid not in chosen:
                # Chặn người đã kết thúc nhiệm kỳ tại cơ quan này trước ngày t_ev
                if t_ev is not None:
                    p_recs = [r for r in recs if r[0] == pid]
                    if p_recs and all((not r[3]) and r[2] is not None and r[2] < t_ev for r in p_recs):
                        continue
                chosen.append(pid)
                if len(chosen) >= limit:
                    return chosen

        # 4) Fallback cuối: chỉ lấy Cấp trưởng/Cấp phó có nhiệm kỳ gần đây (>= 2021 hoặc đương nhiệm), không lấy nhân vật đã nghỉ hưu lâu
        recent_recs = [
            r for r in recs
            if r[3] or (r[2] is not None and r[2].year >= 2021) or (r[1] is not None and r[1].year >= 2021)
        ]
        _add_sorted(recent_recs)
        return chosen[:limit]

    # ---- 3. Sinh 4 Nhóm Cạnh Chính (Person -> Person)
    # Lưu gộp theo khóa (src, rel, dst) để mỗi cặp thực thể - quan hệ là 1 cạnh có hướng có trọng số
    pair_edges: dict[tuple[str, str, str], dict] = {}

    def add_pp_edge(
        src: str,
        rel: str,
        dst: str,
        weight: int = 1,
        role: str = "",
        org_name: str = "",
        province: str = "",
        start: str = "",
        end: str = "",
        date: str = "",
        evidence: str = "",
        source: str = "",
        event_id: str = "",
        extra_events: list[dict] | None = None,
    ) -> None:
        if src == dst or src not in persons or dst not in persons:
            return
        orig_src, orig_dst = src, dst
        sym = is_symmetric(rel)
        if sym and src > dst:
            src, dst = dst, src
        key = (src, rel, dst)
        ev_info = ev_attr_map.get(event_id, {}) if event_id else {}

        def _make_ev_rec(
            ev_dt: str,
            ev_txt: str,
            ev_src: str,
            ev_eid: str = "",
            ev_org: str = "",
            ev_role: str = "",
            ev_info_map: dict | None = None,
        ) -> dict | None:
            info = ev_info_map or {}
            rec = {
                "event_id": ev_eid,
                "date": ev_dt or info.get("event_date", "") or info.get("date", "") or start,
                "org_name": ev_org,
                "role": ev_role or info.get("role", ""),
                "action_content": info.get("action_content", ""),
                "appoint_type": info.get("appoint_type", ""),
                "legal_doc": info.get("legal_doc", ""),
                "deadline": info.get("deadline", ""),
                "penalty_form": info.get("penalty_form", ""),
                "evidence": (ev_txt or info.get("evidence", ""))[:360],
                "source": ev_src or info.get("url", ""),
                "src_orig": orig_src,
                "dst_orig": orig_dst,
            }
            # Bỏ các trường rỗng cho gọn JSON
            rec = {k: v for k, v in rec.items() if v}
            if not any(rec.get(k) for k in ("evidence", "source", "date", "org_name", "role", "action_content", "event_id")):
                return None
            return rec

        def _append_ev(cur_edge: dict, rec: dict | None) -> None:
            if not rec:
                return
            sig = (
                rec.get("event_id", ""),
                (rec.get("evidence", "") or "")[:120],
                rec.get("source", ""),
                rec.get("date", ""),
                rec.get("org_name", ""),
                rec.get("role", ""),
            )
            seen = cur_edge.setdefault("_ev_seen", set())
            if sig not in seen:
                seen.add(sig)
                cur_edge.setdefault("_events", []).append(rec)

        cur = pair_edges.get(key)
        if cur is None:
            cur = {
                "src": src,
                "src_label": "Person",
                "rel": rel,
                "dst": dst,
                "dst_label": "Person",
                "edge_group": EDGE_GROUP_MAP.get(rel, "SU_KIEN"),
                "directed": "False" if sym else "True",
                "role": role or ev_info.get("role", ""),
                "org_name": org_name,
                "province": province,
                "start": start,
                "end": end,
                "current": "True" if not end else "False",
                "source": source or ev_info.get("url", ""),
                "confidence": 0.92,
                "weight": max(1, int(weight)),
                "evidence": (evidence or ev_info.get("evidence", ""))[:400],
                "date": date or ev_info.get("event_date", "") or ev_info.get("date", ""),
                "event_id": event_id,
                "event_date": ev_info.get("event_date", "") or date,
                "action_content": ev_info.get("action_content", ""),
                "appoint_type": ev_info.get("appoint_type", ""),
                "tenure": ev_info.get("tenure", ""),
                "legal_doc": ev_info.get("legal_doc", ""),
                "deadline": ev_info.get("deadline", ""),
                "urgency": ev_info.get("urgency", ""),
                "penalty_form": ev_info.get("penalty_form", ""),
                "violation_reason": ev_info.get("violation_reason", ""),
                "_events": [],
                "_ev_seen": set(),
            }
            pair_edges[key] = cur
        else:
            cur["weight"] += max(1, int(weight))
            for k, val in (
                ("role", role or ev_info.get("role", "")),
                ("org_name", org_name),
                ("province", province),
                ("evidence", evidence or ev_info.get("evidence", "")),
                ("source", source or ev_info.get("url", "")),
                ("date", date),
                ("event_id", event_id),
                ("action_content", ev_info.get("action_content", "")),
                ("appoint_type", ev_info.get("appoint_type", "")),
                ("tenure", ev_info.get("tenure", "")),
                ("legal_doc", ev_info.get("legal_doc", "")),
                ("deadline", ev_info.get("deadline", "")),
                ("urgency", ev_info.get("urgency", "")),
                ("penalty_form", ev_info.get("penalty_form", "")),
                ("violation_reason", ev_info.get("violation_reason", "")),
            ):
                if val and not cur.get(k):
                    cur[k] = val[:400] if k == "evidence" else val

        if extra_events:
            for item in extra_events:
                _append_ev(
                    cur,
                    _make_ev_rec(
                        item.get("date", ""),
                        item.get("evidence", ""),
                        item.get("url", "") or item.get("source", ""),
                        ev_eid=item.get("event_id", ""),
                        ev_org=item.get("org_name", org_name),
                        ev_role=item.get("role", role),
                    ),
                )
        else:
            _append_ev(
                cur,
                _make_ev_rec(
                    date,
                    evidence,
                    source,
                    ev_eid=event_id,
                    ev_org=org_name,
                    ev_role=role,
                    ev_info_map=ev_info,
                ),
            )

    # 3A) Các cạnh Person -> Person trực tiếp từ dữ liệu gốc
    pp_struct = defaultdict(list)
    for e in edges:
        s, d, rel = e["src"], e["dst"], e["rel"]
        if e["src_label"] == "Person" and e["dst_label"] == "Person" and s in persons and d in persons:
            if rel in ("KE_NHIEM", "LANH_DAO_TRUC_TIEP", "CAP_PHO"):
                pp_struct[(s, rel, d)].append(e)
            else:
                r_norm = "KIEM_TRA" if rel == "THANH_TRA" else rel
                if r_norm in EDGE_GROUP_MAP:
                    to_o = orgs.get(e.get("to_org", ""), {}).get("name", "")
                    raw_role = norm_text(e.get("role", ""))
                    if raw_role.lower().startswith(("evt:", "event:")):
                        raw_role = ""
                    add_pp_edge(
                        s, r_norm, d,
                        weight=int(float(e.get("weight") or 1)),
                        role=raw_role,
                        org_name=to_o,
                        start=e.get("start", ""),
                        date=e.get("event_date") or e.get("date") or "",
                        evidence=e.get("evidence", ""),
                        source=e.get("source", ""),
                        event_id=e.get("event_id", ""),
                    )

    # Khử mâu thuẫn hai chiều của KE_NHIEM và giao khoảng hiệu lực Bitemporal cho LANH_DAO_TRUC_TIEP / CAP_PHO
    def _intersect_leader_tenure(leader_id: str, role_hint: str, raw_start: str, raw_end: str) -> tuple[str, str, bool]:
        """Giao khoảng [raw_start, raw_end] của cạnh cấp trên/cấp phó với nhiệm kỳ lãnh đạo thực tế của leader_id.
        Trả về (eff_start, eff_end, valid). Loại bỏ lỗi gán mốc 2011 của cấp dưới cho nhiệm kỳ Tổng Bí thư 2024+."""
        h_list = [h for h in person_pos_history.get(leader_id, []) if h["kind"] == "Cấp trưởng"]
        if role_hint:
            rh = role_hint.lower().strip()
            matched_h = [
                h for h in h_list
                if h["role"].lower().startswith(rh) or rh.startswith(h["role"].lower())
                or h["hien_thi"].lower().startswith(rh)
            ]
            if matched_h:
                h_list = matched_h
        dated_h = []
        for h in h_list:
            hs, _ = parse_tenure_bound(h.get("start", ""), is_end=False)
            he, _ = parse_tenure_bound(h.get("end", ""), is_end=True)
            if h.get("current") and he is None:
                he = today
            if hs is not None:
                dated_h.append((hs, he or today, bool(h.get("current") and not h.get("end"))))
        if not dated_h:
            return raw_start, raw_end, True
        es, _ = parse_tenure_bound(raw_start, is_end=False)
        ee, _ = parse_tenure_bound(raw_end, is_end=True)
        raw_open = not bool(raw_end)
        best_pair: tuple[date, date, bool] | None = None
        best_span = -1
        for hs, he, h_open in dated_h:
            ov_s = max(es, hs) if es else hs
            ov_e = min(ee, he) if ee else he
            if ov_s <= ov_e:
                span = (ov_e - ov_s).days
                if span > best_span:
                    best_span = span
                    best_pair = (ov_s, ov_e, raw_open and h_open)
        if best_pair is None:
            return raw_start, raw_end, False
        ov_s, ov_e, still_open = best_pair
        return ov_s.isoformat(), ("" if still_open else ov_e.isoformat()), True

    for (s, rel, d), recs in pp_struct.items():
        if rel == "KE_NHIEM" and (d, rel, s) in pp_struct:
            s1 = min((r.get("start", "") for r in recs if r.get("start")), default="")
            s2 = min((r.get("start", "") for r in pp_struct[(d, rel, s)] if r.get("start")), default="")
            if s1 and s2 and s1 < s2:
                continue
        roles = []
        for r in recs:
            ro = norm_text(r.get("role") or "")
            if ro and ro not in roles:
                roles.append(ro)
        starts = sorted(r["start"] for r in recs if r.get("start"))
        ends = sorted(r["end"] for r in recs if r.get("end"))
        all_closed = bool(recs) and all(bool(r.get("end")) or str(r.get("current", "")) == "False" for r in recs)
        eff_start = starts[0] if starts else ""
        eff_end = ends[-1] if (all_closed and ends) else ""
        if rel in ("LANH_DAO_TRUC_TIEP", "CAP_PHO"):
            first_role = roles[0] if roles else ""
            if rel == "LANH_DAO_TRUC_TIEP":
                hint = first_role.split("->")[0].strip() if "->" in first_role else ""
                eff_start, eff_end, ok_iv = _intersect_leader_tenure(s, hint, eff_start, eff_end)
            else:
                hint = first_role.split("->")[-1].strip() if "->" in first_role else ""
                eff_start, eff_end, ok_iv = _intersect_leader_tenure(d, hint, eff_start, eff_end)
            if not ok_iv:
                continue
        rec_events = []
        for r in recs:
            ro = norm_text(r.get("role") or "")
            to_o = orgs.get(r.get("to_org", ""), {}).get("name", "") or r.get("org_name", "")
            dt_r = r.get("event_date") or r.get("date") or r.get("start") or ""
            if eff_start and (not dt_r or dt_r < eff_start):
                dt_r = eff_start
            rec_events.append({
                "event_id": r.get("event_id", ""),
                "date": dt_r,
                "role": ro,
                "org_name": to_o,
                "evidence": r.get("evidence", ""),
                "source": r.get("source", ""),
            })
        add_pp_edge(
            s, rel, d,
            weight=len(recs),
            role="; ".join(roles[:2]),
            start=eff_start,
            end=eff_end,
            source=recs[0].get("source", ""),
            extra_events=rec_events,
        )

    # 3B) Chuyển hóa nút ChucVu -> Cạnh CUNG_CHUC_VU (Nhóm CHUC_VU)
    # Chỉ nối CUNG_CHUC_VU khi 2 người:
    #   (1) Giữ cùng chức vụ tại CÙNG ĐƠN VỊ CỤ THỂ (cu_the == "True"),
    #   (2) Chức vụ cho phép đồng thời nhiều người nắm giữ (Phó, Thứ trưởng, Ủy viên...),
    #   (3) Có thời gian đương nhiệm giao nhau thực sự (>= 30 ngày), và
    #   (4) KHÔNG trùng với cặp đã có quan hệ kế nhiệm nối tiếp (KE_NHIEM).
    ke_nhiem_pairs = {frozenset((s, d)) for (s, rel, d) in pair_edges if rel == "KE_NHIEM"}
    for pos_id, pmap in by_pos_tenures.items():
        pinfo = positions[pos_id]
        if pinfo.get("cu_the") != "True" or not is_multi_seat_role(pinfo["name"]):
            continue
        L = sorted(pmap.keys())
        if 2 <= len(L) <= 12:
            for i in range(len(L)):
                for j in range(i + 1, len(L)):
                    u, v = L[i], L[j]
                    if frozenset((u, v)) in ke_nhiem_pairs:
                        continue
                    ov = find_tenure_overlap(pmap[u], pmap[v], min_days=30)
                    if ov is None:
                        continue
                    ov_start, ov_end = ov
                    add_pp_edge(
                        u, "CUNG_CHUC_VU", v,
                        weight=1,
                        role=pinfo["hien_thi"],
                        org_name=pinfo["org_name"],
                        province=pinfo["province"],
                        start=ov_start.isoformat(),
                        end=ov_end.isoformat(),
                        source="projection:chuc_vu_cung_thoi_gian",
                    )

    # 3C) Chuyển hóa nút Organization -> Cạnh CUNG_CO_QUAN (giới hạn chặt để giữ vai trò phụ trợ cho báo chí)
    for oid, omap in by_org_tenures.items():
        oinfo = orgs[oid]
        if oinfo.get("cu_the") != "True":
            continue
        L = sorted(omap.keys())
        if 2 <= len(L) <= 10:
            for i in range(len(L)):
                for j in range(i + 1, len(L)):
                    u, v = L[i], L[j]
                    if (
                        (u, "CUNG_CHUC_VU", v) in pair_edges
                        or (v, "CUNG_CHUC_VU", u) in pair_edges
                        or frozenset((u, v)) in ke_nhiem_pairs
                    ):
                        continue
                    ov = find_tenure_overlap(omap[u], omap[v], min_days=30)
                    if ov is None:
                        continue
                    ov_start, ov_end = ov
                    add_pp_edge(
                        u, "CUNG_CO_QUAN", v,
                        weight=1,
                        org_name=oinfo["name"],
                        province=oinfo.get("province", ""),
                        start=ov_start.isoformat(),
                        end=ov_end.isoformat(),
                        source="projection:co_quan_cung_thoi_gian",
                    )

    # 3D) Bỏ các clique thụ động DONG_HUONG / CUNG_DIA_PHUONG từ Wikipedia — ưu tiên tuyệt đối tương tác thực tế từ báo chí!
    # 3E) Chuyển hóa các sự kiện báo chí liên quan Cơ quan -> Cạnh Sự kiện trực tiếp giữa các Person (Nhóm SU_KIEN & PHOI_HOP)
    for e in edges:
        rel = "KIEM_TRA" if e["rel"] == "THANH_TRA" else e["rel"]
        s, d = e["src"], e["dst"]
        w = int(float(e.get("weight") or 1))
        dt = e.get("event_date") or e.get("date") or ""
        ev_txt = e.get("evidence", "")
        src_url = e.get("source", "")
        ev_id = e.get("event_id", "")
        role_txt = norm_text(e.get("role", ""))
        if role_txt.lower().startswith(("evt:", "event:")):
            role_txt = ""

        if e["src_label"] == "Person" and e["dst_label"] == "Organization" and s in persons and d in orgs:
            if rel == "CHI_DAO" and e.get("method", "") == "rule:đề nghị" and d in UPWARD_ORGS \
                    and not leads_org_at(s, d, dt):
                # "Đại biểu X đề nghị Chính phủ…" là kiến nghị lên cấp trên, không phải chỉ đạo.
                rel = "BAO_CAO_DE_XUAT"
            if rel in ("CHI_DAO", "CHU_TRI", "LAM_VIEC_VOI", "KIEM_TRA", "PHOI_HOP", "BAO_CAO_DE_XUAT"):
                oinfo = orgs[d]
                leaders = resolve_org_leaders(d, dt, limit=2)
                for ld in leaders:
                    if ld != s:
                        add_pp_edge(
                            s, rel, ld, weight=w, role=role_txt, org_name=oinfo["name"],
                            province=oinfo.get("province", ""), date=dt, evidence=ev_txt,
                            source=src_url, event_id=ev_id,
                        )
        elif e["src_label"] == "Organization" and e["dst_label"] == "Person" and s in orgs and d in persons:
            if rel in ("BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT", "CHI_DAO", "KIEM_TRA", "BAO_CAO_DE_XUAT"):
                oinfo = orgs[s]
                to_o = orgs.get(e.get("to_org", ""), {}).get("name", "") or oinfo["name"]
                leaders = resolve_org_leaders(s, dt, limit=2)
                for ld in leaders:
                    if ld != d:
                        add_pp_edge(
                            ld, rel, d, weight=w, role=role_txt, org_name=to_o,
                            province=oinfo.get("province", ""), date=dt, evidence=ev_txt,
                            source=src_url, event_id=ev_id,
                        )
        elif e["src_label"] == "Organization" and e["dst_label"] == "Organization" and s in orgs and d in orgs:
            if rel in ("PHOI_HOP", "KIEM_TRA", "BAO_CAO_DE_XUAT"):
                o1, o2 = orgs[s], orgs[d]
                l1 = resolve_org_leaders(s, dt, limit=2)
                l2 = resolve_org_leaders(d, dt, limit=2)
                sep = " ↔ " if rel == "PHOI_HOP" else " → "
                for a in l1:
                    for b in l2:
                        if a != b:
                            add_pp_edge(
                                a, rel, b, weight=w,
                                org_name=f"{o1['name']}{sep}{o2['name']}",
                                province=o1.get("province") or o2.get("province") or "",
                                date=dt, evidence=ev_txt, source=src_url, event_id=ev_id,
                            )

    # 3F) Khử nhiễu thứ bậc & cạnh nghịch đảo trên toàn bộ 11 quan hệ bất đối xứng
    def _person_rank_tier(pid: str) -> int:
        best = 0
        for h in person_pos_history.get(pid, []):
            rl = h["role"].lower()
            ht = h["hien_thi"].lower()
            on = h["org_name"].lower()
            if rl in ("tổng bí thư", "chủ tịch nước", "thủ tướng", "thủ tướng chính phủ", "chủ tịch quốc hội") or ht in (
                "tổng bí thư", "chủ tịch nước", "thủ tướng", "chủ tịch quốc hội"
            ):
                return 5
            if any(ht.startswith(x) or rl.startswith(x) for x in (
                "thường trực ban bí thư", "ủy viên bộ chính trị", "bí thư trung ương đảng",
                "phó chủ tịch nước", "phó thủ tướng", "phó chủ tịch quốc hội",
            )) or (rl == "chủ tịch" and "mặt trận tổ quốc" in on and "tỉnh" not in on and "thành phố" not in on):
                best = max(best, 4)
            elif any(rl.startswith(x) for x in (
                "bộ trưởng", "trưởng ban", "chủ nhiệm", "chánh văn phòng trung ương",
                "chánh án", "viện trưởng", "tổng kiểm toán", "tổng thanh tra", "thống đốc",
            )) or (rl == "bí thư" and any(k in on for k in ("tỉnh ủy", "thành ủy", "đảng ủy chính phủ", "đảng ủy quốc hội", "đảng ủy công an", "quân ủy"))):
                best = max(best, 3)
            elif any(rl.startswith(x) for x in (
                "thứ trưởng", "phó trưởng ban", "phó chủ nhiệm", "phó bí thư", "tổng cục trưởng", "tư lệnh", "chính ủy",
            )) or (rl == "chủ tịch" and any(k in on for k in ("ủy ban nhân dân", "hội đồng nhân dân"))):
                best = max(best, 2)
            elif any(rl.startswith(x) for x in ("phó chủ tịch", "giám đốc", "cục trưởng", "vụ trưởng")):
                best = max(best, 1)
        return best

    rank_tiers = {pid: _person_rank_tier(pid) for pid in persons}
    pruned_reverse = Counter()

    def _edge_w(key: tuple[str, str, str]) -> int:
        ev = pair_edges[key].get("_events") or []
        return len(ev) if ev else max(1, int(pair_edges[key].get("weight") or 1))

    # 3F.1: Chặn lỗi trích xuất bị động ngược chiều khi cấp dưới (tier <= 2) "bổ nhiệm/miễn nhiệm/điều động/kỷ luật" Tứ trụ (tier 5)
    for k_ed in list(pair_edges.keys()):
        u_ed, r_ed, v_ed = k_ed
        if r_ed in ("BO_NHIEM", "MIEN_NHIEM", "DIEU_DONG", "KY_LUAT") and rank_tiers.get(u_ed, 0) <= 2 and rank_tiers.get(v_ed, 0) == 5:
            del pair_edges[k_ed]
            pruned_reverse[f"{r_ed}_rank_inversion"] += 1

    # 3F.2: Phân giải triệt để mọi cặp 2 chiều A->B & B->A trên các quan hệ bất đối xứng
    downward_rels = ("LANH_DAO_TRUC_TIEP", "BO_NHIEM", "MIEN_NHIEM", "DIEU_DONG", "KY_LUAT", "CHI_DAO", "CHU_TRI", "KIEM_TRA")
    upward_rels = ("CAP_PHO", "BAO_CAO_DE_XUAT")

    for rel in downward_rels + upward_rels + ("KE_NHIEM",):
        rel_keys = [k for k in list(pair_edges.keys()) if k[1] == rel]
        visited_pairs: set[tuple[str, str]] = set()
        for u, _, v in rel_keys:
            if (u, rel, v) not in pair_edges or (v, rel, u) not in pair_edges:
                continue
            canon = (u, v) if u < v else (v, u)
            if canon in visited_pairs:
                continue
            visited_pairs.add(canon)
            w_uv = _edge_w((u, rel, v))
            w_vu = _edge_w((v, rel, u))
            tu, tv = rank_tiers.get(u, 0), rank_tiers.get(v, 0)

            if rel == "KE_NHIEM":
                s_uv = {x.strip().lower() for x in (pair_edges[(u, rel, v)].get("role") or "").split(";") if x.strip()}
                s_vu = {x.strip().lower() for x in (pair_edges[(v, rel, u)].get("role") or "").split(";") if x.strip()}
                # Chỉ giữ 2 chiều nếu thực sự hoán đổi ở 2 chức vụ khác hẳn nhau (không giao nhau bất kỳ chức danh nào)
                if s_uv and s_vu and not (s_uv & s_vu) and not any(a in b or b in a for a in s_uv for b in s_vu):
                    continue
                st_uv = pair_edges[(u, rel, v)].get("start") or ""
                st_vu = pair_edges[(v, rel, u)].get("start") or ""
                score_uv = (st_uv, w_uv, deg[u], u < v)
                score_vu = (st_vu, w_vu, deg[v], v < u)
            elif rel in downward_rels:
                u_leads_v = 1 if (u, "LANH_DAO_TRUC_TIEP", v) in pair_edges else 0
                v_leads_u = 1 if (v, "LANH_DAO_TRUC_TIEP", u) in pair_edges else 0
                score_uv = (w_uv, u_leads_v, tu - tv, deg[u] - deg[v], u < v)
                score_vu = (w_vu, v_leads_u, tv - tu, deg[v] - deg[u], v < u)
            else:
                # Upward (CAP_PHO, BAO_CAO_DE_XUAT): chiều chuẩn là cấp dưới -> cấp trên
                v_leads_u = 1 if ((v, "LANH_DAO_TRUC_TIEP", u) in pair_edges or (v, "CHI_DAO", u) in pair_edges) else 0
                u_leads_v = 1 if ((u, "LANH_DAO_TRUC_TIEP", v) in pair_edges or (u, "CHI_DAO", v) in pair_edges) else 0
                score_uv = (w_uv, v_leads_u, tv - tu, deg[v] - deg[u], u < v)
                score_vu = (w_vu, u_leads_v, tu - tv, deg[u] - deg[v], v < u)

            drop_key = (v, rel, u) if score_uv >= score_vu else (u, rel, v)
            if drop_key in pair_edges:
                del pair_edges[drop_key]
                pruned_reverse[rel] += 1

    if pruned_reverse:
        print("Khử nhiễu cạnh nghịch đảo (asymmetric reciprocity pruning):", dict(pruned_reverse))

    # 3G) Nối thêm cạnh đồng xuất hiện thực tế trong cùng bài báo (THAM_DU_CUNG) từ person_mentions_news.csv
    U_cur = nx.Graph()
    U_cur.add_nodes_from(persons)
    for (s, _, d) in pair_edges:
        U_cur.add_edge(s, d)

    doc_mentions: dict[str, dict[str, dict]] = defaultdict(dict)
    for m in raw_mentions:
        pid = person_remap.get(m.get("person_id", ""), m.get("person_id", ""))
        doc_id = (m.get("doc_id") or m.get("url") or "").strip()
        if pid in persons and doc_id and pid not in doc_mentions[doc_id]:
            doc_mentions[doc_id][pid] = m

    added_comention = 0
    for doc_id, pmap in doc_mentions.items():
        uniq = list(pmap.keys())
        if len(uniq) < 2:
            continue
        if len(uniq) <= 8:
            for i in range(len(uniq)):
                for j in range(i + 1, len(uniq)):
                    u, v = uniq[i], uniq[j]
                    if not U_cur.has_edge(u, v) and (U_cur.degree(u) < 6 or U_cur.degree(v) < 6):
                        mu = pmap[u]
                        mv = pmap[v]
                        ev_txt = (mu.get("evidence") or mv.get("evidence") or "").strip()
                        dt_txt = (mu.get("date") or mv.get("date") or "").strip()
                        url_txt = (mu.get("url") or mv.get("url") or "").strip()
                        add_pp_edge(
                            u, "THAM_DU_CUNG", v,
                            weight=1, date=dt_txt, evidence=ev_txt, source=url_txt,
                            event_id=f"comention:{doc_id}",
                        )
                        U_cur.add_edge(u, v)
                        added_comention += 1
        else:
            hubs = sorted(uniq, key=lambda x: U_cur.degree(x), reverse=True)[:2]
            for u in uniq:
                if U_cur.degree(u) < 4:
                    mu = pmap[u]
                    for h in hubs:
                        if u != h and not U_cur.has_edge(u, h):
                            mh = pmap[h]
                            ev_txt = (mu.get("evidence") or mh.get("evidence") or "").strip()
                            dt_txt = (mu.get("date") or mh.get("date") or "").strip()
                            url_txt = (mu.get("url") or mh.get("url") or "").strip()
                            add_pp_edge(
                                u, "THAM_DU_CUNG", h,
                                weight=1, date=dt_txt, evidence=ev_txt, source=url_txt,
                                event_id=f"comention:{doc_id}",
                            )
                            U_cur.add_edge(u, h)
                            added_comention += 1

    # 3H) Nối cầu nối Địa phương (CUNG_DIA_PHUONG) và Cơ quan (chỉ khi có thời gian giao nhau hợp lệ) cho nút ngoài GCC
    cur_gcc = max(nx.connected_components(U_cur), key=len) if U_cur.number_of_nodes() else set()
    gcc_by_org: dict[str, list[str]] = defaultdict(list)
    gcc_by_prov: dict[str, list[str]] = defaultdict(list)
    for pid in cur_gcc:
        for h in person_pos_history.get(pid, [])[:2]:
            if h.get("org_name"):
                gcc_by_org[h["org_name"]].append(pid)
        prov_p = (person_provs[pid][0] if person_provs.get(pid) else (persons[pid].get("birth_place") or persons[pid].get("hometown") or "")).strip()
        if prov_p:
            gcc_by_prov[prov_p].append(pid)

    added_org_bridge = 0
    added_prov_bridge = 0
    for pid, p in persons.items():
        if pid in cur_gcc:
            continue
        bridged = False
        for h in person_pos_history.get(pid, [])[:2]:
            oname = h.get("org_name", "")
            if oname and gcc_by_org.get(oname):
                anchor = max(gcc_by_org[oname], key=lambda x: U_cur.degree(x))
                if anchor != pid and not U_cur.has_edge(pid, anchor):
                    add_pp_edge(
                        pid, "PHOI_HOP", anchor,
                        weight=1, org_name=oname, source="projection:co_quan_bridge",
                    )
                    U_cur.add_edge(pid, anchor)
                    added_org_bridge += 1
                    bridged = True
                    break
        if not bridged:
            prov_p = (person_provs[pid][0] if person_provs.get(pid) else (p.get("birth_place") or p.get("hometown") or "")).strip()
            if prov_p and gcc_by_prov.get(prov_p):
                anchor = max(gcc_by_prov[prov_p], key=lambda x: U_cur.degree(x))
                if anchor != pid and not U_cur.has_edge(pid, anchor):
                    add_pp_edge(
                        pid, "CUNG_DIA_PHUONG", anchor,
                        weight=1, province=prov_p, source="projection:dia_phuong_bridge",
                    )
                    U_cur.add_edge(pid, anchor)
                    added_prov_bridge += 1

    print(
        f"Nối bổ sung cạnh để xóa cô lập: +{added_comention} THAM_DU_CUNG (bài báo), "
        f"+{added_org_bridge} PHOI_HOP (cùng cơ quan), +{added_prov_bridge} CUNG_DIA_PHUONG"
    )

    # ---- 4. Khi đồ thị đã có cạnh, lọc bỏ toàn bộ nút cô lập & đảo rời nhỏ -> chỉ giữ GCC (100% liên thông, 0 nút cô lập)
    U = nx.Graph()
    U.add_nodes_from(persons)
    for (s, _, d) in pair_edges:
        U.add_edge(s, d)
    comps = sorted(nx.connected_components(U), key=len, reverse=True)
    gcc_ids = set(comps[0]) if comps else set()
    if pair_edges:
        dropped_isolated = len(persons) - len(gcc_ids)
        if dropped_isolated > 0:
            print(f"Loại bỏ {dropped_isolated} nút cô lập/đảo rời nhỏ -> giữ lại {len(gcc_ids)} nút liên thông 100% (0 nút cô lập).")
        persons = {pid: p for pid, p in persons.items() if pid in gcc_ids}
        U = U.subgraph(gcc_ids).copy()
        keep_ids = gcc_ids
    else:
        keep_ids = set(persons.keys())

    out_edges = []
    for e in pair_edges.values():
        if e["src"] not in keep_ids or e["dst"] not in keep_ids:
            continue
        ev_list = sorted(e.get("_events") or [], key=lambda x: (x.get("date") or "", x.get("evidence") or ""), reverse=True)[:40]
        # Đảm bảo số đếm hiển thị trên cạnh (event_count / weight) khớp 100% với số sự kiện duy nhất trong events_json
        uniq_cnt = len(ev_list) if ev_list else 1
        e["event_count"] = uniq_cnt
        e["weight"] = uniq_cnt
        e["events_json"] = json.dumps(ev_list, ensure_ascii=False) if ev_list else ""
        out_edges.append(e)
    mention_counts = Counter(person_remap.get(r["person_id"], r["person_id"]) for r in raw_mentions)
    linked = {pid for pid, p in persons.items() if p.get("wiki_title") or U.degree(pid) or person_pos_history.get(pid)}
    corroborated = corroborated_people(raw_mentions, person_remap, persons.keys() - linked)
    supported_count = len(linked) + len(corroborated)
    if supported_count < min_people:
        raise ValueError(f"Có {supported_count:,} hồ sơ Person có căn cứ định danh, cần ít nhất {min_people:,}. "
                         "Hãy bổ sung bài báo theo mục tiêu trước khi xuất bản đồ thị.")

    persons_out = []
    for pid in sorted(persons):
        p = dict(persons[pid])
        if p.get("wiki_title") and p.get("hometown"):
            p["birth_place"] = p["hometown"]
            p["hometown"] = ""
        p["news_article_count"] = mention_counts.get(pid, 0)
        if pid in linked:
            p["verification_status"] = "linked"
        else:
            p["verification_status"] = "corroborated" if pid in corroborated else "needs_review"

        hist = person_pos_history.get(pid, [])
        # Ưu tiên chức vụ đương nhiệm, chức vụ điều hành và nhiệm kỳ mới nhất trước
        def _top_rank(h: dict) -> int:
            return next((i for i, t in enumerate(TOP_ROLES) if h["hien_thi"].startswith(t)), len(TOP_ROLES))

        def _neg_date(v: str) -> int:
            dt = parse_tenure_bound(v or "", is_end=False)[0]
            return -dt.toordinal() if dt else 0

        hist.sort(
            key=lambda x: (
                not x["current"],
                _top_rank(x) if x["current"] else 0,
                x["kind"] == "Thành viên",
                _neg_date(x.get("start") or x.get("end")),
            )
        )
        seen_ht = []
        seen_orgs = []
        hist_full = []
        has_current = any(h["current"] for h in hist)
        for h in hist:
            if h["hien_thi"] not in seen_ht and (h["current"] or not has_current):
                seen_ht.append(h["hien_thi"] if h["current"] else "Nguyên " + h["hien_thi"])
            if h["org_name"] and h["org_name"] not in seen_orgs:
                seen_orgs.append(h["org_name"])
            if h["start"] or h["end"]:
                period = f" ({h['start']}–{h['end'] or ('nay' if h['current'] else '?')})"
            else:
                period = ""
            item = f"{h['role']} · {h['org_name']}{period}"
            if item not in hist_full:
                hist_full.append(item)

        p["chuc_vu"] = "; ".join(seen_ht[:2])
        p["co_quan"] = seen_orgs[0] if seen_orgs else ""
        p["tinh_thanh"] = (
            person_provs[pid][0]
            if person_provs.get(pid)
            else (p.get("birth_place") or p.get("hometown") or "")
        )
        p["danh_sach_chuc_vu"] = " | ".join(hist_full[:8])
        p["status"] = "đương nhiệm" if has_current else (p.get("status") or "chưa rõ")
        p["hien_thi"] = p["name"] + (f" · {p['chuc_vu']}" if p["chuc_vu"] else "")
        persons_out.append(p)

    person_fields = [
        "id", "name", "hien_thi", "chuc_vu", "co_quan", "tinh_thanh", "danh_sach_chuc_vu",
        "wiki_title", "wikidata", "birth_year", "hometown", "birth_place", "status", "source",
        "news_article_count", "verification_status",
    ]
    edge_fields = [
        "src", "src_label", "rel", "dst", "dst_label", "edge_group", "directed",
        "role", "org_name", "province", "start", "end", "current",
        "source", "confidence", "weight", "event_count", "evidence", "date",
        "event_id", "event_date", "action_content", "appoint_type",
        "tenure", "legal_doc", "deadline", "urgency", "penalty_form", "violation_reason",
        "events_json",
    ]

    write("nodes_person.csv", persons_out, person_fields)
    # Ghi file rỗng (chỉ header) cho 3 bảng nút phụ cũ để đảm bảo chỉ có 1 loại nút Person
    write("nodes_org.csv", [], ["id", "name", "type", "level", "province", "cu_the"])
    write("nodes_position.csv", [], ["id", "name", "org_id", "org_name", "hien_thi", "kind", "level"])
    write("nodes_province.csv", [], ["id", "name", "status", "valid_from"])
    write("edges.csv", out_edges, edge_fields)

    c_rel = Counter(e["rel"] for e in out_edges)
    c_grp = Counter(e["edge_group"] for e in out_edges)
    n_dir = sum(1 for e in out_edges if e.get("directed") == "True")
    n_sym = len(out_edges) - n_dir
    print(f"Đồ thị 1 loại nút Person: {len(persons_out)} nút ({len(gcc_ids)} trong GCC, "
          f"{nx.number_of_isolates(U)} chưa có cạnh), {len(out_edges)} cạnh "
          f"({n_dir} có hướng, {n_sym} đối xứng/vô hướng; {U.number_of_edges()} cạnh vô hướng đơn), {len(c_rel)} loại quan hệ")
    print(f"Hồ sơ có căn cứ định danh: {supported_count:,}, cần rà soát: {len(persons_out) - supported_count:,}")
    print("Phân bố 4 nhóm cạnh chính:")
    for g, cnt in c_grp.most_common():
        print(f"  [{g:12s}] {cnt:6d} cạnh")
    print("Chi tiết theo loại quan hệ:")
    for k, v in c_rel.most_common():
        print(f"  {k:20s} ({EDGE_GROUP_MAP.get(k, ''):10s}): {v}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-wiki-only", action="store_true", help="Include Wikipedia-only people not mentioned in news")
    parser.add_argument("--min-people", type=int, default=MIN_PERSON_COUNT, help="Số hồ sơ cá nhân có căn cứ định danh tối thiểu")
    args = parser.parse_args()
    main(news_first=not args.include_wiki_only, min_people=args.min_people)
