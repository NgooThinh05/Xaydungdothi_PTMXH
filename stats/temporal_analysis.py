# -*- coding: utf-8 -*-
"""Module phân tích xu hướng theo thời gian & quan hệ chính trị gia (2022–2026).

Đầu vào:
  - data/interim/news_docs.jsonl (đếm tổng bài báo theo năm/quý để chuẩn hóa tần suất)
  - data/processed/graph/nodes_person.csv, nodes_org.csv, nodes_position.csv, edges.csv
Đầu ra:
  - report/temporal_trends.md
  - report/figures/trends_by_year.png
  - report/figures/personnel_trends_quarterly.png
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
GRAPH_DIR = PROC_DIR / "graph"
CORPUS = ROOT / "data" / "interim" / "news_docs.jsonl"
REPORT = ROOT / "report"
FIG = REPORT / "figures"

EVENT_TYPES = ("CHI_DAO", "BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT",
               "CHU_TRI", "LAM_VIEC_VOI", "PHOI_HOP", "KIEM_TRA", "THANH_TRA",
               "BAO_CAO_DE_XUAT", "TIEP_GAP_MAT", "THAM_DU_CUNG")
PERSONNEL_TYPES = ("BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT")

SOE_KEYWORDS = (
    "tập đoàn",
    "tổng công ty",
    "petrovietnam",
    "viettel",
    "vietnam airlines",
    "evn",
    "vnpt",
    "mobifone",
    "vinacomin",
    "vinachem",
    "vinafood",
    "acv",
)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def valid_quarter(dt: str) -> tuple[str, str]:
    if len(dt) >= 7 and dt[:4].isdigit() and dt[5:7].isdigit():
        y = int(dt[:4])
        m = int(dt[5:7])
        if 2022 <= y <= 2026 and 1 <= m <= 12:
            return str(y), f"{y}-Q{(m - 1) // 3 + 1}"
    if len(dt) >= 4 and dt[:4].isdigit() and 2022 <= int(dt[:4]) <= 2026:
        return dt[:4], ""
    return "", ""


def split_org_names(raw: str) -> list[str]:
    if not raw:
        return []
    parts = [raw]
    for sep in ("↔", "→", ";", "|"):
        next_parts = []
        for p in parts:
            next_parts.extend(p.split(sep))
        parts = next_parts
    return [p.strip() for p in parts if p.strip()]


def is_soe_name(name: str, known_soe_names: set[str]) -> bool:
    low = name.lower().strip()
    if not low or "ngân hàng nhà nước" in low:
        return False
    if low in known_soe_names:
        return True
    return any(k in low for k in SOE_KEYWORDS)


def main():
    persons = {r["id"]: r for r in read_csv(GRAPH_DIR / "nodes_person.csv")}
    orgs_raw = read_csv(GRAPH_DIR / "nodes_org.csv") or read_csv(PROC_DIR / "nodes_org.csv")
    orgs = {r["id"]: r for r in orgs_raw}
    positions = {r["id"]: r for r in read_csv(GRAPH_DIR / "nodes_position.csv")}
    edges = read_csv(GRAPH_DIR / "edges.csv")

    # 1. Tổng số bài báo theo năm và quý (để chuẩn hóa, tránh lệch mật độ crawl)
    docs_by_year = Counter()
    docs_by_quarter = Counter()
    with CORPUS.open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            y, q = valid_quarter(d.get("date") or "")
            if y:
                docs_by_year[y] += 1
            if q:
                docs_by_quarter[q] += 1

    # 2. Sự kiện theo năm / quý & theo chính trị gia
    ev_by_year = defaultdict(Counter)
    ev_by_quarter = defaultdict(Counter)
    leader_by_year = defaultdict(Counter)
    pp_direct = Counter()
    soe_events = Counter()
    soe_persons: dict[str, set[str]] = defaultdict(set)
    inspection_edges = []

    known_soe_names = {
        o["name"].lower().strip()
        for o in orgs.values()
        if o.get("type") == "Doanh nghiệp nhà nước" and o.get("name")
    }
    soe_ids = {oid for oid, o in orgs.items() if o.get("type") == "Doanh nghiệp nhà nước"}

    for e in edges:
        rel = e["rel"]
        if rel in EVENT_TYPES:
            dt = e.get("event_date") or e.get("date") or ""
            y, q = valid_quarter(dt)
            if not y:
                y, q = valid_quarter(e.get("date") or "")
            if y:
                ev_by_year[y][rel] += 1
                if e["src_label"] == "Person":
                    leader_by_year[y][e["src"]] += 1
            if q:
                ev_by_quarter[q][rel] += 1
            if e["src"] in soe_ids:
                soe_events[orgs[e["src"]]["name"]] += 1
            if e["dst"] in soe_ids:
                soe_events[orgs[e["dst"]]["name"]] += 1
            for oname in split_org_names(e.get("org_name") or ""):
                if is_soe_name(oname, known_soe_names):
                    cnt_w = int(float(e.get("event_count") or e.get("weight") or 1))
                    soe_events[oname] += max(1, cnt_w)
                    if e["src"] in persons:
                        soe_persons[oname].add(e["src"])
                    if e["dst"] in persons:
                        soe_persons[oname].add(e["dst"])
            if rel in ("THANH_TRA", "KIEM_TRA"):
                inspection_edges.append(e)

        if e["src_label"] == "Person" and e["dst_label"] == "Person":
            pair = (e["src"], e["dst"], rel)
            pp_direct[pair] += 1

    # Bổ sung nhân sự có hồ sơ công tác tại Tập đoàn/DNNN trên nút Person
    for pid, p in persons.items():
        for oname in split_org_names(p.get("co_quan") or ""):
            if is_soe_name(oname, known_soe_names):
                soe_persons[oname].add(pid)
                soe_events.setdefault(oname, 0)

    # 3. Phân tích đồng công tác (2 chính trị gia cùng làm việc tại 1 cơ quan trong cùng giai đoạn)
    cowork_orgs: dict[tuple[str, str], set[str]] = defaultdict(set)
    for e in edges:
        if e["rel"] == "CUNG_CO_QUAN" and e["src"] in persons and e["dst"] in persons:
            pair = tuple(sorted((e["src"], e["dst"])))
            found_any = False
            raw_ej = e.get("events_json") or ""
            if raw_ej:
                try:
                    for ev in json.loads(raw_ej):
                        for oname in split_org_names(ev.get("org_name") or ""):
                            cowork_orgs[pair].add(oname)
                            found_any = True
                except Exception:
                    pass
            if not found_any:
                for oname in split_org_names(e.get("org_name") or ""):
                    cowork_orgs[pair].add(oname)
                    found_any = True
            if not found_any:
                cowork_orgs[pair].add("Cơ quan chung")

    # Fallback cho lược đồ đa loại nút cũ (nếu tồn tại cạnh GIU_CHUC_VU + nodes_position)
    if not cowork_orgs and positions:
        org_tenures = defaultdict(list)
        for e in edges:
            if e["rel"] == "GIU_CHUC_VU" and e["dst"] in positions:
                pos = positions[e["dst"]]
                oid = pos["org_id"]
                s_yr = int(e["start"][:4]) if (e.get("start") or "")[:4].isdigit() else None
                e_yr = int(e["end"][:4]) if (e.get("end") or "")[:4].isdigit() else (2026 if e.get("current") == "True" else s_yr)
                org_tenures[oid].append((e["src"], s_yr, e_yr, pos["name"]))

        for oid, items in org_tenures.items():
            if len(items) > 40:
                continue
            by_p = {}
            for pid, sy, ey, _ in items:
                if pid not in by_p:
                    by_p[pid] = (sy, ey)
            pids = sorted(by_p)
            oname = orgs.get(oid, {}).get("name", oid)
            for i in range(len(pids)):
                for j in range(i + 1, len(pids)):
                    p1, p2 = pids[i], pids[j]
                    s1, e1 = by_p[p1]
                    s2, e2 = by_p[p2]
                    if s1 and e1 and s2 and e2 and max(s1, s2) <= min(e1, e2):
                        cowork_orgs[(p1, p2)].add(oname)

    cowork_pairs = Counter({pair: len(org_set) for pair, org_set in cowork_orgs.items()})

    # 4. Xuất báo cáo Markdown
    years = sorted(docs_by_year)
    quarters = sorted(q for q in docs_by_quarter if docs_by_quarter[q] >= 15)

    lines = [
        "# Phân tích Xu hướng Thời gian & Quan hệ Chính trị gia (2022–2026)",
        "",
        "## 1. Tổng quan độ phủ dữ liệu & Chuẩn hóa theo năm",
        "",
        "Do mật độ bài báo khác nhau giữa các năm, bảng dưới trình bày cả **số lượng thô** và **tần suất chuẩn hóa (số sự kiện / 1.000 bài báo)**.",
        "",
        "| Năm | Bài báo | Tổng sự kiện | Tần suất / 1.000 bài | CHI_DAO | BO_NHIEM | DIEU_DONG | MIEN_NHIEM | KY_LUAT | KIEM_TRA/THANH_TRA |",
        "|:---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for y in years:
        nd = docs_by_year[y]
        tot = sum(ev_by_year[y].values())
        rate = tot * 1000 / nd if nd else 0.0
        c = ev_by_year[y]
        insp = c["KIEM_TRA"] + c["THANH_TRA"]
        lines.append(
            f"| {y} | {nd:,} | {tot:,} | {rate:.1f} | {c['CHI_DAO']} | {c['BO_NHIEM']} | "
            f"{c['DIEU_DONG']} | {c['MIEN_NHIEM']} | {c['KY_LUAT']} | {insp} |"
        )

    lines += [
        "",
        "## 2. Xu hướng biến động nhân sự theo quý (chuẩn hóa / 1.000 bài báo)",
        "",
        "| Quý | Bài báo | BO_NHIEM (/1k) | DIEU_DONG (/1k) | MIEN_NHIEM (/1k) | KY_LUAT (/1k) |",
        "|:---:|---:|---:|---:|---:|---:|",
    ]
    for q in quarters:
        nd = docs_by_quarter[q]
        c = ev_by_quarter[q]
        lines.append(
            f"| {q} | {nd:,} | {c['BO_NHIEM']} ({c['BO_NHIEM']*1000/nd:.1f}) | "
            f"{c['DIEU_DONG']} ({c['DIEU_DONG']*1000/nd:.1f}) | "
            f"{c['MIEN_NHIEM']} ({c['MIEN_NHIEM']*1000/nd:.1f}) | "
            f"{c['KY_LUAT']} ({c['KY_LUAT']*1000/nd:.1f}) |"
        )

    lines += ["", "## 3. Top chính trị gia hoạt động nổi bật theo từng năm", ""]
    for y in years:
        if sum(leader_by_year[y].values()) == 0:
            continue
        top5 = leader_by_year[y].most_common(8)
        items_str = ", ".join(f"**{persons[pid]['name']}** ({cnt})" for pid, cnt in top5 if pid in persons)
        lines.append(f"- **Năm {y}:** {items_str}")

    lines += [
        "",
        "## 4. Tập đoàn trọng điểm (Doanh nghiệp nhà nước) trong mạng",
        "",
        f"Tổng số Tập đoàn / DNNN xuất hiện trong mạng sự kiện & hồ sơ lãnh đạo: **{len(soe_events)}**.",
        "",
        "| Tập đoàn / Tổng công ty | Số lượt sự kiện liên quan | Số lãnh đạo liên kết |",
        "|---|---:|---:|",
    ]
    for oname, cnt in sorted(soe_events.items(), key=lambda x: (-x[1], -len(soe_persons[x[0]]), x[0]))[:20]:
        lines.append(f"| {oname} | {cnt} | {len(soe_persons[oname])} |")

    lines += [
        "",
        "## 5. Top cặp chính trị gia có quan hệ đồng công tác cùng thời kỳ (`CUNG_CO_QUAN`)",
        "",
        f"Tổng số cặp chính trị gia có cạnh đồng công tác cùng giai đoạn: **{len(cowork_pairs):,}**.",
        "",
        "| Chính trị gia A | Chính trị gia B | Số cơ quan làm chung | Cơ quan tiêu biểu |",
        "|---|---|---:|---|",
    ]
    for (p1, p2), cnt in sorted(cowork_pairs.items(), key=lambda x: (-x[1], x[0]))[:15]:
        if p1 in persons and p2 in persons:
            sample_orgs = "; ".join(sorted(cowork_orgs[(p1, p2)])[:3])
            lines.append(f"| {persons[p1]['name']} | {persons[p2]['name']} | {cnt} | {sample_orgs} |")

    REPORT.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    out_md = REPORT / "temporal_trends.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 5. Vẽ biểu đồ
    if years:
        fig, ax = plt.subplots(figsize=(9, 4.8))
        x = range(len(years))
        for rel, color in [("CHI_DAO", "#1f77b4"), ("BO_NHIEM", "#2ca02c"), ("DIEU_DONG", "#ff7f0e"), ("KY_LUAT", "#d62728")]:
            vals = [ev_by_year[y][rel] * 1000 / docs_by_year[y] if docs_by_year[y] else 0 for y in years]
            ax.plot(x, vals, marker="o", linewidth=2, label=rel, color=color)
        ax.set_xticks(list(x))
        ax.set_xticklabels(years)
        ax.set_ylabel("Số sự kiện / 1.000 bài báo")
        ax.set_title("Xu hướng sự kiện chính trị – nhân sự theo năm (chuẩn hóa)")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "trends_by_year.png", dpi=150)
        plt.close(fig)

    if quarters:
        fig, ax = plt.subplots(figsize=(10, 4.8))
        x = range(len(quarters))
        for rel, color in [("BO_NHIEM", "#2ca02c"), ("DIEU_DONG", "#ff7f0e"), ("MIEN_NHIEM", "#9467bd"), ("KY_LUAT", "#d62728")]:
            vals = [ev_by_quarter[q][rel] * 1000 / docs_by_quarter[q] if docs_by_quarter[q] else 0 for q in quarters]
            ax.plot(x, vals, marker="o", linewidth=2, label=rel, color=color)
        ax.set_xticks(list(x))
        ax.set_xticklabels(quarters, rotation=35, ha="right")
        ax.set_ylabel("Số sự kiện / 1.000 bài báo")
        ax.set_title("Biến động nhân sự theo quý (chuẩn hóa / 1.000 bài báo)")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIG / "personnel_trends_quarterly.png", dpi=150)
        plt.close(fig)

    print(f"Đã xuất báo cáo xu hướng -> {out_md}")
    print(f"Đã xuất biểu đồ -> {FIG / 'trends_by_year.png'}, {FIG / 'personnel_trends_quarterly.png'}")
    print(f"Tổng số nút DNNN: {len(soe_ids)}, tổng cạnh THANH_TRA+KIEM_TRA: {len(inspection_edges)}")


if __name__ == "__main__":
    main()
