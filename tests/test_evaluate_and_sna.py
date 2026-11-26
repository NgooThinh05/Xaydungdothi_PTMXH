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
