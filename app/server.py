"""FastAPI Backend cho Nền tảng Phân tích Đồ thị Mạng xã hội 1 loại nút (:Person) & GraphRAG Multi-hop (Đề tài 19)."""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException, Query  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from rag.graph_rag import REL_VI, GraphRAGEngine, norm_text  # noqa: E402
from stats.algo_simulator import run_simulation  # noqa: E402

REPORT_DIR = ROOT / "report"
STATIC_DIR = ROOT / "app" / "static"

engine: GraphRAGEngine | None = None
sna_summary_cache: dict[str, Any] = {}
comm_summaries_cache: list[dict[str, Any]] = []


def _load_static_reports() -> None:
    global sna_summary_cache, comm_summaries_cache
    sna_file = REPORT_DIR / "sna_summary.json"
    if sna_file.exists():
        sna_summary_cache = json.loads(sna_file.read_text(encoding="utf-8"))
    cs_file = REPORT_DIR / "community_summaries.json"
    if cs_file.exists():
        comm_summaries_cache = json.loads(cs_file.read_text(encoding="utf-8"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global engine
    _load_static_reports()
    engine = GraphRAGEngine(load_embedder=True)
    yield
    if engine:
        engine.close()


app = FastAPI(
    title="Đề tài 19 — Đồ thị Mạng xã hội Chính trị gia Việt Nam (1-Mode :Person & 4 Nhóm Cạnh Chính)",
    version="2.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    question: str
    use_slm: bool = True
    compare_vector: bool = False


class SimulateRequest(BaseModel):
    algorithm: str = "bfs"
    source_id: str = "per:pham_minh_chinh"
    target_id: str = "per:phan_van_mai"
    damping: float = 0.85
    subgraph_size: int = 34


def _radar_score(val: float, max_ref: float) -> float:
    if val <= 0 or max_ref <= 0:
        return 0.0
    return round(min(100.0, 100.0 * math.log1p(val * 1000.0) / math.log1p(max_ref * 1000.0)), 1)


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def api_health():
    slm_status = engine.slm.health(timeout=1.2) if engine else {"available": False, "note": "Initializing"}
    vec_counts = {
        "nodes": engine.col_nodes.count() if (engine and engine.col_nodes) else 0,
        "events": engine.col_events.count() if (engine and engine.col_events) else 0,
        "communities": engine.col_communities.count() if (engine and engine.col_communities) else 0,
    }
    return {
        "status": "ok",
        "neo4j_connected": bool(engine),
        "vector_store": vec_counts,
        "slm": slm_status,
    }


@app.get("/api/overview")
def api_overview():
    _load_static_reports()
    return {
        "sna": sna_summary_cache,
        "communities": comm_summaries_cache[:15],
    }


@app.get("/api/search")
def api_search(q: str = Query("", min_length=0), label: str = Query(""), limit: int = Query(15, ge=1, le=50)):
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    qn = norm_text(q)
    results = []
    for ent in engine.entity_catalog:
        if not qn:
            results.append(ent)
            if len(results) >= limit:
                break
            continue
        nm = norm_text(ent["name"])
        cq = norm_text(ent.get("co_quan", ""))
        cv = norm_text(ent.get("chuc_vu", ""))
        tt = norm_text(ent.get("tinh_thanh", ""))
        if qn in nm or qn in cq or qn in cv or qn in tt:
            score = (
                (100 if nm == qn else (88 if nm.startswith(qn) else (76 if qn in nm else 65)))
                + min(20, math.log1p(ent["degree"]) * 3)
            )
            results.append((score, ent))
    if qn:
        results.sort(key=lambda x: x[0], reverse=True)
        return [r[1] for r in results[:limit]]
    return results[:limit]


@app.get("/api/node/{node_id:path}")
def api_node_profile(node_id: str, depth: int = Query(1, ge=1, le=2)):
    """Trả về Chân dung Toàn cảnh 360° của 1 nút :Person (hoạt động cả trên Neo4j lẫn In-Memory Graph)."""
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    props = engine.person_props.get(node_id)
    if not props:
        raise HTTPException(404, f"Không tìm thấy chính trị gia '{node_id}'")

    positions = []
    raw_hist = (props.get("danh_sach_chuc_vu") or "").strip()
    if raw_hist:
        for item in raw_hist.split(" | "):
            parts = item.split(" · ", 1)
            chuc_danh = parts[0].strip()
            rest = parts[1].strip() if len(parts) > 1 else ""
            positions.append({"chuc_danh": chuc_danh, "co_quan": rest})

    all_edges = engine.adj_edges.get(node_id, [])
    h1_rows = all_edges[:45]

    rel_counter: dict[str, dict] = {}
    events = []
    for e in all_edges:
        rname = e["rel"]
        egrp = e.get("edge_group", "SU_KIEN")
        st = rel_counter.setdefault(rname, {"rel": rname, "edge_group": egrp, "out_cnt": 0, "in_cnt": 0, "total": 0})
        if e["src"] == node_id:
            st["out_cnt"] += 1
        else:
            st["in_cnt"] += 1
        st["total"] += 1

        if e.get("evidence") or egrp == "SU_KIEN":
            events.append({
                "event_type": rname,
                "edge_group": egrp,
                "date": e.get("event_date") or e.get("date") or e.get("start") or "",
                "action_content": e.get("action_content", ""),
                "role": e.get("role", ""),
                "appoint_type": e.get("appoint_type", ""),
                "legal_doc": e.get("legal_doc", ""),
                "deadline": e.get("deadline", ""),
                "penalty_form": e.get("penalty_form", ""),
                "org_name": e.get("org_name", ""),
                "province": e.get("province", ""),
                "evidence": e.get("evidence", ""),
                "url": e.get("source") if str(e.get("source", "")).startswith("http") else "",
                "agent_name": engine.person_props.get(e["src"], {}).get("name", e["src"]),
                "agent_id": e["src"],
                "target_name": engine.person_props.get(e["dst"], {}).get("name", e["dst"]),
                "target_id": e["dst"],
            })

    rel_dist_rows = sorted(rel_counter.values(), key=lambda x: x["total"], reverse=True)
    events.sort(key=lambda x: (0 if x.get("evidence") else 1, x.get("date") or ""), reverse=False)

    nodes_map = {
        node_id: {
            "id": node_id,
            "name": props.get("name", node_id),
            "label": "Person",
            "chuc_vu": props.get("chuc_vu", ""),
            "co_quan": props.get("co_quan", ""),
            "hop": 0,
            "degree": int(props.get("degree") or 0),
            "pagerank": round(float(props.get("pagerank") or 0.0), 6),
            "k_core": int(props.get("k_core") or 0),
        }
    }
    edges_map: dict[tuple, dict] = {}
    h1_ids: list[str] = []

    for r in h1_rows:
        bid = r["dst"] if r["src"] == node_id else r["src"]
        bprops = engine.person_props.get(bid, {})
        if bid not in nodes_map:
            nodes_map[bid] = {
                "id": bid,
                "name": bprops.get("name", bid),
                "label": "Person",
                "chuc_vu": bprops.get("chuc_vu", ""),
                "co_quan": bprops.get("co_quan", ""),
                "hop": 1,
                "degree": int(bprops.get("degree") or 0),
                "pagerank": round(float(bprops.get("pagerank") or 0.0), 6),
                "k_core": int(bprops.get("k_core") or 0),
            }
            if len(h1_ids) < 8:
                h1_ids.append(bid)
        ek = (r["src"], r["rel"], r["dst"])
        if ek not in edges_map:
            edges_map[ek] = {
                "id": f"{r['src']}__{r['rel']}__{r['dst']}",
                "source": r["src"],
                "target": r["dst"],
                "rel": r["rel"],
                "edge_group": r.get("edge_group", ""),
                "label": REL_VI.get(r["rel"], r["rel"]),
                "hop": 1,
                "weight": int(float(r.get("weight") or 1)),
                "date": r.get("event_date") or r.get("date") or "",
                "org_name": r.get("org_name", ""),
                "evidence": (r.get("evidence") or "")[:280],
                "url": r.get("source") if str(r.get("source", "")).startswith("http") else "",
            }

    if depth == 2 and h1_ids:
        h2_added = 0
        for mid in h1_ids[:6]:
            for r2 in engine.adj_edges.get(mid, []):
                tid = r2["dst"] if r2["src"] == mid else r2["src"]
                if tid in nodes_map:
                    continue
                tprops = engine.person_props.get(tid, {})
                nodes_map[tid] = {
                    "id": tid,
                    "name": tprops.get("name", tid),
                    "label": "Person",
                    "chuc_vu": tprops.get("chuc_vu", ""),
                    "hop": 2,
                    "degree": int(tprops.get("degree") or 0),
                    "pagerank": round(float(tprops.get("pagerank") or 0.0), 6),
                    "k_core": int(tprops.get("k_core") or 0),
                }
                ek = (r2["src"], r2["rel"], r2["dst"])
                edges_map[ek] = {
                    "id": f"{r2['src']}__{r2['rel']}__{r2['dst']}",
                    "source": r2["src"],
                    "target": r2["dst"],
                    "rel": r2["rel"],
                    "edge_group": r2.get("edge_group", ""),
                    "label": REL_VI.get(r2["rel"], r2["rel"]),
                    "hop": 2,
                    "weight": int(float(r2.get("weight") or 1)),
                    "date": r2.get("event_date") or r2.get("date") or "",
                    "evidence": "",
                    "url": "",
                }
                h2_added += 1
                if h2_added >= 20:
                    break
            if h2_added >= 20:
                break

    month_counts: Counter = Counter()
    for ev in events:
        dt = (ev.get("date") or "")[:7]
        if len(dt) == 7 and dt[4] == "-":
            month_counts[dt] += 1
    timeline = [{"month": m, "count": month_counts[m]} for m in sorted(month_counts.keys())]

    avgs = sna_summary_cache.get("network_averages", {})
    max_k = sna_summary_cache.get("core_extraction", {}).get("max_k_core", 24)
    pr = float(props.get("pagerank") or 0.0)
    bw = float(props.get("betweenness") or 0.0)
    deg = int(props.get("degree") or 0)
    out_d = int(props.get("out_degree") or 0)
    kc = int(props.get("k_core") or 0)

    radar = {
        "labels": ["PageRank", "Betweenness", "Degree", "Out-Degree", "k-Core"],
        "node_scores": [
            _radar_score(pr, 0.008),
            _radar_score(bw, 0.09),
            round(min(100.0, 100.0 * math.log1p(deg) / math.log1p(450)), 1),
            round(min(100.0, 100.0 * math.log1p(out_d) / math.log1p(600)), 1),
            round(min(100.0, 100.0 * kc / max(1, max_k)), 1),
        ],
        "network_avg_scores": [
            _radar_score(float(avgs.get("avg_pagerank", 0.0004)), 0.008),
            _radar_score(float(avgs.get("avg_betweenness_gcc", 0.0009)), 0.09),
            round(min(100.0, 100.0 * math.log1p(float(avgs.get("avg_degree", 21.7))) / math.log1p(450)), 1),
            round(min(100.0, 100.0 * math.log1p(float(avgs.get("avg_out_degree", 13.3))) / math.log1p(600)), 1),
            round(min(100.0, 100.0 * float(avgs.get("avg_k_core_gcc", 13.5)) / max(1, max_k)), 1),
        ],
    }

    rank_in_label = None
    for idx, e in enumerate(engine.entity_catalog, 1):
        if e["id"] == node_id:
            rank_in_label = idx
            break

    return {
        "id": node_id,
        "label": "Person",
        "profile": {
            "name": props.get("name", node_id),
            "hien_thi": props.get("hien_thi", props.get("name", node_id)),
            "chuc_vu": props.get("chuc_vu", ""),
            "co_quan": props.get("co_quan", ""),
            "tinh_thanh": props.get("tinh_thanh", ""),
            "type": props.get("co_quan", ""),
            "level": "",
            "province": props.get("tinh_thanh", ""),
            "birth_year": props.get("birth_year"),
            "birth_place": props.get("birth_place", ""),
            "hometown": props.get("hometown", ""),
            "wiki_title": props.get("wiki_title", ""),
            "wiki_url": props.get("wiki_url", ""),
            "wiki_summary": props.get("wiki_summary", ""),
            "wiki_updated_at": props.get("wiki_updated_at", ""),
            "source": props.get("source", ""),
        },
        "sna": {
            "degree": deg,
            "in_degree": int(props.get("in_degree") or 0),
            "out_degree": out_d,
            "pagerank": round(pr, 6),
            "pagerank_dir": round(float(props.get("pagerank_dir") or 0.0), 6),
            "betweenness": round(bw, 6),
            "k_core": kc,
            "max_k_core": max_k,
            "is_innermost_core": kc >= max_k,
            "community_id": int(props.get("community_id", -1)),
            "community_name": props.get("community_name", ""),
            "rank_in_label": rank_in_label,
            "total_in_label": len(engine.entity_catalog),
        },
        "radar": radar,
        "positions": positions,
        "relation_breakdown": [
            {**r, "label_vi": REL_VI.get(r["rel"], r["rel"])} for r in rel_dist_rows
        ],
        "timeline": timeline,
        "events": [e for e in events if e.get("evidence") or e.get("url")][:40],
        "ego_network": {"nodes": list(nodes_map.values()), "edges": list(edges_map.values())},
    }


@app.get("/api/community/{cid}")
def api_community_detail(cid: int):
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    hubs = [e for e in engine.entity_catalog if e["community_id"] == cid][:25]
    if not hubs:
        raise HTTPException(404, f"Không tìm thấy cộng đồng C{cid}")
    hub_ids = {h["id"] for h in hubs}
    edges = []
    seen_e = set()
    for h in hubs:
        for r in engine.adj_edges.get(h["id"], []):
            if r["src"] in hub_ids and r["dst"] in hub_ids and r["src"] != r["dst"]:
                ek = (r["src"], r["rel"], r["dst"])
                if ek not in seen_e:
                    seen_e.add(ek)
                    edges.append({
                        "source": r["src"],
                        "target": r["dst"],
                        "rel": r["rel"],
                        "edge_group": r.get("edge_group", ""),
                        "weight": r.get("weight", 1),
                    })
                    if len(edges) >= 65:
                        break
        if len(edges) >= 65:
            break
    summary_obj = next((c for c in comm_summaries_cache if c["community_id"] == cid), {})
    return {
        "community_id": cid,
        "name": hubs[0]["community_name"] or summary_obj.get("name", f"Cộng đồng C{cid}"),
        "summary": summary_obj.get("summary", ""),
        "nodes": [
            {"id": h["id"], "name": h["name"], "label": "Person", "chuc_vu": h["chuc_vu"], "hop": 0 if i < 3 else 1, "degree": h["degree"], "pagerank": round(h["pagerank"], 6), "k_core": h["k_core"]}
            for i, h in enumerate(hubs)
        ],
        "edges": [
            {"id": f"{e['source']}__{e['rel']}__{e['target']}", "source": e["source"], "target": e["target"], "rel": e["rel"], "edge_group": e["edge_group"], "label": REL_VI.get(e["rel"], e["rel"]), "hop": 1, "weight": int(float(e["weight"] or 1))}
            for e in edges
        ],
    }


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    q = req.question.strip()
    if not q:
        raise HTTPException(400, "Câu hỏi không được để trống")
    graph_res = engine.ask(q, use_slm=req.use_slm)
    vector_res = engine.ask_vector_only(q, k=5, use_slm=req.use_slm) if req.compare_vector else None
    return {
        "graph_rag": graph_res,
        "vector_rag": vector_res,
    }


@app.post("/api/simulate")
def api_simulate(req: SimulateRequest):
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    try:
        return run_simulation(
            algorithm=req.algorithm,
            U=engine.U_mem,
            person_props=engine.person_props,
            pair_edges_mem=engine.pair_edges_mem,
            source_id=req.source_id,
            target_id=req.target_id,
            damping=req.damping,
            subgraph_size=req.subgraph_size,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
