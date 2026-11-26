"""Kiểm định tính toàn vẹn của đồ thị 1 loại nút (:Person) và 4 nhóm cạnh chính trước khi nạp vào Neo4j."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

GRAPH = Path(__file__).resolve().parents[1] / "data" / "processed" / "graph"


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

    for index, row in enumerate(edges, 2):
        for end in ("src", "dst"):
            if row.get(end + "_label") != "Person":
                problems.append(f"edges.csv:{index}: {end}_label phải là Person (nhận {row.get(end + '_label')})")
            if row[end] not in person_ids:
                problems.append(f"edges.csv:{index}: thiếu Person {row[end]}")
        connected_ids.add(row["src"])
        connected_ids.add(row["dst"])
        group_counts[row.get("edge_group", "KHAC")] += 1
        rel_counts[row["rel"]] += 1

    if problems:
        raise ValueError("\n".join(problems[:20]))

    isolated = len(person_ids - connected_ids)
    return {
        "node_types": 1,
        "nodes": {"Person": len(person_ids)},
        "isolated_nodes": isolated,
        "edges_directed": len(edges),
        "relation_types": len(rel_counts),
        "edge_groups": dict(group_counts.most_common()),
        "relations": dict(rel_counts.most_common()),
    }


if __name__ == "__main__":
    print(json.dumps(validate(), ensure_ascii=False, indent=2))
