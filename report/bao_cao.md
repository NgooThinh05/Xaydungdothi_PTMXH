# BÁO CÁO BÀI TẬP LỚN CUỐI KỲ: PHÂN TÍCH MẠNG XÃ HỘI
## ĐỀ TÀI 19: XÂY DỰNG VÀ PHÂN TÍCH MẠNG LƯỚI CHÍNH TRỊ GIA & CƠ QUAN QUẢN LÝ NHÀ NƯỚC VIỆT NAM BẰNG NLP, ĐỒ THỊ TRI THỨC VÀ HYBRID GRAPHRAG

---

### THÔNG TIN HỌC PHẦN VÀ DỰ ÁN

| Mục | Thông tin chi tiết |
|---|---|
| **Học phần** | Phân tích Mạng xã hội (Social Network Analysis) |
| **Đề tài được phân công** | Đề tài 19: Mạng lưới Chính trị gia và Cơ quan Quản lý Nhà nước Việt Nam |
| **Mô hình Đồ thị** | Đồ thị Mạng xã hội Đồng nhất 1 loại Nút (`:Person` — 2.485 chính trị gia liên thông 100%) & 4 Nhóm Cạnh Chính (16 loại quan hệ `Person ↔ Person`) |
| **Hạ tầng Lưu trữ & AI** | Neo4j 5.26 + Vector Store Đa ngôn ngữ (`8.367` vectors) + SLM `Qwen2.5-7B-Instruct` ($\le 9\text{B}$) + FastAPI Web App 3 Tab |
| **Ngày hoàn thành** | 22/11/2026 |

---

## 1. TỔNG QUAN KẾT QUẢ ĐẠT ĐƯỢC SO VỚI CHỈ TIÊU ĐỀ BÀI (KPIs)

| Hạng mục Đánh giá | Yêu cầu tối thiểu của Đề bài | Kết quả Thực tế Đạt được | Đánh giá |
|---|---|---|:---:|
| **Loại Nút (Nodes)** | Đồ thị chặt chẽ, $\ge 2.000$ nút | **1 loại nút duy nhất (`:Person`) — 2.485 nút** *(100% thuộc GCC, 0 nút cô lập)* | **Vượt chuẩn (124%)** |
| **Số lượng Cạnh (Edges)** | $\ge 5.000$ cạnh | **33.059 cạnh có hướng** *(26.969 cạnh vô hướng đơn)* | **Vượt 661%** |
| **Số loại Quan hệ** | $\ge 10$ loại quan hệ chi tiết | **4 Nhóm Cạnh Chính / 16 loại quan hệ** (`Person ↔ Person`) | **Vượt 160%** |
| **Độ chính xác (Precision)** | $> 90\%$ | **95,2%** *(KTC 95% Wilson: 89,2% – 97,9%; Event Detection 100%)* | **Xuất sắc** |
| **Tính chất Thế giới nhỏ (SNA)** | Chứng minh Small-World ($\sigma > 1$) | **$L = 3,052$ bước** ($L_{\text{rand}} = 2,540$), **$C = 0,6158$** ($70,5\times C_{\text{rand}}$) $\Rightarrow \mathbf{\sigma = 58,68 \gg 1}$ | **Chứng minh chặt chẽ** |
| **Xếp hạng, Cộng đồng & Hạt nhân** | PageRank, Betweenness, Louvain, k-Core | **Louvain 16 cộng đồng ($Q = 0,5018$)**; **Hạt nhân $k_{\max} = 25$** (59 lãnh đạo lõi) | **Đầy đủ 100%** |
| **Mô hình Ngôn ngữ Nhỏ (SLM)** | SLM $\le 9$ tỷ tham số ($\le 9\text{B}$) | **`Qwen2.5-7B-Instruct` (7.6B)** qua Ollama + Structured Graph Fallback | **Đúng chuẩn $\le 9\text{B}$** |
| **Ứng dụng GraphRAG & Web App** | Multi-hop Reasoning + Chân dung 360° | **Web App 3 Tab** (SNA Dashboard + Chân dung 360° + Chatbot Multi-hop tô sáng đường đi) | **Đạt trọn vẹn** |

---

## 2. PHẦN 1: XÂY DỰNG & LÀM GIÀU ĐỒ THỊ ĐỒNG NHẤT 1 LOẠI NÚT (`:Person`)

### 2.1. Nguồn Dữ liệu và Tiền xử lý Văn bản Tiếng Việt
Hệ thống khai thác kho ngữ liệu **16.757 bài báo** Thời sự – Nội chính (Báo Điện tử Chính phủ `baochinhphu.vn`, `VnExpress`, `Báo Mới`, `Tuổi Trẻ`, `Thanh Niên`) kết hợp hồ sơ chuẩn hóa để làm giàu thuộc tính cá nhân:
* **Chuẩn hóa Unicode NFC & Quy tắc đặt dấu mới (`extraction/textnorm.py`):** Đồng nhất `oà -> òa`, `uỷ -> ủy`, xử lý triệt để khác biệt bảng mã.
* **Tách câu bảo vệ từ viết tắt (`preprocess/build_corpus.py`):** Phân tách chính xác **442.314 câu văn**, bảo vệ các từ viết tắt hành chính (`TP.`, `PGS.TS.`, `ThS.`, `QĐ-TTg`).
* **Nhận diện & Liên kết Thực thể (`extraction/ner_link.py`):** Chặn danh nhân lịch sử (`Hồ Chí Minh`, `Võ Nguyên Giáp`), lọc nguyên thủ nước ngoài, loại bỏ tên viết tắt bị can (`Nguyễn Văn A.`), phân biệt cán bộ trùng tên bằng ngữ cảnh cơ quan & địa bàn tỉnh/thành.

### 2.2. Thiết kế Đồ thị Đồng nhất 1 Loại Nút (`:Person`) & Cắt tỉa Làm chặt Đồ thị
Để các định lý và thuật toán Phân tích Mạng xã hội (đặc biệt là Hệ số phân cụm tam giác $C$, Đường đi ngắn nhất $L$, PageRank và Betweenness Centrality) đạt độ chặt chẽ toán học cao nhất, nhóm thiết kế đồ thị theo mô hình **Mạng xã hội đồng nhất 1-mode (Monopartite Person-centric Graph)**:
1. **Duy nhất 1 loại Nút `:Person` (2.485 nút):**
   * Đại diện cho các chính trị gia, cán bộ lãnh đạo Đảng, Nhà nước, Quốc hội, Chính phủ, bộ ngành và địa phương.
   * Mỗi nút `:Person` lưu trữ trọn vẹn hồ sơ: `id`, `name`, `hien_thi`, `chuc_vu` (chức vụ tiêu biểu), `co_quan` (cơ quan chủ quản), `tinh_thanh` (địa bàn/quê quán), `danh_sach_chuc_vu` (lịch sử công tác), `birth_year` và bộ chỉ số SNA (`pagerank`, `betweenness`, `degree`, `in_degree`, `out_degree`, `community_id`, `k_core`).
2. **Cắt tỉa (Pruning) triệt tiêu độ loãng:**
   * Loại bỏ hoàn toàn **3.668 nút cô lập (`degree = 0`)** và các cụm đảo rời nhỏ lẻ chỉ xuất hiện thoáng qua trên tin tức, giữ lại duy nhất **Thành phần liên thông lớn nhất (GCC = 100,0%, 2.485 nút)** với bậc trung bình đạt **$\langle k \rangle = 21,71$**.
3. **Chuyển hóa 4 thực thể còn lại thành 4 Nhóm Cạnh Chính (`Person ↔ Person`):**
   * Toàn bộ 4 thực thể **Chức vụ, Cơ quan, Địa phương, Sự kiện** được chuyển hóa thành **4 nhóm cạnh chính** (gồm **16 loại quan hệ chi tiết**, tổng cộng **33.059 cạnh có hướng** / **26.969 cạnh vô hướng đơn**):

| Nhóm Cạnh Chính | STT | Mã Quan hệ (`Person -> Person`) | Số cạnh | Tỷ lệ (%) | Cơ chế Hình thành & Thuộc tính Đóng gói trên Cạnh |
|---|:---:|---|---:|---:|---|
| **1. Cạnh Chức vụ (`CHUC_VU`)**<br>*(16.715 cạnh — 50,56%)* | 1 | `CUNG_CHUC_VU` | 9.714 | 29,38% | Hai cán bộ cùng đảm nhiệm một vị trí chức danh (`role`, `org_name`) |
| | 2 | `LANH_DAO_TRUC_TIEP` | 3.561 | 10,77% | Quan hệ cấp trên trực tiếp – cấp dưới theo chức danh (`role`, `start`) |
| | 3 | `KE_NHIEM` | 1.878 | 5,68% | Quan hệ chuyển giao nhiệm kỳ tiền nhiệm – kế nhiệm (`role`, `start`) |
| | 4 | `CAP_PHO` | 1.562 | 4,72% | Quan hệ cấp phó – cấp trưởng trong cùng ban lãnh đạo (`role`) |
| **2. Cạnh Cơ quan (`CO_QUAN`)**<br>*(8.757 cạnh — 26,49%)* | 5 | `CUNG_CO_QUAN` | 6.857 | 20,74% | Cùng công tác/lãnh đạo tại một cơ quan bộ ngành, địa phương (`org_name`) |
| | 6 | `PHOI_HOP` | 1.900 | 5,75% | Lãnh đạo đại diện các cơ quan phối hợp công tác liên ngành (`org_name`, `evidence`) |
| **3. Cạnh Sự kiện (`SU_KIEN`)**<br>*(3.966 cạnh — 12,00%)* | 7 | `CHI_DAO` | 1.288 | 3,90% | Chỉ đạo điều hành, giao nhiệm vụ (`action_content`, `deadline`, `urgency`) |
| | 8 | `BO_NHIEM` | 1.074 | 3,25% | Ký/trao quyết định bổ nhiệm, phê chuẩn nhân sự (`role`, `appoint_type`, `legal_doc`) |
| | 9 | `CHU_TRI` | 473 | 1,43% | Chủ trì hội nghị, phiên họp cùng lãnh đạo đơn vị (`action_content`, `evidence`) |
| | 10 | `DIEU_DONG` | 424 | 1,28% | Điều động, luân chuyển cán bộ giữa các cơ quan/địa phương (`role`, `legal_doc`) |
| | 11 | `KY_LUAT` | 299 | 0,90% | Thi hành kỷ luật Đảng/chính quyền (`penalty_form`, `violation_reason`, `evidence`) |
| | 12 | `LAM_VIEC_VOI` | 232 | 0,70% | Thăm và làm việc chính thức với lãnh đạo cơ quan/địa phương (`org_name`, `evidence`) |
| | 13 | `MIEN_NHIEM` | 148 | 0,45% | Miễn nhiệm, cho thôi giữ chức vụ (`role`, `legal_doc`, `evidence`) |
| | 14 | `KIEM_TRA` | 28 | 0,08% | Kiểm tra, thanh tra, giám sát chuyên đề (`org_name`, `evidence`) |
| **4. Cạnh Địa phương (`DIA_PHUONG`)**<br>*(3.621 cạnh — 10,95%)* | 15 | `DONG_HUONG` | 1.866 | 5,64% | Cùng nơi sinh / quê quán tỉnh thành (`province`) |
| | 16 | `CUNG_DIA_PHUONG` | 1.755 | 5,31% | Cùng phụ trách, quản lý trên một địa bàn tỉnh/thành phố (`province`) |
| **TỔNG CỘNG** | | **4 Nhóm / 16 Loại Quan hệ** | **33.059** | **100,0%** | **Kết nối trực tiếp `(:Person)-[r]->(:Person)`** |

---

### 2.3. Đánh giá Độ chính xác Thực nghiệm (Precision & Benchmark BKEE / ACE 2005)
1. **Đánh giá trên mẫu cạnh trích xuất từ tin tức (`data/eval/self_review_claude.csv`):**
   * Độ chính xác tổng thể đạt **95,2% (`99 / 104` mẫu đúng)**, khoảng tin cậy 95% Wilson đạt **89,2% – 97,9%**, vượt ngưỡng $>90\%$ của đề bài.
   * Công cụ `extraction/evaluate.py` hỗ trợ tính hệ số đồng thuận **Cohen's Kappa ($\kappa$)** khi chấm chéo độc lập giữa 2 thành viên.
2. **Đánh giá trích xuất tham số sự kiện trên Benchmark 78 câu (`report/eval_event_benchmark.md`):**
   * **Event Detection (Trigger & Loại sự kiện):** **100,0%** (`78/78`).
   * **Core Arguments (`Agent` & `Target`):** Chủ thể đạt **100,0%**, Đối tượng đạt **91,0%**.
   * **Tham số chi tiết trên cạnh (`Detailed Edge Properties`):** Số hiệu văn bản `legal_doc` đạt **F1 100,0%**, Nhiệm kỳ `tenure` đạt **F1 93,8%**, Hình thức bổ nhiệm `appoint_type` đạt **F1 88,9%**, Nội dung chỉ đạo `action_content` (tách bằng `underthesea` chunking) đạt **F1 88,2%**.

---

## 3. PHẦN 2: PHÂN TÍCH MẠNG XÃ HỘI (SOCIAL NETWORK ANALYSIS — SNA)

### 3.1. Chứng minh Tính chất Thế giới nhỏ (Small-World Network)
Xét trên đồ thị vô hướng đơn đồng nhất `Person ↔ Person` liên thông 100% ($N = 2.485$ nút, $M = 26.969$ cạnh đơn, bậc trung bình $\langle k \rangle = \frac{2M}{N} = 21,71$):
* **Độ dài đường đi ngắn nhất trung bình ($L$):**
  $$L = \frac{1}{N(N-1)} \sum_{i \neq j} d(i, j) = \mathbf{3,052\text{ bước}} \quad (\text{Đường kính } D = 8)$$
* **Hệ số phân cụm trung bình ($C$):**
  $$C = \frac{1}{N} \sum_{i=1}^{N} \frac{2 e_i}{k_i(k_i - 1)} = \mathbf{0,6158} \quad (\text{Transitivity toàn cục } T = 0,2482)$$
* **Đối chiếu với mô hình đồ thị ngẫu nhiên Erdős–Rényi $G(N, p)$ cùng quy mô ($N = 2.485, \langle k \rangle = 21,71$):**
  $$L_{\text{rand}} \approx \frac{\ln(N)}{\ln(\langle k \rangle)} = \mathbf{2,540}, \qquad C_{\text{rand}} \approx \frac{\langle k \rangle}{N} = \mathbf{0,00873}$$
* **Chỉ số Thế giới nhỏ (Small-worldness $\sigma$):**
  $$\sigma = \frac{C / C_{\text{rand}}}{L / L_{\text{rand}}} = \frac{0,6158 / 0,00873}{3,052 / 2,540} = \frac{70,51}{1,202} = \mathbf{58,68 \gg 1} \quad (\text{Mô phỏng ER thực nghiệm: } \mathbf{\sigma_{\text{sim}} = 64,61})$$

> **Ý nghĩa thực tiễn:** Nhờ biểu diễn đồ thị đồng nhất 1 loại nút `:Person`, tỷ lệ tam giác khép kín giữa các chính trị gia cùng cơ quan/chức vụ đạt tới **61,58%** (cao gấp **70,5 lần** mạng ngẫu nhiên), trong khi khoảng cách trung bình giữa hai lãnh đạo bất kỳ từ địa phương tới Trung ương chỉ là **3,05 bước**. Mạng lưới thể hiện cấu trúc **Thế giới nhỏ (Small-World)** điển hình: phân cụm cục bộ rất chặt chẽ theo bộ ngành/tỉnh thành nhưng gắn kết điều hành toàn cục cực kỳ ngắn thông qua các lãnh đạo chủ chốt.

---

### 3.2. Xếp hạng Node `Person` bằng Thuật toán Đồ thị (PageRank, Betweenness, Out/In-Degree)

| Hạng | Chính trị gia (`:Person`) | Chức vụ & Cơ quan tiêu biểu | PageRank | Betweenness | Bậc (Đơn) | Out-Degree | In-Degree | k-Core | Cộng đồng |
|:---:|---|---|---:|---:|---:|---:|---:|---:|---|
| **1** | **Phạm Minh Chính** | Ủy viên Bộ Chính trị; Thủ tướng · Chính phủ | **0,02004** | 0,07169 | 400 | 565 | 53 | 25 | C0 |
| **2** | **Lê Minh Hưng** | Bí thư TW Đảng; Ủy viên Bộ Chính trị; Trưởng Ban Tổ chức TW | **0,01938** | **0,11717** | **514** | **818** | 95 | 25 | C0 |
| **3** | **Trần Hồng Hà** | Ủy viên TW Đảng; Phó Thủ tướng · Chính phủ | **0,00981** | 0,02234 | 212 | 182 | 55 | 25 | C0 |
| **4** | **Đoàn Hồng Phong** | Tổng Thanh tra Chính phủ; nguyên Bí thư Tỉnh ủy Nam Định | **0,00932** | 0,04740 | 336 | 365 | 68 | 25 | C0 |
| **5** | **Tô Lâm** | Tổng Bí thư; Ủy viên Bộ Chính trị | **0,00899** | **0,09724** | 396 | 479 | 46 | 25 | C9 |
| **6** | **Đỗ Đức Duy** | Bộ trưởng Bộ Tài nguyên & Môi trường; nguyên Bí thư Yên Bái | **0,00736** | 0,01093 | 151 | 122 | 109 | 25 | C0 |
| **7** | **Bùi Văn Khắng** | Thứ trưởng Bộ Tài chính; Phó Chủ tịch UBND tỉnh Quảng Ninh | **0,00598** | 0,00652 | 127 | 117 | 79 | 25 | C0 |
| **8** | **Trần Thanh Mẫn** | Ủy viên Bộ Chính trị; Chủ tịch Quốc hội | **0,00592** | **0,06454** | 303 | 348 | 35 | 24 | C8 |
| **9** | **Đinh Tiến Dũng** | Nguyên Bộ trưởng Bộ Tài chính; nguyên Bí thư Thành ủy Hà Nội | **0,00589** | 0,00593 | 130 | 103 | 85 | 25 | C0 |
| **10** | **Vương Đình Huệ** | Nguyên Chủ tịch Quốc hội; nguyên Phó Thủ tướng Chính phủ | **0,00423** | **0,06124** | 291 | 282 | 26 | 24 | C8 |

**Phân tích chuyên sâu 3 góc độ xếp hạng:**
1. **PageRank (Tầm ảnh hưởng lan truyền):** Thủ tướng **Phạm Minh Chính** (`0,02004`) và Trưởng Ban Tổ chức TW **Lê Minh Hưng** (`0,01938`) đứng đầu toàn mạng nhờ tần suất dày đặc các hoạt động chỉ đạo điều hành bộ ngành và triển khai quyết định công tác cán bộ diện Trung ương quản lý.
2. **Betweenness Centrality (Vai trò Cầu nối liên khối):** **Lê Minh Hưng** (`0,11717`), Tổng Bí thư **Tô Lâm** (`0,09724`), Thủ tướng **Phạm Minh Chính** (`0,07169`) và Chủ tịch Quốc hội **Trần Thanh Mẫn** (`0,06454`) là 4 "cầu nối" lớn nhất kết nối giữa Khối Đảng, Chính phủ, Quốc hội, Lực lượng vũ trang và 63 địa phương.
3. **Out-Degree vs. In-Degree:** Các lãnh đạo đứng đầu cơ quan điều hành/nhân sự có `Out-Degree` vượt trội (`Lê Minh Hưng: 818`, `Phạm Minh Chính: 565`, `Tô Lâm: 479`, `Trần Thanh Mẫn: 348`), phản ánh đúng chiều hướng ra quyết định chỉ đạo và bổ nhiệm trong bộ máy hành chính.

---

### 3.3. Phát hiện Cộng đồng (Louvain) & Bóc tách Hạt nhân ($k$-Core Decomposition)
* **Phát hiện cộng đồng bằng thuật toán Louvain:**
  * Tối ưu hóa hàm mục tiêu Modularity:
    $$Q = \frac{1}{2m} \sum_{i,j} \left[ A_{ij} - \frac{k_i k_j}{2m} \right] \delta(c_i, c_j) = \mathbf{0,5018} \quad (\text{với } \mathbf{16\text{ cộng đồng}})$$
  * Giá trị $Q = 0,5018 > 0,3$ khẳng định mạng lưới phân chia thành các cụm chức năng và vùng địa lý rất rõ rệt:
    * **C0 (292 nút — 11,8%):** *Khối Điều hành Chính phủ & Bộ Ngành Trung ương* (Hubs: Phạm Minh Chính, Lê Minh Hưng, Trần Hồng Hà, Đoàn Hồng Phong).
    * **C1 (217 nút — 8,7%):** *Cụm Lãnh đạo Duyên hải Miền Trung — Đà Nẵng, Quảng Nam* (Hubs: Lê Minh Trí, Lê Ngọc Quang, Lương Nguyễn Minh Triết).
    * **C2 (212 nút — 8,5%):** *Cụm Lãnh đạo TP. Hồ Chí Minh & Đông Nam Bộ* (Hubs: Nguyễn Văn Nên, Phan Văn Mãi, Lê Thanh Hải).
    * **C3 (205 nút — 8,2%):** *Cụm Lãnh đạo Đồng bằng Sông Cửu Long — Cà Mau, An Giang* (Hubs: Nguyễn Tiến Hải, Lê Tấn Tới, Phạm Thành Ngại).
    * **C4 (200 nút — 8,0%):** *Cụm Lãnh đạo Bắc Trung Bộ & Mặt trận — Hà Tĩnh, Nghệ An* (Hubs: Bùi Thị Minh Hoài, Trần Cẩm Tú, Đinh Thế Huynh).
    * **C5 (181 nút — 7,3%):** *Khối Quốc phòng – Quân đội nhân dân* (Hubs: Phan Văn Giang, Ngô Xuân Lịch, Thái Đại Ngọc).
    * **C6 (180 nút — 7,2%):** *Khối Công an – An ninh & Hà Nội* (Hubs: Trần Sỹ Thanh, Lương Tam Quang, Vũ Đại Thắng).
    * **C8 (155 nút — 6,2%):** *Khối Quốc hội – Lập pháp & Ủy ban Quốc hội* (Hubs: Trần Thanh Mẫn, Vương Đình Huệ, Lê Quang Tùng, Lê Quang Mạnh).
    * **C9 (151 nút — 6,1%):** *Khối Lãnh đạo Đảng Trung ương qua các thời kỳ* (Hubs: Tô Lâm, Nguyễn Phú Trọng, Nguyễn Xuân Phúc, Nguyễn Thị Kim Ngân).
* **Bóc tách Hạt nhân mạng ($k$-Core Decomposition):**
  * Phép phân rã $k$-Core xác định tầng lõi sâu nhất đạt **$k_{\max} = 25$** gồm **59 chính trị gia hạt nhân** (mỗi lãnh đạo trong lõi này đều có liên kết trực tiếp với ít nhất 25 lãnh đạo khác cũng nằm trong lõi trung tâm).

---

## 4. PHẦN 3: ỨNG DỤNG ĐỒ THỊ TRI THỨC, SLM ($\le 9\text{B}$), HYBRID GRAPHRAG MULTI-HOP & WEB APP 3 TAB

### 4.1. Lựa chọn Mô hình Ngôn ngữ Nhỏ (SLM $\le 9\text{B}$) & Kiến trúc Hybrid Vector Store
1. **Mô hình SLM `Qwen2.5-7B-Instruct` (7,6 tỷ tham số $\le 9\text{B}$ — `rag/slm_client.py`):**
   * Chạy cục bộ qua **Ollama (`http://localhost:11434`)** hoặc OpenAI-compatible API; năng lực hiểu tiếng Việt hành chính, sinh JSON có cấu trúc và sinh truy vấn Cypher (Text-to-Cypher) vượt trội trong phân khúc $\le 9\text{B}$.
   * Tích hợp cơ chế **Auto-Fallback thông minh**: khi máy chưa bật Ollama, hệ thống tự động tổng hợp câu trả lời giải thích từng Hop trực tiếp từ đường đi đồ thị và câu bằng chứng báo chí, đảm bảo ứng dụng luôn sẵn sàng 100%.
2. **Vector Store Đa ngôn ngữ tốc độ cao (`rag/vector_store.py` & `rag/build_vector_index.py`):**
   * Sử dụng mô hình nhúng **`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`** (384 chiều) kết hợp ma trận NumPy Cosine chuẩn hóa L2 (độ trễ truy vấn $< 2\text{ms}$), lập chỉ mục **8.367 vectors** chia thành 3 tầng:
     * `kg_nodes` (**2.485 vectors**): Hồ sơ toàn bộ nút `:Person` kèm chức vụ, cơ quan, địa phương, cộng đồng và chỉ số SNA.
     * `kg_events` (**5.866 vectors**): Toàn bộ các cạnh sự kiện & quan hệ có bằng chứng báo chí giữa các `:Person`.
     * `kg_communities` (**16 vectors**): Bản tóm tắt toàn cục của 16 cộng đồng Louvain phục vụ **Global Search**.

### 4.2. Cơ chế Suy luận Multi-hop 4 Bước trên Đồ thị (`rag/graph_rag.py`)
1. **Bước 1 — Phân rã câu hỏi & Liên kết thực thể neo (Entity Linking):**
   * Nhận diện tên chính trị gia trực tiếp hoặc ánh xạ tên Cơ quan / Chức danh / Địa phương trong câu hỏi (ví dụ: *"Bộ Công an"*, *"UBND TP.HCM"*, *"Chính phủ"*, *"Ban Bí thư"*) về đúng các nút `:Person` lãnh đạo đại diện, kết hợp tìm kiếm vector dự phòng trên `kg_nodes`.
2. **Bước 2 — Truy xuất Đa bước trên Đồ thị (Multi-hop Graph Traversal):**
   * *Chế độ `multi_hop_pair` (2+ thực thể):* Tìm toàn bộ đường đi ngắn nhất `allShortestPaths((a:Person)-[*1..3]-(b:Person))` qua 4 nhóm cạnh chính.
   * *Chế độ `multi_hop_chain` (1 thực thể + truy vấn mở rộng):* Duyệt **Hop 1** (quan hệ & sự kiện trực tiếp của nút neo) $\rightarrow$ mở rộng **Hop 2** (liên kết bắc cầu qua các chính trị gia trung gian).
   * *Chế độ `global_summary` (Global Search):* Truy vấn `kg_communities` kết hợp mạng lưới giữa các Hubs đứng đầu cộng đồng.
   * *Text-to-Cypher an toàn:* Kiểm duyệt bằng Regex Read-Only (`validate_readonly_cypher`), chặn tuyệt đối mọi từ khóa ghi/xóa (`CREATE, MERGE, DELETE, SET, DROP`).
3. **Bước 3 — Xếp hạng Subgraph & Nén ngữ cảnh (Subgraph Reranking):**
   * Ưu tiên các cạnh thuộc nhóm `SU_KIEN` có câu bằng chứng báo chí gốc (`evidence`), trọng số `weight` cao và PageRank của nút đích lớn; gắn nhãn `hop = 0, 1, 2` cho từng nút và cạnh.
4. **Bước 4 — Sinh câu trả lời Giải thích từng Hop & Vẽ đường đi (Explainable Generation):**
   * Trình bày câu trả lời theo đúng cấu trúc **Hop 1 $\rightarrow$ Hop 2 $\rightarrow$ Kết luận & Trích dẫn báo chí**, đồng thời trả về JSON `subgraph` để giao diện Cytoscape.js tự động tô màu đường đi suy luận.

### 4.3. Thực nghiệm Đối chiếu: Vector-only RAG truyền thống vs. Hybrid GraphRAG Multi-hop
Kết quả thực nghiệm tự động trên bộ 10 câu hỏi Multi-hop & Global (`rag/compare_rag_vs_graphrag.py` $\rightarrow$ `report/eval_graphrag_comparison.md`):

| Tiêu chí Thực nghiệm (10 câu hỏi Benchmark) | Vector-only RAG truyền thống (Top-5 Vector) | Hybrid GraphRAG Multi-hop (Đồ thị `:Person`) |
|---|:---:|:---:|
| **Tỷ lệ truy vết được đường đi cấu trúc (Path Coverage)** | **0 / 10 (0%)** *(Chỉ trả về các câu văn rời rạc)* | **10 / 10 (100%)** *(Đầy đủ chuỗi liên kết Hop 1 $\rightarrow$ Hop 2)* |
| **Quy mô Subgraph suy luận trung bình mỗi câu** | 0 nút / 0 cạnh | **13,6 nút `:Person` / 33,1 cạnh liên kết** |
| **Số bằng chứng báo chí xác thực trung bình** | 5 đoạn đơn lẻ | **8,9 bằng chứng kết nối đa bước kèm thuộc tính cạnh** |
| **Khả năng trả lời câu hỏi Toàn cục (Global Community)** | Thất bại (không có tri thức cấu trúc toàn mạng) | **Chính xác** (nhờ chỉ mục `kg_communities` 16 cộng đồng Louvain) |
| **Độ trễ phản hồi trung bình** | ~25 ms | **~30 – 180 ms** (Dual-Backend Neo4j + In-Memory Graph) |

### 4.4. Nền tảng Web App Thống nhất 3 Tab (`app/server.py` & `app/static/`)
Ứng dụng Web được xây dựng bằng **FastAPI + Chart.js + Cytoscape.js** (đóng gói sẵn thư viện offline trong `app/static/vendor/` đảm bảo hoạt động 100% không cần Internet khi bảo vệ):
* **Tab 1 — Toàn cảnh Mạng lưới (SNA Overview Dashboard):** Hiển thị 6 thẻ KPI tổng quan (`2.485 Person`, `33.059 cạnh`, $\sigma = 58,68$, $Q = 0,5018$, $k_{\max} = 25$, Precision `95,2%`), bảng kiểm chứng Small-World, biểu đồ phân bố 16 loại quan hệ, biểu đồ phân tầng $k$-Core, bảng xếp hạng Top PageRank / Betweenness / Out-Degree / In-Degree và bản đồ Hubs của 16 cộng đồng Louvain.
* **Tab 2 — Chân dung Toàn cảnh 360° của Node (`Person Profile Explorer`):** Tìm kiếm Autocomplete tức thì theo tên, chức vụ, cơ quan hoặc tỉnh thành; hiển thị thẻ hồ sơ lãnh đạo, **biểu đồ Radar 5 chỉ số SNA cá nhân so với trung bình toàn mạng**, biểu đồ cơ cấu quan hệ & dòng thời gian hoạt động theo tháng, **Đồ thị lân cận Ego-Network 1–2 hop tương tác** (nhấp đúp vào bất kỳ lãnh đạo láng giềng nào để chuyển sang hồ sơ người đó) và danh sách trích dẫn báo chí gốc.
* **Tab 3 — Trợ lý Hỏi đáp Suy luận Multi-hop (`GraphRAG Chatbot`):** Khung hỏi đáp bên trái tích hợp 6 câu hỏi mẫu Multi-hop & Global kèm chế độ **So sánh trực tiếp với Vector RAG thường**; khung đồ thị Cytoscape.js bên phải tự động vẽ và tô sáng đường đi suy luận **Hop 0 (Cam) $\rightarrow$ Hop 1 (Xanh dương) $\rightarrow$ Hop 2 (Xanh lá)**, cho phép nhấp vào từng cạnh để kiểm tra câu bằng chứng gốc và xem câu lệnh Cypher đã thực thi.

---

## 5. HƯỚNG DẪN CHẠY HỆ THỐNG VÀ TRUY VẤN NEO4J CYPHER

### 5.1. Các lệnh khởi chạy nhanh trên máy
```powershell
# 1. Dựng đồ thị đồng nhất 1 loại nút Person (2.485 nút, 33.059 cạnh) & kiểm định
python graph/build_graph.py
python graph/validate_graph.py

# 2. Chạy phân tích SNA toàn diện & xây dựng Vector Index (8.367 vectors)
python stats/sna_analysis.py
python rag/build_vector_index.py
python rag/compare_rag_vs_graphrag.py

# 3. (Khi bật Docker Desktop) Nạp đồ thị Person-only & chỉ số SNA vào Neo4j
docker compose up -d
Start-Sleep -Seconds 30
python graph/load_neo4j.py --reset
python stats/sna_analysis.py --write-neo4j

# 4. Khởi chạy Web App 3 Tab tại http://127.0.0.1:8090
uvicorn app.server:app --host 127.0.0.1 --port 8090
```

### 5.2. Các câu truy vấn Cypher tiêu biểu trên Neo4j (`http://localhost:7474`)

#### 1. Truy vấn các cạnh Sự kiện Chỉ đạo điều hành giữa các Chính trị gia (`CHI_DAO`):
```cypher
MATCH (leader:Person)-[r:CHI_DAO]->(target:Person)
WHERE coalesce(r. evidence, '') <> ''
RETURN leader.name AS LanhDaoChiDao,
       target.name AS CanBoNhanChiDao,
       r.org_name AS CoQuanLienQuan,
       r.action_content AS NoiDungChiDao,
       r.date AS Ngay,
       r.evidence AS BangChung
ORDER BY r.weight DESC, r.date DESC
LIMIT 15;
```

#### 2. Tìm đường đi ngắn nhất Multi-hop giữa hai Chính trị gia bất kỳ:
```cypher
MATCH (a:Person {name: 'Phạm Minh Chính'}), (b:Person {name: 'Phan Văn Mãi'})
MATCH p = allShortestPaths((a)-[*1..3]-(b))
RETURN p
LIMIT 10;
```

#### 3. Truy vấn 59 Chính trị gia thuộc Lõi Hạt nhân Trung tâm sâu nhất ($k\text{-Core} = 25$):
```cypher
MATCH (p:Person)
WHERE p.k_core = 25
RETURN p.name AS ChinhTriGia, p.chuc_vu AS ChucVu, p.co_quan AS CoQuan,
       p.pagerank AS PageRank, p.betweenness AS Betweenness, p.degree AS Bac,
       p.community_name AS CongDong
ORDER BY p.pagerank DESC;
```

---

## 6. CẤU TRÚC THƯ MỤC DỰ ÁN HOÀN CHỈNH

```text
Xaydungdothi_PTMXH/
├── config/                         # Từ điển chuẩn hóa cơ quan, cấu hình tỉnh thành 2025
├── crawler/                        # Thu thập tin tức Thời sự - Nội chính (Báo Chính phủ, VnExpress...)
├── preprocess/                     # Chuẩn hóa văn bản, tách 442.314 câu từ 16.757 bài báo
├── extraction/                     # Module NLP: NER, Entity Linking, trích xuất quan hệ & sự kiện
│   ├── textnorm.py                 # Chuẩn hóa Unicode NFC & quy tắc dấu tiếng Việt
│   ├── ner_link.py                 # Nhận diện & liên kết thực thể Person
│   ├── relations.py                # Trích xuất quan hệ theo luật cú pháp
│   ├── event_extractor.py          # Bóc tách tham số sự kiện chi tiết (underthesea chunking)
│   ├── evaluate.py                 # Tính Precision, KTC 95% Wilson & hệ số Cohen's Kappa
│   └── evaluate_event_benchmark.py # Đánh giá trên Benchmark 78 câu chuẩn BKEE / ACE 2005
├── graph/                          # Xây dựng & quản trị đồ thị Neo4j
│   ├── build_graph.py              # Dựng đồ thị đồng nhất 1 loại nút Person (2.485 nút) & 4 nhóm cạnh chính
│   ├── validate_graph.py           # Kiểm định toàn vẹn nút Person & 33.059 cạnh (0 nút cô lập)
│   ├── load_neo4j.py               # Nạp đồ thị Person-only vào Neo4j
│   └── cypher/                     # Schema, thuộc tính hiển thị & truy vấn mẫu
├── stats/                          # Phân tích Mạng xã hội (SNA)
│   └── sna_analysis.py             # Small-World (σ=58,68), PageRank, Betweenness, Louvain (Q=0,5018), k-Core (k=25)
├── rag/                            # Hệ thống SLM (<= 9B) & Hybrid GraphRAG Multi-hop
│   ├── slm_client.py               # Kết nối Qwen2.5-7B-Instruct qua Ollama / OpenAI API
│   ├── vector_store.py             # Vector Store NumPy Cosine tốc độ cao (<2ms)
│   ├── build_vector_index.py       # Tạo 8.367 vectors (kg_nodes, kg_events, kg_communities)
│   ├── graph_rag.py                # Pipeline 4 bước Multi-hop GraphRAG (Dual-Backend Neo4j + In-Memory)
│   └── compare_rag_vs_graphrag.py  # Thực nghiệm so sánh Vector-only RAG vs GraphRAG Multi-hop
├── app/                            # Ứng dụng Web Thống nhất 3 Tab (FastAPI + Chart.js + Cytoscape.js offline)
│   ├── server.py                   # Backend REST API phục vụ 3 Tab
│   └── static/                     # Giao diện HTML5 / CSS3 / JS + thư viện đồ họa offline
├── viz/                            # Giao diện WebGL Sigma.js xem toàn mạng (2.485 nút, 33.059 cạnh)
├── tests/                          # Bộ 11 Unit Tests kiểm thử tự động toàn dự án (pytest)
└── report/                         # Báo cáo học thuật & biểu đồ
    ├── bao_cao.md                  # Báo cáo tổng hợp cuối kỳ (Markdown)
    ├── bao_cao.docx                # Báo cáo tổng hợp cuối kỳ (Microsoft Word)
    ├── sna_report.md               # Báo cáo chi tiết kết quả SNA
    ├── eval_graphrag_comparison.md # Báo cáo thực nghiệm Vector RAG vs GraphRAG
    └── figures/                    # Bộ biểu đồ phân tích SNA (300 DPI)
```
