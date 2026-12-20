"""Phân tích tiến hóa mạng lưới theo thời gian (2021-2026) và các chỉ số Xã hội học mạng.

Tính toán định lượng:
1. Chuỗi tiến hóa theo năm (2021-2026) và 4 giai đoạn thể chế (2021-2023, 2024, H1/2025, H2/2025-2026):
   - Quy mô N, M, GCC, L_GCC, C_GCC, Louvain Q, k_max, Assortativity r
   - Động học luân chuyển (Node/Edge Jaccard persistence, Top-20 PageRank Spearman rho)
   - Phân bổ hành động quản trị theo năm (CHI_DAO, BO_NHIEM, DIEU_DONG, MIEN_NHIEM, KY_LUAT, KE_NHIEM, PHOI_HOP, BAO_CAO_DE_XUAT)
   - Quỹ đạo thứ hạng & PageRank theo thời gian của các lãnh đạo chủ chốt
2. Chỉ số Xã hội học mạng (Computational Political Sociology):
   - Newman Degree Assortativity r trên 4 chế độ cạnh
   - Phân tầng Lõi - Bán lõi - Ngoại vi kiểu Borgatti-Everett (ma trận mật độ khối 3x3)
   - Phân loại 5 khối thể chế & 2 cấp Trung ương/Địa phương, ma trận giao thoa & Chỉ số Krackhardt E-I
   - Dòng luân chuyển cán bộ (Cadre Circulation: Central <-> Provincial)
   - Lỗ hổng cấu trúc Burt (Effective Size & Constraint)
   - 5 vai trò môi giới Gould-Fernandez (Coordinator, Itinerant, Gatekeeper, Representative, Liaison)
   - Đa tầng quan hệ (Dyadic Multiplexity) & Hồ sơ mạng lưới kỷ luật/miễn nhiệm (KY_LUAT / MIEN_NHIEM)
"""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import shortest_path
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
GRAPH_DIR = ROOT / "data" / "processed" / "graph"
REPORT_DIR = ROOT / "report"

SYMMETRIC_RELS = {
    "THAM_DU_CUNG",
    "CUNG_CHUC_VU",
    "CUNG_CO_QUAN",
    "PHOI_HOP",
    "TIEP_GAP_MAT",
    "CUNG_DIA_PHUONG",
}
CLIQUE_RELS = {"THAM_DU_CUNG", "CUNG_CHUC_VU", "CUNG_CO_QUAN", "CUNG_DIA_PHUONG"}
EVENT_WATCH_RELS = [
    "CHI_DAO",
    "BO_NHIEM",
    "DIEU_DONG",
    "MIEN_NHIEM",
    "KY_LUAT",
    "KE_NHIEM",
    "PHOI_HOP",
    "BAO_CAO_DE_XUAT",
    "KIEM_TRA",
    "THAM_DU_CUNG",
]
TRACKED_LEADERS = [
    ("per:pham_minh_chinh", "Phạm Minh Chính"),
    ("per:to_lam", "Tô Lâm"),
    ("per:nguyen_phu_trong", "Nguyễn Phú Trọng"),
    ("per:vuong_dinh_hue", "Vương Đình Huệ"),
    ("per:tran_thanh_man", "Trần Thanh Mẫn"),
    ("per:le_minh_hung", "Lê Minh Hưng"),
    ("per:luong_cuong", "Lương Cường"),
    ("per:tran_cam_tu", "Trần Cẩm Tú"),
    ("per:tran_hong_ha_chinh_khach", "Trần Hồng Hà"),
    ("per:phan_van_giang", "Phan Văn Giang"),
    ("per:luong_tam_quang", "Lương Tam Quang"),
]


def exact_gcc_avg_path(G: nx.Graph) -> tuple[float, int]:
    """Exact unweighted average shortest path length & diameter via chunked CSR BFS."""
    n = G.number_of_nodes()
    if n <= 1:
        return 0.0, 0
    nodes = list(G.nodes())
    idx = {u: i for i, u in enumerate(nodes)}
    rows, cols = [], []
    for u, v in G.edges():
        iu, iv = idx[u], idx[v]
        rows.extend((iu, iv))
        cols.extend((iv, iu))
    mat = csr_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(n, n))
    total_dist = 0.0
    diam = 0
    chunk = 512
    for start in range(0, n, chunk):
        end = min(n, start + chunk)
        dmat = shortest_path(mat, directed=False, unweighted=True, indices=np.arange(start, end))
        finite = dmat[np.isfinite(dmat)]
        if finite.size:
            total_dist += float(finite.sum())
            mx = int(finite.max())
            if mx > diam:
                diam = mx
    avg_l = total_dist / (n * (n - 1))
    return round(avg_l, 4), diam


def classify_sphere_and_tier(node: dict[str, str]) -> tuple[str, str]:
    """Classify an official into 5 institutional spheres + binary Central/Provincial tier.

    Uses current/primary role & agency metadata (`chuc_vu`, `co_quan`, `tinh_thanh`, `danh_sach_chuc_vu`).
    Returns (sphere, tier) where sphere is one of:
      'Central Party', 'Central Government', 'Legislative & State',
      'Defense & Security', 'Provincial / Local', 'Unattributed'
    and tier is 'Central', 'Provincial', or 'Unattributed'.
    """
    cv = (node.get("chuc_vu") or "").strip().lower()
    cq = (node.get("co_quan") or "").strip().lower()
    tt = (node.get("tinh_thanh") or "").strip().lower()
    hist = (node.get("danh_sach_chuc_vu") or "").strip().lower()

    # Use active roles first if available
    active_parts = [p.strip() for p in hist.split("|") if p.strip().endswith(("–nay)", "-nay)"))]
    primary_text = " ; ".join(active_parts) if active_parts else f"{cv} ; {cq}"
    full_text = f"{cv} ; {cq} ; {primary_text}"

    if not (cv or cq or tt or hist):
        return "Unattributed", "Unattributed"

    # 1) Top national Party offices (General Secretary, Politburo/Secretariat Standing, Central Party Commissions)
    central_party_kw = (
        "tổng bí thư",
        "thường trực ban bí thư",
        "ban chấp hành trung ương",
        "bộ chính trị",
        "ban bí thư",
        "ủy ban kiểm tra trung ương",
        "ban tổ chức trung ương",
        "ban tuyên giáo",
        "ban nội chính trung ương",
        "ban dân vận trung ương",
        "ban kinh tế trung ương",
        "ban chính sách, chiến lược trung ương",
        "ban đối ngoại trung ương",
        "văn phòng trung ương đảng",
        "hội đồng lý luận trung ương",
        "học viện chính trị quốc gia hồ chí minh",
        "mặt trận tổ quốc việt nam",
        "trung ương đoàn",
        "tổng liên đoàn lao động",
        "hội liên hiệp phụ nữ việt nam",
        "hội nông dân việt nam",
        "đảng ủy khối các cơ quan trung ương",
        "đảng ủy các cơ quan đảng trung ương",
    )
    # 2) Defense & Public Security
    def_sec_kw = (
        "bộ quốc phòng",
        "quân đội nhân dân",
        "bộ tổng tham mưu",
        "tổng cục chính trị",
        "quân khu",
        "quân chủng",
        "quân đoàn",
        "binh chủng",
        "bộ đội biên phòng",
        "cảnh sát biển",
        "bộ công an",
        "công an nhân dân",
        "công an tỉnh",
        "công an thành phố",
        "công an tp",
        "đại tướng",
        "thượng tướng",
        "trung tướng",
        "thiếu tướng",
        "đô đốc",
        "tư lệnh",
        "chính ủy",
    )
    # 3) Legislative, State Presidency, Supreme Judiciary & Audit
    leg_state_kw = (
        "chủ tịch nước",
        "phó chủ tịch nước",
        "văn phòng chủ tịch nước",
        "quốc hội",
        "ủy ban thường vụ quốc hội",
        "văn phòng quốc hội",
        "hội đồng dân tộc",
        "ủy ban pháp luật",
        "ủy ban tư pháp",
        "ủy ban kinh tế",
        "ủy ban tài chính",
        "ủy ban quốc phòng",
        "ủy ban văn hóa",
        "ủy ban xã hội",
        "ủy ban đối ngoại",
        "ủy ban khoa học, công nghệ và môi trường",
        "ban công tác đại biểu",
        "ban dân nguyện",
        "tòa án nhân dân tối cao",
        "viện kiểm sát nhân dân tối cao",
        "kiểm toán nhà nước",
    )
    # 4) Central Government, Cabinet & Line Ministries
    central_gov_kw = (
        "thủ tướng",
        "phó thủ tướng",
        "chính phủ",
        "văn phòng chính phủ",
        "ngân hàng nhà nước",
        "thanh tra chính phủ",
        "ủy ban dân tộc",
        "bộ tài chính",
        "bộ kế hoạch và đầu tư",
        "bộ công thương",
        "bộ nông nghiệp",
        "bộ tài nguyên",
        "bộ xây dựng",
        "bộ giao thông",
        "bộ thông tin",
        "bộ khoa học và công nghệ",
        "bộ nội vụ",
        "bộ lao động",
        "bộ tư pháp",
        "bộ ngoại giao",
        "bộ giáo dục",
        "bộ y tế",
        "bộ văn hóa",
        "bộ dân tộc và tôn giáo",
        "đài truyền hình việt nam",
        "đài tiếng nói việt nam",
        "thông tấn xã việt nam",
        "viện hàn lâm",
        "ủy ban quản lý vốn nhà nước",
        "đại học quốc gia",
        "bộ trưởng",
        "thứ trưởng",
    )
    # 5) Provincial / Local government, Party, People's Council, Departments
    prov_kw = (
        "tỉnh ủy",
        "thành ủy",
        "ủy ban nhân dân tỉnh",
        "ủy ban nhân dân thành phố",
        "ubnd tỉnh",
        "ubnd thành phố",
        "ubnd tp",
        "hội đồng nhân dân tỉnh",
        "hội đồng nhân dân thành phố",
        "hđnd tỉnh",
        "hđnd thành phố",
        "huyện ủy",
        "quận ủy",
        "thị ủy",
        "sở ",
        "chủ tịch ubnd",
        "phó chủ tịch ubnd",
        "bí thư tỉnh",
        "bí thư thành",
        "phó bí thư tỉnh",
        "phó bí thư thành",
        "chủ tịch hđnd",
        "tòa án nhân dân tỉnh",
        "tòa án nhân dân thành phố",
        "viện kiểm sát nhân dân tỉnh",
        "viện kiểm sát nhân dân thành phố",
    )

    def _has_any(txt: str, kws: tuple[str, ...]) -> bool:
        return any(k in txt for k in kws)

    # 0) Peak national apex office check (ensures deceased/retired/concurrent top leaders map to their primary institutional apex)
    all_hist = f"{cv} ; {cq} ; {hist}"
    if re.search(r"(?<!trợ lý )(?<!thư ký )(?<!phó )\btổng bí thư\b", all_hist):
        return "Central Party", "Central"
    if any(k in cv for k in ("thủ tướng · chính phủ", "thủ tướng chính phủ")) or "ban cán sự đảng chính phủ" in cq or "đảng ủy chính phủ" in cq:
        if "bộ trưởng · bộ quốc phòng" in all_hist or "bộ quốc phòng" in cq:
            return "Defense & Security", "Central"
        return "Central Government", "Central"
    if re.search(r"(?<!phó )(?<!trợ lý )(?<!thư ký )(?:chủ tịch · quốc hội|chủ tịch quốc hội|chủ tịch nước)", all_hist):
        return "Legislative & State", "Central"

    # Priority: check primary/current agency first, then full_text
    # Defense & Security check (including Central Military Commission / Central Public Security Party Committee)
    if _has_any(cq, ("bộ quốc phòng", "bộ công an", "đảng ủy công an trung ương", "quân ủy trung ương", "quân đội", "quân khu", "quân chủng", "cảnh sát biển", "biên phòng", "tổng cục chính trị", "bộ tổng tham mưu")) or _has_any(all_hist, ("bộ trưởng · bộ quốc phòng", "bộ trưởng · bộ công an")):
        return "Defense & Security", "Central"
    if _has_any(cq, ("công an tỉnh", "công an thành phố", "công an tp")):
        return "Defense & Security", "Provincial"

    # Explicit Provincial agency in co_quan
    if _has_any(cq, prov_kw):
        if _has_any(cv, ("tổng bí thư", "chủ tịch nước", "thủ tướng", "chủ tịch quốc hội")):
            pass
        else:
            return "Provincial / Local", "Provincial"

    # Central Party
    if _has_any(cq, central_party_kw) or _has_any(cv, ("tổng bí thư", "thường trực ban bí thư")):
        return "Central Party", "Central"

    # Legislative & State Presidency
    if _has_any(cq, leg_state_kw) or "đảng ủy quốc hội" in cq or _has_any(cv, ("chủ tịch nước", "phó chủ tịch nước", "chủ tịch quốc hội", "phó chủ tịch quốc hội")):
        return "Legislative & State", "Central"

    # Central Government
    if _has_any(cq, central_gov_kw) or _has_any(cv, ("thủ tướng", "phó thủ tướng", "bộ trưởng", "thứ trưởng")):
        if "bộ quốc phòng" in full_text or "bộ công an" in full_text:
            return "Defense & Security", "Central"
        return "Central Government", "Central"

    # Secondary check on primary_text / full_text
    if _has_any(primary_text, def_sec_kw):
        tier = "Provincial" if ("công an tỉnh" in primary_text or "công an thành phố" in primary_text) else "Central"
        return "Defense & Security", tier
    if _has_any(primary_text, prov_kw):
        return "Provincial / Local", "Provincial"
    if _has_any(primary_text, central_party_kw):
        return "Central Party", "Central"
    if _has_any(primary_text, leg_state_kw):
        return "Legislative & State", "Central"
    if _has_any(primary_text, central_gov_kw):
        return "Central Government", "Central"
    if tt:
        return "Provincial / Local", "Provincial"
    if cq.startswith(("cục ", "vụ ", "tổng cục ", "viện ", "ban quản lý", "tập đoàn", "tổng công ty")):
        return "Central Government", "Central"
    return "Unattributed", "Unattributed"


def has_both_central_and_provincial_history(node: dict[str, str]) -> bool:
    """Detect officials whose documented career history spans both Central and Provincial offices (luân chuyển cán bộ)."""
    hist = (node.get("danh_sach_chuc_vu") or "").lower()
    if not hist or " | " not in hist:
        return False
    central_re = re.compile(
        r"(?:trung ương|chính phủ|quốc hội|bộ tài chính|bộ công an|bộ quốc phòng|bộ ngoại giao|"
        r"bộ nội vụ|bộ tư pháp|bộ xây dựng|bộ công thương|bộ nông nghiệp|bộ tài nguyên|bộ giao thông|"
        r"bộ kế hoạch|bộ giáo dục|bộ y tế|bộ văn hóa|bộ thông tin|bộ khoa học|bộ lao động|"
        r"ngân hàng nhà nước|thanh tra chính phủ|kiểm toán nhà nước|tòa án nhân dân tối cao|viện kiểm sát nhân dân tối cao)"
    )
    prov_re = re.compile(
        r"(?:tỉnh ủy|thành ủy|ủy ban nhân dân tỉnh|ủy ban nhân dân thành phố|hội đồng nhân dân tỉnh|"
        r"hội đồng nhân dân thành phố|ubnd tỉnh|ubnd thành phố|công an tỉnh|công an thành phố)"
    )
    return bool(central_re.search(hist) and prov_re.search(hist))


def _parse_edge_events(e: dict[str, str]) -> list[tuple[str, str]]:
    """Return list of (start_ym, end_ym) intervals or event dates as YYYY-MM for temporal slicing."""
    out: list[tuple[str, str]] = []
    if e.get("events_json"):
        try:
            evs = json.loads(e["events_json"])
            if isinstance(evs, list):
                for ev in evs:
                    d = str(ev.get("date") or "").strip()
                    if len(d) >= 4 and d[:4].isdigit():
                        ym = d[:7] if len(d) >= 7 else f"{d[:4]}-06"
                        out.append((ym, ym))
        except Exception:
            pass
    # Structural interval edges (start..end)
    s = (e.get("start") or "").strip()
    en = (e.get("end") or "").strip()
    cur = str(e.get("current") or "").strip().lower() == "true"
    if len(s) >= 4 and s[:4].isdigit():
        s_ym = s[:7] if len(s) >= 7 else f"{s[:4]}-01"
        if len(en) >= 4 and en[:4].isdigit():
            e_ym = en[:7] if len(en) >= 7 else f"{en[:4]}-12"
        elif cur or e.get("edge_group") in ("CHUC_VU", "CO_QUAN", "DIA_PHUONG"):
            e_ym = "2026-12"
        else:
            e_ym = s_ym
        out.append((s_ym, e_ym))
    elif not out:
        d = (e.get("event_date") or e.get("date") or "").strip()
        if len(d) >= 4 and d[:4].isdigit():
            ym = d[:7] if len(d) >= 7 else f"{d[:4]}-06"
            out.append((ym, ym))
    return out


def build_window_graph(
    edges: list[dict[str, str]],
    edge_intervals: list[list[tuple[str, str]]],
    win_start: str,
    win_end: str,
    mode: str = "active_all",
) -> tuple[nx.Graph, Counter]:
    """Build weighted undirected simple graph active in [win_start, win_end].

    mode='active_all': includes both dated events inside window AND ongoing structural tenures overlapping window.
    mode='events_only': includes only dated interaction/transition events stamped inside [win_start, win_end].
    """
    G = nx.Graph()
    rel_counts: Counter = Counter()
    for e, ivs in zip(edges, edge_intervals):
        matched_count = 0
        if mode == "events_only":
            # Count individual dated events inside window
            evs = []
            if e.get("events_json"):
                try:
                    evs = json.loads(e["events_json"])
                except Exception:
                    evs = []
            if evs:
                for ev in evs:
                    d = str(ev.get("date") or "").strip()
                    if len(d) >= 4 and d[:4].isdigit():
                        ym = d[:7] if len(d) >= 7 else f"{d[:4]}-06"
                        if win_start <= ym <= win_end:
                            matched_count += 1
            else:
                d = (e.get("event_date") or e.get("date") or e.get("start") or "").strip()
                if len(d) >= 4 and d[:4].isdigit():
                    ym = d[:7] if len(d) >= 7 else f"{d[:4]}-06"
                    if win_start <= ym <= win_end:
                        matched_count = 1
        else:
            for s_ym, e_ym in ivs:
                if s_ym <= win_end and e_ym >= win_start:
                    matched_count += 1
        if matched_count > 0:
            u, v = e["src"], e["dst"]
            if u == v:
                continue
            rel_counts[e["rel"]] += matched_count
            if G.has_edge(u, v):
                G[u][v]["weight"] += matched_count
            else:
                G.add_edge(u, v, weight=matched_count)
    return G, rel_counts


def summarize_graph_snapshot(G: nx.Graph, rel_counts: Counter, name_map: dict[str, str]) -> dict[str, Any]:
    n = G.number_of_nodes()
    m = G.number_of_edges()
    if n == 0 or m == 0:
        return {"N": n, "M": m, "GCC_N": 0, "GCC_pct": 0.0}
    gcc_nodes = max(nx.connected_components(G), key=len)
    G_gcc = G.subgraph(gcc_nodes).copy()
    l_gcc, diam = exact_gcc_avg_path(G_gcc)
    c_gcc = round(nx.average_clustering(G_gcc), 4)
    comms = nx.community.louvain_communities(G_gcc, weight="weight", resolution=1.0, seed=42)
    q = round(nx.community.modularity(G_gcc, comms, weight="weight"), 4)
    kcore = nx.core_number(G_gcc)
    k_max = max(kcore.values()) if kcore else 0
    k_max_cnt = sum(1 for v in kcore.values() if v == k_max)
    try:
        r_assort = round(float(nx.degree_assortativity_coefficient(G_gcc)), 4)
        if math.isnan(r_assort):
            r_assort = 0.0
    except Exception:
        r_assort = 0.0
    pr = nx.pagerank(G_gcc, alpha=0.85, weight="weight")
    pr_sorted = sorted(pr.items(), key=lambda x: -x[1])
    pr_rank = {u: i + 1 for i, (u, _) in enumerate(pr_sorted)}

    top10 = [
        {"id": u, "name": name_map.get(u, u), "pagerank": round(sc, 5), "degree": G_gcc.degree(u)}
        for u, sc in pr_sorted[:10]
    ]
    tracked = {
        pid: {"rank": pr_rank.get(pid), "pagerank": round(pr.get(pid, 0.0), 5), "degree": G_gcc.degree(pid) if pid in G_gcc else 0}
        for pid, _ in TRACKED_LEADERS
    }
    return {
        "N": n,
        "M": m,
        "typed_events": int(sum(rel_counts.values())),
        "GCC_N": G_gcc.number_of_nodes(),
        "GCC_pct": round(100.0 * G_gcc.number_of_nodes() / n, 2),
        "avg_deg": round(2.0 * m / n, 3),
        "L_gcc": l_gcc,
        "diameter": diam,
        "C_gcc": c_gcc,
        "n_comms": len(comms),
        "Q": q,
        "k_max": k_max,
        "k_max_nodes": k_max_cnt,
        "assortativity_r": r_assort,
        "rel_counts": {r: int(rel_counts.get(r, 0)) for r in EVENT_WATCH_RELS},
        "top10_pagerank": top10,
        "tracked_leaders": tracked,
        "_nodes_set": set(G.nodes()),
        "_edges_set": {tuple(sorted(e)) for e in G.edges()},
        "_pr": pr,
    }


def compute_burt_structural_holes(G: nx.Graph) -> dict[str, tuple[float, float]]:
    """Compute exact unweighted Burt's Effective Size and Burt's Constraint for all vertices."""
    adj = {u: set(G.neighbors(u)) for u in G.nodes()}
    deg = {u: len(nb) for u, nb in adj.items()}
    res: dict[str, tuple[float, float]] = {}
    for i, nbs in adj.items():
        k = deg[i]
        if k == 0:
            res[i] = (0.0, 0.0)
            continue
        p_ij = 1.0 / k
        # Effective size = k - (2 * internal_edges_among_neighbors / k)
        # Constraint C_i = sum_{j in N(i)} (p_ij + sum_{q in N(i) \cap N(j)} p_iq * p_qj)^2
        internal_edges_2x = 0
        c_i = 0.0
        for j in nbs:
            common = nbs & adj[j]
            internal_edges_2x += len(common)
            indirect = sum(p_ij * (1.0 / deg[q]) for q in common)
            dyad = p_ij + indirect
            c_i += dyad * dyad
        eff_size = k - (internal_edges_2x / k)
        res[i] = (round(eff_size, 3), round(c_i, 4))
    return res


def compute_gould_fernandez_brokerage(
    D: nx.DiGraph,
    group_map: dict[str, str],
) -> tuple[dict[str, dict[str, int]], dict[str, int]]:
    """Exact Gould-Fernandez 5 brokerage roles over directed 2-paths a -> b -> c where (a, c) not in E(D).

    Only counts nodes with known institutional group (group != 'Unattributed').
    Roles for broker b:
      - Coordinator:    g(a) == g(b) == g(c)
      - Itinerant:      g(a) == g(c) != g(b)
      - Gatekeeper:     g(a) != g(b) == g(c)
      - Representative: g(a) == g(b) != g(c)
      - Liaison:        g(a) != g(b), g(b) != g(c), g(a) != g(c)
    """
    per_node: dict[str, dict[str, int]] = {}
    totals = Counter()
    valid_nodes = {u for u in D.nodes() if group_map.get(u, "Unattributed") != "Unattributed"}
    in_nbs = {u: [v for v in D.predecessors(u) if v in valid_nodes] for u in valid_nodes}
    out_nbs = {u: [v for v in D.successors(u) if v in valid_nodes] for u in valid_nodes}
    out_sets = {u: set(vlist) for u, vlist in out_nbs.items()}

    for b in valid_nodes:
        gb = group_map[b]
        preds = in_nbs[b]
        succs = out_nbs[b]
        if not preds or not succs:
            continue
        cnt = {"coordinator": 0, "itinerant": 0, "gatekeeper": 0, "representative": 0, "liaison": 0}
        for a in preds:
            ga = group_map[a]
            a_out = out_sets[a]
            for c in succs:
                if c == a or c in a_out:
                    continue
                gc = group_map[c]
                if ga == gb == gc:
                    cnt["coordinator"] += 1
                elif ga == gc and ga != gb:
                    cnt["itinerant"] += 1
                elif ga != gb and gb == gc:
                    cnt["gatekeeper"] += 1
                elif ga == gb and gb != gc:
                    cnt["representative"] += 1
                else:
                    cnt["liaison"] += 1
        tot_b = sum(cnt.values())
        if tot_b > 0:
            cnt["total"] = tot_b
            per_node[b] = cnt
            for k, val in cnt.items():
                if k != "total":
                    totals[k] += val
    return per_node, dict(totals)


def compute_ei_index(edges_uv: list[tuple[str, str]], group_map: dict[str, str]) -> dict[str, Any]:
    """Compute Krackhardt E-I Index overall and per group on attributed endpoints."""
    ext_total = 0
    int_total = 0
    per_group_e: Counter = Counter()
    per_group_i: Counter = Counter()
    mix: dict[str, Counter] = defaultdict(Counter)
    for u, v in edges_uv:
        gu = group_map.get(u, "Unattributed")
        gv = group_map.get(v, "Unattributed")
        if gu == "Unattributed" or gv == "Unattributed":
            continue
        mix[gu][gv] += 1
        if gu != gv:
            mix[gv][gu] += 1
            ext_total += 1
            per_group_e[gu] += 1
            per_group_e[gv] += 1
        else:
            int_total += 1
            per_group_i[gu] += 1
    denom = ext_total + int_total
    overall_ei = round((ext_total - int_total) / denom, 4) if denom else 0.0
    by_group = {}
    for g in sorted(set(per_group_e) | set(per_group_i)):
        e_g, i_g = per_group_e[g], per_group_i[g]
        d_g = e_g + i_g
        by_group[g] = {
            "external": int(e_g),
            "internal": int(i_g),
            "ei_index": round((e_g - i_g) / d_g, 4) if d_g else 0.0,
        }
    return {
        "attributed_edges": int(denom),
        "external": int(ext_total),
        "internal": int(int_total),
        "overall_ei": overall_ei,
        "by_group": by_group,
        "mixing_matrix": {g: dict(mix[g]) for g in sorted(mix)},
    }


def main() -> None:
    print("[1/5] Loading cleaned graph & SNA metrics...")
    nodes = {
        r["id"]: r
        for r in csv.DictReader((GRAPH_DIR / "nodes_person.csv").open(encoding="utf-8"))
    }
    sna_rows = {
        r["id"]: r
        for r in csv.DictReader((GRAPH_DIR / "node_sna_metrics.csv").open(encoding="utf-8"))
    }
    edges = list(csv.DictReader((GRAPH_DIR / "edges.csv").open(encoding="utf-8")))
    name_map = {pid: r["name"] for pid, r in nodes.items()}

    # Build full undirected graph G_u, plus 3 ablation regimes, plus directed graph D
    G_u = nx.Graph()
    G_struct = nx.Graph()
    G_subst = nx.Graph()
    G_dyadic = nx.Graph()
    D_subst = nx.DiGraph()

    for pid in nodes:
        G_u.add_node(pid)

    pair_rels: dict[tuple[str, str], set[str]] = defaultdict(set)
    pair_groups: dict[tuple[str, str], set[str]] = defaultdict(set)

    for e in edges:
        u, v, rel = e["src"], e["dst"], e["rel"]
        if u not in nodes or v not in nodes or u == v:
            continue
        w = int(float(e.get("weight") or 1))
        a, b = (u, v) if u < v else (v, u)
        pair_rels[(a, b)].add(rel)
        pair_groups[(a, b)].add(e.get("edge_group", ""))

        if G_u.has_edge(u, v):
            G_u[u][v]["weight"] += w
        else:
            G_u.add_edge(u, v, weight=w)
        if e.get("edge_group") != "SU_KIEN":
            G_struct.add_edge(u, v)
        if rel != "THAM_DU_CUNG":
            G_subst.add_edge(u, v)
            # Directed substantive edges for Gould-Fernandez brokerage
            is_dir = str(e.get("directed") or "").strip().lower() == "true" and rel not in SYMMETRIC_RELS
            if is_dir:
                D_subst.add_edge(u, v, rel=rel, weight=w)
            elif rel == "PHOI_HOP":
                D_subst.add_edge(u, v, rel=rel, weight=w)
                D_subst.add_edge(v, u, rel=rel, weight=w)
        if rel not in CLIQUE_RELS:
            G_dyadic.add_edge(u, v)

    print("[2/5] Computing fine-grained temporal evolution (Yearly 2021-2026 & 4 Institutional Eras)...")
    edge_intervals = [_parse_edge_events(e) for e in edges]

    yearly_specs = [
        ("2021", "2021-01", "2021-12", "Post-13th Congress Structural Baseline"),
        ("2022", "2022-01", "2022-12", "Steady Governance & Press Baseline"),
        ("2023", "2023-01", "2023-12", "Mid-Term Policy Execution"),
        ("2024", "2024-01", "2024-12", "Top-Leadership Transition & Anti-Corruption Peak"),
        ("2025", "2025-01", "2025-12", "Resolution 18-NQ/TW & July 1 Admin Mergers"),
        ("2026", "2026-01", "2026-12", "14th Congress & Post-Merger Consolidation"),
    ]
    era_specs = [
        ("E1_2021_2023", "2021-01", "2023-12", "Era 1: 13th Congress Consolidation (2021–2023)"),
        ("E2_2024", "2024-01", "2024-12", "Era 2: Leadership Transition & Discipline Wave (2024)"),
        ("E3_2025_H1", "2025-01", "2025-06", "Era 3: Pre-Merger Ministry Restructuring (H1 2025)"),
        ("E4_2025H2_2026", "2025-07", "2026-12", "Era 4: Post-Merger Consolidation (H2 2025–2026)"),
    ]

    yearly_snaps: dict[str, dict[str, Any]] = {}
    yearly_events_only: dict[str, dict[str, Any]] = {}
    for key, ws, we, label in yearly_specs:
        G_win, rc = build_window_graph(edges, edge_intervals, ws, we, mode="active_all")
        snap = summarize_graph_snapshot(G_win, rc, name_map)
        snap["label"] = label
        snap["window"] = f"{ws}..{we}"
        yearly_snaps[key] = snap

        G_ev, rc_ev = build_window_graph(edges, edge_intervals, ws, we, mode="events_only")
        snap_ev = summarize_graph_snapshot(G_ev, rc_ev, name_map)
        snap_ev["label"] = label
        yearly_events_only[key] = snap_ev

    era_snaps: dict[str, dict[str, Any]] = {}
    for key, ws, we, label in era_specs:
        G_win, rc = build_window_graph(edges, edge_intervals, ws, we, mode="active_all")
        snap = summarize_graph_snapshot(G_win, rc, name_map)
        snap["label"] = label
        snap["window"] = f"{ws}..{we}"
        era_snaps[key] = snap

    def _compute_transitions(keys: list[str], snaps: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for k1, k2 in zip(keys, keys[1:]):
            s1, s2 = snaps[k1], snaps[k2]
            v1, v2 = s1["_nodes_set"], s2["_nodes_set"]
            e1, e2 = s1["_edges_set"], s2["_edges_set"]
            node_jacc = len(v1 & v2) / max(1, len(v1 | v2))
            node_ret = len(v1 & v2) / max(1, len(v1))
            edge_jacc = len(e1 & e2) / max(1, len(e1 | e2))
            top20_1 = {u for u, _ in sorted(s1["_pr"].items(), key=lambda x: -x[1])[:20]}
            top20_2 = {u for u, _ in sorted(s2["_pr"].items(), key=lambda x: -x[1])[:20]}
            shared_pr = sorted(set(s1["_pr"]) & set(s2["_pr"]))
            if len(shared_pr) >= 10:
                rho = float(spearmanr([s1["_pr"][u] for u in shared_pr], [s2["_pr"][u] for u in shared_pr]).statistic)
            else:
                rho = 0.0
            out.append(
                {
                    "from": k1,
                    "to": k2,
                    "shared_nodes": len(v1 & v2),
                    "new_nodes": len(v2 - v1),
                    "exited_nodes": len(v1 - v2),
                    "node_jaccard": round(node_jacc, 4),
                    "node_retention": round(node_ret, 4),
                    "edge_jaccard": round(edge_jacc, 4),
                    "top20_pr_overlap": len(top20_1 & top20_2),
                    "shared_pr_spearman": round(rho, 4),
                }
            )
        return out

    yearly_transitions = _compute_transitions(["2022", "2023", "2024", "2025", "2026"], yearly_events_only)
    era_transitions = _compute_transitions([k for k, *_ in era_specs], era_snaps)

    print("[3/5] Computing Sociological Metrics: Assortativity, Core-Periphery, Institutional Homophily & Cadre Circulation...")
    # A. Degree assortativity across 4 regimes
    assortativity = {}
    for rname, Gsub in [
        ("A_structural_only", G_struct),
        ("B_substantive", G_subst),
        ("C_pure_dyadic", G_dyadic),
        ("D_full_graph", G_u),
    ]:
        gcc = Gsub.subgraph(max(nx.connected_components(Gsub), key=len)).copy()
        assortativity[rname] = round(float(nx.degree_assortativity_coefficient(gcc)), 4)

    # B. Borgatti-Everett 3-tier Core-Periphery block density
    kcore_full = nx.core_number(G_u)
    k_max_full = max(kcore_full.values())
    tiers_cp = {
        "Inner Core (k=29)": [u for u, k in kcore_full.items() if k == k_max_full],
        "Semi-Periphery (10<=k<=28)": [u for u, k in kcore_full.items() if 10 <= k < k_max_full],
        "Periphery (k<=9)": [u for u, k in kcore_full.items() if k < 10],
    }
    tier_of = {u: tname for tname, ulist in tiers_cp.items() for u in ulist}
    block_edges: Counter = Counter()
    for u, v in G_u.edges():
        t1, t2 = tier_of[u], tier_of[v]
        key = tuple(sorted((t1, t2)))
        block_edges[key] += 1

    tier_names = list(tiers_cp.keys())
    block_matrix = {}
    for t1 in tier_names:
        block_matrix[t1] = {}
        n1 = len(tiers_cp[t1])
        for t2 in tier_names:
            n2 = len(tiers_cp[t2])
            cnt = block_edges[tuple(sorted((t1, t2)))]
            possible = n1 * (n1 - 1) // 2 if t1 == t2 else n1 * n2
            dens = cnt / possible if possible else 0.0
            block_matrix[t1][t2] = {
                "edges": int(cnt),
                "possible": int(possible),
                "density": round(dens, 6),
                "density_pct": round(100.0 * dens, 3),
                "edge_share_pct": round(100.0 * cnt / G_u.number_of_edges(), 2),
            }

    cp_profile = {}
    for tname, ulist in tiers_cp.items():
        degs = [G_u.degree(u) for u in ulist]
        prs = [float(sna_rows[u]["pagerank"]) for u in ulist if u in sna_rows]
        bets = [float(sna_rows[u]["betweenness"]) for u in ulist if u in sna_rows]
        cp_profile[tname] = {
            "nodes": len(ulist),
            "node_share_pct": round(100.0 * len(ulist) / len(nodes), 2),
            "mean_degree": round(float(np.mean(degs)), 2),
            "median_degree": round(float(np.median(degs)), 2),
            "mean_pagerank": round(float(np.mean(prs)), 6),
            "pagerank_share_pct": round(100.0 * float(np.sum(prs)), 2),
            "mean_betweenness": round(float(np.mean(bets)), 5),
        }

    # C. Institutional spheres, Krackhardt E-I Index & Cadre Circulation
    sphere_map: dict[str, str] = {}
    tier_bin_map: dict[str, str] = {}
    for pid, r in nodes.items():
        sp, tb = classify_sphere_and_tier(r)
        sphere_map[pid] = sp
        tier_bin_map[pid] = tb

    sphere_counts = Counter(sphere_map.values())
    tier_bin_counts = Counter(tier_bin_map.values())

    # Overall E-I on simple undirected edges
    simple_uv = list(G_u.edges())
    ei_sphere_all = compute_ei_index(simple_uv, sphere_map)
    ei_tier_all = compute_ei_index(simple_uv, tier_bin_map)

    # E-I per relation type (for both 5 spheres and Central/Provincial)
    edges_by_rel: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in edges:
        if e["src"] in nodes and e["dst"] in nodes and e["src"] != e["dst"]:
            edges_by_rel[e["rel"]].append((e["src"], e["dst"]))
    ei_by_rel = {}
    for rel in [
        "LANH_DAO_TRUC_TIEP",
        "CAP_PHO",
        "KE_NHIEM",
        "CUNG_CHUC_VU",
        "CUNG_CO_QUAN",
        "CHI_DAO",
        "BO_NHIEM",
        "DIEU_DONG",
        "PHOI_HOP",
        "BAO_CAO_DE_XUAT",
        "THAM_DU_CUNG",
        "KY_LUAT",
    ]:
        if edges_by_rel[rel]:
            ei_sp = compute_ei_index(edges_by_rel[rel], sphere_map)
            ei_tb = compute_ei_index(edges_by_rel[rel], tier_bin_map)
            ei_by_rel[rel] = {
                "attributed_edges": ei_sp["attributed_edges"],
                "sphere_ei": ei_sp["overall_ei"],
                "central_prov_ei": ei_tb["overall_ei"],
                "central_prov_ext_pct": round(100.0 * ei_tb["external"] / max(1, ei_tb["attributed_edges"]), 2),
            }

    # Cadre circulation (luân chuyển cán bộ): career trajectories spanning both Central & Provincial
    dual_tier_ids = [pid for pid, r in nodes.items() if has_both_central_and_provincial_history(r)]
    wiki_ids = [pid for pid, r in nodes.items() if not pid.startswith("per:news:")]
    core_ids = set(tiers_cp["Inner Core (k=29)"])
    top50_pr_ids = {u for u, _ in sorted(((pid, float(r["pagerank"])) for pid, r in sna_rows.items()), key=lambda x: -x[1])[:50]}
    dual_in_core = [pid for pid in dual_tier_ids if pid in core_ids]
    dual_in_top50 = [pid for pid in dual_tier_ids if pid in top50_pr_ids]
    dual_in_wiki = [pid for pid in dual_tier_ids if pid in wiki_ids]

    # Directed flows on DIEU_DONG & BO_NHIEM across Central/Provincial
    flow_stats = {}
    for rel in ("DIEU_DONG", "BO_NHIEM", "CHI_DAO", "KY_LUAT"):
        c_flow = Counter()
        for u, v in edges_by_rel[rel]:
            tu, tv = tier_bin_map.get(u, "Unattributed"), tier_bin_map.get(v, "Unattributed")
            if tu != "Unattributed" and tv != "Unattributed":
                c_flow[f"{tu} -> {tv}"] += 1
        flow_stats[rel] = dict(c_flow)

    print("[4/5] Computing Burt Structural Holes, Gould-Fernandez Brokerage, Multiplexity & Disciplinary Footprint...")
    # D. Burt Structural Holes on G_u
    burt = compute_burt_structural_holes(G_u)
    top_eff = sorted(burt.items(), key=lambda x: -x[1][0])[:15]
    top_brokers_burt = [
        {
            "id": pid,
            "name": name_map[pid],
            "sphere": sphere_map[pid],
            "degree": G_u.degree(pid),
            "effective_size": es,
            "efficiency": round(es / max(1, G_u.degree(pid)), 3),
            "constraint": con,
            "betweenness": round(float(sna_rows[pid]["betweenness"]), 5),
        }
        for pid, (es, con) in top_eff
    ]
    # Constraint comparison by Core-Periphery tier & Sphere
    burt_by_tier = {}
    for tname, ulist in tiers_cp.items():
        ess = [burt[u][0] for u in ulist]
        cons = [burt[u][1] for u in ulist if burt[u][1] > 0]
        effs = [burt[u][0] / max(1, G_u.degree(u)) for u in ulist]
        burt_by_tier[tname] = {
            "mean_effective_size": round(float(np.mean(ess)), 2),
            "median_constraint": round(float(np.median(cons)), 4),
            "mean_efficiency": round(float(np.mean(effs)), 3),
        }
    # High-efficiency mid-tier cross-boundary brokers (deg >= 40, lowest constraint / highest efficiency)
    mid_brokers = sorted(
        [
            (pid, burt[pid][0], burt[pid][1], burt[pid][0] / max(1, G_u.degree(pid)))
            for pid in nodes
            if G_u.degree(pid) >= 40 and sphere_map[pid] != "Unattributed"
        ],
        key=lambda x: x[2],  # lowest Burt constraint
    )[:15]
    low_constraint_brokers = [
        {
            "id": pid,
            "name": name_map[pid],
            "sphere": sphere_map[pid],
            "degree": G_u.degree(pid),
            "effective_size": es,
            "efficiency": round(eff, 3),
            "constraint": con,
            "k_core": kcore_full[pid],
        }
        for pid, es, con, eff in mid_brokers
    ]

    # E. Gould-Fernandez 5 Brokerage Roles on directed substantive graph D_subst
    gf_per_node, gf_totals = compute_gould_fernandez_brokerage(D_subst, sphere_map)
    gf_tot_sum = max(1, sum(gf_totals.values()))
    gf_shares = {k: round(100.0 * v / gf_tot_sum, 2) for k, v in gf_totals.items()}
    top_gf = sorted(gf_per_node.items(), key=lambda x: -x[1]["total"])[:12]
    top_gf_list = [
        {
            "id": pid,
            "name": name_map[pid],
            "sphere": sphere_map[pid],
            **cnt,
            "dominant_role": max(
                ("coordinator", "itinerant", "gatekeeper", "representative", "liaison"),
                key=lambda r: cnt[r],
            ),
        }
        for pid, cnt in top_gf
    ]

    # F. Relational Multiplexity & Structural-to-Behavioral Alignment
    multiplex_dist = Counter(len(rset) for rset in pair_rels.values())
    total_pairs = len(pair_rels)
    multi_pairs = sum(c for k, c in multiplex_dist.items() if k >= 2)
    struct_pairs = {p for p, gset in pair_groups.items() if gset & {"CHUC_VU", "CO_QUAN", "DIA_PHUONG"}}
    event_pairs = {p for p, gset in pair_groups.items() if "SU_KIEN" in gset}
    both_struct_event = struct_pairs & event_pairs
    # Specific check: what % of LANH_DAO_TRUC_TIEP / CAP_PHO / CUNG_CO_QUAN pairs also have a behavioral event tie?
    rel_event_overlap = {}
    for srel in ("LANH_DAO_TRUC_TIEP", "CAP_PHO", "CUNG_CHUC_VU", "CUNG_CO_QUAN", "KE_NHIEM"):
        spairs = {p for p, rset in pair_rels.items() if srel in rset}
        ov = spairs & event_pairs
        rel_event_overlap[srel] = {
            "pairs": len(spairs),
            "with_event_tie": len(ov),
            "pct": round(100.0 * len(ov) / max(1, len(spairs)), 2),
        }

    # G. Disciplinary & Dismissal Footprint (KY_LUAT & MIEN_NHIEM)
    disc_targets = {e["dst"] for e in edges if e["rel"] == "KY_LUAT" and e["dst"] in nodes}
    disc_sources = Counter(sphere_map.get(e["src"], "Unattributed") for e in edges if e["rel"] == "KY_LUAT")
    disc_target_spheres = Counter(sphere_map.get(u, "Unattributed") for u in disc_targets)
    non_disc = [u for u in nodes if u not in disc_targets]
    disc_profile = {
        "n_disciplined_targets": len(disc_targets),
        "n_ky_luat_edges": sum(1 for e in edges if e["rel"] == "KY_LUAT"),
        "target_mean_degree": round(float(np.mean([G_u.degree(u) for u in disc_targets])), 2) if disc_targets else 0.0,
        "other_mean_degree": round(float(np.mean([G_u.degree(u) for u in non_disc])), 2),
        "target_mean_kcore": round(float(np.mean([kcore_full[u] for u in disc_targets])), 2) if disc_targets else 0.0,
        "other_mean_kcore": round(float(np.mean([kcore_full[u] for u in non_disc])), 2),
        "target_in_core29": sum(1 for u in disc_targets if u in core_ids),
        "source_spheres": dict(disc_sources),
        "target_spheres": dict(disc_target_spheres),
    }

    # Strip private helper sets before JSON serialization
    def _clean_snaps(d: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        out = {}
        for k, v in d.items():
            out[k] = {kk: vv for kk, vv in v.items() if not kk.startswith("_")}
        return out

    payload = {
        "temporal_yearly_active": _clean_snaps(yearly_snaps),
        "temporal_yearly_events_only": _clean_snaps(yearly_events_only),
        "temporal_eras": _clean_snaps(era_snaps),
        "yearly_transitions_events_only": yearly_transitions,
        "era_transitions": era_transitions,
        "sociological": {
            "assortativity_r": assortativity,
            "core_periphery": {
                "tier_profiles": cp_profile,
                "block_density_matrix": block_matrix,
            },
            "institutional_spheres": {
                "node_counts": dict(sphere_counts),
                "binary_tier_counts": dict(tier_bin_counts),
                "ei_5spheres": ei_sphere_all,
                "ei_central_provincial": ei_tier_all,
                "ei_by_relation": ei_by_rel,
            },
            "cadre_circulation": {
                "dual_central_provincial_officials": len(dual_tier_ids),
                "wiki_dual_count": len(dual_in_wiki),
                "wiki_total": len(wiki_ids),
                "wiki_dual_pct": round(100.0 * len(dual_in_wiki) / max(1, len(wiki_ids)), 2),
                "core29_dual_count": len(dual_in_core),
                "core29_dual_pct": round(100.0 * len(dual_in_core) / max(1, len(core_ids)), 2),
                "top50_pr_dual_count": len(dual_in_top50),
                "top50_pr_dual_pct": round(100.0 * len(dual_in_top50) / max(1, len(top50_pr_ids)), 2),
                "directed_tier_flows": flow_stats,
            },
            "burt_structural_holes": {
                "by_core_periphery_tier": burt_by_tier,
                "top_effective_size": top_brokers_burt,
                "lowest_constraint_brokers": low_constraint_brokers,
            },
            "gould_fernandez_brokerage": {
                "directed_substantive_edges": D_subst.number_of_edges(),
                "total_brokerage_triads": int(sum(gf_totals.values())),
                "role_counts": gf_totals,
                "role_shares_pct": gf_shares,
                "top_brokers": top_gf_list,
            },
            "multiplexity": {
                "total_unique_pairs": total_pairs,
                "multiplex_pairs_ge2": multi_pairs,
                "multiplex_pct": round(100.0 * multi_pairs / max(1, total_pairs), 2),
                "distribution": {str(k): int(v) for k, v in sorted(multiplex_dist.items())},
                "structural_pairs": len(struct_pairs),
                "event_pairs": len(event_pairs),
                "structural_and_event_pairs": len(both_struct_event),
                "pct_structural_with_event": round(100.0 * len(both_struct_event) / max(1, len(struct_pairs)), 2),
                "structural_rel_event_overlap": rel_event_overlap,
            },
            "disciplinary_footprint": disc_profile,
        },
    }

    print("[5/5] Writing JSON & Markdown reports...")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "eval_sociological_temporal.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Write rich human-readable Markdown report
    lines = [
        "# Phân tích Tiến hóa Mạng theo Thời gian (2021–2026) & Xã hội học Mạng Định lượng",
        "",
        "## 1. Tiến hóa Mạng lưới theo 4 Giai đoạn Thể chế (Active Bitemporal Network)",
        "| Giai đoạn | Active N | Simple M | Typed Events | GCC (%) | L_GCC | C_GCC | Comms (Q) | k_max | Assort. r | Top-3 PageRank |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for key, *_ in era_specs:
        s = payload["temporal_eras"][key]
        t3 = ", ".join(x["name"] for x in s["top10_pagerank"][:3])
        lines.append(
            f"| {s['label']} | {s['N']:,} | {s['M']:,} | {s['typed_events']:,} | {s['GCC_pct']:.1f}% | {s['L_gcc']:.3f} | {s['C_gcc']:.4f} | {s['n_comms']} ({s['Q']:.4f}) | {s['k_max']} | {s['assortativity_r']:+.4f} | {t3} |"
        )

    lines += [
        "",
        "## 2. Động học Chuỗi Sự kiện theo Năm (2022–2026, Events-Only Snapshots)",
        "| Năm | Active N | Simple M | L_GCC | C_GCC | Q | CHI_DAO | BO_NHIEM | DIEU_DONG | MIEN_NHIEM | KY_LUAT | KE_NHIEM | PHOI_HOP | BAO_CAO |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for y in ("2022", "2023", "2024", "2025", "2026"):
        s = payload["temporal_yearly_events_only"][y]
        rc = s["rel_counts"]
        lines.append(
            f"| {y} | {s['N']:,} | {s['M']:,} | {s['L_gcc']:.3f} | {s['C_gcc']:.4f} | {s['Q']:.4f} | "
            f"{rc['CHI_DAO']} | {rc['BO_NHIEM']} | {rc['DIEU_DONG']} | {rc['MIEN_NHIEM']} | {rc['KY_LUAT']} | "
            f"{rc['KE_NHIEM']} | {rc['PHOI_HOP']} | {rc['BAO_CAO_DE_XUAT']} |"
        )

    lines += [
        "",
        "### Luân chuyển Nút & Cạnh giữa các năm (Events-Only)",
        "| Chuyển tiếp | Nút chung | Nút mới | Nút rời | Node Jaccard | Retention | Edge Jaccard | Top-20 PR Overlap | Shared PR Spearman ρ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in yearly_transitions:
        lines.append(
            f"| {tr['from']} → {tr['to']} | {tr['shared_nodes']:,} | {tr['new_nodes']:,} | {tr['exited_nodes']:,} | "
            f"{tr['node_jaccard']:.4f} | {tr['node_retention']:.4f} | {tr['edge_jaccard']:.4f} | {tr['top20_pr_overlap']}/20 | {tr['shared_pr_spearman']:.4f} |"
        )

    lines += [
        "",
        "## 3. Phân tầng Lõi–Bán lõi–Ngoại vi (Borgatti–Everett Block Model)",
        "| Tầng | Nút (%) | Bậc TB | PageRank (%) | Mật độ nội khối | Burt Eff. Size | Burt Constraint (med) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for tname in tier_names:
        cp = cp_profile[tname]
        bd = block_matrix[tname][tname]
        bt = burt_by_tier[tname]
        lines.append(
            f"| {tname} | {cp['nodes']:,} ({cp['node_share_pct']}%) | {cp['mean_degree']} | {cp['pagerank_share_pct']}% | "
            f"**{bd['density_pct']}%** ({bd['edges']:,} edges) | {bt['mean_effective_size']} | {bt['median_constraint']} |"
        )

    lines += [
        "",
        f"## 4. Assortativity, Đồng nhất Thể chế (Krackhardt E–I) & Luân chuyển Cán bộ",
        f"- **Degree Assortativity ($r$):** Full `{assortativity['D_full_graph']:+.4f}` | Substantive `{assortativity['B_substantive']:+.4f}` | Pure Dyadic `{assortativity['C_pure_dyadic']:+.4f}` | Structural Only `{assortativity['A_structural_only']:+.4f}`",
        f"- **Krackhardt E–I Index (5 khối thể chế, {ei_sphere_all['attributed_edges']:,} cạnh có thuộc tính):** `EI = {ei_sphere_all['overall_ei']:+.4f}` (External {ei_sphere_all['external']:,} vs Internal {ei_sphere_all['internal']:,})",
        f"- **Krackhardt E–I Index (Trung ương vs Địa phương, {ei_tier_all['attributed_edges']:,} cạnh):** `EI = {ei_tier_all['overall_ei']:+.4f}` (Cross-tier {ei_tier_all['external']:,} vs Same-tier {ei_tier_all['internal']:,})",
        f"- **Luân chuyển cán bộ (Cadre Circulation TW ↔ Địa phương):** `{len(dual_in_core)}/{len(core_ids)}` ({payload['sociological']['cadre_circulation']['core29_dual_pct']}%) lãnh đạo trong **29-Core**, `{len(dual_in_top50)}/50` ({payload['sociological']['cadre_circulation']['top50_pr_dual_pct']}%) trong **Top-50 PageRank**, và `{len(dual_in_wiki)}/{len(wiki_ids)}` ({payload['sociological']['cadre_circulation']['wiki_dual_pct']}%) toàn bộ hồ sơ Wikipedia có lịch sử công tác cả ở Trung ương lẫn Địa phương.",
        "",
        "## 5. Vai trò Môi giới Gould–Fernandez (Đồ thị Có hướng Thực chất) & Đa tầng Quan hệ",
        f"- Tổng số bộ ba môi giới mở ($a \\to b \\to c$, $a \\not\\to c$): **{sum(gf_totals.values()):,}** — "
        + ", ".join(f"{k}: `{v:,}` ({gf_shares[k]}%)" for k, v in gf_totals.items()),
        f"- **Đa tầng quan hệ (Multiplexity):** `{multi_pairs:,}/{total_pairs:,}` ({payload['sociological']['multiplexity']['multiplex_pct']}%) cặp chia sẻ $\\ge 2$ loại quan hệ; `{payload['sociological']['multiplexity']['pct_structural_with_event']}%` cặp có cạnh cấu trúc cũng đồng thời xuất hiện cạnh sự kiện báo chí.",
        f"- **Hồ sơ mạng lưới kỷ luật (`KY_LUAT`):** `{disc_profile['n_disciplined_targets']}` cá nhân bị kỷ luật có bậc TB `{disc_profile['target_mean_degree']}` (so với `{disc_profile['other_mean_degree']}` ở nhóm còn lại) và $k$-core TB `{disc_profile['target_mean_kcore']}` (so với `{disc_profile['other_mean_kcore']}`), trong đó `{disc_profile['target_in_core29']}` người thuộc 29-Core.",
    ]

    (REPORT_DIR / "eval_sociological_temporal.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("DONE! Saved report/eval_sociological_temporal.{json,md}")


if __name__ == "__main__":
    main()
