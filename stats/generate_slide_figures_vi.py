# -*- coding: utf-8 -*-
"""Sinh 4 biểu đồ tiếng Việt đồng bộ số liệu mới nhất cho slide MXH_Detai19.pptx:
  1. report/figures/kcore_29_network_vi.png        (Đồ thị lõi 29-Core 47 lãnh đạo cho Slide 17)
  2. report/figures/sna_temporal_evolution_vi.png  (Tiến hóa mạng 2021-2026 cho Slide 18 mới)
  3. report/figures/sna_sociological_structure_vi.png (Xã hội học mạng định lượng cho Slide 19 mới)
  4. report/figures/expanded_benchmarks_vi.png     (Thực nghiệm mở rộng 600 IE & 200 GraphRAG)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
FIG_DIR = REPORT / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def plot_kcore_29_network() -> None:
    nodes_meta = {
        r["id"]: r
        for r in csv.DictReader((ROOT / "data/processed/graph/node_sna_metrics.csv").open(encoding="utf-8"))
    }
    edges = list(csv.DictReader((ROOT / "data/processed/graph/edges.csv").open(encoding="utf-8")))
    G = nx.Graph()
    for e in edges:
        u, v = e["src"], e["dst"]
        if u != v and u in nodes_meta and v in nodes_meta:
            w = int(float(e.get("weight") or 1))
            if G.has_edge(u, v):
                G[u][v]["weight"] += w
            else:
                G.add_edge(u, v, weight=w)

    kc = nx.core_number(G)
    kmax = max(kc.values())
    core_nodes = [u for u, k in kc.items() if k == kmax]
    H = G.subgraph(core_nodes).copy()

    # Kamada-Kawai / unweighted spring layout spreads dense 77.7% core cleanly so labels never collide
    pos = nx.spring_layout(H, k=1.8, iterations=300, seed=7)
    comm_palette = {
        "0": "#1d4ed8",  # Quốc hội
        "1": "#dc2626",  # Chính phủ & Đảng (LMH, TL)
        "2": "#059669",  # QĐ-CA
        "3": "#d97706",  # Đảng & CA (NPT)
        "4": "#0284c7",  # Chính phủ (PMC)
        "5": "#7c3aed",  # TP.HCM
        "6": "#db2777",  # Hà Nội
    }

    prs = {u: float(nodes_meta[u]["pagerank"]) for u in H.nodes()}
    max_pr = max(prs.values())
    sizes = [110 + 1150 * (prs[u] / max_pr) ** 0.72 for u in H.nodes()]
    colors = [comm_palette.get(str(nodes_meta[u]["community_id"]), "#64748b") for u in H.nodes()]

    fig, ax = plt.subplots(figsize=(8.6, 5.4), facecolor="#f8f6f2")
    ax.set_facecolor("#f8f6f2")
    nx.draw_networkx_edges(H, pos, ax=ax, alpha=0.11, width=0.6, edge_color="#64748b")
    nx.draw_networkx_nodes(
        H, pos, ax=ax, node_size=sizes, node_color=colors, edgecolors="white", linewidths=1.1, alpha=0.95
    )

    # Place labels for top 10 leaders with iterative bounding-box repulsion so ZERO labels overlap
    top_lbl = sorted(H.nodes(), key=lambda u: -prs[u])[:10]
    lbl_pos = {u: np.array([pos[u][0], pos[u][1] + 0.085], dtype=float) for u in top_lbl}
    for _ in range(120):
        for i, u1 in enumerate(top_lbl):
            for u2 in top_lbl[i + 1:]:
                dx = lbl_pos[u1][0] - lbl_pos[u2][0]
                dy = lbl_pos[u1][1] - lbl_pos[u2][1]
                if abs(dx) < 0.36 and abs(dy) < 0.14:
                    push_y = 0.014 if dy >= 0 else -0.014
                    push_x = 0.010 if dx >= 0 else -0.010
                    lbl_pos[u1][0] += push_x
                    lbl_pos[u2][0] -= push_x
                    lbl_pos[u1][1] += push_y
                    lbl_pos[u2][1] -= push_y

    for u in top_lbl:
        nx_x, nx_y = pos[u]
        lx, ly = lbl_pos[u]
        nm = nodes_meta[u]["raw_name"]
        ax.annotate(
            nm,
            xy=(nx_x, nx_y),
            xytext=(lx, ly),
            fontsize=8.2,
            fontweight="bold",
            ha="center",
            va="center",
            color="#0f172a",
            arrowprops=dict(arrowstyle="-", color="#94a3b8", lw=0.7, shrinkA=4, shrinkB=4),
            bbox=dict(boxstyle="round,pad=0.20", facecolor="white", edgecolor="#cbd5e1", alpha=0.94, lw=0.7),
        )
    xs_all = [p[0] for p in pos.values()] + [p[0] for p in lbl_pos.values()]
    ys_all = [p[1] for p in pos.values()] + [p[1] for p in lbl_pos.values()]
    ax.set_xlim(min(xs_all) - 0.25, max(xs_all) + 0.25)
    ax.set_ylim(min(ys_all) - 0.30, max(ys_all) + 0.20)

    # Compact legend for top Louvain communities present in 29-Core
    from matplotlib.lines import Line2D
    legend_items = [
        Line2D([0], [0], marker="o", color="w", label="C0: Quốc hội", markerfacecolor="#1d4ed8", markersize=7.5),
        Line2D([0], [0], marker="o", color="w", label="C1: CP & Bộ ngành (TL/LMH)", markerfacecolor="#dc2626", markersize=7.5),
        Line2D([0], [0], marker="o", color="w", label="C4: Chính phủ (PMC)", markerfacecolor="#0284c7", markersize=7.5),
        Line2D([0], [0], marker="o", color="w", label="C2/C3: Đảng TW & QĐ–CA", markerfacecolor="#059669", markersize=7.5),
        Line2D([0], [0], marker="o", color="w", label="Cụm khác", markerfacecolor="#7c3aed", markersize=7.5),
    ]
    ax.legend(handles=legend_items, loc="lower left", fontsize=7.6, frameon=True, facecolor="white", framealpha=0.92, ncol=2)
    ax.set_title(
        f"Lõi 29-Core: {H.number_of_nodes()} lãnh đạo trung tâm · {H.number_of_edges()} cạnh nội lõi (mật độ 77,71%)",
        fontsize=10.5,
        fontweight="bold",
        color="#0f172a",
        pad=8,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "kcore_29_network_vi.png", dpi=220, bbox_inches="tight", facecolor="#f8f6f2")
    plt.close(fig)


def plot_temporal_evolution_vi(soctemp: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15.4, 4.6), facecolor="white")

    years = ["2022", "2023", "2024", "2025", "2026"]
    ev_yr = soctemp["temporal_yearly_events_only"]
    s_appts = [ev_yr[y]["rel_counts"]["BO_NHIEM"] + ev_yr[y]["rel_counts"]["DIEU_DONG"] for y in years]
    s_dir = [ev_yr[y]["rel_counts"]["CHI_DAO"] for y in years]
    s_coord = [ev_yr[y]["rel_counts"]["PHOI_HOP"] + ev_yr[y]["rel_counts"]["BAO_CAO_DE_XUAT"] for y in years]
    s_disc = [ev_yr[y]["rel_counts"]["KY_LUAT"] + ev_yr[y]["rel_counts"]["MIEN_NHIEM"] for y in years]

    x = np.arange(len(years))
    axes[0].plot(x, s_dir, "-o", lw=2.3, ms=6, color="#1e4db7", label="Chỉ đạo (CHI_DAO)")
    axes[0].plot(x, s_appts, "-s", lw=2.3, ms=6, color="#c87e51", label="Bổ nhiệm & Điều động")
    axes[0].plot(x, s_coord, "-^", lw=2.3, ms=6, color="#059669", label="Phối hợp & Đề xuất")
    axes[0].plot(x, s_disc, "-D", lw=2.3, ms=5.5, color="#dc2626", label="Kỷ luật & Miễn nhiệm")
    axes[0].axvline(2.0, color="#64748b", ls="--", lw=1.0, alpha=0.8)
    axes[0].axvline(3.0, color="#7c3aed", ls="--", lw=1.0, alpha=0.8)
    axes[0].text(2.05, 1380, "Chuyển giao\n2024", fontsize=7.8, color="#475569", va="top")
    axes[0].text(3.05, 1380, "Sáp nhập\n7/2025", fontsize=7.8, color="#6d28d9", va="top")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(years)
    axes[0].set_ylim(0, 1520)
    axes[0].set_ylabel("Số sự kiện có mốc ngày")
    axes[0].set_title("A. Nhịp điệu sự kiện quản trị (2022–2026)", fontweight="bold")
    axes[0].legend(loc="upper left", fontsize=7.8, frameon=True, framealpha=0.92)
    axes[0].grid(axis="y", ls="--", alpha=0.35)

    era_keys = ["E1_2021_2023", "E2_2024", "E3_2025_H1", "E4_2025H2_2026"]
    era_lbls = ["GĐ 1\n2021–23", "GĐ 2\n2024", "GĐ 3\nH1/2025", "GĐ 4\nH2/25–26"]
    eras = soctemp["temporal_eras"]
    q_vals = [eras[k]["Q"] for k in era_keys]
    c_vals = [eras[k]["C_gcc"] for k in era_keys]
    n_vals = [eras[k]["N"] / 1000.0 for k in era_keys]

    xe = np.arange(len(era_keys))
    ax_b2 = axes[1].twinx()
    bars_n = ax_b2.bar(xe, n_vals, width=0.45, color="#cbd5e1", alpha=0.55, label="Số nút hoạt động (nghìn)")
    l1 = axes[1].plot(xe, q_vals, "-o", lw=2.4, ms=6.5, color="#7c3aed", label="Modularity Q")
    l2 = axes[1].plot(xe, c_vals, "-s", lw=2.4, ms=6.0, color="#1e4db7", label="Hệ số phân cụm C")
    for i, (qv, cv) in enumerate(zip(q_vals, c_vals)):
        axes[1].text(i, qv + 0.015, f"{qv:.3f}", ha="center", fontsize=8.2, fontweight="bold", color="#6d28d9")
        axes[1].text(i, cv - 0.032, f"{cv:.3f}", ha="center", fontsize=8.2, fontweight="bold", color="#1e4db7")
    axes[1].set_xticks(xe)
    axes[1].set_xticklabels(era_lbls)
    axes[1].set_ylim(0.28, 0.63)
    ax_b2.set_ylim(0, 6.4)
    axes[1].set_ylabel("Modularity Q / Phân cụm C")
    ax_b2.set_ylabel("Số chính trị gia hoạt động (nghìn)", color="#475569")
    axes[1].set_title("B. 4 giai đoạn thể chế & Bước nhảy Q hậu 7/2025", fontweight="bold")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    axes[1].set_zorder(ax_b2.get_zorder() + 1)
    axes[1].patch.set_visible(False)
    lines_comb = l1 + l2 + [bars_n]
    axes[1].legend(lines_comb, [h.get_label() for h in lines_comb], loc="upper left", fontsize=7.6, frameon=True, framealpha=0.92)

    leaders = [
        ("per:pham_minh_chinh", "Phạm Minh Chính", "#1e4db7", "-o"),
        ("per:to_lam", "Tô Lâm", "#dc2626", "-s"),
        ("per:le_minh_hung", "Lê Minh Hưng", "#059669", "-^"),
        ("per:tran_thanh_man", "Trần Thanh Mẫn", "#7c3aed", "-D"),
        ("per:nguyen_phu_trong", "Nguyễn Phú Trọng", "#d97706", "--v"),
        ("per:vuong_dinh_hue", "Vương Đình Huệ", "#64748b", ":P"),
    ]
    for pid, lbl, col, sty in leaders:
        xs_l, ys_l = [], []
        for idx_y, y in enumerate(years):
            rk = ev_yr[y]["tracked_leaders"][pid]["rank"]
            if rk is not None and rk <= 30:
                xs_l.append(idx_y)
                ys_l.append(rk)
        if xs_l:
            axes[2].plot(xs_l, ys_l, sty, lw=2.1, ms=6.2, color=col, label=lbl)
    axes[2].invert_yaxis()
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(years)
    axes[2].set_yticks([1, 5, 10, 15, 20, 25])
    axes[2].set_ylim(30.5, 0.2)
    axes[2].set_ylabel("Thứ hạng PageRank theo năm (Events-Only)")
    axes[2].set_title("C. Quỹ đạo xếp hạng lãnh đạo chủ chốt (Top-25)", fontweight="bold")
    axes[2].grid(True, ls="--", alpha=0.35)
    axes[2].legend(loc="lower left", fontsize=7.4, ncol=2, frameon=True, framealpha=0.94)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_temporal_evolution_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_sociological_structure_vi(soctemp: dict) -> None:
    soc = soctemp["sociological"]
    fig, axes = plt.subplots(1, 3, figsize=(15.4, 4.6), facecolor="white")

    sp_order = [
        "Central Party",
        "Central Government",
        "Legislative & State",
        "Defense & Security",
        "Provincial / Local",
    ]
    sp_short = ["Đảng TW", "CP & Bộ", "QH & CTN", "QĐ & CA", "Địa phương"]
    mix = soc["institutional_spheres"]["ei_5spheres"]["mixing_matrix"]
    ei_grp = soc["institutional_spheres"]["ei_5spheres"]["by_group"]
    mat = np.zeros((5, 5), dtype=float)
    for i, g1 in enumerate(sp_order):
        row_tot = sum(mix.get(g1, {}).get(g2, 0) for g2 in sp_order)
        for j, g2 in enumerate(sp_order):
            mat[i, j] = 100.0 * mix.get(g1, {}).get(g2, 0) / max(1, row_tot)

    im = axes[0].imshow(mat, cmap="Blues", vmin=0, vmax=52)
    axes[0].set_xticks(range(5))
    axes[0].set_xticklabels(sp_short, rotation=22, ha="right", fontsize=8.4)
    y_lbls = [f"{sh}\n(EI={ei_grp[g]['ei_index']:+.2f})" for sh, g in zip(sp_short, sp_order)]
    axes[0].set_yticks(range(5))
    axes[0].set_yticklabels(y_lbls, fontsize=8.0)
    for i in range(5):
        for j in range(5):
            val = mat[i, j]
            axes[0].text(
                j, i, f"{val:.1f}%", ha="center", va="center", fontsize=7.8, fontweight="bold",
                color="white" if val > 28 else "#0f172a"
            )
    axes[0].set_title("A. Giao thoa 5 khối & Chỉ số Krackhardt E–I", fontweight="bold")
    cbar = fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=7.5)

    cp_tiers = ["Inner Core (k=29)", "Semi-Periphery (10<=k<=28)", "Periphery (k<=9)"]
    cp_lbls = ["Lõi trong\n(k=29, n=47)", "Bán lõi\n(n=293)", "Ngoại vi\n(n=6.061)"]
    dens_vals = [soc["core_periphery"]["block_density_matrix"][t][t]["density_pct"] for t in cp_tiers]
    con_vals = [soc["burt_structural_holes"]["by_core_periphery_tier"][t]["median_constraint"] for t in cp_tiers]
    xc = np.arange(3)
    w = 0.36
    ax_c2 = axes[1].twinx()
    b1 = axes[1].bar(xc - w / 2, dens_vals, w, color="#1e4db7", label="Mật độ nội tầng (%)")
    b2 = ax_c2.bar(xc + w / 2, con_vals, w, color="#c87e51", label="Ràng buộc Burt (trung vị)")
    axes[1].set_yscale("log")
    axes[1].set_ylim(0.02, 230)
    ax_c2.set_ylim(0, 0.50)
    axes[1].set_xticks(xc)
    axes[1].set_xticklabels(cp_lbls, fontsize=8.5)
    axes[1].set_ylabel("Mật độ nội tầng % (log)", color="#1e4db7")
    ax_c2.set_ylabel("Ràng buộc cấu trúc Burt C_i", color="#9a4f25")
    axes[1].set_title("B. Phân tầng Lõi–Ngoại vi & Ràng buộc Burt", fontweight="bold")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b1, dens_vals):
        axes[1].text(
            b.get_x() + b.get_width() / 2, v * 1.28,
            f"{v:.2f}%" if v < 1 else f"{v:.1f}%", ha="center", fontsize=8.0, fontweight="bold", color="#1e4db7"
        )
    for b, v in zip(b2, con_vals):
        ax_c2.text(
            b.get_x() + b.get_width() / 2, v + 0.014,
            f"{v:.4f}" if v < 0.05 else f"{v:.3f}", ha="center", fontsize=7.9, fontweight="bold", color="#9a4f25"
        )
    axes[1].legend([b1, b2], ["Mật độ nội tầng (%)", "Ràng buộc Burt (trung vị)"], loc="upper center", fontsize=7.6, frameon=True)

    gf = soc["gould_fernandez_brokerage"]
    role_keys = ["liaison", "representative", "gatekeeper", "coordinator", "itinerant"]
    role_lbls = [
        "Liaison (Liên kết)\n(A → B → C)",
        "Representative\n(A → A → B)",
        "Gatekeeper\n(A → B → B)",
        "Coordinator\n(A → A → A)",
        "Itinerant\n(A → B → A)",
    ]
    role_pcts = [gf["role_shares_pct"][k] for k in role_keys]
    role_cols = ["#7c3aed", "#1e4db7", "#0284c7", "#059669", "#d97706"]
    b3 = axes[2].barh(role_lbls[::-1], role_pcts[::-1], color=role_cols[::-1], height=0.62)
    axes[2].set_xlim(0, 44)
    axes[2].set_xlabel("Tỷ trọng trên 206.526 bộ ba có hướng mở (%)")
    axes[2].set_title("C. 5 vai trò môi giới Gould–Fernandez", fontweight="bold")
    axes[2].grid(axis="x", ls="--", alpha=0.35)
    for b, v in zip(b3, role_pcts[::-1]):
        axes[2].text(v + 0.8, b.get_y() + b.get_height() / 2, f"{v:.1f}%", va="center", fontweight="bold", fontsize=8.6)
    cc = soc["cadre_circulation"]
    axes[2].text(
        0.97,
        0.06,
        f"Luân chuyển cán bộ (TW ↔ ĐP):\n• Toàn tập Wiki: {cc['wiki_dual_pct']:.1f}%\n• Lõi 29-Core: {cc['core29_dual_pct']:.1f}%\n• Top-50 PageRank: {cc['top50_pr_dual_pct']:.1f}%",
        transform=axes[2].transAxes,
        ha="right",
        va="bottom",
        fontsize=7.6,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#f8fafc", edgecolor="#94a3b8", lw=0.8),
    )

    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_sociological_structure_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_expanded_benchmarks_vi(ev600: dict, rag200: list[dict]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(15.0, 4.7), facecolor="white")

    fp = ev600["full_pipeline"]
    sp = fp["splits"]
    abl = ev600["ablations"]
    a_labels = [
        "Toàn bộ\n(600 câu)",
        f"Human-Gold\n({ev600['human_gold_78_only']['n_sentences']} câu)",
        f"Test độc lập\n({sp['doc:test']['n']} câu)",
        f"Báo ngoài CP\n({sp['dom:non_gov_press']['n']} câu)",
        f"Câu phức\n({sp['comp:Loophole']['n']} câu)",
        "Bỏ Title-\nCoref",
        "Bỏ\nGazetteer",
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
    a_cols = ["#1e4db7", "#0284c7", "#059669", "#0d9488", "#7c3aed", "#d97706", "#dc2626"]
    b0 = axes[0].bar(a_labels, a_vals, color=a_cols, width=0.58)
    axes[0].set_ylim(0, 115)
    axes[0].set_ylabel("Event Detection F1 (%)")
    axes[0].set_title("A. ViGov-EventBench-600: Tổng quát hóa & Ablation (F1 %)", fontweight="bold")
    axes[0].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b0, a_vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=8.8)

    x_names = ["Vector-Only\n(Top-5)", "Hybrid bỏ\nRouter/Guard", "Graph-Only\n(bỏ Vector)", "Full Hybrid\nGraphRAG"]
    r5 = [r["Recall_at_5"] * 100 for r in rag200]
    evid = [r["Evidence_Coverage"] * 100 for r in rag200]
    grd = [r["Guardrail_Abstention_Acc"] * 100 for r in rag200]
    x = np.arange(len(x_names))
    w = 0.26
    br1 = axes[1].bar(x - w, r5, w, label="Strict R@5 (160)", color="#1e4db7")
    br2 = axes[1].bar(x, evid, w, label="Phủ bằng chứng (160)", color="#059669")
    br3 = axes[1].bar(x + w, grd, w, label="Chặn Guardrail (40)", color="#7c3aed")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(x_names)
    axes[1].set_ylim(0, 122)
    axes[1].set_ylabel("Tỷ lệ (%)")
    axes[1].set_title("B. ViGov-GraphRAG-200: Đối chuẩn mù nhãn (200 Truy vấn)", fontweight="bold")
    axes[1].legend(loc="upper center", ncol=3, fontsize=8.4)
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for grp in (br1, br2, br3):
        for b in grp:
            v = b.get_height()
            axes[1].text(b.get_x() + b.get_width() / 2, v + 1.8, f"{v:.1f}", ha="center", fontweight="bold", fontsize=8.1)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "expanded_benchmarks_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_small_world_vi(sna: dict, rob: dict) -> None:
    sw = sna["small_world_entity"]
    er = rob["er_mc"]
    dp = rob["dp_mc"]
    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.2), facecolor="white")

    l_labels = ["Đồ thị thực\n($G_u$)", "ER MC\n($n = 30$)", "Maslov–Sneppen\nDP ($n = 30$)"]
    l_vals = [sw["L"], er["L"]["mean"], dp["L"]["mean"]]
    l_errs = [0.0, er["L"]["sd"], dp["L"]["sd"]]
    b0 = axes[0].bar(l_labels, l_vals, yerr=l_errs, capsize=4, width=0.52, color=["#1e4db7", "#94a3b8", "#7c3aed"])
    axes[0].set_ylabel("Đường đi ngắn nhất TB $L$ (bước)")
    axes[0].set_title("A. Khoảng cách trung bình $L$ (GCC)", fontweight="bold")
    axes[0].set_ylim(0, max(l_vals) * 1.22)
    axes[0].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b0, l_vals):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 0.12, f"{v:.3f}", ha="center", fontweight="bold", fontsize=9.5)

    c_vals = [sw["C"], er["C"]["mean"], dp["C"]["mean"]]
    c_errs = [0.0, er["C"]["sd"], dp["C"]["sd"]]
    ratio_dp = sw["C"] / dp["C"]["mean"]
    b1 = axes[1].bar(l_labels, c_vals, yerr=c_errs, capsize=4, width=0.52, color=["#1e4db7", "#94a3b8", "#7c3aed"])
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Hệ số phân cụm $C$ (thang log)")
    axes[1].set_title(f"B. Hệ số phân cụm $C$ ({ratio_dp:.2f}× chuẩn DP)", fontweight="bold")
    axes[1].set_ylim(5e-4, 1.4)
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for b, v in zip(b1, c_vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v * 1.32, f"{v:.4f}", ha="center", fontweight="bold", fontsize=9.5)

    s_labels = [f"ER Lý thuyết\n({sw['sigma_theory']:.1f})", "ER MC\n($n = 30$)", "Maslov–Sneppen\nDP ($n = 30$)", "Ngưỡng\nngẫu nhiên"]
    s_vals = [sw["sigma_theory"], er["sigma"]["mean"], dp["sigma"]["mean"], 1.0]
    s_errs = [0.0, er["sigma"]["sd"], dp["sigma"]["sd"], 0.0]
    b2 = axes[2].bar(s_labels, s_vals, yerr=s_errs, capsize=4, width=0.54, color=["#0284c7", "#1e4db7", "#7c3aed", "#dc2626"])
    axes[2].set_yscale("log")
    axes[2].axhline(1.0, color="#dc2626", ls="--", lw=1.2)
    axes[2].set_ylabel("Chỉ số Thế giới nhỏ $\\sigma$ (log)")
    axes[2].set_title("C. Chỉ số Thế giới nhỏ $\\sigma$ ($\\gg 1$)", fontweight="bold")
    axes[2].set_ylim(0.5, max(s_vals) * 3.0)
    axes[2].grid(axis="y", ls="--", alpha=0.35)
    for idx, (b, v) in enumerate(zip(b2, s_vals)):
        lbl = f"{v:.2f}\n(±{dp['sigma']['sd']:.2f})" if idx == 2 else (f"{v:.2f}" if idx == 3 else f"{v:.1f}")
        axes[2].text(b.get_x() + b.get_width() / 2, v * 1.28, lbl, ha="center", fontweight="bold", fontsize=9)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_small_world_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_top_rankings_vi(sna: dict) -> None:
    tr = sna["top_rankings"]
    fig, axes = plt.subplots(2, 2, figsize=(14.0, 8.0), facecolor="white")
    panels = [
        (axes[0, 0], tr["person_pagerank"][:10], "pagerank", "Top 10 Lãnh đạo theo PageRank", "Điểm PageRank", "#1e4db7", "{:.4f}"),
        (axes[0, 1], tr["person_betweenness"][:10], "betweenness", "Top 10 Cầu nối (Betweenness)", "Độ trung gian Betweenness", "#7c3aed", "{:.4f}"),
        (axes[1, 0], tr["person_out_degree"][:10], "out_degree", "Top 10 Bậc ra (Chỉ đạo / Bổ nhiệm)", "Bậc ra có hướng (Out-Degree)", "#ea580c", "{:d}"),
        (axes[1, 1], tr["person_in_degree"][:10], "in_degree", "Top 10 Bậc vào (Tiếp nhận tác động)", "Bậc vào có hướng (In-Degree)", "#059669", "{:d}"),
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
    fig.savefig(FIG_DIR / "sna_top_rankings_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_degree_and_relations_vi() -> None:
    from collections import Counter
    edges = list(csv.DictReader((ROOT / "data/processed/graph/edges.csv").open(encoding="utf-8")))
    sna_rows = list(csv.DictReader((ROOT / "data/processed/graph/node_sna_metrics.csv").open(encoding="utf-8")))

    deg_c = Counter(int(r["degree"]) for r in sna_rows if int(r["degree"]) > 0)
    in_c = Counter(int(r["in_degree"]) for r in sna_rows if int(r["in_degree"]) > 0)
    out_c = Counter(int(r["out_degree"]) for r in sna_rows if int(r["out_degree"]) > 0)
    rel_c = Counter(e["rel"] for e in edges)

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 5.1), facecolor="white")
    axes[0].loglog(*zip(*sorted(deg_c.items())), "o", ms=5, alpha=0.82, color="#1e4db7", label="Bậc vô hướng đơn (Degree)")
    axes[0].loglog(*zip(*sorted(in_c.items())), "^", ms=4.2, alpha=0.72, color="#059669", label="Bậc vào có hướng (In-Degree)")
    axes[0].loglog(*zip(*sorted(out_c.items())), "s", ms=4.2, alpha=0.72, color="#ea580c", label="Bậc ra có hướng (Out-Degree)")
    axes[0].set_title("Phân phối bậc đuôi dài (Thang Log–Log)", fontweight="bold")
    axes[0].set_xlabel("Bậc $k$ (thang log)")
    axes[0].set_ylabel("Số lượng nút :Person (thang log)")
    axes[0].grid(True, which="both", ls=":", alpha=0.4)
    axes[0].legend(fontsize=9)

    ks, vs = zip(*rel_c.most_common())
    bars = axes[1].barh(ks[::-1], vs[::-1], color="#2563eb", height=0.72)
    axes[1].set_title(f"Phân bố {len(edges):,} cạnh trên đủ {len(rel_c)} loại quan hệ", fontweight="bold")
    axes[1].set_xlabel("Số lượng cạnh (:Person ↔ :Person)")
    axes[1].set_xlim(0, max(vs) * 1.16)
    axes[1].grid(axis="x", ls="--", alpha=0.35)
    for b, v in zip(bars, vs[::-1]):
        axes[1].text(v + max(vs) * 0.012, b.get_y() + b.get_height() / 2, f"{v:,}", va="center", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_degree_distribution_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_communities_kcore_vi(sna: dict) -> None:
    cd = sna["community_detection"]
    kc = sna["core_extraction"]
    top_c = cd["top_communities"][:10]

    def _short_vi(cid: int, vi_name: str) -> str:
        base, sep, paren = vi_name.partition("(")
        hub1 = paren.rstrip(")").split(",")[0].strip() if sep else ""
        s = base.strip().replace("Chính phủ & Bộ ngành", "CP & Bộ ngành").replace("Đảng & Nhà nước TW", "Đảng & NN TW").replace("Thành phố Hồ Chí Minh", "TP.HCM")
        parts = s.split(" + ")
        if len(parts) > 2:
            s = " + ".join(parts[:2])
        if hub1 and len(s) + len(hub1) <= 36:
            return f"C{cid}: {s} ({hub1})"
        return f"C{cid}: {s}"

    fig, axes = plt.subplots(1, 2, figsize=(14.4, 4.7), facecolor="white")
    c_labels = [_short_vi(c["community_id"], c["name"]) for c in top_c][::-1]
    c_sizes = [c["size"] for c in top_c][::-1]
    b0 = axes[0].barh(c_labels, c_sizes, color="#0284c7", height=0.68)
    axes[0].set_title(f"Top 10 Cộng đồng Louvain (Modularity Q = {cd['modularity_Q']:.4f})", fontweight="bold")
    axes[0].set_xlabel("Số lượng nút :Person")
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
    axes[1].set_title(f"Phân rã vỏ lõi k-Core (k_max = {k_max}, {core_n} lãnh đạo lõi)", fontweight="bold")
    axes[1].set_xlabel("Bậc lõi k (k-Core shell)")
    axes[1].set_ylabel("Số lượng nút :Person (thang log)")
    axes[1].grid(axis="y", ls="--", alpha=0.35)
    for lbl_i, tick in enumerate(axes[1].xaxis.get_ticklabels()):
        if ks[lbl_i] not in (1, 3, 5, 7, 10, 13, 16, 19, 22, 25, k_max):
            tick.set_visible(False)
    axes[1].annotate(
        f"Lõi sâu nhất\n(k = {k_max}: {core_n} người)",
        xy=(len(ks) - 1, vs[-1]),
        xytext=(max(2, len(ks) - 11), max(vs) * 0.25),
        arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.4),
        color="#dc2626",
        fontweight="bold",
        fontsize=9.5,
    )

    fig.tight_layout()
    fig.savefig(FIG_DIR / "sna_communities_kcore_vi.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
    sna = json.loads((REPORT / "sna_summary.json").read_text(encoding="utf-8"))
    rob = json.loads((REPORT / "eval_sna_robustness.json").read_text(encoding="utf-8"))
    ev600 = json.loads((REPORT / "eval_event_benchmark_600.json").read_text(encoding="utf-8"))
    rag200 = json.loads((REPORT / "eval_graphrag_200.json").read_text(encoding="utf-8"))
    soctemp = json.loads((REPORT / "eval_sociological_temporal.json").read_text(encoding="utf-8"))

    plot_kcore_29_network()
    plot_small_world_vi(sna, rob)
    plot_top_rankings_vi(sna)
    plot_degree_and_relations_vi()
    plot_communities_kcore_vi(sna)
    plot_temporal_evolution_vi(soctemp)
    plot_sociological_structure_vi(soctemp)
    plot_expanded_benchmarks_vi(ev600, rag200)
    print("Generated all 8 Vietnamese publication & slide figures in", FIG_DIR)


if __name__ == "__main__":
    main()
