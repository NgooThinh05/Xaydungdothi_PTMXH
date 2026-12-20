"""FastAPI Backend cho Nền tảng Phân tích Đồ thị Mạng xã hội 1 loại nút (:Person) & GraphRAG Multi-hop (Đề tài 19)."""
from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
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
NEWS_DOCS_PATH = ROOT / "data" / "interim" / "news_docs.jsonl"

engine: GraphRAGEngine | None = None
sna_summary_cache: dict[str, Any] = {}
sna_robustness_cache: dict[str, Any] = {}
sna_soctemp_cache: dict[str, Any] = {}
comm_summaries_cache: list[dict[str, Any]] = []
url_title_cache: dict[str, str] = {}

_URL_RE = re.compile(r'"url"\s*:\s*"([^"]+)"')
_TITLE_RE = re.compile(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"')
_TITLE_KW_RE = re.compile(
    r"(?:Tổng Bí thư|Chủ tịch|Phó Chủ tịch|Thủ tướng|Phó Thủ tướng|Bộ trưởng|Thứ trưởng|"
    r"Bí thư|Phó Bí thư|Ủy viên|Trưởng ban|Phó Trưởng ban|Chủ nhiệm|Phó Chủ nhiệm|"
    r"Tổng Thanh tra|Phó Tổng Thanh tra|Tổng Kiểm toán|Thống đốc|Chánh án|Viện trưởng|"
    r"Giám đốc|Phó Giám đốc|Cục trưởng|Phó Cục trưởng|Vụ trưởng|Tư lệnh|Phó Tư lệnh|"
    r"Chính ủy|Tổng Tham mưu trưởng|Đại tướng|Thượng tướng|Trung tướng|Thiếu tướng|"
    r"Đại biểu|Thường trực|Trợ lý|Chánh Văn phòng|Phó Chánh Văn phòng|Tổng Giám đốc|"
    r"Trưởng đoàn|Phó Trưởng đoàn|Chánh Thanh tra|Hiệu trưởng|Viện sĩ|Lãnh đạo)",
    re.IGNORECASE,
)
_ROLE_LEAD_STRIP_RE = re.compile(
    r"^(?:.*?\b(?:cùng dự có|tham dự(?: hội nghị| phiên họp| buổi lễ| buổi làm việc)? có|"
    r"dự(?: hội nghị| phiên họp| buổi lễ)? có|tham gia(?: đoàn)? có|chủ trì(?: hội nghị)? có|"
    r"tiếp đoàn có|gồm có|bao gồm|gồm|làm việc với|phối hợp với|trao đổi với|gặp mặt|tiếp|"
    r"chỉ đạo|yêu cầu|đề nghị|bổ nhiệm|điều động|miễn nhiệm|kỷ luật|báo cáo|kiến nghị|trình)\s*|"
    r"^(?:các\s+)?đồng chí\s+|^(?:ông|bà|và|cùng|với|là|của|tại|do)\s+)+",
    re.IGNORECASE,
)
_ACTIVITY_RE = re.compile(
    r"\b((?:Hội nghị|Phiên họp|Lễ|Đại hội|Kỳ họp|Buổi làm việc|Cuộc họp|Chuyến thăm|"
    r"Đoàn công tác|Hội thảo|Diễn đàn|Chương trình|Cuộc làm việc|Hội kiến)\s+[^.;:!?]{4,95})",
    re.IGNORECASE,
)


def _load_url_titles() -> None:
    if url_title_cache or not NEWS_DOCS_PATH.exists():
        return
    try:
        with NEWS_DOCS_PATH.open(encoding="utf-8", errors="ignore") as f:
            for line in f:
                head = line[:1600]
                m_u = _URL_RE.search(head)
                m_t = _TITLE_RE.search(head)
                if m_u and m_t:
                    try:
                        title = json.loads(f'"{m_t.group(1)}"').strip()
                    except Exception:
                        title = m_t.group(1).strip()
                    if title:
                        url_title_cache[m_u.group(1)] = title
    except Exception:
        pass


def _clean_role_text(val: str) -> str:
    s = (val or "").strip()
    if not s or s.lower().startswith(("evt:", "event:")):
        return ""
    return s


def _extract_person_role_in_evidence(person_name: str, evidence: str) -> str:
    if not person_name or not evidence:
        return ""
    ev = unicodedata.normalize("NFC", evidence)
    name = unicodedata.normalize("NFC", person_name).strip()
    m = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", ev, flags=re.IGNORECASE)
    if not m:
        return ""

    # 1) Thử lấy cụm chức danh ngay TRƯỚC tên người
    before_full = ev[max(0, m.start() - 220): m.start()]
    seg = re.split(r"[;.?!\n]", before_full)[-1].strip(" ,:-–—")
    shared_prefix = ""
    if ":" in seg:
        left, right = seg.rsplit(":", 1)
        left_clean = _ROLE_LEAD_STRIP_RE.sub("", left).strip(" ,:-–—")
        left_clean = re.sub(r"^(?:các\s+)?(?:đồng chí|ông|bà|và|cùng)\s+", "", left_clean, flags=re.IGNORECASE).strip(" ,:-–—")
        if left_clean and len(left_clean) <= 60 and _TITLE_KW_RE.search(left_clean):
            shared_prefix = left_clean
        seg = right.strip(" ,:-–—")
    seg = _ROLE_LEAD_STRIP_RE.sub("", seg).strip(" ,:-–—")
    seg = re.sub(r"^(?:các\s+)?(?:đồng chí|ông|bà|và|cùng)\s+", "", seg, flags=re.IGNORECASE).strip(" ,:-–—")
    if shared_prefix and seg and shared_prefix.lower() not in seg.lower():
        seg = f"{shared_prefix}, {seg}"
    elif shared_prefix and not seg:
        seg = shared_prefix
    before_role = seg if (3 <= len(seg) <= 170 and _TITLE_KW_RE.search(seg)) else ""

    # 2) Thử lấy cụm chức danh đồng vị ngữ ngay SAU tên người: "Đại tướng Phan Văn Giang, Ủy viên Bộ Chính trị, ..."
    after_role = ""
    after_full = ev[m.end(): min(len(ev), m.end() + 200)]
    m_after = re.match(r"^\s*,\s*([^;.?!\n]+)", after_full)
    if m_after:
        cand = re.split(
            r"\s+(?:giữ chức|được|bị|đã|yêu cầu|chỉ đạo|phát biểu|cho biết|nhấn mạnh|đề nghị|tham dự|cùng dự|và|với)\b",
            m_after.group(1),
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip(" ,:-–—")
        if 3 <= len(cand) <= 170 and _TITLE_KW_RE.search(cand):
            after_role = cand

    if before_role and after_role and len(before_role) <= 30 and before_role.lower() not in after_role.lower():
        return f"{before_role}, {after_role}"
    return before_role or after_role


def _pick_role_by_date(person_props: dict[str, Any], ev_date: str) -> str:
    raw_hist = (person_props.get("danh_sach_chuc_vu") or "").strip()
    target_dt = (ev_date or "").strip()[:10]
    if raw_hist and len(target_dt) >= 4 and target_dt[:4].isdigit():
        matched: list[str] = []
        for item in raw_hist.split(" | "):
            m_rng = re.search(r"\((\d{4}(?:-\d{2}(?:-\d{2})?)?)[–-](\d{4}(?:-\d{2}(?:-\d{2})?)?|nay)\)", item)
            if not m_rng:
                continue
            s_dt, e_dt = m_rng.group(1), m_rng.group(2)
            s_cmp = s_dt if len(s_dt) == 10 else (f"{s_dt}-01" if len(s_dt) == 7 else f"{s_dt}-01-01")
            e_cmp = "9999-12-31" if e_dt == "nay" else (e_dt if len(e_dt) == 10 else (f"{e_dt}-28" if len(e_dt) == 7 else f"{e_dt}-12-31"))
            t_cmp = target_dt if len(target_dt) == 10 else (f"{target_dt}-15" if len(target_dt) == 7 else f"{target_dt}-06-15")
            if s_cmp <= t_cmp <= e_cmp:
                clean_item = re.sub(r"\s*\([^)]*\)\s*$", "", item).strip()
                if clean_item and clean_item not in matched:
                    matched.append(clean_item)
        if matched:
            return "; ".join(matched[:2])

    cv = (person_props.get("chuc_vu") or "").strip()
    cq = (person_props.get("co_quan") or "").strip()
    if cv and cq and cq.lower() not in cv.lower():
        return f"{cv} · {cq}"
    return cv or cq or "Chưa rõ chức vụ"


def _resolve_person_role_for_event(person_props: dict[str, Any], ev_date: str, evidence: str) -> str:
    from_ev = _extract_person_role_in_evidence(person_props.get("name", ""), evidence)
    if from_ev:
        return from_ev
    return _pick_role_by_date(person_props, ev_date)


def _build_event_title(rel: str, ev: dict[str, Any], src_name: str, dst_name: str) -> str:
    base = REL_VI.get(rel, rel)
    base_cap = (base[:1].upper() + base[1:]) if base else rel
    act = (ev.get("action_content") or "").strip()
    if act:
        return f"{base_cap}: {act[:115]}{'…' if len(act) > 115 else ''}"

    evidence = (ev.get("evidence") or "").strip()
    if evidence:
        m_act = _ACTIVITY_RE.search(evidence)
        if m_act:
            phrase = re.split(r"[,;:]", m_act.group(1), maxsplit=1)[0].strip()
            if len(phrase) >= 10:
                return f"{base_cap} — {phrase}"

    src_url = str(ev.get("url") or ev.get("source") or "")
    if src_url in url_title_cache:
        return url_title_cache[src_url]

    role = _clean_role_text(ev.get("role", ""))
    org = (ev.get("org_name") or "").strip()
    if role and org and org.lower() not in role.lower():
        return f"{base_cap}: {role} · {org}"
    if role:
        return f"{base_cap}: {role}"
    if org:
        return f"{base_cap} tại {org}"
    return f"{base_cap} ({src_name} – {dst_name})"


def _load_static_reports() -> None:
    global sna_summary_cache, sna_robustness_cache, sna_soctemp_cache, comm_summaries_cache
    sna_file = REPORT_DIR / "sna_summary.json"
    if sna_file.exists():
        sna_summary_cache = json.loads(sna_file.read_text(encoding="utf-8"))
    rob_file = REPORT_DIR / "eval_sna_robustness.json"
    if rob_file.exists():
        sna_robustness_cache = json.loads(rob_file.read_text(encoding="utf-8"))
    st_file = REPORT_DIR / "eval_sociological_temporal.json"
    if st_file.exists():
        sna_soctemp_cache = json.loads(st_file.read_text(encoding="utf-8"))
    cs_file = REPORT_DIR / "community_summaries.json"
    if cs_file.exists():
        comm_summaries_cache = json.loads(cs_file.read_text(encoding="utf-8"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global engine
    _load_static_reports()
    _load_url_titles()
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
    target_ids: list[str] = []
    damping: float = 0.85
    subgraph_size: int = 38


def _radar_score(val: float, max_ref: float) -> float:
    if val <= 0 or max_ref <= 0:
        return 0.0
    return round(min(100.0, 100.0 * math.log1p(val * 1000.0) / math.log1p(max_ref * 1000.0)), 1)


def _format_graph_edge(r: dict[str, Any], hop: int = 1) -> dict[str, Any]:
    assert engine is not None
    ev_list = r.get("events") or []
    w = int(float(r.get("weight") or 1))
    ev_cnt = len(ev_list) if ev_list else int(float(r.get("event_count") or w))
    base_lbl = REL_VI.get(r["rel"], r["rel"])
    lbl = f"{base_lbl} (×{ev_cnt})" if ev_cnt > 1 else base_lbl
    src, dst = r["src"], r["dst"]
    raw_url = str(r.get("source") or r.get("url") or "")
    edge_url = raw_url if raw_url.startswith("http") else ""
    if not edge_url:
        for ev_it in ev_list:
            cand_u = str(ev_it.get("source") or ev_it.get("url") or "")
            if cand_u.startswith("http"):
                edge_url = cand_u
                break
    return {
        "id": f"{src}__{r['rel']}__{dst}",
        "source": src,
        "target": dst,
        "source_name": engine.person_props.get(src, {}).get("name", src),
        "target_name": engine.person_props.get(dst, {}).get("name", dst),
        "rel": r["rel"],
        "edge_group": r.get("edge_group", ""),
        "directed": bool(r.get("directed", True)),
        "label": lbl,
        "label_base": base_lbl,
        "hop": hop,
        "weight": w,
        "event_count": ev_cnt,
        "date": r.get("event_date") or r.get("date") or r.get("start") or "",
        "org_name": r.get("org_name", ""),
        "evidence": (r.get("evidence") or "")[:280],
        "url": edge_url,
    }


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
    neo_ok = bool(engine and engine.neo4j_online)
    return {
        "status": "ok",
        "neo4j_connected": neo_ok,
        "backend_mode": "neo4j_bolt" if neo_ok else "networkx_in_memory",
        "vector_store": vec_counts,
        "slm": slm_status,
    }


@app.get("/api/overview")
def api_overview():
    _load_static_reports()
    return {
        "sna": sna_summary_cache,
        "robustness": sna_robustness_cache,
        "sociological_temporal": sna_soctemp_cache,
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
    seen_pos: set[tuple[str, str, str]] = set()
    raw_hist = (props.get("danh_sach_chuc_vu") or "").strip()

    def _fmt_short_dt(dt_s: str) -> str:
        s = (dt_s or "").strip()
        if not s or s == "?":
            return "?"
        if s.lower() == "nay":
            return "nay"
        if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            return f"{s[5:7]}/{s[:4]}"
        if re.match(r"^\d{4}-\d{2}$", s):
            return f"{s[5:7]}/{s[:4]}"
        return s

    if raw_hist:
        for item in raw_hist.split(" | "):
            raw_item = item.strip()
            if not raw_item:
                continue
            start_dt, end_dt = "", ""
            m_rng = re.search(r"\((\d{4}(?:-\d{2}(?:-\d{2})?)?|\??)\s*[–-]\s*(\d{4}(?:-\d{2}(?:-\d{2})?)?|nay|\?)\)\s*$", raw_item)
            if m_rng:
                start_dt, end_dt = m_rng.group(1).strip(), m_rng.group(2).strip()
                core_item = raw_item[: m_rng.start()].strip()
            else:
                core_item = raw_item
            parts = core_item.split(" · ", 1)
            chuc_danh = parts[0].strip()
            co_quan = parts[1].strip() if len(parts) > 1 else ""
            if not chuc_danh:
                continue
            dedup_k = (norm_text(chuc_danh), norm_text(co_quan), start_dt[:7])
            if dedup_k in seen_pos:
                continue
            seen_pos.add(dedup_k)
            is_cur = end_dt.lower() == "nay"
            s_cmp = start_dt if len(start_dt) == 10 else (f"{start_dt}-01" if len(start_dt) == 7 else (f"{start_dt}-01-01" if len(start_dt) == 4 else "0000-00-00"))
            e_cmp = "9999-12-31" if is_cur else (end_dt if len(end_dt) == 10 else (f"{end_dt}-28" if len(end_dt) == 7 else (f"{end_dt}-12-31" if len(end_dt) == 4 else "0000-00-00")))
            if start_dt and end_dt:
                period_lbl = f"{_fmt_short_dt(start_dt)} – {_fmt_short_dt(end_dt)}"
            elif end_dt:
                period_lbl = f"Đến {_fmt_short_dt(end_dt)}"
            elif start_dt:
                period_lbl = f"Từ {_fmt_short_dt(start_dt)}"
            else:
                period_lbl = ""
            positions.append({
                "chuc_danh": chuc_danh,
                "co_quan": co_quan,
                "start": start_dt,
                "end": end_dt,
                "is_current": is_cur,
                "period_label": period_lbl,
                "_sort_key": (1 if is_cur else 0, e_cmp, s_cmp),
            })
        positions.sort(key=lambda x: x["_sort_key"], reverse=True)
        for p_item in positions:
            p_item.pop("_sort_key", None)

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
            src_p = engine.person_props.get(e["src"], {})
            dst_p = engine.person_props.get(e["dst"], {})
            ev_dt = e.get("event_date") or e.get("date") or e.get("start") or ""
            ev_txt = e.get("evidence", "")
            ev_url = e.get("source") if str(e.get("source", "")).startswith("http") else ""
            clean_r = _clean_role_text(e.get("role", ""))
            events.append({
                "event_type": rname,
                "event_title": _build_event_title(
                    rname,
                    {"url": ev_url, "action_content": e.get("action_content", ""), "evidence": ev_txt, "role": clean_r, "org_name": e.get("org_name", "")},
                    src_p.get("name", e["src"]),
                    dst_p.get("name", e["dst"]),
                ),
                "edge_group": egrp,
                "directed": bool(e.get("directed", True)),
                "event_count": int(e.get("event_count") or e.get("weight") or 1),
                "date": ev_dt,
                "action_content": e.get("action_content", ""),
                "role": clean_r,
                "appoint_type": e.get("appoint_type", ""),
                "legal_doc": e.get("legal_doc", ""),
                "deadline": e.get("deadline", ""),
                "penalty_form": e.get("penalty_form", ""),
                "org_name": e.get("org_name", ""),
                "province": e.get("province", ""),
                "evidence": ev_txt,
                "url": ev_url,
                "agent_name": src_p.get("name", e["src"]),
                "agent_id": e["src"],
                "agent_role": _resolve_person_role_for_event(src_p, ev_dt, ev_txt),
                "target_name": dst_p.get("name", e["dst"]),
                "target_id": e["dst"],
                "target_role": _resolve_person_role_for_event(dst_p, ev_dt, ev_txt),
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
            edges_map[ek] = _format_graph_edge(r, hop=1)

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
                edges_map[ek] = _format_graph_edge(r2, hop=2)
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
            "verification_status": props.get("verification_status", ""),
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
                    edges.append(_format_graph_edge(r, hop=1))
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
            {"id": h["id"], "name": h["name"], "label": "Person", "chuc_vu": h["chuc_vu"], "co_quan": h.get("co_quan", ""), "hop": 0 if i < 3 else 1, "degree": h["degree"], "pagerank": round(h["pagerank"], 6), "k_core": h["k_core"]}
            for i, h in enumerate(hubs)
        ],
        "edges": edges,
    }


@app.get("/api/edge")
def api_edge_detail(src: str = Query(...), dst: str = Query(...), rel: str = Query("")):
    """Trả về trang chi tiết của 1 cạnh giữa 2 nhân vật, bao gồm toàn bộ danh sách sự kiện cùng nhãn & các quan hệ khác giữa cặp đó."""
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    pair_list = engine.pair_edges_mem.get((src, dst), [])
    if not pair_list:
        raise HTTPException(404, f"Không tìm thấy quan hệ giữa '{src}' và '{dst}'")

    # Khử trùng lặp cạnh trên cặp (src, dst)
    uniq_edges: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for e in pair_list:
        k = (e["src"], e["rel"], e["dst"])
        if k not in seen_keys:
            seen_keys.add(k)
            uniq_edges.append(e)

    selected = None
    if rel:
        for e in uniq_edges:
            if e["rel"] == rel and ((e["src"] == src and e["dst"] == dst) or (not e.get("directed", True))):
                selected = e
                break
        if selected is None:
            for e in uniq_edges:
                if e["rel"] == rel:
                    selected = e
                    break
    if selected is None:
        selected = uniq_edges[0]

    def _mini_person(pid: str) -> dict[str, Any]:
        p = engine.person_props.get(pid, {})
        return {
            "id": pid,
            "name": p.get("name", pid),
            "chuc_vu": p.get("chuc_vu", ""),
            "co_quan": p.get("co_quan", ""),
            "tinh_thanh": p.get("tinh_thanh", ""),
            "degree": int(p.get("degree") or 0),
            "pagerank": round(float(p.get("pagerank") or 0.0), 6),
            "k_core": int(p.get("k_core") or 0),
            "community_id": int(p.get("community_id", -1)),
            "community_name": p.get("community_name", ""),
        }

    src_props = engine.person_props.get(selected["src"], {})
    dst_props = engine.person_props.get(selected["dst"], {})
    src_name = src_props.get("name", selected["src"])
    dst_name = dst_props.get("name", selected["dst"])
    _load_url_titles()

    raw_events = selected.get("events") or []
    formatted_events = []
    for ev in raw_events:
        src_url = ev.get("source") or ev.get("url") or ""
        ev_date = ev.get("date") or ev.get("event_date") or ""
        ev_evidence = ev.get("evidence", "")
        clean_role = _clean_role_text(ev.get("role") or selected.get("role", ""))
        ev_org = ev.get("org_name") or selected.get("org_name", "")
        ev_title = _build_event_title(
            selected["rel"],
            {
                "url": src_url,
                "action_content": ev.get("action_content", ""),
                "evidence": ev_evidence,
                "role": clean_role,
                "org_name": ev_org,
            },
            src_name,
            dst_name,
        )
        formatted_events.append({
            "event_id": ev.get("event_id", ""),
            "event_title": ev_title,
            "date": ev_date,
            "src_name": src_name,
            "src_role": _resolve_person_role_for_event(src_props, ev_date, ev_evidence),
            "dst_name": dst_name,
            "dst_role": _resolve_person_role_for_event(dst_props, ev_date, ev_evidence),
            "org_name": ev_org,
            "role": clean_role,
            "action_content": ev.get("action_content", ""),
            "appoint_type": ev.get("appoint_type", ""),
            "legal_doc": ev.get("legal_doc", ""),
            "deadline": ev.get("deadline", ""),
            "penalty_form": ev.get("penalty_form", ""),
            "evidence": ev_evidence,
            "url": src_url if str(src_url).startswith("http") else "",
            "source_label": "" if str(src_url).startswith("http") else str(src_url),
        })

    other_rels = [
        {
            "src": e["src"],
            "dst": e["dst"],
            "rel": e["rel"],
            "label_vi": REL_VI.get(e["rel"], e["rel"]),
            "edge_group": e.get("edge_group", ""),
            "directed": bool(e.get("directed", True)),
            "event_count": int(e.get("event_count") or e.get("weight") or 1),
            "active": (e["src"] == selected["src"] and e["dst"] == selected["dst"] and e["rel"] == selected["rel"]),
        }
        for e in uniq_edges
    ]

    return {
        "src_node": _mini_person(selected["src"]),
        "dst_node": _mini_person(selected["dst"]),
        "edge": {
            "src": selected["src"],
            "dst": selected["dst"],
            "rel": selected["rel"],
            "label_vi": REL_VI.get(selected["rel"], selected["rel"]),
            "edge_group": selected.get("edge_group", ""),
            "directed": bool(selected.get("directed", True)),
            "weight": len(formatted_events) if formatted_events else int(selected.get("weight") or 1),
            "event_count": len(formatted_events) if formatted_events else int(selected.get("event_count") or 1),
            "org_name": selected.get("org_name", ""),
            "province": selected.get("province", ""),
            "role": _clean_role_text(selected.get("role", "")),
            "start": selected.get("start", ""),
            "end": selected.get("end", ""),
        },
        "events": formatted_events,
        "other_relations": other_rels,
    }


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    q = req.question.strip()
    if not q:
        raise HTTPException(400, "Câu hỏi không được để trống")
    graph_res = engine.ask(q, use_slm=req.use_slm)
    vector_res = (
        engine.ask_vector_only(q, k=5, use_slm=req.use_slm)
        if (req.compare_vector and graph_res.get("mode") != "out_of_scope")
        else None
    )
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
            target_ids=req.target_ids or None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/graph/sample")
def api_graph_sample(limit: int = Query(120, ge=20, le=300)):
    """Trả về tiểu đồ thị Top Hubs Chính trị gia để khám phá & chạy thuật toán WASM trực tiếp trên Graph Nexus."""
    if not engine:
        raise HTTPException(503, "Engine chưa sẵn sàng")
    top_ents = engine.entity_catalog[:limit]
    node_ids = {e["id"] for e in top_ents}
    nodes = []
    for e in top_ents:
        p = engine.person_props.get(e["id"], {})
        nodes.append({
            "id": e["id"],
            "name": p.get("name", e["name"]),
            "label": "Person",
            "chuc_vu": p.get("chuc_vu", ""),
            "co_quan": p.get("co_quan", ""),
            "tinh_thanh": p.get("tinh_thanh", ""),
            "community_id": int(p.get("community_id", -1)),
            "community_name": p.get("community_name", ""),
            "degree": int(p.get("degree") or 0),
            "pagerank": round(float(p.get("pagerank") or 0.0), 6),
            "betweenness": round(float(p.get("betweenness") or 0.0), 6),
            "k_core": int(p.get("k_core") or 0),
        })
    edges = []
    seen = set()
    for nid in node_ids:
        for r in engine.adj_edges.get(nid, []):
            src, dst = r["src"], r["dst"]
            if src in node_ids and dst in node_ids and src != dst:
                ek = (src, dst) if src < dst else (dst, src)
                if ek not in seen:
                    seen.add(ek)
                    fmt = _format_graph_edge(r, hop=1)
                    fmt["id"] = f"{ek[0]}__{ek[1]}"
                    edges.append(fmt)
    return {
        "title": f"Toàn cảnh {len(nodes)} Lãnh đạo Hubs (Graph Nexus WebGL + WASM)",
        "nodes": nodes,
        "edges": edges,
    }
