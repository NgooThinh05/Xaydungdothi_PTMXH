"""Tầng 2: trích xuất sự kiện bằng SLM (<= 9B) qua Ollama trên văn bản đã neo thực thể bằng luật/từ điển.

Prompt/schema dùng chung ở ie_common.py. Bản chạy GPU Kaggle (vLLM/transformers): kaggle/ie_runner.py.

  python extraction/slm_event_extract.py pilot [--model qwen2.5:7b] [--no-hints]
      -> data/eval/ie_pilot/pred_slm_<model>[_nohint].jsonl  (chấm bằng ie_pilot_eval.py score)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "data" / "eval" / "ie_pilot"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ie_common import SCHEMA, build_messages, parse_output  # noqa: E402


def call(base, model, context, sentence, hints, timeout=180):
    import httpx

    r = httpx.post(f"{base}/api/chat", json={"model": model, "messages": build_messages(context, sentence, hints),
                                             "stream": False, "format": SCHEMA,
                                             "options": {"temperature": 0, "num_ctx": 4096}}, timeout=timeout)
    r.raise_for_status()
    return parse_output(r.json()["message"]["content"])


def pilot(model, base, use_hints):
    gold = [json.loads(l) for l in (DIR / "gold.jsonl").open(encoding="utf-8")]
    reg = {json.loads(l)["sid"]: json.loads(l) for l in (DIR / "pred_regex.jsonl").open(encoding="utf-8") if l.strip()}
    out_p = DIR / f"pred_slm_{model.replace(':', '-')}{'' if use_hints else '_nohint'}.jsonl"
    done = {json.loads(l)["sid"] for l in out_p.open(encoding="utf-8") if l.strip()} if out_p.exists() else set()
    t0, n = time.time(), 0
    with out_p.open("a", encoding="utf-8") as f:
        for g in gold:
            if g["sid"] in done:
                continue
            hints = [f"{e['type']}: {e['text']}" for e in reg.get(g["sid"], {}).get("entities", [])] if use_hints else []
            try:
                res = call(base, model, g["context"], g["sentence"], hints)
            except Exception as e:  # noqa: BLE001
                res = {"entities": [], "events": [], "error": str(e)[:200]}
            f.write(json.dumps({"sid": g["sid"], **res}, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
            print(f"{g['sid']} {len(res['events'])} ev  ({(time.time()-t0)/n:.1f}s/câu)", flush=True)
    print("->", out_p)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--base", default="http://localhost:11434")
    ap.add_argument("--no-hints", action="store_true")
    a = ap.parse_args()
    if a.cmd == "pilot":
        pilot(a.model, a.base, not a.no_hints)
