# Constructing and Analyzing the Vietnamese Political–Administrative Network (`vnpol-ie` & Hybrid GraphRAG)

Framework khép kín xây dựng, kiểm định, phân tích mạng xã hội (SNA) và truy vấn suy luận đa bước (Multi-hop Hybrid GraphRAG) trên mạng lưới chính trị – hành chính Việt Nam từ **25.247 bài báo chính thống** (654.423 câu, 08/2021–12/2026) đối chiếu với **3.134 hồ sơ Wikipedia/Wikidata**.

- **Bài báo LaTeX (arXiv Preprint):** [`report/overleaf_arxiv/main.tex`](report/overleaf_arxiv/main.tex)
- **Đặc tả Schema Đồ thị 1-Mode `:Person`:** [`docs/schema.md`](docs/schema.md)
- **Đặc tả Pipeline Ngữ liệu & IE:** [`docs/news_pipeline.md`](docs/news_pipeline.md)

---

## 1. Kiến trúc Hệ thống

1. **Ngữ liệu & Khử trùng (`crawler/`, `preprocess/`, `gazetteer/`):** Chuẩn hóa Unicode NFC + dấu thanh tiếng Việt, khử trùng URL + tiêu đề `RapidFuzz (0.88)` có bảo vệ số thứ tự kỳ họp/nghị quyết, crawl lấp khoảng trống (`<5` liên kết) kết hợp 3.134 infobox Wikipedia.
2. **Thư viện Trích xuất Hai Tốc độ (`vnpol_ie/`, `extraction/`):** Kết hợp từ điển tiền tố Gazetteer, bộ phân tích chuỗi chức danh đồng vị ngữ `Title-Chain`, định tuyến chọn lọc `VnCoreNLP`, 12 luật quan hệ có kiểm soát bị động/phủ định, bóc tách 8 tham số sự kiện và hợp nhất nhiệm kỳ **Bitemporal** xuyên đợt sáp nhập bộ ngành & tỉnh thành năm 2025 ($63 \rightarrow 34$ tỉnh/thành).
3. **Đồ thị Đồng nhất Monopartite `:Person` (`graph/`):** Chiếu toàn bộ dữ liệu sang đồ thị 1-mode `:Person` (100% thành phần liên thông lớn nhất GCC, 17 loại quan hệ thuộc 4 nhóm ngữ nghĩa `SU_KIEN`, `CHUC_VU`, `CO_QUAN`, `DIA_PHUONG`; 0 nút mồ côi, 0 tự khuyên, 0 mâu thuẫn ngược chiều thứ bậc).
4. **Phân tích Mạng xã hội & Mô hình Null (`stats/`):** Vét cạn đường đi ngắn nhất bằng ma trận thưa CSR, Brandes Betweenness đa luồng, kiểm định Monte Carlo ($n_{\text{MC}}=30$) với cả Erdős–Rényi $G(N,M)$ và **Maslov–Sneppen bảo toàn bậc**, kiểm định độ nhạy loại bỏ cạnh chiếu clique (`THAM_DU_CUNG`, `CUNG_*`), lát cắt động Trước/Sau sáp nhập 2025, phân cụm Louvain và phân rã hạt nhân $k$-Core.
5. **7-Mode Dual-Backend Hybrid GraphRAG (`rag/`):** Tự động đồng bộ giữa **Neo4j 5.26** và **NetworkX In-Memory**; kết hợp Vector Store `paraphrase-multilingual-MiniLM-L12-v2`, bảng bí danh cơ quan bitemporal động và mô hình ngôn ngữ nhỏ cục bộ (`Qwen2.5-3B` / `Qwen2.5-7B` qua Ollama).
6. **Nền tảng Web 4 Tab (`app/`):** FastAPI + **Graph Nexus 1.0 (WebGL + Rust WASM)** gồm: *(1) Toàn cảnh SNA*, *(2) Chân dung 360° Node*, *(3) Trợ lý Multi-hop GraphRAG*, *(4) Mô phỏng Thuật toán trực tiếp*.

---

## 2. Cài đặt Môi trường

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt

# (Tùy chọn) Khởi chạy Neo4j 5.26 Community + APOC + GDS qua Docker
docker compose up -d
# Nếu không bật Docker/Neo4j, hệ thống tự động chạy 100% trên NetworkX In-Memory Backend.

# (Tùy chọn) Khởi chạy SLM cục bộ qua Ollama
ollama pull qwen2.5:3b
```

---

## 3. Tái lập Toàn bộ Pipeline & Thực nghiệm trong Bài báo

### 3.1. Dựng đồ thị sạch, kiểm định toàn vẹn, chạy SNA & lập chỉ mục Vector
```bash
python graph/build_graph.py                 # Hợp nhất bitemporal & xuất data/processed/graph/*.csv
python graph/validate_graph.py              # Kiểm định schema, 0 nút cô lập, chuẩn hóa cạnh đối xứng
python stats/audit_edge_direction.py        # Kiểm toán hướng & tỷ lệ reciprocity -> report/edge_direction_audit.md
python stats/sna_analysis.py                # Tính vét cạn SNA -> report/sna_summary.json, report/sna_report.md
python rag/build_vector_index.py            # Sinh Vector Store -> data/vector_store/kg_*.{npy,json}
```

### 3.2. Chạy các bộ Benchmark Thực nghiệm & Sinh Biểu đồ Bài báo
```bash
# 1) Đánh giá NER & Chức vụ trên 150 câu đa nguồn báo (Exact & Overlap F1, Dev/Holdout)
python extraction/ie_pilot_eval.py build
python extraction/ie_pilot_eval.py current --mode fast --split all
python extraction/ie_pilot_eval.py current --mode fast --split holdout

# 2) Đánh giá Trích xuất Sự kiện & 8 Tham số trên ViGov-EventBench-600 (600 câu, 29 tên miền)
python extraction/evaluate_benchmark_600.py

# 3) Kiểm định Monte Carlo Null Models (ER + Maslov-Sneppen), 4 chế độ cắt cạnh & Lát cắt thời gian 2025
python stats/evaluate_sna_robustness.py --n-mc 30

# 4) Đánh giá mù 4 kiến trúc truy xuất & Guardrail trên ViGov-GraphRAG-200 (Strict R@5 & Subgraph Recall)
python rag/evaluate_graphrag_200.py

# 5) Đánh giá tổng hợp câu trả lời End-to-End cùng SLM cục bộ (10 câu Multi-hop + 15 câu Nhiệm kỳ)
python rag/compare_rag_vs_graphrag.py
python rag/eval_slm_accuracy.py

# 6) Sinh toàn bộ biểu đồ tiếng Anh chuẩn xuất bản cho bài báo LaTeX
python stats/generate_paper_figures_en.py
```

### 3.3. Chạy Bộ Kiểm thử Đơn vị & Tích hợp (`pytest`)
```bash
python -m pytest -q
```

### 3.4. Khởi chạy Ứng dụng Web Tương tác 4 Tab
```bash
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
```
Mở trình duyệt tại `http://127.0.0.1:8000`.
