"""Kiểm toán tính đối xứng và chiều của các quan hệ trên đồ thị Person -> Person."""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from relation_schema import REL_SCHEMA, is_symmetric  # noqa: E402


def load_person_names(persons_path: Path) -> dict[str, str]:
    if not persons_path.exists():
        return {}
    with persons_path.open(encoding="utf-8") as f:
        return {r["id"]: (r.get("name") or r.get("hien_thi") or r["id"]) for r in csv.DictReader(f)}


def audit_edges(edges_path: Path, persons_path: Path) -> dict:
    with edges_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    names = load_person_names(persons_path)

    has_directed_col = bool(rows and "directed" in rows[0])
    by_rel_rows: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_rel_rows[r["rel"]].append(r)

    stats = []
    sym_anomalies = []
    dir_reciprocals: dict[str, list[tuple[str, str, int, int]]] = {}
    directed_col_mismatches = 0

    for rel, rel_rows in sorted(by_rel_rows.items(), key=lambda kv: -len(kv[1])):
        ordered_weights: dict[tuple[str, str], int] = defaultdict(int)
        src_gt_dst = 0
        for r in rel_rows:
            s, d = r["src"], r["dst"]
            w = int(float(r.get("weight") or 1))
            ordered_weights[(s, d)] += w
            if s > d:
                src_gt_dst += 1
            if has_directed_col:
                expected = "False" if is_symmetric(rel) else "True"
                if (r.get("directed") or "") != expected:
                    directed_col_mismatches += 1

        ordered_set = set(ordered_weights.keys())
        recip_edges = sum(1 for (a, b) in ordered_set if (b, a) in ordered_set)
        unordered_set = {frozenset((a, b)) for (a, b) in ordered_set}
        reciprocity = (recip_edges / len(ordered_set)) if ordered_set else 0.0

        meta = REL_SCHEMA.get(rel, {})
        in_schema = rel in REL_SCHEMA
        sym = is_symmetric(rel)
        dup_unordered = len(rel_rows) - len(unordered_set)

        if not in_schema:
            status = "Cảnh báo: chưa có trong schema"
        elif sym:
            issues = []
            if src_gt_dst > 0:
                issues.append(f"src>dst={src_gt_dst}")
            if dup_unordered > 0:
                issues.append(f"trùng cặp vô hướng={dup_unordered}")
            status = ("LỖI: " + ", ".join(issues)) if issues else "Chuẩn (vô hướng)"
            if issues:
                sym_anomalies.append((rel, len(rel_rows), len(unordered_set), recip_edges, src_gt_dst, dup_unordered))
        else:
            if recip_edges > 0:
                status = f"Cảnh báo: {recip_edges // 2} cặp 2 chiều ({recip_edges} cạnh)"
                seen_pairs = set()
                pairs = []
                for (a, b) in sorted(ordered_set):
                    if (b, a) in ordered_set and (b, a) not in seen_pairs and (a, b) not in seen_pairs:
                        seen_pairs.add((a, b))
                        pairs.append((a, b, ordered_weights[(a, b)], ordered_weights[(b, a)]))
                pairs.sort(key=lambda x: -(x[2] + x[3]))
                dir_reciprocals[rel] = pairs
            else:
                status = "Chuẩn (có hướng)"

        stats.append({
            "rel": rel,
            "total": len(rel_rows),
            "ordered": len(ordered_set),
            "recip_edges": recip_edges,
            "unordered": len(unordered_set),
            "reciprocity": reciprocity,
            "class": "Đối xứng (vô hướng)" if sym else ("Bất đối xứng (có hướng)" if in_schema else "Chưa khai báo"),
            "src_role": meta.get("src_role", "—"),
            "dst_role": meta.get("dst_role", "—"),
            "rationale": meta.get("rationale", "—"),
            "src_gt_dst": src_gt_dst,
            "dup_unordered": dup_unordered,
            "status": status,
        })

    return {
        "edges_path": str(edges_path),
        "total_edges": len(rows),
        "has_directed_col": has_directed_col,
        "directed_col_mismatches": directed_col_mismatches,
        "stats": stats,
        "sym_anomalies": sym_anomalies,
        "dir_reciprocals": dir_reciprocals,
        "names": names,
    }


def render_markdown(res: dict) -> str:
    names = res["names"]
    stats = res["stats"]
    total_sym = sum(s["total"] for s in stats if s["class"].startswith("Đối xứng"))
    total_dir = sum(s["total"] for s in stats if s["class"].startswith("Bất đối xứng"))

    lines = [
        "# Báo cáo Kiểm toán Hướng Quan hệ Đồ thị (`edges.csv`)",
        "",
        f"- **Nguồn dữ liệu:** `{res['edges_path']}`",
        f"- **Tổng số cạnh:** **{res['total_edges']:,}** (Có hướng: **{total_dir:,}**, Đối xứng/vô hướng: **{total_sym:,}**)",
        f"- **Cột `directed` trong CSV:** {'Có' if res['has_directed_col'] else 'Chưa có'}"
        + (f" (lệch schema: {res['directed_col_mismatches']})" if res["has_directed_col"] else ""),
        "",
        "## 1. Tiêu chí & Phương pháp Gán nhãn Hướng",
        "",
        "1. **Kiểm thử hoán đổi vai (Role-swap test):** Một quan hệ `rel` được gán nhãn **Đối xứng (vô hướng)** khi và chỉ khi mệnh đề `A rel B` tương đương ngữ nghĩa với `B rel A` (hai bên ngang vai, đồng tham dự hoặc đồng thuộc tính; không tồn tại vai tác nhân `agent` và đối tượng chịu tác động `patient`). Ngược lại, quan hệ là **Bất đối xứng (có hướng)** với quy ước `src = tác nhân / cấp trên / bên khởi phát` và `dst = đối tượng / cấp dưới / bên tiếp nhận`.",
        "2. **Thống kê tỷ lệ đối xứng (Reciprocity ratio):** Với mỗi quan hệ, đo tỷ lệ cạnh `(A→B)` mà cạnh ngược `(B→A)` cũng xuất hiện. Tỷ lệ nghịch đảo cao ở quan hệ đáng lẽ chỉ 1 chiều (hoặc xuất hiện cạnh trùng / thứ tự `src > dst` ở quan hệ đối xứng) là tín hiệu lỗi mô hình hóa hướng hoặc nhiễu trích xuất.",
        "3. **Ràng buộc kiểu thực thể & vai trò:** Đối chiếu vai trò `src_role → dst_role` theo [relation_schema.py](../extraction/relation_schema.py) để bảo đảm đồng nhất giữa bước trích xuất (`relations.py`), dựng đồ thị (`build_graph.py`), SNA (`sna_analysis.py`) và truy vấn Cypher (`graph_rag.py`).",
        "",
        "## 2. Thống kê Chi tiết theo Loại Quan hệ",
        "",
        "| Quan hệ | Phân loại | Tổng cạnh | Cặp có hướng | Cạnh 2 chiều | Cặp vô hướng | Reciprocity | Trạng thái | Vai trò (`src` → `dst`) |",
        "|---|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for s in stats:
        roles = f"{s['src_role']} ↔ {s['dst_role']}" if s["class"].startswith("Đối xứng") else f"{s['src_role']} → {s['dst_role']}"
        lines.append(
            f"| `{s['rel']}` | {s['class']} | {s['total']:,} | {s['ordered']:,} | {s['recip_edges']:,} | "
            f"{s['unordered']:,} | {s['reciprocity']:.1%} | {s['status']} | {roles} |"
        )

    lines += ["", "## 3. Bất thường Phát hiện", ""]
    if res["sym_anomalies"]:
        lines.append("### 3.1. Bất thường ở Nhóm Quan hệ Đối xứng")
        lines.append("")
        lines.append("| Quan hệ | Tổng cạnh | Cặp vô hướng | Cạnh 2 chiều | Số cạnh `src > dst` | Cạnh trùng vô hướng |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for rel, tot, un, rec, gt, dup in res["sym_anomalies"]:
            lines.append(f"| `{rel}` | {tot:,} | {un:,} | {rec:,} | {gt:,} | {dup:,} |")
        lines.append("")
    else:
        lines.append("- **Nhóm Quan hệ Đối xứng:** Không còn bất thường (`src > dst = 0`, cạnh 2 chiều = `0`, số cạnh bằng đúng số cặp vô hướng).")
        lines.append("")

    if res["dir_reciprocals"]:
        lines.append("### 3.2. Cạnh 2 chiều (Nghịch đảo) trong Nhóm Quan hệ Có hướng")
        lines.append("")
        lines.append("Các cặp dưới đây vừa tồn tại `A → B` vừa tồn tại `B → A` cùng loại quan hệ (cảnh báo nhiễu trích xuất hoặc mâu thuẫn thứ bậc với `CAP_PHO` / `KE_NHIEM`; giữ nguyên để kiểm tra thủ công, không tự xóa):")
        lines.append("")
        for rel, pairs in sorted(res["dir_reciprocals"].items(), key=lambda kv: -len(kv[1])):
            lines.append(f"#### `{rel}` — {len(pairs)} cặp 2 chiều ({len(pairs) * 2} cạnh)")
            lines.append("")
            lines.append("| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |")
            lines.append("|---:|---|---|---:|---:|")
            for idx, (a, b, w1, w2) in enumerate(pairs[:10], 1):
                na = f"{names.get(a, a)} (`{a}`)"
                nb = f"{names.get(b, b)} (`{b}`)"
                lines.append(f"| {idx} | {na} | {nb} | {w1} | {w2} |")
            lines.append("")
    else:
        lines.append("- **Nhóm Quan hệ Có hướng:** Không phát hiện cặp nghịch đảo 2 chiều.")
        lines.append("")

    lines += [
        "## 4. Tóm tắt Hướng Xử lý / Sửa đổi Áp dụng",
        "",
        "1. Chuẩn hóa bảng phân loại đối xứng vs có hướng tại `extraction/relation_schema.py` (`SYMMETRIC_RELS` vs `DIRECTED_RELS`).",
        "2. Trong `extraction/event_identity.py`: sắp xếp cặp `(src, dst)` trước khi băm `assertion_id` cho quan hệ đối xứng để gộp sự kiện A↔B và B↔A.",
        "3. Trong `extraction/relations.py`: sửa `THAM_DU_CUNG` từ mô hình sao (`lead → others`) sang clique (mọi cặp `i < j` đồng tham dự) và chuẩn hóa thứ tự cặp đối xứng khi xuất.",
        "4. Trong `graph/build_graph.py`: chuẩn hóa `(min(src, dst), max(src, dst))` cho quan hệ đối xứng trong `add_pp_edge`, gộp trọng số hai chiều và xuất thêm cột `directed` (`True`/`False`).",
        "5. Trong `stats/sna_analysis.py` và `stats/graph_stats.py`: tách riêng đồ thị có hướng (chỉ gồm `DIRECTED_RELS`) để tính `in_degree`, `out_degree` và `pagerank_dir`; giữ toàn bộ cạnh trên đồ thị vô hướng `U`.",
        "6. Trong `graph/validate_graph.py` và `rag/graph_rag.py`: kiểm định chuẩn hóa cạnh đối xứng và cập nhật prompt Text2Cypher truy vấn không mũi tên cho quan hệ đối xứng.",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Kiểm toán hướng các cạnh trên đồ thị Person -> Person")
    ap.add_argument("--edges", type=Path, default=ROOT / "data" / "processed" / "graph" / "edges.csv")
    ap.add_argument("--persons", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=ROOT / "report" / "edge_direction_audit.md")
    args = ap.parse_args()

    persons_path = args.persons or (args.edges.parent / "nodes_person.csv")
    res = audit_edges(args.edges, persons_path)
    md = render_markdown(res)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md, encoding="utf-8")
    print(f"Đã ghi báo cáo kiểm toán: {args.out} ({res['total_edges']} cạnh)")
    for rel, tot, un, rec, gt, dup in res["sym_anomalies"]:
        print(f"  [SYM ANOMALY] {rel}: total={tot}, unordered={un}, recip={rec}, src>dst={gt}, dup={dup}")


if __name__ == "__main__":
    main()
