# BÁO CÁO THỰC NGHIỆM MỞ RỘNG: BENCHMARK `ViGov-GraphRAG-200` (200 CÂU HỎI PHÂN TẦNG)

- **Quy mô:** **200 câu hỏi** chia đều thành **5 nhóm (40 câu/nhóm)**: (1) *Entity & Bitemporal Profile*, (2) *Temporal & Office Succession*, (3) *Multi-Hop Relational Path* (1-hop, 2-hop, Alias cơ quan), (4) *Global Community, Event-Filter & Semantic Topic*, (5) *Adversarial Out-of-Scope & Missing-Entity Guardrail*.
- **Đồ thị & Vector Store:** `6.471` nút `:Person`, `30.302` cạnh (17 loại), `18.375` vectors (`paraphrase-multilingual-MiniLM-L12-v2`).

## 1. Bảng Đối chuẩn 9 Chỉ số Định lượng & Ablation 4 Kiến trúc (Blind Evaluation, `use_slm=False`)

| Kiến trúc Hệ thống | Strict R@5 | Subgraph Recall | P@5 | MRR | Subgraph Cov. | Evidence Cov. | Faithfulness | Guardrail Acc. (40 câu) | Latency TB / P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Vector-Only Top-5 RAG (MiniLM) | 22.19% | **26.87%** | 5.88% | 0.1439 | 0.0% | 100.0% | 100.0% | **0.0%** | 92.2 / 171.7 |
| 2. Hybrid w/o Routers & Guardrails | 86.56% | **89.06%** | 41.46% | 0.7452 | 100.0% | 99.4% | 100.0% | **0.0%** | 33.0 / 51.7 |
| 3. Graph-Only (Lexical + BFS, w/o Vectors) | 90.31% | **92.81%** | 66.08% | 0.7957 | 100.0% | 85.0% | 100.0% | **100.0%** | 42.9 / 240.8 |
| 4. **Full Hybrid GraphRAG (7-Mode + Vectors + Guards)** | 92.19% | **93.44%** | 66.96% | 0.8125 | 100.0% | 98.1% | 100.0% | **100.0%** | 48.5 / 215.7 |

## 2. Recall@5 Chi tiết theo Từng Nhóm Truy vấn

| Kiến trúc Hệ thống | Cat 1: Entity (40) | Cat 2: Temporal/Succ. (40) | Cat 3: Multi-Hop (40) | Cat 4: Global/Filter/Topic (40) | Cat 5: Guardrail Abstain (40) |
|---|---:|---:|---:|---:|---:|
| 1. Vector-Only Top-5 RAG (MiniLM) | 5.0% | 35.0% | 6.2% | 42.5% | 0.0% |
| 2. Hybrid w/o Routers & Guardrails | 100.0% | 87.5% | 98.8% | 60.0% | 0.0% |
| 3. Graph-Only (Lexical + BFS, w/o Vectors) | 100.0% | 95.0% | 98.8% | 67.5% | 100.0% |
| 4. **Full Hybrid GraphRAG (7-Mode + Vectors + Guards)** | 100.0% | 95.0% | 98.8% | 75.0% | 100.0% |
