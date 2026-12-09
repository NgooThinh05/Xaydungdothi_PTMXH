"""Xây dựng Vector Index cục bộ (NumPy Cosine + paraphrase-multilingual-MiniLM-L12-v2) cho Đồ thị 1 loại nút (:Person).

Tạo 3 collections trong data/vector_store/:
  1. kg_nodes       : Toàn bộ ~2.500 nút Person trong GCC (kèm chức vụ, cơ quan, tỉnh thành, danh sách nhiệm kỳ, cộng đồng, SNA)
  2. kg_events      : Các cạnh sự kiện & quan hệ có câu bằng chứng báo chí giữa các Person
  3. kg_communities : Tóm tắt các cộng đồng Chính trị gia Louvain phục vụ Global Search
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sys.modules.setdefault("kernels", None)
from sentence_transformers import SentenceTransformer  # noqa: E402
import torch  # noqa: E402

from rag.slm_client import SLMClient  # noqa: E402
from rag.vector_store import LocalVectorStore  # noqa: E402

GRAPH_DIR = ROOT / "data" / "processed" / "graph"
REPORT_DIR = ROOT / "report"
VECTOR_DIR = ROOT / "data" / "vector_store"
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build_documents(use_slm_summary: bool = False) -> tuple[list[dict], list[dict], list[dict]]:
    sna_by_id = {r["id"]: r for r in read_csv(GRAPH_DIR / "node_sna_metrics.csv")}
    person_rows = read_csv(GRAPH_DIR / "nodes_person.csv")
    person_by_id = {r["id"]: r for r in person_rows}

    # --- 1) kg_nodes: Toàn bộ nút Person trong đồ thị ---
    node_docs: list[dict] = []
    for nid, r in person_by_id.items():
        sna = sna_by_id.get(nid, {})
        parts = [f"{r.get('name', nid)} (Person)"]
        if r.get("chuc_vu"):
            parts.append(f"Chức vụ: {r['chuc_vu']}")
        if r.get("co_quan"):
            parts.append(f"Cơ quan: {r['co_quan']}")
        if r.get("tinh_thanh"):
            parts.append(f"Địa phương: {r['tinh_thanh']}")
        if r.get("danh_sach_chuc_vu"):
            parts.append(f"Quá trình công tác: {r['danh_sach_chuc_vu']}")
        if r.get("birth_year"):
            parts.append(f"Sinh năm {r['birth_year']}")
        if r.get("wiki_summary"):
            parts.append(f"Tóm tắt: {r['wiki_summary'][:350]}")
        cname = sna.get("community_name") or ""
        if cname:
            parts.append(f"Cộng đồng: {cname}")
        node_docs.append({
            "id": nid,
            "text": " | ".join(parts),
            "meta": {
                "id": nid,
                "label": "Person",
                "name": r.get("name", nid),
                "chuc_vu": r.get("chuc_vu", ""),
                "co_quan": r.get("co_quan", ""),
                "tinh_thanh": r.get("tinh_thanh", ""),
                "degree": int(sna.get("degree") or 0),
                "pagerank": float(sna.get("pagerank") or 0.0),
                "k_core": int(sna.get("k_core") or 0),
                "community_id": int(sna.get("community_id") or -1),
            },
        })

    # --- 2) kg_events: Các cạnh Person -> Person có câu bằng chứng / sự kiện (khử trùng lặp theo câu bằng chứng) ---
    event_docs: list[dict] = []
    seen_ev_sigs: set[tuple[str, str]] = set()
    comm_rels: dict[int, Counter] = defaultdict(Counter)
    comm_event_samples: dict[int, list[str]] = defaultdict(list)

    for idx, e in enumerate(read_csv(GRAPH_DIR / "edges.csv")):
        s, t, rel = e["src"], e["dst"], e["rel"]
        sname = person_by_id.get(s, {}).get("name", s)
        tname = person_by_id.get(t, {}).get("name", t)
        cs = int(sna_by_id.get(s, {}).get("community_id", -1))
        if cs >= 0:
            comm_rels[cs][rel] += 1

        ev_txt = (e.get("evidence") or "").strip()
        egrp = e.get("edge_group", "SU_KIEN")
        # Chỉ đưa vào kg_events các cạnh thuộc nhóm SU_KIEN hoặc có câu bằng chứng báo chí
        if not ev_txt and egrp != "SU_KIEN":
            continue
        if ev_txt:
            ev_sig = (rel, ev_txt[:160].lower())
            if ev_sig in seen_ev_sigs:
                continue
            seen_ev_sigs.add(ev_sig)

        parts = [
            f"Quan hệ {rel} (Nhóm {egrp})",
            f"Chủ thể: {sname}",
            f"Đối tượng: {tname}",
        ]
        if e.get("org_name"):
            parts.append(f"Cơ quan: {e['org_name']}")
        if e.get("province"):
            parts.append(f"Địa phương: {e['province']}")
        if e.get("role"):
            parts.append(f"Chức danh: {e['role']}")
        if e.get("appoint_type"):
            parts.append(f"Hình thức: {e['appoint_type']}")
        if e.get("tenure"):
            parts.append(f"Nhiệm kỳ/Thời hạn: {e['tenure']}")
        if e.get("action_content"):
            parts.append(f"Nội dung: {e['action_content']}")
        if e.get("deadline"):
            parts.append(f"Thời hạn: {e['deadline']}")
        if e.get("legal_doc"):
            parts.append(f"Văn bản: {e['legal_doc']}")
        if e.get("penalty_form"):
            parts.append(f"Kỷ luật: {e['penalty_form']}")
        if e.get("violation_reason"):
            parts.append(f"Lý do vi phạm: {e['violation_reason']}")
        if e.get("date"):
            parts.append(f"Ngày: {e['date']}")
        if ev_txt:
            parts.append(f"Bằng chứng: {ev_txt}")

        doc_id = f"edge:{idx}:{s}:{rel}:{t}"
        event_docs.append({
            "id": doc_id,
            "text": " | ".join(parts),
            "meta": {
                "id": doc_id,
                "event_type": rel,
                "edge_group": egrp,
                "event_date": e.get("event_date") or e.get("date") or "",
                "agent_id": s,
                "agent_name": sname,
                "target_id": t,
                "target_name": tname,
                "org_name": e.get("org_name", ""),
                "province": e.get("province", ""),
                "legal_doc": (e.get("legal_doc") or "")[:120],
                "role": (e.get("role") or "")[:120],
                "appoint_type": (e.get("appoint_type") or "")[:80],
                "tenure": (e.get("tenure") or "")[:80],
                "action_content": (e.get("action_content") or "")[:240],
                "deadline": (e.get("deadline") or "")[:80],
                "penalty_form": (e.get("penalty_form") or "")[:80],
                "violation_reason": (e.get("violation_reason") or "")[:240],
                "url": e.get("source") if str(e.get("source", "")).startswith("http") else "",
                "evidence": ev_txt[:500],
            },
        })
        if cs >= 0 and len(comm_event_samples[cs]) < 6 and ev_txt:
            comm_event_samples[cs].append(f"[{rel}] {sname} -> {tname}: {ev_txt[:180]}")

    # --- 3) kg_communities: Tóm tắt các cộng đồng Louvain ---
    comm_members: dict[int, list[dict]] = defaultdict(list)
    for r in sna_by_id.values():
        cid = int(r["community_id"])
        if cid >= 0:
            comm_members[cid].append(r)

    slm = SLMClient() if use_slm_summary else None
    slm_ok = bool(slm and slm.health()["available"])

    comm_docs: list[dict] = []
    saved_summaries: list[dict] = []
    for cid in sorted(comm_members.keys()):
        members = comm_members[cid]
        cname = members[0]["community_name"]
        top_persons = sorted(members, key=lambda x: float(x["pagerank"]), reverse=True)[:8]
        orgs_c = Counter(m["co_quan"] for m in members if m.get("co_quan")).most_common(6)
        provs_c = Counter(m["tinh_thanh"] for m in members if m.get("tinh_thanh")).most_common(5)
        top_rels = comm_rels[cid].most_common(6)

        base_summary = (
            f"Cộng đồng C{cid}: {cname}. Quy mô: {len(members)} chính trị gia. "
            f"Lãnh đạo trung tâm: {', '.join(p['raw_name'] for p in top_persons[:6])}. "
            f"Cơ quan tiêu biểu: {', '.join(k for k, _ in orgs_c) or 'Đa ngành'}. "
            f"Địa phương tiêu biểu: {', '.join(k for k, _ in provs_c) or 'Trung ương'}. "
            f"Quan hệ chủ đạo: {', '.join(f'{k} ({v})' for k, v in top_rels)}."
        )
        if comm_event_samples.get(cid):
            base_summary += " Sự kiện tiêu biểu: " + " ; ".join(comm_event_samples[cid][:3])

        final_summary = base_summary
        if slm_ok and cid < 15:
            llm_text = slm.generate(
                "Tóm tắt ngắn gọn (3 câu tiếng Việt) đặc trưng của cộng đồng chính trị gia sau dựa trên dữ liệu.",
                base_summary,
                temperature=0.1,
                timeout=40.0,
            )
            if llm_text:
                final_summary = f"{base_summary}\nTóm tắt SLM: {llm_text}"

        comm_docs.append({
            "id": f"comm:{cid}",
            "text": final_summary,
            "meta": {
                "community_id": cid,
                "name": cname,
                "size": len(members),
                "top_persons": ", ".join(p["raw_name"] for p in top_persons[:5]),
                "top_orgs": ", ".join(k for k, _ in orgs_c[:4]),
            },
        })
        saved_summaries.append({
            "community_id": cid,
            "name": cname,
            "size": len(members),
            "summary": final_summary,
            "top_persons": [p["raw_name"] for p in top_persons],
            "top_orgs": [k for k, _ in orgs_c],
            "top_provs": [k for k, _ in provs_c],
            "top_relations": dict(top_rels),
        })

    (REPORT_DIR / "community_summaries.json").write_text(
        json.dumps(saved_summaries, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return node_docs, event_docs, comm_docs


def index_collection(store: LocalVectorStore, model: SentenceTransformer, name: str, docs: list[dict], batch_size: int = 128) -> None:
    total = len(docs)
    print(f"  -> Indexing '{name}': {total} documents ...")
    texts = [d["text"] for d in docs]
    embs = model.encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
    cnt = store.save_collection(
        name=name,
        ids=[d["id"] for d in docs],
        documents=texts,
        embeddings=embs,
        metadatas=[d["meta"] for d in docs],
    )
    print(f"     Done '{name}': {cnt} vectors ({embs.shape}).")


def main():
    parser = argparse.ArgumentParser(description="Xây dựng Vector Index cho Đồ thị 1 loại nút Person")
    parser.add_argument("--use-slm-summary", action="store_true", help="Dùng SLM tóm tắt thêm cho các cộng đồng")
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[1/3] Tải mô hình embedding '{EMBED_MODEL_NAME}' trên thiết bị: {device} ...")
    model = SentenceTransformer(EMBED_MODEL_NAME, device=device, model_kwargs={"use_kernels": False})

    print("[2/3] Chuẩn bị tài liệu (Person Nodes, Person-Person Event Edges, Community Summaries) ...")
    node_docs, event_docs, comm_docs = build_documents(use_slm_summary=args.use_slm_summary)

    store = LocalVectorStore(VECTOR_DIR)
    print(f"[3/3] Ghi Vector Index vào {VECTOR_DIR} ...")
    index_collection(store, model, "kg_nodes", node_docs)
    index_collection(store, model, "kg_events", event_docs)
    index_collection(store, model, "kg_communities", comm_docs)
    print("Hoàn tất xây dựng Vector Index!")


if __name__ == "__main__":
    main()
