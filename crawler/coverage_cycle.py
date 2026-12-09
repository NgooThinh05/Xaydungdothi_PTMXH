"""Chạy các lô crawl bù, dựng lại dữ liệu và đo thay đổi giữa hai bản đồ thị."""
from __future__ import annotations

from collections import Counter
import filecmp
import json
import os
import shutil
import sys
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp
from types import SimpleNamespace

from crawler import crawl_targeted as news
from crawler import person_coverage as coverage


def _copy_for_replace(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, prefix=f".{destination.name}.", delete=False) as tmp:
        with source.open("rb") as original:
            shutil.copyfileobj(original, tmp)
        return Path(tmp.name)


def _publish(files: dict[Path, Path], directory: Path) -> None:
    backups = {}
    pending = {}
    replaced = []
    try:
        for destination, source in files.items():
            if destination.exists() and filecmp.cmp(source, destination, shallow=False):
                continue
            if destination.exists():
                saved = directory / "backup" / destination.relative_to(news.ROOT)
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destination, saved)
                backups[destination] = saved
            pending[destination] = _copy_for_replace(source, destination)
        for destination, replacement in pending.items():
            replacement.replace(destination)
            replaced.append(destination)
    except OSError:
        for destination in reversed(replaced):
            if destination in backups:
                _copy_for_replace(backups[destination], destination).replace(destination)
            else:
                destination.unlink(missing_ok=True)
        raise
    finally:
        for replacement in pending.values():
            replacement.unlink(missing_ok=True)


def _pairs(graph: Path) -> set[tuple[str, str]]:
    rows = news.read_csv(graph / "edges.csv")
    return {tuple(sorted((r["src"], r["dst"]))) for r in rows if r["src"] != r["dst"]}


def rebuild_if_changed(directory: Path, goal: int) -> dict:
    with TemporaryDirectory(prefix="mxh-coverage-rebuild-") as stage:
        return _rebuild(Path(stage), directory, goal)


def _rebuild(directory: Path, log_dir: Path, goal: int) -> dict:
    from extraction import relations
    from graph import build_graph, validate_graph
    from preprocess import build_corpus
    from stats import graph_stats, sna_analysis, temporal_analysis

    original_corpus = news.ROOT / "data" / "interim" / "news_docs.jsonl"
    processed = directory / "processed"
    graph = processed / "graph"
    report = directory / "report"
    review = directory / "data" / "eval"

    build_corpus.OUT = directory / "interim" / "news_docs.jsonl"
    build_corpus.main()
    before = coverage.snapshot(goal=goal)
    if original_corpus.exists() and filecmp.cmp(original_corpus, build_corpus.OUT, shallow=False):
        return {"before": before, "after": before, "articles_added": 0, "rebuilt": False}

    existing_doc_ids = {r["doc_id"] for r in coverage._jsonl(original_corpus)}
    new_urls = {r["url"] for r in coverage._jsonl(build_corpus.OUT) if r["doc_id"] not in existing_doc_ids}
    original_pairs = _pairs(news.GRAPH)
    original_people = {r["id"] for r in news.read_csv(news.GRAPH / "nodes_person.csv")}
    processed.mkdir(exist_ok=True)
    for name in ("nodes_person.csv", "nodes_org.csv", "nodes_province.csv", "edges_wiki.csv", "edges_family.csv"):
        original = news.PROCESSED / name
        if original.exists():
            shutil.copy2(original, processed / name)

    relations.INTERIM, relations.PROC, relations.EVAL = build_corpus.OUT.parent, processed, review
    relations.main()
    build_graph.ROOT, build_graph.PROC, build_graph.OUT = directory, processed, graph
    build_graph.main()
    validate_graph.GRAPH = graph
    validate_graph.validate()
    after = coverage.snapshot(graph, goal)
    current_pairs = _pairs(graph)
    new_pairs = current_pairs - original_pairs
    evidenced_pairs = set()
    for e in news.read_csv(graph / "edges.csv"):
        pair = tuple(sorted((e["src"], e["dst"])))
        if pair in new_pairs and any(ev.get("source") in new_urls for ev in json.loads(e["events_json"] or "[]")):
            evidenced_pairs.add(pair)

    # Các mô-đun báo cáo dùng tham số CLI riêng. Chạy với argv trống trong bước nội bộ.
    argv, sys.argv = sys.argv, [sys.argv[0]]
    try:
        sna_analysis.GRAPH_DIR, sna_analysis.REPORT_DIR, sna_analysis.FIG_DIR = graph, report, report / "figures"
        sna_analysis.main()
        temporal_analysis.GRAPH_DIR, temporal_analysis.CORPUS = graph, build_corpus.OUT
        temporal_analysis.REPORT, temporal_analysis.FIG = report, report / "figures"
        temporal_analysis.main()
        graph_stats.GRAPH_DIR, graph_stats.REPORT, graph_stats.FIG = graph, report, report / "figures"
        graph_stats.main()
    finally:
        sys.argv = argv

    files = {original_corpus: build_corpus.OUT,
             original_corpus.with_name("relation_mentions.jsonl"): relations.INTERIM / "relation_mentions.jsonl"}
    for name in ("edges_news.csv", "nodes_person_news.csv", "nodes_org_news.csv", "nodes_province_news.csv", "person_mentions_news.csv"):
        files[news.PROCESSED / name] = processed / name
    for source in graph.glob("*.csv"):
        files[news.GRAPH / source.name] = source
    for name in ("entity_resolution_audit.csv", "position_closures_audit.csv"):
        source = review / name
        if source.exists():
            files[coverage.AUDIT / name] = source
    for source in report.rglob("*"):
        if source.is_file():
            files[news.ROOT / "report" / source.relative_to(report)] = source
    _publish(files, directory)
    (log_dir / "rebuild_sources.json").write_text(json.dumps(sorted(new_urls), ensure_ascii=False), encoding="utf-8")
    previous_degree = Counter(pid for pair in original_pairs for pid in pair)
    current_degree = Counter(pid for pair in current_pairs for pid in pair)
    common_ids = original_people & {r["id"] for r in news.read_csv(graph / "nodes_person.csv")}
    return {"before": before, "after": after, "articles_added": len(new_urls), "rebuilt": True,
            "pairs_added": len(new_pairs), "pairs_added_with_new_evidence": len(evidenced_pairs),
            "existing_people_with_degree_gain": sum(current_degree[pid] > previous_degree[pid] for pid in common_ids),
            "existing_people_reaching_goal": sum(previous_degree[pid] < goal <= current_degree[pid] for pid in common_ids)}


@contextmanager
def _exclusive_run():
    coverage.WORK.mkdir(parents=True, exist_ok=True)
    with (coverage.WORK / "coverage.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Một lô crawl bù đang cập nhật corpus và đồ thị trong workspace này.") from exc
        yield


def run(*, goal: int, rounds: int, batch_size: int, results_per_query: int) -> None:
    with _exclusive_run():
        _run(goal, rounds, batch_size, results_per_query)


def _run(goal: int, rounds: int, batch_size: int, results_per_query: int) -> None:
    parent = Path(mkdtemp(prefix=f"run-{date.today().isoformat()}-", dir=coverage.WORK))
    history = coverage.WORK / "attempts.jsonl"
    report = {"goal": goal, "rounds": []}
    for i in range(max(1, rounds)):
        directory = parent / f"round-{i + 1:02}"
        rows = coverage.prepare(directory, goal=goal, batch_size=batch_size if rounds else 0, history=history)
        outcome = {}
        if rows:
            args = SimpleNamespace(start_query=0, max_queries=None, max_results_per_query=results_per_query,
                                   backends=["google"], pages=1, dry_run=False,
                                   from_date="2022-01-01", to_date=date.today().isoformat())
            outcome = dict(news.crawl(args, plan=directory / "plan.jsonl",
                                      output=news.RAW / "targeted_news_partner_gap.jsonl",
                                      failed=news.RAW / "targeted_news_partner_gap.failed.jsonl"))
            with history.open("a", encoding="utf-8") as stream:
                for row in rows:
                    item = {"entity_id": row["entity_id"], "query": row["query"],
                            "window": row.get("window", ""),
                            "at": datetime.now(timezone.utc).isoformat(), "round": str(directory.relative_to(parent.parent))}
                    stream.write(json.dumps(item, ensure_ascii=False) + "\n")
            (directory / "crawl_result.json").write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")

        result = {"round": i + 1, "queries": len(rows), "crawl": outcome, **rebuild_if_changed(directory, goal)}
        report["rounds"].append(result)
        (parent / "run_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Lô {i + 1}: nhập {result['articles_added']} bài mới, "
              f"{result.get('pairs_added_with_new_evidence', 0)} cặp mới có bằng chứng từ bài vừa nhập.", flush=True)
        if not rows or not result["after"]["groups"]["all"]["remaining_partner_slots"]:
            break
    latest = coverage.WORK / "latest"
    coverage.prepare(latest, goal=goal, batch_size=batch_size, history=history)
    shutil.copy2(parent / "run_report.json", latest / "run_report.json")
    print(f"Kết quả rà soát và độ phủ: {latest}", flush=True)
