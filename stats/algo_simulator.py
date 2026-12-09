"""Bộ mô phỏng từng bước (Step-by-Step Simulator) cho 5 thuật toán Đồ thị SNA trên dữ liệu thật (:Person).

Hỗ trợ 5 thuật toán cốt lõi của Đề tài 19:
  1. bfs         : Duyệt theo chiều rộng (BFS) & Tìm đường đi ngắn nhất (Minh họa Small-World L ≈ 3.05)
  2. pagerank    : Thuật toán lặp lũy thừa PageRank (Power Iteration, tùy chỉnh damping factor d)
  3. kcore       : Phân rã Hạt nhân k-Core ("Bóc vỏ củ hành" từ rìa vào lõi trung tâm)
  4. louvain     : Phát hiện Cộng đồng Louvain (Tối ưu hóa Modularity Q qua từng pha gộp nút)
  5. betweenness : Độ trung gian Cầu nối Betweenness Centrality (Cộng dồn đường đi ngắn nhất Brandes)
"""
from __future__ import annotations

import random
from collections import Counter, defaultdict, deque
from typing import Any

import networkx as nx

PALETTE = [
    "#2563eb", "#059669", "#d97706", "#7c3aed", "#dc2626",
    "#0891b2", "#db2777", "#4f46e5", "#16a34a", "#ea580c",
]


def _pick_representative_subgraph(
    U: nx.Graph,
    person_props: dict[str, dict],
    center_id: str | None = None,
    target_size: int = 36,
    include_periphery: bool = False,
) -> nx.Graph:
    """Trích tiểu đồ thị liên thông thực tế (16–120 nút :Person) đủ gọn để quan sát từng bước mượt mà trên Graph Nexus."""
    target_size = max(16, min(120, int(target_size)))
    if include_periphery:
        # Chọn trộn các nút lõi + trung gian + rìa để k-Core bóc được nhiều lớp vỏ đẹp
        by_k = defaultdict(list)
        for pid, p in person_props.items():
            if pid in U:
                by_k[int(p.get("k_core") or 1)].append(pid)
        chosen: list[str] = []
        # Lấy 10 lãnh đạo lõi đầu bảng làm hạt nhân
        top_core = sorted(U.nodes(), key=lambda x: person_props.get(x, {}).get("pagerank", 0.0), reverse=True)[:10]
        chosen.extend(top_core)
        chosen_set = set(chosen)
        # Mở rộng lấy các láng giềng có bậc đa dạng (cả bậc thấp và trung bình) để thấy rõ vỏ k=1,2,3...
        frontier = list(chosen)
        rng = random.Random(42)
        while len(chosen_set) < target_size and frontier:
            cur = frontier.pop(0)
            nbs = [n for n in U.neighbors(cur) if n not in chosen_set]
            # Sắp xếp ưu tiên trộn bậc thấp & bậc vừa
            nbs.sort(key=lambda n: U.degree(n))
            picks = nbs[:2] + nbs[-1:]
            rng.shuffle(picks)
            for nb in picks:
                if nb not in chosen_set and len(chosen_set) < target_size:
                    chosen_set.add(nb)
                    frontier.append(nb)
        sub = U.subgraph(chosen_set).copy()
        if not nx.is_connected(sub):
            sub = sub.subgraph(max(nx.connected_components(sub), key=len)).copy()
        return sub

    # Chọn theo 3-4 cộng đồng tiêu biểu hoặc quanh nút trung tâm
    if center_id and center_id in U:
        chosen_set = {center_id}
        q = deque([center_id])
        while q and len(chosen_set) < target_size:
            u = q.popleft()
            nbs = sorted(U.neighbors(u), key=lambda x: person_props.get(x, {}).get("pagerank", 0.0), reverse=True)
            for v in nbs[:8]:
                if v not in chosen_set:
                    chosen_set.add(v)
                    q.append(v)
                    if len(chosen_set) >= target_size:
                        break
        return U.subgraph(chosen_set).copy()

    # Mặc định: lấy Top hubs từ 4 cộng đồng lớn nhất (C0 Chính phủ, C8 Quốc hội, C9 Đảng TW, C2 TP.HCM)
    chosen_set: set[str] = set()
    comm_buckets = defaultdict(list)
    for pid, p in person_props.items():
        if pid in U:
            comm_buckets[int(p.get("community_id", -1))].append(pid)
    top_comms = sorted((c for c in comm_buckets if c >= 0), key=lambda c: len(comm_buckets[c]), reverse=True)[:4]
    per_c = max(6, target_size // max(1, len(top_comms)))
    for cid in top_comms:
        members = sorted(comm_buckets[cid], key=lambda x: person_props.get(x, {}).get("pagerank", 0.0), reverse=True)
        chosen_set.update(members[:per_c])
    sub = U.subgraph(chosen_set).copy()
    if not nx.is_connected(sub):
        sub = sub.subgraph(max(nx.connected_components(sub), key=len)).copy()
    return sub


def _serialize_base_graph(sub: nx.Graph, person_props: dict[str, dict], pair_edges_mem: dict | None = None) -> tuple[list[dict], list[dict]]:
    nodes = []
    for nid in sub.nodes():
        p = person_props.get(nid, {})
        nodes.append({
            "id": nid,
            "name": p.get("name", nid),
            "chuc_vu": p.get("chuc_vu", ""),
            "co_quan": p.get("co_quan", ""),
            "community_id": int(p.get("community_id", -1)),
            "degree": sub.degree(nid),
        })
    edges = []
    for u, v in sub.edges():
        eid = f"{u}__{v}" if u < v else f"{v}__{u}"
        rel_lbl = ""
        if pair_edges_mem:
            clist = pair_edges_mem.get((u, v), [])
            if clist:
                rel_lbl = clist[0].get("rel", "")
        edges.append({"id": eid, "source": u, "target": v, "rel": rel_lbl})
    return nodes, edges


def _edge_id(u: str, v: str) -> str:
    return f"{u}__{v}" if u < v else f"{v}__{u}"


PATH_COLORS = ["#059669", "#7c3aed", "#db2777", "#0891b2", "#ea580c", "#16a34a", "#4f46e5", "#dc2626"]


def simulate_bfs(
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    source_id: str,
    target_id: str,
    subgraph_size: int = 36,
    target_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Mô phỏng duyệt loang BFS theo từng lớp khoảng cách & tìm đường đi ngắn nhất từ 1 nguồn tới 1 hoặc NHIỀU đích."""
    if source_id not in U:
        source_id = "per:pham_minh_chinh" if "per:pham_minh_chinh" in U else next(iter(U.nodes()))

    # Chuẩn hóa danh sách đích (hỗ trợ 1 đến 8 chính trị gia đích cùng lúc)
    raw_targets: list[str] = []
    if target_ids:
        for tid in target_ids:
            if tid in U and tid != source_id and tid not in raw_targets:
                raw_targets.append(tid)
    if not raw_targets and target_id in U and target_id != source_id:
        raw_targets.append(target_id)
    if not raw_targets:
        dists_all = nx.single_source_shortest_path_length(U, source_id, cutoff=4)
        cands = [n for n, d in dists_all.items() if d == 3][:2] or [n for n, d in dists_all.items() if d == 2][:2]
        raw_targets = cands if cands else [next(n for n in U.nodes() if n != source_id)]
    raw_targets = raw_targets[:8]

    # Tìm đường đi ngắn nhất cho từng đích trên toàn mạng lưới U
    paths_by_target: dict[str, list[str]] = {}
    all_sp_nodes: set[str] = {source_id}
    for tid in raw_targets:
        try:
            sp = nx.shortest_path(U, source_id, tid)
        except nx.NetworkXNoPath:
            sp = [source_id]
        paths_by_target[tid] = sp
        all_sp_nodes.update(sp)
        all_sp_nodes.add(tid)

    # Dựng tiểu đồ thị chứa toàn bộ đường đi ngắn nhất tới tất cả các đích + láng giềng xung quanh để thấy sóng BFS
    chosen = set(all_sp_nodes)
    q = deque(all_sp_nodes)
    bfs_cap = max(len(chosen) + 8, min(100, int(subgraph_size)))
    while q and len(chosen) < bfs_cap:
        u = q.popleft()
        nbs = sorted(U.neighbors(u), key=lambda x: person_props.get(x, {}).get("pagerank", 0.0), reverse=True)
        for v in nbs[:7]:
            if v not in chosen:
                chosen.add(v)
                q.append(v)
                if len(chosen) >= bfs_cap:
                    break

    sub = U.subgraph(chosen).copy()
    nodes, edges = _serialize_base_graph(sub, person_props, pair_edges_mem)

    # Tính lại đường đi ngắn nhất chính xác trên sub cho từng đích
    sub_paths: dict[str, list[str]] = {}
    max_d_to_targets = 1
    for tid in raw_targets:
        try:
            sp = nx.shortest_path(sub, source_id, tid)
        except nx.NetworkXNoPath:
            sp = [source_id]
        sub_paths[tid] = sp
        if len(sp) - 1 > max_d_to_targets:
            max_d_to_targets = len(sp) - 1

    # Chạy BFS theo từng lớp trên sub
    layers: dict[int, list[str]] = defaultdict(list)
    dist = {source_id: 0}
    parent_edge: dict[str, str] = {}
    layers[0].append(source_id)
    queue = deque([source_id])

    while queue:
        u = queue.popleft()
        if dist[u] >= max_d_to_targets + 1:
            continue
        for v in sub.neighbors(u):
            if v not in dist:
                dist[v] = dist[u] + 1
                parent_edge[v] = _edge_id(u, v)
                layers[dist[v]].append(v)
                queue.append(v)

    target_set = set(raw_targets)
    s_name = person_props[source_id]["name"]
    steps = []
    visited: set[str] = set()
    visited_edges: set[str] = set()
    found_targets: set[str] = set()

    for layer_idx in sorted(layers.keys()):
        if layer_idx > max_d_to_targets:
            break
        frontier = set(layers[layer_idx])
        for v in frontier:
            if v in parent_edge:
                visited_edges.add(parent_edge[v])
        newly_found = [t for t in raw_targets if t in frontier]
        found_targets.update(newly_found)

        node_states = {}
        for nid in sub.nodes():
            if nid == source_id:
                node_states[nid] = {"color": "#d97706", "size": 44, "opacity": 1.0, "badge": "Nguồn (d=0)"}
            elif nid in target_set and nid in frontier:
                node_states[nid] = {"color": "#dc2626", "size": 42, "opacity": 1.0, "badge": f"ĐÍCH! (d={layer_idx})"}
            elif nid in target_set and nid in found_targets:
                node_states[nid] = {"color": "#dc2626", "size": 38, "opacity": 1.0, "badge": f"Đích (d={dist.get(nid, '?')})"}
            elif nid in target_set:
                node_states[nid] = {"color": "#f43f5e", "size": 36, "opacity": 0.95, "badge": "Đích"}
            elif nid in frontier:
                node_states[nid] = {"color": "#2563eb", "size": 32, "opacity": 1.0, "badge": f"Lớp d={layer_idx}"}
            elif nid in visited:
                node_states[nid] = {"color": "#93c5fd", "size": 26, "opacity": 0.9, "badge": "Đã thăm"}
            else:
                node_states[nid] = {"color": "#cbd5e1", "size": 21, "opacity": 0.4, "badge": ""}

        edge_states = {}
        for e in edges:
            if e["id"] in visited_edges:
                edge_states[e["id"]] = {"color": "#3b82f6", "width": 2.4, "opacity": 0.9}
            else:
                edge_states[e["id"]] = {"color": "#cbd5e1", "width": 1.0, "opacity": 0.22}

        visited.update(frontier)
        newly_names = ", ".join(person_props[t]["name"] for t in newly_found)
        all_found = len(found_targets) == len(raw_targets)

        steps.append({
            "step": len(steps),
            "title": (
                f"Khởi tạo BFS tại nguồn {s_name} → Tìm tới {len(raw_targets)} đích"
                if layer_idx == 0
                else (
                    f"Lớp d = {layer_idx}: Chạm đích {newly_names} ({len(found_targets)}/{len(raw_targets)} đích)"
                    if newly_found
                    else f"Lớp d = {layer_idx}: Mở rộng {len(frontier)} nút láng giềng mới"
                )
            ),
            "description": (
                f"Đặt d({s_name}) = 0, bắt đầu duyệt loang theo từng lớp khoảng cách để tìm đường đi ngắn nhất tới {len(raw_targets)} chính trị gia đích."
                if layer_idx == 0
                else (
                    f"Đã chạm {newly_names} tại khoảng cách d = {layer_idx} bước. Tổng nút đã thăm: {len(visited)}/{sub.number_of_nodes()}."
                    if newly_found
                    else f"Duyệt đồng thời {len(frontier)} chính trị gia cách {s_name} đúng {layer_idx} bước. Tổng nút đã thăm: {len(visited)}/{sub.number_of_nodes()}."
                )
            ),
            "metrics": {
                "Khoảng cách hiện tại (d)": layer_idx,
                "Đích đã chạm": f"{len(found_targets)} / {len(raw_targets)}",
                "Nút mới trong lớp": len(frontier),
                "Tổng nút đã thăm": f"{len(visited)} / {sub.number_of_nodes()}",
            },
            "node_states": node_states,
            "edge_states": edge_states,
            "table": [
                {
                    "Cột 1": person_props[n]["name"] + (" ★ ĐÍCH" if n in target_set else ""),
                    "Cột 2": f"d = {layer_idx}",
                    "Cột 3": person_props[n].get("co_quan") or person_props[n].get("chuc_vu") or "Person",
                }
                for n in sorted(frontier, key=lambda x: (0 if x in target_set else 1, -sub.degree(x)))[:10]
            ],
        })
        if all_found:
            break

    # Bước cuối: Tô sáng tất cả các đường đi ngắn nhất tới mọi đích với bảng màu phân biệt
    edge_color_map: dict[str, str] = {}
    node_hop_map: dict[str, int] = {source_id: 0}
    node_color_map: dict[str, str] = {source_id: "#d97706"}
    all_path_nodes: set[str] = {source_id}
    path_summaries: list[str] = []
    valid_lens: list[int] = []

    for t_idx, tid in enumerate(raw_targets):
        sp = sub_paths[tid]
        p_col = PATH_COLORS[t_idx % len(PATH_COLORS)]
        if len(sp) > 1:
            valid_lens.append(len(sp) - 1)
            for i in range(len(sp) - 1):
                eid = _edge_id(sp[i], sp[i + 1])
                edge_color_map.setdefault(eid, p_col)
            for hop_i, nid in enumerate(sp):
                all_path_nodes.add(nid)
                if nid != source_id and nid not in target_set:
                    node_hop_map[nid] = min(node_hop_map.get(nid, 99), hop_i)
                    node_color_map.setdefault(nid, p_col)
            node_color_map[tid] = "#dc2626"
            node_hop_map[tid] = len(sp) - 1
            path_summaries.append(f"{person_props[tid]['name']} ({len(sp)-1} bước)")
        else:
            path_summaries.append(f"{person_props[tid]['name']} (không nối)")

    final_ns = {}
    for nid in sub.nodes():
        if nid == source_id:
            final_ns[nid] = {"color": "#d97706", "size": 44, "opacity": 1.0, "badge": "Nguồn (0)"}
        elif nid in target_set:
            d_t = node_hop_map.get(nid)
            final_ns[nid] = {
                "color": "#dc2626",
                "size": 43,
                "opacity": 1.0,
                "badge": f"Đích ({d_t} bước)" if d_t is not None else "Không nối",
            }
        elif nid in all_path_nodes:
            final_ns[nid] = {
                "color": node_color_map.get(nid, "#059669"),
                "size": 36,
                "opacity": 1.0,
                "badge": f"Hop {node_hop_map.get(nid, 1)}",
            }
        else:
            final_ns[nid] = {"color": "#cbd5e1", "size": 20, "opacity": 0.25, "badge": ""}

    final_es = {}
    for e in edges:
        if e["id"] in edge_color_map:
            final_es[e["id"]] = {"color": edge_color_map[e["id"]], "width": 4.8, "opacity": 1.0}
        else:
            final_es[e["id"]] = {"color": "#cbd5e1", "width": 0.9, "opacity": 0.16}

    avg_len = round(sum(valid_lens) / len(valid_lens), 2) if valid_lens else 0
    if len(raw_targets) == 1:
        sp0 = sub_paths[raw_targets[0]]
        final_desc = (
            f"Chuỗi kết nối ngắn nhất: {' → '.join(person_props[n]['name'] for n in sp0)}. "
            f"Minh họa tính chất Thế giới nhỏ (Small-World): toàn mạng 2.485 người chỉ cần trung bình L = 3.05 bước."
        )
        final_table = [
            {"Cột 1": f"Bước {i}", "Cột 2": person_props[n]["name"], "Cột 3": person_props[n].get("chuc_vu") or person_props[n].get("co_quan") or ""}
            for i, n in enumerate(sp0)
        ]
        table_headers = ["Bước / Thực thể", "Chính trị gia", "Chức vụ / Cơ quan"]
    else:
        final_desc = (
            f"Đã truy ngược đồng thời {len(valid_lens)}/{len(raw_targets)} đường đi ngắn nhất từ {s_name}: "
            f"{' · '.join(path_summaries)}. Độ dài trung bình: {avg_len} bước (so với L = 3.05 toàn mạng)."
        )
        final_table = [
            {
                "Cột 1": person_props[tid]["name"],
                "Cột 2": f"{len(sub_paths[tid]) - 1} bước" if len(sub_paths[tid]) > 1 else "Không có",
                "Cột 3": " → ".join(person_props[n]["name"] for n in sub_paths[tid]) if len(sub_paths[tid]) > 1 else "Khác thành phần",
            }
            for tid in raw_targets
        ]
        table_headers = ["Chính trị gia đích", "Khoảng cách", "Đường đi ngắn nhất"]

    steps.append({
        "step": len(steps),
        "title": (
            f"Kết quả: Đường đi ngắn nhất tới {len(raw_targets)} đích (TB {avg_len} bước)"
            if len(raw_targets) > 1
            else f"Kết quả: Đường đi ngắn nhất ({valid_lens[0] if valid_lens else 0} bước)"
        ),
        "description": final_desc,
        "metrics": {
            "Số đích đã tìm": f"{len(valid_lens)} / {len(raw_targets)}",
            "Độ dài TB / Ngắn nhất": f"{avg_len} / {min(valid_lens) if valid_lens else 0} bước",
            "Đường dài nhất": f"{max(valid_lens) if valid_lens else 0} bước",
            "L trung bình toàn mạng": "3.05 bước",
        },
        "node_states": final_ns,
        "edge_states": final_es,
        "table": final_table,
    })

    return {
        "algorithm": "bfs",
        "title": (
            f"BFS & Đường đi ngắn nhất đa đích ({s_name} → {len(raw_targets)} người)"
            if len(raw_targets) > 1
            else "BFS & Tìm Đường đi ngắn nhất (Shortest Path)"
        ),
        "formula": "d(v) = d(u) + 1  khi duyệt theo lớp FIFO;   L = 1/[N(N-1)] · Σ d(i, j)",
        "table_headers": table_headers,
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
    }


def simulate_pagerank(
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    damping: float = 0.85,
    subgraph_size: int = 34,
) -> dict[str, Any]:
    """Mô phỏng từng vòng lặp Power Iteration của PageRank cho thấy điểm số & kích thước nút hội tụ."""
    damping = max(0.50, min(0.95, float(damping)))
    sub = _pick_representative_subgraph(U, person_props, target_size=subgraph_size)
    nodes, edges = _serialize_base_graph(sub, person_props, pair_edges_mem)
    N = sub.number_of_nodes()
    pr = {n: 1.0 / N for n in sub.nodes()}
    steps = []

    def make_step(it: int, delta: float):
        max_pr = max(pr.values()) or 1e-9
        min_pr = min(pr.values())
        ranked = sorted(pr.items(), key=lambda x: x[1], reverse=True)
        top5 = {nid for nid, _ in ranked[:5]}

        ns = {}
        for nid, val in pr.items():
            ratio = (val - min_pr) / (max_pr - min_pr + 1e-12)
            size = round(20 + ratio * 30, 1)
            color = "#dc2626" if nid == ranked[0][0] and it > 0 else ("#2563eb" if nid in top5 and it > 0 else "#60a5fa")
            ns[nid] = {"color": color, "size": size, "opacity": 1.0, "badge": f"{val:.3f}"}

        es = {e["id"]: {"color": "#94a3b8", "width": 1.5, "opacity": 0.5} for e in edges}
        top1_name = person_props[ranked[0][0]]["name"]
        steps.append({
            "step": it,
            "title": (
                f"Vòng lặp t = 0: Khởi tạo đồng đều PR(u) = 1/{N} = {1.0/N:.4f}"
                if it == 0
                else f"Vòng lặp t = {it}: Cập nhật lan truyền ảnh hưởng (Δ = {delta:.5f})"
            ),
            "description": (
                "Mọi chính trị gia bắt đầu với xác suất dừng chân như nhau. Ở các vòng lặp kế tiếp, xác suất sẽ dồn về các lãnh đạo trung tâm có nhiều kết nối trọng yếu."
                if it == 0
                else f"Sau vòng lặp {it} (hệ số d = {damping}), lãnh đạo dẫn đầu là {top1_name} (PR = {ranked[0][1]:.4f}). Sai số L1 giảm còn Δ = {delta:.5f}."
            ),
            "metrics": {
                "Vòng lặp (t)": it,
                "Hệ số tắt dần (d)": damping,
                "Sai số hội tụ (Δ L1)": f"{delta:.6f}",
                "Dẫn đầu hiện tại": f"{top1_name} ({ranked[0][1]:.4f})",
            },
            "node_states": ns,
            "edge_states": es,
            "table": [
                {"Cột 1": f"#{i}", "Cột 2": person_props[nid]["name"], "Cột 3": f"PR = {val:.5f} (bậc {sub.degree(nid)})"}
                for i, (nid, val) in enumerate(ranked[:10], 1)
            ],
        })

    make_step(0, 1.0)
    for it in range(1, 13):
        new_pr = {}
        for u in sub.nodes():
            s = sum(pr[v] / sub.degree(v) for v in sub.neighbors(u) if sub.degree(v) > 0)
            new_pr[u] = (1.0 - damping) / N + damping * s
        delta = sum(abs(new_pr[u] - pr[u]) for u in sub.nodes())
        pr = new_pr
        make_step(it, delta)
        if delta < 1e-4 and it >= 6:
            break

    return {
        "algorithm": "pagerank",
        "title": "Mô phỏng Thuật toán Lặp PageRank (Power Iteration)",
        "formula": f"PR^(t+1)(u) = (1 - {damping})/N + {damping} · Σ [ PR^(t)(v) / deg(v) ]",
        "table_headers": ["Hạng", "Chính trị gia", "Điểm PageRank & Bậc"],
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
    }


def simulate_kcore(
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    subgraph_size: int = 42,
) -> dict[str, Any]:
    """Mô phỏng bóc vỏ từng lớp k-Core Decomposition từ ngoài rìa vào lõi trung tâm."""
    sub = _pick_representative_subgraph(U, person_props, target_size=subgraph_size, include_periphery=True)
    nodes, edges = _serialize_base_graph(sub, person_props, pair_edges_mem)
    core_nums = nx.core_number(sub)
    max_k = max(core_nums.values()) if core_nums else 1
    unique_ks = sorted(set(core_nums.values()))

    steps = []
    # Bước 0: Toàn bộ đồ thị trước khi bóc vỏ
    ns0 = {n: {"color": "#3b82f6", "size": 26 + min(14, sub.degree(n)), "opacity": 1.0, "badge": f"deg={sub.degree(n)}"} for n in sub.nodes()}
    es0 = {e["id"]: {"color": "#94a3b8", "width": 1.4, "opacity": 0.65} for e in edges}
    steps.append({
        "step": 0,
        "title": f"Khởi đầu: Đồ thị nguyên vẹn ({sub.number_of_nodes()} nút, k_max = {max_k})",
        "description": "Thuật toán k-Core sẽ lần lượt loại bỏ các nút có bậc còn lại nhỏ hơn k để bóc từng lớp vỏ ngoài rìa, giữ lại lõi hạt nhân gắn kết chặt nhất.",
        "metrics": {
            "Ngưỡng k hiện tại": 0,
            "Số nút còn trong lõi": sub.number_of_nodes(),
            "Số nút đã bóc": 0,
            "k_max của tiểu đồ thị": max_k,
        },
        "node_states": ns0,
        "edge_states": es0,
        "table": [
            {"Cột 1": f"k = {k}", "Cột 2": f"{sum(1 for v in core_nums.values() if v == k)} nút", "Cột 3": "Lớp vỏ" if k < max_k else "★ Lõi sâu nhất"}
            for k in unique_ks
        ],
    })

    for k in unique_ks:
        peeled_now = {n for n, ck in core_nums.items() if ck == k}
        peeled_prev = {n for n, ck in core_nums.items() if ck < k}
        remaining = {n for n, ck in core_nums.items() if ck >= k}
        is_final = k == max_k

        ns = {}
        for nid in sub.nodes():
            if is_final and nid in remaining:
                ns[nid] = {"color": "#dc2626", "size": 38, "opacity": 1.0, "badge": f"Lõi k={max_k}"}
            elif nid in peeled_now and not is_final:
                ns[nid] = {"color": "#f59e0b", "size": 24, "opacity": 0.85, "badge": f"Bóc (k={k})"}
            elif nid in peeled_prev:
                ns[nid] = {"color": "#cbd5e1", "size": 18, "opacity": 0.22, "badge": ""}
            else:
                ns[nid] = {"color": "#2563eb", "size": 30, "opacity": 1.0, "badge": f"≥{k+1}"}

        active_set = remaining if is_final else (remaining - peeled_now)
        es = {}
        for e in edges:
            if e["source"] in active_set and e["target"] in active_set:
                es[e["id"]] = {"color": "#dc2626" if is_final else "#2563eb", "width": 2.4 if is_final else 1.6, "opacity": 0.9}
            else:
                es[e["id"]] = {"color": "#cbd5e1", "width": 0.8, "opacity": 0.14}

        steps.append({
            "step": len(steps),
            "title": (
                f"Hội tụ: Lõi Hạt nhân sâu nhất k_max = {max_k} ({len(remaining)} lãnh đạo)"
                if is_final
                else f"Bóc lớp vỏ k = {k}: Loại {len(peeled_now)} nút có bậc còn lại ≤ {k}"
            ),
            "description": (
                f"Không thể bóc tiếp! {len(remaining)} chính trị gia còn lại đều liên kết với ít nhất {max_k} người khác ngay trong nhóm lõi này."
                if is_final
                else f"Tô cam {len(peeled_now)} nút thuộc vỏ k={k} vừa bị loại khỏi lõi; còn lại {len(remaining) - len(peeled_now)} nút lõi sâu hơn."
            ),
            "metrics": {
                "Lớp vỏ k đang xét": k,
                "Nút thuộc vỏ này": len(peeled_now),
                "Nút còn trong lõi": len(remaining) if is_final else len(remaining) - len(peeled_now),
                "Trạng thái": "★ Đã tìm thấy Hạt nhân!" if is_final else "Đang bóc vỏ...",
            },
            "node_states": ns,
            "edge_states": es,
            "table": [
                {"Cột 1": person_props[n]["name"], "Cột 2": f"k-Core = {core_nums[n]}", "Cột 3": person_props[n].get("chuc_vu") or person_props[n].get("co_quan") or ""}
                for n in sorted(remaining if is_final else peeled_now, key=lambda x: person_props.get(x, {}).get("pagerank", 0.0), reverse=True)[:10]
            ],
        })

    return {
        "algorithm": "kcore",
        "title": "Mô phỏng Phân rã Hạt nhân k-Core (Bóc vỏ tìm Lõi trung tâm)",
        "formula": "k-Core = tiểu đồ thị cực đại H ⊆ G sao cho ∀ v ∈ H : deg_H(v) ≥ k",
        "table_headers": ["Chính trị gia / Tầng", "Giá trị k-Core", "Chức vụ / Cơ quan"],
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
    }


def simulate_louvain(
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    subgraph_size: int = 36,
) -> dict[str, Any]:
    """Mô phỏng từng pha tối ưu hóa Modularity Q của thuật toán Louvain."""
    sub = _pick_representative_subgraph(U, person_props, target_size=subgraph_size)
    nodes, edges = _serialize_base_graph(sub, person_props, pair_edges_mem)
    node_list = sorted(sub.nodes())
    m = sub.number_of_edges() or 1

    # Bắt đầu: mỗi nút là 1 cộng đồng riêng
    comm = {u: idx for idx, u in enumerate(node_list)}
    steps = []

    def calc_q(cmap: dict[str, int]) -> float:
        groups = defaultdict(set)
        for u, c in cmap.items():
            groups[c].add(u)
        return float(nx.community.modularity(sub, list(groups.values())))

    def snapshot(title: str, desc: str, cmap: dict[str, int], moved: int):
        groups = defaultdict(list)
        for u, c in cmap.items():
            groups[c].append(u)
        sorted_g = sorted(groups.values(), key=len, reverse=True)
        color_by_node = {}
        cid_by_node = {}
        for g_idx, members in enumerate(sorted_g):
            col = PALETTE[g_idx % len(PALETTE)]
            for u in members:
                color_by_node[u] = col
                cid_by_node[u] = g_idx
        q_val = calc_q(cmap)

        ns = {
            u: {"color": color_by_node[u], "size": 24 + min(18, sub.degree(u) * 1.1), "opacity": 1.0, "badge": f"C{cid_by_node[u]}"}
            for u in sub.nodes()
        }
        es = {}
        for e in edges:
            same = cid_by_node[e["source"]] == cid_by_node[e["target"]]
            es[e["id"]] = {
                "color": color_by_node[e["source"]] if same else "#cbd5e1",
                "width": 2.0 if same else 1.0,
                "opacity": 0.8 if same else 0.3,
            }
        steps.append({
            "step": len(steps),
            "title": title,
            "description": desc,
            "metrics": {
                "Modularity Q": f"{q_val:.4f}",
                "Số cộng đồng hiện tại": len(sorted_g),
                "Số nút vừa chuyển cụm": moved,
                "Cụm lớn nhất": f"{len(sorted_g[0])} nút",
            },
            "node_states": ns,
            "edge_states": es,
            "table": [
                {
                    "Cột 1": f"Cụm C{gi}",
                    "Cột 2": f"{len(ms)} nút",
                    "Cột 3": ", ".join(person_props[u]["name"] for u in sorted(ms, key=lambda x: sub.degree(x), reverse=True)[:3]),
                }
                for gi, ms in enumerate(sorted_g[:8])
            ],
        })

    snapshot(
        f"Khởi tạo (Pass 0): Mỗi chính trị gia là 1 cộng đồng riêng ({len(node_list)} cụm)",
        "Ban đầu chưa có nút nào gộp nhóm nên Modularity Q ≤ 0. Ở mỗi lượt quét, từng nút sẽ di chuyển sang cộng đồng của láng giềng nếu làm tăng ΔQ > 0.",
        comm,
        0,
    )

    # Mô phỏng Phase 1 Louvain (chia thành các đợt nhỏ để nhìn thấy sự hội tụ Q dần dần)
    rng = random.Random(42)
    order = list(node_list)
    for pass_num in range(1, 7):
        rng.shuffle(order)
        moved_total = 0
        chunk_size = max(6, len(order) // 2)
        for c_start in range(0, len(order), chunk_size):
            moved_chunk = 0
            for u in order[c_start : c_start + chunk_size]:
                cur_c = comm[u]
                best_c = cur_c
                best_q = calc_q(comm)
                cand_comms = {comm[v] for v in sub.neighbors(u)}
                for cand in cand_comms:
                    if cand == cur_c:
                        continue
                    comm[u] = cand
                    q_try = calc_q(comm)
                    if q_try > best_q + 1e-6:
                        best_q = q_try
                        best_c = cand
                comm[u] = best_c
                if best_c != cur_c:
                    moved_chunk += 1
                    moved_total += 1
            if moved_chunk > 0:
                snapshot(
                    f"Lượt {pass_num} (Đợt {c_start // chunk_size + 1}): Gộp {moved_chunk} nút tối ưu ΔQ > 0",
                    f"Các nút có liên kết dày chuyển về chung màu cộng đồng; các cạnh nội cụm được tô đậm, cạnh liên cụm làm mờ.",
                    comm,
                    moved_chunk,
                )
        if moved_total == 0:
            break

    # Chốt bằng kết quả Louvain chuẩn của NetworkX để đảm bảo hội tụ tối ưu nhất
    final_comms = sorted(nx.community.louvain_communities(sub, seed=42), key=len, reverse=True)
    final_map = {u: idx for idx, members in enumerate(final_comms) for u in members}
    snapshot(
        f"Hội tụ Louvain: {len(final_comms)} cộng đồng tối ưu (Q = {calc_q(final_map):.4f})",
        "Không còn nước đi nào làm tăng Modularity Q. Các khối chính trị gia (Chính phủ, Quốc hội, Đảng TW, Địa phương) đã tách cụm rõ nét.",
        final_map,
        0,
    )

    return {
        "algorithm": "louvain",
        "title": "Mô phỏng Phát hiện Cộng đồng Louvain (Tối ưu Modularity Q)",
        "formula": "Q = (1 / 2m) · Σ [ A_ij - (k_i · k_j) / 2m ] · δ(c_i, c_j)",
        "table_headers": ["Cộng đồng", "Số nút", "Lãnh đạo đại diện (Hubs)"],
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
    }


def simulate_betweenness(
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    subgraph_size: int = 34,
) -> dict[str, Any]:
    """Mô phỏng cơ chế cộng dồn điểm Cầu nối Betweenness Centrality (Brandes) qua từng cặp nguồn-đích."""
    sub = _pick_representative_subgraph(U, person_props, target_size=subgraph_size)
    nodes, edges = _serialize_base_graph(sub, person_props, pair_edges_mem)
    exact_bw = nx.betweenness_centrality(sub, normalized=True)

    # Chọn 8 cặp (s, t) ở xa nhau (d >= 2) để minh họa rõ đường đi ngắn nhất đi qua các "cầu nối"
    node_list = sorted(sub.nodes(), key=lambda x: sub.degree(x))
    pairs: list[tuple[str, str, list[str]]] = []
    used = set()
    for s in node_list:
        for t in reversed(node_list):
            if s == t or (s, t) in used or (t, s) in used:
                continue
            sp = nx.shortest_path(sub, s, t)
            if len(sp) >= 3:
                pairs.append((s, t, sp))
                used.add((s, t))
                break
        if len(pairs) >= 7:
            break

    accum = Counter()
    steps = []
    for idx, (s, t, sp) in enumerate(pairs, 1):
        mids = sp[1:-1]
        for m in mids:
            accum[m] += 1
        sp_edges = {_edge_id(sp[i], sp[i + 1]) for i in range(len(sp) - 1)}
        max_acc = max(accum.values()) if accum else 1

        ns = {}
        for nid in sub.nodes():
            c_val = accum[nid]
            if nid in (s, t):
                ns[nid] = {"color": "#0891b2", "size": 34, "opacity": 1.0, "badge": "Đầu mút"}
            elif nid in mids:
                ns[nid] = {"color": "#7c3aed", "size": 38 + min(12, c_val * 3), "opacity": 1.0, "badge": f"Cầu nối (+1 = {c_val})"}
            elif c_val > 0:
                ns[nid] = {"color": "#a78bfa", "size": 26 + round(14 * c_val / max_acc, 1), "opacity": 0.9, "badge": f"qua {c_val} lần"}
            else:
                ns[nid] = {"color": "#cbd5e1", "size": 20, "opacity": 0.35, "badge": ""}

        es = {
            e["id"]: {"color": "#7c3aed", "width": 4.2, "opacity": 1.0} if e["id"] in sp_edges else {"color": "#cbd5e1", "width": 1.0, "opacity": 0.2}
            for e in edges
        }
        path_txt = " → ".join(person_props[n]["name"] for n in sp)
        steps.append({
            "step": idx - 1,
            "title": f"Mẫu cặp #{idx}: Đường đi ngắn nhất {person_props[s]['name']} → {person_props[t]['name']}",
            "description": f"Đường đi: {path_txt}. Cộng thêm +1 lượt đi qua cho các nút cầu nối trung gian: {', '.join(person_props[m]['name'] for m in mids)}.",
            "metrics": {
                "Cặp đường đi đang xét": f"#{idx} / {len(pairs)}",
                "Độ dài đường đi": f"{len(sp) - 1} bước",
                "Nút cầu nối trung gian": ", ".join(person_props[m]["name"] for m in mids),
                "Cầu nối dẫn đầu": f"{person_props[accum.most_common(1)[0][0]]['name']} ({accum.most_common(1)[0][1]} lượt)",
            },
            "node_states": ns,
            "edge_states": es,
            "table": [
                {"Cột 1": f"#{r}", "Cột 2": person_props[n]["name"], "Cột 3": f"{cnt} lượt mẫu (BW thật: {exact_bw[n]:.4f})"}
                for r, (n, cnt) in enumerate(accum.most_common(8), 1)
            ],
        })

    # Bước chốt: Hiển thị kết quả Betweenness chính xác trên toàn bộ mọi cặp (s, t) của tiểu đồ thị
    ranked_bw = sorted(exact_bw.items(), key=lambda x: x[1], reverse=True)
    max_bw = ranked_bw[0][1] or 1e-9
    ns_final = {}
    for nid, val in exact_bw.items():
        ratio = val / max_bw
        ns_final[nid] = {
            "color": "#7c3aed" if ratio >= 0.45 else ("#a78bfa" if ratio >= 0.15 else "#cbd5e1"),
            "size": round(20 + ratio * 32, 1),
            "opacity": 1.0 if ratio >= 0.1 else 0.55,
            "badge": f"{val:.3f}" if val > 0.005 else "",
        }
    es_final = {e["id"]: {"color": "#94a3b8", "width": 1.3, "opacity": 0.4} for e in edges}
    steps.append({
        "step": len(steps),
        "title": "Tổng hợp toàn cục (Brandes): Điểm Betweenness trên mọi cặp (s, t)",
        "description": f"Tổng hợp trên toàn bộ {sub.number_of_nodes() * (sub.number_of_nodes()-1) // 2} cặp chính trị gia: các nút màu tím đậm có kích thước lớn nhất chính là những cầu nối chiến lược liên khối.",
        "metrics": {
            "Tổng số cặp đã xét": sub.number_of_nodes() * (sub.number_of_nodes() - 1) // 2,
            "Cầu nối #1": f"{person_props[ranked_bw[0][0]]['name']} ({ranked_bw[0][1]:.4f})",
            "Cầu nối #2": f"{person_props[ranked_bw[1][0]]['name']} ({ranked_bw[1][1]:.4f})",
            "Trạng thái": "Hoàn tất",
        },
        "node_states": ns_final,
        "edge_states": es_final,
        "table": [
            {"Cột 1": f"#{i}", "Cột 2": person_props[n]["name"], "Cột 3": f"Betweenness = {v:.5f}"}
            for i, (n, v) in enumerate(ranked_bw[:10], 1)
        ],
    })

    return {
        "algorithm": "betweenness",
        "title": "Mô phỏng Độ trung gian Cầu nối (Betweenness Centrality)",
        "formula": "C_B(v) = Σ_{s ≠ v ≠ t} [ σ_st(v) / σ_st ]   (tỷ lệ đường đi ngắn nhất đi qua nút v)",
        "table_headers": ["Hạng", "Chính trị gia Cầu nối", "Điểm Betweenness"],
        "nodes": nodes,
        "edges": edges,
        "steps": steps,
    }


def run_simulation(
    algorithm: str,
    U: nx.Graph,
    person_props: dict[str, dict],
    pair_edges_mem: dict,
    source_id: str = "per:pham_minh_chinh",
    target_id: str = "per:phan_van_mai",
    damping: float = 0.85,
    subgraph_size: int = 34,
    target_ids: list[str] | None = None,
) -> dict[str, Any]:
    algo = (algorithm or "bfs").strip().lower()
    if algo == "bfs":
        return simulate_bfs(U, person_props, pair_edges_mem, source_id, target_id, subgraph_size, target_ids=target_ids)
    if algo == "pagerank":
        return simulate_pagerank(U, person_props, pair_edges_mem, damping, subgraph_size)
    if algo == "kcore":
        return simulate_kcore(U, person_props, pair_edges_mem, subgraph_size)
    if algo == "louvain":
        return simulate_louvain(U, person_props, pair_edges_mem, subgraph_size)
    if algo == "betweenness":
        return simulate_betweenness(U, person_props, pair_edges_mem, subgraph_size)
    raise ValueError(f"Thuật toán không hỗ trợ: {algorithm}")
