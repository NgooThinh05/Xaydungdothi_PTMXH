# BÁO CÁO THỰC NGHIỆM MỞ RỘNG: BENCHMARK TRÍCH XUẤT SỰ KIỆN `ViGov-EventBench-600` (600 CÂU)

- **Quy mô:** **600 câu** (520 câu sự kiện dương tính thuộc 11 loại quan hệ + **80 câu đối chứng âm tính khó `NONE`**) từ **28 tên miền báo chí**.
- **Phân chia độc lập cấp bài báo (`SHA-256(url)`):** Dev = **389 câu** · Unseen-Article Test = **211 câu**.
- **Phân tầng nguồn báo & thời gian:** `baochinhphu.vn` (447) vs. Báo ngoài Chính phủ (153); Giai đoạn `2021–2025` (354) vs. `2026` (246).
- **Tốc độ xử lý:** **605.9 câu/giây** (0.99s / 600 câu).

## 1. Kết quả Tổng hợp & Ablation

| Cấu hình Pipeline | Precision | Recall | F1-Score | Specificity (`NONE`) | Accuracy Tổng |
|---|---:|---:|---:|---:|---:|
| **Full Hybrid Pipeline (`vnpol_ie`)** | **100.00%** | **97.69%** | **98.83%** | **100.00%** | **98.00%** |
| — Bỏ từ điển Gazetteer (`w/o Gazetteer`) | 100.00% | 12.31% | 21.92% | 100.00% | 24.00% |
| — Bỏ đồng vị ngữ & đồng tham chiếu chức danh (`w/o Title-Coref`) | 100.00% | 70.77% | 82.88% | 100.00% | 74.67% |

- **Gán Chủ thể (`Agent`):** **93.82%** (471/502)
- **Gán Đối tượng (`Target`):** **92.74%** (460/496)

## 2. Kết quả Tổng quát hóa theo Tập Chia (Holdout, Nguồn báo, Thời gian, Lỗ hổng Ngôn ngữ)

| Phân nhóm Kiểm định | Số câu | Precision | Recall | F1-Score | Accuracy |
|---|---:|---:|---:|---:|---:|
| `comp:Loophole` | 100 | 100.00% | 98.00% | **98.99%** | 98.00% |
| `comp:Negative_Control` | 80 | 0.00% | 0.00% | **0.00%** | 100.00% |
| `comp:Standard` | 343 | 100.00% | 97.67% | **98.82%** | 97.67% |
| `comp:Standard_Curated` | 77 | 100.00% | 97.40% | **98.68%** | 97.40% |
| `doc:dev` | 389 | 100.00% | 97.65% | **98.81%** | 97.94% |
| `doc:test` | 211 | 100.00% | 97.78% | **98.88%** | 98.10% |
| `dom:baochinhphu` | 447 | 100.00% | 97.30% | **98.63%** | 97.54% |
| `dom:non_gov_press` | 153 | 100.00% | 99.12% | **99.56%** | 99.35% |
| `time:2021_2025` | 354 | 100.00% | 97.13% | **98.55%** | 97.46% |
| `time:2026` | 246 | 100.00% | 98.54% | **99.27%** | 98.78% |

## 3. Precision / Recall / F1 theo Từng Loại Sự kiện (11 Predicates)

| Loại Sự kiện | Gold | Predicted | TP | Precision | Recall | F1-Score |
|---|---:|---:|---:|---:|---:|---:|
| `BAO_CAO_DE_XUAT` | 14 | 19 | 13 | 68.42% | 92.86% | **78.79%** |
| `BO_NHIEM` | 98 | 142 | 98 | 69.01% | 100.00% | **81.67%** |
| `CHI_DAO` | 117 | 117 | 114 | 97.44% | 97.44% | **97.44%** |
| `CHU_TRI` | 65 | 65 | 62 | 95.38% | 95.38% | **95.38%** |
| `DIEU_DONG` | 57 | 82 | 55 | 67.07% | 96.49% | **79.14%** |
| `KIEM_TRA` | 18 | 18 | 18 | 100.00% | 100.00% | **100.00%** |
| `KY_LUAT` | 79 | 80 | 79 | 98.75% | 100.00% | **99.37%** |
| `LAM_VIEC_VOI` | 19 | 18 | 17 | 94.44% | 89.47% | **91.89%** |
| `MIEN_NHIEM` | 18 | 19 | 18 | 94.74% | 100.00% | **97.30%** |
| `PHOI_HOP` | 27 | 27 | 26 | 96.30% | 96.30% | **96.30%** |
| `THANH_TRA` | 8 | 8 | 8 | 100.00% | 100.00% | **100.00%** |

## 4. Precision / Recall / F1 trên 8 Tham số Chi tiết của Sự kiện

| Tham số (`Slot`) | Gold | Strict P | Strict R | Strict F1 | Relaxed P | Relaxed R | Relaxed F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `urgency` | 38 | 78.57% | 86.84% | 82.50% | 78.57% | 86.84% | **82.50%** |
| `action_content` | 163 | 30.81% | 37.42% | 33.80% | 67.68% | 82.21% | **74.24%** |
| `deadline` | 22 | 88.89% | 72.73% | 80.00% | 100.00% | 81.82% | **90.00%** |
| `appoint_type` | 156 | 90.97% | 90.38% | 90.68% | 90.97% | 90.38% | **90.68%** |
| `role` | 147 | 92.96% | 89.80% | 91.35% | 97.89% | 94.56% | **96.19%** |
| `tenure` | 82 | 95.06% | 93.90% | 94.48% | 95.06% | 93.90% | **94.48%** |
| `legal_doc` | 104 | 98.98% | 93.27% | 96.04% | 98.98% | 93.27% | **96.04%** |
| `penalty_form` | 48 | 84.31% | 89.58% | 86.87% | 86.27% | 91.67% | **88.89%** |
