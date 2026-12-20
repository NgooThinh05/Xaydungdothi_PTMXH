# -*- coding: utf-8 -*-
"""Generate all English publication figures for report/overleaf_arxiv/figures and report/arxiv/figures.

Reads directly from verified JSON outputs:
  - report/sna_summary.json
  - report/eval_sna_robustness.json
  - report/eval_event_benchmark_600.json
  - report/eval_graphrag_200.json
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
OUT_DIRS = [
    REPORT / "overleaf_arxiv" / "figures",
    REPORT / "arxiv" / "figures",
]


def ascii_vn(s: str) -> str:
    s = (s or "").replace("Đ", "D").replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def save_both(fig: plt.Figure, filename: str) -> None:
    for d in OUT_DIRS:
        d.mkdir(parents=True, exist_ok=True)
        fig.savefig(d / filename, dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_small_world(sna: dict, rob: dict) -> None:
    sw = sna["small_world_entity"]
    er = rob["er_mc"]
    dp = rob["dp_mc"]

    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.1))

    # A. Exact Path Length L
    l_labels = ["Observed\nGraph ($G_u$)", "ER MC\n($n = 30$)", "Maslov-Sneppen\nDP ($n = 30$)"]
    l_vals = [sw["L"], er["L"]["mean"], dp["L"]["mean"]]
    l_errs = [0.0, er["L"]["sd"], dp["L"]["sd"]]
    b0 = axes[0].bar(l_labels, l_vals, yerr=l_errs, capsize=4, width=0.52, color=["#2563eb", "#94a3b8", "#7c3aed"])
    axes[0].set_ylabel("Mean Shortest Path $L$ (hops)")
    axes[0].set_title("A. Exact Path Length $L$ (GCC)", fontweight="bold")
    axes[0].set_ylim(0, max(l_vals) * 1.22)
    axes[0].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b0, l_vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 0.12, f"{v:.3f}", ha="center", fontweight="bold", fontsize=9.5)

    # B. Clustering C (log)
    c_vals = [sw["C"], er["C"]["mean"], dp["C"]["mean"]]
    c_errs = [0.0, er["C"]["sd"], dp["C"]["sd"]]
    ratio_dp = sw["C"] / dp["C"]["mean"]
    b1 = axes[1].bar(l_labels, c_vals, yerr=c_errs, capsize=4, width=0.52, color=["#2563eb", "#94a3b8", "#7c3aed"])
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Clustering Coefficient $C$ (log)")
    axes[1].set_title(f"B. Clustering $C$ ({ratio_dp:.2f}x over DP Null)", fontweight="bold")
    axes[1].set_ylim(5e-4, 1.4)
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b1, c_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v * 1.32, f"{v:.4f}", ha="center", fontweight="bold", fontsize=9.5)

    # C. Small-Worldness sigma (log)
    s_labels = [f"ER Theory\n({sw['sigma_theory']:.1f})", "ER MC\n($n = 30$)", "Maslov-Sneppen\nDP ($n = 30$)", "Random\nThreshold"]
    s_vals = [sw["sigma_theory"], er["sigma"]["mean"], dp["sigma"]["mean"], 1.0]
    s_errs = [0.0, er["sigma"]["sd"], dp["sigma"]["sd"], 0.0]
    b2 = axes[2].bar(s_labels, s_vals, yerr=s_errs, capsize=4, width=0.54, color=["#0284c7", "#2563eb", "#7c3aed", "#dc2626"])
    axes[2].set_yscale("log")
    axes[2].axhline(1.0, color="#dc2626", ls="--", lw=1.2)
    axes[2].set_ylabel("Small-Worldness $\\sigma$ (log)")
    axes[2].set_title("C. Small-Worldness $\\sigma$ ($\\gg 1$)", fontweight="bold")
    axes[2].set_ylim(0.5, max(s_vals) * 3.0)
    axes[2].grid(axis="y", ls="--", alpha=0.35)
    for idx, (b, v) in enumerate(zip(b2, s_vals)):
        lbl = f"{v:.2f}\n(±{dp['sigma']['sd']:.2f})" if idx == 2 else (f"{v:.2f}" if idx == 3 else f"{v:.1f}")
        axes[2].text(b.get_x() + b.get_width() / 2, v * 1.28, lbl, ha="center", fontweight="bold", fontsize=9)

    fig.tight_layout()
    save_both(fig, "sna_small_world_en.png")


def plot_top_rankings(sna: dict) -> None:
    tr = sna["top_rankings"]
    fig, axes = plt.subplots(2, 2, figsize=(14.0, 8.0))
    panels = [
        (axes[0, 0], tr["person_pagerank"][:10], "pagerank", "Top 10 Leaders by PageRank", "PageRank Score", "#2563eb", "{:.4f}"),
        (axes[0, 1], tr["person_betweenness"][:10], "betweenness", "Top 10 Bridge Leaders (Betweenness)", "Exact Betweenness Centrality", "#7c3aed", "{:.4f}"),
        (axes[1, 0], tr["person_out_degree"][:10], "out_degree", "Top 10 by Directed Out-Degree (Directives/Appts.)", "Asymmetric Out-Degree", "#ea580c", "{:d}"),
        (axes[1, 1], tr["person_in_degree"][:10], "in_degree", "Top 10 by Directed In-Degree (Received Actions)", "Asymmetric In-Degree", "#059669", "{:d}"),
    ]
    for ax, items, key, title, xlabel, col, fmt in panels:
        names = [r["raw_name"] for r in items][::-1]
        vals = [r[key] for r in items][::-1]
        bars = ax.barh(names, vals, color=col, height=0.68)
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel(xlabel)
        ax.set_xlim(0, max(vals) * 1.18)
        ax.grid(axis="x", ls="--", alpha=0.35)
        for b, v in zip(bars, vals):
            txt = fmt.format(int(v) if fmt == "{:d}" else float(v))
            ax.text(v + max(vals) * 0.015, b.get_y() + b.get_height() / 2, txt, va="center", fontsize=8.8)

    fig.tight_layout()
    save_both(fig, "sna_top_rankings_en.png")


def plot_degree_and_relations(sna: dict) -> None:
    import csv
    from collections import Counter

    edges = list(csv.DictReader((ROOT / "data/processed/graph/edges.csv").open(encoding="utf-8")))
    sna_rows = list(csv.DictReader((ROOT / "data/processed/graph/node_sna_metrics.csv").open(encoding="utf-8")))

    deg_c = Counter(int(r["degree"]) for r in sna_rows if int(r["degree"]) > 0)
    in_c = Counter(int(r["in_degree"]) for r in sna_rows if int(r["in_degree"]) > 0)
    out_c = Counter(int(r["out_degree"]) for r in sna_rows if int(r["out_degree"]) > 0)
    rel_c = Counter(e["rel"] for e in edges)

    fig, axes = plt.subplots(1, 2, figsize=(14.0, 5.0))
    axes[0].loglog(*zip(*sorted(deg_c.items())), "o", ms=5, alpha=0.82, color="#2563eb", label="Simple Undirected Degree")
    axes[0].loglog(*zip(*sorted(in_c.items())), "^", ms=4.2, alpha=0.72, color="#059669", label="Directed In-Degree")
    axes[0].loglog(*zip(*sorted(out_c.items())), "s", ms=4.2, alpha=0.72, color="#ea580c", label="Directed Out-Degree")
    axes[0].set_title("Heavy-Tailed Degree Distribution (Log-Log)", fontweight="bold")
    axes[0].set_xlabel("Degree $k$ (log scale)")
    axes[0].set_ylabel("Number of :Person Nodes (log scale)")
    axes[0].grid(True, which="both", ls=":", alpha=0.4)
    axes[0].legend(fontsize=9)

    ks, vs = zip(*rel_c.most_common())
    bars = axes[1].barh(ks[::-1], vs[::-1], color="#3b82f6", height=0.72)
    axes[1].set_title(f"Edge Distribution Across All {len(rel_c)} Relation Types ({len(edges):,} Edges)", fontweight="bold")
    axes[1].set_xlabel("Number of Edges (:Person <-> :Person)")
    axes[1].set_xlim(0, max(vs) * 1.16)
    axes[1].grid(axis="x", ls="--", alpha=0.35)
    for b, v in zip(bars, vs[::-1]):
        axes[1].text(v + max(vs) * 0.012, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontsize=8.5)

    fig.tight_layout()
    save_both(fig, "sna_degree_distribution_en.png")


def translate_comm_label(cid: int, vi_name: str) -> str:
    # Concise non-truncated English sector + anchor label from auto-inferred Vietnamese community name
    base, sep, paren = vi_name.partition("(")
    hub1 = paren.rstrip(")").split(",")[0].strip() if sep else ""
    repl = [
        ("Chính phủ & Bộ ngành", "Gov. & Ministries"),
        ("Đảng & Nhà nước TW", "Central Party/State"),
        ("Công an", "Public Security"),
        ("Quân đội", "Defense"),
        ("Quốc hội", "National Assembly"),
        ("Tư pháp", "Judiciary"),
        ("Mặt trận & Đoàn thể", "Fatherland Front"),
        ("Doanh nghiệp nhà nước", "State Enterprises"),
        ("Địa phương:", "Regional:"),
        ("Địa phương", "Regional"),
        ("Thành phố Hồ Chí Minh", "Ho Chi Minh City"),
    ]
    s = base.strip()
    for k, v in repl:
        s = s.replace(k, v)
    s = ascii_vn(s).replace(" + ", " & ")
    if len(s) > 30:
        parts = s.split(" & ")
        s = " & ".join(parts[:2])
    if hub1 and len(s) + len(hub1) <= 39:
        return f"C{cid}: {s} ({ascii_vn(hub1)})"
    return f"C{cid}: {s}"


def plot_communities_kcore(sna: dict) -> None:
    cd = sna["community_detection"]
    kc = sna["core_extraction"]
    top_c = cd["top_communities"][:10]

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 4.6))
    c_labels = [translate_comm_label(c["community_id"], c["name"]) for c in top_c][::-1]
    c_sizes = [c["size"] for c in top_c][::-1]
    b0 = axes[0].barh(c_labels, c_sizes, color="#0284c7", height=0.68)
    axes[0].set_title(f"Top 10 Louvain Communities (Modularity Q = {cd['modularity_Q']:.4f})", fontweight="bold")
    axes[0].set_xlabel("Number of :Person Nodes")
    axes[0].set_xlim(0, max(c_sizes) * 1.15)
    axes[0].grid(axis="x", ls="--", alpha=0.35)
    for b, v in zip(b0, c_sizes):
        axes[0].text(v + max(c_sizes) * 0.015, b.get_y() + b.get_height() / 2, str(v), va="center", fontweight="bold", fontsize=8.8)

    kc_items = sorted((int(k), int(v)) for k, v in kc["kcore_distribution"].items() if int(k) > 0)
    ks = [k for k, _ in kc_items]
    vs = [v for _, v in kc_items]
    k_max = kc["max_k_core"]
    core_n = kc["innermost_core_size"]
    cols = ["#dc2626" if k == k_max else "#ea580c" for k in ks]
    axes[1].bar([str(k) for k in ks], vs, color=cols, width=0.72)
    axes[1].set_yscale("log")
    axes[1].set_title(f"k-Core Shell Decomposition (k_max = {k_max}, {core_n} Core Nodes)", fontweight="bold")
    axes[1].set_xlabel("Coreness Shell Index $k$")
    axes[1].set_ylabel("Number of :Person Nodes (log scale)")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    if len(ks) > 18:
        for lbl_i, tick in enumerate(axes[1].xaxis.get_ticklabels()):
            if ks[lbl_i] not in (1, 3, 5, 7, 10, 13, 16, 19, 22, 25, k_max):
                tick.set_visible(False)
    axes[1].annotate(
        f"Innermost Core\n(k = {k_max}: {core_n} nodes)",
        xy=(len(ks) - 1, vs[-1]),
        xytext=(max(2, len(ks) - 11), max(vs) * 0.25),
        arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.4),
        color="#dc2626",
        fontweight="bold",
        fontsize=9.5,
    )

    fig.tight_layout()
    save_both(fig, "sna_communities_kcore_en.png")


def plot_expanded_benchmarks(ev600: dict, rag200: list[dict]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(14.4, 4.4))

    # Panel A: ViGov-EventBench-600
    fp = ev600["full_pipeline"]
    sp = fp["splits"]
    abl = ev600["ablations"]
    a_labels = [
        "Full 600\n(All)",
        f"Human Gold\n(n={ev600['human_gold_78_only']['n_sentences']})",
        f"Unseen Test\n(n={sp['doc:test']['n']})",
        f"Non-Gov\n(n={sp['dom:non_gov_press']['n']})",
        f"Loopholes\n(n={sp['comp:Loophole']['n']})",
        "w/o Title-\nCoref",
        "w/o\nGazetteer",
    ]
    a_vals = [
        fp["event_detection"]["F1"] * 100,
        ev600["human_gold_78_only"]["event_detection"]["F1"] * 100,
        sp["doc:test"]["F1"] * 100,
        sp["dom:non_gov_press"]["F1"] * 100,
        sp["comp:Loophole"]["F1"] * 100,
        abl["wo_appositive_title_coref"]["F1"] * 100,
        abl["wo_gazetteer"]["F1"] * 100,
    ]
    a_cols = ["#2563eb", "#0284c7", "#059669", "#0d9488", "#7c3aed", "#ea580c", "#dc2626"]
    b0 = axes[0].bar(a_labels, a_vals, color=a_cols, width=0.58)
    axes[0].set_ylim(0, 114)
    axes[0].set_ylabel("Event Detection F1 (%)")
    axes[0].set_title("A. ViGov-EventBench-600: Generalization & Ablation (F1 %)", fontweight="bold")
    axes[0].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b0, a_vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=8.8)

    # Panel B: ViGov-GraphRAG-200
    x_names = ["Vector-Only\n(Top-5)", "Hybrid w/o\nRouters/Guards", "Graph-Only\n(w/o Vectors)", "Full Hybrid\nGraphRAG"]
    r5 = [r["Recall_at_5"] * 100 for r in rag200]
    rsub = [r["Subgraph_Recall"] * 100 for r in rag200]
    grd = [r["Guardrail_Abstention_Acc"] * 100 for r in rag200]
    x = np.arange(len(x_names))
    w = 0.26
    br1 = axes[1].bar(x - w, r5, w, label="Strict R@5 (160)", color="#2563eb")
    br2 = axes[1].bar(x, rsub, w, label="Subgraph Recall (160)", color="#059669")
    br3 = axes[1].bar(x + w, grd, w, label="Guardrail Acc. (40)", color="#7c3aed")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(x_names)
    axes[1].set_ylim(0, 122)
    axes[1].set_ylabel("Score (%)")
    axes[1].set_title("B. ViGov-GraphRAG-200: Blind 4-Architecture Evaluation", fontweight="bold")
    axes[1].legend(loc="upper center", ncol=3, fontsize=8.5)
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for grp in (br1, br2, br3):
        for b in grp:
            v = b.get_height()
            axes[1].text(b.get_x() + b.get_width() / 2, v + 1.8, f"{v:.1f}", ha="center", fontweight="bold", fontsize=8.0)

    fig.tight_layout()
    save_both(fig, "expanded_benchmarks_en.png")


def plot_temporal_evolution(soctemp: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.4))

    # Panel A: Yearly Governance Event Regimes (2022-2026)
    years = ["2022", "2023", "2024", "2025", "2026"]
    ev_yr = soctemp["temporal_yearly_events_only"]
    s_appts = [ev_yr[y]["rel_counts"]["BO_NHIEM"] + ev_yr[y]["rel_counts"]["DIEU_DONG"] for y in years]
    s_dir = [ev_yr[y]["rel_counts"]["CHI_DAO"] for y in years]
    s_coord = [ev_yr[y]["rel_counts"]["PHOI_HOP"] + ev_yr[y]["rel_counts"]["BAO_CAO_DE_XUAT"] for y in years]
    s_disc = [ev_yr[y]["rel_counts"]["KY_LUAT"] + ev_yr[y]["rel_counts"]["MIEN_NHIEM"] for y in years]

    x = np.arange(len(years))
    axes[0].plot(x, s_dir, "-o", lw=2.2, ms=6, color="#2563eb", label="Directives (CHI_DAO)")
    axes[0].plot(x, s_appts, "-s", lw=2.2, ms=6, color="#ea580c", label="Appts. & Transfers")
    axes[0].plot(x, s_coord, "-^", lw=2.2, ms=6, color="#059669", label="Coord. & Proposals")
    axes[0].plot(x, s_disc, "-D", lw=2.2, ms=5.5, color="#dc2626", label="Discipline & Dismissal")
    axes[0].axvline(2.0, color="#64748b", ls="--", lw=1.0, alpha=0.8)
    axes[0].axvline(3.0, color="#7c3aed", ls="--", lw=1.0, alpha=0.8)
    axes[0].text(2.04, 1340, "2024\nTransition", fontsize=7.8, color="#475569", va="top")
    axes[0].text(3.04, 1340, "Jul 2025\nMerger", fontsize=7.8, color="#6d28d9", va="top")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(years)
    axes[0].set_ylim(0, 1520)
    axes[0].set_ylabel("Dated Event Count")
    axes[0].set_title("A. Governance Event Regimes (2022–2026)", fontweight="bold")
    axes[0].legend(loc="upper left", fontsize=7.6, frameon=True, framealpha=0.9)
    axes[0].grid(axis="y", ls="--", alpha=0.35)

    # Panel B: 4-Era Topology (Modularity Q, Clustering C, and Active Scale N)
    era_keys = ["E1_2021_2023", "E2_2024", "E3_2025_H1", "E4_2025H2_2026"]
    era_lbls = ["E1\n2021–23", "E2\n2024", "E3\nH1 2025", "E4\nH2 25–26"]
    eras = soctemp["temporal_eras"]
    q_vals = [eras[k]["Q"] for k in era_keys]
    c_vals = [eras[k]["C_gcc"] for k in era_keys]
    n_vals = [eras[k]["N"] / 1000.0 for k in era_keys]

    xe = np.arange(len(era_keys))
    ax_b2 = axes[1].twinx()
    bars_n = ax_b2.bar(xe, n_vals, width=0.45, color="#cbd5e1", alpha=0.55, label="Active Officials (k)")
    l1 = axes[1].plot(xe, q_vals, "-o", lw=2.3, ms=6.5, color="#7c3aed", label="Modularity $Q$")
    l2 = axes[1].plot(xe, c_vals, "-s", lw=2.3, ms=6.0, color="#0284c7", label="Clustering $C$")
    for i, (qv, cv) in enumerate(zip(q_vals, c_vals)):
        axes[1].text(i, qv + 0.015, f"{qv:.3f}", ha="center", fontsize=8.0, fontweight="bold", color="#6d28d9")
        axes[1].text(i, cv - 0.032, f"{cv:.3f}", ha="center", fontsize=8.0, fontweight="bold", color="#0369a1")
    axes[1].set_xticks(xe)
    axes[1].set_xticklabels(era_lbls)
    axes[1].set_ylim(0.28, 0.63)
    ax_b2.set_ylim(0, 6.4)
    axes[1].set_ylabel("Modularity $Q$ / Clustering $C$")
    ax_b2.set_ylabel("Active Officials (thousands)", color="#475569")
    axes[1].set_title("B. 4-Era Topology & Post-Merger $Q$ Surge", fontweight="bold")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    axes[1].set_zorder(ax_b2.get_zorder() + 1)
    axes[1].patch.set_visible(False)
    lines_comb = l1 + l2 + [bars_n]
    axes[1].legend(lines_comb, [h.get_label() for h in lines_comb], loc="upper left", fontsize=7.6, frameon=True, framealpha=0.92)

    # Panel C: Longitudinal PageRank Rank Trajectories (2022-2026 Events-Only)
    leaders = [
        ("per:pham_minh_chinh", "Pham Minh Chinh", "#2563eb", "-o"),
        ("per:to_lam", "To Lam", "#dc2626", "-s"),
        ("per:le_minh_hung", "Le Minh Hung", "#059669", "-^"),
        ("per:tran_thanh_man", "Tran Thanh Man", "#7c3aed", "-D"),
        ("per:nguyen_phu_trong", "Nguyen Phu Trong", "#d97706", "--v"),
        ("per:vuong_dinh_hue", "Vuong Dinh Hue", "#64748b", ":P"),
    ]
    for pid, lbl, col, sty in leaders:
        xs_l, ys_l = [], []
        for idx_y, y in enumerate(years):
            rk = ev_yr[y]["tracked_leaders"][pid]["rank"]
            if rk is not None and rk <= 30:
                xs_l.append(idx_y)
                ys_l.append(rk)
        if xs_l:
            axes[2].plot(xs_l, ys_l, sty, lw=2.0, ms=6.0, color=col, label=lbl)
    axes[2].invert_yaxis()
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(years)
    axes[2].set_yticks([1, 5, 10, 15, 20, 25])
    axes[2].set_ylim(30.0, 0.2)
    axes[2].set_ylabel("Annual Events-Only PageRank Rank")
    axes[2].set_title("C. Leadership Centrality Trajectories (Top-25)", fontweight="bold")
    axes[2].grid(True, ls="--", alpha=0.35)
    axes[2].legend(loc="lower left", fontsize=7.5, ncol=2, frameon=True, framealpha=0.92)

    fig.tight_layout()
    save_both(fig, "sna_temporal_evolution_en.png")


def plot_sociological_structure(soctemp: dict) -> None:
    soc = soctemp["sociological"]
    fig, axes = plt.subplots(1, 3, figsize=(15.2, 4.5))

    # Panel A: Institutional Mixing Matrix (Row-Normalized %) + Krackhardt E-I Index
    sp_order = [
        "Central Party",
        "Central Government",
        "Legislative & State",
        "Defense & Security",
        "Provincial / Local",
    ]
    sp_short = ["Cent. Party", "Cent. Gov.", "Leg./State", "Def./Sec.", "Provincial"]
    mix = soc["institutional_spheres"]["ei_5spheres"]["mixing_matrix"]
    ei_grp = soc["institutional_spheres"]["ei_5spheres"]["by_group"]
    mat = np.zeros((5, 5), dtype=float)
    for i, g1 in enumerate(sp_order):
        row_tot = sum(mix.get(g1, {}).get(g2, 0) for g2 in sp_order)
        for j, g2 in enumerate(sp_order):
            mat[i, j] = 100.0 * mix.get(g1, {}).get(g2, 0) / max(1, row_tot)

    im = axes[0].imshow(mat, cmap="Blues", vmin=0, vmax=52)
    axes[0].set_xticks(range(5))
    axes[0].set_xticklabels(sp_short, rotation=24, ha="right", fontsize=8.4)
    y_lbls = [f"{sh}\n(EI={ei_grp[g]['ei_index']:+.2f})" for sh, g in zip(sp_short, sp_order)]
    axes[0].set_yticks(range(5))
    axes[0].set_yticklabels(y_lbls, fontsize=8.0)
    for i in range(5):
        for j in range(5):
            val = mat[i, j]
            axes[0].text(j, i, f"{val:.1f}%", ha="center", va="center", fontsize=7.8, fontweight="bold", color="white" if val > 28 else "#0f172a")
    axes[0].set_title("A. Institutional Mixing & Krackhardt E–I", fontweight="bold")
    cbar = fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=7.5)

    # Panel B: Borgatti-Everett Core-Periphery Internal Density & Burt Constraint
    cp_tiers = ["Inner Core (k=29)", "Semi-Periphery (10<=k<=28)", "Periphery (k<=9)"]
    cp_lbls = ["Inner Core\n(n=47)", "Semi-Periph.\n(n=293)", "Periphery\n(n=6,061)"]
    dens_vals = [soc["core_periphery"]["block_density_matrix"][t][t]["density_pct"] for t in cp_tiers]
    con_vals = [soc["burt_structural_holes"]["by_core_periphery_tier"][t]["median_constraint"] for t in cp_tiers]
    xc = np.arange(3)
    w = 0.36
    ax_c2 = axes[1].twinx()
    b1 = axes[1].bar(xc - w / 2, dens_vals, w, color="#2563eb", label="Internal Density (%)")
    b2 = ax_c2.bar(xc + w / 2, con_vals, w, color="#ea580c", label="Median Burt Constraint")
    axes[1].set_yscale("log")
    axes[1].set_ylim(0.02, 220)
    ax_c2.set_ylim(0, 0.50)
    axes[1].set_xticks(xc)
    axes[1].set_xticklabels(cp_lbls, fontsize=8.6)
    axes[1].set_ylabel("Intra-Tier Density % (log)", color="#1d4ed8")
    ax_c2.set_ylabel("Median Burt Constraint $C_i$", color="#c2410c")
    axes[1].set_title("B. Core–Periphery Stratification & Constraint", fontweight="bold")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b1, dens_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v * 1.28, f"{v:.2f}%" if v < 1 else f"{v:.1f}%", ha="center", fontsize=8.0, fontweight="bold", color="#1d4ed8")
    for b, v in zip(b2, con_vals):
        ax_c2.text(b.get_x() + b.get_width() / 2, v + 0.014, f"{v:.4f}" if v < 0.05 else f"{v:.3f}", ha="center", fontsize=7.8, fontweight="bold", color="#c2410c")
    axes[1].legend([b1, b2], ["Intra-Tier Density (%)", "Median Burt Constraint"], loc="upper center", fontsize=7.6, frameon=True)

    # Panel C: Gould-Fernandez 5 Brokerage Roles + Cadre Circulation Highlight
    gf = soc["gould_fernandez_brokerage"]
    role_keys = ["liaison", "representative", "gatekeeper", "coordinator", "itinerant"]
    role_lbls = [
        "Liaison\n(A → B → C)",
        "Representative\n(A → A → B)",
        "Gatekeeper\n(A → B → B)",
        "Coordinator\n(A → A → A)",
        "Itinerant\n(A → B → A)",
    ]
    role_pcts = [gf["role_shares_pct"][k] for k in role_keys]
    role_cols = ["#7c3aed", "#2563eb", "#0284c7", "#059669", "#f59e0b"]
    b3 = axes[2].barh(role_lbls[::-1], role_pcts[::-1], color=role_cols[::-1], height=0.62)
    axes[2].set_xlim(0, 44)
    axes[2].set_xlabel("Share of 206,526 Open Directed Triads (%)")
    axes[2].set_title("C. Gould–Fernandez Brokerage Roles", fontweight="bold")
    axes[2].grid(axis="x", ls="--", alpha=0.35)
    for b, v in zip(b3, role_pcts[::-1]):
        axes[2].text(v + 0.8, b.get_y() + b.get_height() / 2, f"{v:.1f}%", va="center", fontweight="bold", fontsize=8.6)
    cc = soc["cadre_circulation"]
    axes[2].text(
        0.97,
        0.06,
        f"Cadre Circulation (Central↔Prov.):\n• All Wiki: {cc['wiki_dual_pct']:.1f}%\n• 29-Core: {cc['core29_dual_pct']:.1f}%\n• Top-50 PR: {cc['top50_pr_dual_pct']:.1f}%",
        transform=axes[2].transAxes,
        ha="right",
        va="bottom",
        fontsize=7.6,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#f8fafc", edgecolor="#94a3b8", lw=0.8),
    )

    fig.tight_layout()
    save_both(fig, "sna_sociological_structure_en.png")


def main() -> None:
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
    sna = json.loads((REPORT / "sna_summary.json").read_text(encoding="utf-8"))
    rob = json.loads((REPORT / "eval_sna_robustness.json").read_text(encoding="utf-8"))
    ev600 = json.loads((REPORT / "eval_event_benchmark_600.json").read_text(encoding="utf-8"))
    rag200 = json.loads((REPORT / "eval_graphrag_200.json").read_text(encoding="utf-8"))
    soctemp = json.loads((REPORT / "eval_sociological_temporal.json").read_text(encoding="utf-8"))

    plot_small_world(sna, rob)
    plot_top_rankings(sna)
    plot_degree_and_relations(sna)
    plot_communities_kcore(sna)
    plot_expanded_benchmarks(ev600, rag200)
    plot_temporal_evolution(soctemp)
    plot_sociological_structure(soctemp)
    print("Generated all 7 English publication figures in:", [str(d) for d in OUT_DIRS])


if __name__ == "__main__":
    main()
