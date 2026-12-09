"""Nạp đồ thị đồng nhất 1 loại nút (:Person) và 4 nhóm cạnh chính (Person -> Person) vào Neo4j.

Cách dùng:
  python graph/build_graph.py             # dựng bảng đồ thị Person-only -> data/processed/graph/
  python graph/load_neo4j.py --reset      # xoá toàn bộ đồ thị cũ rồi nạp đồ thị Person-only
"""
from __future__ import annotations

import argparse
import csv
import os
import re
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
GRAPH_DIR = PROC / "graph"
load_dotenv(ROOT / ".env")

BATCH = 2000


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def chunks(rows, n=BATCH):
    for i in range(0, len(rows), n):
        yield rows[i : i + n]


def clean_props(r: dict, drop=()) -> dict:
    out = {}
    for k, v in r.items():
        if k in drop or v in ("", None):
            continue
        if v in ("True", "False"):
            v = v == "True"
        elif k in ("birth_year", "news_article_count") and str(v).isdigit():
            v = int(v)
        elif k == "confidence":
            v = float(v)
        elif k in ("weight", "event_count"):
            v = int(float(v))
        out[k] = v
    return out


def run_cypher_file(session, path: Path):
    text = re.sub(r"//.*", "", path.read_text(encoding="utf-8"))
    for stmt in (s.strip() for s in text.split(";") if s.strip()):
        session.run(stmt).consume()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="Xoá toàn bộ nút và cạnh cũ trước khi nạp")
    args = ap.parse_args()

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    pw = os.getenv("NEO4J_PASSWORD", "mxh-password")
    driver = GraphDatabase.driver(uri, auth=(user, pw))

    with driver.session() as s:
        if args.reset:
            s.run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 5000 ROWS").consume()
        run_cypher_file(s, ROOT / "graph" / "cypher" / "schema.cypher")

        # 1. Nạp duy nhất 1 loại nút :Person
        rows = read(GRAPH_DIR / "nodes_person.csv")
        props = [clean_props(r) for r in rows if r.get("id")]
        for b in chunks(props):
            s.run("UNWIND $rows AS r MERGE (n:Person {id: r.id}) SET n += r", rows=b).consume()
        print(f"  Person        {len(props)} nút")

        # 2. Nạp 4 nhóm cạnh chính (Person -> Person)
        by_rel = defaultdict(list)
        all_edges = read(GRAPH_DIR / "edges.csv")
        for r in all_edges:
            if r.get("src") and r.get("dst") and r.get("rel"):
                by_rel[r["rel"]].append(
                    {"src": r["src"], "dst": r["dst"], "p": clean_props(r, drop=("src", "dst", "src_label", "dst_label", "rel"))}
                )
        for rel, items in by_rel.items():
            q = (
                f"UNWIND $rows AS r "
                f"MATCH (a:Person {{id: r.src}}), (b:Person {{id: r.dst}}) "
                f"MERGE (a)-[e:{rel}]->(b) SET e += r.p"
            )
            for b in chunks(items):
                s.run(q, rows=b).consume()
        print(f"  edges.csv: {len(all_edges)} cạnh (Person -> Person), {len(by_rel)} loại quan hệ")

        # 3. Sinh thuộc tính hiển thị trên Neo4j Browser
        disp = ROOT / "graph" / "cypher" / "display.cypher"
        if disp.exists():
            run_cypher_file(s, disp)
            print("  thuộc tính hiển thị: hien_thi (nút Person), nhan (cạnh)")

        n_cnt = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        e_cnt = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        lbls = s.run("MATCH (n) RETURN DISTINCT labels(n) AS l").data()
        print(f"Neo4j: {n_cnt} nút (nhãn: {lbls}), {e_cnt} cạnh")

    driver.close()


if __name__ == "__main__":
    main()
