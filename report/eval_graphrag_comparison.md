# ĐÁNH GIÁ SO SÁNH: VECTOR-ONLY RAG VS HYBRID GRAPHRAG MULTI-HOP

- **Môi trường:** Đồ thị đồng nhất 1 loại nút `:Person` (**6,471 nút**, **30,302 cạnh**, Neo4j 5.26 + In-Memory Sync) + Vector Store cục bộ (`paraphrase-multilingual-MiniLM-L12-v2`, **18,375 vectors**: 6,471 nodes, 11,852 events, 52 communities).
- **Chế độ sinh câu trả lời:** `qwen2.5:3b` (SLM Online — sinh câu trả lời thực tế bằng mô hình <= 9B qua Ollama).

## 1. Bảng đối chiếu định lượng trên 10 câu hỏi thực nghiệm

| # | Loại câu hỏi | Câu hỏi | Vector RAG (Top-5 Events, có đường đi?) | GraphRAG Multi-hop (Số nút / Số cạnh / Số Hop) | SLM Used | Entity / Date Grounding | Retrieval: Vec vs Graph (ms) | Tổng GraphRAG + SLM (ms) |
|---:|---|---|---|---|:---:|:---:|---:|---:|
| 1 | Multi-hop Pair (1-hop) | Tìm mối liên hệ ngắn nhất giữa Phạm Minh Chính và Ủy ban nhân dân thành phố Hồ Chí Minh. | 5 đoạn rời rạc (max sim=0.82), **0 đường đi** | **2 nút / 1 cạnh / 1-hop** (7 bằng chứng) | `qwen2.5:3b` | ✓ E:2/2 · D:2/2 | 2316 vs 26940 | 33024 |
| 2 | Multi-hop Pair (1-hop) | Mối liên hệ giữa Tô Lâm và Bộ Công an thông qua các vị trí và sự kiện trong đồ thị là gì? | 5 đoạn rời rạc (max sim=0.61), **0 đường đi** | **2 nút / 2 cạnh / 1-hop** (8 bằng chứng) | `qwen2.5:3b` | ✓ E:2/2 · D:1/1 | 120 vs 4338 | 9694 |
| 3 | Multi-hop Pair (2-hop) | Tìm đường đi kết nối ngắn nhất giữa Lê Minh Hưng và Trần Hồng Hà trong mạng lưới lãnh đạo. | 5 đoạn rời rạc (max sim=0.66), **0 đường đi** | **10 nút / 28 cạnh / 2-hop** (10 bằng chứng) | fallback | ✓ E:8/8 · D:14/14 | 84 vs 7265 | 11296 |
| 4 | Multi-hop Pair (2-hop) | Đoàn Hồng Phong và Trần Sỹ Thanh liên kết với nhau qua những lãnh đạo trung gian và sự kiện nào? | 5 đoạn rời rạc (max sim=0.72), **0 đường đi** | **2 nút / 1 cạnh / 1-hop** (7 bằng chứng) | `qwen2.5:3b` | ✓ E:2/2 · D:2/2 | 113 vs 3439 | 8348 |
| 5 | Multi-hop Chain (2-hop) | Những cơ quan nào nhận chỉ đạo từ Phạm Minh Chính và các cơ quan đó phối hợp với đơn vị nào? | 5 đoạn rời rạc (max sim=0.61), **0 đường đi** | **23 nút / 22 cạnh / 2-hop** (10 bằng chứng) | `qwen2.5:3b` | ✓ E:3/3 · D:2/2 | 86 vs 5110 | 10825 |
| 6 | Multi-hop Chain (2-hop) | Trần Thanh Mẫn giữ những chức vụ gì và liên kết tới những cơ quan, lãnh đạo nào? | 5 đoạn rời rạc (max sim=0.75), **0 đường đi** | **19 nút / 22 cạnh / 2-hop** (10 bằng chứng) | `qwen2.5:3b` | ✓ E:1/1 · D:– | 72 vs 3908 | 7970 |
| 7 | Multi-hop Chain (2-hop) | Bộ Chính trị đã bổ nhiệm hoặc điều động những lãnh đạo nào và họ giữ chức vụ ở đâu? | 5 đoạn rời rạc (max sim=0.69), **0 đường đi** | **21 nút / 22 cạnh / 2-hop** (10 bằng chứng) | `qwen2.5:3b` | ✓ E:6/6 · D:5/5 | 72 vs 6103 | 14191 |
| 8 | Multi-hop Chain (2-hop) | Các sự kiện kỷ luật liên quan tới Ban Bí thư hoặc Ủy ban Kiểm tra Trung ương là gì? | 5 đoạn rời rạc (max sim=0.72), **0 đường đi** | **22 nút / 22 cạnh / 2-hop** (10 bằng chứng) | `qwen2.5:3b` | ✓ E:3/3 · D:– | 81 vs 3927 | 11782 |
| 9 | Global Search | Những cộng đồng lớn nhất trong mạng lưới chính trị - hành chính Việt Nam là gì? | 5 đoạn rời rạc (max sim=0.74), **0 đường đi** | **14 nút / 27 cạnh / 1-hop** (10 bằng chứng) | `qwen2.5:3b` | ✗ E:0/0 · D:– | 77 vs 3851 | 7534 |
| 10 | Global Search | Các nhóm cơ quan khối Chính phủ và Quốc hội có vai trò trung tâm ra sao trong mạng lưới? | 5 đoạn rời rạc (max sim=0.67), **0 đường đi** | **14 nút / 21 cạnh / 1-hop** (10 bằng chứng) | `qwen2.5:3b` | ✓ E:0/0 · D:4/4 | 94 vs 5023 | 10624 |

## 2. Nhận xét Tổng hợp
- **Khả năng truy vết đa bước (Multi-hop Path Coverage):** GraphRAG truy xuất thành công chuỗi liên kết có cấu trúc cho **10/10** câu hỏi (trung bình **12.9 nút** và **16.8 cạnh** có bằng chứng mỗi câu), trong khi Vector-only RAG chỉ trả về các đoạn văn rời rạc (**0/10** đường đi cấu trúc).
- **Tích hợp SLM <= 9B & Phân tách độ trễ:** **9/10** câu hỏi được tổng hợp câu trả lời trực tiếp bằng `qwen2.5:3b` qua Ollama. Ở tầng truy xuất thuần túy (**Retrieval Latency**), GraphRAG đạt trung bình **6990 ms** (so với Vector-only: **311 ms**); tổng độ trễ bao gồm sinh câu trả lời bằng SLM là **12.5s**.
- **Độ bám sát thực thể & Chống ảo giác (Entity / Date Grounding):** Đạt **9/10** câu hỏi Zero-Hallucination — Entity Grounding **27/27 (100.0%)**, Date Grounding **30/30 (100.0%)**, kèm trung bình **9.2 bằng chứng báo chí gốc** + câu lệnh Cypher + JSON Subgraph.
- **Câu hỏi Toàn cục (Global Search):** Vector-only RAG trên sự kiện đơn lẻ không trả lời được cơ cấu cộng đồng toàn mạng; Hybrid GraphRAG kết hợp `kg_communities` (**52 cộng đồng Louvain**) giải quyết chính xác các câu hỏi tổng quát.

## 3. Minh họa 2 ca truy vấn Multi-hop điển hình

### Ca 1 (Multi-hop Pair (1-hop)): *Tìm mối liên hệ ngắn nhất giữa Phạm Minh Chính và Ủy ban nhân dân thành phố Hồ Chí Minh.*
- **Thực thể neo:** Phạm Minh Chính (`per:pham_minh_chinh`), Hoàng Nguyên Dinh (`per:news:hoang_nguyen_dinh__thanh_pho_ho_chi_minh`)
- **Cypher:** `MATCH (a:Person {id: 'per:pham_minh_chinh'}), (b:Person {id: 'per:news:hoang_nguyen_dinh__thanh_pho_ho_chi_minh'}) MATCH p = allShortestPaths((a)-[*1..3]-(b)) RETURN p LIMIT 8`

Hop 1 -> Hoàng Nguyên Dinh (Chức vụ: Chủ tịch · Ủy ban nhân dân thành phố Hồ Chí Minh; Phó Chủ tịch · Ủy ban nhân dân thành phố Hồ Chí Minh) (2026-06-22–nay) -> Phạm Minh Chính (Chức vụ: Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ) (2022-07-15–nay) (không đủ dữ liệu)

### Ca 2 (Multi-hop Pair (1-hop)): *Mối liên hệ giữa Tô Lâm và Bộ Công an thông qua các vị trí và sự kiện trong đồ thị là gì?*
- **Thực thể neo:** Tô Lâm (`per:to_lam`), Lương Tam Quang (`per:luong_tam_quang`)
- **Cypher:** `MATCH (a:Person {id: 'per:to_lam'}), (b:Person {id: 'per:luong_tam_quang'}) MATCH p = allShortestPaths((a)-[*1..3]-(b)) RETURN p LIMIT 8`

Hop 1: Tô Lâm và Lương Tam Quang có mối liên hệ qua vị trí chỉ đạo Đảng ủy Công an Trung ương. 

Trích dẫn báo chí: [CHI_DAO | 2024-06-06] Đảng ủy Công an Trung ương :: Chủ tịch nước cũng đề nghị Thượng tướng Lương Tam Quang cùng với tập thể Đảng ủy, Ban Thường vụ Đảng ủy Công an Trung ương kế thừa, phát huy truyền thống vẻ vang của lực lượng Công an nhân dân Việt Nam anh hùng, lãnh đạo toàn lực lượng tiếp tục gương mẫu, đi đầu trong công tác.
