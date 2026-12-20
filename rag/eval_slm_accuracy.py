# -*- coding: utf-8 -*-
"""Chấm độ chính xác câu trả lời GraphRAG + SLM cục bộ (Ollama) trên bộ câu hỏi dữ kiện có đáp án kiểm chứng.

Mỗi câu có:
  must      : các cụm BẮT BUỘC xuất hiện trong câu trả lời (đáp án đúng, lấy từ hồ sơ nhiệm kỳ đã kiểm tra)
  forbid    : các cụm KHÔNG được xuất hiện (vd gọi chức vụ đã thôi là hiện tại)
Chấm tự động bằng khớp chuỗi (đã chuẩn hóa), sau đó người chấm đọc lại từng câu trả lời trong báo cáo Markdown.

Cách dùng:
  python rag/eval_slm_accuracy.py                 # dùng SLM (Ollama) nếu đang chạy
  python rag/eval_slm_accuracy.py --no-slm        # chỉ chế độ fallback có cấu trúc
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "rag"))

from graph_rag import GraphRAGEngine  # noqa: E402

QUESTIONS: list[dict] = json.loads((ROOT / "data" / "eval" / "slm_factual_questions.json").read_text(encoding="utf-8"))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower()
    s = s.replace("ủy ban nhân dân", "ubnd").replace("hội đồng nhân dân", "hđnd").replace("thành phố hồ chí minh", "tp.hcm")
    s = s.replace("tp. hồ chí minh", "tp.hcm").replace("tphcm", "tp.hcm").replace("tp hcm", "tp.hcm")
    return re.sub(r"\s+", " ", s)


def gpu_snapshot() -> str:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        return out
    except Exception:  # noqa: BLE001
        return "n/a"


def main() -> None:
    use_slm = "--no-slm" not in sys.argv
    model_override = None
    tag_override = None
    for i_arg, tok in enumerate(sys.argv[1:], 1):
        if tok == "--model" and i_arg + 1 < len(sys.argv):
            model_override = sys.argv[i_arg + 1]
        elif tok == "--tag" and i_arg + 1 < len(sys.argv):
            tag_override = sys.argv[i_arg + 1]
    engine = GraphRAGEngine(load_embedder=True)
    if model_override:
        engine.slm.model = model_override
    info = engine.slm.health(force=True)
    active = bool(use_slm and info["available"])
    if active:
        engine.slm.warmup()
    rows, n_ok = [], 0
    for i, q in enumerate(QUESTIONS, 1):
        t0 = time.perf_counter()
        res = engine.ask(q["question"], use_slm=active)
        gpu = gpu_snapshot() if active else ""
        ans = res["answer"] or ""
        a = norm(ans)
        miss = [m for m in q["must"] if not any(norm(alt) in a for alt in m.split("|"))]
        bad = [f for f in q.get("forbid", []) if norm(f) in a]
        ok = not miss and not bad
        n_ok += ok
        rows.append({**q, "answer": ans, "auto_ok": ok, "missing": miss, "forbidden_hit": bad,
                     "slm_used": res["slm_used"], "retrieval_ms": res["retrieval_ms"], "generation_ms": res["generation_ms"],
                     "latency_ms": round((time.perf_counter() - t0) * 1000), "gpu": gpu,
                     "anchors": [x["name"] for x in res["anchor_entities"]]})
        print(f"[{i:02d}] {'OK ' if ok else 'ERR'} {res['latency_ms']:>7.0f}ms gpu={gpu} | {q['question']}", flush=True)
        if miss or bad:
            print(f"      thiếu={miss} sai={bad}", flush=True)
    engine.close()

    tag = tag_override or ("slm" if active else "fallback")
    out_json = ROOT / "report" / f"eval_slm_accuracy_{tag}.json"
    out_json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    lat = sorted(r["latency_ms"] for r in rows)
    md = [
        f"# Độ chính xác GraphRAG + {'SLM ' + info['model'] if active else 'fallback có cấu trúc'} trên {len(rows)} câu hỏi dữ kiện",
        "",
        f"- Tự động (khớp đáp án bắt buộc, không chứa khẳng định sai): **{n_ok}/{len(rows)}**",
        f"- Độ trễ trung vị: **{lat[len(lat) // 2] / 1000:.1f} s**, lớn nhất {lat[-1] / 1000:.1f} s",
        "",
        "| # | Câu hỏi | Đáp án kiểm chứng | Tự động | Thiếu / Sai | Độ trễ (s) |",
        "|---:|---|---|:---:|---|---:|",
    ]
    for i, r in enumerate(rows, 1):
        md.append(f"| {i} | {r['question']} | {r['gold']} | {'✓' if r['auto_ok'] else '✗'} | "
                  f"{', '.join(r['missing'] + r['forbidden_hit']) or '–'} | {r['latency_ms'] / 1000:.1f} |")
    md += ["", "## Câu trả lời đầy đủ", ""]
    for i, r in enumerate(rows, 1):
        md += [f"### {i}. {r['question']}", "", f"*Đáp án kiểm chứng:* {r['gold']}", "", r["answer"].strip(), ""]
    (ROOT / "report" / f"eval_slm_accuracy_{tag}.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nTự động đúng: {n_ok}/{len(rows)} -> report/eval_slm_accuracy_{tag}.md")


if __name__ == "__main__":
    main()
