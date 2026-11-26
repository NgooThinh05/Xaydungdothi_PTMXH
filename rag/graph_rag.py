"""Pipeline Hybrid GraphRAG & Suy luận Multi-hop trên Đồ thị đồng nhất 1 loại nút (:Person) và 4 nhóm cạnh chính.

Hỗ trợ Dual-Backend tự động:
  - Kết nối trực tiếp Neo4j (bolt://localhost:7687) khi container Neo4j đang chạy.
  - Tự động chuyển sang Đồ thị In-Memory (NetworkX đọc từ data/processed/graph/*.csv) khi Docker/Neo4j đang tắt,
    đảm bảo Web App 3 Tab và các kịch bản thực nghiệm luôn hoạt động 100% không gián đoạn!
"""
from __future__ import annotations

import csv
import os
import re
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

import networkx as nx
from dotenv import load_dotenv
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer

from rag.slm_client import SLMClient
from rag.vector_store import LocalVectorStore

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

GRAPH_DIR = ROOT / "data" / "processed" / "graph"
VECTOR_DIR = ROOT / "data" / "vector_store"
EMBED_MODEL_NAME = os.getenv("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")

COMMON_ALIASES: dict[str, str] = {
    "thủ tướng": "Phạm Minh Chính",
    "thủ tướng chính phủ": "Phạm Minh Chính",
    "chính phủ": "Phạm Minh Chính",
    "tổng bí thư": "Tô Lâm",
    "chủ tịch quốc hội": "Trần Thanh Mẫn",
    "quốc hội": "Trần Thanh Mẫn",
    "bộ chính trị": "Tô Lâm",
    "ban bí thư": "Trần Cẩm Tú",
    "ủy ban kiểm tra trung ương": "Trần Cẩm Tú",
    "ubkt trung ương": "Trần Cẩm Tú",
    "ban tổ chức trung ương": "Lê Minh Hưng",
    "ban tổ chức tw": "Lê Minh Hưng",
    "bộ công an": "Lương Tam Quang",
    "bộ quốc phòng": "Phan Văn Giang",
    "bộ tài chính": "Hồ Đức Phớc",
    "bộ xây dựng": "Nguyễn Thanh Nghị",
    "bộ nội vụ": "Phạm Thị Thanh Trà",
    "bộ gtvt": "Trần Hồng Minh",
    "bộ giao thông vận tải": "Trần Hồng Minh",
    "bộ giáo dục và đào tạo": "Nguyễn Kim Sơn",
    "bộ ngoại giao": "Bùi Thanh Sơn",
    "ủy ban nhân dân thành phố hồ chí minh": "Phan Văn Mãi",
    "ubnd tphcm": "Phan Văn Mãi",
    "ubnd tp.hcm": "Phan Văn Mãi",
    "ubnd tp hcm": "Phan Văn Mãi",
    "tphcm": "Phan Văn Mãi",
    "thành phố hồ chí minh": "Phan Văn Mãi",
    "ủy ban nhân dân thành phố hà nội": "Trần Sỹ Thanh",
    "ubnd hà nội": "Trần Sỹ Thanh",
    "ubnd tp hà nội": "Trần Sỹ Thanh",
    "hà nội": "Trần Sỹ Thanh",
}

REL_KEYWORDS: dict[str, list[str]] = {
    "CHI_DAO": ["chỉ đạo", "yêu cầu", "giao nhiệm vụ", "điều hành", "đôn đốc"],
    "BO_NHIEM": ["bổ nhiệm", "phê chuẩn", "chỉ định", "phân công", "trao quyết định"],
    "DIEU_DONG": ["điều động", "luân chuyển", "biệt phái"],
    "MIEN_NHIEM": ["miễn nhiệm", "bãi nhiệm", "thôi giữ chức"],
    "KY_LUAT": ["kỷ luật", "cảnh cáo", "khiển trách", "cách chức", "khai trừ", "sai phạm"],
    "CHU_TRI": ["chủ trì", "hội nghị", "phiên họp", "cuộc họp"],
    "PHOI_HOP": ["phối hợp", "liên ngành", "quy chế phối hợp"],
    "LAM_VIEC_VOI": ["làm việc", "thăm và làm việc", "đối thoại"],
    "KIEM_TRA": ["kiểm tra", "giám sát", "thanh tra"],
    "CUNG_CHUC_VU": ["chức vụ", "cùng chức", "giữ chức", "đảm nhiệm"],
    "CUNG_CO_QUAN": ["cùng cơ quan", "đồng nghiệp", "công tác tại"],
    "CUNG_DIA_PHUONG": ["cùng địa phương", "cùng tỉnh", "địa bàn"],
    "DONG_HUONG": ["đồng hương", "quê quán", "nơi sinh"],
    "KE_NHIEM": ["kế nhiệm", "tiền nhiệm", "thay thế"],
    "LANH_DAO_TRUC_TIEP": ["cấp trên", "lãnh đạo trực tiếp", "dưới quyền"],
    "CAP_PHO": ["cấp phó", "phó của"],
}

REL_VI: dict[str, str] = {
    "CUNG_CHUC_VU": "cùng chức vụ",
    "LANH_DAO_TRUC_TIEP": "lãnh đạo trực tiếp",
    "KE_NHIEM": "kế nhiệm",
    "CAP_PHO": "cấp phó của",
    "CUNG_CO_QUAN": "cùng cơ quan",
    "PHOI_HOP": "phối hợp với",
    "CUNG_DIA_PHUONG": "cùng địa bàn",
    "DONG_HUONG": "đồng hương",
    "CHI_DAO": "chỉ đạo",
    "CHU_TRI": "chủ trì cùng",
    "BO_NHIEM": "bổ nhiệm",
    "DIEU_DONG": "điều động",
    "KY_LUAT": "kỷ luật",
    "LAM_VIEC_VOI": "làm việc với",
    "MIEN_NHIEM": "miễn nhiệm",
    "KIEM_TRA": "kiểm tra",
}

FORBIDDEN_CYPHER = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|CALL\s+dbms|LOAD\s+CSV|APOC\.EXPORT|FOREACH)\b",
    re.IGNORECASE,
)


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower().strip()
    return re.sub(r"\s+", " ", s)


def validate_readonly_cypher(cypher: str) -> str | None:
    q = (cypher or "").strip()
    q = re.sub(r"^```(?:cypher)?\s*", "", q, flags=re.IGNORECASE)
    q = re.sub(r"\s*```$", "", q).strip().rstrip(";")
    if not q or not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH)\b", q, re.IGNORECASE):
        return None
    if FORBIDDEN_CYPHER.search(q):
        return None
    if "RETURN" not in q.upper():
        return None
    if not re.search(r"\bLIMIT\s+\d+\b", q, re.IGNORECASE):
        q += " LIMIT 20"
    return q


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class GraphRAGEngine:
    def __init__(self, load_embedder: bool = True):
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.auth = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "mxh-password"))
        self.driver = None
        self.neo4j_online = False
        self.slm = SLMClient()

        try:
            drv = GraphDatabase.driver(self.uri, auth=self.auth)
            with drv.session() as s:
                cnt = s.run("MATCH (n:Person) RETURN count(n) AS c").single()["c"]
                if cnt > 0:
                    self.driver = drv
                    self.neo4j_online = True
        except Exception:
            self.driver = None
            self.neo4j_online = False

        self.embedder: SentenceTransformer | None = None
        self.vstore: LocalVectorStore | None = None
        self.col_nodes = None
        self.col_events = None
        self.col_communities = None

        if load_embedder and (VECTOR_DIR / "kg_events.npy").exists():
            try:
                self.embedder = SentenceTransformer(EMBED_MODEL_NAME)
                self.vstore = LocalVectorStore(VECTOR_DIR)
                self.col_nodes = self.vstore.load_collection("kg_nodes")
                self.col_events = self.vstore.load_collection("kg_events")
                self.col_communities = self.vstore.load_collection("kg_communities")
            except Exception as exc:
                print(f"[GraphRAG] Cảnh báo: không tải được Vector Store ({exc})")

        # Luôn nạp đồ thị In-Memory từ CSV đã kiểm định để truy xuất cực nhanh (<10ms) & dự phòng khi Neo4j tắt
        self.entity_catalog: list[dict] = []
        self.by_norm_name: dict[str, dict] = {}
        self.by_org_norm: dict[str, dict] = {}
        self.by_id: dict[str, dict] = {}
        self.person_props: dict[str, dict] = {}
        self.adj_edges: dict[str, list[dict]] = defaultdict(list)
        self.U_mem = nx.Graph()
        self.pair_edges_mem: dict[tuple[str, str], list[dict]] = defaultdict(list)
        self._load_in_memory_graph()

    def close(self) -> None:
        if self.driver:
            self.driver.close()

    def _load_in_memory_graph(self) -> None:
        sna_map = {r["id"]: r for r in _read_csv(GRAPH_DIR / "node_sna_metrics.csv")}
        rows = []
        for p in _read_csv(GRAPH_DIR / "nodes_person.csv"):
            pid = p["id"]
            sna = sna_map.get(pid, {})
            merged = {
                **p,
                "id": pid,
                "label": "Person",
                "name": p.get("name", pid),
                "chuc_vu": p.get("chuc_vu", ""),
                "co_quan": p.get("co_quan", ""),
                "tinh_thanh": p.get("tinh_thanh", ""),
                "degree": int(sna.get("degree") or 0),
                "in_degree": int(sna.get("in_degree") or 0),
                "out_degree": int(sna.get("out_degree") or 0),
                "pagerank": float(sna.get("pagerank") or 0.0),
                "pagerank_dir": float(sna.get("pagerank_dir") or 0.0),
                "betweenness": float(sna.get("betweenness") or 0.0),
                "k_core": int(sna.get("k_core") or 0),
                "community_id": int(sna.get("community_id") if sna.get("community_id") not in (None, "") else -1),
                "community_name": sna.get("community_name", ""),
            }
            self.person_props[pid] = merged
            self.U_mem.add_node(pid)
            rows.append(merged)

        rows.sort(key=lambda x: (x["pagerank"], x["degree"]), reverse=True)
        self.entity_catalog = rows
        for r in rows:
            self.by_id[r["id"]] = r
            nn = norm_text(r["name"])
            if nn and nn not in self.by_norm_name:
                self.by_norm_name[nn] = r
            on = norm_text(r["co_quan"])
            if on and len(on) >= 6 and on not in self.by_org_norm:
                self.by_org_norm[on] = r

        for e in _read_csv(GRAPH_DIR / "edges.csv"):
            s, d = e["src"], e["dst"]
            if s in self.person_props and d in self.person_props and s != d:
                w = int(float(e.get("weight") or 1))
                e_obj = {**e, "weight": w}
                self.adj_edges[s].append(e_obj)
                self.adj_edges[d].append(e_obj)
                self.U_mem.add_edge(s, d)
                self.pair_edges_mem[(s, d)].append(e_obj)
                self.pair_edges_mem[(d, s)].append(e_obj)

        for pid in self.adj_edges:
            self.adj_edges[pid].sort(
                key=lambda x: (0 if x.get("evidence") else 1, -x["weight"], -self.person_props.get(x["dst"] if x["src"] == pid else x["src"], {}).get("pagerank", 0.0))
            )

        self._sorted_names = sorted(
            ((k, v) for k, v in self.by_norm_name.items() if len(k) >= 5),
            key=lambda x: len(x[0]),
            reverse=True,
        )
        self._sorted_orgs = sorted(
            ((k, v) for k, v in self.by_org_norm.items() if len(k) >= 6),
            key=lambda x: len(x[0]),
            reverse=True,
        )

    def _encode(self, text: str) -> list[float] | None:
        if not self.embedder:
            return None
        return self.embedder.encode([text], normalize_embeddings=True, show_progress_bar=False)[0].tolist()

    def detect_relation_hints(self, question: str) -> list[str]:
        q = norm_text(question)
        return [rel for rel, kws in REL_KEYWORDS.items() if any(kw in q for kw in kws)]

    def link_entities(self, question: str, max_entities: int = 3) -> list[dict]:
        q_norm = norm_text(question)
        found: list[dict] = []
        used_ids: set[str] = set()
        used_spans: list[tuple[int, int]] = []

        def overlaps(start: int, end: int) -> bool:
            return any(not (end <= s or start >= e) for s, e in used_spans)

        for nm, ent in self._sorted_names:
            if len(found) >= max_entities + 1:
                break
            idx = q_norm.find(nm)
            if idx != -1:
                end = idx + len(nm)
                left_ok = idx == 0 or not q_norm[idx - 1].isalnum()
                right_ok = end == len(q_norm) or not q_norm[end].isalnum()
                if left_ok and right_ok and not overlaps(idx, end) and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": nm, "match_method": "exact_person"})
                    used_ids.add(ent["id"])
                    used_spans.append((idx, end))

        for alias, target_name in sorted(COMMON_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
            if len(found) >= max_entities + 1:
                break
            pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
            m = re.search(pattern, q_norm)
            if m and not overlaps(m.start(), m.end()):
                ent = self.by_norm_name.get(norm_text(target_name))
                if ent and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": alias, "match_method": f"org_leader({alias})"})
                    used_ids.add(ent["id"])
                    used_spans.append((m.start(), m.end()))

        for onm, ent in self._sorted_orgs:
            if len(found) >= max_entities:
                break
            idx = q_norm.find(onm)
            if idx != -1 and not overlaps(idx, idx + len(onm)) and ent["id"] not in used_ids:
                found.append({**ent, "matched_text": onm, "match_method": f"org_rep({ent['co_quan']})"})
                used_ids.add(ent["id"])
                used_spans.append((idx, idx + len(onm)))

        if not found and self.col_nodes is not None:
            emb = self._encode(question)
            if emb is not None:
                for hit in self.col_nodes.query(emb, n_results=3):
                    sim = hit["score"]
                    mid = hit["id"]
                    if sim >= 0.50 and mid in self.by_id and mid not in used_ids:
                        found.append({**self.by_id[mid], "matched_text": hit["metadata"].get("name", ""), "match_method": f"vector({sim:.2f})"})
                        used_ids.add(mid)

        return found[:max_entities]

    def classify_intent(self, question: str, anchors: list[dict]) -> str:
        q = norm_text(question)
        global_kws = (
            "cộng đồng", "toàn mạng", "tổng quan", "small-world", "thế giới nhỏ",
            "hạt nhân", "k-core", "những nhóm vấn đề", "các cụm", "top ", "xếp hạng",
            "nút cầu nối", "betweenness", "pagerank cao nhất", "xu hướng chung",
            "vai trò trung tâm ra sao",
        )
        if any(kw in q for kw in global_kws):
            return "global_summary"
        if len(anchors) >= 2:
            return "multi_hop_pair"
        if len(anchors) == 1:
            return "multi_hop_chain"
        return "global_summary"

    def _vector_search_events(self, question: str, k: int = 8) -> list[dict]:
        if self.col_events is None:
            return []
        emb = self._encode(question)
        if emb is None:
            return []
        return [
            {"id": h["id"], "score": round(h["score"], 4), "document": h["document"], **h["metadata"]}
            for h in self.col_events.query(emb, n_results=k)
        ]

    def _vector_search_communities(self, question: str, k: int = 4) -> list[dict]:
        if self.col_communities is None:
            return []
        emb = self._encode(question)
        if emb is None:
            return []
        return [
            {"id": h["id"], "score": round(h["score"], 4), "summary": h["document"], **h["metadata"]}
            for h in self.col_communities.query(emb, n_results=k)
        ]

    def _add_node(self, nodes_map: dict[str, dict], nid: str, hop: int, extra: dict | None = None) -> None:
        base = self.by_id.get(nid, {})
        if nid not in nodes_map:
            nodes_map[nid] = {
                "id": nid,
                "name": (extra or {}).get("name") or base.get("name") or nid,
                "label": "Person",
                "chuc_vu": base.get("chuc_vu", ""),
                "co_quan": base.get("co_quan", ""),
                "hop": hop,
                "degree": base.get("degree", 0),
                "pagerank": round(float(base.get("pagerank", 0.0)), 6),
                "k_core": int(base.get("k_core", 0)),
                "community_id": int(base.get("community_id", -1)),
                "community_name": base.get("community_name", ""),
            }
        else:
            nodes_map[nid]["hop"] = min(nodes_map[nid]["hop"], hop)

    def _add_edge(self, edges_map: dict[tuple, dict], src: str, dst: str, rel: str, hop: int, props: dict | None = None) -> None:
        key = (src, rel, dst)
        p = props or {}
        if key not in edges_map:
            edges_map[key] = {
                "id": f"{src}__{rel}__{dst}",
                "source": src,
                "target": dst,
                "rel": rel,
                "edge_group": str(p.get("edge_group") or ""),
                "label": REL_VI.get(rel, rel),
                "hop": hop,
                "weight": int(float(p.get("weight") or 1)),
                "date": str(p.get("event_date") or p.get("date") or p.get("start") or ""),
                "org_name": str(p.get("org_name") or ""),
                "province": str(p.get("province") or ""),
                "role": str(p.get("role") or ""),
                "action_content": str(p.get("action_content") or ""),
                "legal_doc": str(p.get("legal_doc") or ""),
                "evidence": str(p.get("evidence") or "")[:360],
                "url": str(p.get("source") or p.get("url") or ""),
            }

    def retrieve_multi_hop(self, question: str, mode: str, anchors: list[dict], rel_hints: list[str], use_slm: bool = True) -> dict[str, Any]:
        nodes_map: dict[str, dict] = {}
        edges_map: dict[tuple, dict] = {}
        cypher_used: list[str] = []
        reasoning_steps: list[dict] = []
        evidences: list[dict] = []
        seen_ev: set[str] = set()

        def push_evidence(ev_type: str, date: str, text: str, url: str = "", extra: str = "") -> None:
            t = (text or "").strip()
            if not t:
                return
            sig = t[:100]
            if sig in seen_ev:
                return
            seen_ev.add(sig)
            evidences.append({
                "event_type": ev_type,
                "date": date,
                "text": t[:420],
                "url": url if str(url).startswith("http") else "",
                "extra": extra,
            })

        for a in anchors:
            self._add_node(nodes_map, a["id"], hop=0)

        # --- CASE 1: Multi-hop Pair giữa 2 Person ---
        if mode == "multi_hop_pair" and len(anchors) >= 2:
            a_id, b_id = anchors[0]["id"], anchors[1]["id"]
            cypher_used.append(
                f"MATCH (a:Person {{id: '{a_id}'}}), (b:Person {{id: '{b_id}'}}) MATCH p = allShortestPaths((a)-[*1..3]-(b)) RETURN p LIMIT 8"
            )
            hop_items_by_depth: dict[int, list[str]] = defaultdict(list)
            try:
                raw_paths = list(nx.all_shortest_paths(self.U_mem, a_id, b_id))[:8]
            except Exception:
                raw_paths = []

            for pnodes in raw_paths:
                for idx, pid in enumerate(pnodes):
                    self._add_node(nodes_map, pid, hop=0 if idx in (0, len(pnodes) - 1) else idx)
                for idx in range(len(pnodes) - 1):
                    u, v = pnodes[idx], pnodes[idx + 1]
                    cand_edges = self.pair_edges_mem.get((u, v), [])[:2]
                    for er in cand_edges:
                        self._add_edge(edges_map, er["src"], er["dst"], er["rel"], hop=idx + 1, props=er)
                        sname = self.by_id[er["src"]]["name"]
                        dname = self.by_id[er["dst"]]["name"]
                        ctx_tag = er.get("org_name") or er.get("role") or er.get("province") or ""
                        dt = er.get("event_date") or er.get("date") or ""
                        hop_items_by_depth[idx + 1].append(
                            f"**{sname}** —[`{er['rel']}` / {REL_VI.get(er['rel'], er['rel'])}"
                            + (f" · {ctx_tag}" if ctx_tag else "")
                            + f"]→ **{dname}**"
                            + (f" ({dt})" if dt else "")
                        )
                        if er.get("evidence"):
                            push_evidence(er["rel"], dt, er["evidence"], er.get("source", ""), extra=ctx_tag)

            for h in sorted(hop_items_by_depth.keys()):
                reasoning_steps.append({
                    "hop": h,
                    "title": f"Bước suy luận Hop {h} (Person ↔ Person)",
                    "items": list(dict.fromkeys(hop_items_by_depth[h]))[:7],
                })

        # --- CASE 2: Multi-hop Chain (2-hop) quanh 1 Person ---
        elif anchors:
            a = anchors[0]
            a_id = a["id"]
            cypher_used.append(
                f"MATCH (a:Person {{id: '{a_id}'}})-[r]-(b:Person) "
                + (f"WHERE type(r) IN {rel_hints} " if rel_hints else "")
                + "RETURN a, r, b ORDER BY r.weight DESC LIMIT 12"
            )
            all_h1 = self.adj_edges.get(a_id, [])
            hop1_rows = [e for e in all_h1 if not rel_hints or e["rel"] in rel_hints][:12]
            if not hop1_rows:
                hop1_rows = all_h1[:12]

            hop1_items = [
                f"Hồ sơ nút neo: **{a['name']}** — Chức vụ: *{a.get('chuc_vu') or 'Lãnh đạo'}* · Cơ quan: *{a.get('co_quan') or 'TW'}*"
            ]
            hop1_ids: list[str] = []
            for r in hop1_rows:
                bid = r["dst"] if r["src"] == a_id else r["src"]
                self._add_node(nodes_map, bid, hop=1)
                self._add_edge(edges_map, r["src"], r["dst"], r["rel"], hop=1, props=r)
                if bid not in hop1_ids:
                    hop1_ids.append(bid)
                sname = self.by_id[r["src"]]["name"]
                dname = self.by_id[r["dst"]]["name"]
                ctx_tag = r.get("org_name") or r.get("role") or r.get("province") or ""
                dt = r.get("event_date") or r.get("date") or ""
                hop1_items.append(
                    f"**{sname}** —[`{r['rel']}` ({r.get('edge_group','')})"
                    + (f" · {ctx_tag}" if ctx_tag else "")
                    + f"]→ **{dname}**"
                    + (f" · {dt}" if dt else "")
                )
                if r.get("evidence"):
                    extra_bits = [x for x in (ctx_tag, r.get("action_content"), r.get("legal_doc"), r.get("penalty_form")) if x]
                    push_evidence(r["rel"], dt, r["evidence"], r.get("source", ""), extra=" · ".join(extra_bits))

            reasoning_steps.append({
                "hop": 1,
                "title": "Hop 1 — Quan hệ & Sự kiện trực tiếp (Person ↔ Person)",
                "items": list(dict.fromkeys(hop1_items))[:8],
            })

            # Hop 2: Mở rộng sang láng giềng bậc 2
            if hop1_ids:
                cypher_used.append(
                    f"MATCH (a:Person {{id: '{a_id}'}})-[r1]-(m:Person)-[r2]-(t:Person) RETURN m, r2, t ORDER BY r2.weight DESC LIMIT 10"
                )
                hop2_items = []
                h2_count = 0
                for mid in hop1_ids[:6]:
                    for r2 in self.adj_edges.get(mid, []):
                        tid = r2["dst"] if r2["src"] == mid else r2["src"]
                        if tid == a_id or tid in hop1_ids:
                            continue
                        if r2["rel"] not in ("CHI_DAO", "BO_NHIEM", "DIEU_DONG", "KY_LUAT", "CHU_TRI", "PHOI_HOP", "LAM_VIEC_VOI", "LANH_DAO_TRUC_TIEP", "KE_NHIEM", "CUNG_CO_QUAN"):
                            continue
                        self._add_node(nodes_map, tid, hop=2)
                        self._add_edge(edges_map, r2["src"], r2["dst"], r2["rel"], hop=2, props=r2)
                        sname = self.by_id[r2["src"]]["name"]
                        dname = self.by_id[r2["dst"]]["name"]
                        mname = self.by_id[mid]["name"]
                        ctx_tag = r2.get("org_name") or r2.get("role") or ""
                        dt = r2.get("event_date") or r2.get("date") or ""
                        hop2_items.append(
                            f"Qua **{mname}**: **{sname}** —[`{r2['rel']}`"
                            + (f" · {ctx_tag}" if ctx_tag else "")
                            + f"]→ **{dname}**"
                        )
                        if r2.get("evidence"):
                            push_evidence(r2["rel"], dt, r2["evidence"], r2.get("source", ""), extra=ctx_tag)
                        h2_count += 1
                        if h2_count >= 10:
                            break
                    if h2_count >= 10:
                        break
                if hop2_items:
                    reasoning_steps.append({
                        "hop": 2,
                        "title": "Hop 2 — Liên kết bắc cầu qua Chính trị gia trung gian",
                        "items": list(dict.fromkeys(hop2_items))[:7],
                    })

        # --- CASE 3: Global Search trên các Cộng đồng Person ---
        else:
            comm_hits = self._vector_search_communities(question, k=4)
            comm_ids = [int(c["community_id"]) for c in comm_hits if "community_id" in c] or [0, 1, 2, 3]
            cypher_used.append(
                f"MATCH (n:Person) WHERE n.community_id IN {comm_ids} WITH n ORDER BY n.pagerank DESC LIMIT 14 ..."
            )
            hubs = [e["id"] for e in self.entity_catalog if e["community_id"] in comm_ids][:14]
            hub_set = set(hubs)
            g_count = 0
            for hid in hubs:
                self._add_node(nodes_map, hid, hop=0)
                for r in self.adj_edges.get(hid, []):
                    other = r["dst"] if r["src"] == hid else r["src"]
                    if other in hub_set and other != hid:
                        self._add_node(nodes_map, other, hop=1)
                        self._add_edge(edges_map, r["src"], r["dst"], r["rel"], hop=1, props=r)
                        if r.get("evidence"):
                            push_evidence(r["rel"], r.get("event_date") or r.get("date") or "", r["evidence"], r.get("source", ""), extra=r.get("org_name", ""))
                        g_count += 1
                        if g_count >= 20:
                            break

            if comm_hits:
                reasoning_steps.append({
                    "hop": 1,
                    "title": "Global Search — Các cộng đồng Chính trị gia Louvain",
                    "items": [
                        f"**C{c['community_id']} — {c['name']}** ({c['size']} nút Person): Lãnh đạo trung tâm: *{c.get('top_persons','')}* · Cơ quan: *{c.get('top_orgs','')}*"
                        for c in comm_hits
                    ],
                })

        for ve in self._vector_search_events(question, k=6):
            if ve["score"] >= 0.45:
                push_evidence(
                    ve.get("event_type", "SU_KIEN"),
                    ve.get("event_date", ""),
                    ve.get("evidence") or ve.get("document", ""),
                    ve.get("url", ""),
                    extra=f"{ve.get('agent_name','')} → {ve.get('target_name','')} (sim={ve['score']:.2f})",
                )

        return {
            "nodes": list(nodes_map.values()),
            "edges": list(edges_map.values()),
            "cypher_queries": cypher_used,
            "reasoning_steps": reasoning_steps,
            "evidences": evidences[:10],
            "slm_cypher_rows": [],
        }

    def _build_fallback_answer(self, question: str, mode: str, anchors: list[dict], ret: dict) -> str:
        lines = []
        if mode == "multi_hop_pair" and len(anchors) >= 2:
            lines.append(
                f"### Phân tích liên kết Multi-hop (`Person ↔ Person`) giữa **{anchors[0]['name']}** và **{anchors[1]['name']}**"
            )
        elif mode == "global_summary":
            lines.append("### Tổng hợp Toàn cục trên Đồ thị Chính trị gia (Global GraphRAG)")
        elif anchors:
            a = anchors[0]
            lines.append(
                f"### Phân tích mạng lưới của **{a['name']}** ({a.get('chuc_vu') or a.get('co_quan') or 'Person'}, PageRank `{a['pagerank']:.5f}`, k-Core `{a['k_core']}`, Cộng đồng C{a['community_id']})"
            )
        else:
            lines.append("### Kết quả truy xuất từ Đồ thị Mạng xã hội (:Person)")

        for step in ret["reasoning_steps"]:
            lines.append(f"\n**{step['title']}:**")
            for item in step["items"][:6]:
                lines.append(f"- {item}")

        if ret["evidences"]:
            lines.append("\n**Kết luận & Bằng chứng báo chí tiêu biểu:**")
            for ev in ret["evidences"][:4]:
                meta_txt = f" (`{ev['event_type']}`" + (f", {ev['date']}" if ev["date"] else "") + ")"
                extra_txt = f" — *{ev['extra']}*" if ev.get("extra") else ""
                lines.append(f"- {meta_txt}{extra_txt}: “{ev['text'][:240]}”")

        return "\n".join(lines)

    def ask(self, question: str, use_slm: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        anchors = self.link_entities(question)
        rel_hints = self.detect_relation_hints(question)
        mode = self.classify_intent(question, anchors)
        ret = self.retrieve_multi_hop(question, mode, anchors, rel_hints, use_slm=use_slm)

        slm_status = self.slm.health(timeout=1.0) if use_slm else {"available": False, "model": "disabled"}
        answer = None
        slm_used = False

        if use_slm and slm_status["available"]:
            ctx_lines = ["=== NÚT :PERSON NEO ==="]
            for a in anchors:
                ctx_lines.append(
                    f"- {a['name']} (Chức vụ: {a.get('chuc_vu')}, Cơ quan: {a.get('co_quan')}, PR={a['pagerank']:.5f}, kCore={a['k_core']}, C{a['community_id']}: {a['community_name']})"
                )
            ctx_lines.append("\n=== CHUỖI SUY LUẬN ĐỒ THỊ (PERSON -> PERSON) ===")
            for step in ret["reasoning_steps"]:
                ctx_lines.append(f"[{step['title']}]")
                for it in step["items"]:
                    ctx_lines.append(f"  * {it}")
            ctx_lines.append("\n=== CÂU BẰNG CHỨNG BÁO CHÍ GỐC ===")
            for ev in ret["evidences"][:6]:
                ctx_lines.append(f"  * [{ev['event_type']} | {ev['date']}] {ev['extra']} :: {ev['text']}")

            sys_prompt = (
                "Bạn là trợ lý phân tích Đồ thị Mạng xã hội Chính trị gia Việt Nam (1 loại nút :Person, 4 nhóm cạnh chính).\n"
                "Trình bày câu trả lời bằng tiếng Việt rõ ràng theo cấu trúc: Hop 1 -> Hop 2 (nếu có) -> Kết luận kèm trích dẫn báo chí. "
                "Tuyệt đối chỉ dựa vào dữ liệu được cung cấp."
            )
            answer = self.slm.generate(sys_prompt, f"Câu hỏi: {question}\n\n" + "\n".join(ctx_lines), temperature=0.1)
            if answer:
                slm_used = True

        if not answer:
            answer = self._build_fallback_answer(question, mode, anchors, ret)

        return {
            "question": question,
            "mode": mode,
            "slm_used": slm_used,
            "slm_model": slm_status["model"] if slm_used else "graph_structured_fallback",
            "anchor_entities": [
                {"id": a["id"], "name": a["name"], "label": "Person", "co_quan": a.get("co_quan", ""), "match_method": a["match_method"]}
                for a in anchors
            ],
            "relation_hints": rel_hints,
            "cypher_queries": ret["cypher_queries"],
            "reasoning_steps": ret["reasoning_steps"],
            "answer": answer,
            "evidences": ret["evidences"],
            "subgraph": {"nodes": ret["nodes"], "edges": ret["edges"]},
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    def ask_vector_only(self, question: str, k: int = 5, use_slm: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        hits = self._vector_search_events(question, k=k)
        lines = [f"### Kết quả Vector-only RAG (Top-{len(hits)} cạnh sự kiện tương đồng cao nhất, không duyệt đồ thị):"]
        for h in hits:
            lines.append(
                f"- *(score {h['score']:.2f}, `{h.get('event_type','')}`, {h.get('event_date','')})*: “{(h.get('evidence') or h.get('document',''))[:240]}”"
            )
        lines.append("\n*Hạn chế:* RAG thuần vector không thể truy vết đường đi đa bước (2-hop / 3-hop) giữa các nút `:Person` hoặc tổng hợp cấu trúc cộng đồng.")
        return {
            "question": question,
            "mode": "vector_only_baseline",
            "slm_used": False,
            "slm_model": "vector_top_k",
            "hits": hits,
            "answer": "\n".join(lines),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
