# Độ chính xác GraphRAG + SLM qwen2.5:7b trên 15 câu hỏi dữ kiện

- Tự động (khớp đáp án bắt buộc, không chứa khẳng định sai): **14/15**
- Độ trễ trung vị: **5.3 s**, lớn nhất 23.2 s

| # | Câu hỏi | Đáp án kiểm chứng | Tự động | Thiếu / Sai | Độ trễ (s) |
|---:|---|---|:---:|---|---:|
| 1 | Tô Lâm hiện đang giữ những chức vụ nào? | Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07) | ✓ | – | 23.2 |
| 2 | Lê Minh Hưng hiện giữ chức vụ gì? | Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ | ✓ | – | 5.3 |
| 3 | Trần Thanh Mẫn đang giữ những chức vụ gì? | Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị | ✓ | – | 5.3 |
| 4 | Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì? | Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06) | ✓ | – | 5.9 |
| 5 | Võ Văn Thưởng hiện còn là Chủ tịch nước không? | Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21 | ✓ | – | 5.0 |
| 6 | Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào? | 2021-04-08 đến 2026-04-08 | ✓ | – | 5.1 |
| 7 | Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào? | Từ 2024-06-06 | ✓ | – | 3.8 |
| 8 | Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào? | 2021-04-05 đến 2026-04-07 | ✓ | – | 4.9 |
| 9 | Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào? | 2018-05-09 đến 2025-01-23 | ✓ | – | 6.9 |
| 10 | Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào? | 2016 đến 2024 | ✓ | – | 4.6 |
| 11 | Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào? | 2021-04-08 đến 2025-10-24 | ✓ | – | 4.8 |
| 12 | Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì? | Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An | ✗ | Bí thư | 6.1 |
| 13 | Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong? | Nguyễn Quốc Đoàn (từ 2026-04-08) | ✓ | – | 5.9 |
| 14 | Ai đang là Chủ tịch UBND TP.HCM? | Nguyễn Văn Được (từ 2025-03-05) | ✓ | – | 5.4 |
| 15 | Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau? | Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp) | ✓ | – | 17.8 |

## Câu trả lời đầy đủ

### 1. Tô Lâm hiện đang giữ những chức vụ nào?

*Đáp án kiểm chứng:* Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07)

Tô Lâm hiện đang giữ chức vụ Tổng Bí thư Ban Chấp hành Trung ương Đảng, Chủ tịch nước và Ủy viên Bộ Chính trị.

### 2. Lê Minh Hưng hiện giữ chức vụ gì?

*Đáp án kiểm chứng:* Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ

Lê Minh Hưng hiện giữ chức vụ Thủ tướng Chính phủ, Bí thư Đảng ủy Chính phủ và Phó Chủ tịch Hội đồng Quốc phòng và An ninh Việt Nam.

### 3. Trần Thanh Mẫn đang giữ những chức vụ gì?

*Đáp án kiểm chứng:* Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị

Trần Thanh Mẫn đang giữ chức Bí thư Đảng ủy Quốc hội, Chủ tịch Quốc hội và là Ủy viên Bộ Chính trị.

### 4. Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì?

*Đáp án kiểm chứng:* Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06)

Phan Văn Mãi không còn là Chủ tịch UBND TP.HCM. Hiện nay ông giữ chức vụ Chủ nhiệm Ủy ban Kinh tế và Tài chính, Ủy viên Ủy ban Thường vụ Quốc hội.

### 5. Võ Văn Thưởng hiện còn là Chủ tịch nước không?

*Đáp án kiểm chứng:* Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21

Võ Văn Thưởng không còn là Chủ tịch nước. Ông đã kết thúc nhiệm kỳ từ ngày 21 tháng 3 năm 2024.

### 6. Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2026-04-08

Tổng Thanh tra Chính phủ Đoàn Hồng Phong giữ chức vụ này từ 8/4/2021 đến 8/4/2026.

### 7. Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào?

*Đáp án kiểm chứng:* Từ 2024-06-06

Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ ngày 6 tháng 6 năm 2024.

### 8. Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-05 đến 2026-04-07

Phạm Minh Chính giữ chức Thủ tướng Chính phủ từ 5 tháng 4 năm 2021 đến 7 tháng 4 năm 2026.

### 9. Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào?

*Đáp án kiểm chứng:* 2018-05-09 đến 2025-01-23

Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương từ 09/05/2018 đến 23/01/2025.

### 10. Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào?

*Đáp án kiểm chứng:* 2016 đến 2024

Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm 2016 đến năm 2024.

### 11. Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2025-10-24

Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao từ 8/4/2021 đến 24/10/2025.

### 12. Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì?

*Đáp án kiểm chứng:* Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An

Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ Phó Chủ tịch Ủy ban nhân dân tỉnh Long An từ năm 2015 đến 2019.

### 13. Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong?

*Đáp án kiểm chứng:* Nguyễn Quốc Đoàn (từ 2026-04-08)

Sau Đoàn Hồng Phong là Nguyễn Quốc Đoàn. Ông đương nhiệm từ ngày 8 tháng 4 năm 2026 đến nay.

### 14. Ai đang là Chủ tịch UBND TP.HCM?

*Đáp án kiểm chứng:* Nguyễn Văn Được (từ 2025-03-05)

Chủ tịch UBND TP.HCM hiện tại là Nguyễn Văn Được, kể từ 2025-03-05.

### 15. Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau?

*Đáp án kiểm chứng:* Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp)

Phạm Minh Chính từng lãnh đạo trực tiếp Trần Hồng Hà khi ông Trần Hồng Hà là Phó Thủ tướng. Phạm Minh Chính cũng chỉ đạo Trần Hồng Hà trong vai trò Trưởng Ban Chỉ đạo quốc gia về IUU.
