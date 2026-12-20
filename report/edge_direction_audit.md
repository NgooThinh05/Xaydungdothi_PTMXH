# Báo cáo Kiểm toán Hướng Quan hệ Đồ thị (`edges.csv`)

- **Nguồn dữ liệu:** `C:\hoctap\AI\phantichMXH\Xaydungdothi_PTMXH\data\processed\graph\edges.csv`
- **Tổng số cạnh:** **29,685** (Có hướng: **8,188**, Đối xứng/vô hướng: **21,497**)
- **Cột `directed` trong CSV:** Có (lệch schema: 0)

## 1. Tiêu chí & Phương pháp Gán nhãn Hướng

1. **Kiểm thử hoán đổi vai (Role-swap test):** Một quan hệ `rel` được gán nhãn **Đối xứng (vô hướng)** khi và chỉ khi mệnh đề `A rel B` tương đương ngữ nghĩa với `B rel A` (hai bên ngang vai, đồng tham dự hoặc đồng thuộc tính; không tồn tại vai tác nhân `agent` và đối tượng chịu tác động `patient`). Ngược lại, quan hệ là **Bất đối xứng (có hướng)** với quy ước `src = tác nhân / cấp trên / bên khởi phát` và `dst = đối tượng / cấp dưới / bên tiếp nhận`.
2. **Thống kê tỷ lệ đối xứng (Reciprocity ratio):** Với mỗi quan hệ, đo tỷ lệ cạnh `(A→B)` mà cạnh ngược `(B→A)` cũng xuất hiện. Tỷ lệ nghịch đảo cao ở quan hệ đáng lẽ chỉ 1 chiều (hoặc xuất hiện cạnh trùng / thứ tự `src > dst` ở quan hệ đối xứng) là tín hiệu lỗi mô hình hóa hướng hoặc nhiễu trích xuất.
3. **Ràng buộc kiểu thực thể & vai trò:** Đối chiếu vai trò `src_role → dst_role` theo [relation_schema.py](../extraction/relation_schema.py) để bảo đảm đồng nhất giữa bước trích xuất (`relations.py`), dựng đồ thị (`build_graph.py`), SNA (`sna_analysis.py`) và truy vấn Cypher (`graph_rag.py`).

## 2. Thống kê Chi tiết theo Loại Quan hệ

| Quan hệ | Phân loại | Tổng cạnh | Cặp có hướng | Cạnh 2 chiều | Cặp vô hướng | Reciprocity | Trạng thái | Vai trò (`src` → `dst`) |
|---|---|---:|---:|---:|---:|---:|---|---|
| `THAM_DU_CUNG` | Đối xứng (vô hướng) | 16,943 | 16,943 | 0 | 16,943 | 0.0% | Chuẩn (vô hướng) | người đồng tham dự ↔ người đồng tham dự |
| `LANH_DAO_TRUC_TIEP` | Bất đối xứng (có hướng) | 2,659 | 2,659 | 0 | 2,659 | 0.0% | Chuẩn (có hướng) | cấp trên trực tiếp → cấp dưới trực tiếp |
| `CUNG_CHUC_VU` | Đối xứng (vô hướng) | 2,370 | 2,370 | 0 | 2,370 | 0.0% | Chuẩn (vô hướng) | đồng nhiệm ↔ đồng nhiệm |
| `CUNG_CO_QUAN` | Đối xứng (vô hướng) | 1,299 | 1,299 | 0 | 1,299 | 0.0% | Chuẩn (vô hướng) | đồng cơ quan ↔ đồng cơ quan |
| `BO_NHIEM` | Bất đối xứng (có hướng) | 1,063 | 1,063 | 0 | 1,063 | 0.0% | Chuẩn (có hướng) | người/cấp có thẩm quyền bổ nhiệm → người được bổ nhiệm |
| `KE_NHIEM` | Bất đối xứng (có hướng) | 1,038 | 1,038 | 22 | 1,027 | 2.1% | Cảnh báo: 11 cặp 2 chiều (22 cạnh) | người kế nhiệm → người tiền nhiệm |
| `CAP_PHO` | Bất đối xứng (có hướng) | 973 | 973 | 0 | 973 | 0.0% | Chuẩn (có hướng) | cấp phó → cấp trưởng |
| `CHI_DAO` | Bất đối xứng (có hướng) | 811 | 811 | 0 | 811 | 0.0% | Chuẩn (có hướng) | người chỉ đạo → người/đại diện nhận chỉ đạo |
| `PHOI_HOP` | Đối xứng (vô hướng) | 724 | 724 | 0 | 724 | 0.0% | Chuẩn (vô hướng) | bên tham gia ↔ bên tham gia |
| `BAO_CAO_DE_XUAT` | Bất đối xứng (có hướng) | 466 | 466 | 0 | 466 | 0.0% | Chuẩn (có hướng) | bên báo cáo/đề xuất → bên tiếp nhận báo cáo/đề xuất |
| `DIEU_DONG` | Bất đối xứng (có hướng) | 424 | 424 | 0 | 424 | 0.0% | Chuẩn (có hướng) | người/cấp điều động → người được điều động |
| `KY_LUAT` | Bất đối xứng (có hướng) | 288 | 288 | 0 | 288 | 0.0% | Chuẩn (có hướng) | người/cơ quan ra quyết định kỷ luật → người bị kỷ luật |
| `CHU_TRI` | Bất đối xứng (có hướng) | 277 | 277 | 0 | 277 | 0.0% | Chuẩn (có hướng) | người chủ trì → lãnh đạo đơn vị được chủ trì |
| `MIEN_NHIEM` | Bất đối xứng (có hướng) | 128 | 128 | 0 | 128 | 0.0% | Chuẩn (có hướng) | người/cấp miễn nhiệm → người bị miễn nhiệm |
| `TIEP_GAP_MAT` | Đối xứng (vô hướng) | 118 | 118 | 0 | 118 | 0.0% | Chuẩn (vô hướng) | bên gặp mặt ↔ bên gặp mặt |
| `KIEM_TRA` | Bất đối xứng (có hướng) | 61 | 61 | 0 | 61 | 0.0% | Chuẩn (có hướng) | bên kiểm tra/giám sát → bên được kiểm tra/giám sát |
| `CUNG_DIA_PHUONG` | Đối xứng (vô hướng) | 43 | 43 | 0 | 43 | 0.0% | Chuẩn (vô hướng) | người cùng địa bàn ↔ người cùng địa bàn |

## 3. Bất thường Phát hiện

- **Nhóm Quan hệ Đối xứng:** Không còn bất thường (`src > dst = 0`, cạnh 2 chiều = `0`, số cạnh bằng đúng số cặp vô hướng).

### 3.2. Cạnh 2 chiều (Nghịch đảo) trong Nhóm Quan hệ Có hướng

Các cặp dưới đây vừa tồn tại `A → B` vừa tồn tại `B → A` cùng loại quan hệ (cảnh báo nhiễu trích xuất hoặc mâu thuẫn thứ bậc với `CAP_PHO` / `KE_NHIEM`; giữ nguyên để kiểm tra thủ công, không tự xóa):

#### `KE_NHIEM` — 11 cặp 2 chiều (22 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Lê Thị Thủy (`per:le_thi_thuy`) | Nguyễn Thị Tuyến (`per:nguyen_thi_tuyen`) | 4 | 2 |
| 2 | Lê Quang Mạnh (`per:le_quang_manh`) | Võ Thành Thống (`per:vo_thanh_thong`) | 4 | 1 |
| 3 | Nguyễn Trường Thắng (`per:nguyen_truong_thang`) | Nguyễn Văn Nam (`per:nguyen_van_nam_trung_tuong`) | 1 | 3 |
| 4 | Bế Xuân Trường (`per:be_xuan_truong`) | Phan Văn Giang (`per:phan_van_giang`) | 2 | 1 |
| 5 | Hoàng Minh Sơn (`per:hoang_minh_son`) | Lê Quân (`per:le_quan`) | 2 | 1 |
| 6 | Tô Thị Bích Châu (`per:to_thi_bich_chau`) | Trần Kim Yến (`per:tran_kim_yen`) | 1 | 2 |
| 7 | Đặng Xuân Phong (`per:dang_xuan_phong_chinh_khach`) | Trương Quốc Huy (`per:truong_quoc_huy`) | 1 | 1 |
| 8 | Đồng Văn Thanh (`per:dong_van_thanh`) | Trần Văn Huyến (`per:tran_van_huyen`) | 1 | 1 |
| 9 | Hồ Thị Hoàng Yến (`per:ho_thi_hoang_yen`) | Nguyễn Mạnh Hùng (`per:nguyen_manh_hung_vinh_long`) | 1 | 1 |
| 10 | Hoàng Quốc Khánh (`per:hoang_quoc_khanh_son_la`) | Hoàng Văn Nghiệm (`per:hoang_van_nghiem`) | 1 | 1 |

## 4. Tóm tắt Hướng Xử lý / Sửa đổi Áp dụng

1. Chuẩn hóa bảng phân loại đối xứng vs có hướng tại `extraction/relation_schema.py` (`SYMMETRIC_RELS` vs `DIRECTED_RELS`).
2. Trong `extraction/event_identity.py`: sắp xếp cặp `(src, dst)` trước khi băm `assertion_id` cho quan hệ đối xứng để gộp sự kiện A↔B và B↔A.
3. Trong `extraction/relations.py`: sửa `THAM_DU_CUNG` từ mô hình sao (`lead → others`) sang clique (mọi cặp `i < j` đồng tham dự) và chuẩn hóa thứ tự cặp đối xứng khi xuất.
4. Trong `graph/build_graph.py`: chuẩn hóa `(min(src, dst), max(src, dst))` cho quan hệ đối xứng trong `add_pp_edge`, gộp trọng số hai chiều và xuất thêm cột `directed` (`True`/`False`).
5. Trong `stats/sna_analysis.py` và `stats/graph_stats.py`: tách riêng đồ thị có hướng (chỉ gồm `DIRECTED_RELS`) để tính `in_degree`, `out_degree` và `pagerank_dir`; giữ toàn bộ cạnh trên đồ thị vô hướng `U`.
6. Trong `graph/validate_graph.py` và `rag/graph_rag.py`: kiểm định chuẩn hóa cạnh đối xứng và cập nhật prompt Text2Cypher truy vấn không mũi tên cho quan hệ đối xứng.
