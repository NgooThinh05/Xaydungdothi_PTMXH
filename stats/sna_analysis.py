"""Phân tích Mạng xã hội (SNA) toàn diện trên Đồ thị đồng nhất 1 loại nút (:Person) và 4 nhóm cạnh chính.

Thực hiện đầy đủ 3 nhóm bài toán SNA (Phần 2 - debai.md):
  1. Chứng minh tính chất Thế giới nhỏ (Small-World): L, C trên thành phần liên thông lớn nhất (GCC) so với Erdős–Rényi -> chỉ số sigma.
  2. Xếp hạng Node Person (Centrality & Ranking): PageRank (vô hướng & có hướng), Betweenness Centrality, In-Degree vs Out-Degree, kèm thống kê tần suất theo Cơ quan & Địa phương trên cạnh.
  3. Phát hiện Cộng đồng (Louvain + Modularity Q) & Tìm Hạt nhân (k-Core Decomposition + Hubs).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import multiprocessing as mp
import os
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402
from scipy.sparse.csgraph import shortest_path as sp_shortest_path  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from relation_schema import is_symmetric  # noqa: E402
GRAPH_DIR = ROOT / "data" / "processed" / "graph"
REPORT_DIR = ROOT / "report"
FIG_DIR = REPORT_DIR / "figures"


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_graphs() -> tuple[nx.MultiDiGraph, nx.MultiDiGraph, nx.DiGraph, nx.Graph, dict[str, dict], Counter, Counter, Counter]:
    """Đọc đồ thị 1 loại nút Person từ data/processed/graph/nodes_person.csv và edges.csv."""
    G_multi = nx.MultiDiGraph()
    G_multi_dir = nx.MultiDiGraph()
    G_dir = nx.DiGraph()
    U = nx.Graph()
    node_meta: dict[str, dict] = {}

    for row in read_csv(GRAPH_DIR / "nodes_person.csv"):
        nid = row["id"]
        meta = {
            "id": nid,
            "label": "Person",
            "name": row.get("hien_thi") or row.get("name") or nid,
            "raw_name": row.get("name") or nid,
            "chuc_vu": row.get("chuc_vu") or "",
            "co_quan": row.get("co_quan") or "",
            "tinh_thanh": row.get("tinh_thanh") or "",
            "type": row.get("chuc_vu") or row.get("co_quan") or "Chính trị gia",
            "source": row.get("source") or "",
            "verification_status": row.get("verification_status") or "",
        }
        node_meta[nid] = meta
        G_multi.add_node(nid, **meta)
        G_multi_dir.add_node(nid, **meta)
        G_dir.add_node(nid, **meta)
        U.add_node(nid, **meta)

    group_counts: Counter = Counter()
    org_edge_counts: Counter = Counter()
    prov_edge_counts: Counter = Counter()

    for row in read_csv(GRAPH_DIR / "edges.csv"):
        s, t, rel = row["src"], row["dst"], row["rel"]
        if s not in node_meta or t not in node_meta or s == t:
            continue
        try:
            w = float(row.get("weight") or 1.0)
        except ValueError:
            w = 1.0
        w = max(1.0, w)
        egrp = row.get("edge_group") or "SU_KIEN"
        group_counts[egrp] += 1
        if row.get("org_name") and "↔" not in row["org_name"]:
            org_edge_counts[row["org_name"]] += 1
        if row.get("province"):
            prov_edge_counts[row["province"]] += 1

        edge_date = row.get("event_date") or row.get("date") or ""
        G_multi.add_edge(s, t, rel=rel, edge_group=egrp, weight=w, date=edge_date)

        if not is_symmetric(rel):
            G_multi_dir.add_edge(s, t, rel=rel, edge_group=egrp, weight=w, date=edge_date)
            if G_dir.has_edge(s, t):
                G_dir[s][t]["weight"] += w
                G_dir[s][t]["count"] += 1
            else:
                G_dir.add_edge(s, t, weight=w, count=1)

        if U.has_edge(s, t):
            U[s][t]["weight"] += w
            U[s][t]["count"] += 1
        else:
            U.add_edge(s, t, weight=w, count=1)

    return G_multi, G_multi_dir, G_dir, U, node_meta, group_counts, org_edge_counts, prov_edge_counts


def avg_shortest_path_exact(G: nx.Graph) -> tuple[float, int]:
    """Tính chính xác vét cạn độ dài đường đi ngắn nhất trung bình L và đường kính trên toàn đồ thị liên thông."""
    nodes = list(G.nodes())
    n = len(nodes)
    if n < 2:
        return 0.0, 0
    idx = {u: i for i, u in enumerate(nodes)}
    rows, cols = [], []
    for u, v in G.edges():
        i, j = idx[u], idx[v]
        rows.append(i); cols.append(j)
        rows.append(j); cols.append(i)
    A = sp.csr_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(n, n))
    D = sp_shortest_path(A, directed=False, unweighted=True)
    mask = ~np.eye(n, dtype=bool)
    vals = D[mask]
    finite = vals[np.isfinite(vals)]
    if finite.size == 0:
        return 0.0, 0
    return float(finite.mean()), int(finite.max())


def _betweenness_chunk(args: tuple[list[list[int]], int, list[int]]) -> np.ndarray:
    adj, n, sources = args
    cb = np.zeros(n, dtype=np.float64)
    for s in sources:
        S: list[int] = []
        P: list[list[int]] = [[] for _ in range(n)]
        sigma = np.zeros(n, dtype=np.float64)
        sigma[s] = 1.0
        D = [-1] * n
        D[s] = 0
        Q = [s]
        q_idx = 0
        while q_idx < len(Q):
            v = Q[q_idx]
            q_idx += 1
            S.append(v)
            dv = D[v]
            sv = sigma[v]
            for w in adj[v]:
                if D[w] < 0:
                    Q.append(w)
                    D[w] = dv + 1
                if D[w] == dv + 1:
                    sigma[w] += sv
                    P[w].append(v)
        delta = np.zeros(n, dtype=np.float64)
        while S:
            w = S.pop()
            coeff = (1.0 + delta[w]) / sigma[w]
            for v in P[w]:
                delta[v] += sigma[v] * coeff
            if w != s:
                cb[w] += delta[w]
    return cb


def exact_betweenness_centrality(G: nx.Graph) -> dict[str, float]:
    """Tính chính xác vét cạn Betweenness Centrality (chuẩn hóa vô hướng) bằng Brandes đa luồng."""
    nodes = sorted(G.nodes())
    n = len(nodes)
    if n <= 2:
        return {u: 0.0 for u in nodes}
    idx = {u: i for i, u in enumerate(nodes)}
    adj = [[idx[v] for v in G.neighbors(u)] for u in nodes]
    n_workers = max(1, min(mp.cpu_count(), 8))
    chunks = [list(range(i, n, n_workers)) for i in range(n_workers)]
    with mp.Pool(n_workers) as pool:
        parts = pool.map(_betweenness_chunk, [(adj, n, c) for c in chunks])
    cb = sum(parts)
    cb *= 1.0 / ((n - 1) * (n - 2))
    return {nodes[i]: float(cb[i]) for i in range(n)}


def avg_shortest_path_sample(G: nx.Graph, sample_size: int = 500, seed: int = 42) -> tuple[float, int]:
    nodes = sorted(G.nodes())
    rng = random.Random(seed)
    sample = rng.sample(nodes, min(sample_size, len(nodes)))
    total_dist = 0
    total_pairs = 0
    max_ecc = 0
    for v in sample:
        dists = nx.single_source_shortest_path_length(G, v)
        total_dist += sum(dists.values())
        total_pairs += len(dists) - 1
        ecc = max(dists.values())
        if ecc > max_ecc:
            max_ecc = ecc
    return (total_dist / total_pairs if total_pairs else 0.0), max_ecc


def compute_small_world(U: nx.Graph, label: str, sample_size: int | None = None, sim_runs: int = 3) -> dict:
    comps = sorted(nx.connected_components(U), key=len, reverse=True)
    gcc = U.subgraph(comps[0]).copy()
    N = gcc.number_of_nodes()
    M = gcc.number_of_edges()
    avg_k = (2.0 * M) / N if N else 0.0

    C = nx.average_clustering(gcc)
    trans = nx.transitivity(gcc)
    if sample_size is None:
        L, diameter = avg_shortest_path_exact(gcc)
    else:
        L, diameter = avg_shortest_path_sample(gcc, sample_size=sample_size, seed=42)

    L_rand_theory = math.log(N) / math.log(avg_k) if avg_k > 1.0 else 0.0
    C_rand_theory = avg_k / N if N > 0 else 0.0
    gamma_theory = C / C_rand_theory if C_rand_theory > 0 else 0.0
    lambda_theory = L / L_rand_theory if L_rand_theory > 0 else 0.0
    sigma_theory = gamma_theory / lambda_theory if lambda_theory > 0 else 0.0

    sim_L, sim_C = [], []
    for s in range(sim_runs):
        er = nx.gnm_random_graph(N, M, seed=100 + s)
        er_gcc = er.subgraph(max(nx.connected_components(er), key=len)).copy()
        sim_C.append(nx.average_clustering(er_gcc))
        if sample_size is None:
            l_val, _ = avg_shortest_path_exact(er_gcc)
        else:
            l_val, _ = avg_shortest_path_sample(er_gcc, sample_size=min(200, er_gcc.number_of_nodes()), seed=100 + s)
        sim_L.append(l_val)
    L_rand_sim = sum(sim_L) / len(sim_L)
    C_rand_sim = sum(sim_C) / len(sim_C)
    sigma_sim = ((C / C_rand_sim) / (L / L_rand_sim)) if (C_rand_sim > 0 and L_rand_sim > 0) else 0.0

    return {
        "graph_view": label,
        "total_nodes": U.number_of_nodes(),
        "total_edges": U.number_of_edges(),
        "num_components": len(comps),
        "isolated_nodes": sum(1 for _, d in U.degree() if d == 0),
        "gcc_nodes": N,
        "gcc_edges": M,
        "gcc_ratio": N / U.number_of_nodes() if U.number_of_nodes() else 0.0,
        "avg_degree_gcc": avg_k,
        "density_full": nx.density(U),
        "density_gcc": nx.density(gcc),
        "L": L,
        "diameter_approx": diameter,
        "C": C,
        "transitivity": trans,
        "L_rand_theory": L_rand_theory,
        "C_rand_theory": C_rand_theory,
        "gamma_theory": gamma_theory,
        "lambda_theory": lambda_theory,
        "sigma_theory": sigma_theory,
        "L_rand_sim": L_rand_sim,
        "C_rand_sim": C_rand_sim,
        "sigma_sim": sigma_sim,
        "is_small_world": sigma_theory > 1.0 and C > C_rand_theory,
    }


SECTOR_RULES: list[tuple[str, str]] = [
    ("Công an", r"công an|bộ công an|an ninh"),
    ("Quân đội", r"quốc phòng|quân khu|quân đội|quân chủng|bộ tư lệnh|binh đoàn|bộ đội|tổng cục chính trị"),
    ("Tư pháp", r"tòa án|viện kiểm sát"),
    ("Quốc hội", r"quốc hội|hội đồng dân tộc|ủy ban (?:kinh tế và tài chính|pháp luật|văn hóa|xã hội|quốc phòng|khoa học|đối ngoại|công tác đại biểu|dân nguyện)"),
    ("Địa phương", r"tỉnh ủy|thành ủy|huyện ủy|ủy ban nhân dân|hội đồng nhân dân|\bubnd\b|\bhđnd\b|^sở |đảng ủy (?:xã|phường)"),
    ("Đảng & Nhà nước TW", r"bộ chính trị|ban bí thư|ban chấp hành trung ương|trung ương đảng|^ban .*trung ương|văn phòng trung ương|ủy ban kiểm tra trung ương|chủ tịch nước|văn phòng chủ tịch nước|đảng ủy (?:chính phủ|quốc hội|công an|quân sự|các cơ quan)"),
    ("Mặt trận & Đoàn thể", r"mặt trận|trung ương đoàn|hội liên hiệp|công đoàn|hội nông dân|hội cựu chiến binh|hội chữ thập"),
    ("Doanh nghiệp nhà nước", r"tập đoàn|tổng công ty|ngân hàng (?!nhà nước)|công ty"),
    ("Chính phủ & Bộ ngành", r"chính phủ|^bộ |thủ tướng|ngân hàng nhà nước|kiểm toán nhà nước|tổng cục|^cục |đại học|học viện|viện "),
]


def org_sector(org_name: str) -> str:
    o = (org_name or "").lower().strip()
    if not o:
        return ""
    for label, pat in SECTOR_RULES:
        if re.search(pat, o):
            return label
    return "Khác"


def infer_community_name(
    members: set[str], node_meta: dict[str, dict], rank_map: dict[str, float], used_names: set[str]
) -> str:
    """Đặt tên cộng đồng theo dữ liệu thành viên (không mã hóa cứng tên người):
    khối chiếm ưu thế (theo cơ quan chính của từng thành viên) + địa bàn trội (nếu là khối địa phương) + 2 hub PageRank cao nhất.
    Chỉ gọi tên một khối khi khối đó chiếm >= 35% thành viên có cơ quan; nếu không, ghép 2 khối lớn nhất."""
    ranked_m = sorted(members, key=lambda x: rank_map.get(x, 0.0), reverse=True)
    hubs = [node_meta[m]["raw_name"] for m in ranked_m[:2]]
    core = ranked_m[:30]  # tên phản ánh phần lõi có ảnh hưởng (30 nút PageRank cao nhất), không phải đa số nút ngoại vi
    sectors = Counter(org_sector(node_meta[m].get("co_quan", "")) for m in core)
    sectors.pop("", None)
    known = sum(v for k, v in sectors.items() if k != "Khác")
    ranked = [(k, v) for k, v in sectors.most_common() if k != "Khác"]
    prov_counter = Counter(node_meta[m]["tinh_thanh"] for m in core if node_meta[m].get("tinh_thanh"))
    n = len(core)
    if not ranked:
        base = "Cụm hỗn hợp"
    elif ranked[0][1] / known >= 0.35 or len(ranked) == 1:
        base = ranked[0][0]
    else:
        base = f"{ranked[0][0]} + {ranked[1][0]}"
    hub_sector = org_sector(node_meta[ranked_m[0]].get("co_quan", "")) if ranked_m else ""
    if hub_sector and hub_sector not in ("Khác", "Địa phương") and hub_sector not in base:
        base = f"{base} + {hub_sector}"  # hub chính thuộc khối khác đa số lõi -> nêu cả hai để không gây hiểu nhầm
    top_prov, top_prov_n = (prov_counter.most_common(1)[0] if prov_counter else ("", 0))
    if base.startswith("Địa phương") or (top_prov and top_prov_n / n >= 0.4):
        provs = [p for p, c in prov_counter.most_common(2) if c / n >= 0.15]
        if provs:
            base = f"{base}: {', '.join(provs)}"
    name = f"{base} ({', '.join(hubs)})" if hubs else base
    if name in used_names:
        name = f"{name} #{sum(1 for u in used_names if u.startswith(name)) + 1}"
    used_names.add(name)
    return name


def generate_figures(
    sw: dict,
    U: nx.Graph,
    G_multi_dir: nx.MultiDiGraph,
    top_rankings: dict,
    comm_summaries: list[dict],
    kcore_dist: Counter,
    rel_counts: Counter,
) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
    plt.rcParams["axes.edgecolor"] = "#cbd5e1"
    plt.rcParams["axes.linewidth"] = 0.8

    # 1) Small-World comparison (1-mode Person Graph vs Erdos-Renyi Theory & Simulation)
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2))
    labels_sw = ["Mạng thực tế\n(Person-Person)", "Erdős–Rényi\n(Lý thuyết)", "Erdős–Rényi\n(Mô phỏng)"]
    l_vals = [sw["L"], sw["L_rand_theory"], sw["L_rand_sim"]]
    c_vals = [sw["C"], sw["C_rand_theory"], sw["C_rand_sim"]]

    b0 = axes[0].bar(labels_sw, l_vals, 0.5, color=["#2563eb", "#94a3b8", "#64748b"])
    axes[0].set_ylabel("Độ dài đường đi TB")
    axes[0].set_title("Đường đi ngắn nhất TB (L ≈ L_rand)")
    for b, v in zip(b0, l_vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 0.06, f"{v:.2f}", ha="center", fontsize=9, fontweight="bold")

    b1 = axes[1].bar(labels_sw, c_vals, 0.5, color=["#059669", "#94a3b8", "#64748b"])
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Hệ số phân cụm (log)")
    axes[1].set_title(f"Hệ số phân cụm (C = {sw['C']:.3f} >> C_rand)")
    for b, v in zip(b1, c_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v * 1.15, f"{v:.4f}", ha="center", fontsize=8.5, fontweight="bold")

    sigmas = [sw["sigma_theory"], sw["sigma_sim"]]
    b2 = axes[2].bar(["σ (Lý thuyết)", "σ (Mô phỏng ER)"], sigmas, 0.45, color=["#7c3aed", "#d97706"])
    axes[2].axhline(1.0, color="#ef4444", linestyle="--", linewidth=1.2, label="Ngưỡng Small-World (σ = 1)")
    axes[2].set_ylabel("Small-Worldness σ")
    axes[2].set_title("Chỉ số Thế giới nhỏ (σ >> 1)")
    axes[2].legend(fontsize=8)
    for b, v in zip(b2, sigmas):
        axes[2].text(b.get_x() + b.get_width() / 2, v + max(sigmas) * 0.03, f"σ = {v:.1f}", ha="center", fontsize=9.5, fontweight="bold")

    fig.suptitle("Kiểm chứng Tính chất Thế giới nhỏ trên Đồ thị 1 loại Nút Person (N = " + f"{sw['gcc_nodes']:,})", fontsize=12, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_small_world.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 2) Degree distribution & Relation types
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.5))
    deg_c = Counter(d for _, d in U.degree() if d > 0)
    axes[0].loglog(*zip(*sorted(deg_c.items())), "o", ms=4.5, alpha=0.85, color="#2563eb", label="Bậc vô hướng (Degree)")
    in_c = Counter(d for _, d in G_multi_dir.in_degree() if d > 0)
    out_c = Counter(d for _, d in G_multi_dir.out_degree() if d > 0)
    if in_c:
        axes[0].loglog(*zip(*sorted(in_c.items())), "^", ms=3.5, alpha=0.65, color="#059669", label="In-Degree (có hướng)")
    if out_c:
        axes[0].loglog(*zip(*sorted(out_c.items())), "s", ms=3.5, alpha=0.65, color="#ea580c", label="Out-Degree (có hướng)")
    axes[0].set_xlabel("Bậc k (log)")
    axes[0].set_ylabel("Số lượng nút Person (log)")
    axes[0].set_title("Phân phối bậc mạng lưới Person (Log-Log)")
    axes[0].grid(True, which="both", ls=":", alpha=0.4)
    axes[0].legend(fontsize=8.5)

    ks, vs = zip(*rel_counts.most_common(15))
    axes[1].barh(ks[::-1], vs[::-1], color="#3b82f6")
    axes[1].set_xlabel("Số cạnh (Person -> Person)")
    axes[1].set_title("Phân bố các loại cạnh trên đồ thị Person")
    for idx, val in enumerate(vs[::-1]):
        axes[1].text(val + max(vs) * 0.01, idx, str(val), va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_degree_distribution.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 3) Top 10 Person Rankings (PageRank, Betweenness, Out-Degree, In-Degree)
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5))
    panels = [
        (axes[0, 0], top_rankings["person_pagerank"][:10], "pagerank", "Top 10 Chính trị gia theo PageRank", "#2563eb"),
        (axes[0, 1], top_rankings["person_betweenness"][:10], "betweenness", "Top 10 Chính trị gia Cầu nối (Betweenness)", "#7c3aed"),
        (axes[1, 0], top_rankings["person_out_degree"][:10], "out_degree", "Top 10 Chính trị gia theo Out-Degree (Ra chỉ đạo/Bổ nhiệm)", "#ea580c"),
        (axes[1, 1], top_rankings["person_in_degree"][:10], "in_degree", "Top 10 Chính trị gia theo In-Degree (Tiếp nhận chỉ đạo/Bổ nhiệm)", "#059669"),
    ]
    for ax, rows, metric, title, color in panels:
        names = [r["raw_name"][:32] for r in rows][::-1]
        vals = [r[metric] for r in rows][::-1]
        ax.barh(names, vals, color=color, alpha=0.88)
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel(metric)
        for idx, val in enumerate(vals):
            txt = f"{val:.4f}" if isinstance(val, float) and val < 1 else str(val)
            ax.text(val + (max(vals) * 0.015 if vals else 0), idx, txt, va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_top_rankings.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # 4) Communities & k-Core Distribution
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 4.8))
    top_c = comm_summaries[:10]
    c_labels = [f"C{c['community_id']}: {c['name'][:28]}" + ("…" if len(c["name"]) > 28 else "") for c in top_c][::-1]
    c_sizes = [c["size"] for c in top_c][::-1]
    axes[0].barh(c_labels, c_sizes, color="#0ea5e9")
    axes[0].set_xlabel("Số nút Person trong cộng đồng")
    axes[0].set_title("Top 10 Cộng đồng Chính trị gia lớn nhất (Louvain)")
    for idx, val in enumerate(c_sizes):
        axes[0].text(val + max(c_sizes) * 0.015, idx, str(val), va="center", fontsize=8.5)

    kc_keys = sorted(k for k in kcore_dist if k > 0)
    kc_vals = [kcore_dist[k] for k in kc_keys]
    axes[1].bar([str(k) for k in kc_keys], kc_vals, color="#f97316")
    axes[1].set_yscale("log")
    axes[1].set_xlabel("Bậc lõi k (k-Core shell)")
    axes[1].set_ylabel("Số lượng nút Person (log)")
    axes[1].set_title("Phân bố phân rã hạt nhân k-Core")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_communities_kcore.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def write_neo4j_metrics(rows: list[dict], comm_name_map: dict[int, str]) -> None:
    from neo4j import GraphDatabase

    load_dotenv(ROOT / ".env")
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    auth = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "mxh-password"))
    driver = GraphDatabase.driver(uri, auth=auth)
    batch_size = 2000
    payload = [
        {
            "id": r["id"],
            "degree": int(r["degree"]),
            "in_degree": int(r["in_degree"]),
            "out_degree": int(r["out_degree"]),
            "pagerank": float(r["pagerank"]),
            "pagerank_dir": float(r["pagerank_dir"]),
            "betweenness": float(r["betweenness"]),
            "community_id": int(r["community_id"]),
            "community_name": comm_name_map.get(int(r["community_id"]), "Ngoài GCC"),
            "k_core": int(r["k_core"]),
            "in_gcc": bool(r["in_gcc"]),
        }
        for r in rows
    ]
    with driver.session() as s:
        for i in range(0, len(payload), batch_size):
            s.run(
                """
                UNWIND $batch AS row
                MATCH (n:Person {id: row.id})
                SET n.degree = row.degree,
                    n.in_degree = row.in_degree,
                    n.out_degree = row.out_degree,
                    n.pagerank = row.pagerank,
                    n.pagerank_dir = row.pagerank_dir,
                    n.betweenness = row.betweenness,
                    n.community_id = row.community_id,
                    n.community_name = row.community_name,
                    n.k_core = row.k_core,
                    n.in_gcc = row.in_gcc
                """,
                batch=payload[i : i + batch_size],
            )
    driver.close()
    print(f"Đã ghi ngược thuộc tính SNA cho {len(payload)} nút :Person vào Neo4j ({uri}).")


def main():
    parser = argparse.ArgumentParser(description="Phân tích SNA toàn diện trên đồ thị 1 loại nút Person")
    parser.add_argument("--write-neo4j", action="store_true", help="Ghi ngược thuộc tính SNA vào Neo4j")
    parser.add_argument("--betweenness-k", type=int, default=0, help="0 = tính chính xác vét cạn toàn mạng; >0 = số nút mẫu ước lượng Betweenness")
    args = parser.parse_args()

    print("[1/6] Đang đọc đồ thị 1 loại nút Person từ data/processed/graph/ ...")
    G_multi, G_multi_dir, G_dir, U, node_meta, group_counts, org_edge_counts, prov_edge_counts = load_graphs()
    rel_counts = Counter(d["rel"] for _, _, d in G_multi.edges(data=True))
    n_dir_edges = G_multi_dir.number_of_edges()
    n_sym_edges = G_multi.number_of_edges() - n_dir_edges

    print("[2/6] Đang kiểm chứng Tính chất Thế giới nhỏ (Small-World, vét cạn chính xác) trên mạng Person ...")
    sw = compute_small_world(U, "Đồ thị đồng nhất 1 loại nút Person (1-mode GCC)", sample_size=None, sim_runs=3)

    comps = sorted(nx.connected_components(U), key=len, reverse=True)
    gcc_nodes = set(comps[0])
    U_gcc = U.subgraph(gcc_nodes).copy()

    print("[3/6] Đang tính PageRank, Betweenness Centrality (vét cạn chính xác), In-Degree & Out-Degree ...")
    pr_undir = nx.pagerank(U, alpha=0.85, weight="weight")
    pr_dir = nx.pagerank(G_dir, alpha=0.85, weight="weight")
    if args.betweenness_k and args.betweenness_k < U_gcc.number_of_nodes():
        betw_gcc = nx.betweenness_centrality(U_gcc, k=args.betweenness_k, normalized=True, seed=42)
    else:
        betw_gcc = exact_betweenness_centrality(U_gcc)
    deg_map = dict(U.degree())
    in_deg_map = dict(G_multi_dir.in_degree())
    out_deg_map = dict(G_multi_dir.out_degree())

    print("[4/6] Đang chạy Louvain Community Detection & k-Core Decomposition ...")
    raw_comms = nx.community.louvain_communities(U_gcc, weight="weight", resolution=1.0, seed=42)
    raw_comms = sorted(raw_comms, key=len, reverse=True)
    modularity_Q = nx.community.modularity(U_gcc, raw_comms, weight="weight")

    comm_id_map: dict[str, int] = {}
    comm_summaries: list[dict] = []
    comm_name_map: dict[int, str] = {}
    used_names: set[str] = set()
    for cid, members in enumerate(raw_comms):
        for nid in members:
            comm_id_map[nid] = cid
        cname = infer_community_name(members, node_meta, pr_undir, used_names)
        comm_name_map[cid] = cname
        top_hubs = sorted(members, key=lambda x: pr_undir.get(x, 0.0), reverse=True)[:5]
        comm_summaries.append({
            "community_id": cid,
            "name": cname,
            "size": len(members),
            "ratio_gcc": len(members) / len(gcc_nodes),
            "label_counts": {"Person": len(members)},
            "top_hubs": [
                {
                    "id": h,
                    "name": node_meta[h]["raw_name"],
                    "label": "Person",
                    "chuc_vu": node_meta[h]["chuc_vu"],
                    "co_quan": node_meta[h]["co_quan"],
                    "degree": deg_map[h],
                    "pagerank": round(pr_undir[h], 6),
                }
                for h in top_hubs
            ],
        })

    core_map = nx.core_number(U)
    max_k = max(core_map.values()) if core_map else 0
    kcore_dist = Counter(core_map.values())
    innermost_nodes = [nid for nid, k in core_map.items() if k == max_k]
    high_core_threshold = max(1, max_k - 1)
    high_core_nodes = [nid for nid, k in core_map.items() if k >= high_core_threshold]

    metric_rows: list[dict] = []
    for nid, meta in node_meta.items():
        cid = comm_id_map.get(nid, -1)
        metric_rows.append({
            "id": nid,
            "label": "Person",
            "name": meta["name"],
            "raw_name": meta["raw_name"],
            "chuc_vu": meta["chuc_vu"],
            "co_quan": meta["co_quan"],
            "tinh_thanh": meta["tinh_thanh"],
            "type": meta["type"],
            "degree": deg_map.get(nid, 0),
            "in_degree": in_deg_map.get(nid, 0),
            "out_degree": out_deg_map.get(nid, 0),
            "pagerank": round(pr_undir.get(nid, 0.0), 8),
            "pagerank_dir": round(pr_dir.get(nid, 0.0), 8),
            "betweenness": round(betw_gcc.get(nid, 0.0), 8),
            "community_id": cid,
            "community_name": comm_name_map.get(cid, "Ngoài GCC"),
            "k_core": core_map.get(nid, 0),
            "in_gcc": nid in gcc_nodes,
        })

    def top_by(key: str, n: int = 15) -> list[dict]:
        s = list(metric_rows)
        s.sort(key=lambda x: (x[key], x["degree"]), reverse=True)
        return s[:n]

    top_rankings = {
        "person_pagerank": top_by("pagerank", 15),
        "person_pagerank_dir": top_by("pagerank_dir", 15),
        "person_betweenness": top_by("betweenness", 15),
        "person_out_degree": top_by("out_degree", 15),
        "person_in_degree": top_by("in_degree", 15),
        "top_org_edges": [{"name": k, "edges": v} for k, v in org_edge_counts.most_common(12)],
        "top_province_edges": [{"name": k, "edges": v} for k, v in prov_edge_counts.most_common(12)],
    }

    innermost_sorted = sorted(
        (r for r in metric_rows if r["k_core"] == max_k),
        key=lambda x: (x["pagerank"], x["degree"]),
        reverse=True,
    )

    print("[5/6] Đang xuất CSV, JSON, biểu đồ & báo cáo report/sna_report.md ...")
    identity_counts = Counter(meta["verification_status"] for meta in node_meta.values())
    supported_count = identity_counts["linked"] + identity_counts["corroborated"]
    csv_out = GRAPH_DIR / "node_sna_metrics.csv"
    fieldnames = [
        "id", "label", "name", "raw_name", "chuc_vu", "co_quan", "tinh_thanh", "type",
        "degree", "in_degree", "out_degree",
        "pagerank", "pagerank_dir", "betweenness",
        "community_id", "community_name", "k_core", "in_gcc",
    ]
    with csv_out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(metric_rows)

    REPORT_DIR.mkdir(exist_ok=True)
    summary = {
        "overview": {
            "node_types": 1,
            "base_nodes": U.number_of_nodes(),
            "base_edges_raw": G_multi.number_of_edges(),
            "base_edges_simple": U.number_of_edges(),
            "event_nodes": 0,
            "event_edges": group_counts.get("SU_KIEN", 0),
            "total_nodes_with_events": U.number_of_nodes(),
            "total_edges_with_events": G_multi.number_of_edges(),
            "num_relation_types": len(rel_counts),
            "num_edge_groups": len(group_counts),
            "label_counts": {"Person": U.number_of_nodes()},
            "supported_people": supported_count,
            "identity_status_counts": dict(identity_counts),
            "edge_group_counts": dict(group_counts.most_common()),
            "relation_counts": dict(rel_counts.most_common()),
        },
        "small_world_full": sw,
        "small_world_entity": sw,
        "community_detection": {
            "algorithm": "Louvain (weighted, resolution=1.0)",
            "num_communities_gcc": len(raw_comms),
            "modularity_Q": modularity_Q,
            "top_communities": comm_summaries[:15],
        },
        "core_extraction": {
            "max_k_core": max_k,
            "innermost_core_size": len(innermost_nodes),
            "high_core_threshold": high_core_threshold,
            "high_core_size": len(high_core_nodes),
            "kcore_distribution": {str(k): v for k, v in sorted(kcore_dist.items())},
            "innermost_core_top": innermost_sorted[:30],
        },
        "top_rankings": top_rankings,
        "network_averages": {
            "avg_degree": sum(deg_map.values()) / len(deg_map),
            "avg_in_degree": sum(in_deg_map.values()) / len(in_deg_map),
            "avg_out_degree": sum(out_deg_map.values()) / len(out_deg_map),
            "avg_pagerank": sum(pr_undir.values()) / len(pr_undir),
            "avg_betweenness_gcc": sum(betw_gcc.values()) / len(betw_gcc),
            "avg_k_core_gcc": sum(core_map[n] for n in gcc_nodes) / len(gcc_nodes),
        },
    }
    json_out = REPORT_DIR / "sna_summary.json"
    json_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    generate_figures(sw, U, G_multi_dir, top_rankings, comm_summaries, kcore_dist, rel_counts)

    active_groups = [g for g in ("CHUC_VU", "CO_QUAN", "SU_KIEN", "DIA_PHUONG") if group_counts.get(g, 0) > 0]
    group_lines = [
        f"  1. **Cạnh Chức vụ (`CHUC_VU`):** **{group_counts.get('CHUC_VU', 0):,}** cạnh (`CUNG_CHUC_VU`, `LANH_DAO_TRUC_TIEP`, `KE_NHIEM`, `CAP_PHO`)",
        f"  2. **Cạnh Cơ quan (`CO_QUAN`):** **{group_counts.get('CO_QUAN', 0):,}** cạnh (`CUNG_CO_QUAN`, `PHOI_HOP`)",
        f"  3. **Cạnh Sự kiện (`SU_KIEN`):** **{group_counts.get('SU_KIEN', 0):,}** cạnh (`CHI_DAO`, `CHU_TRI`, `BO_NHIEM`, `DIEU_DONG`, `KY_LUAT`, `LAM_VIEC_VOI`, `MIEN_NHIEM`, `KIEM_TRA`, `BAO_CAO_DE_XUAT`, `TIEP_GAP_MAT`, `THAM_DU_CUNG`)",
    ]
    if group_counts.get("DIA_PHUONG", 0) > 0:
        group_lines.append(
            f"  4. **Cạnh Địa phương (`DIA_PHUONG`):** **{group_counts.get('DIA_PHUONG', 0):,}** cạnh (`DONG_HUONG`, `CUNG_DIA_PHUONG`)"
        )
    else:
        group_lines.append(
            "  - *Ghi chú nhóm `DIA_PHUONG`:* Thông tin địa bàn công tác & quê quán được giữ làm thuộc tính nút (`tinh_thanh`, `hometown`) và thuộc tính cạnh (`province`), không chiếu thành clique đồng hương để tránh tạo cạnh giả làm sai lệch cấu trúc Small-World/Louvain."
        )

    md = [
        "# PHẦN 2: KẾT QUẢ PHÂN TÍCH MẠNG XÃ HỘI (SNA) — ĐỒ THỊ ĐỒNG NHẤT 1 LOẠI NÚT (`Person`)",
        "",
        "## 1. Tổng quan Quy mô & Cấu trúc Mạng lưới",
        f"- **Mô hình đồ thị:** {U.number_of_nodes():,} đỉnh `Person`, gồm **{supported_count:,} hồ sơ có căn cứ định danh** và {identity_counts['needs_review']:,} hồ sơ cần rà soát. Thành phần liên thông lớn nhất có {sw['gcc_nodes']:,} đỉnh. Có {sw['isolated_nodes']:,} người chưa có cạnh.",
        f"- **Quy mô cạnh:** **{G_multi.number_of_edges():,}** cạnh tổng hợp (**{n_dir_edges:,}** cạnh có hướng thuộc quan hệ bất đối xứng + **{n_sym_edges:,}** cạnh vô hướng thuộc quan hệ đối xứng; **{U.number_of_edges():,}** cạnh vô hướng đơn), chia làm **{len(active_groups)} nhóm cạnh hoạt động** (**{len(rel_counts)}** loại quan hệ chi tiết):",
        *group_lines,
        "",
        "---",
        "",
        "## 2. Chứng minh Tính chất Thế giới nhỏ (Small-World Network)",
        "",
        "Phân tích thành phần liên thông lớn nhất của đồ thị `Person ↔ Person` ($N$ nút, $M$ cạnh đơn), đối chiếu với mô hình ngẫu nhiên **Erdős–Rényi $G(N, p)$**.",
        "$$L_{\\text{rand}} \\approx \\frac{\\ln(N)}{\\ln(\\langle k \\rangle)}, \\qquad C_{\\text{rand}} \\approx \\frac{\\langle k \\rangle}{N}, \\qquad \\sigma = \\frac{C / C_{\\text{rand}}}{L / L_{\\text{rand}}}$$",
        "",
        "| Chỉ số Toán học | Mạng Chính trị gia Thực tế (`Person`) | Chuẩn Ngẫu nhiên Erdős–Rényi (Lý thuyết / Mô phỏng) | Tỷ số Đối chiếu |",
        "|---|---:|---:|---:|",
        f"| Số nút trong GCC ($N$) | **{sw['gcc_nodes']:,}** ({sw['gcc_ratio']:.1%} mạng) | {sw['gcc_nodes']:,} | 1.00× |",
        f"| Số cạnh vô hướng đơn ($M$) | **{sw['gcc_edges']:,}** | {sw['gcc_edges']:,} | 1.00× |",
        f"| Bậc trung bình ($\\langle k \\rangle$) | **{sw['avg_degree_gcc']:.2f}** | {sw['avg_degree_gcc']:.2f} | 1.00× |",
        f"| Đường đi ngắn nhất TB ($L$) | **{sw['L']:.3f} bước** | {sw['L_rand_theory']:.3f} / {sw['L_rand_sim']:.3f} | $\\lambda = L/L_{{\\text{{rand}}}} = {sw['lambda_theory']:.2f}$ |",
        f"| Đường kính mạng (Diameter) | **{sw['diameter_approx']} bước** | – | – |",
        f"| Hệ số phân cụm TB ($C$) | **{sw['C']:.4f}** | {sw['C_rand_theory']:.5f} / {sw['C_rand_sim']:.5f} | **$\\gamma = C/C_{{\\text{{rand}}}} = {sw['gamma_theory']:.1f}\\times$** |",
        f"| Transitivity toàn cục | **{sw['transitivity']:.4f}** | – | – |",
        f"| **Chỉ số Thế giới nhỏ ($\\sigma$)** | **$\\sigma = {sw['sigma_theory']:.2f}$** (Mô phỏng: **{sw['sigma_sim']:.2f}**) | Ngưỡng Small-World: $\\sigma > 1$ | **Vượt ngưỡng {sw['sigma_theory']:.0f} lần** |",
        "",
        f"Trong thành phần liên thông lớn nhất, hệ số phân cụm đạt **$C = {sw['C']:.4f}$** và khoảng cách trung bình là **$L = {sw['L']:.2f}$ bước**. Đối chiếu với mạng ngẫu nhiên cùng quy mô, chỉ số Thế giới nhỏ đạt **$\\sigma = {sw['sigma_theory']:.2f}$**.",
        "",
        "![Small World](figures/sna_small_world.png)",
        "",
        "---",
        "",
        "## 3. Xếp hạng Node `Person` (PageRank, Betweenness Centrality, Out-Degree vs In-Degree)",
        "",
        "> Bậc vào, bậc ra và PageRank có hướng sử dụng các cạnh bất đối xứng. PageRank vô hướng và k-Core sử dụng toàn đồ thị. Betweenness và Louvain được tính trên thành phần liên thông lớn nhất.",
        "",
        "### 3.1. Top 15 Chính trị gia theo PageRank (Tầm ảnh hưởng toàn mạng)",
        "| # | Chính trị gia | Chức vụ / Cơ quan tiêu biểu | PageRank | Betweenness | Bậc (Đơn) | Out-Degree | In-Degree | k-Core | Cộng đồng |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for i, r in enumerate(top_rankings["person_pagerank"][:15], 1):
        md.append(
            f"| {i} | **{r['raw_name']}** | {r['chuc_vu'] or r['co_quan']} | **{r['pagerank']:.5f}** | {r['betweenness']:.5f} | {r['degree']} | {r['out_degree']} | {r['in_degree']} | {r['k_core']} | C{r['community_id']} |"
        )

    md += [
        "",
        "### 3.2. Top 10 Chính trị gia Cầu nối (Betweenness Centrality cao nhất)",
        "| # | Chính trị gia | Chức vụ / Cơ quan | Betweenness | PageRank | Bậc | Cộng đồng |",
        "|---:|---|---|---:|---:|---:|---|",
    ]
    for i, r in enumerate(top_rankings["person_betweenness"][:10], 1):
        md.append(
            f"| {i} | **{r['raw_name']}** | {r['chuc_vu'] or r['co_quan']} | **{r['betweenness']:.5f}** | {r['pagerank']:.5f} | {r['degree']} | C{r['community_id']} ({r['community_name']}) |"
        )

    md += [
        "",
        "![Top Rankings](figures/sna_top_rankings.png)",
        "",
        "---",
        "",
        "## 4. Phát hiện Cộng đồng (Louvain) & Bóc tách Hạt nhân (k-Core)",
        "",
        f"- **Thuật toán Louvain:** Phát hiện **{len(raw_comms)} cộng đồng** với **Modularity $Q = {modularity_Q:.4f}$**.",
        f"- **Phân rã Hạt nhân k-Core:** Lõi cực đại đạt **$k_{{\\max}} = {max_k}$** gồm **{len(innermost_nodes)} chính trị gia hạt nhân**.",
        "",
        "### 4.1. Top 10 Cộng đồng Chính trị gia lớn nhất",
        "| ID | Tên Cộng đồng | Số nút `Person` | Tỷ lệ mạng | Top Lãnh đạo Trung tâm (Hubs) |",
        "|:---:|---|---:|---:|---|",
    ]
    for c in comm_summaries[:10]:
        hubs_str = ", ".join(f"**{h['name']}** ({h['degree']})" for h in c["top_hubs"][:4])
        md.append(f"| **C{c['community_id']}** | {c['name']} | {c['size']:,} | {c['ratio_gcc']:.1%} | {hubs_str} |")

    md += [
        "",
        "![Communities and k-Core](figures/sna_communities_kcore.png)",
        "",
        "![Degree Distribution](figures/sna_degree_distribution.png)",
    ]

    md_out = REPORT_DIR / "sna_report.md"
    md_out.write_text("\n".join(md) + "\n", encoding="utf-8")

    if args.write_neo4j:
        print("[6/6] Đang ghi ngược thuộc tính SNA vào Neo4j ...")
        write_neo4j_metrics(metric_rows, comm_name_map)
    else:
        print("[6/6] Bỏ qua ghi Neo4j (chạy kèm --write-neo4j khi Neo4j đang hoạt động).")

    print("\n=== TÓM TẮT KẾT QUẢ SNA (1-MODE PERSON GRAPH) ===")
    print(f"Person: {U.number_of_nodes()} ({sw['gcc_nodes']} trong GCC, {sw['isolated_nodes']} chưa có cạnh) | "
          f"Edges: {G_multi.number_of_edges()} ({n_dir_edges} directed + {n_sym_edges} symmetric) | Simple Undirected Edges: {U.number_of_edges()}")
    print(f"Small-World: N={sw['gcc_nodes']}, <k>={sw['avg_degree_gcc']:.2f}, L={sw['L']:.3f} (L_rand={sw['L_rand_theory']:.3f}), C={sw['C']:.4f} (C_rand={sw['C_rand_theory']:.5f}, {sw['gamma_theory']:.1f}x), sigma={sw['sigma_theory']:.2f}")
    print(f"Louvain: {len(raw_comms)} communities, Modularity Q = {modularity_Q:.4f}")
    print(f"k-Core: max_k = {max_k}, innermost size = {len(innermost_nodes)}")


if __name__ == "__main__":
    main()
