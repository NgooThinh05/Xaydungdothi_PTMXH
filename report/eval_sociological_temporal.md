# Phân tích Tiến hóa Mạng theo Thời gian (2021–2026) & Xã hội học Mạng Định lượng

## 1. Tiến hóa Mạng lưới theo 4 Giai đoạn Thể chế (Active Bitemporal Network)
| Giai đoạn | Active N | Simple M | Typed Events | GCC (%) | L_GCC | C_GCC | Comms (Q) | k_max | Assort. r | Top-3 PageRank |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Era 1: 13th Congress Consolidation (2021–2023) | 2,494 | 8,235 | 15,370 | 98.3% | 3.473 | 0.4069 | 38 (0.4854) | 21 | -0.1196 | Phạm Minh Chính, Vương Đình Huệ, Nguyễn Phú Trọng |
| Era 2: Leadership Transition & Discipline Wave (2024) | 1,704 | 6,197 | 10,012 | 96.0% | 3.402 | 0.4114 | 24 (0.4732) | 19 | -0.1368 | Phạm Minh Chính, Trần Thanh Mẫn, Vương Đình Huệ |
| Era 3: Pre-Merger Ministry Restructuring (H1 2025) | 1,541 | 5,206 | 7,171 | 94.8% | 3.585 | 0.3710 | 33 (0.5051) | 17 | -0.0933 | Phạm Minh Chính, Trần Thanh Mẫn, Tô Lâm |
| Era 4: Post-Merger Consolidation (H2 2025–2026) | 5,093 | 18,379 | 30,811 | 96.7% | 4.032 | 0.5101 | 48 (0.5463) | 25 | -0.0444 | Lê Minh Hưng, Phạm Minh Chính, Tô Lâm |

## 2. Động học Chuỗi Sự kiện theo Năm (2022–2026, Events-Only Snapshots)
| Năm | Active N | Simple M | L_GCC | C_GCC | Q | CHI_DAO | BO_NHIEM | DIEU_DONG | MIEN_NHIEM | KY_LUAT | KE_NHIEM | PHOI_HOP | BAO_CAO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 | 1,508 | 3,840 | 4.153 | 0.3504 | 0.5506 | 322 | 233 | 94 | 12 | 134 | 85 | 123 | 176 |
| 2023 | 1,242 | 3,176 | 3.918 | 0.3804 | 0.5057 | 366 | 133 | 46 | 11 | 84 | 83 | 134 | 233 |
| 2024 | 1,243 | 3,083 | 3.504 | 0.3409 | 0.4932 | 644 | 190 | 45 | 47 | 150 | 221 | 307 | 364 |
| 2025 | 1,688 | 4,595 | 3.679 | 0.4381 | 0.5452 | 940 | 669 | 276 | 51 | 29 | 334 | 455 | 367 |
| 2026 | 4,248 | 11,705 | 4.613 | 0.4895 | 0.6354 | 906 | 548 | 221 | 27 | 107 | 172 | 651 | 729 |

### Luân chuyển Nút & Cạnh giữa các năm (Events-Only)
| Chuyển tiếp | Nút chung | Nút mới | Nút rời | Node Jaccard | Retention | Edge Jaccard | Top-20 PR Overlap | Shared PR Spearman ρ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2022 → 2023 | 472 | 770 | 1,036 | 0.2072 | 0.3130 | 0.0566 | 11/20 | 0.5057 |
| 2023 → 2024 | 512 | 731 | 730 | 0.2595 | 0.4122 | 0.0663 | 16/20 | 0.4212 |
| 2024 → 2025 | 609 | 1,079 | 634 | 0.2623 | 0.4899 | 0.0551 | 9/20 | 0.3405 |
| 2025 → 2026 | 1,067 | 3,181 | 621 | 0.2191 | 0.6321 | 0.0389 | 7/20 | 0.3706 |

## 3. Phân tầng Lõi–Bán lõi–Ngoại vi (Borgatti–Everett Block Model)
| Tầng | Nút (%) | Bậc TB | PageRank (%) | Mật độ nội khối | Burt Eff. Size | Burt Constraint (med) |
|---|---:|---:|---:|---:|---:|---:|
| Inner Core (k=29) | 47 (0.73%) | 192.0 | 21.62% | **77.706%** (840 edges) | 173.73 | 0.0155 |
| Semi-Periphery (10<=k<=28) | 293 (4.58%) | 41.11 | 20.19% | **4.659%** (1,993 edges) | 33.36 | 0.046 |
| Periphery (k<=9) | 6,061 (94.69%) | 5.15 | 58.19% | **0.058%** (10,589 edges) | 3.23 | 0.3958 |

## 4. Assortativity, Đồng nhất Thể chế (Krackhardt E–I) & Luân chuyển Cán bộ
- **Degree Assortativity ($r$):** Full `-0.0792` | Substantive `-0.0974` | Pure Dyadic `-0.1982` | Structural Only `-0.0466`
- **Krackhardt E–I Index (5 khối thể chế, 14,518 cạnh có thuộc tính):** `EI = +0.0738` (External 7,795 vs Internal 6,723)
- **Krackhardt E–I Index (Trung ương vs Địa phương, 14,518 cạnh):** `EI = -0.4436` (Cross-tier 4,039 vs Same-tier 10,479)
- **Luân chuyển cán bộ (Cadre Circulation TW ↔ Địa phương):** `24/47` (51.06%) lãnh đạo trong **29-Core**, `28/50` (56.0%) trong **Top-50 PageRank**, và `345/1029` (33.53%) toàn bộ hồ sơ Wikipedia có lịch sử công tác cả ở Trung ương lẫn Địa phương.

## 5. Vai trò Môi giới Gould–Fernandez (Đồ thị Có hướng Thực chất) & Đa tầng Quan hệ
- Tổng số bộ ba môi giới mở ($a \to b \to c$, $a \not\to c$): **206,526** — coordinator: `22,549` (10.92%), itinerant: `21,864` (10.59%), gatekeeper: `45,027` (21.8%), representative: `46,370` (22.45%), liaison: `70,716` (34.24%)
- **Đa tầng quan hệ (Multiplexity):** `2,407/26,146` (9.21%) cặp chia sẻ $\ge 2$ loại quan hệ; `13.75%` cặp có cạnh cấu trúc cũng đồng thời xuất hiện cạnh sự kiện báo chí.
- **Hồ sơ mạng lưới kỷ luật (`KY_LUAT`):** `216` cá nhân bị kỷ luật có bậc TB `12.25` (so với `8.03` ở nhóm còn lại) và $k$-core TB `6.37` (so với `4.6`), trong đó `3` người thuộc 29-Core.
