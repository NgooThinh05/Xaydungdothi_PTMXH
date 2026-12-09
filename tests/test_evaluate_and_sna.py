"""Kiểm thử Cohen's Kappa và các hàm tính toán SNA."""
from extraction.evaluate import cohens_kappa
from stats.sna_analysis import compute_small_world
import networkx as nx


def test_cohens_kappa_perfect_and_partial():
    res_perfect = cohens_kappa([1, 1, 0, 1, 0], [1, 1, 0, 1, 0])
    assert res_perfect["kappa"] == 1.0
    assert res_perfect["po"] == 1.0

    # 8/10 agree -> Po=0.8
    y1 = [1, 1, 1, 1, 1, 0, 0, 0, 0, 0]
    y2 = [1, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    res_partial = cohens_kappa(y1, y2)
    assert abs(res_partial["po"] - 0.8) < 1e-9
    assert abs(res_partial["kappa"] - 0.6) < 1e-9


def test_small_world_watts_strogatz():
    G = nx.watts_strogatz_graph(n=200, k=8, p=0.05, seed=42)
    sw = compute_small_world(G, "WS-test", sample_size=100, sim_runs=2)
    assert sw["gcc_nodes"] == 200
    assert sw["sigma_theory"] > 2.0
    assert sw["is_small_world"] is True


def test_temporal_homonym_disambiguation():
    """Hai nhân vật trùng tên giữ cùng chức vụ tại cùng cơ quan ở hai giai đoạn khác nhau phải được phân biệt theo ngày bài báo."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "extraction"))
    from ner_link import disambiguate_person

    class FakeLinker:
        per_historical = set()
        per_orgs = {"per:a_old": {"org:so_tai_chinh_tinh_x"}, "per:b_new": {"org:so_tai_chinh_tinh_x"}}
        per_roles = {"per:a_old": {"giám đốc"}, "per:b_new": {"giám đốc"}}
        per_provs = {"per:a_old": {"tỉnh x"}, "per:b_new": {"tỉnh x"}}
        per_org_tenures = {
            "per:a_old": {"org:so_tai_chinh_tinh_x": [(2019, 2022, False)]},
            "per:b_new": {"org:so_tai_chinh_tinh_x": [(2024, None, True)]},
        }

    lk = FakeLinker()
    cands = {"per:a_old", "per:b_new"}
    roles = [("Giám đốc", "org:so_tai_chinh_tinh_x", None)]
    # Bài báo năm 2021 -> phải ánh xạ đúng vào A (2019–2022)
    pid_2021, via_2021 = disambiguate_person("Nguyễn Văn X", roles, {"org:so_tai_chinh_tinh_x"}, {"Tỉnh X"}, cands, 3, True, lk, doc_date="2021-06-15")
    assert pid_2021 == "per:a_old" and "time_ok" in via_2021
    # Bài báo năm 2026 -> phải ánh xạ đúng vào B (2024–nay)
    pid_2026, via_2026 = disambiguate_person("Nguyễn Văn X", roles, {"org:so_tai_chinh_tinh_x"}, {"Tỉnh X"}, cands, 3, True, lk, doc_date="2026-05-10")
    assert pid_2026 == "per:b_new" and "time_ok" in via_2026
    # Bài báo năm 2026 ghi "nguyên Giám đốc" -> khớp thời gian nguyên chức với A (đã thôi chức năm 2022)
    roles_former = [("nguyên Giám đốc", "org:so_tai_chinh_tinh_x", None)]
    pid_former, via_former = disambiguate_person("Nguyễn Văn X", roles_former, {"org:so_tai_chinh_tinh_x"}, {"Tỉnh X"}, cands, 3, True, lk, doc_date="2026-05-10")
    assert pid_former == "per:a_old" and "time_former" in via_former
