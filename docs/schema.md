# Schema Đồ thị Mạng xã hội Chính trị – Hành chính Việt Nam (Monopartite `:Person`)

## 1. Mô hình Đồ thị Đồng nhất 1 Loại Nút (`:Person`)

Thay vì giữ các siêu nút tổ chức (`Chính phủ`, `Quốc hội`) gây méo đường đi ngắn nhất và hệ số phân cụm, toàn bộ thực thể cơ quan, chức vụ, sự kiện điều hành và địa phương được chiếu thời gian thực (bitemporal projection) sang **đồ thị thuộc tính 1-mode `:Person`** (`data/processed/graph/nodes_person.csv` và `data/processed/graph/edges.csv`).

### Bảng nút `nodes_person.csv` (16 trường chuẩn hóa)

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| `id` | `string` | Định danh duy nhất (`per:<slug>` cho hồ sơ neo Wikipedia; `per:news:<slug>[__<tinh>]` cho nhân vật xác thực từ báo chí) |
| `name` | `string` | Họ và tên chuẩn hóa Unicode NFC (đã tách học hàm/cấp hàm và hậu tố định hướng) |
| `hien_thi` | `string` | Nhãn hiển thị tóm tắt (`Họ tên · Chức vụ đương nhiệm`) |
| `chuc_vu` | `string` | Tối đa 2 chức vụ đương nhiệm ưu tiên theo thứ bậc điều hành (hoặc `Nguyên ...` nếu đã nghỉ) |
| `co_quan` | `string` | Cơ quan công tác chính hiện tại |
| `tinh_thanh` | `string` | Địa bàn công tác / quê quán gắn với hồ sơ |
| `danh_sach_chuc_vu` | `string` | Chuỗi lịch sử nhiệm kỳ bitemporal phân tách bởi ` \| `, định dạng `Chức danh · Cơ quan (YYYY-MM-DD–YYYY-MM-DD\|nay)` |
| `wiki_title`, `wikidata` | `string` | Tiêu đề trang Wikipedia tiếng Việt và mã Wikidata QID (nếu có) |
| `birth_year`, `birth_place`, `hometown` | `string` | Năm sinh, nơi sinh, quê quán (chỉ ghi khi nguồn nêu rõ) |
| `status` | `string` | `đương nhiệm` / trạng thái công tác |
| `source` | `string` | Nguồn gốc định danh (`wikipedia`, `news`, hoặc kết hợp) |
| `news_article_count` | `int` | Tổng số lượt bài báo nhắc tới nhân vật trong kho ngữ liệu |
| `verification_status` | `string` | Trạng thái kiểm định (`linked` trên toàn bộ thành phần liên thông lớn nhất GCC) |

---

## 2. Bảng cạnh `edges.csv` (30 trường, 4 nhóm ngữ nghĩa, 17 loại quan hệ)

Mỗi cạnh nối hai đỉnh `:Person` (`src` – `dst`), lưu kèm cờ hướng `directed` (`True` cho 11 quan hệ bất đối xứng, `False` cho 6 quan hệ đối xứng), trọng số `weight` / `event_count`, khoảng hiệu lực `[start, end]`, các tham số sự kiện (`event_date`, `role`, `org_name`, `province`, `action_content`, `appoint_type`, `tenure`, `legal_doc`, `deadline`, `urgency`, `penalty_form`, `violation_reason`), câu bằng chứng nguyên văn `evidence`, URL nguồn `source` và danh sách sự kiện chi tiết `events_json`.

### 2.1. Nhóm Sự kiện Điều hành (`SU_KIEN` — 10 loại quan hệ)
- **Bất đối xứng (`directed = True`, `src → dst`):**
  - `BO_NHIEM`: Cấp/người có thẩm quyền phê chuẩn, chỉ định, bổ nhiệm $\rightarrow$ cán bộ được bổ nhiệm.
  - `DIEU_DONG`: Cấp/người quyết định điều động, luân chuyển $\rightarrow$ cán bộ được điều động.
  - `MIEN_NHIEM`: Cấp/người miễn nhiệm, cho thôi chức $\rightarrow$ cán bộ thôi giữ chức.
  - `KY_LUAT`: Cơ quan/lãnh đạo ra quyết định kỷ luật $\rightarrow$ cá nhân bị kỷ luật (`penalty_form`, `violation_reason`).
  - `CHI_DAO`: Lãnh đạo ra chỉ đạo, giao nhiệm vụ $\rightarrow$ lãnh đạo đơn vị thực hiện (`action_content`, `deadline`, `urgency`).
  - `CHU_TRI`: Người chủ trì phiên họp/hội nghị $\rightarrow$ thủ trưởng đơn vị tham gia.
  - `BAO_CAO_DE_XUAT`: Cấp dưới/đại biểu báo cáo, kiến nghị, trình $\rightarrow$ lãnh đạo cấp trên tiếp nhận.
  - `KIEM_TRA`: Trưởng đoàn kiểm tra/thanh tra/giám sát $\rightarrow$ lãnh đạo đơn vị được kiểm tra.
- **Đối xứng (`directed = False`, `src ↔ dst`, chuẩn hóa `src < dst`):**
  - `THAM_DU_CUNG`: Đồng tham dự sự kiện, hội nghị, đoàn công tác trong cùng bản tin.
  - `TIEP_GAP_MAT`: Tiếp xã giao, hội kiến, làm việc song phương ngang vai.

### 2.2. Nhóm Chức vụ & Thứ bậc (`CHUC_VU` — 4 loại quan hệ)
- `LANH_DAO_TRUC_TIEP` (`True`): Cấp trên trực tiếp $\rightarrow$ cấp dưới (đã giao khoảng hiệu lực nhiệm kỳ `[start, end]` thực tế của cả hai phía).
- `CAP_PHO` (`True`): Cấp phó $\rightarrow$ thủ trưởng đơn vị.
- `KE_NHIEM` (`True`): Người kế nhiệm $\rightarrow$ người tiền nhiệm tại cùng chức vụ một ghế.
- `CUNG_CHUC_VU` (`False`): Đồng nhiệm giữ chức vụ nhiều ghế (Phó Thủ tướng, Thứ trưởng, Phó Chủ tịch...) tại cùng đơn vị cụ thể với thời gian giao nhau nghiêm ngặt $\ge 30$ ngày và không trùng quan hệ `KE_NHIEM`.

### 2.3. Nhóm Cơ quan (`CO_QUAN` — 2 loại quan hệ)
- `CUNG_CO_QUAN` (`False`): Cùng công tác tại một đơn vị cụ thể có nhiệm kỳ giao nhau $\ge 30$ ngày.
- `PHOI_HOP` (`False`): Quan hệ phối hợp liên ngành giữa lãnh đạo hai cơ quan.

### 2.4. Nhóm Địa phương (`DIA_PHUONG` — 1 loại quan hệ)
- `CUNG_DIA_PHUONG` (`False`): Cầu nối đồng địa bàn hành chính cho nhân sự địa phương.

---

## 3. Quy tắc Bitemporal & Sáp nhập Hành chính 2025

1. **Tách biệt Thời điểm Quan sát ($t_{\text{pub}}$) và Khoảng Hiệu lực ($[t_v^s, t_v^e]$):** Câu báo tại ngày $t_{\text{pub}}$ chỉ là quan sát điểm; tiền tố `nguyên/cựu` khóa $t_v^e \le t_{\text{pub}}$ (`current = False`).
2. **Đóng nhiệm kỳ tự động (`consolidate_positions`):** Tự động đóng nhiệm kỳ mở (`–nay`) khi: (a) có người kế nhiệm chức vụ một ghế sau $\ge 30$ ngày, (b) chính nhân sự đó được thăng chức từ cấp phó lên cấp trưởng tại cùng đơn vị (`self_promotion_to_head`), hoặc (c) có sự kiện `MIEN_NHIEM`/`DIEU_DONG`/`KY_LUAT` khớp chức danh – đơn vị.
3. **Bảo toàn địa giới lịch sử trước/sau sáp nhập 2025:** Giữ nguyên tên bộ ngành/tỉnh thành lịch sử gắn kèm khoảng thời gian đã đóng trước sáp nhập (`config/org_mergers_2025.json`, `config/provinces_2025.json`: 63 $\rightarrow$ 34 tỉnh/thành từ 01/07/2025; 24 bộ/ủy ban hợp nhất đầu năm 2025), đồng thời ánh xạ động bí danh sau sáp nhập trong `GraphRAGEngine` mà không mã hóa cứng nhân sự cũ.
4. **Kiểm định bất biến cấu trúc (`graph/validate_graph.py` & `stats/audit_edge_direction.py`):** 0 nút mồ côi, 0 cạnh tự khuyên, 0 bản sao ngược chiều trên toàn bộ cạnh đối xứng và 0 cặp mâu thuẫn hai chiều trên toàn bộ 10 quan hệ thứ bậc/mệnh lệnh bất đối xứng.
