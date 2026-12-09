"""Kiểm định tính toàn vẹn của đồ thị 1 loại nút (:Person) và 4 nhóm cạnh chính trước khi nạp vào Neo4j."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from relation_schema import is_symmetric  # noqa: E402

GRAPH = ROOT / "data" / "processed" / "graph"


def read(name: str) -> list[dict]:
    p = GRAPH / name
    if not p.exists():
        return []
    with p.open(encoding="utf-8") as source:
        return list(csv.DictReader(source))


def validate() -> dict:
    people = read("nodes_person.csv")
    person_ids = {row["id"] for row in people}
    edges = read("edges.csv")

    problems = []
    group_counts = Counter()
    rel_counts = Counter()
    connected_ids = set()
    seen_sym_pairs: set[tuple[str, frozenset[str]]] = set()
    has_directed_col = bool(edges and "directed" in edges[0])
    n_directed = 0
    n_undirected = 0

    for index, row in enumerate(edges, 2):
        for end in ("src", "dst"):
            if row.get(end + "_label") != "Person":
                problems.append(f"edges.csv:{index}: {end}_label phải là Person (nhận {row.get(end + '_label')})")
            if row[end] not in person_ids:
                problems.append(f"edges.csv:{index}: thiếu Person {row[end]}")
        rel = row["rel"]
        sym = is_symmetric(rel)
        if sym:
            n_undirected += 1
            if row["src"] > row["dst"]:
                problems.append(f"edges.csv:{index}: quan hệ đối xứng {rel} chưa chuẩn hóa thứ tự ({row['src']} > {row['dst']})")
            sym_key = (rel, frozenset((row["src"], row["dst"])))
            if sym_key in seen_sym_pairs:
                problems.append(f"edges.csv:{index}: trùng cặp vô hướng cho quan hệ đối xứng {rel} ({row['src']} - {row['dst']})")
            seen_sym_pairs.add(sym_key)
        else:
            n_directed += 1

        if has_directed_col:
            expected = "False" if sym else "True"
            if (row.get("directed") or "") != expected:
                problems.append(f"edges.csv:{index}: cột directed='{row.get('directed')}' lệch schema (cần '{expected}' cho {rel})")

        connected_ids.add(row["src"])
        connected_ids.add(row["dst"])
        group_counts[row.get("edge_group", "KHAC")] += 1
        rel_counts[rel] += 1

    if problems:
        raise ValueError("\n".join(problems[:20]))

    isolated = len(person_ids - connected_ids)
    return {
        "node_types": 1,
        "nodes": {"Person": len(person_ids)},
        "isolated_nodes": isolated,
        "edges_total": len(edges),
        "edges_directed": n_directed,
        "edges_undirected": n_undirected,
        "relation_types": len(rel_counts),
        "edge_groups": dict(group_counts.most_common()),
        "relations": dict(rel_counts.most_common()),
    }


if __name__ == "__main__":
    print(json.dumps(validate(), ensure_ascii=False, indent=2))
