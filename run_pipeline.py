# -*- coding: utf-8 -*-
"""Luồng chạy tổng thể (end-to-end) làm sạch, trích xuất, dựng đồ thị chuẩn hóa và phân tích xu hướng.

Cách dùng:
  python run_pipeline.py                # Chạy build_corpus -> relations -> build_graph -> temporal_analysis
  python run_pipeline.py --crawl        # Crawl theo thực thể còn thiếu bằng chứng trước khi xử lý
  python run_pipeline.py --coverage     # Rà soát và crawl bù theo mục tiêu 5 đối tác/người
  python run_pipeline.py --neo4j        # Nạp lại toàn bộ đồ thị sạch vào Neo4j (--reset)
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GRAPH_DIR = ROOT / "data" / "processed" / "graph"
ARCHIVE_DIR = ROOT / "data" / "processed" / "events_archive"


def run_step(cmd: list[str], title: str):
    print(f"\n{'=' * 70}\n>>> {title}\n    $ {' '.join(cmd)}\n{'=' * 70}", flush=True)
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0:
        raise SystemExit(f"Bước thất bại (mã thoát {res.returncode}): {title}")


def archive_legacy_event_files():
    """Chuyển các file nodes_event.csv / edges_event.csv cũ ra khỏi thư mục graph để tránh lưu đúp trong Neo4j."""
    moved = []
    for fname in ("nodes_event.csv", "edges_event.csv"):
        src = GRAPH_DIR / fname
        if src.exists():
            ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            dst = ARCHIVE_DIR / fname
            shutil.move(str(src), str(dst))
            moved.append(fname)
    if moved:
        print(f"Đã chuyển file sự kiện cũ ra {ARCHIVE_DIR}: {', '.join(moved)}", flush=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Chạy toàn bộ pipeline chuẩn hóa đồ thị & phân tích xu hướng")
    ap.add_argument("--crawl", action="store_true", help="Lập kế hoạch và crawl bổ sung theo khoảng trống đồ thị")
    ap.add_argument("--coverage", action="store_true", help="Rà soát và xử lý bù theo số đối tác khác nhau")
    ap.add_argument("--coverage-goal", type=int, default=5, metavar="N")
    ap.add_argument("--coverage-rounds", type=int, default=1, metavar="N",
                    help="Số lô crawl; 0 chỉ xử lý bài đã tải")
    ap.add_argument("--coverage-batch-size", type=int, default=40, metavar="N")
    ap.add_argument("--coverage-results", type=int, default=8, metavar="N",
                    help="Số kết quả RSS thử tối đa mỗi truy vấn trong lô crawl bù")
    ap.add_argument("--ie-mode", choices=["fast", "selective"], default="fast",
                    help="Chế độ trích xuất vnpol_ie: fast (0 JVM) hoặc selective (bổ trợ VnCoreNLP)")
    ap.add_argument("--neo4j", action="store_true", help="Nạp lại đồ thị sạch vào Neo4j (--reset)")
    args = ap.parse_args()

    py = sys.executable
    if args.coverage:
        if args.crawl or args.neo4j:
            ap.error("Chạy --coverage riêng; bước này dựng bản dữ liệu cục bộ theo lô.")
        if (args.coverage_goal < 1 or args.coverage_rounds < 0 or args.coverage_batch_size < 1
                or not 1 <= args.coverage_results <= 100):
            ap.error("Ngưỡng và cỡ lô phải dương, số lô không âm, số kết quả từ 1 đến 100.")
        from crawler.coverage_cycle import run

        run(goal=args.coverage_goal, rounds=args.coverage_rounds, batch_size=args.coverage_batch_size,
            results_per_query=args.coverage_results)
        return

    if args.crawl:
        run_step([py, "crawler/crawl_targeted.py", "plan"], "Bước 1a: Lập kế hoạch crawl theo thực thể")
        run_step([py, "crawler/crawl_targeted.py", "crawl"], "Bước 1b: Crawl bổ sung từ các nguồn báo")

    run_step([py, "preprocess/build_corpus.py"], "Bước 2: Gộp ngữ liệu, chuẩn hóa & tách câu")
    run_step([py, "extraction/relations.py", "--mode", args.ie_mode],
             f"Bước 3: Nhận diện thực thể & trích xuất quan hệ (vnpol_ie --mode {args.ie_mode})")
    archive_legacy_event_files()
    run_step([py, "graph/build_graph.py"], "Bước 4: Dựng đồ thị sạch (Latest-State + thuộc tính sự kiện trên cạnh)")
    run_step([py, "stats/temporal_analysis.py"], "Bước 5: Phân tích xu hướng thời gian & quan hệ chính trị gia")

    if args.neo4j:
        run_step([py, "graph/load_neo4j.py", "--reset"], "Bước 6: Nạp lại đồ thị sạch vào Neo4j")

    print("\nHoàn tất toàn bộ pipeline!", flush=True)


if __name__ == "__main__":
    main()
