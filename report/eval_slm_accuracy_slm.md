# Độ chính xác GraphRAG + SLM qwen2.5:3b trên 15 câu hỏi dữ kiện

- Tự động (khớp đáp án bắt buộc, không chứa khẳng định sai): **14/15**
- Độ trễ trung vị: **1.1 s**, lớn nhất 2.5 s

| # | Câu hỏi | Đáp án kiểm chứng | Tự động | Thiếu / Sai | Độ trễ (s) |
|---:|---|---|:---:|---|---:|
| 1 | Tô Lâm hiện đang giữ những chức vụ nào? | Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07) | ✓ | – | 1.7 |
| 2 | Lê Minh Hưng hiện giữ chức vụ gì? | Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ | ✓ | – | 0.9 |
| 3 | Trần Thanh Mẫn đang giữ những chức vụ gì? | Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị | ✓ | – | 1.1 |
| 4 | Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì? | Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06) | ✓ | – | 1.1 |
| 5 | Võ Văn Thưởng hiện còn là Chủ tịch nước không? | Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21 | ✓ | – | 1.0 |
| 6 | Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào? | 2021-04-08 đến 2026-04-08 | ✓ | – | 1.2 |
| 7 | Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào? | Từ 2024-06-06 | ✓ | – | 0.9 |
| 8 | Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào? | 2021-04-05 đến 2026-04-07 | ✓ | – | 1.2 |
| 9 | Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào? | 2018-05-09 đến 2025-01-23 | ✓ | – | 1.2 |
| 10 | Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào? | 2016 đến 2024 | ✓ | – | 1.1 |
| 11 | Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào? | 2021-04-08 đến 2025-10-24 | ✓ | – | 1.1 |
| 12 | Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì? | Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An | ✗ | Long An | 1.0 |
| 13 | Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong? | Nguyễn Quốc Đoàn (từ 2026-04-08) | ✓ | – | 1.8 |
| 14 | Ai đang là Chủ tịch UBND TP.HCM? | Nguyễn Văn Được (từ 2025-03-05) | ✓ | – | 1.3 |
| 15 | Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau? | Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp) | ✓ | – | 2.5 |

## Câu trả lời đầy đủ

### 1. Tô Lâm hiện đang giữ những chức vụ nào?

*Đáp án kiểm chứng:* Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07)

Tô Lâm hiện giữ chức Tổng Bí thư, Chủ tịch nước và Ủy viên Bộ Chính trị. Ông cũng là Ủy viên Ban Thường vụ Đảng ủy Công an Trung ương từ năm 2025.

### 2. Lê Minh Hưng hiện giữ chức vụ gì?

*Đáp án kiểm chứng:* Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ

Lê Minh Hưng hiện giữ chức vụ Thủ tướng và Bí thư Đảng ủy Chính phủ.

### 3. Trần Thanh Mẫn đang giữ những chức vụ gì?

*Đáp án kiểm chứng:* Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị

Trần Thanh Mẫn đang giữ chức Bí thư Đảng ủy Quốc hội, Chủ tịch Quốc hội và Ủy viên Bộ Chính trị.

### 4. Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì?

*Đáp án kiểm chứng:* Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06)

Phan Văn Mãi hiện không còn là Chủ tịch UBND TP.HCM, ông đang giữ chức Ủy viên Quốc hội và Chủ nhiệm Ủy ban Kinh tế và Tài chính.

### 5. Võ Văn Thưởng hiện còn là Chủ tịch nước không?

*Đáp án kiểm chứng:* Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21

Võ Văn Thưởng hiện không còn là Chủ tịch nước. Nhiệm kỳ của ông đã kết thúc vào ngày 2024-03-21.

### 6. Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2026-04-08

Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn từ 2021-04-08 đến 2026-04-08.

### 7. Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào?

*Đáp án kiểm chứng:* Từ 2024-06-06

Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ ngày 06/06/2024.

### 8. Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-05 đến 2026-04-07

Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn từ 2021-04-05 đến 2026-04-07.

### 9. Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào?

*Đáp án kiểm chứng:* 2018-05-09 đến 2025-01-23

Trần C Mỹ Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương từ 2018-05-09 đến 2025-01-23.

### 10. Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào?

*Đáp án kiểm chứng:* 2016 đến 2024

Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ 2016-04-08 đến 2024-08-26.

### 11. Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2025-10-24

Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn từ 2021-04-08 đến 2025-10-24.

### 12. Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì?

*Đáp án kiểm chứng:* Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An

Nguyễn Văn Được trước khi làm Chủ tịch UBND TP.HCM giữ chức Phó Bí thư, Thành ủy Thành phố Hồ Chí Minh.

### 13. Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong?

*Đáp án kiểm chứng:* Nguyễn Quốc Đoàn (từ 2026-04-08)

Nguyễn Quốc Đoàn là Tổng Thanh tra Chính phủ sau khi Đoàn Hồng Phong. Hiện tại ông giữ chức này từ tháng 4/2026 đến nay. Trước đó, ông từng giữ các vị trí khác như Phó Tổng Thanh tra và Bí thư Tỉnh ủy Lạng Sơn.

### 14. Ai đang là Chủ tịch UBND TP.HCM?

*Đáp án kiểm chứng:* Nguyễn Văn Được (từ 2025-03-05)

Chủ tịch UBND TP.HCM hiện tại là Nguyễn Văn Được. Ông đang giữ chức này trong giai đoạn từ 2025-03-05 đến nay.

### 15. Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau?

*Đáp án kiểm chứng:* Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp)

**Phạm Minh Chính** và **Trần Hồng Hà** có liên kết trực tiếp:
- **Phạm Minh Chính** chỉ đạo **Trần Hồng Hà** (2026-03-03).
- **Phạm Minh Chính** lãnh đạo trực tiếp (Thủ tướng -> Phó Thủ tướng; Thủ tướng -> Bộ trưởng) **Trần Hồng Hà** (2021-04-05).
