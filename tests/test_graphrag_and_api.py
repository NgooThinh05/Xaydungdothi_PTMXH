"""Kiểm thử Vector Store, Read-only Cypher Validator và các quy tắc bảo mật của GraphRAG."""
import numpy as np
from rag.graph_rag import validate_readonly_cypher
from rag.vector_store import LocalVectorStore


def test_validate_readonly_cypher():
    ok = validate_readonly_cypher("MATCH (p:Person {id: 'per:pham_minh_chinh'}) RETURN p.name")
    assert ok is not None and "LIMIT 20" in ok

    # Chặn mọi thao tác ghi/xoá
    assert validate_readonly_cypher("MATCH (n) DETACH DELETE n RETURN count(n)") is None
    assert validate_readonly_cypher("CREATE (n:Person {name: 'X'}) RETURN n") is None
    assert validate_readonly_cypher("MATCH (n) SET n.name = 'hack' RETURN n") is None


def test_local_vector_store_cosine(tmp_path):
    store = LocalVectorStore(tmp_path)
    embs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.8, 0.6, 0.0]], dtype=np.float32)
    store.save_collection("test_col", ["a", "b", "c"], ["doc a", "doc b", "doc c"], embs, [{"k": 1}, {"k": 2}, {"k": 3}])
    col = store.load_collection("test_col")
    assert col.count() == 3
    hits = col.query([0.9, 0.1, 0.0], n_results=2)
    assert hits[0]["id"] == "a"
    assert hits[1]["id"] == "c"


def test_all_five_algorithm_simulators():
    import networkx as nx
    from stats.algo_simulator import run_simulation

    G = nx.karate_club_graph()
    U = nx.relabel_nodes(G, {i: f"per:p{i}" for i in G.nodes()})
    props = {n: {"id": n, "name": f"Lãnh đạo {i}", "pagerank": 0.03, "k_core": 2, "community_id": i % 3} for i, n in enumerate(U.nodes())}
    for algo in ("bfs", "pagerank", "kcore", "louvain", "betweenness"):
        res = run_simulation(algo, U, props, {}, source_id="per:p0", target_id="per:p33", subgraph_size=24)
        assert res["algorithm"] == algo
        assert len(res["nodes"]) >= 10
        assert len(res["steps"]) >= 2


def test_cung_chuc_vu_no_overlap_with_ke_nhiem():
    import csv
    from datetime import date
    from pathlib import Path
    from graph.build_graph import find_tenure_overlap, is_multi_seat_role

    # Kiểm tra logic giao thời gian đương nhiệm & chức vụ nhiều ghế
    assert is_multi_seat_role("Thứ trưởng")
    assert is_multi_seat_role("Phó Thủ tướng")
    assert not is_multi_seat_role("Thủ tướng")
    assert not is_multi_seat_role("Bộ trưởng")
    assert find_tenure_overlap(
        [(date(2016, 1, 1), date(2020, 12, 31), 1, 1)],
        [(date(2020, 1, 1), date(2025, 12, 31), 1, 1)],
    ) is None  # Bàn giao cùng năm -> không tính trùng nhiệm kỳ
    ov = find_tenure_overlap(
        [(date(2021, 6, 1), date(2024, 4, 1), 3, 3)],
        [(date(2022, 2, 22), date(2026, 11, 26), 3, 3)],
    )
    assert ov == (date(2022, 2, 22), date(2024, 4, 1))

    # Kiểm tra dữ liệu đồ thị thực tế: 0 cặp trùng giữa KE_NHIEM, CUNG_CHUC_VU và CUNG_CO_QUAN
    edges_path = Path(__file__).resolve().parents[1] / "data" / "processed" / "graph" / "edges.csv"
    rows = list(csv.DictReader(edges_path.open(encoding="utf-8")))
    ke_pairs = {frozenset((r["src"], r["dst"])) for r in rows if r["rel"] == "KE_NHIEM"}
    ccv_rows = [r for r in rows if r["rel"] == "CUNG_CHUC_VU"]
    ccq_rows = [r for r in rows if r["rel"] == "CUNG_CO_QUAN"]
    ccv_pairs = {frozenset((r["src"], r["dst"])) for r in ccv_rows}
    ccq_pairs = {frozenset((r["src"], r["dst"])) for r in ccq_rows}
    assert len(ke_pairs & ccv_pairs) == 0
    assert len(ke_pairs & ccq_pairs) == 0
    assert len(ccv_pairs & ccq_pairs) == 0
    assert len(ccv_rows) > 0 and len(ccq_rows) > 0
    assert all(r.get("start") and r.get("end") and r.get("org_name") for r in ccv_rows)
    assert all(r.get("start") and r.get("end") and r.get("org_name") for r in ccq_rows)
