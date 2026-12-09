"""Tập chuẩn thí điểm IE (150 câu) + đánh giá P/R/F1 cho các hệ trích xuất.

  python extraction/ie_pilot_eval.py build    # gộp sample.jsonl + labels_b*.tsv -> gold.jsonl + review.csv
  python extraction/ie_pilot_eval.py regex    # chạy baseline luật/regex -> pred_regex.jsonl
  python extraction/ie_pilot_eval.py score pred_regex.jsonl [pred_x.jsonl ...]
  python extraction/ie_pilot_eval.py current --mode fast --mode selective --split all

Quy ước nhãn (labels_b*.tsv: sid <TAB> thực thể <TAB> sự kiện):
  thực thể  P:tên | O:tên cơ quan | F:người nước ngoài (bỏ qua khi chấm)
  sự kiện   LOẠI|chủ thể|đối tượng|vai trò-ghi chú ; ...   chủ thể "~X" = chức danh/đại từ chưa xác định tên
File pred_*.jsonl: {"sid", "entities":[{"type","text"}], "events":[{"type","agent","agent_alt","target"}]}
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
DIR = Path(os.environ.get("IE_PILOT_DIR") or ROOT / "data" / "eval" / "ie_pilot")
GIU = "GIU_CHUC_VU"
SPEECH = "PHAT_BIEU"
TYPE_MAP = {"TIEP_GAP_MAT": "TIEP_GAP", "THAM_DU_CUNG": "THAM_DU"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower().replace("~", "")
    s = re.sub(r"\bủy ban nhân dân\b", "ubnd", s)
    s = re.sub(r"\bhội đồng nhân dân\b", "hđnd", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def overlap(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / max(1, min(len(ta), len(tb))) >= 0.6


# ----------------------------------------------------------------- build
def build():
    sample = {json.loads(l)["sid"]: json.loads(l) for l in (DIR / "sample.jsonl").open(encoding="utf-8")}
    gold = {}
    for f in sorted(DIR.glob("labels_b*.tsv")):
        for line in f.open(encoding="utf-8"):
            if not line.strip():
                continue
            parts = line.rstrip("\n").split("\t") + ["", ""]
            sid, ents, evs = parts[0], parts[1], parts[2]
            E = []
            for x in filter(None, (t.strip() for t in ents.split(";"))):
                k, _, v = x.partition(":")
                E.append({"type": {"P": "PER", "O": "ORG", "F": "PER_FOREIGN"}[k], "text": v.strip()})
            V = []
            for x in filter(None, (t.strip() for t in evs.split(";"))):
                f4 = (x.split("|") + ["", "", "", ""])[:4]
                V.append({"type": f4[0], "agent": f4[1], "target": f4[2], "role": f4[3]})
            gold[sid] = {**sample[sid], "entities": E, "events": V, "review": "silver"}
    missing = set(sample) - set(gold)
    assert not missing, missing
    with (DIR / "gold.jsonl").open("w", encoding="utf-8") as out:
        for sid in sorted(gold):
            out.write(json.dumps(gold[sid], ensure_ascii=False) + "\n")
    # file duyệt: 1 dòng / nhãn, cột ok để người duyệt điền 1/0, cột fix để sửa
    with (DIR / "review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sid", "kind", "type", "agent_or_text", "target", "role", "ok", "fix", "sentence"])
        for sid in sorted(gold):
            g = gold[sid]
            rows = [("ENT", e["type"], e["text"], "", "") for e in g["entities"]]
            rows += [("EVENT", v["type"], v["agent"], v["target"], v["role"]) for v in g["events"]]
            if not rows:
                rows = [("NONE", "", "", "", "")]
            for i, r in enumerate(rows):
                w.writerow([sid, *r, "", "", g["sentence"] if i == 0 else ""])
    n_e = sum(len(g["entities"]) for g in gold.values())
    n_v = sum(len(g["events"]) for g in gold.values())
    print(f"gold: {len(gold)} câu, {n_e} thực thể, {n_v} sự kiện -> {DIR/'gold.jsonl'}, {DIR/'review.csv'}")


# ----------------------------------------------------------------- regex baseline
def run_regex():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from ner_link import DocContext, Linker, analyse_sentence
    from relations import extract_sentence, name_of

    lk = Linker()
    docs_needed = {}
    gold = [json.loads(l) for l in (DIR / "gold.jsonl").open(encoding="utf-8")]
    for g in gold:
        docs_needed.setdefault(g["doc_id"], []).append(g)
    docs = {}
    for line in (ROOT / "data" / "interim" / "news_docs.jsonl").open(encoding="utf-8"):
        if line[17:29] in docs_needed or json.loads(line)["doc_id"] in docs_needed:
            d = json.loads(line)
            docs[d["doc_id"]] = d
    out = []
    for doc_id, gs in docs_needed.items():
        d = docs[doc_id]
        ctx = DocContext()
        want = {g["sent_idx"]: g["sid"] for g in gs}
        for i, s in enumerate(d["sents"][: max(want) + 1]):
            ms = analyse_sentence(s, lk, ctx, d.get("date", ""))
            if i not in want:
                continue
            ents = [{"type": m.kind, "text": m.text} for m in ms if not (m.kind == "PER" and m.via == "coref")]
            evs = []
            for r in extract_sentence(s, ms):
                t = TYPE_MAP.get(r["rel"], r["rel"])
                evs.append({"type": t, "agent": name_of(lk, r["src"]), "agent_alt": r["src_text"],
                            "target": name_of(lk, r["dst"]), "target_alt": r.get("dst_text", "")})
                if r["rel"] == "THAM_DU_CUNG":  # cả hai người cùng dự
                    evs.append({"type": t, "agent": name_of(lk, r["dst"]), "agent_alt": r["dst_text"], "target": ""})
            for m in ms:
                if m.kind == "PER" and m.via != "coref":
                    for role, oid in m.roles:
                        evs.append({"type": GIU, "agent": name_of(lk, m.id), "agent_alt": m.text,
                                    "target": name_of(lk, oid), "role": role})
            out.append({"sid": want[i], "entities": ents, "events": evs})
    p = DIR / "pred_regex.jsonl"
    p.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in sorted(out, key=lambda x: x["sid"])) + "\n",
                 encoding="utf-8")
    print("->", p)


# ----------------------------------------------------------------- score
def prf(tp, n_pred, n_gold):
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_gold if n_gold else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def agent_ok(g, p):
    ga = g["agent"]
    cands = [p.get("agent", ""), p.get("agent_alt", "")]
    if ga.startswith("~"):  # chức danh chưa rõ tên: chấp nhận nếu bên dự đoán có chủ thể là người/chức danh tương ứng
        return any(overlap(ga, c) for c in cands) or bool(p.get("agent_coref"))
    return any(overlap(ga, c) for c in cands)


def match_events(G, P, with_target):
    used, tp = set(), 0
    for g in G:
        for j, p in enumerate(P):
            if j in used or p["type"] != g["type"] or not agent_ok(g, p):
                continue
            if with_target and g["target"]:
                if not any(overlap(g["target"], p.get(k, "")) for k in ("target", "target_alt")):
                    continue
            used.add(j)
            tp += 1
            break
    return tp


def score_predictions(gold, pred, *, include_exact_org=False):
    res = {}
    entity_metrics = [("PER", "PER"), ("ORG", "ORG")]
    if include_exact_org:
        entity_metrics.append(("ORG_EXACT", "ORG"))
    for metric, typ in entity_metrics:
        tp = npred = ngold = 0
        for sid, g in gold.items():
            G = [e["text"] for e in g["entities"] if e["type"] == typ]
            F = [e["text"] for e in g["entities"] if e["type"] == "PER_FOREIGN"]
            Pp = [e["text"] for e in pred.get(sid, {}).get("entities", []) if e["type"] == typ]
            Pp = [x for x in Pp if not any(overlap(x, f) for f in F)]
            matches = overlap if metric == "ORG" else lambda a, b: norm(a) == norm(b)
            used = set()
            for x in G:
                j = next((j for j, y in enumerate(Pp) if j not in used and matches(x, y)), None)
                if j is not None:
                    used.add(j)
                    tp += 1
            npred += len(Pp)
            ngold += len(G)
        res[metric] = prf(tp, npred, ngold)

    for name, sel in (("EVENT", lambda t: t not in (GIU, SPEECH)), ("GIU_CHUC_VU", lambda t: t == GIU),
                      ("PHAT_BIEU", lambda t: t == SPEECH)):
        for wt in (False, True):
            tp = npred = ngold = 0
            for sid, g in gold.items():
                G = [v for v in g["events"] if sel(v["type"])]
                Pp = [v for v in pred.get(sid, {}).get("events", []) if sel(v["type"])]
                tp += match_events(G, Pp, wt)
                npred += len(Pp)
                ngold += len(G)
            res[name + ("+target" if wt else "")] = (*prf(tp, npred, ngold), ngold)
    return res


def read_predictions(path):
    with path.open(encoding="utf-8") as source:
        rows = (json.loads(line) for line in source if line.strip())
        return {row["sid"]: row for row in rows}


def score(files):
    gold = read_predictions(DIR / "gold.jsonl")
    predictions = {fn: read_predictions(DIR / fn) for fn in files}
    rows = [(fn, score_predictions(gold, pred)) for fn, pred in predictions.items()]
    keys = list(rows[0][1])
    print(f"{'metric':22s}" + "".join(f"{fn[:26]:>28s}" for fn, _ in rows))
    for k in keys:
        line = f"{k:22s}"
        for _, res in rows:
            v = res[k]
            line += f"   P={v[0]:.2f} R={v[1]:.2f} F={v[2]:.2f}"
        print(line + (f"   (gold n={rows[0][1][k][3]})" if len(rows[0][1][k]) > 3 else ""))
    # theo loại sự kiện: recall
    print("\nRecall theo loại sự kiện (khớp loại + chủ thể):")
    types = sorted({v["type"] for g in gold.values() for v in g["events"]})
    for t in types:
        line = f"  {t:18s}"
        for pred in predictions.values():
            G = [(sid, v) for sid, g in gold.items() for v in g["events"] if v["type"] == t]
            tp = sum(match_events([v], [p for p in pred.get(sid, {}).get("events", []) if p["type"] == t], False)
                     for sid, v in G)
            line += f"  {tp:3d}/{len(G):<3d}"
        print(line)


def current(modes, split):
    """Đánh giá API đang triển khai, không ghi đè dự đoán hay nhãn.

    Chia theo bài để câu từ cùng bài luôn ở cùng nhóm. Nhãn pilot là nhãn bạc,
    và tập holdout chỉ giữ riêng với đợt sửa mã mới.
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from vnpol_ie import PipelineConfig, VNPolIEPipeline

    gold = read_predictions(DIR / "gold.jsonl")
    if split != "all":
        holdout = split == "holdout"
        gold = {sid: g for sid, g in gold.items()
                if (hashlib.sha256(g["doc_id"].encode()).digest()[0] % 3 == 0) == holdout}
    for mode in modes:
        start = perf_counter()
        extracted = VNPolIEPipeline(PipelineConfig(mode=mode)).extract_batch(list(gold.values()))
        seconds = perf_counter() - start
        pred = {}
        for sid, result in zip(gold, extracted, strict=True):
            entities = [{"type": entity.kind, "text": entity.text} for entity in result.entities]
            events = []
            for relation in result.relations:
                typ = TYPE_MAP.get(relation.rel, relation.rel)
                events.append({"type": typ, "agent": relation.src_text, "target": relation.dst_text})
                if relation.rel == "THAM_DU_CUNG":
                    events.append({"type": typ, "agent": relation.dst_text, "target": ""})
            pred[sid] = {"entities": entities, "events": events}
        routed = sum(result.routed_to_vncorenlp for result in extracted)
        print(f"{mode} | {split}: {len(gold)} câu, {routed} câu VnCoreNLP, {seconds:.2f} giây")
        for metric, (p, r, f1, *_) in score_predictions(gold, pred, include_exact_org=True).items():
            print(f"  {metric:20s} P={p:7.2%} R={r:7.2%} F1={f1:7.2%}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build":
        build()
    elif cmd == "regex":
        run_regex()
    elif cmd == "score":
        score(sys.argv[2:])
    elif cmd == "current":
        parser = argparse.ArgumentParser(description="Chấm API hiện tại trên tập IE Pilot")
        parser.add_argument("--mode", choices=("fast", "selective", "full_vncorenlp"), action="append")
        parser.add_argument("--split", choices=("all", "dev", "holdout"), default="all")
        args = parser.parse_args(sys.argv[2:])
        current(args.mode or ["fast"], args.split)
