# PHẦN 2: KẾT QUẢ PHÂN TÍCH MẠNG XÃ HỘI (SNA) — ĐỒ THỊ ĐỒNG NHẤT 1 LOẠI NÚT (`Person`)

## 1. Tổng quan Quy mô & Cấu trúc Mạng lưới
- **Mô hình đồ thị:** 6,401 đỉnh `Person`, gồm **6,401 hồ sơ có căn cứ định danh** và 0 hồ sơ cần rà soát. Thành phần liên thông lớn nhất có 6,401 đỉnh. Có 0 người chưa có cạnh.
- **Quy mô cạnh:** **29,685** cạnh tổng hợp (**8,188** cạnh có hướng thuộc quan hệ bất đối xứng + **21,497** cạnh vô hướng thuộc quan hệ đối xứng; **26,146** cạnh vô hướng đơn), chia làm **4 nhóm cạnh hoạt động** (**17** loại quan hệ chi tiết):
  1. **Cạnh Chức vụ (`CHUC_VU`):** **7,040** cạnh (`CUNG_CHUC_VU`, `LANH_DAO_TRUC_TIEP`, `KE_NHIEM`, `CAP_PHO`)
  2. **Cạnh Cơ quan (`CO_QUAN`):** **2,023** cạnh (`CUNG_CO_QUAN`, `PHOI_HOP`)
  3. **Cạnh Sự kiện (`SU_KIEN`):** **20,579** cạnh (`CHI_DAO`, `CHU_TRI`, `BO_NHIEM`, `DIEU_DONG`, `KY_LUAT`, `LAM_VIEC_VOI`, `MIEN_NHIEM`, `KIEM_TRA`, `BAO_CAO_DE_XUAT`, `TIEP_GAP_MAT`, `THAM_DU_CUNG`)
  4. **Cạnh Địa phương (`DIA_PHUONG`):** **43** cạnh (`DONG_HUONG`, `CUNG_DIA_PHUONG`)

---

## 2. Chứng minh Tính chất Thế giới nhỏ (Small-World Network)

Phân tích thành phần liên thông lớn nhất của đồ thị `Person ↔ Person` ($N$ nút, $M$ cạnh đơn), đối chiếu với mô hình ngẫu nhiên **Erdős–Rényi $G(N, p)$**.
$$L_{\text{rand}} \approx \frac{\ln(N)}{\ln(\langle k \rangle)}, \qquad C_{\text{rand}} \approx \frac{\langle k \rangle}{N}, \qquad \sigma = \frac{C / C_{\text{rand}}}{L / L_{\text{rand}}}$$

| Chỉ số Toán học | Mạng Chính trị gia Thực tế (`Person`) | Chuẩn Ngẫu nhiên Erdős–Rényi (Lý thuyết / Mô phỏng) | Tỷ số Đối chiếu |
|---|---:|---:|---:|
| Số nút trong GCC ($N$) | **6,401** (100.0% mạng) | 6,401 | 1.00× |
| Số cạnh vô hướng đơn ($M$) | **26,146** | 26,146 | 1.00× |
| Bậc trung bình ($\langle k \rangle$) | **8.17** | 8.17 | 1.00× |
| Đường đi ngắn nhất TB ($L$) | **3.692 bước** | 4.173 / 4.414 | $\lambda = L/L_{\text{rand}} = 0.88$ |
| Đường kính mạng (Diameter) | **11 bước** | – | – |
| Hệ số phân cụm TB ($C$) | **0.5055** | 0.00128 / 0.00132 | **$\gamma = C/C_{\text{rand}} = 396.1\times$** |
| Transitivity toàn cục | **0.0862** | – | – |
| **Chỉ số Thế giới nhỏ ($\sigma$)** | **$\sigma = 447.61$** (Mô phỏng: **459.53**) | Ngưỡng Small-World: $\sigma > 1$ | **Vượt ngưỡng 448 lần** |

Trong thành phần liên thông lớn nhất, hệ số phân cụm đạt **$C = 0.5055$** và khoảng cách trung bình là **$L = 3.69$ bước**. Đối chiếu với mạng ngẫu nhiên cùng quy mô, chỉ số Thế giới nhỏ đạt **$\sigma = 447.61$**.

![Small World](figures/sna_small_world.png)

---

## 3. Xếp hạng Node `Person` (PageRank, Betweenness Centrality, Out-Degree vs In-Degree)

> Bậc vào, bậc ra và PageRank có hướng sử dụng các cạnh bất đối xứng. PageRank vô hướng và k-Core sử dụng toàn đồ thị. Betweenness và Louvain được tính trên thành phần liên thông lớn nhất.

### 3.1. Top 15 Chính trị gia theo PageRank (Tầm ảnh hưởng toàn mạng)
| # | Chính trị gia | Chức vụ / Cơ quan tiêu biểu | PageRank | Betweenness | Bậc (Đơn) | Out-Degree | In-Degree | k-Core | Cộng đồng |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | **Phạm Minh Chính** | Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ | **0.02964** | 0.25043 | 942 | 733 | 144 | 29 | C4 |
| 2 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.01611** | 0.08817 | 451 | 431 | 100 | 29 | C1 |
| 3 | **Tô Lâm** | Tổng Bí thư · BCH Trung ương Đảng; Chủ tịch nước | **0.01558** | 0.10923 | 608 | 567 | 59 | 29 | C1 |
| 4 | **Trần Thanh Mẫn** | Bí thư · Đảng ủy Quốc hội; Chủ tịch · Quốc hội | **0.01139** | 0.08069 | 505 | 303 | 81 | 29 | C0 |
| 5 | **Trần Hồng Hà** | Ủy viên Ban Thường vụ · Đảng ủy Chính phủ | **0.00796** | 0.03509 | 253 | 105 | 24 | 29 | C4 |
| 6 | **Trần Cẩm Tú** | Thường trực Ban Bí thư; Ủy viên Trung ương Đảng | **0.00672** | 0.04987 | 333 | 100 | 10 | 29 | C0 |
| 7 | **Vương Đình Huệ** | Ủy viên Bộ Chính trị | **0.00634** | 0.04842 | 354 | 288 | 64 | 29 | C0 |
| 8 | **Trần Lưu Quang** | Bí thư Trung ương Đảng; Bí thư · Thành ủy Thành phố Hồ Chí Minh | **0.00622** | 0.04108 | 283 | 86 | 40 | 29 | C4 |
| 9 | **Nguyễn Phú Trọng** | Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương | **0.00612** | 0.04904 | 438 | 227 | 9 | 29 | C3 |
| 10 | **Nguyễn Văn Thắng** | Phó Thủ tướng · Chính phủ; Bí thư · Tỉnh ủy Tiền Giang | **0.00523** | 0.01503 | 179 | 33 | 48 | 29 | C4 |
| 11 | **Phan Văn Giang** | Phó Thủ tướng · Chính phủ; Ủy viên Ban Thường vụ · Đảng ủy Chính phủ | **0.00472** | 0.01467 | 184 | 80 | 15 | 29 | C2 |
| 12 | **Trần Văn Sơn** | Nguyên Phó Bí thư · Đảng ủy Chính phủ; Nguyên Chủ tịch · UBND tỉnh Tuyên Quang | **0.00471** | 0.01007 | 140 | 15 | 21 | 29 | C4 |
| 13 | **Phạm Gia Túc** | Phó Thủ tướng Thường trực · Chính phủ; Phó Bí thư Thường trực · Đảng ủy Chính phủ | **0.00471** | 0.02435 | 201 | 46 | 25 | 29 | C1 |
| 14 | **Bùi Thị Minh Hoài** | Chủ tịch · Ủy ban Trung ương Mặt trận Tổ quốc Việt Nam; Chủ tịch · Ủy ban Trung ương | **0.00444** | 0.02108 | 212 | 60 | 23 | 29 | C0 |
| 15 | **Nguyễn Chí Dũng** | Nguyên Phó Thủ tướng · Chính phủ; Nguyên Bí thư · Tỉnh ủy Vĩnh Long | **0.00417** | 0.00870 | 141 | 18 | 28 | 29 | C4 |

### 3.2. Top 10 Chính trị gia Cầu nối (Betweenness Centrality cao nhất)
| # | Chính trị gia | Chức vụ / Cơ quan | Betweenness | PageRank | Bậc | Cộng đồng |
|---:|---|---|---:|---:|---:|---|
| 1 | **Phạm Minh Chính** | Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ | **0.25043** | 0.02964 | 942 | C4 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Hồng Hà)) |
| 2 | **Tô Lâm** | Tổng Bí thư · BCH Trung ương Đảng; Chủ tịch nước | **0.10923** | 0.01558 | 608 | C1 (Chính phủ & Bộ ngành (Lê Minh Hưng, Tô Lâm)) |
| 3 | **Lê Minh Hưng** | Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ | **0.08817** | 0.01611 | 451 | C1 (Chính phủ & Bộ ngành (Lê Minh Hưng, Tô Lâm)) |
| 4 | **Trần Thanh Mẫn** | Bí thư · Đảng ủy Quốc hội; Chủ tịch · Quốc hội | **0.08069** | 0.01139 | 505 | C0 (Quốc hội (Trần Thanh Mẫn, Trần Cẩm Tú)) |
| 5 | **Trần Cẩm Tú** | Thường trực Ban Bí thư; Ủy viên Trung ương Đảng | **0.04987** | 0.00672 | 333 | C0 (Quốc hội (Trần Thanh Mẫn, Trần Cẩm Tú)) |
| 6 | **Nguyễn Phú Trọng** | Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương | **0.04904** | 0.00612 | 438 | C3 (Đảng & Nhà nước TW + Công an (Nguyễn Phú Trọng, Nguyễn Xuân Phúc)) |
| 7 | **Vương Đình Huệ** | Ủy viên Bộ Chính trị | **0.04842** | 0.00634 | 354 | C0 (Quốc hội (Trần Thanh Mẫn, Trần Cẩm Tú)) |
| 8 | **Trần Lưu Quang** | Bí thư Trung ương Đảng; Bí thư · Thành ủy Thành phố Hồ Chí Minh | **0.04108** | 0.00622 | 283 | C4 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Hồng Hà)) |
| 9 | **Trần Hồng Hà** | Ủy viên Ban Thường vụ · Đảng ủy Chính phủ | **0.03509** | 0.00796 | 253 | C4 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Hồng Hà)) |
| 10 | **Lê Văn Thành** | Ủy viên Trung ương Đảng; Ủy viên Ban cán sự đảng · Ban cán sự Đảng Chính phủ | **0.02709** | 0.00315 | 169 | C4 (Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Hồng Hà)) |

![Top Rankings](figures/sna_top_rankings.png)

---

## 4. Phát hiện Cộng đồng (Louvain) & Bóc tách Hạt nhân (k-Core)

- **Thuật toán Louvain:** Phát hiện **55 cộng đồng** với **Modularity $Q = 0.4728$**.
- **Phân rã Hạt nhân k-Core:** Lõi cực đại đạt **$k_{\max} = 29$** gồm **47 chính trị gia hạt nhân**.

### 4.1. Top 10 Cộng đồng Chính trị gia lớn nhất
| ID | Tên Cộng đồng | Số nút `Person` | Tỷ lệ mạng | Top Lãnh đạo Trung tâm (Hubs) |
|:---:|---|---:|---:|---|
| **C0** | Quốc hội (Trần Thanh Mẫn, Trần Cẩm Tú) | 634 | 9.9% | **Trần Thanh Mẫn** (505), **Trần Cẩm Tú** (333), **Vương Đình Huệ** (354), **Bùi Thị Minh Hoài** (212) |
| **C1** | Chính phủ & Bộ ngành (Lê Minh Hưng, Tô Lâm) | 618 | 9.7% | **Lê Minh Hưng** (451), **Tô Lâm** (608), **Phạm Gia Túc** (201), **Phạm Thị Thanh Trà** (181) |
| **C2** | Đảng & Nhà nước TW + Quân đội + Chính phủ & Bộ ngành (Phan Văn Giang, Lương Tam Quang) | 453 | 7.1% | **Phan Văn Giang** (184), **Lương Tam Quang** (153), **Nguyễn Hòa Bình** (192), **Nguyễn Trọng Nghĩa** (149) |
| **C3** | Đảng & Nhà nước TW + Công an (Nguyễn Phú Trọng, Nguyễn Xuân Phúc) | 429 | 6.7% | **Nguyễn Phú Trọng** (438), **Nguyễn Xuân Phúc** (158), **Võ Văn Thưởng** (142), **Nguyễn Văn Nên** (116) |
| **C4** | Chính phủ & Bộ ngành (Phạm Minh Chính, Trần Hồng Hà) | 424 | 6.6% | **Phạm Minh Chính** (942), **Trần Hồng Hà** (253), **Trần Lưu Quang** (283), **Nguyễn Văn Thắng** (179) |
| **C5** | Địa phương: Thành phố Hồ Chí Minh (Nguyễn Văn Phong, Nguyễn Văn Được) | 388 | 6.1% | **Nguyễn Văn Phong** (120), **Nguyễn Văn Được** (108), **Trần Thế Thuận** (61), **Nguyễn Văn Thanh** (59) |
| **C6** | Địa phương + Đảng & Nhà nước TW: Hà Nội (Trần Sỹ Thanh, Võ Văn Hưng) | 288 | 4.5% | **Trần Sỹ Thanh** (187), **Võ Văn Hưng** (46), **Nguyễn Văn Dũng** (27), **Nguyễn Trọng Đông** (29) |
| **C7** | Chính phủ & Bộ ngành + Công an (Nguyễn Anh Tuấn, Lê Thị Thu Hằng) | 260 | 4.1% | **Nguyễn Anh Tuấn** (164), **Lê Thị Thu Hằng** (54), **Nguyễn Minh Vũ** (47), **Nguyễn Thị Thu** (26) |
| **C8** | Địa phương: Đồng Tháp, Tây Ninh (Ngô Chí Cường, Trần Văn Lâu) | 255 | 4.0% | **Ngô Chí Cường** (49), **Trần Văn Lâu** (50), **Lê Quốc Phong** (46), **Nguyễn Thành Tâm** (39) |
| **C9** | Địa phương: Cà Mau, Cần Thơ (Đặng Văn Dũng, Nguyễn Văn Khởi) | 236 | 3.7% | **Đặng Văn Dũng** (35), **Nguyễn Văn Khởi** (37), **Đồng Văn Thanh** (30), **Nguyễn Văn Nguyên** (22) |

![Communities and k-Core](figures/sna_communities_kcore.png)

![Degree Distribution](figures/sna_degree_distribution.png)
