"""Pipeline Hybrid GraphRAG & Suy luận Multi-hop trên Đồ thị đồng nhất 1 loại nút (:Person) và 4 nhóm cạnh chính.

Hỗ trợ Dual-Backend tự động:
  - Kết nối trực tiếp Neo4j (bolt://localhost:7687) khi container Neo4j đang chạy.
  - Tự động chuyển sang Đồ thị In-Memory (NetworkX đọc từ data/processed/graph/*.csv) khi Docker/Neo4j đang tắt,
    đảm bảo Web App 3 Tab và các kịch bản thực nghiệm luôn hoạt động 100% không gián đoạn!
"""
from __future__ import annotations

import csv
from difflib import SequenceMatcher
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

# Bảng alias động (được nạp tự động từ dữ liệu nhiệm kỳ đương nhiệm + config/org_mergers_2025.json khi khởi tạo GraphRAGEngine,
# tuyệt đối không mã hóa cứng tên nhân sự cũ)
COMMON_ALIASES: dict[str, str] = {}

ABBREV_EXPAND = [
    (r"(?<!\w)tp\.?\s*hcm(?!\w)|(?<!\w)tp\.?\s*hồ chí minh(?!\w)|(?<!\w)tphcm(?!\w)", "thành phố hồ chí minh"),
    (r"(?<!\w)ubnd(?!\w)", "ủy ban nhân dân"),
    (r"(?<!\w)hđnd(?!\w)", "hội đồng nhân dân"),
    (r"(?<!\w)ubkt\s*(?:tw|trung ương)(?!\w)", "ủy ban kiểm tra trung ương"),
    (r"(?<!\w)ban tổ chức\s*tw(?!\w)", "ban tổ chức trung ương"),
    (r"(?<!\w)bộ\s+gtvt(?!\w)", "bộ giao thông vận tải"),
    (r"(?<!\w)vksnd(?!\w)", "viện kiểm sát nhân dân"),
    (r"(?<!\w)tand(?!\w)", "tòa án nhân dân"),
    (r"(?<!\w)mttq(?!\w)", "mặt trận tổ quốc"),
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
                drv = GraphDatabase.driver(self.uri, auth=self.auth, connection_timeout=2.0)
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
        self.by_org_is_head: dict[str, bool] = {}
        self.bare_location_reps: dict[str, dict] = {}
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
        wiki_latest_path = ROOT / "data" / "processed" / "wikipedia_latest_2485.csv"
        wiki_map: dict[str, dict] = {}
        for w in _read_csv(wiki_latest_path):
            wpid = (w.get("person_id") or "").strip()
            if wpid:
                wiki_map[wpid] = w

        def _format_wiki_chuc_vu(raw_cv: str, status_str: str) -> str:
            parts = [x.strip() for x in (raw_cv or "").split(";") if x.strip()]
            if not parts:
                return ""
            cleaned_parts = []
            for p_item in parts:
                # Loại tiền tố chức danh đỉnh dư thừa khi vế sau đã ghi rõ vai trò phụ tá/thư ký
                # (VD: "Tổng Bí thư · Trợ lý Tổng Bí thư..." -> "Trợ lý Tổng Bí thư...")
                if " · " in p_item:
                    head_p, tail_p = p_item.split(" · ", 1)
                    if re.match(r"^(?:nguyên\s+|cựu\s+)?(?:trợ\s+lý|thư\s+ký|văn\s+phòng)\b", tail_p.strip(), re.IGNORECASE):
                        p_item = tail_p.strip()
                cleaned_parts.append(p_item)
            parts = cleaned_parts
            if "đã nghỉ" in (status_str or "").lower() or "nguyên" in (status_str or "").lower():
                parts = [
                    p if re.match(r"^(?:nguyên|cựu)\b", p, re.IGNORECASE) else f"Nguyên {p}"
                    for p in parts
                ]
            return "; ".join(parts)

        rows = []
        for p in _read_csv(GRAPH_DIR / "nodes_person.csv"):
            pid = p["id"]
            sna = sna_map.get(pid, {})
            w = wiki_map.get(pid) or {}
            wiki_cv = _format_wiki_chuc_vu(w.get("latest_chuc_vu", ""), w.get("status", ""))
            wiki_cq = (w.get("latest_co_quan") or "").strip()
            # Ưu tiên chức danh & cơ quan mới nhất từ Wikipedia (tránh bị nhiễu đồng tên từ báo chí,
            # VD: Nguyễn Văn Được bị ghi đè thành Tổng giám đốc Công ty TNHH Kế toán và Tư vấn Thuế Trọng Tín)
            final_cv = wiki_cv or p.get("chuc_vu", "")
            final_cq = wiki_cq if (wiki_cq and wiki_cq.lower() not in ("việt nam", "chính phủ nước")) else (p.get("co_quan", "") or wiki_cq)
            final_status = (w.get("status") or "").strip() or p.get("status", "")

            raw_hist = p.get("danh_sach_chuc_vu", "")
            if w and raw_hist and "công ty tnhh" in raw_hist.lower():
                # Loại bỏ mục doanh nghiệp tư nhân do trùng tên khỏi lịch sử chính trị gia có Wikipedia xác thực
                clean_items = [
                    it for it in raw_hist.split(" | ")
                    if "công ty tnhh" not in it.lower()
                ]
                if clean_items:
                    raw_hist = " | ".join(clean_items)

            merged = {
                **p,
                "id": pid,
                "label": "Person",
                "name": p.get("name", pid),
                "chuc_vu": final_cv,
                "co_quan": final_cq,
                "danh_sach_chuc_vu": raw_hist,
                "status": final_status,
                "tinh_thanh": p.get("tinh_thanh", ""),
                "birth_year": p.get("birth_year") or w.get("birth_year") or "",
                "birth_place": p.get("birth_place") or w.get("birth_place") or "",
                "hometown": p.get("hometown") or w.get("hometown") or "",
                "wiki_title": p.get("wiki_title") or w.get("wiki_title") or "",
                "wiki_url": p.get("wiki_url") or w.get("wiki_url") or "",
                "wiki_summary": p.get("wiki_summary") or w.get("wiki_summary") or "",
                "wiki_updated_at": p.get("wiki_updated_at") or w.get("wiki_updated_at") or "",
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

        _GENERIC_EXACT_ORGS = {
            "ủy ban nhân dân", "hội đồng nhân dân", "tỉnh ủy", "thành ủy", "đảng ủy",
            "công an", "tòa án nhân dân", "viện kiểm sát nhân dân", "văn phòng",
            "ban tổ chức", "ban tuyên giáo", "ban nội chính", "ban dân vận", "ban kiểm tra",
            "hội liên hiệp phụ nữ", "đoàn thanh niên", "mặt trận tổ quốc", "sở",
        }
        _SUB_ROLE_RE = re.compile(
            r"^(?:phó|cấp phó|thứ trưởng|ủy viên|thành viên|đại biểu|trợ lý|thư ký|"
            r"quyền|nguyên|cựu|người phát ngôn|trưởng phòng|trưởng khoa|giảng viên|chuyên viên|cán bộ)\b"
        )

        def _item_start_date(item_str: str) -> str:
            m_dt = re.search(r"\((\d{4}(?:-\d{2}(?:-\d{2})?)?)[–-]", item_str)
            if not m_dt:
                return "0000-00-00"
            d = m_dt.group(1)
            if len(d) == 10:
                return d
            if len(d) == 7:
                return f"{d}-01"
            return f"{d}-01-01"

        def _is_generic_unqualified_org(org_n: str) -> bool:
            if not org_n or len(org_n) < 5 or org_n in _GENERIC_EXACT_ORGS:
                return True
            # Các Sở không kèm tên tỉnh/TP (vd: "sở giáo dục và đào tạo") gây khớp nhầm xuyên tỉnh
            if org_n.startswith("sở ") and not re.search(
                r"(?:tỉnh |thành phố |tp\.?\s*|hà nội|hồ chí minh|đà nẵng|hải phòng|cần thơ|huế|"
                r"bình phước|bình dương|đồng nai|thanh hóa|nghệ an|quảng ninh|khánh hòa|lâm đồng)",
                org_n,
            ):
                if not org_n.startswith("sở giao dịch"):
                    return True
            return False

        def _head_tier_for_org(role_n: str, org_n: str) -> int:
            """Trả về mức độ đúng chức danh người đứng đầu của cơ quan org_n (3=chuẩn xác, 0=không phải người đứng đầu)."""
            if not role_n or not org_n or _SUB_ROLE_RE.match(role_n):
                return 0
            if org_n == "chính phủ":
                return 3 if role_n.startswith("thủ tướng") else 0
            if org_n == "chủ tịch nước":
                return 3 if role_n.startswith("chủ tịch nước") else 0
            if org_n == "quốc hội":
                return 3 if role_n == "chủ tịch" or role_n.startswith("chủ tịch quốc hội") else 0
            if org_n == "ban bí thư":
                return 3 if role_n.startswith(("thường trực ban bí thư", "tổng bí thư")) else 0
            if org_n in ("ban chấp hành trung ương đảng", "bộ chính trị"):
                return 3 if role_n.startswith("tổng bí thư") else 0
            if org_n.startswith(("ủy ban nhân dân ", "hội đồng nhân dân ", "mặt trận tổ quốc", "ủy ban trung ương mặt trận")):
                return 3 if role_n.startswith("chủ tịch") else 0
            if org_n.startswith(("tỉnh ủy ", "thành ủy ", "đảng ủy ")):
                return 3 if role_n.startswith(("bí thư", "tổng bí thư")) else 0
            if org_n.startswith("bộ ") and not org_n.startswith(("bộ chính trị", "bộ tư lệnh", "bộ chỉ huy", "bộ tổng tham mưu")):
                return 3 if role_n.startswith("bộ trưởng") else 0
            if org_n.startswith(("công an ", "sở ")):
                return 3 if role_n.startswith("giám đốc") else 0
            if org_n.startswith("tòa án "):
                return 3 if role_n.startswith("chánh án") else 0
            if org_n.startswith("viện kiểm sát "):
                return 3 if role_n.startswith("viện trưởng") else 0
            if org_n.startswith("ngân hàng nhà nước"):
                return 3 if role_n.startswith("thống đốc") else 0
            if org_n.startswith("thanh tra chính phủ"):
                return 3 if role_n.startswith("tổng thanh tra") else 0
            if org_n.startswith("kiểm toán nhà nước"):
                return 3 if role_n.startswith("tổng kiểm toán") else 0
            if org_n.startswith("văn phòng "):
                return 3 if role_n.startswith(("chủ nhiệm", "chánh văn phòng")) else 0
            if org_n.startswith("ủy ban "):
                return 3 if role_n.startswith(("chủ nhiệm", "chủ tịch")) else 0
            if org_n.startswith("ban "):
                return 3 if role_n.startswith(("trưởng ban", "chủ nhiệm")) else 0
            if org_n.startswith("tổng cục "):
                return 3 if role_n.startswith("tổng cục trưởng") else 0
            if org_n.startswith("cục "):
                return 3 if role_n.startswith("cục trưởng") else 0
            if org_n.startswith("bộ chỉ huy "):
                return 3 if role_n.startswith(("chỉ huy trưởng", "chính ủy")) else 0
            if org_n.startswith(("quân khu ", "quân đoàn ", "quân chủng ", "bộ tư lệnh ")):
                return 3 if role_n.startswith(("tư lệnh", "chính ủy")) else 0
            if org_n.startswith(("học viện ", "đại học ", "trường ")):
                return 3 if role_n.startswith(("giám đốc", "hiệu trưởng")) else 0
            if org_n.startswith(("tập đoàn ", "tổng công ty ", "công ty ")):
                return 3 if role_n.startswith(("chủ tịch", "tổng giám đốc", "giám đốc")) else 0
            if re.match(r"^(?:chủ tịch|bí thư|tổng bí thư|thủ tướng|bộ trưởng|giám đốc|trưởng ban|chủ nhiệm|thống đốc|chánh án|viện trưởng|tổng thanh tra|tổng kiểm toán)\b", role_n):
                return 2
            return 0

        def _consider_org_rep(org_key: str, r: dict, head_tier: int, is_cur: int, start_dt: str) -> None:
            if _is_generic_unqualified_org(org_key):
                return
            cand_score = (head_tier, is_cur, start_dt, r["pagerank"])
            if org_key not in org_rep_score or cand_score > org_rep_score[org_key]:
                org_rep_score[org_key] = cand_score
                self.by_org_norm[org_key] = r
                self.by_org_is_head[org_key] = head_tier >= 2

        for r in rows:
            self.by_id[r["id"]] = r
            nn = norm_text(r["name"])
            if nn and nn not in self.by_norm_name:
                self.by_norm_name[nn] = r
            raw_h = r.get("danh_sach_chuc_vu", "")
            is_cur = 1 if ("–nay)" in raw_h or "-nay)" in raw_h or r.get("status") == "đương nhiệm") else 0

            # 1) Quét toàn bộ lịch sử chức vụ đương nhiệm với khớp đúng chức danh người đứng đầu của từng cơ quan
            for it in raw_h.split(" | "):
                if not (it.endswith("–nay)") or it.endswith("-nay)")):
                    continue
                if " · " not in it:
                    continue
                role_p, org_p = it.split(" · ", 1)
                role_n = norm_text(role_p)
                org_clean = norm_text(re.sub(r"\s*\([^)]*\)\s*$", "", org_p))
                tier = _head_tier_for_org(role_n, org_clean)
                if tier >= 2:
                    _consider_org_rep(org_clean, r, tier, 1, _item_start_date(it))

            # 2) Fallback cột co_quan chính (chỉ dùng tier=1 khi chưa có người đứng đầu chuẩn xác từ danh_sach_chuc_vu)
            on = norm_text(r["co_quan"])
            if on and not _is_generic_unqualified_org(on):
                best_co_tier = 0
                best_co_dt = "0000-00-00"
                for it in raw_h.split(" | "):
                    if not (it.endswith("–nay)") or it.endswith("-nay)")) or " · " not in it:
                        continue
                    role_p, org_p = it.split(" · ", 1)
                    org_c = norm_text(re.sub(r"\s*\([^)]*\)\s*$", "", org_p))
                    if org_c == on:
                        t_val = _head_tier_for_org(norm_text(role_p), org_c)
                        if t_val > best_co_tier:
                            best_co_tier = t_val
                            best_co_dt = _item_start_date(it)
                if best_co_tier >= 2:
                    _consider_org_rep(on, r, best_co_tier, 1, best_co_dt)
                else:
                    # Chỉ lưu đại diện cấp thấp (is_head=False) cho tên cơ quan, KHÔNG bao giờ sinh alias chức danh đứng đầu từ đây
                    _consider_org_rep(on, r, 0, is_cur, best_co_dt)

        # Tự động sinh alias tự nhiên tiếng Việt cho toàn bộ chức danh/cơ quan TW, Bộ, Ban, UBND, Tỉnh ủy, HĐND, Công an, Sở, TAND, VKSND
        # CHỈ sinh alias chức danh đứng đầu khi thực sự có người đứng đầu (is_head=True) để không bao giờ neo nhầm cấp phó thành cấp trưởng!
        extra_org_aliases: dict[str, dict] = {}
        extra_org_is_head: dict[str, bool] = {}

        def _reg_alias(alias: str, ent: dict, is_head: bool = True) -> None:
            alias = norm_text(alias)
            if len(alias) < 5:
                return
            # Cho phép ghi đè nếu mục cũ chỉ là đại diện không phải người đứng đầu (is_head=False),
            # tránh trường hợp co_quan của một thành viên/cấp phó chặn mất người đứng đầu thực sự
            # (VD: "bộ chính trị" bị Vương Đình Huệ chặn mất Tô Lâm; "bộ trưởng bộ công an" bị Trần Quốc Tỏ chặn mất Lương Tam Quang).
            if alias in self.by_org_norm and self.by_org_is_head.get(alias, False):
                return
            if alias in extra_org_aliases and extra_org_is_head.get(alias, False):
                return
            extra_org_aliases[alias] = ent
            extra_org_is_head[alias] = is_head

        def _reg_bare_loc(loc_key: str, ent: dict) -> None:
            loc_key = norm_text(loc_key)
            if len(loc_key) >= 5 and loc_key not in self.bare_location_reps:
                self.bare_location_reps[loc_key] = ent

        # Alias chức danh đỉnh Trung ương trực tiếp từ dữ liệu đương nhiệm thực tế
        if "chính phủ" in self.by_org_norm and self.by_org_is_head.get("chính phủ"):
            pm = self.by_org_norm["chính phủ"]
            _reg_alias("thủ tướng chính phủ", pm)
            _reg_alias("thủ tướng", pm)
        if "ban chấp hành trung ương đảng" in self.by_org_norm and self.by_org_is_head.get("ban chấp hành trung ương đảng"):
            gs = self.by_org_norm["ban chấp hành trung ương đảng"]
            _reg_alias("tổng bí thư", gs)
            _reg_alias("bộ chính trị", gs)
        if "quốc hội" in self.by_org_norm and self.by_org_is_head.get("quốc hội"):
            _reg_alias("chủ tịch quốc hội", self.by_org_norm["quốc hội"])
        if "ban bí thư" in self.by_org_norm and self.by_org_is_head.get("ban bí thư"):
            _reg_alias("thường trực ban bí thư", self.by_org_norm["ban bí thư"])

        for on, ent in list(self.by_org_norm.items()):
            if not self.by_org_is_head.get(on, False):
                continue

            m_ubnd = re.match(r"^ủy ban nhân dân (tỉnh|thành phố) (.+)$", on)
            if m_ubnd:
                kind, loc = m_ubnd.group(1), m_ubnd.group(2).strip()
                _reg_alias(f"chủ tịch ủy ban nhân dân {kind} {loc}", ent)
                _reg_alias(f"chủ tịch ủy ban nhân dân {loc}", ent)
                _reg_alias(f"chủ tịch {kind} {loc}", ent)
                _reg_alias(f"chủ tịch {loc}", ent)
                _reg_alias(f"ủy ban nhân dân {loc}", ent)
                # Tên tỉnh/TP trần đưa vào bảng riêng (bare_location_reps) để kiểm soát ngữ cảnh chặt chẽ
                _reg_bare_loc(f"{kind} {loc}", ent)
                _reg_bare_loc(loc, ent)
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

            m_hdnd = re.match(r"^hội đồng nhân dân (tỉnh|thành phố) (.+)$", on)
            if m_hdnd:
                kind, loc = m_hdnd.group(1), m_hdnd.group(2).strip()
                _reg_alias(f"chủ tịch hội đồng nhân dân {kind} {loc}", ent)
                _reg_alias(f"chủ tịch hội đồng nhân dân {loc}", ent)
                _reg_alias(f"hội đồng nhân dân {loc}", ent)
                continue

            m_ca = re.match(r"^công an (tỉnh|thành phố) (.+)$", on)
            if m_ca:
                kind, loc = m_ca.group(1), m_ca.group(2).strip()
                _reg_alias(f"giám đốc công an {kind} {loc}", ent)
                _reg_alias(f"giám đốc công an {loc}", ent)
                _reg_alias(f"giám đốc sở công an {kind} {loc}", ent)
                _reg_alias(f"giám đốc sở công an {loc}", ent)
                _reg_alias(f"sở công an {kind} {loc}", ent)
                _reg_alias(f"sở công an {loc}", ent)
                _reg_alias(f"công an {loc}", ent)
                continue

            m_so = re.match(r"^sở (.+?) (tỉnh|thành phố) (.+)$", on)
            if m_so:
                dept, kind, loc = m_so.group(1).strip(), m_so.group(2), m_so.group(3).strip()
                _reg_alias(f"giám đốc sở {dept} {kind} {loc}", ent)
                _reg_alias(f"giám đốc sở {dept} {loc}", ent)
                _reg_alias(f"sở {dept} {loc}", ent)
                continue
            if on.startswith("sở "):
                _reg_alias(f"giám đốc {on}", ent)
                continue

            m_min = re.match(r"^bộ (.+)$", on)
            if m_min:
                m_tail = m_min.group(1).strip()
                if m_tail and not m_tail.startswith(("chính trị", "tư lệnh", "chỉ huy", "tổng tham mưu")):
                    _reg_alias(f"bộ trưởng bộ {m_tail}", ent)
                    _reg_alias(f"bộ trưởng {m_tail}", ent)
                continue

            if on.startswith("ủy ban ") and not on.startswith("ủy ban nhân dân "):
                _reg_alias(f"chủ nhiệm {on}", ent)
                continue

            if on.startswith("ban ") and not on.startswith(("ban chấp hành", "ban bí thư", "ban cán sự", "ban thường vụ")):
                _reg_alias(f"trưởng {on}", ent)
                continue

            m_ta = re.match(r"^tòa án nhân dân (tỉnh|thành phố) (.+)$", on)
            if m_ta:
                kind, loc = m_ta.group(1), m_ta.group(2).strip()
                _reg_alias(f"chánh án tòa án nhân dân {kind} {loc}", ent)
                _reg_alias(f"chánh án tòa án nhân dân {loc}", ent)
                _reg_alias(f"chánh án tòa án {loc}", ent)
                continue
            if on == "tòa án nhân dân tối cao":
                _reg_alias("chánh án tòa án nhân dân tối cao", ent)
                continue

            m_vks = re.match(r"^viện kiểm sát nhân dân (tỉnh|thành phố) (.+)$", on)
            if m_vks:
                kind, loc = m_vks.group(1), m_vks.group(2).strip()
                _reg_alias(f"viện trưởng viện kiểm sát nhân dân {kind} {loc}", ent)
                _reg_alias(f"viện trưởng viện kiểm sát nhân dân {loc}", ent)
                _reg_alias(f"viện trưởng viện kiểm sát {loc}", ent)
                continue
            if on == "viện kiểm sát nhân dân tối cao":
                _reg_alias("viện trưởng viện kiểm sát nhân dân tối cao", ent)
                continue

        self.by_org_norm.update(extra_org_aliases)
        self.by_org_is_head.update(extra_org_is_head)

        # Đồng bộ hóa động bảng sáp nhập bộ ngành & tỉnh thành 2025 (config/org_mergers_2025.json, provinces_2025.json)
        # vào COMMON_ALIASES và by_org_norm dựa trên người đứng đầu đương nhiệm thực tế (0% gán cứng nhân sự lỗi thời)
        COMMON_ALIASES.clear()
        for k_dyn in (
            "thủ tướng", "thủ tướng chính phủ", "chính phủ",
            "tổng bí thư", "bộ chính trị", "chủ tịch nước",
            "chủ tịch quốc hội", "quốc hội",
            "ban bí thư", "thường trực ban bí thư",
            "ủy ban kiểm tra trung ương", "ban tổ chức trung ương",
            "ủy ban nhân dân thành phố hồ chí minh", "ủy ban nhân dân thành phố hà nội",
        ):
            if k_dyn in self.by_org_norm and self.by_org_is_head.get(k_dyn, False):
                COMMON_ALIASES[k_dyn] = self.by_org_norm[k_dyn]["name"]
        for on_k, ent_k in self.by_org_norm.items():
            if self.by_org_is_head.get(on_k, False) and on_k.startswith(("bộ ", "ngân hàng nhà nước", "thanh tra chính phủ", "kiểm toán nhà nước")):
                COMMON_ALIASES[on_k] = ent_k["name"]

        mergers_path = ROOT / "config" / "org_mergers_2025.json"
        if mergers_path.exists():
            try:
                m_cfg = json.loads(mergers_path.read_text(encoding="utf-8"))
                old_to_new: dict[str, str] = {}
                for item_m in m_cfg.get("mergers", []):
                    old_n = norm_text(item_m.get("old", ""))
                    new_n = norm_text(item_m.get("new", ""))
                    if old_n and new_n:
                        old_to_new[old_n] = new_n
                        if new_n in self.by_org_norm and self.by_org_is_head.get(new_n, False):
                            COMMON_ALIASES[old_n] = self.by_org_norm[new_n]["name"]
                            if old_n.startswith("bộ "):
                                COMMON_ALIASES[f"bộ trưởng {old_n}"] = self.by_org_norm[new_n]["name"]
                for al_raw, target_org_raw in (m_cfg.get("aliases") or {}).items():
                    al_n = expand_abbrev(norm_text(al_raw))
                    tgt_n = norm_text(target_org_raw)
                    resolved_n = old_to_new.get(tgt_n, tgt_n)
                    if resolved_n in self.by_org_norm and self.by_org_is_head.get(resolved_n, False):
                        COMMON_ALIASES[norm_text(al_raw)] = self.by_org_norm[resolved_n]["name"]
                        COMMON_ALIASES[al_n] = self.by_org_norm[resolved_n]["name"]
            except Exception:
                pass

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
        self._sorted_bare_locs = sorted(
            ((k, v) for k, v in self.bare_location_reps.items() if len(k) >= 5),
            key=lambda x: len(x[0]),
            reverse=True,
        )

    def _encode(self, text: str) -> list[float] | None:
        if not self.embedder:
            return None
        return self.embedder.encode([text], normalize_embeddings=True, show_progress_bar=False)[0].tolist()

    _SUB_PROVINCIAL_UNIT_RE = re.compile(
        r"(?<!\w)(?:đảng ủy\s+|ủy ban nhân dân\s+|hội đồng nhân dân\s+|ubnd\s+|hđnd\s+)?"
        r"(phường|xã|thị trấn|quận|huyện|thị xã|huyện ủy|quận ủy|thị ủy)\s+"
        r"([a-zà-ỹ0-9][a-zà-ỹ0-9\s-]{1,35}?)"
        r"(?=\s+(?:tỉnh|thành phố|tp\.?|hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ|ở|thuộc)|[?.!,;]|$)",
        re.IGNORECASE,
    )

    def detect_relation_hints(self, question: str) -> list[str]:
        q = norm_text(question)
        hits: list[tuple[int, str]] = []
        for rel, kws in REL_KEYWORDS.items():
            positions = [q.find(kw) for kw in kws if kw in q]
            if positions:
                hits.append((min(positions), rel))
        hits.sort(key=lambda x: x[0])
        return [rel for _, rel in hits]

    _ROLE_SUBORDINATE_PREFIX_RE = re.compile(
        r"(?<!\w)(?:"
        r"phó(?:\s+(?:giám\s+đốc|chủ\s+tịch|bí\s+thư|trưởng\s+ban|chủ\s+nhiệm|"
        r"chánh\s+án|viện\s+trưởng|tổng\s+giám\s+đốc|tư\s+lệnh|chính\s+ủy|"
        r"cục\s+trưởng|thủ\s+tướng|chánh\s+văn\s+phòng|thống\s+đốc))?|"
        r"cấp\s+phó|thứ\s+trưởng|trợ\s+lý|thư\s+ký|văn\s+phòng|"
        r"chánh\s+văn\s+phòng|chánh\s+thanh\s+tra|ủy\s+viên|đại\s+biểu)\s+$",
        re.IGNORECASE,
    )
    _HEAD_TITLE_PREFIX_RE = re.compile(
        r"(?<!\w)(?:bộ\s+trưởng|giám\s+đốc|chủ\s+tịch|bí\s+thư|trưởng\s+ban|"
        r"chủ\s+nhiệm|chánh\s+án|viện\s+trưởng|thống\s+đốc|thủ\s+tướng|tổng\s+bí\s+thư)\s+$",
        re.IGNORECASE,
    )
    _BARE_LOC_ALLOWED_BEFORE_RE = re.compile(
        r"(?:^|[.,;:?!()\"'“”]|"
        r"(?<!\w)(?:giữa|và|với|từ|đến|tới|về|cho|lãnh\s+đạo|đại\s+diện|"
        r"liên\s+hệ|quan\s+hệ|kết\s+nối|liên\s+kết|hỏi\s+về))\s*$",
        re.IGNORECASE,
    )
    _DEPT_CONJUNCTION_BEFORE_VA_RE = re.compile(
        r"(?:giáo\s+dục|nông\s+nghiệp|tài\s+nguyên|kế\s+hoạch|thể\s+thao|"
        r"khoa\s+học|thông\s+tin|văn\s+hóa|thương\s+binh)\s+và\s*$",
        re.IGNORECASE,
    )

    def link_entities(self, question: str, max_entities: int = 3, allow_vector: bool = True) -> list[dict]:
        q_norm = norm_text(question)
        q_x = expand_abbrev(q_norm)  # "ubnd tp.hcm" -> "ủy ban nhân dân thành phố hồ chí minh"
        found: list[dict] = []
        used_ids: set[str] = set()
        used_spans_x: list[tuple[int, int]] = []

        def overlaps_x(start: int, end: int) -> bool:
            return any(not (end <= s or start >= e) for s, e in used_spans_x)

        # 1) Khớp chính xác tên nhân vật (:Person) trên chuỗi đã mở rộng viết tắt
        for nm, ent in self._sorted_names:
            if len(found) >= max_entities + 1:
                break
            idx = q_x.find(nm)
            if idx != -1:
                end = idx + len(nm)
                left_ok = idx == 0 or not q_x[idx - 1].isalnum()
                right_ok = end == len(q_x) or not q_x[end].isalnum()
                if left_ok and right_ok and not overlaps_x(idx, end) and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": nm, "match_method": "exact_person"})
                    used_ids.add(ent["id"])
                    used_spans_x.append((idx, end))

        # 2) Khớp chức danh / cơ quan động từ dữ liệu đương nhiệm thực tế (ưu tiên cụm dài nhất)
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
                    before_ctx = q_x[max(0, idx - 36): idx]
                    # Chặn khớp nhầm chức danh cấp trưởng khi người dùng hỏi rõ cấp phó / thứ trưởng / văn phòng
                    # (VD: "phó chủ tịch nước" không được khớp "chủ tịch nước"; "thứ trưởng bộ công an" không khớp Bộ trưởng)
                    if not onm.startswith(("phó ", "thứ trưởng ", "văn phòng ")) and self._ROLE_SUBORDINATE_PREFIX_RE.search(before_ctx):
                        start_pos = idx + 1
                        continue
                    # Chặn khớp nhầm đại diện cấp phó của cơ quan khi người dùng hỏi rõ chức danh người đứng đầu
                    # (VD: "bộ trưởng bộ quốc phòng" không được khớp Thứ trưởng Bộ Quốc phòng)
                    if not self.by_org_is_head.get(onm, False) and self._HEAD_TITLE_PREFIX_RE.search(before_ctx):
                        start_pos = idx + 1
                        continue
                    found.append({**ent, "matched_text": onm, "match_method": f"org_rep({ent['co_quan'] or onm})"})
                    used_ids.add(ent["id"])
                    used_spans_x.append((idx, end))
                    break
                start_pos = idx + 1

        # 3) Dự phòng COMMON_ALIASES (chỉ dùng nếu chưa khớp ở bước 2 và xác thực người đó vẫn đương nhiệm đúng chức danh)
        for alias, target_name in sorted(COMMON_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
            if len(found) >= max_entities:
                break
            alias_x = expand_abbrev(alias)
            pattern = r"(?<!\w)" + re.escape(alias_x) + r"(?!\w)"
            m = re.search(pattern, q_x)
            if m and not overlaps_x(m.start(), m.end()):
                before_ctx = q_x[max(0, m.start() - 36): m.start()]
                if self._ROLE_SUBORDINATE_PREFIX_RE.search(before_ctx):
                    continue
                ent = self.by_norm_name.get(norm_text(target_name))
                if ent:
                    cur_items = [
                        norm_text(it).replace(" · ", " ")
                        for it in (ent.get("danh_sach_chuc_vu") or "").split(" | ")
                        if it.endswith("–nay)") or it.endswith("-nay)")
                    ]
                    # Tránh khớp lỏng "chính phủ" với "ban cán sự đảng chính phủ"
                    if alias_x == "chính phủ":
                        ok = any(it.startswith("thủ tướng") for it in cur_items)
                    else:
                        ok = any(
                            (alias_x in it or alias in it)
                            and not it.startswith(("phó ", "thứ trưởng ", "ủy viên ", "đại biểu "))
                            for it in cur_items
                        )
                    if not ok:
                        ent = None
                if ent and ent["id"] not in used_ids:
                    found.append({**ent, "matched_text": alias_x, "match_method": f"org_leader({alias})"})
                    used_ids.add(ent["id"])
                    used_spans_x.append((m.start(), m.end()))

        # 4) Khớp tên tỉnh/TP trần (VD: "giữa Hà Nội và Bộ Xây dựng") — CHỈ khi đứng độc lập làm thực thể,
        # tuyệt đối KHÔNG chiếm dụng khi đứng sau chức danh/sở/công an/tòa án/phường-xã/tên người lạ!
        for loc_nm, ent in self._sorted_bare_locs:
            if len(found) >= max_entities:
                break
            start_pos = 0
            while True:
                idx = q_x.find(loc_nm, start_pos)
                if idx == -1:
                    break
                end = idx + len(loc_nm)
                left_ok = idx == 0 or not q_x[idx - 1].isalnum()
                right_ok = end == len(q_x) or not q_x[end].isalnum()
                if left_ok and right_ok and not overlaps_x(idx, end) and ent["id"] not in used_ids:
                    before_full = q_x[:idx]
                    if (
                        not self._BARE_LOC_ALLOWED_BEFORE_RE.search(before_full)
                        or self._DEPT_CONJUNCTION_BEFORE_VA_RE.search(before_full)
                        or self._SUB_PROVINCIAL_UNIT_RE.search(before_full[max(0, len(before_full) - 55):])
                    ):
                        start_pos = idx + 1
                        continue
                    found.append({**ent, "matched_text": loc_nm, "match_method": f"org_rep({ent['co_quan'] or loc_nm})"})
                    used_ids.add(ent["id"])
                    used_spans_x.append((idx, end))
                    break
                start_pos = idx + 1

        is_topic_style = any(
            k in q_norm for k in ("nội dung:", "nội dung ", "sự kiện về", "chỉ đạo về", "liên quan trực tiếp tới", "chủ đề")
        )
        if allow_vector and not found and not is_topic_style and self.col_nodes is not None:
            emb = self._encode(question)
            if emb is not None:
                for hit in self.col_nodes.query(emb, n_results=3):
                    sim = hit["score"]
                    mid = hit["id"]
                    if sim >= 0.56 and mid in self.by_id and mid not in used_ids:
                        found.append({**self.by_id[mid], "matched_text": hit["metadata"].get("name", ""), "match_method": f"vector({sim:.2f})"})
                        used_ids.add(mid)

        return found[:max_entities]

    def _has_lexical_entity(self, text: str) -> bool:
        """Kiểm tra nhanh một cụm tên/cơ quan có khớp thực thể hợp lệ nào trong đồ thị (dùng chung toàn bộ luật bảo vệ với link_entities)."""
        if len(norm_text(text)) < 2:
            return False
        return bool(self.link_entities(text, max_entities=1, allow_vector=False))

    _PAIR_TAIL_STRIP_RE = re.compile(
        r"(?:\s+(?:trong\s+(?:mạng\s+lưới|đồ\s+thị|hệ\s+thống|dữ\s+liệu).*|"
        r"có\s+(?:mối\s+)?(?:quan\s+hệ|liên\s+hệ|liên\s+kết|kết\s+nối).*|"
        r"là\s+gì.*|như\s+thế\s+nào.*|ra\s+sao.*|không\??))?[\s?.!,:;\"'“”]+$",
        re.IGNORECASE,
    )

    def _extract_pair_targets(self, question: str) -> tuple[str, str] | None:
        """Tách 2 thực thể (A, B) trong các câu hỏi tìm mối quan hệ / đường đi giữa A và B."""
        q_raw = unicodedata.normalize("NFC", (question or "").strip())
        q_low = q_raw.lower()
        pair_triggers = ("mối quan hệ", "quan hệ", "mối liên hệ", "liên hệ", "đường đi", "liên kết", "kết nối")
        has_pair_trigger = any(k in q_low for k in pair_triggers)

        if has_pair_trigger:
            patterns = [
                r"\bgiữa\s+(.+?)\s+(?:và|với)\s+(.+)$",
                r"\bđường\s+đi(?:\s+(?:ngắn\s+nhất|kết\s+nối))?\s+từ\s+(.+?)\s+(?:đến|tới)\s+(.+)$",
                r"^\s*(?:cho\s+(?:tôi|mình)\s+biết\s+)?(.+?)\s+(?:và|với)\s+(.+?)\s+có\s+(?:mối\s+)?(?:quan\s+hệ|liên\s+hệ|liên\s+kết|kết\s+nối)\b",
            ]
            for pat in patterns:
                m = re.search(pat, q_raw, flags=re.IGNORECASE)
                if not m:
                    continue
                left = m.group(1).strip(" \t\n\"'“”.,:;?!")
                right = self._PAIR_TAIL_STRIP_RE.sub("", m.group(2)).strip(" \t\n\"'“”.,:;?!")
                if 2 <= len(left) <= 80 and 2 <= len(right) <= 80:
                    return left, right
            return None

        # Hỗ trợ cách hỏi ngắn gọn "A và B" (VD: "phan văn giang và giám đốc sở công an hà tĩnh"),
        # tránh tách nhầm "và" bên trong tên Bộ/Sở (vd: "giáo dục và đào tạo") hoặc câu hỏi hành động 2 vế.
        if (
            " và " in q_low
            and not re.search(r"\b(những|các|ai|là gì|như thế nào|đã|đang|nhận|chỉ đạo|bổ nhiệm|điều động|kỷ luật|phối hợp|cộng đồng)\b", q_low)
            and not self._DEPT_CONJUNCTION_BEFORE_VA_RE.search(q_low.split(" và ", 1)[0] + " và")
        ):
            parts = re.split(r"\s+và\s+", q_raw, maxsplit=1, flags=re.IGNORECASE)
            if len(parts) == 2:
                left = parts[0].strip(" \t\n\"'“”.,:;?!")
                right = self._PAIR_TAIL_STRIP_RE.sub("", parts[1]).strip(" \t\n\"'“”.,:;?!")
                if 2 <= len(left) <= 80 and 2 <= len(right) <= 80:
                    return left, right
        return None

    _HONOR_TITLE_PREFIX_RE = re.compile(
        r"^(?:(?:đồng\s+chí|ông|bà|nguyên|cựu|quyền|tân|gs\.?\s*ts\.?|pgs\.?\s*ts\.?|ts\.?|"
        r"tổng\s+bí\s+thư|chủ\s+tịch\s+nước|thủ\s+tướng(?:\s+chính\s+phủ)?|chủ\s+tịch\s+quốc\s+hội|"
        r"phó\s+thủ\s+tướng(?:\s+thường\s+trực)?|phó\s+chủ\s+tịch(?:\s+quốc\s+hội|\s+nước|\s+ủy\s+ban\s+nhân\s+dân)?|"
        r"thường\s+trực\s+ban\s+bí\s+thư|bộ\s+trưởng|thứ\s+trưởng|bí\s+thư|chủ\s+tịch|trưởng\s+ban|"
        r"đại\s+tướng|thượng\s+tướng|trung\s+tướng|thiếu\s+tướng)\s+)+",
        re.IGNORECASE,
    )

    def _find_missing_pair_entities(self, question: str, anchors: list[dict]) -> list[str]:
        """Trả về danh sách tên thực thể bị thiếu trong câu hỏi cặp (A và B)."""
        pair = self._extract_pair_targets(question)
        if not pair:
            return []
        left, right = pair
        lexical_anchors = [a for a in anchors if not str(a.get("match_method", "")).startswith("vector(")]

        def _anchor_fully_covers(part: str, anchor: dict) -> bool:
            p_norm = expand_abbrev(norm_text(part)).strip(" .,;:?!\"'“”()")
            mt = expand_abbrev(norm_text(anchor.get("matched_text", ""))).strip()
            nm = norm_text(anchor.get("name", "")).strip()
            method = str(anchor.get("match_method", ""))
            # Với cơ quan/chức danh alias (org_rep / org_leader), khớp theo cụm cơ quan là đủ
            if method.startswith(("org_rep", "org_leader")):
                return bool(mt and mt in p_norm)
            # Với tên cá nhân (exact_person): yêu cầu khớp trọn tên sau khi bỏ kính ngữ/chức danh đứng trước,
            # tránh việc tên 2 chữ có sẵn (VD: "Bùi Thanh") khớp nhầm vào tên giả dài hơn ("Bùi Thanh Ngoài Đồ Thị").
            p_core = self._HONOR_TITLE_PREFIX_RE.sub("", p_norm).strip()
            for cand in (mt, nm):
                if not cand:
                    continue
                if p_norm == cand or p_core == cand:
                    return True
                # Cho phép phần dư chỉ là cụm chức vụ/cơ quan đứng sau dấu phẩy hoặc ngoặc (VD: "Tô Lâm (Tổng Bí thư)")
                if p_core.startswith(cand) and re.fullmatch(r"\s*(?:[,(].*)?", p_core[len(cand):]):
                    return True
            return False

        def _is_covered(part: str) -> bool:
            for a in lexical_anchors:
                if _anchor_fully_covers(part, a):
                    return True
            sub_anchors = self.link_entities(part, max_entities=1, allow_vector=False)
            return any(_anchor_fully_covers(part, sa) for sa in sub_anchors)

        missing = [part for part in (left, right) if not _is_covered(part)]
        return missing

    @staticmethod
    def _current_role_summary(person: dict[str, Any]) -> str:
        """Ưu tiên trích chức vụ đương nhiệm từ danh_sach_chuc_vu, tránh trộn chức vụ cũ."""
        raw_hist = (person.get("danh_sach_chuc_vu") or "").strip()
        if raw_hist:
            cur_roles: list[str] = []
            for item in raw_hist.split(" | "):
                if item.endswith("–nay)") or item.endswith("-nay)"):
                    clean = re.sub(r"\s*\([^)]*\)\s*$", "", item).strip()
                    if clean and clean not in cur_roles:
                        cur_roles.append(clean)
            if cur_roles:
                return "; ".join(cur_roles[:2])
        return (person.get("chuc_vu") or "").split(";")[0].strip() or person.get("co_quan") or ""

    def _parse_temporal_office_query(self, question: str) -> dict[str, Any] | None:
        """Nhận diện câu hỏi tra cứu người giữ chức vụ theo thời gian (VD: 'Chủ tịch nước hiện tại', 'Bí thư tỉnh Phú Thọ là ai')."""
        q = expand_abbrev(norm_text(question))
        if any(k in q for k in ("đường đi", "mối liên hệ", "liên kết giữa", "cộng đồng", "toàn mạng", "k-core", "pagerank", "small-world", "phối hợp với", "nhận chỉ đạo")):
            return None

        has_current = any(k in q for k in ("hiện tại", "hiện nay", "đương nhiệm", "mới nhất", "bây giờ", "đang là", "đang giữ chức"))
        m_span = re.search(
            r"\b(?:giai\s+đoạn|nhiệm\s+kỳ|từ(?:\s+năm)?)\s+(20\d{2})\s*(?:[-–]|đến|tới)\s*(20\d{2})\b",
            q,
        )
        m_year = re.search(r"\bnăm\s+(20\d{2})\b", q)
        if m_span:
            y1, y2 = int(m_span.group(1)), int(m_span.group(2))
            target_year = str((y1 + y2) // 2)
        elif m_year:
            target_year = m_year.group(1)
        else:
            target_year = "current" if has_current else ""
        has_who = bool(re.search(r"\b(ai là|là ai|ai đang|ai giữ|người giữ chức|chức vụ)\b", q))
        is_standalone_candidate = (
            not target_year
            and not has_who
            and not any(k in q for k in ("quan hệ", "mối liên hệ", "liên hệ", "đường đi", "kết nối", "giữa ", " và ", " với ", " hoặc ", "chỉ đạo", "bổ nhiệm", "điều động", "kỷ luật", "miễn nhiệm", "kiểm tra", "phối hợp", "báo cáo"))
        )
        if not target_year and not has_who and not is_standalone_candidate:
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
        is_sub_provincial = False
        sub_unit = ""
        for pat in office_patterns:
            if re.search(rf"(?<!\w){re.escape(pat)}(?!\w)", q):
                office = pat
                break

        # 1) Nhận diện chức vụ cấp xã/phường/thị trấn/quận/huyện/thị xã
        if not office:
            m_sub = re.search(
                r"\b((?:phó\s+)?(?:bí thư|chủ tịch)\s+"
                r"(?:(?:đảng ủy|ủy ban nhân dân|hội đồng nhân dân)\s+)?"
                r"(?:phường|xã|thị trấn|quận|huyện|thị xã|huyện ủy|quận ủy|thị ủy)\s+"
                r"[a-zà-ỹ0-9\s-]{2,60}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_sub:
                office = m_sub.group(1).strip()
                is_sub_provincial = True
                m_u = self._SUB_PROVINCIAL_UNIT_RE.search(office)
                if m_u:
                    sub_unit = f"{m_u.group(1)} {m_u.group(2)}".strip()

        # 2) Nhận diện chức vụ chuẩn (Bộ/Ban/Ủy ban/Tỉnh ủy/Thành ủy/UBND/HĐND/Công an/Sở/Tòa án/Viện kiểm sát/Quân khu...)
        if not office:
            m_dyn = re.search(
                r"\b((?:bộ trưởng|thứ trưởng|(?:phó\s+)?trưởng ban|(?:phó\s+)?chủ nhiệm|"
                r"(?:phó\s+)?bí thư|(?:phó\s+)?chủ tịch|(?:phó\s+)?giám đốc|"
                r"(?:phó\s+)?chánh án|(?:phó\s+)?viện trưởng|(?:phó\s+)?tổng giám đốc|"
                r"(?:phó\s+)?tư lệnh|(?:phó\s+)?chính ủy|(?:phó\s+)?chỉ huy trưởng|"
                r"(?:phó\s+)?chánh văn phòng|(?:phó\s+)?tổng cục trưởng|(?:phó\s+)?cục trưởng)\s+"
                r"(?:bộ|ủy ban|ban|tỉnh ủy|thành ủy|hội đồng nhân dân|sở|công an|"
                r"tòa án|viện kiểm sát|văn phòng|tổng cục|cục|quân khu|bộ chỉ huy|học viện|đại học|tập đoàn|tổng công ty)\s+"
                r"[a-zà-ỹ0-9,\s-]{2,65}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_dyn:
                office = m_dyn.group(1).strip()

        # 2b) Nhận diện "trưởng ban <tên ban>" / "phó trưởng ban <tên ban>" (không lặp 2 chữ 'ban')
        if not office:
            m_ban = re.search(
                r"\b((?:phó\s+)?trưởng ban\s+[a-zà-ỹ,\s-]{2,55}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_ban:
                office = m_ban.group(1).strip()

        # 3) Nhận diện cách hỏi rút gọn tự nhiên: "bí thư tỉnh Phú Thọ", "chủ tịch tỉnh Phú Thọ", "bộ trưởng Xây dựng", "bí thư Hà Nội"
        if not office:
            m_short = re.search(
                r"\b((?:phó\s+)?(?:bí thư|chủ tịch)\s+(?:tỉnh|thành phố)\s+[a-zà-ỹ\s]{2,40}?|"
                r"bộ trưởng\s+[a-zà-ỹ\s]{2,40}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_short:
                raw_off = m_short.group(1).strip()
                if re.match(r"^(?:phó\s+)?bí thư\s+tỉnh\s+", raw_off):
                    office = re.sub(r"^(phó\s+)?bí thư\s+tỉnh\s+", r"\1bí thư tỉnh ủy ", raw_off)
                elif re.match(r"^(?:phó\s+)?bí thư\s+thành phố\s+", raw_off):
                    office = re.sub(r"^(phó\s+)?bí thư\s+thành phố\s+", r"\1bí thư thành ủy ", raw_off)
                elif re.match(r"^(?:phó\s+)?chủ tịch\s+(tỉnh|thành phố)\s+", raw_off):
                    office = re.sub(r"^(phó\s+)?chủ tịch\s+(tỉnh|thành phố)\s+", r"\1chủ tịch ủy ban nhân dân \2 ", raw_off)
                elif raw_off.startswith("bộ trưởng ") and not raw_off.startswith("bộ trưởng bộ "):
                    office = "bộ trưởng bộ " + raw_off[len("bộ trưởng "):].strip()
                else:
                    office = raw_off

        if not office:
            m_loc = re.search(
                r"\b((?:phó\s+)?(?:bí thư|chủ tịch))\s+([a-zà-ỹ\s]{3,35}?)"
                r"(?=\s+(?:hiện tại|hiện nay|đương nhiệm|mới nhất|năm\s+20\d{2}|là ai|đang|bây giờ)|[?.!]|$)",
                q,
            )
            if m_loc:
                role_kw, loc_kw = m_loc.group(1).strip(), m_loc.group(2).strip()
                if f"tỉnh ủy {loc_kw}" in self.by_org_norm and "bí thư" in role_kw:
                    office = f"{role_kw} tỉnh ủy {loc_kw}"
                elif f"thành ủy {loc_kw}" in self.by_org_norm and "bí thư" in role_kw:
                    office = f"{role_kw} thành ủy {loc_kw}"
                elif f"ủy ban nhân dân tỉnh {loc_kw}" in self.by_org_norm and "chủ tịch" in role_kw:
                    office = f"{role_kw} ủy ban nhân dân tỉnh {loc_kw}"
                elif f"ủy ban nhân dân thành phố {loc_kw}" in self.by_org_norm and "chủ tịch" in role_kw:
                    office = f"{role_kw} ủy ban nhân dân thành phố {loc_kw}"

        if not office:
            return None

        # Với truy vấn chỉ gõ tên chức vụ (vd: "chủ tịch ủy ban nhân dân tỉnh kiên giang"), chỉ nhận diện
        # khi cụm chức vụ phủ gần trọn câu hỏi để không bắt nhầm các câu hỏi khác.
        if is_standalone_candidate:
            q_clean = re.sub(r"^(?:cho\s+(?:tôi|mình)\s+biết|tìm|tra\s+cứu|xem|thông\s+tin\s+(?:về\s+)?)\s*", "", q).strip(" ?!.·,;")
            if len(q_clean) > len(office) + 18:
                return None

        return {
            "office": office,
            "target_year": target_year or "current",
            "is_current": (target_year in ("", "current")),
            "is_sub_provincial": is_sub_provincial,
            "sub_unit": sub_unit,
        }

    def _resolve_temporal_officeholders(
        self,
        office: str,
        target_year: str = "current",
        sub_unit: str = "",
    ) -> list[dict[str, Any]]:
        """Kết hợp hồ sơ nhiệm kỳ (danh_sach_chuc_vu) + bằng chứng báo chí thực tế theo thời gian để xác định đúng người giữ chức."""
        office_norm = norm_text(office)
        office_core = re.sub(r"\s+chính phủ$", "", office_norm).strip() or office_norm
        # Nếu là cấp xã/phường/huyện có kèm tên tỉnh phía sau (vd: "bí thư phường phú mỹ thành phố hồ chí minh"),
        # tách thêm biến thể bỏ phần "tỉnh/thành phố ..." và thêm "đảng ủy / ủy ban nhân dân" để khớp chính xác hơn.
        office_variants = [office_core]
        if sub_unit:
            stripped_prov = re.sub(r"\s+(?:tỉnh|thành phố)\s+.+$", "", office_core).strip()
            if stripped_prov and stripped_prov not in office_variants:
                office_variants.append(stripped_prov)
            role_m = re.match(r"^((?:phó\s+)?(?:bí thư|chủ tịch))\s+", stripped_prov or office_core)
            if role_m:
                r_pref = role_m.group(1)
                if "bí thư" in r_pref:
                    office_variants.append(f"{r_pref} đảng ủy {sub_unit}")
                elif "chủ tịch" in r_pref:
                    office_variants.append(f"{r_pref} ủy ban nhân dân {sub_unit}")
        # Sinh các biến thể tên chức vụ tự nhiên tiếng Việt (vd: "giám đốc sở công an thanh hóa" <-> "giám đốc công an tỉnh thanh hóa",
        # "trưởng ban tổ chức trung ương" <-> "trưởng ban ban tổ chức trung ương", thêm/bớt "tỉnh"/"thành phố")
        m_sca = re.match(r"^((?:phó\s+)?giám đốc)\s+(?:sở\s+)?công an\s+(?:(tỉnh|thành phố)\s+)?(.+)$", office_core)
        if m_sca:
            r_p, kind_p, loc_p = m_sca.group(1), m_sca.group(2), m_sca.group(3).strip()
            if kind_p:
                office_variants.append(f"{r_p} công an {kind_p} {loc_p}")
            else:
                office_variants.append(f"{r_p} công an tỉnh {loc_p}")
                office_variants.append(f"{r_p} công an thành phố {loc_p}")
                office_variants.append(f"{r_p} công an {loc_p}")
        if not m_sca and office_core.startswith(("giám đốc sở ", "phó giám đốc sở ")):
            # Chèn đúng "tỉnh" / "thành phố" ngay trước tên địa phương khớp thật trong bare_location_reps
            for loc_k, _ in self._sorted_bare_locs:
                if loc_k.startswith(("tỉnh ", "thành phố ")):
                    continue
                if office_core.endswith(" " + loc_k) and not office_core.endswith((" tỉnh " + loc_k, " thành phố " + loc_k)):
                    pref_so = office_core[: -(len(loc_k) + 1)].strip()
                    office_variants.append(f"{pref_so} tỉnh {loc_k}")
                    office_variants.append(f"{pref_so} thành phố {loc_k}")
                    break
        m_tb = re.match(r"^((?:phó\s+)?trưởng ban)\s+(?!ban\s+)(.+)$", office_core)
        if m_tb:
            office_variants.append(f"{m_tb.group(1)} ban {m_tb.group(2)}")
        m_ta_vks = re.match(r"^((?:phó\s+)?(?:chánh án\s+tòa án nhân dân|viện trưởng\s+viện kiểm sát nhân dân))\s+(?!tỉnh\s+|thành phố\s+|tối cao)(.+)$", office_core)
        if m_ta_vks:
            office_variants.append(f"{m_ta_vks.group(1)} tỉnh {m_ta_vks.group(2)}")
            office_variants.append(f"{m_ta_vks.group(1)} thành phố {m_ta_vks.group(2)}")

        office_variants = list(dict.fromkeys(v for v in office_variants if v))
        primary_office = office_variants[0]
        want_deputy = primary_office.startswith(("phó ", "thứ trưởng"))

        office_ci = "".join(
            f"[{ch.lower()}{ch.upper()}]" if ch.isalpha() and ch.lower() != ch.upper() else re.escape(ch)
            for ch in primary_office
        )
        ev_pat = re.compile(
            rf"(?<!\w){office_ci}(?:\s+[Cc]hính\s+[Pp]hủ)?\s+"
            r"(?:(?:đồng\s+chí|ông|bà|Đại\s+tướng|Thượng\s+tướng|Trung\s+tướng)\s+)?"
            r"([A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3})",
            re.UNICODE,
        )
        neg_prefix_re = re.compile(
            r"(?:nguyên|cựu|quyền|văn\s+phòng|trợ\s+lý|thư\s+ký)\s*$"
            if want_deputy
            else r"(?:nguyên|cựu|phó|quyền|văn\s+phòng|trợ\s+lý|thư\s+ký)\s*$",
            re.IGNORECASE,
        )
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
                    txt_low = txt.lower()
                    if not txt or not any(ov in txt_low for ov in office_variants):
                        continue
                    if sub_unit and sub_unit not in txt_low:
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
                                "extra": f"{primary_office.title()} {ent['name']}",
                            })

        # 2) Quét hồ sơ chức vụ (danh_sach_chuc_vu) — chỉ khớp phần chức danh chính, không khớp 'Văn phòng Chủ tịch nước'
        candidates: dict[str, dict[str, Any]] = {}
        skip_prefixes = ("nguyên ", "cựu ", "quyền ", "trợ lý", "thư ký") if want_deputy else ("phó ", "cấp phó", "thứ trưởng", "nguyên ", "cựu ", "quyền ", "trợ lý", "thư ký")
        for pid, p in self.person_props.items():
            raw_hist = p.get("danh_sach_chuc_vu") or ""
            in_news = pid in news_hits
            prof_active = False
            prof_matched = False
            prof_start = ""
            prof_end = ""
            prof_end_cmp = "0000-00-00"
            raw_hist_n = norm_text(raw_hist)
            raw_hist_flat = raw_hist_n.replace(" · ", " ")
            if raw_hist and any(ov in raw_hist_n or ov in raw_hist_flat for ov in office_variants):
                for item in raw_hist.split(" | "):
                    item_n = norm_text(item)
                    role_part = item_n.split(" · ", 1)[0].strip()
                    if any(f"văn phòng {ov}" in item_n for ov in office_variants):
                        continue
                    item_flat = re.sub(r"\s*\(.*$", "", item_n.replace(" · ", " "))
                    if sub_unit and sub_unit not in item_flat:
                        continue
                    if not any(ov in role_part or item_flat.startswith(ov) for ov in office_variants):
                        continue
                    if role_part.startswith(skip_prefixes):
                        continue
                    prof_matched = True
                    m_rng = re.search(r"\((\d{4}(?:-\d{2}(?:-\d{2})?)?)[–-](\d{4}(?:-\d{2}(?:-\d{2})?)?|nay)\)", item)
                    if m_rng:
                        s_dt, e_dt = m_rng.group(1), m_rng.group(2)
                        s_c = s_dt if len(s_dt) == 10 else (f"{s_dt}-01" if len(s_dt) == 7 else f"{s_dt}-01-01")
                        e_c = "9999-12-31" if e_dt == "nay" else (e_dt if len(e_dt) == 10 else (f"{e_dt}-28" if len(e_dt) == 7 else f"{e_dt}-12-31"))
                        if s_c <= t_cmp <= e_c:
                            prof_active = True
                            prof_start, prof_end, prof_end_cmp = s_dt, e_dt, e_c
                        elif not prof_active and (e_c > prof_end_cmp or (e_c == prof_end_cmp and s_c > prof_start)):
                            prof_start, prof_end, prof_end_cmp = s_dt, e_dt, e_c
                    elif "–nay)" in item or "-nay)" in item:
                        prof_active = True
                        prof_end = "nay"
                        prof_end_cmp = "9999-12-31"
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
                    "prof_end_cmp": prof_end_cmp,
                    "evidences": nh["evidences"],
                }

        ranked = sorted(
            candidates.values(),
            key=lambda x: (
                1 if x["prof_active"] else 0,
                x.get("prof_end_cmp") or "0000-00-00",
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
        # Đời sống / giải trí / thời tiết / du lịch / tài chính cá nhân không liên quan
        r"\b(?:thời\s+tiết|nhiệt\s+độ\s+hôm\s+nay|mấy\s+giờ\s+rồi|hôm\s+nay\s+là\s+thứ\s+mấy|"
        r"du\s+lịch|lịch\s+trình\s+du\s+lịch|khách\s+sạn|vé\s+máy\s+bay|tour\s+du\s+lịch|đi\s+phượt|"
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

    def _parse_event_filter_query(
        self,
        question: str,
        anchors: list[dict],
        rel_hints: list[str],
    ) -> dict[str, Any] | None:
        """Nhận diện câu hỏi lọc sự kiện theo loại quan hệ và/hoặc mốc thời gian (VD: 'các sự kiện bổ nhiệm trong tháng 12/2026')."""
        q = norm_text(question)
        if any(kw in q for kw in self._GLOBAL_KWS):
            return None
        if any(k in q for k in ("mối liên hệ", "quan hệ giữa", "đường đi", "kết nối giữa")):
            return None

        date_prefix = ""
        date_label = ""
        m_dmy = re.search(r"(?:ngày\s+)?(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b", q)
        m_iso = re.search(r"\b(20\d{2})-(\d{2})(?:-(\d{2}))?\b", q)
        m_my = re.search(r"(?:tháng\s+)?(\d{1,2})\s*(?:[/\-]|năm\s+)(20\d{2})\b", q)
        m_y = re.search(r"\bnăm\s+(20\d{2})\b", q)
        if m_dmy:
            dd, mm, yy = int(m_dmy.group(1)), int(m_dmy.group(2)), m_dmy.group(3)
            if 1 <= mm <= 12 and 1 <= dd <= 31:
                date_prefix = f"{yy}-{mm:02d}-{dd:02d}"
                date_label = f"ngày {dd:02d}/{mm:02d}/{yy}"
        elif m_iso:
            yy, mm, dd = m_iso.group(1), m_iso.group(2), m_iso.group(3)
            date_prefix = f"{yy}-{mm}-{dd}" if dd else f"{yy}-{mm}"
            date_label = f"ngày {dd}/{mm}/{yy}" if dd else f"tháng {int(mm)}/{yy}"
        elif m_my:
            mm, yy = int(m_my.group(1)), m_my.group(2)
            if 1 <= mm <= 12:
                date_prefix = f"{yy}-{mm:02d}"
                date_label = f"tháng {mm}/{yy}"
        elif m_y:
            yy = m_y.group(1)
            date_prefix = yy
            date_label = f"năm {yy}"

        lexical_anchors = [a for a in anchors if not str(a.get("match_method", "")).startswith("vector(")]
        asks_events = bool(re.search(
            r"\b(sự kiện|quyết định|danh sách|các vụ|những vụ|có những|ai được|ai bị|những ai|gần đây|mới nhất)\b",
            q,
        ))

        if not lexical_anchors:
            if date_prefix or (rel_hints and asks_events):
                return {
                    "date_prefix": date_prefix,
                    "date_label": date_label,
                    "rel_hints": list(rel_hints),
                    "anchor_ids": [],
                }
            return None

        # Có 1 thực thể neo cụ thể + lọc theo tháng/ngày/năm (VD: "các sự kiện bổ nhiệm của Phạm Minh Chính trong tháng 11/2026")
        if len(lexical_anchors) == 1 and date_prefix and (asks_events or rel_hints):
            return {
                "date_prefix": date_prefix,
                "date_label": date_label,
                "rel_hints": list(rel_hints),
                "anchor_ids": [lexical_anchors[0]["id"]],
            }
        return None

    @staticmethod
    def _is_single_person_career_query(question: str, anchors: list[dict]) -> bool:
        """Nhận diện câu hỏi về chức vụ/lịch sử nhiệm kỳ của 1 nhân vật cụ thể (không phải truy vấn đường đi giữa 2 thực thể)."""
        exact_persons = [a for a in anchors if a.get("match_method") == "exact_person"]
        if len(exact_persons) != 1:
            return False
        q = norm_text(question)
        pair_cues = ("giữa ", "mối liên hệ", "đường đi", "liên kết", "kết nối", "quan hệ ", "cùng tham dự", "phối hợp với")
        if any(k in q for k in pair_cues):
            return False
        career_cues = (
            "giữ chức", "chức vụ", "còn là", "giai đoạn nào", "thời gian nào",
            "từ khi nào", "từ năm nào", "trước khi làm", "trước khi giữ", "đã thôi",
            "nhiệm kỳ", "làm chánh án", "làm bộ trưởng", "làm chủ tịch", "làm bí thư", "làm thủ tướng",
        )
        return any(k in q for k in career_cues)

    def classify_intent(self, question: str, anchors: list[dict], rel_hints: list[str] | None = None) -> str:
        rel_list = rel_hints or []
        if self.is_out_of_scope(question, anchors, rel_list):
            return "out_of_scope"
        if self._find_missing_pair_entities(question, anchors):
            return "missing_entity"
        asks_who = bool(re.search(r"(?<!\w)(ai là|là ai|ai đang|ai giữ|người nào|ai được)(?!\w)", norm_text(question)))
        names_person = any(a.get("match_method") == "exact_person" for a in anchors)
        if self._parse_temporal_office_query(question) is not None and (asks_who or not names_person):
            return "temporal_factoid"
        if self._is_single_person_career_query(question, anchors) and not asks_who:
            return "multi_hop_chain"
        if self._parse_event_filter_query(question, anchors, rel_list) is not None:
            return "event_filter"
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
            raw_url = str(p.get("source") or p.get("url") or "")
            edge_url = raw_url if raw_url.startswith("http") else ""
            if not edge_url:
                for ev_it in (p.get("events") or []):
                    cand_u = str(ev_it.get("source") or ev_it.get("url") or "")
                    if cand_u.startswith("http"):
                        edge_url = cand_u
                        break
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
                "url": edge_url,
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
            ranked = self._resolve_temporal_officeholders(
                tq["office"],
                tq["target_year"],
                sub_unit=tq.get("sub_unit", ""),
            )
            cypher_used.append(
                f"MATCH (p:Person) WHERE toLower(p.danh_sach_chuc_vu) CONTAINS '{tq['office']}' "
                "RETURN p.id, p.name, p.chuc_vu, p.danh_sach_chuc_vu ORDER BY p.pagerank DESC LIMIT 10"
            )
            if ranked:
                top = ranked[0]
                tp = top["person"]
                self._add_node(nodes_map, tp["id"], hop=0)
                anchors[:] = [{**tp, "matched_text": tq["office"], "match_method": f"temporal_office({tq['target_year']})"}]
                if top.get("prof_active"):
                    term_txt = f"đương nhiệm từ `{top['prof_start']}`" if top.get("prof_start") else "đương nhiệm theo hồ sơ"
                    step_items = [
                        f"**{tp['name']}** — giữ chức *{tq['office']}* ({term_txt}"
                        + (f", ghi nhận gần nhất trên báo: `{top['latest_date']}`" if top.get("latest_date") else "")
                        + ")."
                    ]
                else:
                    term_rng = f"{top.get('prof_start') or '?'}–{top.get('prof_end') or '?'}"
                    step_items = [
                        f"Chưa có dữ liệu đương nhiệm cho *{tq['office']}*; người giữ chức gần nhất được ghi nhận là **{tp['name']}** (nhiệm kỳ `{term_rng}`)."
                    ]
                for ev in top["evidences"][:3]:
                    push_evidence(ev["event_type"], ev["date"], ev["text"], ev["url"], extra=ev["extra"])

                # Chỉ hiển thị đúng 1 chủ thể chính (Hop 0) và các mối quan hệ cấp 1 trực tiếp của chủ thể đó,
                # không tự ý thêm nút rời rạc không liên quan của các ứng viên khác.
                for r in self.adj_edges.get(tp["id"], [])[:6]:
                    other = r["dst"] if r["src"] == tp["id"] else r["src"]
                    self._add_node(nodes_map, other, hop=1)
                    self._add_edge(edges_map, r["src"], r["dst"], r["rel"], hop=1, props=r)

                reasoning_steps.append({
                    "hop": 1,
                    "title": f"Tra cứu chức vụ ({tq['office'].title()} — mốc: {'hiện tại đến ' + (self.max_corpus_date or 'mới nhất') if tq['is_current'] else 'năm ' + tq['target_year']})",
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

        # --- CASE 0B: Lọc sự kiện toàn đồ thị theo loại quan hệ và/hoặc mốc thời gian ---
        if mode == "event_filter":
            nodes_map.clear()
            ef = self._parse_event_filter_query(question, anchors, rel_hints) or {
                "date_prefix": "",
                "date_label": "",
                "rel_hints": list(rel_hints),
                "anchor_ids": [],
            }
            date_prefix = ef["date_prefix"]
            ef_rels = set(ef["rel_hints"])
            ef_anchor_ids = set(ef["anchor_ids"])
            today_iso = time.strftime("%Y-%m-%d")

            where_bits = []
            if ef_rels:
                where_bits.append(f"type(r) IN {sorted(ef_rels)}")
            if date_prefix:
                where_bits.append(f"r.event_date STARTS WITH '{date_prefix}'")
            if ef_anchor_ids:
                where_bits.append(f"(a.id IN {sorted(ef_anchor_ids)} OR b.id IN {sorted(ef_anchor_ids)})")
            cypher_used.append(
                "MATCH (a:Person)-[r]->(b:Person)"
                + (f" WHERE {' AND '.join(where_bits)}" if where_bits else "")
                + " RETURN a, r, b ORDER BY r.event_date DESC LIMIT 12"
            )

            seen_edge_keys: set[tuple[str, str, str]] = set()
            matched_events: list[tuple[str, int, int, dict, dict]] = []
            seen_ev_sig: set[tuple[str, str, str, str, str]] = set()

            edge_sources = (
                [self.adj_edges.get(aid, []) for aid in ef_anchor_ids]
                if ef_anchor_ids
                else list(self.adj_edges.values())
            )
            for elist in edge_sources:
                for e in elist:
                    ek = (e["src"], e["rel"], e["dst"])
                    if ek in seen_edge_keys:
                        continue
                    seen_edge_keys.add(ek)
                    if ef_rels and e["rel"] not in ef_rels:
                        continue
                    for ev in (e.get("events") or []):
                        dt = (ev.get("date") or ev.get("event_date") or "")[:10]
                        if dt and dt > today_iso:
                            continue
                        if date_prefix and not dt.startswith(date_prefix):
                            continue
                        ev_txt = (ev.get("evidence") or "").strip()
                        ev_url = str(ev.get("source") or ev.get("url") or "")
                        sig = (e["src"], e["rel"], e["dst"], dt, ev_txt[:80])
                        if sig in seen_ev_sig:
                            continue
                        seen_ev_sig.add(sig)
                        matched_events.append((
                            dt or "0000-00-00",
                            1 if ev_txt else 0,
                            1 if ev_url.startswith("http") else 0,
                            e,
                            ev,
                        ))

            matched_events.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            top_matches = matched_events[:12]

            step_items: list[str] = []
            for dt, _, _, e, ev in top_matches:
                s_id, d_id = e["src"], e["dst"]
                self._add_node(nodes_map, s_id, hop=0)
                self._add_node(nodes_map, d_id, hop=1)
                ev_props = {
                    **e,
                    "event_date": dt if dt != "0000-00-00" else "",
                    "evidence": ev.get("evidence") or e.get("evidence") or "",
                    "source": ev.get("source") or ev.get("url") or e.get("source") or "",
                    "org_name": ev.get("org_name") or e.get("org_name") or "",
                    "role": ev.get("role") or e.get("role") or "",
                }
                self._add_edge(edges_map, s_id, d_id, e["rel"], hop=1, props=ev_props)
                sname = self.by_id[s_id]["name"]
                dname = self.by_id[d_id]["name"]
                rel_vi = REL_VI.get(e["rel"], e["rel"])
                arrow = "→" if e.get("directed", True) else "↔"
                ctx_tag = ev_props.get("org_name") or ev_props.get("role") or ""
                dt_show = dt if dt != "0000-00-00" else ""
                step_items.append(
                    f"**{sname}** —[{rel_vi}"
                    + (f" · {ctx_tag}" if ctx_tag else "")
                    + f"]{arrow} **{dname}**"
                    + (f" ({dt_show})" if dt_show else "")
                )
                if ev_props.get("evidence"):
                    push_evidence(e["rel"], dt_show, ev_props["evidence"], ev_props["source"], extra=ctx_tag)

            if step_items:
                title_bits = []
                if ef_rels:
                    title_bits.append(", ".join(REL_VI.get(r, r) for r in ef["rel_hints"]))
                if ef["date_label"]:
                    title_bits.append(ef["date_label"])
                reasoning_steps.append({
                    "hop": 1,
                    "title": f"Lọc sự kiện trên đồ thị ({' · '.join(title_bits) or 'mới nhất'}) — {len(matched_events)} sự kiện",
                    "items": list(dict.fromkeys(step_items))[:10],
                })

            return {
                "nodes": list(nodes_map.values()),
                "edges": list(edges_map.values()),
                "cypher_queries": cypher_used,
                "reasoning_steps": reasoning_steps,
                "evidences": evidences[:10],
                "slm_cypher_rows": [],
                "neo4j_executed": bool(self.neo4j_online),
                "event_filter": ef,
                "event_filter_total": len(matched_events),
            }

        _HIGH_SIGNAL_RELS = {
            "CHI_DAO", "BO_NHIEM", "DIEU_DONG", "KY_LUAT", "MIEN_NHIEM",
            "CHU_TRI", "PHOI_HOP", "LAM_VIEC_VOI", "KIEM_TRA",
            "BAO_CAO_DE_XUAT", "TIEP_GAP_MAT", "LANH_DAO_TRUC_TIEP", "KE_NHIEM",
        }
        _WEAK_RELS = {"DONG_HUONG", "CUNG_DIA_PHUONG", "THAM_DU_CUNG"}

        def _edge_quality(edge: dict, pref_rels: list[str] | set[str] | None = None) -> float:
            rel = edge.get("rel", "")
            score = 0.0
            if pref_rels and rel in pref_rels:
                score += 6.0
            if rel in _HIGH_SIGNAL_RELS:
                score += 3.0
            elif rel in _WEAK_RELS:
                score += 0.4
            else:
                score += 1.5
            if edge.get("evidence"):
                score += 2.5
            score += min(float(edge.get("weight") or 1), 6.0) * 0.35
            return score

        best_path_edges: list[dict] = []

        # --- CASE 1: Multi-hop Pair giữa 2 Person ---
        if mode == "multi_hop_pair" and len(anchors) >= 2:
            a_id, b_id = anchors[0]["id"], anchors[1]["id"]
            cypher_used.append(
                f"MATCH (a:Person {{id: '{a_id}'}}), (b:Person {{id: '{b_id}'}}) MATCH p = allShortestPaths((a)-[*1..3]-(b)) RETURN p LIMIT 8"
            )
            hop_items_by_depth: dict[int, list[str]] = defaultdict(list)
            try:
                all_sp: list[list[str]] = []
                for p in nx.all_shortest_paths(self.U_mem, a_id, b_id):
                    if len(p) - 1 > 3:
                        break
                    all_sp.append(p)
                    if len(all_sp) >= 40:
                        break
            except Exception:
                all_sp = []

            # Xếp hạng các đường đi ngắn nhất theo chất lượng cạnh (ưu tiên sự kiện có bằng chứng & đúng gợi ý quan hệ)
            scored_paths: list[tuple[float, list[str]]] = []
            for pnodes in all_sp:
                p_score = 0.0
                for idx in range(len(pnodes) - 1):
                    u, v = pnodes[idx], pnodes[idx + 1]
                    cands = self.pair_edges_mem.get((u, v), [])
                    p_score += max((_edge_quality(e, rel_hints) for e in cands), default=0.0)
                scored_paths.append((p_score, pnodes))
            scored_paths.sort(key=lambda x: x[0], reverse=True)
            raw_paths = [p for _, p in scored_paths[:4]]

            for p_idx, pnodes in enumerate(raw_paths):
                for idx, pid in enumerate(pnodes):
                    self._add_node(nodes_map, pid, hop=0 if idx in (0, len(pnodes) - 1) else idx)
                is_direct_pair = len(pnodes) == 2
                for idx in range(len(pnodes) - 1):
                    u, v = pnodes[idx], pnodes[idx + 1]
                    all_pair_e = sorted(
                        self.pair_edges_mem.get((u, v), []),
                        key=lambda e: _edge_quality(e, rel_hints),
                        reverse=True,
                    )
                    cand_edges = all_pair_e[:3] if is_direct_pair else all_pair_e[:2]
                    if is_direct_pair:
                        for st_e in all_pair_e:
                            if st_e["rel"] in ("LANH_DAO_TRUC_TIEP", "CAP_PHO", "KE_NHIEM") and st_e not in cand_edges:
                                cand_edges.append(st_e)
                                break
                    for e_idx, er in enumerate(cand_edges):
                        self._add_edge(edges_map, er["src"], er["dst"], er["rel"], hop=idx + 1, props=er)
                        if p_idx == 0 and (e_idx == 0 or (is_direct_pair and er["rel"] in ("LANH_DAO_TRUC_TIEP", "CAP_PHO", "KE_NHIEM"))):
                            e_obj_added = edges_map[(er["src"], er["rel"], er["dst"])]
                            if e_obj_added not in best_path_edges:
                                best_path_edges.append(e_obj_added)
                        sname = self.by_id[er["src"]]["name"]
                        dname = self.by_id[er["dst"]]["name"]
                        rel_vi = REL_VI.get(er["rel"], er["rel"])
                        arrow = "→" if er.get("directed", True) else "↔"
                        ctx_tag = er.get("org_name") or er.get("role") or er.get("province") or ""
                        dt = er.get("event_date") or er.get("date") or ""
                        hop_items_by_depth[idx + 1].append(
                            f"**{sname}** —[{rel_vi}"
                            + (f" · {ctx_tag}" if ctx_tag else "")
                            + f"]{arrow} **{dname}**"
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
            anchor_set = set(anchor_ids)
            q_low = norm_text(question)

            # Tách gợi ý quan hệ cho Hop 1 và Hop 2 khi câu hỏi có cấu trúc 2 vế (VD: "nhận chỉ đạo từ X và ... phối hợp với ...")
            is_two_clause = bool(re.search(r"\b(và|rồi|sau đó|từ đó|cơ quan đó|đơn vị đó|những người đó|các cơ quan đó)\b", q_low))
            if is_two_clause and len(rel_hints) >= 2:
                hop1_rels = [rel_hints[0]]
                hop2_rels = rel_hints[1:]
            else:
                hop1_rels = list(rel_hints)
                hop2_rels = list(rel_hints)

            prefer_outgoing = bool(
                any(r in hop1_rels for r in ("CHI_DAO", "BO_NHIEM", "DIEU_DONG", "KY_LUAT", "KIEM_TRA", "MIEN_NHIEM"))
                and not re.search(r"\bai\s+(?:đã\s+)?(?:bổ nhiệm|chỉ đạo|điều động|kỷ luật|miễn nhiệm)\b", q_low)
            )

            cypher_used.append(
                f"MATCH (a:Person)-[r]-(b:Person) WHERE a.id IN {anchor_ids} "
                + (f"AND type(r) IN {hop1_rels} " if hop1_rels else "")
                + "RETURN a, r, b ORDER BY r.weight DESC LIMIT 12"
            )
            seen_h1_keys: set[tuple[str, str, str]] = set()
            all_h1: list[dict] = []
            for aid in anchor_ids:
                for e in self.adj_edges.get(aid, []):
                    k = (e["src"], e["rel"], e["dst"])
                    if k not in seen_h1_keys:
                        seen_h1_keys.add(k)
                        all_h1.append(e)

            def _h1_score(e: dict) -> float:
                sc = _edge_quality(e, hop1_rels)
                if prefer_outgoing and e.get("directed", True) and e["src"] in anchor_set:
                    sc += 3.5
                return sc

            all_h1.sort(key=_h1_score, reverse=True)
            hop1_rows = [e for e in all_h1 if not hop1_rels or e["rel"] in hop1_rels][:12]
            if not hop1_rows and rel_hints:
                hop1_rows = [e for e in all_h1 if e["rel"] in rel_hints][:12]
            if not hop1_rows:
                hop1_rows = all_h1[:12]

            cur_role_str = self._current_role_summary(a)
            hop1_items = [
                f"Hồ sơ nút neo: **{a['name']}** — Chức vụ: *{cur_role_str or 'Lãnh đạo'}* · Cơ quan: *{a.get('co_quan') or 'TW'}*"
            ]
            hop1_ids: list[str] = []
            for r in hop1_rows:
                if r["src"] in anchor_set and r["dst"] not in anchor_set:
                    bid = r["dst"]
                elif r["dst"] in anchor_set and r["src"] not in anchor_set:
                    bid = r["src"]
                else:
                    bid = r["dst"] if r["src"] == a_id else r["src"]
                self._add_node(nodes_map, bid, hop=1)
                self._add_edge(edges_map, r["src"], r["dst"], r["rel"], hop=1, props=r)
                if bid not in anchor_set and bid not in hop1_ids:
                    hop1_ids.append(bid)
                sname = self.by_id[r["src"]]["name"]
                dname = self.by_id[r["dst"]]["name"]
                rel_vi = REL_VI.get(r["rel"], r["rel"])
                arrow = "→" if r.get("directed", True) else "↔"
                ctx_tag = r.get("org_name") or r.get("role") or r.get("province") or ""
                dt = r.get("event_date") or r.get("date") or ""
                hop1_items.append(
                    f"**{sname}** —[{rel_vi}"
                    + (f" · {ctx_tag}" if ctx_tag else "")
                    + f"]{arrow} **{dname}**"
                    + (f" ({dt})" if dt else "")
                )
                if r.get("evidence"):
                    extra_bits = [x for x in (ctx_tag, r.get("action_content"), r.get("legal_doc"), r.get("penalty_form")) if x]
                    push_evidence(r["rel"], dt, r["evidence"], r.get("source", ""), extra=" · ".join(extra_bits))

            reasoning_steps.append({
                "hop": 1,
                "title": "Hop 1 — Quan hệ & Sự kiện trực tiếp (Person ↔ Person)",
                "items": list(dict.fromkeys(hop1_items))[:8],
            })

            # Hop 2: Chỉ mở rộng láng giềng bậc 2 khi câu hỏi thực sự hỏi chuỗi 2 bước / bắc cầu
            # (VD: "nhận chỉ đạo từ X và các cơ quan đó phối hợp với đơn vị nào?").
            # Khi tra cứu đơn giản 1 nhân vật/chức vụ, chỉ trả về quan hệ cấp 1 của chủ thể chính;
            # người dùng bấm vào nút bất kỳ trên đồ thị để mở rộng thêm liên kết của nút đó.
            wants_hop2 = bool(
                (is_two_clause and len(rel_hints) >= 2)
                or re.search(
                    r"\b(cơ quan đó|đơn vị đó|những người đó|các cơ quan đó|và họ|bắc cầu|gián tiếp|2 bước|hai bước|multi-hop|lan tỏa)\b",
                    q_low,
                )
            )
            if hop1_ids and wants_hop2:
                cypher_used.append(
                    f"MATCH (a:Person)-[r1]-(m:Person)-[r2]-(t:Person) WHERE a.id IN {anchor_ids} "
                    + (f"AND type(r2) IN {hop2_rels} " if hop2_rels else "")
                    + "RETURN m, r2, t ORDER BY r2.weight DESC LIMIT 10"
                )
                allowed_h2 = {
                    "CHI_DAO", "BO_NHIEM", "DIEU_DONG", "KY_LUAT", "CHU_TRI",
                    "PHOI_HOP", "LAM_VIEC_VOI", "LANH_DAO_TRUC_TIEP", "KE_NHIEM",
                    "CUNG_CO_QUAN", "KIEM_TRA", "BAO_CAO_DE_XUAT",
                }
                hop1_set = set(hop1_ids)
                h2_candidates: list[tuple[float, str, str, dict]] = []
                seen_h2: set[tuple[str, str, str]] = set()
                for mid in hop1_ids[:8]:
                    for r2 in self.adj_edges.get(mid, []):
                        tid = r2["dst"] if r2["src"] == mid else r2["src"]
                        if tid in anchor_set or tid in hop1_set:
                            continue
                        if r2["rel"] not in allowed_h2 and r2["rel"] not in hop2_rels:
                            continue
                        k2 = (r2["src"], r2["rel"], r2["dst"])
                        if k2 in seen_h2:
                            continue
                        seen_h2.add(k2)
                        h2_candidates.append((_edge_quality(r2, hop2_rels), mid, tid, r2))

                h2_candidates.sort(key=lambda x: x[0], reverse=True)
                hop2_items = []
                for _, mid, tid, r2 in h2_candidates[:10]:
                    self._add_node(nodes_map, tid, hop=2)
                    self._add_edge(edges_map, r2["src"], r2["dst"], r2["rel"], hop=2, props=r2)
                    sname = self.by_id[r2["src"]]["name"]
                    dname = self.by_id[r2["dst"]]["name"]
                    mname = self.by_id[mid]["name"]
                    rel_vi2 = REL_VI.get(r2["rel"], r2["rel"])
                    arrow2 = "→" if r2.get("directed", True) else "↔"
                    ctx_tag = r2.get("org_name") or r2.get("role") or ""
                    dt = r2.get("event_date") or r2.get("date") or ""
                    hop2_items.append(
                        f"Qua **{mname}**: **{sname}** —[{rel_vi2}"
                        + (f" · {ctx_tag}" if ctx_tag else "")
                        + f"]{arrow2} **{dname}**"
                        + (f" ({dt})" if dt else "")
                    )
                    if r2.get("evidence"):
                        push_evidence(r2["rel"], dt, r2["evidence"], r2.get("source", ""), extra=ctx_tag)
                if hop2_items:
                    reasoning_steps.append({
                        "hop": 2,
                        "title": "Hop 2 — Liên kết bắc cầu qua Chính trị gia trung gian",
                        "items": list(dict.fromkeys(hop2_items))[:7],
                    })

        # --- CASE 3: Global Search trên các Cộng đồng Person HOẶC Truy vấn Chủ đề Ngữ nghĩa (Unanchored Semantic Event Topic) ---
        else:
            q_low_g = norm_text(question)
            asks_community_or_sna = any(kw in q_low_g for kw in self._GLOBAL_KWS)
            sem_ev_hits = (
                self._vector_search_events(question, k=6)
                if (not asks_community_or_sna and self.col_events is not None)
                else []
            )
            if sem_ev_hits and sem_ev_hits[0]["score"] >= 0.42:
                cypher_used.append(
                    "CALL vector.queryEvents($question, 6) YIELD agent_id, target_id, rel "
                    "MATCH (a:Person {id: agent_id})-[r]-(b:Person {id: target_id}) RETURN a, r, b LIMIT 10"
                )
                sem_items: list[str] = []
                for idx_ev, ve in enumerate(sem_ev_hits[:5]):
                    if ve["score"] < 0.38 and idx_ev >= 2:
                        break
                    ag_id = str(ve.get("agent_id") or "")
                    tg_id = str(ve.get("target_id") or "")
                    hop_lvl = 0 if idx_ev == 0 else 1
                    if ag_id in self.by_id:
                        self._add_node(nodes_map, ag_id, hop=hop_lvl)
                    if tg_id in self.by_id:
                        self._add_node(nodes_map, tg_id, hop=hop_lvl if idx_ev == 0 else 1)
                    if ag_id in self.by_id and tg_id in self.by_id and ag_id != tg_id:
                        cands_e = self.pair_edges_mem.get((ag_id, tg_id), [])
                        ev_rel = str(ve.get("event_type") or "SU_KIEN")
                        best_e = next((ce for ce in cands_e if ce["rel"] == ev_rel), cands_e[0] if cands_e else None)
                        if best_e is not None:
                            self._add_edge(edges_map, best_e["src"], best_e["dst"], best_e["rel"], hop=1, props=best_e)
                        ag_nm = self.by_id[ag_id]["name"]
                        tg_nm = self.by_id[tg_id]["name"]
                        rel_vi = REL_VI.get(ev_rel, ev_rel)
                        dt_v = str(ve.get("event_date") or "")[:10]
                        sem_items.append(
                            f"**{ag_nm}** —[{rel_vi}]→ **{tg_nm}**"
                            + (f" ({dt_v})" if dt_v else "")
                        )
                    push_evidence(
                        ve.get("event_type", "SU_KIEN"),
                        str(ve.get("event_date") or "")[:10],
                        ve.get("evidence") or ve.get("document", ""),
                        ve.get("url", ""),
                        extra=f"{ve.get('agent_name','')} → {ve.get('target_name','')}",
                    )
                if sem_items:
                    reasoning_steps.append({
                        "hop": 1,
                        "title": "Semantic Event-to-Graph Retrieval — Sự kiện & Lãnh đạo liên quan trực tiếp",
                        "items": list(dict.fromkeys(sem_items))[:6],
                    })
            else:
                if re.search(r"lớn nhất|quy mô|đông nhất|nhiều (?:nút|người|thành viên) nhất|lớn", q_low_g):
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
            "best_path_edges": best_path_edges,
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
                if top.get("prof_active"):
                    lines.append(
                        f"Người giữ chức **{office_lbl}** là **{tp['name']}** "
                        + (f"(ghi nhận gần nhất **{top['latest_date']}**)." if top.get("latest_date") else "(theo hồ sơ đương nhiệm).")
                    )
                else:
                    term_rng = f"{top.get('prof_start') or '?'}–{top.get('prof_end') or '?'}"
                    lines.append(
                        f"Chưa có dữ liệu người đương nhiệm chức **{office_lbl}** trong đồ thị; "
                        f"người giữ chức gần nhất được ghi nhận là **{tp['name']}** (giai đoạn **{term_rng}**)."
                    )
            else:
                lines.append(f"### {office_lbl}")
                lines.append("")
                if tq.get("is_sub_provincial"):
                    lines.append(
                        f"Chưa có dữ liệu về chức vụ **{office_lbl}** trong đồ thị hiện tại.\n\n"
                        "- Dữ liệu đồ thị hiện chủ yếu tổng hợp lãnh đạo cấp **Trung ương** và **cấp Tỉnh/Thành phố** "
                        "(từ Wikipedia và báo chí chính thống), chưa bao phủ đầy đủ lãnh đạo cấp **xã/phường/quận/huyện**."
                    )
                else:
                    lines.append(f"Chưa đủ dữ liệu xác thực cho chức vụ **{office_lbl}** trong đồ thị hiện tại.")
                return "\n".join(lines)
        elif mode == "multi_hop_pair" and len(anchors) >= 2:
            a0, a1 = anchors[0]["name"], anchors[1]["name"]
            anchor_ids = {anchors[0]["id"], anchors[1]["id"]}
            best_edges = ret.get("best_path_edges") or ret["edges"][:4]
            bridges = []
            for e in best_edges:
                for nid, nm in ((e["source"], e["source_name"]), (e["target"], e["target_name"])):
                    if nid not in anchor_ids and nm not in bridges:
                        bridges.append(nm)
            if not bridges:
                bridges = [n["name"] for n in ret["nodes"] if n["id"] not in anchor_ids]
            if not ret["edges"]:
                lines.append(f"Chưa tìm thấy liên kết trực tiếp trong 3 bước giữa **{a0}** và **{a1}**.")
            elif bridges:
                lines.append(f"**{a0}** và **{a1}** kết nối gián tiếp ({len(best_edges)} bước) qua **{', '.join(bridges[:3])}**:")
                for idx, e in enumerate(best_edges, 1):
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    dt = f" ({e['date']})" if e.get("date") else ""
                    lines.append(f"- **Bước {idx}:** **{e['source_name']}** {rel_vi} **{e['target_name']}**{dt}.")
            else:
                lines.append(f"**{a0}** và **{a1}** có liên kết trực tiếp:")
                for e in best_edges[:4]:
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    role_bit = f" ({e['role']})" if e.get("role") else ""
                    dt = f" ({e['date']})" if e.get("date") else ""
                    lines.append(f"- **{e['source_name']}** {rel_vi}{role_bit} **{e['target_name']}**{dt}.")
            return "\n".join(lines)
        elif mode == "event_filter":
            ef = ret.get("event_filter") or {}
            total_ev = ret.get("event_filter_total", 0)
            rel_txt = ", ".join(REL_VI.get(r, r) for r in (ef.get("rel_hints") or []))
            date_txt = ef.get("date_label") or ""
            scope_txt = " ".join(x for x in (rel_txt, f"trong {date_txt}" if date_txt else "") if x).strip() or "phù hợp"
            if total_ev == 0:
                max_dt_note = f" (dữ liệu hiện cập nhật đến **{self.max_corpus_date}**)" if self.max_corpus_date else ""
                return f"Chưa ghi nhận sự kiện **{scope_txt}** nào trong dữ liệu đồ thị hiện tại{max_dt_note}."
            lines.append(f"**Các sự kiện {scope_txt} ({total_ev} ghi nhận):**")
        elif mode == "global_summary":
            lines.append("**Tổng hợp toàn mạng:**")
        elif anchors:
            a = anchors[0]
            short_role = self._current_role_summary(a)
            lines.append(f"**{a['name']}**" + (f" ({short_role})" if short_role else "") + ":")
            if self._is_single_person_career_query(question, anchors):
                hist = (self.by_id.get(a["id"], {}) or {}).get("danh_sach_chuc_vu") or a.get("danh_sach_chuc_vu") or ""
                if hist:
                    cur_items, past_items = [], []
                    for h_it in hist.split(" | ")[:8]:
                        h_it = h_it.strip()
                        if not h_it:
                            continue
                        if h_it.endswith("–nay)") or h_it.endswith("-nay)"):
                            cur_items.append(h_it)
                        else:
                            past_items.append(h_it)
                    if cur_items:
                        lines.append("- **Đang đương nhiệm:** " + "; ".join(cur_items) + ".")
                    if past_items:
                        lines.append("- **Đã thôi giữ / Lịch sử nhiệm kỳ:** " + "; ".join(past_items) + ".")
                    return "\n".join(lines)
        else:
            lines.append("**Kết quả truy xuất:**")

        multi_step = len(ret["reasoning_steps"]) > 1
        for step in ret["reasoning_steps"]:
            step_lines: list[str] = []
            for item in step["items"]:
                if item.startswith("Hồ sơ nút neo:"):
                    continue
                step_lines.append(f"- {item}")
                if len(step_lines) >= 4:
                    break
            if step_lines:
                if multi_step and step.get("title"):
                    lines.append("")
                    lines.append(f"**{step['title']}:**")
                lines.extend(step_lines)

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
        if mode == "missing_entity":
            missing = self._find_missing_pair_entities(question, anchors)
            lexical_anchors = [a for a in anchors if not str(a.get("match_method", "")).startswith("vector(")]
            nodes_map: dict[str, dict] = {}
            for a in lexical_anchors:
                self._add_node(nodes_map, a["id"], hop=0)
            missing_fmt = ", ".join(f"**{m}**" for m in missing)
            if lexical_anchors:
                found_a = lexical_anchors[0]
                role_str = self._current_role_summary(found_a)
                role_bit = f" *({role_str})*" if role_str else ""
                ans_txt = (
                    f"Không tìm thấy {missing_fmt} trong dữ liệu đồ thị hiện tại, "
                    f"nên chưa thể xác định mối quan hệ với **{found_a['name']}**.\n\n"
                    f"- Thực thể tìm thấy trong đồ thị: **{found_a['name']}**{role_bit}.\n"
                    f"- Vui lòng kiểm tra lại tên nhân vật/cơ quan hoặc bổ sung dữ liệu nguồn nếu đây là thực thể mới."
                )
            else:
                ans_txt = (
                    f"Không tìm thấy {missing_fmt} trong dữ liệu đồ thị hiện tại, "
                    "nên chưa thể xác định mối quan hệ.\n\n"
                    "- Vui lòng kiểm tra lại tên nhân vật/cơ quan cần tra cứu."
                )
            elapsed = round((time.perf_counter() - t0) * 1000, 1)
            return {
                "question": question,
                "mode": "missing_entity",
                "slm_used": False,
                "slm_model": "entity_guard",
                "anchor_entities": [
                    {"id": a["id"], "name": a["name"], "label": "Person", "co_quan": a.get("co_quan", ""), "match_method": a["match_method"]}
                    for a in lexical_anchors
                ],
                "relation_hints": rel_hints,
                "cypher_queries": [],
                "reasoning_steps": [
                    {
                        "hop": 0,
                        "title": "Kiểm tra thực thể trong đồ thị",
                        "items": [
                            f"Không tìm thấy trong đồ thị: {missing_fmt}",
                            *(
                                f"Đã khớp trong đồ thị: **{a['name']}**"
                                for a in lexical_anchors
                            ),
                        ],
                    }
                ],
                "answer": ans_txt,
                "evidences": [],
                "subgraph": {"nodes": list(nodes_map.values()), "edges": []},
                "retrieval_ms": elapsed,
                "generation_ms": 0.0,
                "latency_ms": elapsed,
            }
        if mode == "global_summary":
            anchors = []
        elif mode == "event_filter":
            anchors = [a for a in anchors if not str(a.get("match_method", "")).startswith("vector(")]
        elif mode == "multi_hop_chain" and self._is_single_person_career_query(question, anchors):
            anchors = [a for a in anchors if a.get("match_method") == "exact_person"][:1]
        ret = self.retrieve_multi_hop(question, mode, anchors, rel_hints, use_slm=use_slm)
        retrieval_ms = round((time.perf_counter() - t0) * 1000, 1)

        skip_slm_no_data = (
            (mode == "temporal_factoid" and not ret.get("temporal_candidates"))
            or (mode == "event_filter" and ret.get("event_filter_total", 0) == 0)
        )
        slm_status = self.slm.health(timeout=1.0) if (use_slm and not skip_slm_no_data) else {"available": False, "model": "coverage_guard" if skip_slm_no_data else "disabled"}
        answer = None
        slm_used = False
        t_gen = time.perf_counter()

        if use_slm and not skip_slm_no_data and slm_status["available"]:
            q_low = norm_text(question)
            wants_sna = mode == "global_summary" or any(
                k in q_low for k in ("pagerank", "k-core", "cộng đồng", "betweenness", "hạt nhân", "toàn mạng", "small-world")
            )
            is_career_query = (
                len(anchors) == 1
                and mode != "global_summary"
                and any(k in q_low for k in ("giữ chức", "chức vụ", "giai đoạn nào", "thời gian nào", "từ khi nào", "từ năm nào", "còn là", "trước khi làm"))
                and not any(k in q_low for k in ("liên kết", "chỉ đạo", "phối hợp", "kỷ luật", "bổ nhiệm những"))
            )
            ctx_lines = ["=== NHÂN VẬT LIÊN QUAN ==="]
            shown_node_ids: set[str] = set()
            for a in anchors:
                shown_node_ids.add(a["id"])
                cur_role = self._current_role_summary(a)
                org = (a.get("co_quan") or "").strip()
                info_bits = [b for b in (cur_role, org) if b and b.lower() not in (cur_role.lower() if b == org else "")]
                if wants_sna:
                    info_bits.append(f"PR={a['pagerank']:.5f}, kCore={a['k_core']}, C{a['community_id']}: {a['community_name']}")
                ctx_lines.append(f"- {a['name']}" + (f" (Chức vụ hiện tại: {' · '.join(info_bits)})" if info_bits else ""))
                if mode != "multi_hop_pair":
                    hist = (self.by_id.get(a["id"], {}) or {}).get("danh_sach_chuc_vu") or a.get("danh_sach_chuc_vu") or ""
                    if hist:
                        ctx_lines.append(f"  Lịch sử các nhiệm kỳ của {a['name']}:")
                        for h_it in hist.split(" | ")[:8]:
                            h_it = h_it.strip()
                            if not h_it:
                                continue
                            m_p = re.search(
                                r"^(.*?)\s*\((\d{4}(?:-\d{2}(?:-\d{2})?)?|\??)\s*[–-]\s*(\d{4}(?:-\d{2}(?:-\d{2})?)?|nay|\?)\)$",
                                h_it,
                            )
                            if m_p:
                                r_org, s_d, e_d = m_p.group(1).strip(), m_p.group(2).strip(), m_p.group(3).strip()
                                if e_d == "nay":
                                    ctx_lines.append(f"    + [ĐANG ĐƯƠNG NHIỆM HIỆN NAY] {r_org}: từ {s_d or '?'} đến nay")
                                else:
                                    ctx_lines.append(f"    + [ĐÃ THÔI GIỮ / ĐÃ KẾT THÚC] {r_org}: từ {s_d or '?'} đến {e_d}")
                            else:
                                ctx_lines.append(f"    + {h_it}")

            # Thêm nút trung gian trên đường đi (nếu có) để SLM hiểu rõ vai trò cầu nối
            if mode == "multi_hop_pair":
                bridge_nodes = [n for n in ret["nodes"] if n["id"] not in shown_node_ids]
                for bn in bridge_nodes[:3]:
                    b_role = self._current_role_summary(bn) or bn.get("co_quan") or ""
                    ctx_lines.append(f"- Nhân vật trung gian: {bn['name']}" + (f" (Chức vụ: {b_role})" if b_role else ""))

            if mode == "multi_hop_pair" and len(anchors) >= 2:
                max_hop = max((s.get("hop", 1) for s in ret["reasoning_steps"]), default=0)
                if max_hop == 0:
                    ctx_lines.append(f"\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI ===\nKhông tìm thấy đường đi trong 3 bước giữa {anchors[0]['name']} và {anchors[1]['name']}.")
                elif max_hop == 1:
                    ctx_lines.append("\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI (TRỰC TIẾP 1 BƯỚC) ===")
                else:
                    bridges_txt = ", ".join(n["name"] for n in ret["nodes"] if n["id"] not in shown_node_ids)[:120]
                    ctx_lines.append(
                        f"\n=== KẾT QUẢ TÌM ĐƯỜNG ĐI (GIÁN TIẾP {max_hop} BƯỚC, QUA TRUNG GIAN: {bridges_txt}) ===\n"
                        f"Lưu ý: {anchors[0]['name']} và {anchors[1]['name']} KHÔNG có quan hệ trực tiếp, mà cùng nối qua {bridges_txt}:"
                    )
                for e in (ret.get("best_path_edges") or ret["edges"][:5]):
                    rel_vi = REL_VI.get(e["rel"], e["rel"])
                    dt_part = f" ngày {e['date']}" if e.get("date") else ""
                    role_part = f" ({e['role']})" if (e.get("role") and e["rel"] in ("LANH_DAO_TRUC_TIEP", "CAP_PHO", "KE_NHIEM", "BO_NHIEM")) else ""
                    if e.get("directed", True):
                        ctx_lines.append(f"  * {e['source_name']} {rel_vi}{role_part} {e['target_name']}{dt_part}.")
                    else:
                        ctx_lines.append(f"  * {e['source_name']} và {e['target_name']} có quan hệ {rel_vi}{dt_part}.")
            elif not is_career_query:
                ctx_lines.append("\n=== QUAN HỆ TRÊN ĐỒ THỊ (A → B: A tác động lên B) ===")
                for step in ret["reasoning_steps"]:
                    for it in step["items"][:4]:
                        ctx_lines.append(f"  * {it[:200]}")

            if ret["evidences"] and not is_career_query:
                ctx_lines.append("\n=== BẰNG CHỨNG BÁO CHÍ ===")
                for ev in ret["evidences"][:3]:
                    dt_part = f" | {ev['date']}" if ev.get("date") else ""
                    ctx_lines.append(f"  * [{ev['event_type']}{dt_part}] {ev['text'][:220]}")

            sys_prompt = (
                "Bạn là trợ lý hỏi đáp về Mạng lưới Chính trị gia Việt Nam.\n"
                "Yêu cầu bắt buộc:\n"
                "1. Trả lời tiếng Việt thật ngắn gọn, chính xác, đi thẳng vào câu hỏi (tối đa 2–4 câu hoặc 3–4 gạch đầu dòng ngắn, dưới 100 từ).\n"
                "2. Tuyệt đối chỉ dựa vào dữ kiện trong ngữ cảnh, KHÔNG bịa đặt chức danh không có trong ngữ cảnh (ví dụ KHÔNG viết 'Bí thư Bộ Chính trị', phải giữ nguyên 'Tổng Bí thư' hoặc 'Ủy viên Bộ Chính trị'), KHÔNG gán nhầm chức vụ của người này sang người khác.\n"
                "3. Nếu hai người kết nối gián tiếp qua nhân vật trung gian (2 bước trở lên), nêu rõ họ không có quan hệ trực tiếp mà kết nối qua nhân vật trung gian đó và nêu đúng từng hành động.\n"
                "4. BỎ các phần không cần thiết: không ghi thông số kỹ thuật (PR, kCore, mã cộng đồng) trừ khi được hỏi; "
                "không lặp khung 'Hop 1 -> Hop 2 -> Kết luận'; không chép nguyên văn câu báo dài.\n"
                "5. Với nhiệm kỳ ghi '[ĐÃ THÔI GIỮ / ĐÃ KẾT THÚC] ...: bắt đầu từ X đến Y', phải trả lời rõ giai đoạn từ X đến Y (đã kết thúc, KHÔNG nói là đương nhiệm đến nay)."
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

            def _sanitize_slm_answer(txt: str) -> str:
                # Sửa lỗi ghép nhầm chức danh không tồn tại "Bí thư Bộ Chính trị" của SLM 3B
                txt = re.sub(r"(?<!Tổng\s)\bBí thư Bộ Chính trị\b", "Ủy viên Bộ Chính trị", txt)
                # Khôi phục chính tả tên riêng thực thể trong subgraph khi SLM 3B trượt subword (VD: "Trần Spline Thanh" -> "Trần Sỹ Thanh", "Trần Cú Tú" -> "Trần Cẩm Tú")
                valid_names = list({
                    a["name"].strip() for a in anchors if a.get("name")
                } | {
                    n["name"].strip() for n in ret.get("nodes", []) if n.get("name")
                })
                by_tok_len: dict[int, list[tuple[str, list[str]]]] = defaultdict(list)
                for vn in valid_names:
                    vtoks = vn.split()
                    if 2 <= len(vtoks) <= 5:
                        by_tok_len[len(vtoks)].append((vn, vtoks))
                for k_len, cand_list in by_tok_len.items():
                    pat_cap = re.compile(r"\b([A-ZÀ-Ỹ][a-zA-Zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zA-Zà-ỹ]+){" + str(k_len - 1) + r"})\b")
                    def _fix_span(m_sp: re.Match) -> str:
                        span = m_sp.group(1)
                        if span in valid_names:
                            return span
                        stoks = span.split()
                        best_nm, best_r = span, 0.0
                        for vn, vtoks in cand_list:
                            if stoks[0].lower() == vtoks[0].lower() and stoks[-1].lower() == vtoks[-1].lower():
                                ratio = SequenceMatcher(None, span.lower(), vn.lower()).ratio()
                                if ratio >= 0.72 and ratio > best_r:
                                    best_nm, best_r = vn, ratio
                        return best_nm
                    txt = pat_cap.sub(_fix_span, txt)
                return txt

            answer = self.slm.generate(
                sys_prompt + "\n6. CHỈ viết hoàn toàn bằng tiếng Việt, tuyệt đối không dùng chữ Hán hay ký tự ngoại lai.",
                user_msg,
                temperature=0.0,
                max_tokens=200,
            )
            if _is_corrupted_answer(answer):
                answer = self.slm.generate(
                    sys_prompt + "\n6. CHỈ viết hoàn toàn bằng tiếng Việt chuẩn, không lặp từ, không dùng tiếng Trung.",
                    user_msg,
                    temperature=0.25,
                    max_tokens=200,
                )
            if _is_corrupted_answer(answer):
                answer = None
            if answer:
                answer = _sanitize_slm_answer(answer)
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
            "slm_model": slm_status["model"] if slm_used else ("coverage_guard" if skip_slm_no_data else "graph_structured_fallback"),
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
