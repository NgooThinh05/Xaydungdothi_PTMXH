"""Lấy mẫu phân tầng câu cho tập chuẩn thí điểm trích xuất thông tin (NER + sự kiện).

Tầng A: câu có ứng viên tên người hoặc chức danh (100)
Tầng B: câu có động từ sự kiện nhưng không có tên người/chức danh (30) – kiểm tra sự kiện cấp cơ quan, đại từ
Tầng C: câu ngẫu nhiên (20)
Mỗi câu kèm 2 câu trước làm ngữ cảnh (để giải đại từ / chức danh đứng một mình).
"""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ner_link import NAME_RE, TITLE_ANY_RE

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "eval" / "ie_pilot" / "sample.jsonl"
EVT = re.compile(r"(?<!\w)(chủ trì|chỉ đạo|yêu cầu|đề nghị|giao|bổ nhiệm|điều động|miễn nhiệm|bầu|kỷ luật|khai trừ|cách chức|"
                 r"thanh tra|kiểm tra|làm việc với|tiếp|hội đàm|điện đàm|hội kiến|ký|ban hành|khởi tố|bắt|truy tố|xét xử|"
                 r"trao|phối hợp|dự|phát biểu|nhấn mạnh)(?!\w)")
random.seed(2026)
lines = (ROOT / "data" / "interim" / "news_docs.jsonl").read_text(encoding="utf-8").splitlines()
A, B, C = [], [], []
for l in random.sample(lines, 2500):
    d = json.loads(l)
    for i, s in enumerate(d["sents"]):
        if not (40 <= len(s) <= 330):
            continue
        rec = {"doc_id": d["doc_id"], "sent_idx": i, "date": d.get("date", ""), "url": d.get("url", ""),
               "context": d["sents"][max(0, i - 2):i], "sentence": s}
        if NAME_RE.search(s) or TITLE_ANY_RE.search(s):
            A.append(rec)
        elif EVT.search(s):
            B.append(rec)
        C.append(rec)
pick, seen = [], set()
for pool, n, tag in ((A, 100, "A"), (B, 30, "B"), (C, 20, "C")):
    random.shuffle(pool)
    k = 0
    for r in pool:
        key = (r["doc_id"], r["sent_idx"])
        if key in seen or any(p["doc_id"] == r["doc_id"] for p in pick if p["stratum"] == tag and k > 60):
            continue
        seen.add(key); pick.append({**r, "stratum": tag}); k += 1
        if k == n:
            break
for j, r in enumerate(pick):
    r["sid"] = f"S{j+1:03d}"
OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in pick) + "\n", encoding="utf-8")
print(len(pick), {t: sum(r["stratum"] == t for r in pick) for t in "ABC"})
