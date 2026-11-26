"""Dựng đồ thị mạng xã hội đồng nhất 1 loại nút duy nhất (:Person) và 4 nhóm cạnh chính (Person -> Person).

Mô hình đồ thị tối ưu cho Phân tích Mạng xã hội (SNA) & GraphRAG Multi-hop:
  - Duy nhất 1 loại nút: Person (~2.500 chính trị gia / lãnh đạo thuộc Thành phần liên thông lớn nhất GCC,
    loại bỏ hoàn toàn 100% nút cô lập bậc 0 và các đảo rời nhỏ lẻ).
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

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from ner_link import ALL_TITLES, HISTORICAL_OR_FOREIGN  # noqa: E402
from textnorm import norm_text, slug  # noqa: E402

PROC = ROOT / "data" / "processed"
OUT = PROC / "graph"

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
}

CANON_ORG_HEADS = {
    "org:chinh_phu": ["per:pham_minh_chinh"],
    "org:bo_chinh_tri": ["per:to_lam", "per:le_minh_hung"],
    "org:ban_bi_thu": ["per:to_lam", "per:tran_cam_tu", "per:le_minh_hung"],
    "org:ban_chap_hanh_trung_uong_dang": ["per:to_lam"],
    "org:quoc_hoi": ["per:tran_thanh_man"],
    "org:uy_ban_thuong_vu_quoc_hoi": ["per:tran_thanh_man"],
    "org:uy_ban_kiem_tra_trung_uong": ["per:tran_cam_tu"],
    "org:ban_to_chuc_trung_uong": ["per:le_minh_hung"],
    "org:bo_cong_an": ["per:luong_tam_quang", "per:to_lam"],
    "org:bo_quoc_phong": ["per:phan_van_giang"],
    "org:bo_tai_chinh": ["per:ho_duc_phoc", "per:nguyen_van_thang"],
    "org:bo_xay_dung": ["per:nguyen_thanh_nghi", "per:tran_hong_minh"],
    "org:bo_noi_vu": ["per:pham_thi_thanh_tra"],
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
    n = re.sub(r"\s*\((?:việt nam|nước|tỉnh|thành phố)\)", "", n)
    n = re.sub(r"\s+nước cộng hòa xã hội chủ nghĩa việt nam$", "", n)
    n = re.sub(r"\s+(?:đảng cộng sản việt nam|việt nam)$", "", n)
    n = re.sub(r"^(ban bí thư|bộ chính trị)\s+(?:ban chấp hành\s+)?trung ương(?:\s+đảng)?$", r"\1", n)
    n = re.sub(r"\s*-\s*", " ", n)
    n = re.sub(r"(?<!\w)tp\.?\s*(?=\w)", "thành phố ", n)
    n = re.sub(r"thành phố (?:hcm|thành phố hồ chí minh)\b", "thành phố hồ chí minh", n)
    return re.sub(r"\s+", " ", n).strip()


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
            r = r[:i].strip(" ,")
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
    return SPECIAL.get((org_id, r), r), pre


def role_kind(r: str) -> str:
    if r.startswith(("Ủy viên", "Đại biểu", "Thành viên")):
        return "Thành viên"
    if r.startswith("Phó") or r.startswith("Cấp phó") or " phó" in r.lower():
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


def is_multi_seat_role(role: str) -> bool:
    """Chỉ các chức vụ tập thể/nhiều ghế mới có thể có 2 người cùng đương nhiệm đồng thời trong 1 đơn vị."""
    return role.startswith(MULTI_SEAT_ROLE_PREFIXES) or " phó" in role.lower()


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


def main(news_first: bool = False):
    OUT.mkdir(parents=True, exist_ok=True)
    persons = {r["id"]: r for f in ("nodes_person.csv", "nodes_person_news.csv") for r in read(f)}
    orgs = {r["id"]: r for f in ("nodes_org.csv", "nodes_org_news.csv") for r in read(f)}
    provs = {r["id"]: r for f in ("nodes_province.csv", "nodes_province_news.csv") for r in read(f)}
    edges = read("edges_wiki.csv") + read("edges_news.csv") + read("edges_family.csv")
    ev_attr_map = load_event_attributes()

    for edge in edges:
        if edge["rel"] == "QUE_QUAN" and edge.get("source") == "wikipedia:nơi sinh":
            edge["rel"] = "NOI_SINH"
    bad_pids = {
        pid for pid, p in persons.items()
        if p.get("name") in HISTORICAL_OR_FOREIGN or pid == "per:news:ho_chi_minh"
    }
    persons = {pid: p for pid, p in persons.items() if pid not in bad_pids}
    edges = [e for e in edges if e["src"] not in bad_pids and e["dst"] not in bad_pids]

    if news_first:
        mentioned = {r["person_id"] for r in read("person_mentions_news.csv") if r["person_id"] not in bad_pids}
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

    # ---- 2. Gom thông tin Chức vụ, Cơ quan, Địa phương của từng Person
    today = date.today()
    positions = {}
    by_pos: dict[str, list[str]] = defaultdict(list)
    by_pos_tenures: dict[str, dict[str, list[tuple[date, date, int, int]]]] = defaultdict(lambda: defaultdict(list))
    by_org: dict[str, list[str]] = defaultdict(list)
    by_org_tenures: dict[str, dict[str, list[tuple[date, date, int, int]]]] = defaultdict(lambda: defaultdict(list))
    org_leaders: dict[str, list[str]] = defaultdict(list)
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
            if kind == "Cấp trưởng" and pre != "nguyên":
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

    # Bổ sung người đại diện chuẩn cho các cơ quan Trung ương lớn
    for oid, hlist in CANON_ORG_HEADS.items():
        valid = [h for h in hlist if h in persons]
        org_leaders[oid] = valid + [x for x in org_leaders[oid] if x not in valid]
    for oid, plist in by_org.items():
        if not org_leaders[oid]:
            org_leaders[oid] = sorted(set(plist), key=lambda x: deg[x], reverse=True)[:2]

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
    ) -> None:
        if src == dst or src not in persons or dst not in persons:
            return
        key = (src, rel, dst)
        ev_info = ev_attr_map.get(event_id, {}) if event_id else {}
        cur = pair_edges.get(key)
        if cur is None:
            pair_edges[key] = {
                "src": src,
                "src_label": "Person",
                "rel": rel,
                "dst": dst,
                "dst_label": "Person",
                "edge_group": EDGE_GROUP_MAP.get(rel, "SU_KIEN"),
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
            }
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
                    add_pp_edge(
                        s, r_norm, d,
                        weight=int(float(e.get("weight") or 1)),
                        role=norm_text(e.get("role", "")),
                        org_name=to_o,
                        start=e.get("start", ""),
                        date=e.get("event_date") or e.get("date") or "",
                        evidence=e.get("evidence", ""),
                        source=e.get("source", ""),
                        event_id=e.get("event_id", ""),
                    )

    # Khử mâu thuẫn hai chiều của KE_NHIEM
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
        add_pp_edge(
            s, rel, d,
            weight=len(recs),
            role="; ".join(roles[:2]),
            start=starts[0] if starts else "",
            source=recs[0].get("source", ""),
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
        if 2 <= len(L) <= 60:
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

    # 3C) Chuyển hóa nút Organization -> Cạnh CUNG_CO_QUAN & PHOI_HOP (Nhóm CO_QUAN)
    # Chỉ nối CUNG_CO_QUAN theo chuẩn đồng nghiệp thực sự:
    #   (1) Cùng một cơ quan/đơn vị cụ thể (cu_the == "True"),
    #   (2) Có thời gian công tác giao nhau thực sự (>= 30 ngày), và
    #   (3) Không trùng với cặp đã có CUNG_CHUC_VU hoặc KE_NHIEM.
    for oid, omap in by_org_tenures.items():
        oinfo = orgs[oid]
        if oinfo.get("cu_the") != "True":
            continue
        L = sorted(omap.keys())
        if 2 <= len(L) <= 60:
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

    # 3D) Chuyển hóa nút Province -> Cạnh CUNG_DIA_PHUONG & DONG_HUONG (Nhóm DIA_PHUONG)
    for prov_name, pid_list in by_prov_work.items():
        L = sorted(set(pid_list))
        if 2 <= len(L) <= 22:
            for i in range(len(L)):
                for j in range(i + 1, len(L)):
                    u, v = L[i], L[j]
                    if (
                        (u, "CUNG_CO_QUAN", v) not in pair_edges
                        and (v, "CUNG_CO_QUAN", u) not in pair_edges
                        and (u, "CUNG_CHUC_VU", v) not in pair_edges
                        and (v, "CUNG_CHUC_VU", u) not in pair_edges
                        and frozenset((u, v)) not in ke_nhiem_pairs
                    ):
                        add_pp_edge(
                            u, "CUNG_DIA_PHUONG", v,
                            weight=1,
                            province=prov_name,
                            source="projection:dia_phuong",
                        )

    for prov_name, pid_list in by_prov_born.items():
        L = sorted(set(pid_list))
        if 2 <= len(L) <= 18:
            for i in range(len(L)):
                for j in range(i + 1, len(L)):
                    add_pp_edge(
                        L[i], "DONG_HUONG", L[j],
                        weight=1,
                        province=prov_name,
                        source="projection:que_quan",
                    )

    # 3E) Chuyển hóa các sự kiện liên quan Cơ quan -> Cạnh Sự kiện trực tiếp giữa các Person (Nhóm SU_KIEN & PHOI_HOP)
    for e in edges:
        rel = "KIEM_TRA" if e["rel"] == "THANH_TRA" else e["rel"]
        s, d = e["src"], e["dst"]
        w = int(float(e.get("weight") or 1))
        dt = e.get("event_date") or e.get("date") or ""
        ev_txt = e.get("evidence", "")
        src_url = e.get("source", "")
        ev_id = e.get("event_id", "")
        role_txt = norm_text(e.get("role", ""))

        if e["src_label"] == "Person" and e["dst_label"] == "Organization" and s in persons and d in orgs:
            if rel in ("CHI_DAO", "CHU_TRI", "LAM_VIEC_VOI", "KIEM_TRA", "PHOI_HOP"):
                oinfo = orgs[d]
                leaders = sorted(set(org_leaders.get(d, [])))[:3]
                for ld in leaders:
                    if ld != s:
                        add_pp_edge(
                            s, rel, ld, weight=w, role=role_txt, org_name=oinfo["name"],
                            province=oinfo.get("province", ""), date=dt, evidence=ev_txt,
                            source=src_url, event_id=ev_id,
                        )
        elif e["src_label"] == "Organization" and e["dst_label"] == "Person" and s in orgs and d in persons:
            if rel in ("BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT", "CHI_DAO", "KIEM_TRA"):
                oinfo = orgs[s]
                to_o = orgs.get(e.get("to_org", ""), {}).get("name", "") or oinfo["name"]
                leaders = sorted(set(org_leaders.get(s, [])))[:2]
                for ld in leaders:
                    if ld != d:
                        add_pp_edge(
                            ld, rel, d, weight=w, role=role_txt, org_name=to_o,
                            province=oinfo.get("province", ""), date=dt, evidence=ev_txt,
                            source=src_url, event_id=ev_id,
                        )
        elif e["src_label"] == "Organization" and e["dst_label"] == "Organization" and s in orgs and d in orgs:
            if rel == "PHOI_HOP":
                o1, o2 = orgs[s], orgs[d]
                l1 = sorted(set(org_leaders.get(s, [])))[:2]
                l2 = sorted(set(org_leaders.get(d, [])))[:2]
                for a in l1:
                    for b in l2:
                        if a != b:
                            add_pp_edge(
                                a, "PHOI_HOP", b, weight=w,
                                org_name=f"{o1['name']} ↔ {o2['name']}",
                                province=o1.get("province") or o2.get("province") or "",
                                date=dt, evidence=ev_txt, source=src_url, event_id=ev_id,
                            )

    # ---- 4. Lọc chỉ giữ Thành phần liên thông lớn nhất (GCC) để đồ thị chặt chẽ 100%, không còn nút cô lập
    U = nx.Graph()
    for (s, _, d) in pair_edges:
        U.add_edge(s, d)
    comps = sorted(nx.connected_components(U), key=len, reverse=True)
    gcc_ids = set(comps[0]) if comps else set()

    out_edges = [e for e in pair_edges.values() if e["src"] in gcc_ids and e["dst"] in gcc_ids]
    mention_counts = Counter(r["person_id"] for r in read("person_mentions_news.csv"))

    persons_out = []
    for pid in sorted(gcc_ids):
        p = dict(persons[pid])
        if p.get("wiki_title") and p.get("hometown"):
            p["birth_place"] = p["hometown"]
            p["hometown"] = ""
        p["news_article_count"] = mention_counts.get(pid, 0)
        p["verification_status"] = "linked"

        hist = person_pos_history.get(pid, [])
        # Ưu tiên chức vụ đương nhiệm và chức vụ điều hành trước
        hist.sort(key=lambda x: (not x["current"], x["kind"] == "Thành viên", x["start"] or ""), reverse=False)
        seen_ht = []
        seen_orgs = []
        hist_full = []
        for h in hist:
            if h["hien_thi"] not in seen_ht:
                seen_ht.append(h["hien_thi"])
            if h["org_name"] and h["org_name"] not in seen_orgs:
                seen_orgs.append(h["org_name"])
            period = f" ({h['start']}–{h['end'] or 'nay'})" if h["start"] else ""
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
        p["status"] = "đương nhiệm" if any(h["current"] for h in hist) else (p.get("status") or "đương nhiệm")
        p["hien_thi"] = p["name"] + (f" · {p['chuc_vu']}" if p["chuc_vu"] else "")
        persons_out.append(p)

    person_fields = [
        "id", "name", "hien_thi", "chuc_vu", "co_quan", "tinh_thanh", "danh_sach_chuc_vu",
        "wiki_title", "wikidata", "birth_year", "hometown", "birth_place", "status", "source",
        "news_article_count", "verification_status",
    ]
    edge_fields = [
        "src", "src_label", "rel", "dst", "dst_label", "edge_group",
        "role", "org_name", "province", "start", "end", "current",
        "source", "confidence", "weight", "evidence", "date",
        "event_id", "event_date", "action_content", "appoint_type",
        "tenure", "legal_doc", "deadline", "urgency", "penalty_form", "violation_reason",
    ]

    write("nodes_person.csv", persons_out, person_fields)
    # Ghi file rỗng (chỉ header) cho 3 bảng nút phụ cũ để đảm bảo chỉ có 1 loại nút Person
    write("nodes_org.csv", [], ["id", "name", "type", "level", "province", "cu_the"])
    write("nodes_position.csv", [], ["id", "name", "org_id", "org_name", "hien_thi", "kind", "level"])
    write("nodes_province.csv", [], ["id", "name", "status", "valid_from"])
    write("edges.csv", out_edges, edge_fields)

    c_rel = Counter(e["rel"] for e in out_edges)
    c_grp = Counter(e["edge_group"] for e in out_edges)
    print(f"Đồ thị 1 loại nút Person (GCC 100%): {len(persons_out)} nút Person, {len(out_edges)} cạnh có hướng ({U.subgraph(gcc_ids).number_of_edges()} cạnh vô hướng đơn), {len(c_rel)} loại quan hệ")
    print("Phân bố 4 nhóm cạnh chính:")
    for g, cnt in c_grp.most_common():
        print(f"  [{g:12s}] {cnt:6d} cạnh")
    print("Chi tiết theo loại quan hệ:")
    for k, v in c_rel.most_common():
        print(f"  {k:20s} ({EDGE_GROUP_MAP.get(k, ''):10s}): {v}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--news-first", action="store_true", help="Only include people recognized in news articles")
    main(news_first=parser.parse_args().news_first)
