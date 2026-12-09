"""Tính độ chính xác (precision) và hệ số đồng thuận Cohen's Kappa của cạnh trích xuất từ tin tức.

Cách gán nhãn: mở data/eval/sample_to_label.csv, điền cột `label` (người chấm 1)
và tùy chọn cột `label_2` (người chấm 2 độc lập) hoặc truyền --rater2 <file_csv>:
  1 = đúng (quan hệ, chiều và cả hai thực thể đều đúng theo câu bằng chứng)
  0 = sai
  (để trống = bỏ qua)

Cách chạy:
    python extraction/evaluate.py [đường_dẫn_csv]
    python extraction/evaluate.py data/eval/sample_to_label.csv --rater2 data/eval/sample_rater2.csv

Kết quả in ra và ghi vào report/eval_precision.md
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - r) / d, (c + r) / d


def cohens_kappa(y1: list[int], y2: list[int]) -> dict:
    """Tính Cohen's Kappa giữa 2 người chấm độc lập cho nhãn nhị phân {0, 1}."""
    n = len(y1)
    if n == 0:
        return {"n": 0, "po": 0.0, "pe": 0.0, "kappa": 0.0, "interpretation": "Chưa có dữ liệu"}
    a = sum(1 for u, v in zip(y1, y2) if u == 1 and v == 1)  # cả 2 đều chấm 1
    b = sum(1 for u, v in zip(y1, y2) if u == 1 and v == 0)  # rater1=1, rater2=0
    c = sum(1 for u, v in zip(y1, y2) if u == 0 and v == 1)  # rater1=0, rater2=1
    d = sum(1 for u, v in zip(y1, y2) if u == 0 and v == 0)  # cả 2 đều chấm 0
    po = (a + d) / n
    p1_yes = (a + b) / n
    p2_yes = (a + c) / n
    p1_no = (c + d) / n
    p2_no = (b + d) / n
    pe = p1_yes * p2_yes + p1_no * p2_no
    kappa = 1.0 if abs(1.0 - pe) < 1e-12 else (po - pe) / (1.0 - pe)
    pabak = 2.0 * po - 1.0
    p_pos = (p1_yes + p2_yes) / 2.0
    pe_ac1 = 2.0 * p_pos * (1.0 - p_pos)
    gwet_ac1 = 1.0 if abs(1.0 - pe_ac1) < 1e-12 else (po - pe_ac1) / (1.0 - pe_ac1)
    if kappa > 0.80:
        interp = "Gần như tuyệt đối (Almost Perfect, > 0.80)"
    elif kappa > 0.60:
        interp = "Đáng kể (Substantial, 0.61 – 0.80)"
    elif kappa > 0.40:
        interp = "Trung bình (Moderate, 0.41 – 0.60)"
    else:
        interp = "Thấp (Fair/Poor, <= 0.40)"
    return {
        "n": n, "tp_both": a, "r1_only": b, "r2_only": c, "tn_both": d,
        "po": po, "pe": pe, "kappa": kappa, "pabak": pabak, "gwet_ac1": gwet_ac1,
        "interpretation": interp,
    }


def _row_key(r: dict) -> tuple[str, str, str, str]:
    return (r.get("rel", ""), r.get("src", ""), r.get("dst", ""), r.get("evidence", "")[:80])


def main():
    parser = argparse.ArgumentParser(description="Đánh giá Precision & Cohen's Kappa cho mẫu gán nhãn cạnh")
    parser.add_argument("csv_path", nargs="?", default=str(ROOT / "data" / "eval" / "sample_to_label.csv"))
    parser.add_argument("--rater2", default=None, help="File CSV của người chấm thứ 2 (nếu tách riêng file)")
    parser.add_argument("--out", default=str(ROOT / "report" / "eval_precision.md"), help="Đường dẫn file markdown đầu ra")
    args = parser.parse_args()

    path = Path(args.csv_path)
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    rater2_map: dict[tuple[str, str, str, str], int] = {}
    if args.rater2:
        with Path(args.rater2).open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                lab = (r.get("label") or r.get("label_2") or "").strip()
                if lab in ("0", "1"):
                    rater2_map[_row_key(r)] = int(lab)

    stats = defaultdict(lambda: [0, 0])
    y1: list[int] = []
    y2: list[int] = []
    for r in rows:
        lab1 = (r.get("label") or "").strip()
        if lab1 not in ("0", "1"):
            continue
        v1 = int(lab1)
        stats[r["rel"]][0] += v1
        stats[r["rel"]][1] += 1

        lab2_raw = (r.get("label_2") or "").strip()
        if lab2_raw in ("0", "1"):
            y1.append(v1)
            y2.append(int(lab2_raw))
        elif args.rater2 and _row_key(r) in rater2_map:
            y1.append(v1)
            y2.append(rater2_map[_row_key(r)])

    if not stats:
        print("Chưa có dòng nào được gán nhãn (cột label = 0/1).")
        return

    lines = ["| Quan hệ | Đúng / Đã gán | Precision | KTC 95% (Wilson) |", "|---|---|---:|---:|"]
    K = N = 0
    for rel in sorted(stats):
        k, n = stats[rel]
        K += k
        N += n
        lo, hi = wilson(k, n)
        lines.append(f"| `{rel}` | {k} / {n} | {k / n:.1%} | {lo:.1%} – {hi:.1%} |")
    lo, hi = wilson(K, N)
    lines.append(f"| **Tổng** | **{K} / {N}** | **{K / N:.1%}** | **{lo:.1%} – {hi:.1%}** |")

    kappa_section = ""
    if y1:
        kp = cohens_kappa(y1, y2)
        kappa_section = (
            "\n\n## Độ đồng thuận giữa 2 người chấm (Cohen's Kappa, PABAK & Gwet's AC1)\n\n"
            f"- Số mẫu chấm chéo: **{kp['n']}**\n"
            f"- Tỷ lệ đồng thuận quan sát ($P_o$): **{kp['po']:.2%}**\n"
            f"- Tỷ lệ đồng thuận ngẫu nhiên ($P_e$): **{kp['pe']:.2%}**\n"
            f"- Hệ số **Cohen's Kappa ($\\kappa$)**: **{kp['kappa']:.4f}** — *{kp['interpretation']}*\n"
            f"- Chỉ số **PABAK** (Prevalence-Adjusted Bias-Adjusted Kappa): **{kp['pabak']:.4f}**\n"
            f"- Chỉ số **Gwet's AC1** (kháng lệch phân phối nhãn): **{kp['gwet_ac1']:.4f}**\n\n"
            "> *Lưu ý thống kê:* Khi tỷ lệ nhãn dương rất cao (Precision > 80%), $P_e$ tiến sát $P_o$ gây ra "
            "**Nghịch lý Kappa (Prevalence Paradox)** khiến $\\kappa$ bị kéo thấp dù đồng thuận quan sát đạt >80%. "
            "Cần báo cáo đồng thời **PABAK** và **Gwet's AC1** cùng ma trận nhầm lẫn bên dưới.\n\n"
            "| | Rater 2 = 1 (Đúng) | Rater 2 = 0 (Sai) |\n"
            "|---|---:|---:|\n"
            f"| **Rater 1 = 1 (Đúng)** | {kp['tp_both']} | {kp['r1_only']} |\n"
            f"| **Rater 1 = 0 (Sai)** | {kp['r2_only']} | {kp['tn_both']} |\n"
        )

    out = "\n".join(lines) + kappa_section
    print(out)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rel_src = str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)
    out_path.write_text(
        f"# Độ chính xác cạnh trích xuất từ tin tức\n\nMẫu: `{rel_src}`\n\n{out}\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
