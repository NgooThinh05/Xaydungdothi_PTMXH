"""Sinh kế hoạch crawl bù theo cơ quan địa phương và cửa sổ thời gian (theo quý)."""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crawler import crawl_targeted as news

ROOT = news.ROOT
PROVINCES_CFG = ROOT / "config" / "provinces_2025.json"
CORPUS = ROOT / "data" / "interim" / "news_docs.jsonl"
DEFAULT_PLAN = ROOT / "data" / "interim" / "temporal_plan.jsonl"
DEFAULT_HISTORY = ROOT / "data" / "interim" / "temporal_history.jsonl"
DEFAULT_OUT = news.RAW / "targeted_news_temporal.jsonl"
DEFAULT_FAIL = news.RAW / "targeted_news_temporal.failed.jsonl"

ACTIVITIES = ("bổ nhiệm", "kỷ luật", "làm việc với", "chủ trì hội nghị", "điều động")
OLD_CENTRAL_CITIES = {"Hà Nội", "Thành phố Hồ Chí Minh", "Hải Phòng", "Đà Nẵng", "Cần Thơ"}


def quarter_bounds(year: int, quarter: int) -> tuple[str, str]:
    start_month = (quarter - 1) * 3 + 1
    start = date(year, start_month, 1)
    if quarter == 4:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, start_month + 3, 1)
    return start.isoformat(), end.isoformat()


def quarter_counts(corpus: Path = CORPUS) -> dict[str, int]:
    counts: collections.Counter[str] = collections.Counter()
    if not corpus.exists():
        return {}
    with corpus.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            d = (row.get("date") or "")[:7]
            if len(d) >= 7 and d[:4].isdigit() and d[5:7].isdigit():
                q = (int(d[5:7]) - 1) // 3 + 1
                counts[f"{d[:4]}-Q{q}"] += 1
    return dict(counts)


def province_agencies(window_start: str, cfg_path: Path = PROVINCES_CFG) -> list[tuple[str, str]]:
    """Trả về danh sách (tên cơ quan, tỉnh/ngữ cảnh) theo mốc sáp nhập 2025-07-01."""
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    effective = cfg.get("effective_date", "2025-07-01")
    merge = cfg["merge"]
    if window_start < effective:
        provinces = list(dict.fromkeys(old for olds in merge.values() for old in olds))
        central = OLD_CENTRAL_CITIES
    else:
        provinces = list(merge.keys())
        central = set(cfg.get("central_cities", []))

    agencies: list[tuple[str, str]] = []
    for prov in provinces:
        if prov == "Thành phố Hồ Chí Minh":
            for org in ("UBND TP.HCM", "HĐND TP.HCM", "Thành ủy TP.HCM"):
                agencies.append((org, "TP.HCM"))
        elif prov in central:
            for org in (f"UBND TP {prov}", f"HĐND TP {prov}", f"Thành ủy {prov}"):
                agencies.append((org, prov))
        else:
            for org in (f"UBND tỉnh {prov}", f"HĐND tỉnh {prov}", f"Tỉnh ủy {prov}"):
                agencies.append((org, prov))
    return agencies


def _slug(text: str) -> str:
    return re.sub(r"\W+", "_", text.lower()).strip("_")


def build_plan(
    *,
    output: Path = DEFAULT_PLAN,
    corpus: Path = CORPUS,
    history: Path = DEFAULT_HISTORY,
    start_year: int = 2022,
    end_year: int = 2024,
    target_per_quarter: int = 400,
    limit: int = 200,
) -> list[dict]:
    counts = quarter_counts(corpus)
    tried_queries: set[str] = set()
    if history.exists():
        with history.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    if item.get("query"):
                        tried_queries.add(item["query"])
                except json.JSONDecodeError:
                    continue

    quarters = []
    for year in range(start_year, end_year + 1):
        for q in range(1, 5):
            label = f"{year}-Q{q}"
            have = counts.get(label, 0)
            if have < target_per_quarter:
                quarters.append((have, label, *quarter_bounds(year, q)))
    quarters.sort(key=lambda item: (item[0], item[1]))

    selected: list[dict] = []
    if not quarters:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("", encoding="utf-8")
        return selected

    # Xây hàng đợi ứng viên cho từng quý còn thiếu, ưu tiên quý ít bài nhất.
    per_quarter_rows: list[list[dict]] = []
    for have, label, q_start, q_end in quarters:
        agencies = province_agencies(q_start)
        rows = []
        # Xoay vòng hoạt động -> cơ quan để đa dạng tỉnh và loại sự kiện.
        for act in ACTIVITIES:
            for org_name, province in agencies:
                query = f'"{org_name}" "{act}" after:{q_start} before:{q_end}'
                if query in tried_queries:
                    continue
                rows.append({
                    "entity_id": f"org:temporal:{_slug(org_name)}:{label}",
                    "entity_type": "Organization",
                    "name": org_name,
                    "context": province,
                    "kind": "event",
                    "quarter": label,
                    "window_start": q_start,
                    "window_end": q_end,
                    "query": query,
                })
        if rows:
            per_quarter_rows.append(rows)

    # Phân bổ lượt truy vấn ưu tiên mạnh cho các quý ít bài nhất (round-robin trên top quý thiếu nhiều).
    idx = [0] * len(per_quarter_rows)
    while len(selected) < limit:
        progressed = False
        for qi, rows in enumerate(per_quarter_rows):
            if len(selected) >= limit:
                break
            if idx[qi] < len(rows):
                selected.append(rows[idx[qi]])
                idx[qi] += 1
                progressed = True
        if not progressed:
            break

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        for row in selected:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(
        f"Sinh {len(selected)} truy vấn cho {len(quarters)} quý thiếu (<{target_per_quarter} bài): "
        + ", ".join(f"{lbl}({have})" for have, lbl, _, _ in quarters),
        flush=True,
    )
    return selected


def run_batch(
    *,
    plan: Path = DEFAULT_PLAN,
    output: Path = DEFAULT_OUT,
    failed: Path = DEFAULT_FAIL,
    history: Path = DEFAULT_HISTORY,
    limit: int = 200,
    max_results_per_query: int = 8,
    target_per_quarter: int = 400,
    start_year: int = 2022,
    end_year: int = 2024,
    dry_run: bool = False,
) -> dict:
    rows = build_plan(
        output=plan,
        history=history,
        start_year=start_year,
        end_year=end_year,
        target_per_quarter=target_per_quarter,
        limit=limit,
    )
    if not rows:
        print("Không còn quý nào thiếu bài hoặc đã hết truy vấn.", flush=True)
        return {}
    args = SimpleNamespace(
        start_query=0,
        max_queries=None,
        max_results_per_query=max_results_per_query,
        backends=["google"],
        pages=1,
        dry_run=dry_run,
        from_date="2022-01-01",
        to_date=date.today().isoformat(),
    )
    outcomes = dict(news.crawl(args, plan=plan, output=output, failed=failed))
    if not dry_run:
        history.parent.mkdir(parents=True, exist_ok=True)
        with history.open("a", encoding="utf-8") as stream:
            now = datetime.now(timezone.utc).isoformat()
            for row in rows:
                stream.write(json.dumps({"query": row["query"], "quarter": row["quarter"], "at": now},
                                        ensure_ascii=False) + "\n")
    return outcomes


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--failed", type=Path, default=DEFAULT_FAIL)
    ap.add_argument("--start-year", type=int, default=2022)
    ap.add_argument("--end-year", type=int, default=2024)
    ap.add_argument("--target", type=int, default=400)
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--max-results", type=int, default=8)
    ap.add_argument("--crawl", action="store_true", help="Chạy crawl ngay sau khi sinh kế hoạch")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.crawl:
        run_batch(
            plan=args.plan,
            output=args.output,
            failed=args.failed,
            history=args.history,
            limit=args.limit,
            max_results_per_query=args.max_results,
            target_per_quarter=args.target,
            start_year=args.start_year,
            end_year=args.end_year,
            dry_run=args.dry_run,
        )
    else:
        build_plan(
            output=args.plan,
            history=args.history,
            start_year=args.start_year,
            end_year=args.end_year,
            target_per_quarter=args.target,
            limit=args.limit,
        )


if __name__ == "__main__":
    main()

