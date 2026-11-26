# PHẦN 2: KẾT QUẢ PHÂN TÍCH MẠNG XÃ HỘI (SNA) — ĐỒ THỊ ĐỒNG NHẤT 1 LOẠI NÚT (`Person`)

## 1. Tổng quan Quy mô & Cấu trúc Mạng lưới
- **Mô hình đồ thị:** Đồ thị đồng nhất 1 loại đỉnh (**`Person`: 2,325 chính trị gia/lãnh đạo**, 100% thuộc Thành phần liên thông lớn nhất GCC, **0 nút cô lập**).
- **Quy mô cạnh:** **25,398** cạnh có hướng có trọng số (**20,513** cạnh vô hướng đơn), chia làm **4 nhóm cạnh chính** (**16** loại quan hệ chi tiết):
  1. **Cạnh Chức vụ (`CHUC_VU`):** **10,720** cạnh (`CUNG_CHUC_VU`, `LANH_DAO_TRUC_TIEP`, `KE_NHIEM`, `CAP_PHO`)
  2. **Cạnh Cơ quan (`CO_QUAN`):** **6,252** cạnh (`CUNG_CO_QUAN`, `PHOI_HOP`)
  3. **Cạnh Sự kiện (`SU_KIEN`):** **3,964** cạnh (`CHI_DAO`, `CHU_TRI`, `BO_NHIEM`, `DIEU_DONG`, `KY_LUAT`, `LAM_VIEC_VOI`, `MIEN_NHIEM`, `KIEM_TRA`)
  4. **Cạnh Địa phương (`DIA_PHUONG`):** **4,462** cạnh (`DONG_HUONG`, `CUNG_DIA_PHUONG`)

---

## 2. Chứng minh Tính chất Thế giới nhỏ (Small-World Network)

Trên đồ thị đồng nhất 1-mode `Person ↔ Person` ($N$ nút, $M$ cạnh đơn, bậc trung bình $\langle k \rangle = 2M/N$), đối chiếu với mô hình ngẫu nhiên **Erdős–Rényi $G(N, p)$**:
$$L_{\text{rand}} \approx \frac{\ln(N)}{\ln(\langle k \rangle)}, \qquad C_{\text{rand}} \approx \frac{\langle k \rangle}{N}, \qquad \sigma = \frac{C / C_{\text{rand}}}{L / L_{\text{rand}}}$$

| Chỉ số Toán học | Mạng Chính trị gia Thực tế (`Person`) | Chuẩn Ngẫu nhiên Erdős–Rényi (Lý thuyết / Mô phỏng) | Tỷ số Đối chiếu |
|---|---:|---:|---:|
| Số nút liên thông ($N$) | **2,325** (100% mạng) | 2,325 | 1.00× |
| Số cạnh vô hướng đơn ($M$) | **20,513** | 20,513 | 1.00× |
| Bậc trung bình ($\langle k \rangle$) | **17.65** | 17.65 | 1.00× |
| Đường đi ngắn nhất TB ($L$) | **3.070 bước** | 2.700 / 2.956 | $\lambda = L/L_{\text{rand}} = 1.14$ |
| Đường kính mạng (Diameter) | **9 bước** | – | – |
| Hệ số phân cụm TB ($C$) | **0.5292** (60.1% tam giác đóng) | 0.00759 / 0.00758 | **$\gamma = C/C_{\text{rand}} = 69.7\times$** |
| Transitivity toàn cục | **0.2117** | – | – |
| **Chỉ số Thế giới nhỏ ($\sigma$)** | **$\sigma = 61.34$** (Mô phỏng: **67.22**) | Ngưỡng Small-World: $\sigma > 1$ | **Vượt ngưỡng 61 lần** |

**Kết luận chứng minh:** Nhờ thiết kế đồ thị đồng nhất 1 loại nút `Person`, các tam giác đồng nghiệp – chức vụ – chỉ đạo khép kín tự nhiên giúp hệ số phân cụm đạt **$C = 0.5292$** (cao gấp **69.7 lần** đồ thị ngẫu nhiên cùng quy mô), trong khi khoảng cách trung bình giữa 2 chính trị gia bất kỳ trên cả nước chỉ là **$L = 3.07$ bước** ($\approx L_{\text{rand}} = 2.70$). Chỉ số **$\sigma = 61.34 \gg 1$** khẳng định chặt chẽ tính chất **Thế giới nhỏ (Small-World)**.

![Small World](figures/sna_small_world.png)

---

## 3. Xếp hạng Node `Person` (PageRank, Betweenness Centrality, Out-Degree vs In-Degree)

### 3.1. Top 15 Chính trị gia theo PageRank (Tầm ảnh hưởng toàn mạng)
| # | Chính trị gia | Chức vụ / Cơ quan tiêu biểu | PageRank | Betweenness | Bậc (Đơn) | Out-Degree | In-Degree | k-Core | Cộng đồng |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | **Phạm Minh Chính** | Thủ tướng · Chính phủ nước; Bí thư · Đảng ủy Chính phủ | **0.02441** | 0.09090 | 410 | 574 | 82 | 29 | C0 |
| 2 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.02378** | 0.14117 | 498 | 814 | 97 | 29 | C0 |
| 3 | **Trần Hồng Hà** | Phó Thủ tướng · Chính phủ; Bộ trưởng · Bộ Tài nguyên và Môi trường | **0.01202** | 0.03208 | 226 | 183 | 74 | 29 | C0 |
| 4 | **Đoàn Hồng Phong** | Tổng Thanh tra · Chính phủ Việt Nam; Ủy viên · Trung ương Đảng | **0.01168** | 0.06085 | 349 | 383 | 69 | 29 | C0 |
| 5 | **Tô Lâm** | Tổng Bí thư · Ban Chấp hành Trung ương; Chủ tịch nước · Cộng hòa xã hội chủ nghĩa Việt Nam | **0.01136** | 0.10856 | 404 | 482 | 69 | 29 | C4 |
| 6 | **Đỗ Đức Duy** | Bộ trưởng · Bộ Nông nghiệp và Môi trường; Bộ trưởng · Bộ Tài nguyên và Môi trường | **0.00844** | 0.00852 | 125 | 89 | 106 | 29 | C0 |
| 7 | **Trần Thanh Mẫn** | Chủ tịch · Quốc hội nước; Chủ tịch · Quyền Chủ tịch Quốc hội | **0.00752** | 0.07581 | 314 | 350 | 53 | 28 | C1 |
| 8 | **Đinh Tiến Dũng** | Bí thư · Thành ủy Hà Nội; Bộ trưởng · Bộ Tài chính Việt Nam | **0.00688** | 0.00778 | 114 | 87 | 84 | 29 | C0 |
| 9 | **Bùi Văn Khắng** | Phó Bí thư · Thành ủy Quảng Ninh; Chủ tịch · Ủy ban nhân dân thành phố Quảng Ninh | **0.00688** | 0.00582 | 102 | 88 | 79 | 29 | C0 |
| 10 | **Bùi Quang Bền** | Bí thư · Tỉnh ủy Kiên Giang; Thứ trưởng · Bộ Công an Việt Nam | **0.00570** | 0.01264 | 118 | 94 | 72 | 29 | C0 |
| 11 | **Bùi Quang Thanh** | Chánh Thanh tra · Bộ Công an; Giám đốc · Công an tỉnh Nghệ An | **0.00556** | 0.00588 | 108 | 83 | 72 | 29 | C0 |
| 12 | **Vương Đình Huệ** | Chủ tịch · Quốc hội; Phó Thủ tướng · Chính phủ | **0.00516** | 0.07439 | 287 | 282 | 22 | 23 | C1 |
| 13 | **Hồ Quốc Dũng** | Phó Thủ tướng · Chính phủ; Ủy viên · Trung ương Đảng | **0.00501** | 0.00749 | 106 | 124 | 28 | 32 | C0 |
| 14 | **Bùi Thị Minh Hoài** | Chủ tịch · Ủy ban Trung ương; Bí thư · Thành ủy Hà Nội | **0.00489** | 0.02630 | 194 | 245 | 35 | 28 | C9 |
| 15 | **Nguyễn Ngọc Toàn** | Trợ lý Ủy viên Bộ Chính trị, Bộ trưởng; Cục trưởng · Cục Công tác Đảng và công tác chính trị, Bộ Công an (lần 3) | **0.00468** | 0.01115 | 143 | 197 | 28 | 25 | C4 |

### 3.2. Top 10 Chính trị gia Cầu nối (Betweenness Centrality cao nhất)
| # | Chính trị gia | Chức vụ / Cơ quan | Betweenness | PageRank | Bậc | Cộng đồng |
|---:|---|---|---:|---:|---:|---|
| 1 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.14117** | 0.02378 | 498 | C0 (Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính)) |
| 2 | **Tô Lâm** | Tổng Bí thư · Ban Chấp hành Trung ương; Chủ tịch nước · Cộng hòa xã hội chủ nghĩa Việt Nam | **0.10856** | 0.01136 | 404 | C4 (Khối Lãnh đạo Đảng Trung ương (Tô Lâm, Trần Lưu Quang)) |
| 3 | **Phạm Minh Chính** | Thủ tướng · Chính phủ nước; Bí thư · Đảng ủy Chính phủ | **0.09090** | 0.02441 | 410 | C0 (Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính)) |
| 4 | **Trần Thanh Mẫn** | Chủ tịch · Quốc hội nước; Chủ tịch · Quyền Chủ tịch Quốc hội | **0.07581** | 0.00752 | 314 | C1 (Khối Quốc hội – Lập pháp & Ủy ban QH (Trần Thanh Mẫn, Vương Đình Huệ)) |
| 5 | **Vương Đình Huệ** | Chủ tịch · Quốc hội; Phó Thủ tướng · Chính phủ | **0.07439** | 0.00516 | 287 | C1 (Khối Quốc hội – Lập pháp & Ủy ban QH (Trần Thanh Mẫn, Vương Đình Huệ)) |
| 6 | **Đoàn Hồng Phong** | Tổng Thanh tra · Chính phủ Việt Nam; Ủy viên · Trung ương Đảng | **0.06085** | 0.01168 | 349 | C0 (Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính)) |
| 7 | **Nguyễn Phú Trọng** | Tổng Bí thư · Ban Chấp hành Trung ương; Chủ tịch nước · Cộng hòa xã hội chủ nghĩa Việt Nam | **0.04620** | 0.00432 | 257 | C2 (Khối Quốc hội – Lập pháp & Ủy ban QH (Nguyễn Phú Trọng, Nguyễn Xuân Phúc)) |
| 8 | **Trần Hồng Hà** | Phó Thủ tướng · Chính phủ; Bộ trưởng · Bộ Tài nguyên và Môi trường | **0.03208** | 0.01202 | 226 | C0 (Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính)) |
| 9 | **Bùi Thị Minh Hoài** | Chủ tịch · Ủy ban Trung ương; Bí thư · Thành ủy Hà Nội | **0.02630** | 0.00489 | 194 | C9 (Cụm Lãnh đạo Địa phương: Hà Tĩnh, Thanh Hóa (Bùi Thị Minh Hoài, Đinh Thế Huynh)) |
| 10 | **Nguyễn Hòa Bình** | Phó Bí thư Thường trực · Đảng bộ Chính phủ Việt Nam; Phó Thủ tướng Thường trực · Chính phủ | **0.02089** | 0.00318 | 157 | C0 (Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính)) |

![Top Rankings](figures/sna_top_rankings.png)

---

## 4. Phát hiện Cộng đồng (Louvain) & Bóc tách Hạt nhân (k-Core)

- **Thuật toán Louvain:** Phát hiện **18 cộng đồng** với **Modularity $Q = 0.4603$**.
- **Phân rã Hạt nhân k-Core:** Lõi cực đại đạt **$k_{\max} = 32$** gồm **33 chính trị gia hạt nhân**.

### 4.1. Top 10 Cộng đồng Chính trị gia lớn nhất
| ID | Tên Cộng đồng | Số nút `Person` | Tỷ lệ mạng | Top Lãnh đạo Trung tâm (Hubs) |
|:---:|---|---:|---:|---|
| **C0** | Khối Điều hành Chính phủ & Bộ Ngành TW (Lê Minh Hưng, Phạm Minh Chính) | 399 | 17.2% | **Phạm Minh Chính** (410), **Lê Minh Hưng** (498), **Trần Hồng Hà** (226), **Đoàn Hồng Phong** (349) |
| **C1** | Khối Quốc hội – Lập pháp & Ủy ban QH (Trần Thanh Mẫn, Vương Đình Huệ) | 260 | 11.2% | **Trần Thanh Mẫn** (314), **Vương Đình Huệ** (287), **Lê Quang Mạnh** (53), **Lê Tấn Tới** (79) |
| **C2** | Khối Quốc hội – Lập pháp & Ủy ban QH (Nguyễn Phú Trọng, Nguyễn Xuân Phúc) | 233 | 10.0% | **Nguyễn Phú Trọng** (257), **Nguyễn Thị Kim Ngân** (128), **Nguyễn Xuân Phúc** (128), **Nguyễn Tấn Dũng** (77) |
| **C3** | Cụm Lãnh đạo Địa phương: Thành phố Hồ Chí Minh, Tây Ninh (Nguyễn Văn Nên, Phan Văn Mãi) | 205 | 8.8% | **Nguyễn Văn Nên** (85), **Phan Văn Mãi** (78), **Ngô Chí Cường** (44), **Dương Anh Đức** (49) |
| **C4** | Khối Lãnh đạo Đảng Trung ương (Tô Lâm, Trần Lưu Quang) | 198 | 8.5% | **Tô Lâm** (404), **Nguyễn Ngọc Toàn** (143), **Trần Lưu Quang** (145), **Lê Minh Trí** (96) |
| **C5** | Khối Quốc phòng – Quân đội nhân dân (Phan Văn Giang, Ngô Xuân Lịch) | 187 | 8.0% | **Phan Văn Giang** (116), **Phùng Quang Thanh** (51), **Ngô Xuân Lịch** (57), **Hoàng Xuân Chiến** (32) |
| **C6** | Khối Công an – An ninh & Nội chính (Lương Tam Quang, Trần Đức Thắng) | 175 | 7.5% | **Lương Tam Quang** (110), **Lê Ngọc Châu** (56), **Trần Đức Thắng** (76), **Nguyễn Văn Thanh** (70) |
| **C7** | Cụm Lãnh đạo Địa phương: Phú Yên, Vĩnh Phúc (Trần Duy Đông, Dương Văn An) | 123 | 5.3% | **Phạm Đại Dương** (38), **Trần Duy Đông** (51), **Dương Văn An** (46), **Nguyễn Hoài Anh** (39) |
| **C8** | Khối Quốc hội – Lập pháp & Ủy ban QH (Đỗ Văn Chiến, Hầu A Lềnh) | 108 | 4.6% | **Đỗ Văn Chiến** (133), **Nguyễn Phi Long** (64), **Hà Thị Nga** (62), **Nguyễn Đình Khang** (58) |
| **C9** | Cụm Lãnh đạo Địa phương: Hà Tĩnh, Thanh Hóa (Bùi Thị Minh Hoài, Đinh Thế Huynh) | 94 | 4.0% | **Bùi Thị Minh Hoài** (194), **Đinh Thế Huynh** (113), **Nguyễn Văn Út** (38), **Nguyễn Hồng Phong** (41) |

![Communities and k-Core](figures/sna_communities_kcore.png)

![Degree Distribution](figures/sna_degree_distribution.png)
