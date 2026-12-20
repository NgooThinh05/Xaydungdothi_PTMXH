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


def test_event_title_and_two_person_roles(monkeypatch):
    from app.server import (
        _build_event_title,
        _clean_role_text,
        _extract_person_role_in_evidence,
        _resolve_person_role_for_event,
        url_title_cache,
    )

    assert _clean_role_text("evt:adb2b1c7c4f22b0784481bee") == ""
    assert _clean_role_text("Bộ trưởng Bộ Quốc phòng") == "Bộ trưởng Bộ Quốc phòng"

    ev_text = (
        "Cùng dự có các đồng chí Ủy viên Bộ Chính trị: Phó Thủ tướng Chính phủ, "
        "Bộ trưởng Bộ Quốc phòng, Đại tướng Phan Văn Giang; Phó Chủ tịch Thường trực "
        "Quốc hội Đỗ Văn Chiến; Bí thư Trung ương Đảng, Chủ nhiệm Tổng cục Chính trị "
        "quân đội nhân dân Việt Nam, Đại tướng Nguyễn Trọng Nghĩa."
    )
    r_giang = _extract_person_role_in_evidence("Phan Văn Giang", ev_text)
    r_nghia = _extract_person_role_in_evidence("Nguyễn Trọng Nghĩa", ev_text)
    assert "Bộ trưởng Bộ Quốc phòng" in r_giang and "Ủy viên Bộ Chính trị" in r_giang and not r_giang.lower().startswith("các đồng chí")
    assert "Chủ nhiệm Tổng cục Chính trị" in r_nghia and "Bí thư Trung ương Đảng" in r_nghia

    ev_text2 = (
        "Tham dự hội nghị có: Đại tướng Phan Văn Giang, Ủy viên Bộ Chính trị, "
        "Phó Thủ tướng Chính phủ, Bộ trưởng Bộ Quốc phòng; Đại tướng Nguyễn Trọng Nghĩa, "
        "Ủy viên Bộ Chính trị, Bí thư Trung ương Đảng, Chủ nhiệm Tổng cục Chính trị."
    )
    assert "Bộ trưởng Bộ Quốc phòng" in _extract_person_role_in_evidence("Phan Văn Giang", ev_text2)
    assert "Chủ nhiệm Tổng cục Chính trị" in _extract_person_role_in_evidence("Nguyễn Trọng Nghĩa", ev_text2)

    # Fallback theo ngày & hồ sơ khi câu không ghi chức vụ
    p_props = {
        "name": "Nguyễn Trọng Nghĩa",
        "chuc_vu": "Bí thư Trung ương Đảng",
        "co_quan": "Ban Bí thư",
        "danh_sach_chuc_vu": "Trưởng ban · Ban Tuyên giáo Trung ương (2021-02-19–2025-02-02) | Chủ nhiệm · Tổng cục Chính trị QĐND Việt Nam (2025-11-04–nay)",
    }
    assert "Ban Tuyên giáo" in _resolve_person_role_for_event(p_props, "2024-05-10", "Hai đồng chí cùng dự lễ.")
    assert "Tổng cục Chính trị" in _resolve_person_role_for_event(p_props, "2026-09-14", "Hai đồng chí cùng dự lễ.")

    title = _build_event_title(
        "THAM_DU_CUNG",
        {"evidence": "Tham dự Hội nghị tổng kết công tác năm 2026 có các đồng chí lãnh đạo.", "role": "evt:123"},
        "Nguyễn Trọng Nghĩa",
        "Phan Văn Giang",
    )
    assert not title.startswith("evt:")
    assert "Hội nghị tổng kết công tác năm 2026" in title
    source = "https://example.com/tin-tong-hop"
    monkeypatch.setitem(url_title_cache, source, "Các hoạt động trong ngày")
    titles = [_build_event_title("THAM_DU_CUNG", {"source": source, "action_content": activity}, "A", "B")
              for activity in ("Hội nghị tổng kết", "Lễ trao giải")]
    assert titles == ["Đồng tham dự sự kiện: Hội nghị tổng kết", "Đồng tham dự sự kiện: Lễ trao giải"]


def test_temporal_factoid_and_junk_person_filter():
    from rag.graph_rag import GraphRAGEngine

    eng = GraphRAGEngine(load_embedder=False)
    try:
        # Không còn nút rác địa phương / cụm tổ chức / nguyên thủ nước ngoài trong :Person
        for bad_name in ("cao bằng", "đoàn kiểm", "hồ gươm", "thái bình dương", "kim jong un", "trần hưng đạo"):
            assert bad_name not in eng.by_norm_name

        # Kiểm định không gán nhầm chức vụ đỉnh cho nút per:news:* (VD: Trần Thanh Vân không phải Thủ tướng)
        ttv = eng.by_norm_name.get("trần thanh vân")
        if ttv:
            assert "thủ tướng" not in (ttv.get("chuc_vu") or "").lower()
        tax = eng.by_norm_name.get("tô ân xô")
        if tax:
            # Không được gán nhầm chức vụ đỉnh "Tổng Bí thư" / "Chủ tịch nước" (chức "Trợ lý Tổng Bí thư" là hợp lệ)
            tax_roles = [r.strip().lower() for r in (tax.get("chuc_vu") or "").split(";") if r.strip()]
            assert all(not r.startswith(("tổng bí thư", "chủ tịch nước")) for r in tax_roles)

        # Câu hỏi "Chủ tịch nước hiện tại" phải đi vào nhánh temporal_factoid và KHÔNG trả về Đặng Thị Ngọc Thịnh
        res = eng.ask("Chủ tịch nước hiện tại", use_slm=False)
        assert res["mode"] == "temporal_factoid"
        assert res["anchor_entities"]
        assert res["anchor_entities"][0]["name"] != "Đặng Thị Ngọc Thịnh"
        assert "Đặng Thị Ngọc Thịnh" not in res["answer"].split("\n")[2]

        # Câu hỏi giai đoạn nhiều năm phải được định tuyến temporal_factoid
        res_span = eng.ask("Ai giữ chức Thủ tướng Chính phủ giai đoạn 2021-2025?", use_slm=False)
        assert res_span["mode"] == "temporal_factoid"
        assert any(a["id"] == "per:pham_minh_chinh" for a in res_span["anchor_entities"])

        # Guardrail: tên giả có tiền tố trùng tên 2 chữ trong đồ thị phải báo missing_entity, câu du lịch phải out_of_scope
        res_fake = eng.ask("Tìm mối liên hệ ngắn nhất giữa Tô Lâm và Bùi Thanh Ngoài Đồ Thị.", use_slm=False)
        assert res_fake["mode"] == "missing_entity"
        res_oos = eng.ask("Gợi ý lịch trình du lịch Đà Lạt 3 ngày 2 đêm tự túc giá rẻ.", use_slm=False)
        assert res_oos["mode"] == "out_of_scope"
    finally:
        eng.close()


def test_bitemporal_cleanup_and_asymmetry_invariants():
    import csv
    from collections import defaultdict
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    nodes = {
        r["id"]: r
        for r in csv.DictReader((root / "data" / "processed" / "graph" / "nodes_person.csv").open(encoding="utf-8"))
    }
    edges = list(csv.DictReader((root / "data" / "processed" / "graph" / "edges.csv").open(encoding="utf-8")))

    # 1) Không còn doanh nghiệp tư nhân Công ty TNHH (trừ doanh nghiệp/tổng công ty nhà nước MTV)
    for r in nodes.values():
        org_l = (r.get("co_quan") or "").lower()
        if "công ty tnhh" in org_l:
            assert any(k in org_l for k in ("nhà nước", "một thành viên", "mtv", "tổng công ty", "quốc gia"))

    # 2) Không gán nhầm chức vụ Tỉnh ủy Đồng Nai / Bộ Ngoại giao cho Tô Lâm
    tl_hist = (nodes["per:to_lam"].get("danh_sach_chuc_vu") or "").lower()
    assert "đồng nai" not in tl_hist
    assert "bộ ngoại giao" not in tl_hist

    # 3) Tự đóng nhiệm kỳ cấp phó khi tự thăng chức (Lương Tam Quang)
    ltq_hist = nodes["per:luong_tam_quang"].get("danh_sach_chuc_vu") or ""
    assert "2024-06-06" in ltq_hist

    # 4) Cạnh LANH_DAO_TRUC_TIEP Tô Lâm -> Trần Hồng Hà phải giao khoảng thời gian (2024-08-03–2026-01-22), không lấy 2011
    tl_thh = [
        e for e in edges
        if e["rel"] == "LANH_DAO_TRUC_TIEP" and e["src"] == "per:to_lam" and e["dst"] == "per:tran_hong_ha_chinh_khach"
    ]
    assert tl_thh and (tl_thh[0].get("start") or "") == "2024-08-03"
    assert (tl_thh[0].get("end") or "") == "2026-01-22"

    # 5) 0% cạnh hai chiều nghịch lý trên toàn bộ 10 loại quan hệ có hướng ngoài KE_NHIEM
    by_rel: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for e in edges:
        if str(e.get("directed") or "").lower() == "true" and e["rel"] != "KE_NHIEM":
            by_rel[e["rel"]].add((e["src"], e["dst"]))
    for rel, pairs in by_rel.items():
        recip = [p for p in pairs if (p[1], p[0]) in pairs]
        assert not recip, f"Reciprocal contradiction found on {rel}: {recip[:3]}"


def test_career_routing_dynamic_aliases_and_date_formatting(monkeypatch):
    from rag.graph_rag import COMMON_ALIASES, GraphRAGEngine

    eng = GraphRAGEngine(load_embedder=False)
    try:
        # Bảng alias động đồng bộ từ config/org_mergers_2025.json
        assert "bộ tài nguyên và môi trường" in COMMON_ALIASES
        assert "bộ kế hoạch và đầu tư" in COMMON_ALIASES
        assert COMMON_ALIASES["bộ kế hoạch và đầu tư"] == COMMON_ALIASES.get("bộ tài chính")

        # Câu hỏi giai đoạn nhiệm kỳ 1 cá nhân định tuyến về multi_hop_chain với đúng 1 thực thể neo
        res = eng.ask("Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào?", use_slm=False)
        assert res["mode"] == "multi_hop_chain"
        assert len(res["anchor_entities"]) == 1
        assert res["anchor_entities"][0]["id"] == "per:pham_minh_chinh"
        assert "2021" in res["answer"]

        # Context gửi SLM phân biệt chính xác khoảng ngày ISO YYYY-MM-DD–nay là [ĐANG ĐƯƠNG NHIỆM HIỆN NAY]
        captured: dict[str, str] = {}

        def _fake_generate(sys_p: str, usr_p: str, **_kwargs) -> str:
            captured["user"] = usr_p
            return "Tô Lâm hiện là Tổng Bí thư."

        monkeypatch.setattr(eng.slm, "health", lambda timeout=1.5: {"available": True, "model": "mock"})
        monkeypatch.setattr(eng.slm, "generate", _fake_generate)
        res_slm = eng.ask("Tô Lâm hiện giữ chức vụ gì?", use_slm=True)
        assert res_slm["slm_used"] is True
        assert "[ĐANG ĐƯƠNG NHIỆM HIỆN NAY]" in captured["user"]
        assert "2024-08-03 đến nay" in captured["user"]
    finally:
        eng.close()


def test_api_health_and_overview_robustness(monkeypatch):
    import app.server as srv
    from rag.graph_rag import GraphRAGEngine

    eng = GraphRAGEngine(load_embedder=False)
    try:
        monkeypatch.setattr(srv, "engine", eng)
        health = srv.api_health()
        assert health["status"] == "ok"
        assert health["neo4j_connected"] is bool(eng.neo4j_online)
        assert health["backend_mode"] == ("neo4j_bolt" if eng.neo4j_online else "networkx_in_memory")

        overview = srv.api_overview()
        rob = overview.get("robustness") or {}
        assert "dp_mc" in rob and "er_mc" in rob
        assert rob["dp_mc"]["sigma"]["mean"] > 1.0
        assert "temporal_slices" in rob and len(rob["temporal_slices"]) >= 2

        st = overview.get("sociological_temporal") or {}
        assert len(st.get("temporal_eras") or {}) == 4
        soc = st.get("sociological") or {}
        assert soc["assortativity_r"]["C_pure_dyadic"] < 0
        assert soc["gould_fernandez_brokerage"]["role_shares_pct"]["liaison"] > 30.0
        assert soc["cadre_circulation"]["core29_dual_pct"] > 50.0
    finally:
        eng.close()



