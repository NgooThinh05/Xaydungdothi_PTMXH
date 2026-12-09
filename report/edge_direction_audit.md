# Báo cáo Kiểm toán Hướng Quan hệ Đồ thị (`edges.csv`)

- **Nguồn dữ liệu:** `C:\hoctap\AI\phantichMXH\Xaydungdothi_PTMXH\data\processed\graph\edges.csv`
- **Tổng số cạnh:** **30,302** (Có hướng: **8,359**, Đối xứng/vô hướng: **21,943**)
- **Cột `directed` trong CSV:** Có (lệch schema: 0)

## 1. Tiêu chí & Phương pháp Gán nhãn Hướng

1. **Kiểm thử hoán đổi vai (Role-swap test):** Một quan hệ `rel` được gán nhãn **Đối xứng (vô hướng)** khi và chỉ khi mệnh đề `A rel B` tương đương ngữ nghĩa với `B rel A` (hai bên ngang vai, đồng tham dự hoặc đồng thuộc tính; không tồn tại vai tác nhân `agent` và đối tượng chịu tác động `patient`). Ngược lại, quan hệ là **Bất đối xứng (có hướng)** với quy ước `src = tác nhân / cấp trên / bên khởi phát` và `dst = đối tượng / cấp dưới / bên tiếp nhận`.
2. **Thống kê tỷ lệ đối xứng (Reciprocity ratio):** Với mỗi quan hệ, đo tỷ lệ cạnh `(A→B)` mà cạnh ngược `(B→A)` cũng xuất hiện. Tỷ lệ nghịch đảo cao ở quan hệ đáng lẽ chỉ 1 chiều (hoặc xuất hiện cạnh trùng / thứ tự `src > dst` ở quan hệ đối xứng) là tín hiệu lỗi mô hình hóa hướng hoặc nhiễu trích xuất.
3. **Ràng buộc kiểu thực thể & vai trò:** Đối chiếu vai trò `src_role → dst_role` theo [relation_schema.py](../extraction/relation_schema.py) để bảo đảm đồng nhất giữa bước trích xuất (`relations.py`), dựng đồ thị (`build_graph.py`), SNA (`sna_analysis.py`) và truy vấn Cypher (`graph_rag.py`).

## 2. Thống kê Chi tiết theo Loại Quan hệ

| Quan hệ | Phân loại | Tổng cạnh | Cặp có hướng | Cạnh 2 chiều | Cặp vô hướng | Reciprocity | Trạng thái | Vai trò (`src` → `dst`) |
|---|---|---:|---:|---:|---:|---:|---|---|
| `THAM_DU_CUNG` | Đối xứng (vô hướng) | 17,063 | 17,063 | 0 | 17,063 | 0.0% | Chuẩn (vô hướng) | người đồng tham dự ↔ người đồng tham dự |
| `LANH_DAO_TRUC_TIEP` | Bất đối xứng (có hướng) | 2,710 | 2,710 | 8 | 2,706 | 0.3% | Cảnh báo: 4 cặp 2 chiều (8 cạnh) | cấp trên trực tiếp → cấp dưới trực tiếp |
| `CUNG_CHUC_VU` | Đối xứng (vô hướng) | 2,509 | 2,509 | 0 | 2,509 | 0.0% | Chuẩn (vô hướng) | đồng nhiệm ↔ đồng nhiệm |
| `CUNG_CO_QUAN` | Đối xứng (vô hướng) | 1,344 | 1,344 | 0 | 1,344 | 0.0% | Chuẩn (vô hướng) | đồng cơ quan ↔ đồng cơ quan |
| `KE_NHIEM` | Bất đối xứng (có hướng) | 1,041 | 1,041 | 28 | 1,027 | 2.7% | Cảnh báo: 14 cặp 2 chiều (28 cạnh) | người kế nhiệm → người tiền nhiệm |
| `CAP_PHO` | Bất đối xứng (có hướng) | 1,005 | 1,005 | 30 | 990 | 3.0% | Cảnh báo: 15 cặp 2 chiều (30 cạnh) | cấp phó → cấp trưởng |
| `BO_NHIEM` | Bất đối xứng (có hướng) | 982 | 982 | 6 | 979 | 0.6% | Cảnh báo: 3 cặp 2 chiều (6 cạnh) | người/cấp có thẩm quyền bổ nhiệm → người được bổ nhiệm |
| `CHI_DAO` | Bất đối xứng (có hướng) | 951 | 951 | 2 | 950 | 0.2% | Cảnh báo: 1 cặp 2 chiều (2 cạnh) | người chỉ đạo → người/đại diện nhận chỉ đạo |
| `PHOI_HOP` | Đối xứng (vô hướng) | 865 | 865 | 0 | 865 | 0.0% | Chuẩn (vô hướng) | bên tham gia ↔ bên tham gia |
| `BAO_CAO_DE_XUAT` | Bất đối xứng (có hướng) | 540 | 540 | 12 | 534 | 2.2% | Cảnh báo: 6 cặp 2 chiều (12 cạnh) | bên báo cáo/đề xuất → bên tiếp nhận báo cáo/đề xuất |
| `DIEU_DONG` | Bất đối xứng (có hướng) | 356 | 356 | 2 | 355 | 0.6% | Cảnh báo: 1 cặp 2 chiều (2 cạnh) | người/cấp điều động → người được điều động |
| `CHU_TRI` | Bất đối xứng (có hướng) | 312 | 312 | 4 | 310 | 1.3% | Cảnh báo: 2 cặp 2 chiều (4 cạnh) | người chủ trì → lãnh đạo đơn vị được chủ trì |
| `KY_LUAT` | Bất đối xứng (có hướng) | 284 | 284 | 0 | 284 | 0.0% | Chuẩn (có hướng) | người/cơ quan ra quyết định kỷ luật → người bị kỷ luật |
| `MIEN_NHIEM` | Bất đối xứng (có hướng) | 128 | 128 | 2 | 127 | 1.6% | Cảnh báo: 1 cặp 2 chiều (2 cạnh) | người/cấp miễn nhiệm → người bị miễn nhiệm |
| `TIEP_GAP_MAT` | Đối xứng (vô hướng) | 118 | 118 | 0 | 118 | 0.0% | Chuẩn (vô hướng) | bên gặp mặt ↔ bên gặp mặt |
| `KIEM_TRA` | Bất đối xứng (có hướng) | 50 | 50 | 0 | 50 | 0.0% | Chuẩn (có hướng) | bên kiểm tra/giám sát → bên được kiểm tra/giám sát |
| `CUNG_DIA_PHUONG` | Đối xứng (vô hướng) | 44 | 44 | 0 | 44 | 0.0% | Chuẩn (vô hướng) | người cùng địa bàn ↔ người cùng địa bàn |

## 3. Bất thường Phát hiện

- **Nhóm Quan hệ Đối xứng:** Không còn bất thường (`src > dst = 0`, cạnh 2 chiều = `0`, số cạnh bằng đúng số cặp vô hướng).

### 3.2. Cạnh 2 chiều (Nghịch đảo) trong Nhóm Quan hệ Có hướng

Các cặp dưới đây vừa tồn tại `A → B` vừa tồn tại `B → A` cùng loại quan hệ (cảnh báo nhiễu trích xuất hoặc mâu thuẫn thứ bậc với `CAP_PHO` / `KE_NHIEM`; giữ nguyên để kiểm tra thủ công, không tự xóa):

#### `CAP_PHO` — 15 cặp 2 chiều (30 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Đào Ngọc Dung (`per:dao_ngoc_dung`) | Nguyễn Đình Khang (`per:nguyen_dinh_khang`) | 1 | 1 |
| 2 | Đoàn Trung Kiên (`per:doan_trung_kien`) | Hoàng Minh Sơn (`per:hoang_minh_son`) | 1 | 1 |
| 3 | Hoàng Minh Sơn (`per:hoang_minh_son`) | Phạm Quang Hưng (`per:pham_quang_hung`) | 1 | 1 |
| 4 | Hoàng Quốc Khánh (`per:hoang_quoc_khanh_son_la`) | Trần Quân (`per:tran_quan`) | 1 | 1 |
| 5 | Hoàng Thanh Tùng (`per:hoang_thanh_tung_chinh_khach`) | Nguyễn Thanh Tú (`per:nguyen_thanh_tu`) | 1 | 1 |
| 6 | Lê Ngọc Quang (`per:le_ngoc_quang`) | Nguyễn Mạnh Hùng (`per:nguyen_manh_hung_ha_noi`) | 1 | 1 |
| 7 | Lê Quang Tùng (`per:le_quang_tung`) | Nguyễn Trường Giang (`per:nguyen_truong_giang`) | 1 | 1 |
| 8 | Lê Quý Vương (`per:le_quy_vuong`) | Nguyễn Xuân Yêm (`per:nguyen_xuan_yem_tuong_cong_an`) | 1 | 1 |
| 9 | Lê Tấn Tới (`per:le_tan_toi`) | Vũ Hải Hà (`per:vu_hai_ha`) | 1 | 1 |
| 10 | Lữ Quang Ngời (`per:lu_quang_ngoi`) | Nguyễn Thị Quyên Thanh (`per:nguyen_thi_quyen_thanh`) | 1 | 1 |

#### `KE_NHIEM` — 14 cặp 2 chiều (28 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Phạm Công Nguyên (`per:pham_cong_nguyen`) | Tô Văn Huệ (`per:to_van_hue`) | 3 | 4 |
| 2 | Lê Thị Thủy (`per:le_thi_thuy`) | Nguyễn Thị Tuyến (`per:nguyen_thi_tuyen`) | 4 | 2 |
| 3 | Lê Quang Mạnh (`per:le_quang_manh`) | Võ Thành Thống (`per:vo_thanh_thong`) | 4 | 1 |
| 4 | Nguyễn Trường Thắng (`per:nguyen_truong_thang`) | Nguyễn Văn Nam (`per:nguyen_van_nam_trung_tuong`) | 1 | 3 |
| 5 | Bế Xuân Trường (`per:be_xuan_truong`) | Phan Văn Giang (`per:phan_van_giang`) | 2 | 1 |
| 6 | Hoàng Minh Sơn (`per:hoang_minh_son`) | Lê Quân (`per:le_quan`) | 2 | 1 |
| 7 | Lê Viết Chữ (`per:le_viet_chu`) | Trần Ngọc Căng (`per:tran_ngoc_cang`) | 2 | 1 |
| 8 | Nguyễn Trọng Nghĩa (`per:nguyen_trong_nghia`) | Trịnh Văn Quyết (`per:trinh_van_quyet_chinh_khach`) | 2 | 1 |
| 9 | Tô Thị Bích Châu (`per:to_thi_bich_chau`) | Trần Kim Yến (`per:tran_kim_yen`) | 1 | 2 |
| 10 | Đặng Xuân Phong (`per:dang_xuan_phong_chinh_khach`) | Trương Quốc Huy (`per:truong_quoc_huy`) | 1 | 1 |

#### `BAO_CAO_DE_XUAT` — 6 cặp 2 chiều (12 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Lê Minh Hưng (`per:le_minh_hung`) | Tô Lâm (`per:to_lam`) | 5 | 8 |
| 2 | Nguyễn Ngọc Toàn (`per:nguyen_ngoc_toan`) | Trần Thanh Mẫn (`per:tran_thanh_man`) | 6 | 5 |
| 3 | Tô Ân Xô (`per:to_an_xo`) | Vương Đình Huệ (`per:vuong_dinh_hue`) | 3 | 5 |
| 4 | Trần Sỹ Thanh (`per:news:tran_sy_thanh__ha_noi`) | Trần Thanh Mẫn (`per:tran_thanh_man`) | 1 | 1 |
| 5 | Trần Trung Tính (`per:news:tran_trung_tinh`) | Trần Thanh Mẫn (`per:tran_thanh_man`) | 1 | 1 |
| 6 | Phạm Minh Chính (`per:pham_minh_chinh`) | Võ Thị Ánh Xuân (`per:vo_thi_anh_xuan`) | 1 | 1 |

#### `LANH_DAO_TRUC_TIEP` — 4 cặp 2 chiều (8 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Châu Ngọc Tuấn (`per:chau_ngoc_tuan`) | Hồ Văn Niên (`per:ho_van_nien`) | 1 | 1 |
| 2 | Đặng Xuân Phong (`per:dang_xuan_phong_chinh_khach`) | Vũ Xuân Cường (`per:vu_xuan_cuong`) | 1 | 1 |
| 3 | Nguyễn Hồng Lĩnh (`per:nguyen_hong_linh`) | Nguyễn Văn Thọ (`per:nguyen_van_tho_chinh_khach`) | 1 | 1 |
| 4 | Nguyễn Sinh Hùng (`per:nguyen_sinh_hung`) | Nguyễn Tấn Dũng (`per:nguyen_tan_dung`) | 1 | 1 |

#### `BO_NHIEM` — 3 cặp 2 chiều (6 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Hoàng Trung (`per:news:hoang_trung`) | Phạm Minh Chính (`per:pham_minh_chinh`) | 1 | 2 |
| 2 | Phạm Hoài Nam (`per:pham_hoai_nam`) | Vũ Hải Sản (`per:vu_hai_san`) | 1 | 1 |
| 3 | Phan Chí Hiếu (`per:phan_chi_hieu`) | Trần Tiến Dũng (`per:tran_tien_dung_nam_dinh`) | 1 | 1 |

#### `CHU_TRI` — 2 cặp 2 chiều (4 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Trần Thanh Mẫn (`per:tran_thanh_man`) | Vương Đình Huệ (`per:vuong_dinh_hue`) | 4 | 3 |
| 2 | Nguyễn Xuân Phúc (`per:nguyen_xuan_phuc`) | Tô Lâm (`per:to_lam`) | 1 | 1 |

#### `CHI_DAO` — 1 cặp 2 chiều (2 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Phan Đình Trạc (`per:phan_dinh_trac`) | Trương Thị Mai (`per:truong_thi_mai`) | 1 | 1 |

#### `DIEU_DONG` — 1 cặp 2 chiều (2 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Phan Chí Hiếu (`per:phan_chi_hieu`) | Trần Tiến Dũng (`per:tran_tien_dung_nam_dinh`) | 1 | 1 |

#### `MIEN_NHIEM` — 1 cặp 2 chiều (2 cạnh)

| # | Thực thể A | Thực thể B | Trọng số A→B | Trọng số B→A |
|---:|---|---|---:|---:|
| 1 | Võ Văn Thưởng (`per:vo_van_thuong`) | Vương Đình Huệ (`per:vuong_dinh_hue`) | 2 | 1 |

## 4. Tóm tắt Hướng Xử lý / Sửa đổi Áp dụng

1. Chuẩn hóa bảng phân loại đối xứng vs có hướng tại `extraction/relation_schema.py` (`SYMMETRIC_RELS` vs `DIRECTED_RELS`).
2. Trong `extraction/event_identity.py`: sắp xếp cặp `(src, dst)` trước khi băm `assertion_id` cho quan hệ đối xứng để gộp sự kiện A↔B và B↔A.
3. Trong `extraction/relations.py`: sửa `THAM_DU_CUNG` từ mô hình sao (`lead → others`) sang clique (mọi cặp `i < j` đồng tham dự) và chuẩn hóa thứ tự cặp đối xứng khi xuất.
4. Trong `graph/build_graph.py`: chuẩn hóa `(min(src, dst), max(src, dst))` cho quan hệ đối xứng trong `add_pp_edge`, gộp trọng số hai chiều và xuất thêm cột `directed` (`True`/`False`).
5. Trong `stats/sna_analysis.py` và `stats/graph_stats.py`: tách riêng đồ thị có hướng (chỉ gồm `DIRECTED_RELS`) để tính `in_degree`, `out_degree` và `pagerank_dir`; giữ toàn bộ cạnh trên đồ thị vô hướng `U`.
6. Trong `graph/validate_graph.py` và `rag/graph_rag.py`: kiểm định chuẩn hóa cạnh đối xứng và cập nhật prompt Text2Cypher truy vấn không mũi tên cho quan hệ đối xứng.
