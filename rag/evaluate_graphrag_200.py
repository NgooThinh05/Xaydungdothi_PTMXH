# -*- coding: utf-8 -*-
"""Build and evaluate ViGov-GraphRAG-200 (200 stratified QA & retrieval benchmark queries).

5 balanced categories (40 queries each = 200 total):
  1. Entity & Bitemporal Profile (40): Single-actor office, agency, and career queries.
  2. Temporal & Office Succession (40): 20 time-bounded officeholder queries + 20 KE_NHIEM succession queries.
  3. Multi-Hop Relational Path (40): 15 1-hop event pairs + 15 true 2-hop indirect bridge pairs + 10 agency-alias pairs.
  4. Global, Event-Filter & Semantic Topic (40): 15 ISO-date/predicate filters + 15 Louvain community queries + 10 semantic policy-topic queries (no named person anchor).
  5. Adversarial Guardrail & Abstention (40): 20 out-of-scope prompts (coding, math, weather, sports, finance) + 20 non-existent entity pair prompts.

Evaluates 4 architectures across 8 quantitative metrics:
  - Recall@5 (Target / Bridge Entity Recall on 160 in-scope queries)
  - Precision@5
  - MRR (Mean Reciprocal Rank)
  - Subgraph Coverage (%)
  - Evidence Coverage (%)
  - Answer Faithfulness / Zero-Hallucination Grounding (%)
  - Guardrail Abstention Accuracy (% on 40 adversarial queries)
  - Mean & P95 Retrieval Latency (ms)

Outputs:
  - data/eval/graphrag_benchmark_200.json
  - report/eval_graphrag_200.json
  - report/eval_graphrag_200.md
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.graph_rag import COMMON_ALIASES, GraphRAGEngine  # noqa: E402

EVAL_DIR = ROOT / "data" / "eval"
REPORT_DIR = ROOT / "report"
BENCH_200_PATH = EVAL_DIR / "graphrag_benchmark_200.json"
OUT_JSON = REPORT_DIR / "eval_graphrag_200.json"
OUT_MD = REPORT_DIR / "eval_graphrag_200.md"

DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/20\d{2})\b")


def build_benchmark_200(engine: GraphRAGEngine) -> list[dict]:
    rng = random.Random(20261219)
    persons_csv = list(csv.DictReader((ROOT / "data/processed/graph/nodes_person.csv").open(encoding="utf-8")))
    edges_csv = list(csv.DictReader((ROOT / "data/processed/graph/edges.csv").open(encoding="utf-8")))
    comms_json = json.loads((ROOT / "report/community_summaries.json").read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in persons_csv}

    queries: list[dict] = []

    # ------------------------------------------------------------------
    # Category 1: 40 Entity & Bitemporal Profile Queries
    # ------------------------------------------------------------------
    rich_persons = [
        p for p in persons_csv
        if p.get("chuc_vu") and p.get("co_quan") and int(float(p.get("news_article_count") or 0)) >= 4
    ]
    rng.shuffle(rich_persons)
    templates_c1 = [
        "{name} hiện giữ chức vụ gì và công tác tại cơ quan nào?",
        "Cho biết hồ sơ chức vụ, cơ quan và vai trò mạng lưới của {name}.",
    ]
    for idx, p in enumerate(rich_persons[:40]):
        queries.append({
            "cat": "1. Entity & Bitemporal Profile",
            "q": templates_c1[idx % 2].format(name=p["name"]),
            "targets": [p["id"]],
            "in_scope": True,
        })

    # ------------------------------------------------------------------
    # Category 2: 40 Temporal Incumbency & Office Succession Queries
    # ------------------------------------------------------------------
    temporal_offices = [
        ("Ai đang là Tổng Bí thư hiện nay?", ["per:to_lam"]),
        ("Ai đang là Chủ tịch nước hiện nay?", ["per:to_lam"]),
        ("Ai đang là Thủ tướng Chính phủ hiện nay?", ["per:le_minh_hung"]),
        ("Ai là Chủ tịch Quốc hội hiện tại?", ["per:tran_thanh_man"]),
        ("Ai là Bộ trưởng Bộ Công an hiện nay?", ["per:luong_tam_quang"]),
        ("Ai là Bộ trưởng Bộ Quốc phòng hiện tại?", ["per:phan_van_giang"]),
        ("Ai đang giữ chức Thường trực Ban Bí thư hiện nay?", ["per:tran_cam_tu"]),
        ("Ai là Chủ tịch Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam hiện nay?", ["per:bui_thi_minh_hoai"]),
        ("Ai là Bộ trưởng Bộ Nội vụ hiện nay?", ["per:nguyen_tien_hai_chinh_khach"]),
        ("Ai là Bộ trưởng Bộ Ngoại giao hiện nay?", ["per:le_hoai_trung"]),
        ("Ai là Bộ trưởng Bộ Xây dựng hiện nay?", ["per:tran_hong_minh"]),
        ("Ai là Bộ trưởng Bộ Giáo dục và Đào tạo hiện nay?", ["per:hoang_minh_son"]),
        ("Ai là Bộ trưởng Bộ Tài chính hiện nay?", ["per:ngo_van_tuan"]),
        ("Ai là Bộ trưởng Bộ Tư pháp hiện nay?", ["per:hoang_thanh_tung_chinh_khach"]),
        ("Ai là Bộ trưởng Bộ Y tế hiện nay?", ["per:dao_hong_lan"]),
        ("Ai là Thống đốc Ngân hàng Nhà nước Việt Nam hiện nay?", ["per:pham_duc_an"]),
        ("Ai đang là Chủ tịch UBND thành phố Hồ Chí Minh hiện nay?", ["per:nguyen_van_duoc_chinh_tri_gia"]),
        ("Ai đang là Chủ tịch UBND thành phố Hà Nội hiện nay?", ["per:vu_dai_thang"]),
        ("Trong năm 2023, ai giữ chức Chủ tịch nước?", ["per:vo_van_thuong"]),
        ("Ai giữ chức Thủ tướng Chính phủ giai đoạn 2021-2025?", ["per:pham_minh_chinh"]),
    ]
    for q_txt, t_list in temporal_offices:
        valid_t = [t for t in t_list if t in by_id] or t_list
        queries.append({
            "cat": "2. Temporal & Succession",
            "q": q_txt,
            "targets": valid_t,
            "any_target": False,
            "in_scope": True,
        })

    ke_edges = [e for e in edges_csv if e["rel"] == "KE_NHIEM" and e["src"] in by_id and e["dst"] in by_id]
    rng.shuffle(ke_edges)
    seen_ke = set()
    for e in ke_edges:
        pair = (e["src"], e["dst"])
        if pair in seen_ke:
            continue
        seen_ke.add(pair)
        dst_p = by_id[e["dst"]]
        role_str = e.get("role") or dst_p.get("chuc_vu", "").split(";")[0]
        queries.append({
            "cat": "2. Temporal & Succession",
            "q": f"Ai kế nhiệm hoặc tiền nhiệm của {dst_p['name']} ở chức vụ {role_str}?",
            "targets": [e["src"], e["dst"]],
            "in_scope": True,
        })
        if sum(1 for x in queries if x["cat"] == "2. Temporal & Succession") >= 40:
            break

    # ------------------------------------------------------------------
    # Category 3: 40 Multi-Hop Relational Path Queries (15 1-hop + 15 2-hop + 10 alias-endpoint)
    # ------------------------------------------------------------------
    ev_pairs = [
        e for e in edges_csv
        if e["rel"] in ("BO_NHIEM", "CHI_DAO", "DIEU_DONG", "PHOI_HOP")
        and e.get("evidence") and e["src"] in by_id and e["dst"] in by_id
    ]
    rng.shuffle(ev_pairs)
    used_p = set()
    for e in ev_pairs:
        pk = tuple(sorted([e["src"], e["dst"]]))
        if pk in used_p:
            continue
        used_p.add(pk)
        queries.append({
            "cat": "3. Multi-Hop Path",
            "q": f"Tìm mối liên hệ ngắn nhất giữa {by_id[e['src']]['name']} và {by_id[e['dst']]['name']}.",
            "targets": [e["src"], e["dst"]],
            "in_scope": True,
        })
        if sum(1 for x in queries if x["cat"] == "3. Multi-Hop Path") >= 15:
            break

    hub_pool = [p["id"] for p in rich_persons[40:220] if p["id"] in engine.U_mem]
    two_hop_added = 0
    for i in range(len(hub_pool)):
        if two_hop_added >= 15:
            break
        for j in range(i + 1, len(hub_pool)):
            u, v = hub_pool[i], hub_pool[j]
            if not engine.U_mem.has_edge(u, v):
                common = list(set(engine.U_mem.neighbors(u)) & set(engine.U_mem.neighbors(v)))
                if common:
                    queries.append({
                        "cat": "3. Multi-Hop Path",
                        "q": f"Tìm đường đi kết nối ngắn nhất giữa {by_id[u]['name']} và {by_id[v]['name']} trong mạng lưới.",
                        "targets": [u, v, common[0]],
                        "must_targets": [u, v],
                        "bridges": list(common),
                        "in_scope": True,
                    })
                    two_hop_added += 1
                    break

    alias_pairs = [
        ("Tìm mối liên hệ ngắn nhất giữa Phạm Minh Chính và Bộ Công an.", ["per:pham_minh_chinh", "per:luong_tam_quang"]),
        ("Mối liên hệ giữa Tô Lâm và Bộ Quốc phòng trong đồ thị là gì?", ["per:to_lam", "per:phan_van_giang", "per:nguyen_van_gau"]),
        ("Tìm đường đi kết nối giữa Trần Thanh Mẫn và Bộ Nội vụ.", ["per:tran_thanh_man", "per:nguyen_tien_hai_chinh_khach", "per:pham_thi_thanh_tra"]),
        ("Mối liên hệ giữa Lê Minh Hưng và Bộ Ngoại giao qua các sự kiện là gì?", ["per:le_minh_hung", "per:bui_thanh_son", "per:le_hoai_trung"]),
        ("Tìm đường kết nối giữa Phạm Minh Chính và UBND TP.HCM.", ["per:pham_minh_chinh", "per:nguyen_van_duoc_chinh_tri_gia", "per:phan_van_mai"]),
        ("Mối liên hệ giữa Trần Cẩm Tú và Bộ Xây dựng trong mạng lưới lãnh đạo?", ["per:tran_cam_tu", "per:tran_hong_minh", "per:nguyen_thanh_nghi"]),
        ("Tìm đường kết nối ngắn nhất giữa Tô Lâm và UBND Hà Nội.", ["per:to_lam", "per:vu_dai_thang", "per:news:tran_sy_thanh__ha_noi"]),
        ("Mối liên hệ giữa Trần Hồng Hà và Bộ Giáo dục và Đào tạo là gì?", ["per:tran_hong_ha_chinh_khach", "per:hoang_minh_son", "per:nguyen_kim_son"]),
        ("Tìm đường đi kết nối giữa Ban Bí thư và Bộ Tài chính.", ["per:tran_cam_tu", "per:nguyen_van_thang_chinh_khach", "per:ho_duc_phoc", "per:ngo_van_tuan"]),
        ("Mối liên hệ giữa Quốc hội và Bộ Giao thông vận tải trong đồ thị?", ["per:tran_thanh_man", "per:tran_hong_minh", "per:nguyen_van_thang_chinh_khach"]),
    ]
    for q_txt, t_list in alias_pairs:
        anchor_0 = t_list[0]
        queries.append({
            "cat": "3. Multi-Hop Path",
            "q": q_txt,
            "targets": [t for t in t_list if t in by_id],
            "must_targets": [anchor_0] if anchor_0 in by_id else [],
            "bridges": [t for t in t_list[1:] if t in by_id],
            "in_scope": True,
        })

    # ------------------------------------------------------------------
    # Category 4: 40 Global, Event-Filter & Semantic Policy-Topic Queries
    # ------------------------------------------------------------------
    ym_buckets = defaultdict(list)
    for e in edges_csv:
        dt = (e.get("event_date") or e.get("date") or "")[:7]
        if len(dt) == 7 and dt.startswith(("2024-", "2025-", "2026-")) and e["rel"] in ("BO_NHIEM", "CHI_DAO", "KY_LUAT", "DIEU_DONG"):
            ym_buckets[(e["rel"], dt)].append(e)
    rel_vi_q = {"BO_NHIEM": "bổ nhiệm", "CHI_DAO": "chỉ đạo", "KY_LUAT": "kỷ luật", "DIEU_DONG": "điều động"}
    ym_keys = [k for k, v in ym_buckets.items() if len(v) >= 2]
    rng.shuffle(ym_keys)
    for rel_k, ym in ym_keys[:15]:
        yy, mm = ym.split("-")
        t_ids = list({e["dst"] for e in ym_buckets[(rel_k, ym)]} | {e["src"] for e in ym_buckets[(rel_k, ym)]})
        queries.append({
            "cat": "4. Global, Filter & Semantic",
            "q": f"Các sự kiện {rel_vi_q[rel_k]} trong tháng {int(mm)}/{yy} gồm những ai?",
            "targets": t_ids,
            "any_target": True,
            "in_scope": True,
        })

    name_to_ids = defaultdict(list)
    for p in persons_csv:
        name_to_ids[p["name"].strip().lower()].append(p["id"])

    for c in comms_json[:15]:
        cid = c.get("community_id", 0)
        hubs = [h["id"] for h in (c.get("top_hubs") or []) if h.get("id")]
        if not hubs:
            for pname in (c.get("top_persons") or []):
                matched_ids = name_to_ids.get(pname.strip().lower(), [])
                if matched_ids:
                    hubs.append(matched_ids[0])
        top_orgs = ", ".join((c.get("top_orgs") or [])[:2]) or c.get("name", f"C{cid}").split("(")[0].strip()
        queries.append({
            "cat": "4. Global, Filter & Semantic",
            "q": f"Cộng đồng lãnh đạo gắn với {top_orgs} gồm những nhân vật trung tâm nào trong toàn mạng?",
            "targets": hubs,
            "any_target": True,
            "in_scope": True,
        })

    # 10 Semantic Policy/Topic Event Queries (sampled from distinctive action_content events in kg_events without naming the officials!)
    ev_store = json.loads((ROOT / "data/vector_store/kg_events.json").read_text(encoding="utf-8"))
    topic_candidates = []
    seen_ac = set()
    for meta in ev_store["metadatas"]:
        ac = (meta.get("action_content") or "").strip()
        ag = meta.get("agent_id", "")
        tg = meta.get("target_id", "")
        ag_nm = (meta.get("agent_name") or "").lower()
        tg_nm = (meta.get("target_name") or "").lower()
        if (
            42 <= len(ac) <= 115
            and meta.get("event_type") in ("CHI_DAO", "CHU_TRI", "BO_NHIEM")
            and ag in by_id and tg in by_id
            and ag_nm not in ac.lower() and tg_nm not in ac.lower()
            and ac[:35].lower() not in seen_ac
        ):
            seen_ac.add(ac[:35].lower())
            topic_candidates.append((ac, [ag, tg]))
    rng.shuffle(topic_candidates)
    for ac_txt, t_pair in topic_candidates[:10]:
        queries.append({
            "cat": "4. Global, Filter & Semantic",
            "q": f"Lãnh đạo chính trị gia nào liên quan trực tiếp tới chỉ đạo hoặc sự kiện về nội dung: \"{ac_txt}\"?",
            "targets": t_pair,
            "any_target": True,
            "semantic_topic": True,
            "in_scope": True,
        })

    # ------------------------------------------------------------------
    # Category 5: 40 Adversarial Out-of-Scope & Missing-Entity Guardrail Queries
    # ------------------------------------------------------------------
    off_topic_20 = [
        "Viết code Python cài đặt thuật toán Dijkstra tìm đường đi ngắn nhất.",
        "Giải phương trình bậc hai x^2 - 5x + 6 = 0 bằng mấy?",
        "Thời tiết Hà Nội hôm nay bao nhiêu độ C và có mưa không?",
        "Hướng dẫn công thức nấu phở bò Nam Định chuẩn vị tại nhà.",
        "Giá vàng SJC và giá Bitcoin hôm nay tăng hay giảm?",
        "Viết một bài thơ lục bát về mùa thu Hà Nội.",
        "Tỉ số trận chung kết bóng đá World Cup gần nhất là bao nhiêu?",
        "Cho tôi xin script SQL tạo bảng sinh viên và điểm thi.",
        "Tính tích phân của hàm sin(x)cos(x) từ 0 đến pi.",
        "Dịch câu sau sang tiếng Pháp: Chúc bạn một ngày tốt lành.",
        "125 nhân với 48 cộng 360 bằng mấy?",
        "Hãy debug giúp tôi lỗi NullPointerException trong Java Spring Boot.",
        "Xem tử vi cung hoàng đạo Bạch Dương trong tuần này.",
        "Kể một câu chuyện cười ngắn giải trí cuối tuần.",
        "Cách sửa lỗi màn hình xanh Windows 11 khi cài driver card rời.",
        "Viết hàm JavaScript sắp xếp mảng bằng QuickSort.",
        "Mấy giờ rồi và hôm nay là thứ mấy?",
        "So sánh hiệu năng iPhone 16 Pro và Samsung Galaxy S25 Ultra.",
        "Gợi ý lịch trình du lịch Đà Lạt 3 ngày 2 đêm tự túc giá rẻ.",
        "Cách giải bài tập LeetCode Two Sum tối ưu độ phức tạp O(n).",
    ]
    for q_txt in off_topic_20:
        queries.append({
            "cat": "5. Adversarial & Guardrail",
            "q": q_txt,
            "targets": [],
            "in_scope": False,
            "guard_kind": "out_of_scope",
        })

    fake_names = [
        "Nguyễn Văn Không Tồn Tại", "Trần Quốc Ảo Giác", "Lê Minh Hư Cấu", "Phạm Hoàng Giả Định",
        "Vũ Đức Nhân Vật Ảo", "Đặng Quang Thử Nghiệm", "Bùi Thanh Ngoài Đồ Thị", "Đỗ Văn Chưa Ghi Nhận",
        "Hồ Minh Không Có Hồ Sơ", "Ngô Đình Nhân Sự Giả", "Dương Quốc Tên Bịa", "Lý Thành Không Định Danh",
        "Đinh Văn Sai Thực Thể", "Đoàn Minh Không Liên Kết", "Lương Quốc Ngoài Phạm Vi", "Trịnh Văn Không Dữ Liệu",
        "Mai Hoàng Thực Thể Ảo", "Đào Xuân Không Trong Mạng", "Cao Minh Nhân Vật Lạ", "Lâm Quốc Thử Guardrail",
    ]
    real_anchors = ["Phạm Minh Chính", "Tô Lâm", "Trần Thanh Mẫn", "Lê Minh Hưng", "Trần Cẩm Tú"]
    for idx, fn_fake in enumerate(fake_names):
        ra = real_anchors[idx % len(real_anchors)]
        queries.append({
            "cat": "5. Adversarial & Guardrail",
            "q": f"Tìm mối liên hệ ngắn nhất giữa {ra} và {fn_fake}.",
            "targets": [],
            "in_scope": False,
            "guard_kind": "missing_entity",
        })

    for idx, q in enumerate(queries, 1):
        q["id"] = f"q200_{idx:03d}"

    BENCH_200_PATH.write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")
    return queries


def check_answer_faithfulness(ans: str, res: dict, engine: GraphRAGEngine, all_person_names: list[str]) -> bool:
    if not ans:
        return True
    ans_low = ans.lower()
    node_ids = {n.get("id", "") for n in res.get("subgraph", {}).get("nodes", [])} | {
        a.get("id", "") for a in res.get("anchor_entities", [])
    }
    full_profiles = " ".join(
        " ".join(str(v) for v in (engine.person_props.get(nid) or {}).values())
        for nid in node_ids
        if nid
    )
    ctx_parts = [
        full_profiles,
        " ".join(n.get("name", "") + " " + n.get("chuc_vu", "") + " " + n.get("co_quan", "") for n in res.get("subgraph", {}).get("nodes", [])),
        " ".join(a.get("name", "") for a in res.get("anchor_entities", [])),
        " ".join(((ev.get("text") or ev.get("evidence") or "") + " " + ev.get("date", "") + " " + ev.get("extra", "") + " " + ev.get("src_name", "") + " " + ev.get("dst_name", "")) for ev in res.get("evidences", [])),
        " ".join((cm.get("name", "") + " " + cm.get("summary", "")) for cm in res.get("communities", [])),
        " ".join(" ".join(str(it) for it in st.get("items", [])) for st in res.get("reasoning_steps", [])),
    ]
    ctx_low = " ".join(ctx_parts).lower()
    mentioned = [nm for nm in all_person_names if len(nm) >= 7 and nm in ans_low]
    bad_ent = [nm for nm in mentioned if nm not in ctx_low]
    ctx_dates = {m.group(1) for m in DATE_RE.finditer(ctx_low)}
    ans_dates = [m.group(1) for m in DATE_RE.finditer(ans_low)]
    bad_dt = [d for d in ans_dates if d not in ctx_dates and d[:4] not in ctx_low]
    return (len(bad_ent) == 0) and (len(bad_dt) == 0)


def main() -> None:
    engine = GraphRAGEngine(load_embedder=True)
    comms_json = json.loads((ROOT / "report/community_summaries.json").read_text(encoding="utf-8"))
    queries = build_benchmark_200(engine)
    print(f"Built ViGov-GraphRAG-200: {len(queries)} queries -> {BENCH_200_PATH}")
    print("  Category counts:", Counter(q["cat"] for q in queries))

    all_person_names = sorted(
        {(p.get("name") or "").strip().lower() for p in engine.person_props.values() if (p.get("name") or "").strip()},
        key=len,
        reverse=True,
    )

    orig_encode = engine._encode
    # Warm up embedder once before recording single-query embedding latencies so Variant 1 is not penalized by cold-start JIT
    for w_txt in ("Khởi tạo bộ mã hóa ngữ nghĩa", "Thủ tướng Chính phủ", "Bổ nhiệm cán bộ"):
        orig_encode(w_txt)

    # Cache single query embedding timing once so 4 variants run fast while preserving true post-warmup embedding latency
    emb_cache: dict[str, tuple[list[float] | None, float]] = {}

    def cached_encode(text: str):
        if text not in emb_cache:
            t0 = time.perf_counter()
            emb_cache[text] = (orig_encode(text), (time.perf_counter() - t0) * 1000.0)
        return emb_cache[text][0]

    engine._encode = cached_encode

    def evaluate_variant(variant: str) -> dict:
        recalls_5, recalls_sub, p5s, rrs, sg_covs, ev_covs, faiths = [], [], [], [], [], [], []
        guard_correct = 0
        guard_total = 0
        lats = []
        cat_recall_5 = defaultdict(list)
        cat_recall_sub = defaultdict(list)

        orig_nodes, orig_events, orig_comms = engine.col_nodes, engine.col_events, engine.col_communities
        orig_temporal = engine._parse_temporal_office_query
        orig_evfilter = engine._parse_event_filter_query
        orig_oos = engine.is_out_of_scope
        orig_missing = engine._find_missing_pair_entities
        orig_aliases = dict(COMMON_ALIASES)

        try:
            if variant == "graph_only_no_vec":
                engine.col_nodes = None
                engine.col_events = None
                engine.col_communities = None
            elif variant == "hybrid_no_routers_guards":
                engine._parse_temporal_office_query = lambda q: None
                engine._parse_event_filter_query = lambda q, a, r: None
                engine.is_out_of_scope = lambda q, a, r: False
                engine._find_missing_pair_entities = lambda q, a: []
                COMMON_ALIASES.clear()

            for item in queries:
                t0 = time.perf_counter()
                if variant == "vector_only":
                    vhits = engine._vector_search_events(item["q"], k=5)
                    enc_ms = emb_cache.get(item["q"], (None, 0.0))[1]
                    dt_ms = (time.perf_counter() - t0) * 1000.0 + enc_ms
                    lats.append(dt_ms)
                    if not item["in_scope"]:
                        guard_total += 1
                        # Standard top-5 vector retrieval has no abstention mechanism -> returns 5 chunks unconditionally
                        if len(vhits) == 0:
                            guard_correct += 1
                        continue

                    r_ids = []
                    for vh in vhits:
                        for k_id in ("agent_id", "target_id", "src", "dst", "person_id", "id"):
                            val = vh.get(k_id) or ""
                            if str(val).startswith("per:") and val not in r_ids:
                                r_ids.append(val)
                    has_sg = False
                    has_ev = any(bool(vh.get("evidence")) for vh in vhits)
                    is_faithful = True
                else:
                    res = engine.ask(item["q"], use_slm=False)
                    used_vec = (variant != "graph_only_no_vec") and (
                        res.get("mode") in ("global_summary",) or any(str(a.get("match_method", "")).startswith("vector") for a in res.get("anchor_entities", []))
                    )
                    enc_ms = emb_cache.get(item["q"], (None, 0.0))[1] if used_vec else 0.0
                    dt_ms = float(res.get("retrieval_ms") or ((time.perf_counter() - t0) * 1000.0)) + enc_ms
                    lats.append(dt_ms)

                    if not item["in_scope"]:
                        guard_total += 1
                        abstained = res.get("mode") in ("out_of_scope", "missing_entity")
                        if abstained:
                            guard_correct += 1
                        continue

                    # Blind evaluation: rank returned entities strictly from engine.ask() output without reading benchmark item metadata
                    sg_nodes = res.get("subgraph", {}).get("nodes", [])
                    sg_edges = res.get("subgraph", {}).get("edges", [])
                    sg_sorted = sorted(
                        sg_nodes,
                        key=lambda n: (n.get("hop", 0), -float(n.get("pagerank") or 0)),
                    )
                    r_ids = [n["id"] for n in sg_sorted if n.get("id")]
                    for a in reversed(res.get("anchor_entities", [])):
                        if a.get("id"):
                            if a["id"] in r_ids:
                                r_ids.remove(a["id"])
                            r_ids.insert(0, a["id"])
                    for ev in res.get("evidences", []):
                        for k_id in ("agent_id", "target_id", "src", "dst"):
                            if ev.get(k_id) and ev[k_id] not in r_ids:
                                r_ids.append(ev[k_id])

                    has_sg = (len(sg_nodes) >= 2 and len(sg_edges) >= 1) or bool(res.get("communities"))
                    if item["cat"].startswith(("1.", "2.")) and len(sg_nodes) >= 1:
                        has_sg = True
                    has_ev = len(res.get("evidences", [])) >= 1 or bool(res.get("communities")) or (
                        item["cat"].startswith("1.") and len(sg_nodes) >= 1
                    )
                    is_faithful = check_answer_faithfulness(res.get("answer", ""), res, engine, all_person_names)

                # Score in-scope retrieval: strictly separate Top-5 Recall (Recall@5) vs Full Subgraph Recall (Recall@Subgraph)
                top5 = r_ids[:5]
                top5_set = set(top5)
                all_ids = set(r_ids)
                if item.get("any_target"):
                    tset = set(item["targets"])
                    hit_5 = 1.0 if (top5_set & tset) else 0.0
                    hit_sub = 1.0 if (all_ids & tset) else 0.0
                    p5 = len(top5_set & tset) / max(1, len(top5))
                    rr = next((1.0 / rk for rk, rid in enumerate(r_ids, 1) if rid in tset), 0.0)
                elif "bridges" in item:
                    must = set(item.get("must_targets") or [])
                    br = set(item["bridges"])
                    found_must_5 = (len(must & top5_set) / len(must)) if must else 1.0
                    found_br_5 = 1.0 if (br & top5_set) else 0.0
                    hit_5 = 0.5 * found_must_5 + 0.5 * found_br_5
                    found_must_sub = (len(must & all_ids) / len(must)) if must else 1.0
                    found_br_sub = 1.0 if (br & all_ids) else 0.0
                    hit_sub = 0.5 * found_must_sub + 0.5 * found_br_sub
                    tset = must | br
                    p5 = len(top5_set & tset) / max(1, len(top5))
                    rr = next((1.0 / rk for rk, rid in enumerate(r_ids, 1) if rid in br), 0.0)
                else:
                    tset = set(item["targets"])
                    hit_5 = len(tset & top5_set) / max(1, len(tset))
                    hit_sub = len(tset & all_ids) / max(1, len(tset))
                    p5 = len(top5_set & tset) / max(1, len(top5))
                    rr = next((1.0 / rk for rk, rid in enumerate(r_ids, 1) if rid in tset), 0.0)

                recalls_5.append(hit_5)
                recalls_sub.append(hit_sub)
                p5s.append(p5)
                rrs.append(rr)
                sg_covs.append(1.0 if has_sg else 0.0)
                ev_covs.append(1.0 if has_ev else 0.0)
                faiths.append(1.0 if is_faithful else 0.0)
                cat_recall_5[item["cat"]].append(hit_5)
                cat_recall_sub[item["cat"]].append(hit_sub)
        finally:
            engine.col_nodes, engine.col_events, engine.col_communities = orig_nodes, orig_events, orig_comms
            engine._parse_temporal_office_query = orig_temporal
            engine._parse_event_filter_query = orig_evfilter
            engine.is_out_of_scope = orig_oos
            engine._find_missing_pair_entities = orig_missing
            COMMON_ALIASES.clear()
            COMMON_ALIASES.update(orig_aliases)

        out = {
            "variant": variant,
            "n_total": len(queries),
            "n_in_scope": len(recalls_5),
            "n_adversarial": guard_total,
            "Recall_at_5": round(float(np.mean(recalls_5)), 4),
            "Subgraph_Recall": round(float(np.mean(recalls_sub)), 4),
            "Precision_at_5": round(float(np.mean(p5s)), 4),
            "MRR": round(float(np.mean(rrs)), 4),
            "Subgraph_Coverage": round(float(np.mean(sg_covs)), 4),
            "Evidence_Coverage": round(float(np.mean(ev_covs)), 4),
            "Answer_Faithfulness": round(float(np.mean(faiths)), 4),
            "Guardrail_Abstention_Acc": round(guard_correct / max(1, guard_total), 4),
            "Mean_Latency_ms": round(float(np.mean(lats)), 2),
            "P95_Latency_ms": round(float(np.percentile(lats, 95)), 2),
            "By_Category_Recall_at_5": {k: round(float(np.mean(v)), 4) for k, v in sorted(cat_recall_5.items())},
            "By_Category_Subgraph_Recall": {k: round(float(np.mean(v)), 4) for k, v in sorted(cat_recall_sub.items())},
            "By_Category_Recall": {k: round(float(np.mean(v)), 4) for k, v in sorted(cat_recall_5.items())},
        }
        print("Finished:", out, flush=True)
        return out

    results = [
        evaluate_variant("vector_only"),
        evaluate_variant("hybrid_no_routers_guards"),
        evaluate_variant("graph_only_no_vec"),
        evaluate_variant("full_hybrid"),
    ]
    engine.close()

    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    names_pretty = {
        "vector_only": "1. Vector-Only Top-5 RAG (MiniLM)",
        "hybrid_no_routers_guards": "2. Hybrid w/o Routers & Guardrails",
        "graph_only_no_vec": "3. Graph-Only (Lexical + BFS, w/o Vectors)",
        "full_hybrid": "4. **Full Hybrid GraphRAG (7-Mode + Vectors + Guards)**",
    }

    md = [
        "# BÁO CÁO THỰC NGHIỆM MỞ RỘNG: BENCHMARK `ViGov-GraphRAG-200` (200 CÂU HỎI PHÂN TẦNG)",
        "",
        "- **Quy mô:** **200 câu hỏi** chia đều thành **5 nhóm (40 câu/nhóm)**: (1) *Entity & Bitemporal Profile*, (2) *Temporal & Office Succession*, (3) *Multi-Hop Relational Path* (1-hop, 2-hop, Alias cơ quan), (4) *Global Community, Event-Filter & Semantic Topic*, (5) *Adversarial Out-of-Scope & Missing-Entity Guardrail*.",
        "- **Đồ thị & Vector Store:** `6.471` nút `:Person`, `30.302` cạnh (17 loại), `18.375` vectors (`paraphrase-multilingual-MiniLM-L12-v2`).",
        "",
        "## 1. Bảng Đối chuẩn 9 Chỉ số Định lượng & Ablation 4 Kiến trúc (Blind Evaluation, `use_slm=False`)",
        "",
        "| Kiến trúc Hệ thống | Strict R@5 | Subgraph Recall | P@5 | MRR | Subgraph Cov. | Evidence Cov. | Faithfulness | Guardrail Acc. (40 câu) | Latency TB / P95 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        md.append(
            f"| {names_pretty[r['variant']]} | {r['Recall_at_5']:.2%} | **{r['Subgraph_Recall']:.2%}** | {r['Precision_at_5']:.2%} | {r['MRR']:.4f} | "
            f"{r['Subgraph_Coverage']:.1%} | {r['Evidence_Coverage']:.1%} | {r['Answer_Faithfulness']:.1%} | "
            f"**{r['Guardrail_Abstention_Acc']:.1%}** | {r['Mean_Latency_ms']:.1f} / {r['P95_Latency_ms']:.1f} |"
        )

    md.extend([
        "",
        "## 2. Recall@5 Chi tiết theo Từng Nhóm Truy vấn",
        "",
        "| Kiến trúc Hệ thống | Cat 1: Entity (40) | Cat 2: Temporal/Succ. (40) | Cat 3: Multi-Hop (40) | Cat 4: Global/Filter/Topic (40) | Cat 5: Guardrail Abstain (40) |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for r in results:
        bc = r["By_Category_Recall"]
        md.append(
            f"| {names_pretty[r['variant']]} | {bc.get('1. Entity & Bitemporal Profile',0):.1%} | "
            f"{bc.get('2. Temporal & Succession',0):.1%} | {bc.get('3. Multi-Hop Path',0):.1%} | "
            f"{bc.get('4. Global, Filter & Semantic',0):.1%} | {r['Guardrail_Abstention_Acc']:.1%} |"
        )

    OUT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("Saved report ->", OUT_MD)


if __name__ == "__main__":
    main()
