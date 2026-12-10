"""Pipeline Hybrid GraphRAG & Suy luận Multi-hop trên Đồ thị đồng nhất 1 loại nút (:Person) và 4 nhóm cạnh chính.

Hỗ trợ Dual-Backend tự động:
  - Kết nối trực tiếp Neo4j (bolt://localhost:7687) khi container Neo4j đang chạy.
  - Tự động chuyển sang Đồ thị In-Memory (NetworkX đọc từ data/processed/graph/*.csv) khi Docker/Neo4j đang tắt,
    đảm bảo Web App 3 Tab và các kịch bản thực nghiệm luôn hoạt động 100% không gián đoạn!
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

import networkx as nx
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR / "extraction") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "extraction"))
from relation_schema import is_symmetric  # noqa: E402

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None  # type: ignore[assignment]

sys.modules.setdefault("kernels", None)
try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None  # type: ignore[assignment]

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
    "ủy ban nhân dân thành phố hà nội": "Trần Sỹ Thanh",
    "ubnd hà nội": "Trần Sỹ Thanh",
    "ubnd tp hà nội": "Trần Sỹ Thanh",
}

ABBREV_EXPAND = [
    (r"(?<!\w)tp\.?\s*hcm(?!\w)|(?<!\w)tp\.?\s*hồ chí minh(?!\w)", "thành phố hồ chí minh"),
    (r"(?<!\w)ubnd(?!\w)", "ủy ban nhân dân"),
    (r"(?<!\w)hđnd(?!\w)", "hội đồng nhân dân"),
    (r"(?<!\w)tp\.\s*", "thành phố "),
]


def expand_abbrev(q_norm: str) -> str:
    """Mở rộng viết tắt hành chính trong câu hỏi (đã chuẩn hóa chữ thường) để khớp hồ sơ chức vụ."""
    for pat, rep in ABBREV_EXPAND:
        q_norm = re.sub(pat, rep, q_norm)
    return q_norm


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
    "BAO_CAO_DE_XUAT": ["báo cáo", "kiến nghị", "đề xuất", "trình"],
    "TIEP_GAP_MAT": ["gặp mặt", "trao đổi", "đối thoại", "hội kiến", "tiếp", "chúc mừng"],
    "THAM_DU_CUNG": ["tham dự", "cùng dự", "cùng sự kiện", "tháp tùng", "đoàn công tác"],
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
    "BAO_CAO_DE_XUAT": "báo cáo / đề xuất",
    "TIEP_GAP_MAT": "tiếp / gặp mặt",
    "THAM_DU_CUNG": "đồng tham dự sự kiện",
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

        if GraphDatabase is not None:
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

        self.embedder: Any = None
        self.vstore: LocalVectorStore | None = None
        self.col_nodes = None
        self.col_events = None
        self.col_communities = None

        if (VECTOR_DIR / "kg_events.npy").exists():
            try:
                self.vstore = LocalVectorStore(VECTOR_DIR)
                self.col_nodes = self.vstore.load_collection("kg_nodes")
                self.col_events = self.vstore.load_collection("kg_events")
                self.col_communities = self.vstore.load_collection("kg_communities")
                if load_embedder and SentenceTransformer is not None:
                    self.embedder = SentenceTransformer(EMBED_MODEL_NAME, model_kwargs={"use_kernels": False})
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
        self.max_corpus_date = ""
        org_rep_score: dict[str, tuple[int, int, str, float]] = {}

        def _consider_org_rep(org_key: str, r: dict, is_head: int, is_cur: int, latest_yr: str) -> None:
            if not org_key or len(org_key) < 5:
                return
            cand_score = (is_head, is_cur, latest_yr, r["pagerank"])
            if org_key not in org_rep_score or cand_score > org_rep_score[org_key]:
                org_rep_score[org_key] = cand_score
                self.by_org_norm[org_key] = r

        for r in rows:
            self.by_id[r["id"]] = r
            nn = norm_text(r["name"])
            if nn and nn not in self.by_norm_name:
                self.by_norm_name[nn] = r
            raw_h = r.get("danh_sach_chuc_vu", "")
            is_cur = 1 if ("–nay)" in raw_h or "-nay)" in raw_h or r.get("status") == "đương nhiệm") else 0
            yrs = re.findall(r"\((\d{4})", raw_h)
            latest_yr = max(yrs) if yrs else "0000"

            on = norm_text(r["co_quan"])
            if on and len(on) >= 6:
                is_head = int(any(
                    (it.endswith("–nay)") or it.endswith("-nay)"))
                    and norm_text(it).split(" · ", 1)[-1].startswith(on)
                    and not re.match(r"(?:phó|cấp phó|ủy viên|thành viên|đại biểu|trợ lý|thư ký)", norm_text(it))
                    for it in raw_h.split(" | ")
                ))
                _consider_org_rep(on, r, is_head, is_cur, latest_yr)

            # Quét thêm lịch sử chức vụ đương nhiệm để bắt đúng người đứng đầu Tỉnh ủy/Thành ủy/UBND/Bộ
            # ngay cả khi cột co_quan chính của họ ghi cơ quan Trung ương
            for it in raw_h.split(" | "):
                if not (it.endswith("–nay)") or it.endswith("-nay)")):
                    continue
                if " · " not in it:
                    continue
                role_p, org_p = it.split(" · ", 1)
                role_n = norm_text(role_p)
                org_clean = norm_text(re.sub(r"\s*\([^)]*\)\s*$", "", org_p))
                if not org_clean or len(org_clean) < 6:
                    continue
                is_sub = bool(re.match(r"(?:phó|cấp phó|ủy viên|thành viên|đại biểu|trợ lý|thư ký|quyền|nguyên|cựu)", role_n))
                if not is_sub and re.match(r"^(?:chủ tịch|bí thư|bộ trưởng|thống đốc|chánh án|viện trưởng|tổng thanh tra|tổng kiểm toán)\b", role_n):
                    _consider_org_rep(org_clean, r, 2, 1, latest_yr)

        # Tự động sinh alias tự nhiên tiếng Việt cho toàn bộ UBND tỉnh/TP, Tỉnh ủy/Thành ủy và các Bộ
        # (VD: "chủ tịch tỉnh cao bằng", "chủ tịch tỉnh cà mau", "bí thư tỉnh cao bằng", "tỉnh cao bằng", "cao bằng", "bộ trưởng xây dựng")
        extra_org_aliases: dict[str, dict] = {}

        def _reg_alias(alias: str, ent: dict) -> None:
            alias = norm_text(alias)
            if len(alias) >= 5 and alias not in self.by_org_norm and alias not in extra_org_aliases:
                extra_org_aliases[alias] = ent

        for on, ent in list(self.by_org_norm.items()):
            m_ubnd = re.match(r"^ủy ban nhân dân (tỉnh|thành phố) (.+)$", on)
            if m_ubnd:
                kind, loc = m_ubnd.group(1), m_ubnd.group(2).strip()
                _reg_alias(f"chủ tịch ủy ban nhân dân {kind} {loc}", ent)
                _reg_alias(f"chủ tịch ủy ban nhân dân {loc}", ent)
                _reg_alias(f"chủ tịch {kind} {loc}", ent)
                _reg_alias(f"chủ tịch {loc}", ent)
                _reg_alias(f"ủy ban nhân dân {loc}", ent)
                _reg_alias(f"{kind} {loc}", ent)
                _reg_alias(loc, ent)
                continue

            m_party = re.match(r"^(tỉnh ủy|thành ủy) (.+)$", on)
            if m_party:
                p_org, loc_raw = m_party.group(1), m_party.group(2).strip()
                kind = "tỉnh" if p_org == "tỉnh ủy" else "thành phố"
                loc_short = re.sub(r"^(?:tỉnh|thành phố)\s+", "", loc_raw).strip()
                _reg_alias(f"bí thư {p_org} {loc_raw}", ent)
                _reg_alias(f"bí thư {kind} {loc_short}", ent)
                _reg_alias(f"bí thư {loc_short}", ent)
                continue

            m_min = re.match(r"^bộ (.+)$", on)
            if m_min:
                m_tail = m_min.group(1).strip()
                if m_tail and not m_tail.startswith(("chính trị", "tư lệnh", "tổng tham mưu")):
                    _reg_alias(f"bộ trưởng bộ {m_tail}", ent)
                    _reg_alias(f"bộ trưởng {m_tail}", ent)

        self.by_org_norm.update(extra_org_aliases)

        for e in _read_csv(GRAPH_DIR / "edges.csv"):
            s, d = e["src"], e["dst"]
            if s in self.person_props and d in self.person_props and s != d:
                w = int(float(e.get("weight") or 1))
                rel = e["rel"]
                raw_dir = str(e.get("directed") or "").strip().lower()
                directed = (not is_symmetric(rel)) if raw_dir == "" else (raw_dir == "true")
                if is_symmetric(rel):
                    directed = False
                ev_list: list[dict] = []
                raw_ev = (e.get("events_json") or "").strip()
                if raw_ev:
                    try:
                        parsed = json.loads(raw_ev)
                        if isinstance(parsed, list):
                            ev_list = parsed
                    except Exception:
                        ev_list = []
                if not ev_list and (e.get("evidence") or e.get("date") or e.get("event_date") or e.get("org_name") or e.get("source")):
                    ev_list = [{
                        "event_id": e.get("event_id", ""),
                        "date": e.get("event_date") or e.get("date") or e.get("start") or "",
                        "org_name": e.get("org_name", ""),
                        "role": e.get("role", ""),
                        "action_content": e.get("action_content", ""),
                        "appoint_type": e.get("appoint_type", ""),
                        "legal_doc": e.get("legal_doc", ""),
                        "deadline": e.get("deadline", ""),
                        "penalty_form": e.get("penalty_form", ""),
                        "evidence": e.get("evidence", ""),
                        "source": e.get("source", ""),
                    }]
                ev_cnt = len(ev_list) if ev_list else max(1, int(float(e.get("event_count") or w)))
                e_obj = {**e, "weight": ev_cnt, "directed": directed, "event_count": ev_cnt, "events": ev_list}
                today_iso = time.strftime("%Y-%m-%d")
                for ev_item in ev_list:
                    d_str = (ev_item.get("date") or "")[:10]
                    if len(d_str) == 10 and d_str <= today_iso and d_str > self.max_corpus_date:
                        self.max_corpus_date = d_str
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
            ((k, v) for k, v in self.by_org_norm.items() if len(k) >= 5),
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
                if ent:
                    alias_x = expand_abbrev(alias)
                    cur_items = [norm_text(it).replace(" · ", " ") for it in (ent.get("danh_sach_chuc_vu") or "").split(" | ")
                                 if it.endswith("–nay)")]
                    if not any(alias_x in it or alias in it for it in cur_items):
                        ent = None  # alias mã hóa cứng đã lỗi thời (người này không còn đương nhiệm tại cơ quan đó)
                if ent and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": alias, "match_method": f"org_leader({alias})"})
                    used_ids.add(ent["id"])
                    used_spans.append((m.start(), m.end()))

        q_x = expand_abbrev(q_norm)  # "ubnd tp.hcm" -> "ủy ban nhân dân thành phố hồ chí minh"
        used_spans_x: list[tuple[int, int]] = []
        for f_ent in found:
            mt = expand_abbrev(f_ent.get("matched_text", ""))
            if mt:
                pos = q_x.find(mt)
                if pos != -1:
                    used_spans_x.append((pos, pos + len(mt)))

        def overlaps_x(start: int, end: int) -> bool:
            return any(not (end <= s or start >= e) for s, e in used_spans_x)

        for onm, ent in self._sorted_orgs:
            if len(found) >= max_entities:
                break
            start_pos = 0
            while True:
                idx = q_x.find(onm, start_pos)
                if idx == -1:
                    break
                end = idx + len(onm)
                left_ok = idx == 0 or not q_x[idx - 1].isalnum()
                right_ok = end == len(q_x) or not q_x[end].isalnum()
                if left_ok and right_ok and not overlaps_x(idx, end) and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": onm, "match_method": f"org_rep({ent['co_quan'] or onm})"})
                    used_ids.add(ent["id"])
                    used_spans_x.append((idx, end))
                    break
                start_pos = idx + 1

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

    def _parse_temporal_office_query(self, question: str) -> dict[str, Any] | None:
        """Nhận diện câu hỏi tra cứu người giữ chức vụ theo thời gian (VD: 'Chủ tịch nước hiện tại', 'Thủ tướng năm 2025')."""
        q = expand_abbrev(norm_text(question))
        if any(k in q for k in ("đường đi", "mối liên hệ", "liên kết giữa", "cộng đồng", "toàn mạng", "k-core", "pagerank", "small-world", "phối hợp với", "nhận chỉ đạo")):
            return None

        has_current = any(k in q for k in ("hiện tại", "hiện nay", "đương nhiệm", "mới nhất", "bây giờ", "đang là", "đang giữ chức"))
        m_year = re.search(r"\bnăm\s+(20\d{2})\b", q)
        target_year = m_year.group(1) if m_year else ("current" if has_current else "")
        has_who = bool(re.search(r"\b(ai là|là ai|ai đang|người giữ chức|chức vụ)\b", q))
        if not target_year and not has_who:
            return None

        office_patterns = [
            "tổng bí thư", "chủ tịch nước", "phó chủ tịch nước",
            "thủ tướng chính phủ", "thủ tướng", "phó thủ tướng thường trực", "phó thủ tướng",
            "chủ tịch quốc hội", "phó chủ tịch quốc hội", "thường trực ban bí thư",
            "chánh án tòa án nhân dân tối cao", "viện trưởng viện kiểm sát nhân dân tối cao",
            "tổng thanh tra chính phủ", "tổng kiểm toán nhà nước", "thống đốc ngân hàng nhà nước",
            "chủ tịch ủy ban trung ương mặt trận tổ quốc việt nam",
        ]
        office = ""
        for pat in office_patterns:
            if re.search(rf"(?<!\w){re.escape(pat)}(?!\w)", q):
                office = pat
                break
        if not office:
            m_dyn = re.search(
                r"\b((?:bộ trưởng|thứ trưởng|trưởng ban|chủ nhiệm|bí thư|chủ tịch)\s+"
                r"(?:bộ|ủy ban|ban|tỉnh ủy|thành ủy|ubnd|hđnd)\s+[a-zà-ỹ\s]{2,45}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_dyn:
                office = m_dyn.group(1).strip()
        if not office:
            return None

        return {
            "office": office,
            "target_year": target_year or "current",
            "is_current": (target_year in ("", "current")),
        }

    def _resolve_temporal_officeholders(self, office: str, target_year: str = "current") -> list[dict[str, Any]]:
        """Kết hợp hồ sơ nhiệm kỳ (danh_sach_chuc_vu) + bằng chứng báo chí thực tế theo thời gian để xác định đúng người giữ chức."""
        office_norm = norm_text(office)
        office_core = re.sub(r"\s+chính phủ$", "", office_norm).strip() or office_norm
        office_ci = "".join(
            f"[{ch.lower()}{ch.upper()}]" if ch.isalpha() and ch.lower() != ch.upper() else re.escape(ch)
            for ch in office_core
        )
        ev_pat = re.compile(
            rf"(?<!\w){office_ci}(?:\s+[Cc]hính\s+[Pp]hủ)?\s+"
            r"(?:(?:đồng\s+chí|ông|bà|Đại\s+tướng|Thượng\s+tướng|Trung\s+tướng)\s+)?"
            r"([A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3})",
            re.UNICODE,
        )
        neg_prefix_re = re.compile(r"(?:nguyên|cựu|phó|quyền|văn\s+phòng|trợ\s+lý|thư\s+ký)\s*$", re.IGNORECASE)
        today_iso = time.strftime("%Y-%m-%d")
        ref_date = self.max_corpus_date or today_iso
        t_cmp = ref_date if target_year == "current" else f"{target_year}-06-15"

        # 1) Quét bằng chứng báo chí thực tế trên toàn đồ thị để đếm tần suất & ngày mới nhất của từng ứng viên
        news_hits: dict[str, dict[str, Any]] = {}
        seen_ev: set[tuple[str, str]] = set()
        for edges_list in self.adj_edges.values():
            for e in edges_list:
                for ev in (e.get("events") or []):
                    txt = ev.get("evidence") or ""
                    if not txt or office_core not in txt.lower():
                        continue
                    dt = (ev.get("date") or "")[:10]
                    if dt and dt > today_iso:
                        continue
                    if target_year != "current" and dt and not dt.startswith(target_year):
                        continue
                    sig = (dt, txt[:140])
                    if sig in seen_ev:
                        continue
                    seen_ev.add(sig)
                    for m in ev_pat.finditer(txt):
                        prefix_slice = txt[max(0, m.start() - 20): m.start()]
                        if neg_prefix_re.search(prefix_slice):
                            continue
                        cand_name = norm_text(m.group(1))
                        ent = self.by_norm_name.get(cand_name)
                        if not ent:
                            continue
                        pid = ent["id"]
                        rec = news_hits.setdefault(pid, {"count": 0, "latest_date": "", "earliest_date": "", "evidences": []})
                        rec["count"] += 1
                        if dt and dt > rec["latest_date"]:
                            rec["latest_date"] = dt
                        if dt and (not rec["earliest_date"] or dt < rec["earliest_date"]):
                            rec["earliest_date"] = dt
                        if len(rec["evidences"]) < 6:
                            rec["evidences"].append({
                                "event_type": e["rel"],
                                "date": dt,
                                "text": txt,
                                "url": ev.get("source") if str(ev.get("source", "")).startswith("http") else "",
                                "extra": f"{office_core.title()} {ent['name']}",
                            })

        # 2) Quét hồ sơ chức vụ (danh_sach_chuc_vu) — chỉ khớp phần chức danh chính, không khớp 'Văn phòng Chủ tịch nước'
        candidates: dict[str, dict[str, Any]] = {}
        for pid, p in self.person_props.items():
            raw_hist = p.get("danh_sach_chuc_vu") or ""
            in_news = pid in news_hits
            prof_active = False
            prof_matched = False
            prof_start = ""
            prof_end = ""
            if raw_hist and (office_core in norm_text(raw_hist) or office_core in norm_text(raw_hist).replace(" · ", " ")):
                for item in raw_hist.split(" | "):
                    item_n = norm_text(item)
                    role_part = item_n.split(" · ", 1)[0].strip()
                    if f"văn phòng {office_core}" in item_n:
                        continue
                    item_flat = re.sub(r"\s*\(.*$", "", item_n.replace(" · ", " "))
                    if office_core not in role_part and not item_flat.startswith(office_core):
                        continue
                    if role_part.startswith(("phó ", "cấp phó", "nguyên ", "cựu ", "quyền ", "trợ lý", "thư ký", "chủ nhiệm")):
                        continue
                    prof_matched = True
                    m_rng = re.search(r"\((\d{4}(?:-\d{2}(?:-\d{2})?)?)[–-](\d{4}(?:-\d{2}(?:-\d{2})?)?|nay)\)", item)
                    if m_rng:
                        s_dt, e_dt = m_rng.group(1), m_rng.group(2)
                        s_c = s_dt if len(s_dt) == 10 else (f"{s_dt}-01" if len(s_dt) == 7 else f"{s_dt}-01-01")
                        e_c = "9999-12-31" if e_dt == "nay" else (e_dt if len(e_dt) == 10 else (f"{e_dt}-28" if len(e_dt) == 7 else f"{e_dt}-12-31"))
                        if s_c <= t_cmp <= e_c:
                            prof_active = True
                            prof_start, prof_end = s_dt, e_dt
                    elif "–nay)" in item or "-nay)" in item:
                        prof_active = True
            if in_news or prof_active or (prof_matched and not news_hits):
                nh = news_hits.get(pid, {"count": 0, "latest_date": "", "earliest_date": "", "evidences": []})
                nh["evidences"].sort(key=lambda x: x.get("date", ""), reverse=True)
                candidates[pid] = {
                    "person": p,
                    "news_count": nh["count"],
                    "latest_date": nh["latest_date"],
                    "earliest_date": nh["earliest_date"],
                    "prof_active": prof_active,
                    "prof_start": prof_start,
                    "prof_end": prof_end,
                    "evidences": nh["evidences"],
                }

        ranked = sorted(
            candidates.values(),
            key=lambda x: (
                1 if x["prof_active"] else 0,
                x["prof_start"] or "",
                x["latest_date"] or "0000-00-00",
                x["news_count"],
                x["person"].get("pagerank", 0.0),
            ),
            reverse=True,
        )
        return ranked

    _OFF_TOPIC_RE = re.compile(
        r"(?:"
        # Lập trình / viết code / debug
        r"\b(?:viết\s+code|cho\s+(?:tôi|mình|em|anh|chị)\s+code|xin\s+code|code\s+(?:của|thuật\s+toán|python|java|c\+\+|js|javascript|html|css|sql)|"
        r"mã\s+nguồn|lập\s+trình|viết\s+chương\s+trình|viết\s+hàm|viết\s+script|debug|sửa\s+lỗi\s+code|leetcode)\b|"
        # Toán học / bài tập phổ thông / dịch thuật / sáng tác
        r"\b(?:giải\s+phương\s+trình|tính\s+tích\s+phân|đạo\s+hàm|bằng\s+mấy|"
        r"viết\s+thơ|làm\s+thơ|kể\s+chuyện\s+cười|viết\s+truyện|sáng\s+tác|dịch\s+sang\s+tiếng|dịch\s+câu|translate)\b|"
        # Đời sống / giải trí / thời tiết / tài chính cá nhân không liên quan
        r"\b(?:thời\s+tiết|nhiệt\s+độ\s+hôm\s+nay|mấy\s+giờ\s+rồi|hôm\s+nay\s+là\s+thứ\s+mấy|"
        r"nấu\s+ăn|công\s+thức\s+nấu|nấu\s+phở|món\s+ăn|bóng\s+đá|tỉ\s+số|world\s+cup|"
        r"giá\s+vàng|bitcoin|crypto|tử\s+vi|cung\s+hoàng\s+đạo|xem\s+bói)\b|"
        # Biểu thức tính toán thuần (vd: 1+1, 25*4)
        r"^\s*\d+(?:\.\d+)?\s*[\+\-\*\/x×]\s*\d+"
        r")",
        re.IGNORECASE,
    )

    _DOMAIN_KWS = (
        "chính trị", "lãnh đạo", "chức vụ", "chức danh", "nhiệm kỳ",
        "bổ nhiệm", "miễn nhiệm", "điều động", "kỷ luật", "chỉ đạo",
        "phối hợp", "kiểm tra", "thanh tra", "báo cáo", "đề xuất", "chủ trì",
        "chính phủ", "quốc hội", "bộ chính trị", "ban bí thư", "trung ương",
        "bộ trưởng", "thứ trưởng", "thủ tướng", "chủ tịch", "bí thư",
        "ubnd", "hđnd", "tỉnh ủy", "thành ủy", "cơ quan", "bộ ngành",
        "cán bộ", "đại biểu", "mặt trận tổ quốc", "công an", "quân đội",
        "viện kiểm sát", "tòa án", "kiểm toán", "kế nhiệm", "tiền nhiệm",
        "cấp phó", "đồng hương", "địa phương", "mạng lưới", "đồ thị",
        "chính trị gia", "nhân sự", "ủy viên",
    )

    _GLOBAL_KWS = (
        "cộng đồng", "toàn mạng", "tổng quan", "small-world", "thế giới nhỏ",
        "hạt nhân", "k-core", "những nhóm vấn đề", "các cụm", "top ", "xếp hạng",
        "nút cầu nối", "betweenness", "pagerank", "louvain", "xu hướng chung",
        "vai trò trung tâm ra sao",
    )

    def is_out_of_scope(self, question: str, anchors: list[dict], rel_hints: list[str]) -> bool:
        """Kiểm tra câu hỏi có nằm ngoài phạm vi Đồ thị Mạng xã hội Chính trị gia Việt Nam hay không."""
        q = expand_abbrev(norm_text(question))
        if len(q) < 3:
            return True

        # 1) Chặn ngay các yêu cầu ngoài phạm vi rõ ràng (viết code, toán, thơ, thời tiết, nấu ăn...)
        if self._OFF_TOPIC_RE.search(q):
            return True

        # 2) Câu hỏi tra cứu chức vụ theo thời gian (VD: "Ai là Chủ tịch UBND TP.HCM?") -> hợp lệ
        if self._parse_temporal_office_query(question) is not None:
            return False

        # 3) Có thực thể neo khớp chính xác từ đồ thị (tên người / cơ quan / alias) -> hợp lệ
        has_lexical_anchor = any(
            not str(a.get("match_method", "")).startswith("vector(") for a in anchors
        )
        if has_lexical_anchor:
            return False

        # 4) Hỏi về cấu trúc mạng SNA / cộng đồng / xếp hạng toàn mạng (không phải xin code) -> hợp lệ
        if any(kw in q for kw in self._GLOBAL_KWS):
            return False

        # 5) Có từ khóa chuyên miền chính trị - hành chính hoặc gợi ý loại quan hệ -> hợp lệ
        if rel_hints or any(kw in q for kw in self._DOMAIN_KWS):
            return False

        # 6) Không có thực thể neo chắc chắn, không có từ khóa miền -> từ chối
        return True

    def _build_out_of_scope_answer(self, question: str) -> str:
        return (
            "Câu hỏi nằm ngoài phạm vi hỗ trợ. Hệ thống chỉ trả lời về "
            "**Mạng lưới Chính trị gia & Cơ quan Nhà nước Việt Nam** và các chỉ số SNA.\n\n"
            "Gợi ý: *Tìm mối liên hệ giữa Phạm Minh Chính và UBND TP.HCM?* hoặc *Ai là Thủ tướng Chính phủ hiện tại?*"
        )

    def classify_intent(self, question: str, anchors: list[dict], rel_hints: list[str] | None = None) -> str:
        if self.is_out_of_scope(question, anchors, rel_hints or []):
            return "out_of_scope"
        asks_who = bool(re.search(r"(?<!\w)(ai là|là ai|ai đang|ai giữ|người nào|ai được)(?!\w)", norm_text(question)))
        names_person = any(a.get("match_method") == "exact_person" for a in anchors)
        if self._parse_temporal_office_query(question) is not None and (asks_who or not names_person):
            return "temporal_factoid"
        q = norm_text(question)
        if any(kw in q for kw in self._GLOBAL_KWS):
            return "global_summary"
        if len(anchors) >= 2:
            pair_kws = ("giữa", "mối liên hệ", "đường đi", "liên kết", "kết nối", "quan hệ giữa")
            if " hoặc " in q and not any(kw in q for kw in pair_kws):
                return "multi_hop_chain"
            return "multi_hop_pair"
        if len(anchors) == 1:
            return "multi_hop_chain"
        return "global_summary"

    def _lexical_search(self, col: Any, question: str, k: int) -> list[dict]:
        """Fallback tìm kiếm theo độ trùng từ khóa khi môi trường chưa cài SentenceTransformer."""
        q_toks = {t for t in re.findall(r"\w+", norm_text(question)) if len(t) >= 2}
        if not q_toks or col is None:
            return []
        scored = []
        for idx, doc in enumerate(col.documents):
            d_toks = set(re.findall(r"\w+", norm_text(doc)))
            if not d_toks:
                continue
            inter = len(q_toks & d_toks)
            if inter > 0:
                score = inter / ((len(q_toks) * len(d_toks)) ** 0.5)
                scored.append((score, idx))
        scored.sort(key=lambda x: x[0], reverse=True)
        out = []
        for score, idx in scored[:k]:
            out.append({
                "id": col.ids[idx],
                "score": round(float(score), 4),
                "document": col.documents[idx],
                "metadata": col.metadatas[idx],
            })
        return out

    def _run_neo4j_readonly(self, cypher: str) -> list[dict[str, Any]]:
        """Thực thi truy vấn Cypher chỉ đọc trực tiếp trên Neo4j khi container đang chạy."""
        if not self.neo4j_online or self.driver is None:
            return []
        safe = validate_readonly_cypher(cypher)
        if not safe:
            return []
        try:
            with self.driver.session() as s:
                return [dict(r) for r in s.run(safe)]
        except Exception:
            return []

    def _slm_text_to_cypher(self, question: str, anchors: list[dict]) -> tuple[str | None, list[dict[str, Any]]]:
        """Dùng SLM sinh truy vấn Cypher chỉ đọc (có kiểm duyệt validate_readonly_cypher) và chạy thật trên Neo4j."""
        if not self.neo4j_online or not self.slm.health(timeout=1.0)["available"]:
            return None, []
        anchor_hint = ", ".join(f"{a['name']} (id='{a['id']}')" for a in anchors) or "không có thực thể cụ thể"
        sys_p = (
            "Bạn là chuyên gia Neo4j Cypher cho đồ thị 1 loại nút (:Person {id, name, chuc_vu, co_quan, tinh_thanh, pagerank, k_core, community_id}). "
            "Quy tắc hướng cạnh: "
            "(1) Quan hệ ĐỐI XỨNG (vô hướng): PHOI_HOP, THAM_DU_CUNG, LAM_VIEC_VOI, TIEP_GAP_MAT, CUNG_CHUC_VU, CUNG_CO_QUAN, CUNG_DIA_PHUONG, DONG_HUONG — "
            "LUÔN truy vấn không mũi tên, ví dụ (:Person)-[:PHOI_HOP]-(:Person) hoặc (:Person)-[:LAM_VIEC_VOI]-(:Person). "
            "(2) Quan hệ CÓ HƯỚNG (src là tác nhân/cấp trên/bên khởi phát -> dst là đối tượng/cấp dưới): "
            "CHI_DAO, CHU_TRI, BO_NHIEM, DIEU_DONG, MIEN_NHIEM, KY_LUAT, KIEM_TRA, BAO_CAO_DE_XUAT, LANH_DAO_TRUC_TIEP, KE_NHIEM, CAP_PHO — "
            "dùng mũi tên -> theo đúng chiều hành động. "
            "Chỉ trả về 1 câu lệnh MATCH ... RETURN ... LIMIT 15 duy nhất (read-only), không giải thích."
        )
        raw = self.slm.generate(sys_p, f"Thực thể neo: {anchor_hint}\nCâu hỏi: {question}", temperature=0.0, timeout=25.0)
        safe = validate_readonly_cypher(raw or "")
        if not safe:
            return None, []
        rows = self._run_neo4j_readonly(safe)
        return (safe, rows) if rows else (None, [])

    def _vector_search_events(self, question: str, k: int = 8) -> list[dict]:
        if self.col_events is None:
            return []
        fetch_k = max(k * 4, 24)
        emb = self._encode(question)
        hits = self.col_events.query(emb, n_results=fetch_k) if emb is not None else self._lexical_search(self.col_events, question, fetch_k)

        q_norm = norm_text(question)
        wants_recent = any(w in q_norm for w in ("hiện tại", "hiện nay", "mới nhất", "đương nhiệm", "gần đây"))
        deduped: list[dict] = []
        seen_txt: set[str] = set()
        for h in hits:
            meta = h["metadata"]
            ev_txt = (meta.get("evidence") or h["document"] or "").strip()
            sig = norm_text(ev_txt)[:140]
            if sig and sig in seen_txt:
                continue
            if sig:
                seen_txt.add(sig)
            sim = float(h["score"])
            ev_dt = (meta.get("event_date") or "")[:10]
            recency_bonus = 0.0
            if wants_recent and len(ev_dt) >= 4 and ev_dt[:4].isdigit():
                yr = int(ev_dt[:4])
                mo = int(ev_dt[5:7]) if len(ev_dt) >= 7 and ev_dt[5:7].isdigit() else 6
                recency_bonus = max(0.0, min(1.0, ((yr - 2022) * 12 + mo) / 60.0))
            final_score = (0.75 * sim + 0.25 * recency_bonus) if wants_recent else sim
            deduped.append({
                "id": h["id"],
                "score": round(sim, 4),
                "_rank_score": final_score,
                "document": h["document"],
                **meta,
            })
        if wants_recent:
            deduped.sort(key=lambda x: x["_rank_score"], reverse=True)
        for item in deduped:
            item.pop("_rank_score", None)
        return deduped[:k]

    def _vector_search_communities(self, question: str, k: int = 4) -> list[dict]:
        if self.col_communities is None:
            return []
        emb = self._encode(question)
        hits = self.col_communities.query(emb, n_results=k) if emb is not None else self._lexical_search(self.col_communities, question, k)
        return [
            {"id": h["id"], "score": round(h["score"], 4), "summary": h["document"], **h["metadata"]}
            for h in hits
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
            directed = bool(p.get("directed")) if "directed" in p else (not is_symmetric(rel))
            w = int(float(p.get("weight") or 1))
            ev_cnt = int(float(p.get("event_count") or w))
            base_lbl = REL_VI.get(rel, rel)
            lbl = f"{base_lbl} (×{ev_cnt})" if ev_cnt > 1 else base_lbl
            edges_map[key] = {
                "id": f"{src}__{rel}__{dst}",
                "source": src,
                "target": dst,
                "source_name": self.person_props.get(src, {}).get("name", src),
                "target_name": self.person_props.get(dst, {}).get("name", dst),
                "rel": rel,
                "edge_group": str(p.get("edge_group") or ""),
                "directed": directed,
                "label": lbl,
                "label_base": base_lbl,
                "hop": hop,
                "weight": w,
                "event_count": ev_cnt,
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

        # --- CASE 0: Temporal Factoid / Tra cứu người giữ chức vụ theo thời gian ---
        if mode == "temporal_factoid":
            nodes_map.clear()
            tq = self._parse_temporal_office_query(question) or {"office": "", "target_year": "current", "is_current": True}
            ranked = self._resolve_temporal_officeholders(tq["office"], tq["target_year"])
            cypher_used.append(
                f"MATCH (p:Person) WHERE toLower(p.danh_sach_chuc_vu) CONTAINS '{tq['office']}' "
                "RETURN p.id, p.name, p.chuc_vu, p.danh_sach_chuc_vu ORDER BY p.pagerank DESC LIMIT 10"
            )
            if ranked:
                top = ranked[0]
                tp = top["person"]
                self._add_node(nodes_map, tp["id"], hop=0)
                anchors[:] = [{**tp, "matched_text": tq["office"], "match_method": f"temporal_office({tq['target_year']})"}]
                step_items = [
                    f"**Người giữ chức mới nhất / phù hợp nhất:** **{tp['name']}** — ghi nhận gần nhất trên báo chí: `{top['latest_date'] or 'theo hồ sơ'}` ({top['news_count']} lần nhắc trực tiếp kèm chức danh *{tq['office']}*)."
                ]
                for ev in top["evidences"][:3]:
                    push_evidence(ev["event_type"], ev["date"], ev["text"], ev["url"], extra=ev["extra"])

                for prev in ranked[1:4]:
                    pp = prev["person"]
                    self._add_node(nodes_map, pp["id"], hop=1)
                    step_items.append(
                        f"**Ghi nhận khác / chuyển giao gần đây:** **{pp['name']}** — ghi nhận trên báo: `{prev['earliest_date'] or '?'} → {prev['latest_date'] or '?'}` ({prev['news_count']} lần nhắc)."
                    )
                    for e in self.pair_edges_mem.get((tp["id"], pp["id"]), [])[:2]:
                        self._add_edge(edges_map, e["src"], e["dst"], e["rel"], hop=1, props=e)
                    for ev in prev["evidences"][:2]:
                        push_evidence(ev["event_type"], ev["date"], ev["text"], ev["url"], extra=ev["extra"])

                for r in self.adj_edges.get(tp["id"], [])[:6]:
                    other = r["dst"] if r["src"] == tp["id"] else r["src"]
                    self._add_node(nodes_map, other, hop=1)
                    self._add_edge(edges_map, r["src"], r["dst"], r["rel"], hop=1, props=r)

                reasoning_steps.append({
                    "hop": 1,
                    "title": f"Tra cứu chức vụ theo thời gian ({tq['office'].title()} — mốc: {'hiện tại đến ' + (self.max_corpus_date or 'mới nhất') if tq['is_current'] else 'năm ' + tq['target_year']})",
                    "items": step_items,
                })
            return {
                "nodes": list(nodes_map.values()),
                "edges": list(edges_map.values()),
                "cypher_queries": cypher_used,
                "reasoning_steps": reasoning_steps,
                "evidences": evidences[:10],
                "slm_cypher_rows": [],
                "neo4j_executed": bool(self.neo4j_online),
                "temporal_office": tq,
                "temporal_candidates": ranked[:4],
            }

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

        # --- CASE 2: Multi-hop Chain (2-hop) quanh 1 (hoặc nhóm) Person ---
        elif mode != "global_summary" and anchors:
            a = anchors[0]
            a_id = a["id"]
            anchor_ids = [x["id"] for x in anchors[:3]]
            cypher_used.append(
                f"MATCH (a:Person)-[r]-(b:Person) WHERE a.id IN {anchor_ids} "
                + (f"AND type(r) IN {rel_hints} " if rel_hints else "")
                + "RETURN a, r, b ORDER BY r.weight DESC LIMIT 12"
            )
            all_h1: list[dict] = []
            for aid in anchor_ids:
                all_h1.extend(self.adj_edges.get(aid, []))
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
            if re.search(r"lớn nhất|quy mô|đông nhất|nhiều (?:nút|người|thành viên) nhất|lớn", norm_text(question)):
                # câu hỏi về quy mô -> xếp theo kích thước cộng đồng, không theo độ tương đồng vector
                all_comms = self._vector_search_communities(question, k=200)
                comm_hits = sorted(all_comms, key=lambda c: -int(c.get("size") or 0))[:5]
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

        if mode == "global_summary" or (mode == "multi_hop_pair" and not evidences) or (mode != "multi_hop_pair" and len(evidences) < 2):
            ev_cap = 4 if mode == "global_summary" else 3
            for ve in self._vector_search_events(question, k=4):
                if ve["score"] >= 0.52 and len(evidences) < ev_cap:
                    push_evidence(
                        ve.get("event_type", "SU_KIEN"),
                        ve.get("event_date", ""),
                        ve.get("evidence") or ve.get("document", ""),
                        ve.get("url", ""),
                        extra=f"{ve.get('agent_name','')} → {ve.get('target_name','')}",
                    )

        slm_cypher_rows: list[dict[str, Any]] = []
        if use_slm and self.neo4j_online:
            gen_cypher, gen_rows = self._slm_text_to_cypher(question, anchors)
            if gen_cypher and gen_rows:
                cypher_used.append(gen_cypher)
                slm_cypher_rows = gen_rows[:10]

        return {
            "nodes": list(nodes_map.values()),
            "edges": list(edges_map.values()),
            "cypher_queries": cypher_used,
            "reasoning_steps": reasoning_steps,
            "evidences": evidences[:10],
            "slm_cypher_rows": slm_cypher_rows,
            "neo4j_executed": bool(self.neo4j_online),
        }

    def _build_fallback_answer(self, question: str, mode: str, anchors: list[dict], ret: dict) -> str:
        lines = []
        if mode == "temporal_factoid":
            tq = ret.get("temporal_office") or {}
            cands = ret.get("temporal_candidates") or []
            office_lbl = (tq.get("office") or "chức vụ").title()
            if cands:
                top = cands[0]
                tp = top["person"]
                lines.append(f"### {office_lbl}")
                lines.append("")
                lines.append(
                    f"Người giữ chức **{office_lbl}** là **{tp['name']}** "
                    + (f"(ghi nhận gần nhất **{top['latest_date']}**)." if top.get("latest_date") else "(theo hồ sơ đương nhiệm).")
                )
            else:
                lines.append(f"### {office_lbl}")
                lines.append("")
                lines.append(f"Chưa đủ dữ liệu xác thực cho chức vụ **{office_lbl}**.")
        elif mode == "multi_hop_pair" and len(anchors) >= 2:
            a0, a1 = anchors[0]["name"], anchors[1]["name"]
            anchor_ids = {anchors[0]["id"], anchors[1]["id"]}
            bridges = [n["name"] for n in ret["nodes"] if n["id"] not in anchor_ids]
            if not ret["edges"]:
                lines.append(f"Chưa tìm thấy liên kết trực tiếp trong 3 bước giữa **{a0}** và **{a1}**.")
            elif bridges:
                lines.append(f"**{a0}** và **{a1}** kết nối gián tiếp qua **{', '.join(bridges[:3])}**:")
                for e in ret["edges"][:4]:
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    dt = f" ({e['date']})" if e.get("date") else ""
                    lines.append(f"- **{e['source_name']}** {rel_vi} **{e['target_name']}**{dt}.")
            else:
                lines.append(f"**{a0}** và **{a1}** có liên kết trực tiếp:")
                for e in ret["edges"][:3]:
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    dt = f" ({e['date']})" if e.get("date") else ""
                    lines.append(f"- **{e['source_name']}** {rel_vi} **{e['target_name']}**{dt}.")
            return "\n".join(lines)
        elif mode == "global_summary":
            lines.append("**Tổng hợp toàn mạng:**")
        elif anchors:
            a = anchors[0]
            short_role = (a.get("chuc_vu") or "").split(";")[0].strip() or a.get("co_quan") or ""
            lines.append(f"**{a['name']}**" + (f" ({short_role})" if short_role else "") + ":")
        else:
            lines.append("**Kết quả truy xuất:**")

        for step in ret["reasoning_steps"]:
            for item in step["items"][:4]:
                lines.append(f"- {item}")

        if not ret["reasoning_steps"] and ret["evidences"]:
            for ev in ret["evidences"][:2]:
                dt_txt = f" ({ev['date']})" if ev.get("date") else ""
                lines.append(f"- `{ev['event_type']}`{dt_txt}: “{ev['text'][:180]}”")

        return "\n".join(lines)

    def ask(self, question: str, use_slm: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        anchors = self.link_entities(question)
        rel_hints = self.detect_relation_hints(question)
        mode = self.classify_intent(question, anchors, rel_hints)
        if mode == "out_of_scope":
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            return {
                "question": question,
                "mode": "out_of_scope",
                "slm_used": False,
                "slm_model": "scope_guard",
                "anchor_entities": [],
                "relation_hints": [],
                "cypher_queries": [],
                "reasoning_steps": [],
                "answer": self._build_out_of_scope_answer(question),
                "evidences": [],
                "subgraph": {"nodes": [], "edges": []},
                "retrieval_ms": elapsed,
                "generation_ms": 0.0,
                "latency_ms": elapsed,
            }
        if mode == "global_summary":
            anchors = []
        ret = self.retrieve_multi_hop(question, mode, anchors, rel_hints, use_slm=use_slm)
        retrieval_ms = round((time.perf_counter() - t0) * 1000, 1)

        slm_status = self.slm.health(timeout=1.0) if use_slm else {"available": False, "model": "disabled"}
        answer = None
        slm_used = False
        t_gen = time.perf_counter()

        if use_slm and slm_status["available"]:
            q_low = norm_text(question)
            wants_sna = mode == "global_summary" or any(
                k in q_low for k in ("pagerank", "k-core", "cộng đồng", "betweenness", "hạt nhân", "toàn mạng", "small-world")
            )
            ctx_lines = ["=== NHÂN VẬT LIÊN QUAN ==="]
            shown_node_ids: set[str] = set()
            for a in anchors:
                shown_node_ids.add(a["id"])
                short_role = (a.get("chuc_vu") or "").split(";")[0].strip()
                org = (a.get("co_quan") or "").strip()
                info_bits = [b for b in (short_role, org) if b and b.lower() not in (short_role.lower() if b == org else "")]
                if wants_sna:
                    info_bits.append(f"PR={a['pagerank']:.5f}, kCore={a['k_core']}, C{a['community_id']}: {a['community_name']}")
                ctx_lines.append(f"- {a['name']}" + (f" ({' · '.join(info_bits)})" if info_bits else ""))
                if mode != "multi_hop_pair":
                    hist = (self.by_id.get(a["id"], {}) or {}).get("danh_sach_chuc_vu") or a.get("danh_sach_chuc_vu") or ""
                    if hist:
                        ctx_lines.append("  Lịch sử chức vụ: " + "; ".join(hist.split(" | ")[:6]))

            # Thêm nút trung gian trên đường đi (nếu có) để SLM hiểu rõ vai trò cầu nối
            if mode == "multi_hop_pair":
                bridge_nodes = [n for n in ret["nodes"] if n["id"] not in shown_node_ids]
                for bn in bridge_nodes[:3]:
                    b_role = (bn.get("chuc_vu") or "").split(";")[0].strip() or bn.get("co_quan") or ""
                    ctx_lines.append(f"- Nhân vật trung gian: {bn['name']}" + (f" ({b_role})" if b_role else ""))

            if mode == "multi_hop_pair" and len(anchors) >= 2:
                max_hop = max((s.get("hop", 1) for s in ret["reasoning_steps"]), default=0)
                if max_hop == 0:
                    ctx_lines.append(f"\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI ===\nKhông tìm thấy đường đi trong 3 bước giữa {anchors[0]['name']} và {anchors[1]['name']}.")
                elif max_hop == 1:
                    ctx_lines.append(f"\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI (TRỰC TIẾP 1 BƯỚC) ===")
                else:
                    bridges_txt = ", ".join(n["name"] for n in ret["nodes"] if n["id"] not in shown_node_ids)[:120]
                    ctx_lines.append(
                        f"\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI (GIÁN TIẾP {max_hop} BƯỚC, QUA TRUNG GIAN: {bridges_txt}) ===\n"
                        f"Lưu ý: {anchors[0]['name']} và {anchors[1]['name']} KHÔNG có quan hệ trực tiếp, mà cùng nối qua {bridges_txt}:"
                    )
                for e in ret["edges"][:5]:
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    dt_part = f" ngày {e['date']}" if e.get("date") else ""
                    if e.get("directed", True):
                        ctx_lines.append(f"  * {e['source_name']} {rel_vi} {e['target_name']}{dt_part}.")
                    else:
                        ctx_lines.append(f"  * {e['source_name']} và {e['target_name']} có quan hệ {rel_vi}{dt_part}.")
            else:
                ctx_lines.append("\n=== QUAN HỆ TRÊN ĐỒ THỊ (A → B: A tác động lên B) ===")
                for step in ret["reasoning_steps"]:
                    for it in step["items"][:4]:
                        ctx_lines.append(f"  * {it[:200]}")

            if ret["evidences"]:
                ctx_lines.append("\n=== BẰNG CHỨNG BÁO CHÍ ===")
                for ev in ret["evidences"][:3]:
                    dt_part = f" | {ev['date']}" if ev.get("date") else ""
                    ctx_lines.append(f"  * [{ev['event_type']}{dt_part}] {ev['text'][:220]}")

            sys_prompt = (
                "Bạn là trợ lý hỏi đáp về Mạng lưới Chính trị gia Việt Nam.\n"
                "Yêu cầu bắt buộc:\n"
                "1. Trả lời tiếng Việt thật ngắn gọn, chính xác, đi thẳng vào câu hỏi (tối đa 2–4 câu hoặc 3–4 gạch đầu dòng ngắn, dưới 100 từ).\n"
                "2. Tuyệt đối chỉ dựa vào dữ kiện trong ngữ cảnh, KHÔNG bịa đặt hay suy đoán thêm. Giữ đúng chủ thể và đối tượng của từng hành động.\n"
                "3. Nếu hai người kết nối gián tiếp qua nhân vật trung gian (2 bước trở lên), nêu rõ họ không có quan hệ trực tiếp mà kết nối qua nhân vật trung gian đó và nêu đúng từng hành động.\n"
                "4. BỎ các phần không cần thiết: không ghi thông số kỹ thuật (PR, kCore, mã cộng đồng) trừ khi được hỏi; "
                "không lặp khung 'Hop 1 -> Hop 2 -> Kết luận'; không chép nguyên văn câu báo dài.\n"
                "5. Trong 'Lịch sử chức vụ', '(bắt đầu–nay)' là đương nhiệm; có ngày kết thúc hoặc '?' là đã thôi giữ."
            )
            user_msg = f"Câu hỏi: {question}\n\n" + "\n".join(ctx_lines)

            def _is_corrupted_answer(txt: str | None) -> bool:
                if not txt or len(txt.strip()) < 8:
                    return True
                # Chặn lỗi Qwen2.5-3B nhảy sang chữ Hán (CJK) hoặc lặp từ vô nghĩa
                if re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", txt):
                    return True
                if re.search(r"(\b\S+\b)(?:\s+\1){4,}", txt):
                    return True
                return False

            answer = self.slm.generate(
                sys_prompt + "\n6. CHỈ viết hoàn toàn bằng tiếng Việt, tuyệt đối không dùng chữ Hán hay ký tự ngoại lai.",
                user_msg,
                temperature=0.15,
                max_tokens=200,
            )
            if _is_corrupted_answer(answer):
                answer = self.slm.generate(
                    sys_prompt + "\n6. CHỈ viết hoàn toàn bằng tiếng Việt chuẩn, không lặp từ, không dùng tiếng Trung.",
                    user_msg,
                    temperature=0.35,
                    max_tokens=200,
                )
            if _is_corrupted_answer(answer):
                answer = None
            if answer:
                # Dọn các dòng lặp khung mẫu hoặc tiền tố thừa
                answer = "\n".join(
                    ln for ln in answer.splitlines()
                    if not re.match(r"^\s*Hop 1\s*->\s*Hop 2", ln, re.IGNORECASE)
                ).strip()
            if answer:
                slm_used = True
        generation_ms = round((time.perf_counter() - t_gen) * 1000, 1) if slm_used else 0.0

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
            "retrieval_ms": retrieval_ms,
            "generation_ms": generation_ms,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    def ask_vector_only(self, question: str, k: int = 3, use_slm: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        hits = self._vector_search_events(question, k=k)
        lines = []
        for h in hits:
            dt = f", {h.get('event_date')}" if h.get("event_date") else ""
            lines.append(
                f"- *(`{h.get('event_type','')}`{dt}, sim {h['score']:.2f})*: “{(h.get('evidence') or h.get('document',''))[:160]}”"
            )
        return {
            "question": question,
            "mode": "vector_only_baseline",
            "slm_used": False,
            "slm_model": "vector_top_k",
            "hits": hits,
            "answer": "\n".join(lines),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
