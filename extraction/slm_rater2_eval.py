"""Dùng SLM <= 9B (Qwen2.5-7B-Instruct qua Ollama) làm người chấm độc lập thứ 2 (Rater 2)
để kiểm định chéo chất lượng cạnh trích xuất & tính hệ số đồng thuận Cohen's Kappa / PABAK / Gwet's AC1.

Đầu vào : data/eval/self_review_claude.csv (104 mẫu, không truyền nhãn Rater 1 cho SLM)
Ngữ cảnh: tra cứu Tiêu đề + 1-2 câu liền trước từ data/interim/news_docs.jsonl (theo URL bài báo)
          và chức vụ/cơ quan từ data/processed/graph/nodes_person.csv để giải đồng tham chiếu chức danh.
Đầu ra  : data/eval/self_review_slm_rater2.csv
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.slm_client import SLMClient  # noqa: E402

SRC_CSV = ROOT / "data" / "eval" / "self_review_claude.csv"
OUT_CSV = ROOT / "data" / "eval" / "self_review_slm_rater2.csv"
CORPUS_JSONL = ROOT / "data" / "interim" / "news_docs.jsonl"
PERSONS_CSV = ROOT / "data" / "processed" / "graph" / "nodes_person.csv"

SYS_PROMPT = (
    "Bạn là chuyên gia kiểm định chất lượng Đồ thị Tri thức tiếng Việt (miền Chính trị - Hành chính).\n"
    "Cho 1 bộ ba (Chủ thể, Quan hệ, Đối tượng) và câu bằng chứng báo chí gốc (kèm tiêu đề bài báo nếu có).\n"
    "Hãy chấm label = 1 nếu câu bằng chứng xác nhận đúng loại quan hệ, đúng chiều Chủ thể -> Đối tượng "
    "(chấp nhận đồng tham chiếu chức danh như Thủ tướng/Chính phủ/Bộ Chính trị, viết tắt UBND/HĐND/MTTQ, và 'chỉ định'/'phê chuẩn' cho BO_NHIEM/MIEN_NHIEM); "
    "ngược lại chấm label = 0.\n"
    'Chỉ trả về JSON đúng định dạng: {"label": 1} hoặc {"label": 0}.'
)


def load_person_roles() -> dict[str, str]:
    roles: dict[str, str] = {}
    if not PERSONS_CSV.exists():
        return roles
    with PERSONS_CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            info = "; ".join(
                x for x in (r.get("chuc_vu"), r.get("co_quan"), r.get("danh_sach_chuc_vu")) if x
            )
            if info:
                roles[r["id"]] = info[:260]
    return roles


def load_article_contexts(target_urls: set[str]) -> dict[str, dict]:
    ctx_map: dict[str, dict] = {}
    if not CORPUS_JSONL.exists() or not target_urls:
        return ctx_map
    with CORPUS_JSONL.open(encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
            except Exception:
                continue
            u = (d.get("url") or "").strip()
            if u in target_urls:
                ctx_map[u] = {
                    "title": (d.get("title") or "").strip(),
                    "date": (d.get("date") or "").strip(),
                    "text": (d.get("text") or d.get("content") or "").strip(),
                }
                if len(ctx_map) >= len(target_urls):
                    break
    return ctx_map


def extract_prev_context(article_text: str, evidence: str, max_chars: int = 360) -> str:
    if not article_text or not evidence:
        return ""
    snippet = evidence.strip()[:55]
    pos = article_text.find(snippet)
    if pos <= 0:
        # Thử tìm đoạn giữa của câu bằng chứng
        mid = evidence.strip()[15:70]
        pos = article_text.find(mid) if len(mid) >= 20 else -1
    if pos > 0:
        before = article_text[max(0, pos - max_chars) : pos].strip()
        # Cắt gọn về ranh giới câu gần nhất
        sents = re.split(r"(?<=[.!?])\s+", before)
        return " ".join(sents[-2:]).strip()[-max_chars:]
    # Fallback: lấy câu mở đầu bài báo (sapo)
    sents = re.split(r"(?<=[.!?])\s+", article_text[:600].strip())
    return " ".join(sents[:2]).strip()[:max_chars]


def judge_row(
    base_url: str,
    model: str,
    row: dict,
    article_ctx: dict | None,
    person_roles: dict[str, str],
) -> int:
    parts = [
        f"Quan hệ: {row['rel']}",
        f"Chủ thể (src): {row['src_name']}",
        f"Đối tượng (dst): {row['dst_name']}",
    ]
    if article_ctx and article_ctx.get("title"):
        parts.append(f"Tiêu đề bài báo: {article_ctx['title']}")
    if article_ctx and article_ctx.get("text"):
        prev_ctx = extract_prev_context(article_ctx["text"], row.get("evidence", ""))
        if prev_ctx:
            parts.append(f"Ngữ cảnh câu liền trước: {prev_ctx}")
    src_role = person_roles.get(row.get("src", ""), "")
    dst_role = person_roles.get(row.get("dst", ""), "")
    if src_role:
        parts.append(f"Hồ sơ Chủ thể ({row['src_name']}): {src_role}")
    if dst_role:
        parts.append(f"Hồ sơ Đối tượng ({row['dst_name']}): {dst_role}")
    parts.append(f"Câu bằng chứng: {row['evidence'][:450]}")

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYS_PROMPT},
            {"role": "user", "content": "\n".join(parts)},
        ],
        "stream": False,
        "keep_alive": "15m",
        "format": "json",
        "options": {"temperature": 0.0, "num_predict": 24, "num_ctx": 3072},
    }
    try:
        r = httpx.post(f"{base_url}/api/chat", json=payload, timeout=45.0)
        r.raise_for_status()
        content = (r.json().get("message") or {}).get("content", "").strip()
        data = json.loads(content)
        if "label" not in data:
            return -1
        val = int(data["label"])
        return 1 if val == 1 else (0 if val == 0 else -1)
    except Exception:
        return -1


def main():
    slm = SLMClient()
    st = slm.health(force=True)
    if not st["available"]:
        raise SystemExit(f"Ollama SLM không sẵn sàng: {st['note']}")
    model = st["model"]
    base_url = st["base_url"]
    slm.warmup()
    print(f"Chấm chéo độc lập (có ngữ cảnh bài báo) bằng SLM <= 9B: {model} ({base_url})", flush=True)

    with SRC_CSV.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    target_urls = {(r.get("source") or "").strip() for r in rows if (r.get("source") or "").strip()}
    article_map = load_article_contexts(target_urls)
    person_roles = load_person_roles()
    print(f"Đã nạp ngữ cảnh cho {len(article_map)}/{len(target_urls)} bài báo gốc và {len(person_roles)} hồ sơ chức vụ.", flush=True)

    out_rows = []
    valid = 0
    for idx, r in enumerate(rows, 1):
        art_ctx = article_map.get((r.get("source") or "").strip())
        lab2 = judge_row(base_url, model, r, art_ctx, person_roles)
        if lab2 in (0, 1):
            valid += 1
        out_rows.append({
            "rel": r["rel"],
            "src_name": r["src_name"],
            "dst_name": r["dst_name"],
            "role": r.get("role", ""),
            "evidence": r["evidence"],
            "source": r.get("source", ""),
            "src": r["src"],
            "dst": r["dst"],
            "label": str(lab2) if lab2 in (0, 1) else "",
        })
        if idx % 20 == 0 or idx == len(rows):
            print(f"  Đã chấm {idx}/{len(rows)} mẫu (hợp lệ: {valid})", flush=True)

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)
    print(f"Đã lưu kết quả Rater 2 (SLM {model}): {OUT_CSV}", flush=True)


if __name__ == "__main__":
    main()
