# PHẦN 2: KẾT QUẢ PHÂN TÍCH MẠNG XÃ HỘI (SNA) — ĐỒ THỊ ĐỒNG NHẤT 1 LOẠI NÚT (`Person`)

## 1. Tổng quan Quy mô & Cấu trúc Mạng lưới
- **Mô hình đồ thị:** 6,471 đỉnh `Person`, gồm **6,471 hồ sơ có căn cứ định danh** và 0 hồ sơ cần rà soát. Thành phần liên thông lớn nhất có 6,471 đỉnh. Có 0 người chưa có cạnh.
- **Quy mô cạnh:** **30,302** cạnh tổng hợp (**8,359** cạnh có hướng thuộc quan hệ bất đối xứng + **21,943** cạnh vô hướng thuộc quan hệ đối xứng; **27,066** cạnh vô hướng đơn), chia làm **4 nhóm cạnh hoạt động** (**17** loại quan hệ chi tiết):
  1. **Cạnh Chức vụ (`CHUC_VU`):** **7,265** cạnh (`CUNG_CHUC_VU`, `LANH_DAO_TRUC_TIEP`, `KE_NHIEM`, `CAP_PHO`)
  2. **Cạnh Cơ quan (`CO_QUAN`):** **2,209** cạnh (`CUNG_CO_QUAN`, `PHOI_HOP`)
  3. **Cạnh Sự kiện (`SU_KIEN`):** **20,784** cạnh (`CHI_DAO`, `CHU_TRI`, `BO_NHIEM`, `DIEU_DONG`, `KY_LUAT`, `LAM_VIEC_VOI`, `MIEN_NHIEM`, `KIEM_TRA`, `BAO_CAO_DE_XUAT`, `TIEP_GAP_MAT`, `THAM_DU_CUNG`)
  4. **Cạnh Địa phương (`DIA_PHUONG`):** **44** cạnh (`DONG_HUONG`, `CUNG_DIA_PHUONG`)

---

## 2. Chứng minh Tính chất Thế giới nhỏ (Small-World Network)

Phân tích thành phần liên thông lớn nhất của đồ thị `Person ↔ Person` ($N$ nút, $M$ cạnh đơn), đối chiếu với mô hình ngẫu nhiên **Erdős–Rényi $G(N, p)$**.
$$L_{\text{rand}} \approx \frac{\ln(N)}{\ln(\langle k \rangle)}, \qquad C_{\text{rand}} \approx \frac{\langle k \rangle}{N}, \qquad \sigma = \frac{C / C_{\text{rand}}}{L / L_{\text{rand}}}$$

| Chỉ số Toán học | Mạng Chính trị gia Thực tế (`Person`) | Chuẩn Ngẫu nhiên Erdős–Rényi (Lý thuyết / Mô phỏng) | Tỷ số Đối chiếu |
|---|---:|---:|---:|
| Số nút trong GCC ($N$) | **6,471** (100.0% mạng) | 6,471 | 1.00× |
| Số cạnh vô hướng đơn ($M$) | **27,066** | 27,066 | 1.00× |
| Bậc trung bình ($\langle k \rangle$) | **8.37** | 8.37 | 1.00× |
| Đường đi ngắn nhất TB ($L$) | **3.725 bước** | 4.131 / 4.344 | $\lambda = L/L_{\text{rand}} = 0.90$ |
| Đường kính mạng (Diameter) | **11 bước** | – | – |
| Hệ số phân cụm TB ($C$) | **0.5033** | 0.00129 / 0.00134 | **$\gamma = C/C_{\text{rand}} = 389.4\times$** |
| Transitivity toàn cục | **0.0855** | – | – |
| **Chỉ số Thế giới nhỏ ($\sigma$)** | **$\sigma = 431.77$** (Mô phỏng: **438.71**) | Ngưỡng Small-World: $\sigma > 1$ | **Vượt ngưỡng 432 lần** |

Trong thành phần liên thông lớn nhất, hệ số phân cụm đạt **$C = 0.5033$** và khoảng cách trung bình là **$L = 3.73$ bước**. Đối chiếu với mạng ngẫu nhiên cùng quy mô, chỉ số Thế giới nhỏ đạt **$\sigma = 431.77$**.

![Small World](figures/sna_small_world.png)

---

## 3. Xếp hạng Node `Person` (PageRank, Betweenness Centrality, Out-Degree vs In-Degree)

> Bậc vào, bậc ra và PageRank có hướng sử dụng các cạnh bất đối xứng. PageRank vô hướng và k-Core sử dụng toàn đồ thị. Betweenness và Louvain được tính trên thành phần liên thông lớn nhất.

### 3.1. Top 15 Chính trị gia theo PageRank (Tầm ảnh hưởng toàn mạng)
| # | Chính trị gia | Chức vụ / Cơ quan tiêu biểu | PageRank | Betweenness | Bậc (Đơn) | Out-Degree | In-Degree | k-Core | Cộng đồng |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | **Phạm Minh Chính** | Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ | **0.03030** | 0.25381 | 962 | 793 | 190 | 27 | C0 |
| 2 | **Trần Thanh Mẫn** | Bí thư · Đảng ủy Quốc hội; Bí thư Đảng ủy · Đảng ủy Quốc hội | **0.01164** | 0.08606 | 531 | 315 | 95 | 27 | C0 |
| 3 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.01125** | 0.06276 | 371 | 237 | 84 | 27 | C2 |
| 4 | **Tô Lâm** | Tổng Bí thư · BCH Trung ương Đảng; Chủ tịch nước | **0.01048** | 0.09789 | 568 | 351 | 28 | 27 | C1 |
| 5 | **Trần Hồng Hà** | Ủy viên Ban Thường vụ · Đảng ủy Chính phủ | **0.00783** | 0.04095 | 284 | 126 | 24 | 27 | C0 |
| 6 | **Trần Cẩm Tú** | Thường trực Ban Bí thư; Ủy viên Trung ương Đảng | **0.00667** | 0.04768 | 336 | 106 | 8 | 27 | C1 |
| 7 | **Vương Đình Huệ** | Ủy viên Bộ Chính trị | **0.00641** | 0.04908 | 363 | 293 | 67 | 27 | C0 |
| 8 | **Trần Lưu Quang** | Bí thư Trung ương Đảng; Bí thư · Thành ủy Thành phố Hồ Chí Minh | **0.00614** | 0.05139 | 301 | 94 | 38 | 27 | C0 |
| 9 | **Nguyễn Phú Trọng** | Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương | **0.00607** | 0.05219 | 440 | 227 | 9 | 27 | C3 |
| 10 | **Trần Văn Sơn** | Nguyên Phó Bí thư · Đảng ủy Chính phủ; Nguyên Chủ tịch · UBND tỉnh Tuyên Quang | **0.00482** | 0.01033 | 160 | 14 | 21 | 27 | C0 |
| 11 | **Phạm Gia Túc** | Phó Thủ tướng Thường trực · Chính phủ; Phó Bí thư Thường trực · Đảng ủy Chính phủ | **0.00469** | 0.02186 | 204 | 48 | 26 | 27 | C2 |
| 12 | **Bùi Thị Minh Hoài** | Chủ tịch · Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam; Chủ tịch · Ủy ban Trung ương | **0.00446** | 0.03000 | 220 | 60 | 20 | 27 | C3 |
| 13 | **Nguyễn Ngọc Toàn** | Trợ lý Ủy viên · Bộ Chính trị | **0.00425** | 0.01298 | 145 | 191 | 29 | 26 | C2 |
| 14 | **Lê Minh Khái** | Nguyên Phó Trưởng ban · Ban Chỉ đạo Quốc gia phòng chống dịch COVID-19; Nguyên Phó Thủ tướng · Chính phủ | **0.00388** | 0.00858 | 130 | 51 | 18 | 27 | C0 |
| 15 | **Phạm Thị Thanh Trà** | Phó Thủ tướng · Chính phủ; Bí thư Trung ương Đảng | **0.00386** | 0.01472 | 180 | 41 | 19 | 27 | C2 |

### 3.2. Top 10 Chính trị gia Cầu nối (Betweenness Centrality cao nhất)
| # | Chính trị gia | Chức vụ / Cơ quan | Betweenness | PageRank | Bậc | Cộng đồng |
|---:|---|---|---:|---:|---:|---|
| 1 | **Phạm Minh Chính** | Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ | **0.25381** | 0.03030 | 962 | C0 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn)) |
| 2 | **Tô Lâm** | Tổng Bí thư · BCH Trung ương Đảng; Chủ tịch nước | **0.09789** | 0.01048 | 568 | C1 (Đảng & Nhà nước TW (Tô Lâm, Trần Cẩm Tú)) |
| 3 | **Trần Thanh Mẫn** | Bí thư · Đảng ủy Quốc hội; Bí thư Đảng ủy · Đảng ủy Quốc hội | **0.08606** | 0.01164 | 531 | C0 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn)) |
| 4 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.06276** | 0.01125 | 371 | C2 (Chính phủ & Bộ ngành (Lê Minh Hưng, Phạm Gia Túc)) |
| 5 | **Nguyễn Phú Trọng** | Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương | **0.05219** | 0.00607 | 440 | C3 (Đảng & Nhà nước TW + Công an (Nguyễn Phú Trọng, Bùi Thị Minh Hoài)) |
| 6 | **Trần Lưu Quang** | Bí thư Trung ương Đảng; Bí thư · Thành ủy Thành phố Hồ Chí Minh | **0.05139** | 0.00614 | 301 | C0 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn)) |
| 7 | **Vương Đình Huệ** | Ủy viên Bộ Chính trị | **0.04908** | 0.00641 | 363 | C0 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn)) |
| 8 | **Trần Cẩm Tú** | Thường trực Ban Bí thư; Ủy viên Trung ương Đảng | **0.04768** | 0.00667 | 336 | C1 (Đảng & Nhà nước TW (Tô Lâm, Trần Cẩm Tú)) |
| 9 | **Trần Hồng Hà** | Ủy viên Ban Thường vụ · Đảng ủy Chính phủ | **0.04095** | 0.00783 | 284 | C0 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn)) |
| 10 | **Bùi Thị Minh Hoài** | Chủ tịch · Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam; Chủ tịch · Ủy ban Trung ương | **0.03000** | 0.00446 | 220 | C3 (Đảng & Nhà nước TW + Công an (Nguyễn Phú Trọng, Bùi Thị Minh Hoài)) |

![Top Rankings](figures/sna_top_rankings.png)

---

## 4. Phát hiện Cộng đồng (Louvain) & Bóc tách Hạt nhân (k-Core)

- **Thuật toán Louvain:** Phát hiện **52 cộng đồng** với **Modularity $Q = 0.4691$**.
- **Phân rã Hạt nhân k-Core:** Lõi cực đại đạt **$k_{\max} = 27$** gồm **66 chính trị gia hạt nhân**.

### 4.1. Top 10 Cộng đồng Chính trị gia lớn nhất
| ID | Tên Cộng đồng | Số nút `Person` | Tỷ lệ mạng | Top Lãnh đạo Trung tâm (Hubs) |
|:---:|---|---:|---:|---|
| **C0** | Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Thanh Mẫn) | 699 | 10.8% | **Phạm Minh Chính** (962), **Trần Thanh Mẫn** (531), **Trần Hồng Hà** (284), **Vương Đình Huệ** (363) |
| **C1** | Đảng & Nhà nước TW (Tô Lâm, Trần Cẩm Tú) | 672 | 10.4% | **Tô Lâm** (568), **Trần Cẩm Tú** (336), **Phan Văn Giang** (158), **Nguyễn Hòa Bình** (193) |
| **C2** | Chính phủ & Bộ ngành (Lê Minh Hưng, Phạm Gia Túc) | 524 | 8.1% | **Lê Minh Hưng** (371), **Phạm Gia Túc** (204), **Nguyễn Ngọc Toàn** (145), **Phạm Thị Thanh Trà** (180) |
| **C3** | Đảng & Nhà nước TW + Công an (Nguyễn Phú Trọng, Bùi Thị Minh Hoài) | 519 | 8.0% | **Nguyễn Phú Trọng** (440), **Bùi Thị Minh Hoài** (220), **Đỗ Văn Chiến** (115), **Võ Văn Thưởng** (147) |
| **C4** | Địa phương: Thành phố Hồ Chí Minh (Nguyễn Mạnh Cường, Nguyễn Văn Phong) | 517 | 8.0% | **Nguyễn Mạnh Cường** (190), **Nguyễn Văn Phong** (121), **Nguyễn Văn Được** (117), **Trần Thế Thuận** (61) |
| **C5** | Địa phương + Quốc hội: Khánh Hòa (Lê Ngọc Quang, Trần Vũ Khiêm) | 354 | 5.5% | **Lê Ngọc Quang** (130), **Trần Vũ Khiêm** (83), **Nguyễn Đình Trung** (54), **Lê Trí Thanh** (46) |
| **C6** | Địa phương: Ninh Bình (Nguyễn Thanh Bình, Nguyễn Thanh Hải) | 284 | 4.4% | **Nguyễn Thanh Bình** (92), **Nguyễn Thanh Hải** (64), **Trịnh Việt Hùng** (53), **Trịnh Xuân Trường** (44) |
| **C7** | Địa phương: Đồng Tháp, Tây Ninh (Ngô Chí Cường, Trần Văn Lâu) | 282 | 4.4% | **Ngô Chí Cường** (50), **Trần Văn Lâu** (51), **Nguyễn Thành Tâm** (40), **Lê Quốc Phong** (45) |
| **C8** | Địa phương + Đảng & Nhà nước TW: Đà Nẵng (Nguyễn Văn Quảng, Nguyễn Thanh Tùng) | 282 | 4.4% | **Nguyễn Văn Quảng** (91), **Nguyễn Thanh Tùng** (50), **Lương Nguyễn Minh Triết** (54), **Lê Trung Chinh** (29) |
| **C9** | Địa phương + Quốc hội: Gia Lai, Hải Phòng (Trần Đức Thắng, Phạm Anh Tuấn) | 257 | 4.0% | **Trần Đức Thắng** (91), **Phạm Anh Tuấn** (67), **Lê Ngọc Châu** (58), **Hồ Văn Niên** (40) |

![Communities and k-Core](figures/sna_communities_kcore.png)

![Degree Distribution](figures/sna_degree_distribution.png)
