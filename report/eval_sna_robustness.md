# BÁO CÁO KIỂM ĐỊNH ĐỘ BỀN SNA: MÔ HÌNH NULL MONTE CARLO, ĐỘ NHẠY CẠNH `THAM_DU_CUNG` & THIÊN LỆCH BÁO CHÍ

## 1. Kiểm định Thế giới nhỏ với 2 Mô hình Null Network ($n_{\text{MC}} = 30$ lượt độc lập)

| Mô hình Đồ thị / Null Model | Tỷ lệ GCC (%) | Đường đi ngắn nhất $L_{\text{GCC}}$ | Hệ số phân cụm $C_{\text{GCC}}$ | Transitivity $T$ | Small-Worldness $\sigma$ |
|---|---:|---:|---:|---:|---:|
| **Đồ thị thực tế `:Person` ($G_u$, 6,401 nút, 26,146 cạnh đơn)** | **100.00%** | **3.6923** | **0.5055** | **0.0862** | — |
| Chuẩn Erdős–Rényi Lý thuyết $G(N, p)$ | — | 4.1727 | 0.00128 | — | **447.61** |
| Mô phỏng Erdős–Rényi $G(N, M)$ ($n=30$) | 99.98 ± 0.02% | 4.4134 ± 0.0019 | 0.00130 ± 0.00015 | 0.00130 | **471.56 ± 55.12** |
| **Maslov–Sneppen Bảo toàn bậc ($n=30$)** | 99.95 ± 0.03% | 3.3616 ± 0.0061 | 0.07011 ± 0.00186 | 0.02576 | **6.57 ± 0.17** |

## 2. Phân tích Độ nhạy Cấu trúc & Kiểm soát Phép chiếu Clique

| Chế độ Đồ thị | Cạnh phân loại | Cạnh đơn $M$ | Quy mô GCC (%) | $L_{\text{GCC}}$ | $C_{\text{GCC}}$ | $\sigma_{\text{ER,GCC}}$ | $\sigma_{\text{DP,GCC}}$ | Modularity $Q$ | $k_{\max}$ | Tương quan PR $\rho$ (Top-20) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. Structural Only (no SU_KIEN)** | 9,106 | 7,898 | 1,677 (26.2%) | 3.853 | **0.5215** | 85.99 | **8.51** | 0.5810 | 14 | 0.612 (10/20) |
| **B. Substantive (w/o THAM_DU_CUNG)** | 12,742 | 10,067 | 2,194 (34.3%) | 3.412 | **0.4376** | 109.33 | **4.71** | 0.4639 | 19 | 0.615 (16/20) |
| **C. Pure Dyadic (no Clique Projections)** | 9,030 | 6,661 | 1,696 (26.5%) | 3.060 | **0.2837** | 72.39 | **1.57** | 0.4100 | 19 | 0.511 (15/20) |
| **D. Full Graph (All 17 Relations)** | 29,685 | 26,146 | 6,401 (100.0%) | 3.692 | **0.5055** | 447.61 | **6.57** | 0.4728 | 29 | 1.000 (20/20) |

## 2b. Phân tích Động theo Lát cắt Thời gian Trước vs. Sau Sáp nhập Hành chính 2025

| Giai đoạn | Nút hoạt động | Cạnh phân loại | GCC (%) | $L_{\text{GCC}}$ | $C_{\text{GCC}}$ | Cộng đồng Louvain ($Q$) | $k_{\max}$ | Top-5 PageRank |
|---|---:|---:|---:|---:|---:|---|---:|---|
| **Pre-Merger (2021-08 to 2025-06)** | 3,209 | 13,553 | 3,154 (98.3%) | 3.331 | 0.4315 | 29 (0.4577) | 21 | Phạm Minh Chính, Vương Đình Huệ, Tô Lâm, Nguyễn Phú Trọng, Trần Hồng Hà |
| **Post-Merger (2025-07 to 2026-12)** | 5,024 | 18,474 | 4,909 (97.7%) | 4.147 | 0.5097 | 43 (0.5564) | 20 | Phạm Minh Chính, Lê Minh Hưng, Tô Lâm, Trần Thanh Mẫn, Phạm Gia Túc |

## 3. Định lượng Thiên lệch Độ phủ Báo chí (Media-Salience Audit)

- **Hệ số bất bình đẳng Gini:** Lượt nhắc báo chí `Gini = 0.8248`; Bậc đồ thị `Gini = 0.5854` (Top 1% nút chiếm `21.47%` tổng bậc).
- **Tương quan hạng Spearman với tần suất xuất hiện trên báo:** Degree `ρ = 0.7190`, PageRank `ρ = 0.6410`, Betweenness `ρ = 0.7124`.
