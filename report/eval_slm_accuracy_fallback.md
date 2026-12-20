# Độ chính xác GraphRAG + fallback có cấu trúc trên 15 câu hỏi dữ kiện

- Tự động (khớp đáp án bắt buộc, không chứa khẳng định sai): **15/15**
- Độ trễ trung vị: **0.0 s**, lớn nhất 0.4 s

| # | Câu hỏi | Đáp án kiểm chứng | Tự động | Thiếu / Sai | Độ trễ (s) |
|---:|---|---|:---:|---|---:|
| 1 | Tô Lâm hiện đang giữ những chức vụ nào? | Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07) | ✓ | – | 0.3 |
| 2 | Lê Minh Hưng hiện giữ chức vụ gì? | Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ | ✓ | – | 0.1 |
| 3 | Trần Thanh Mẫn đang giữ những chức vụ gì? | Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị | ✓ | – | 0.0 |
| 4 | Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì? | Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06) | ✓ | – | 0.0 |
| 5 | Võ Văn Thưởng hiện còn là Chủ tịch nước không? | Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21 | ✓ | – | 0.0 |
| 6 | Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào? | 2021-04-08 đến 2026-04-08 | ✓ | – | 0.1 |
| 7 | Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào? | Từ 2024-06-06 | ✓ | – | 0.1 |
| 8 | Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào? | 2021-04-05 đến 2026-04-07 | ✓ | – | 0.1 |
| 9 | Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào? | 2018-05-09 đến 2025-01-23 | ✓ | – | 0.0 |
| 10 | Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào? | 2016 đến 2024 | ✓ | – | 0.0 |
| 11 | Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào? | 2021-04-08 đến 2025-10-24 | ✓ | – | 0.0 |
| 12 | Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì? | Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An | ✓ | – | 0.0 |
| 13 | Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong? | Nguyễn Quốc Đoàn (từ 2026-04-08) | ✓ | – | 0.4 |
| 14 | Ai đang là Chủ tịch UBND TP.HCM? | Nguyễn Văn Được (từ 2025-03-05) | ✓ | – | 0.4 |
| 15 | Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau? | Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp) | ✓ | – | 0.0 |

## Câu trả lời đầy đủ

### 1. Tô Lâm hiện đang giữ những chức vụ nào?

*Đáp án kiểm chứng:* Tổng Bí thư (từ 2024-08-03) và Chủ tịch nước (từ 2026-04-07)

**Tô Lâm** (Tổng Bí thư · Ban Chấp hành Trung ương Đảng; Chủ tịch nước · Chủ tịch nước):
- **Đang đương nhiệm:** Tổng Bí thư · Ban Chấp hành Trung ương Đảng (2024-08-03–nay); Chủ tịch nước · Chủ tịch nước (2026-04-07–nay); Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương (2025-12-04–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2022-01-06–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Bí thư · Đảng ủy Công an Trung ương (2022-03-24–2024-06-11); Bộ trưởng · Bộ Công an (2016-04-09–2024-05-22).

### 2. Lê Minh Hưng hiện giữ chức vụ gì?

*Đáp án kiểm chứng:* Thủ tướng Chính phủ (từ 2026-04-07), Bí thư Đảng ủy Chính phủ

**Lê Minh Hưng** (Thủ tướng · Chính phủ; Bí thư · Đảng ủy Chính phủ):
- **Đang đương nhiệm:** Thủ tướng · Chính phủ (2026-04-07–nay); Bí thư · Đảng ủy Chính phủ (2026-04-07–nay); Phó Chủ tịch · Hội đồng Quốc phòng và An ninh Việt Nam (2026-04-07–nay); Bí thư Trung ương Đảng · Ban Bí thư (2024-06-13–nay); Chánh Văn phòng · Văn phòng Trung ương (2022-01-28–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2024-05-18–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Trưởng ban · Ban Tổ chức Trung ương (2024-05-16–2026-04-08); Chánh Văn phòng · Văn phòng Trung ương Đảng (2022-02-01–2024-06-03).

### 3. Trần Thanh Mẫn đang giữ những chức vụ gì?

*Đáp án kiểm chứng:* Chủ tịch Quốc hội (từ 2024-05-20), Bí thư Đảng ủy Quốc hội, Ủy viên Bộ Chính trị

**Trần Thanh Mẫn** (Bí thư · Đảng ủy Quốc hội; Chủ tịch · Quốc hội):
- **Đang đương nhiệm:** Bí thư · Đảng ủy Quốc hội (2025-02-20–nay); Chủ tịch · Quốc hội (2024-05-20–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2022-01-14–nay).

### 4. Phan Văn Mãi hiện có còn là Chủ tịch UBND TP.HCM không? Hiện nay ông giữ chức vụ gì?

*Đáp án kiểm chứng:* Không — đã thôi Chủ tịch UBND TP.HCM (2024–2025-03-05); hiện là Chủ nhiệm Ủy ban Kinh tế và Tài chính (từ 2026-04-06)

**Phan Văn Mãi** (Chủ nhiệm · Ủy ban Kinh tế và Tài chính; Ủy viên · Ủy ban Thường vụ Quốc hội):
- **Đang đương nhiệm:** Chủ nhiệm · Ủy ban Kinh tế và Tài chính (2025-10-14–nay); Ủy viên · Ủy ban Thường vụ Quốc hội (2025-02-18–nay); Đại biểu Quốc hội · Quốc hội (2021-05-23–nay); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2016-01-26–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Phó Bí thư · Thành ủy Thành phố Hồ Chí Minh (2023-12-29–2025-02-18); Chủ tịch · Ủy ban nhân dân thành phố Hồ Chí Minh (2022-01-05–2025-03-05); Phó Bí thư Thường trực · Thành ủy Thành phố Hồ Chí Minh (2021-06-01–2023-12-29); Bí thư · Tỉnh ủy Bến Tre (2019-07-12–2021-07-03).

### 5. Võ Văn Thưởng hiện còn là Chủ tịch nước không?

*Đáp án kiểm chứng:* Không — giữ chức Chủ tịch nước 2023-03-02 đến 2024-03-21

**Võ Văn Thưởng** (Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương; Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng):
- **Đang đương nhiệm:** Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương (2023-06-15–nay); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2022-11-14–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2022-01-08–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Chủ tịch · Hội đồng Quốc phòng và An ninh Việt Nam (2023-03-10–2025-10-02); Chủ tịch nước · Chủ tịch nước (2023-03-02–2024-03-21); Thường trực Ban Bí thư · Ban Bí thư (2021-02-05–2023-03-06).

### 6. Đoàn Hồng Phong giữ chức Tổng Thanh tra Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2026-04-08

**Đoàn Hồng Phong** (Tổng Thanh tra · Chính phủ Việt Nam):
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Tổng Thanh tra · Thanh tra Chính phủ (2021-04-08–2026-04-08); Bí thư · Tỉnh ủy Nam Định (2015-09-24–2021-05-06); Chủ tịch · Ủy ban nhân dân tỉnh Nam Định (2014-06-23–2015-10-28); Phó Chủ tịch · Ủy ban nhân dân tỉnh Nam Định (2009–2014); Bí thư · Huyện ủy Ý Yên (2008–2009); Giám đốc · Sở Tài chính Nam Định (–2008); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2016-01-26–2026-01-22).

### 7. Lương Tam Quang giữ chức Bộ trưởng Bộ Công an từ khi nào?

*Đáp án kiểm chứng:* Từ 2024-06-06

**Lương Tam Quang** (Bí thư · Đảng ủy Công an Trung ương; Bộ trưởng · Bộ Công an):
- **Đang đương nhiệm:** Bí thư · Đảng ủy Công an Trung ương (2024-06-11–nay); Bộ trưởng · Bộ Công an (2024-06-06–nay); Ủy viên Ban Thường vụ · Đảng ủy Chính phủ (2026-01-23–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2025-02-26–nay); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2022-01-14–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Thứ trưởng · Bộ Công an (2022-01-14–2024-06-06).

### 8. Phạm Minh Chính giữ chức Thủ tướng Chính phủ trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-05 đến 2026-04-07

**Phạm Minh Chính** (Bí thư · Ban cán sự Đảng Chính phủ; Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ):
- **Đang đương nhiệm:** Bí thư · Ban cán sự Đảng Chính phủ (2022-07-15–nay); Bí thư Ban cán sự đảng · Ban cán sự Đảng Chính phủ (2022-04-21–nay); Ủy viên Ban Thường vụ · Đảng ủy Công an Trung ương (2022-12-07–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Bí thư · Đảng ủy Chính phủ (2025-02-03–2026-04-07); Thủ tướng · Chính phủ (2021-04-05–2026-04-07); Phó Chủ tịch · Hội đồng Quốc phòng và An ninh Việt Nam (2021-04-05–2026-04-07); Ủy viên Bộ Chính trị · Bộ Chính trị (–2026-04-10).

### 9. Trần Cẩm Tú giữ chức Chủ nhiệm Ủy ban Kiểm tra Trung ương trong thời gian nào?

*Đáp án kiểm chứng:* 2018-05-09 đến 2025-01-23

**Trần Cẩm Tú** (Thường trực Ban Bí thư · Ban Bí thư; Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng):
- **Đang đương nhiệm:** Thường trực Ban Bí thư · Ban Bí thư (2024-10-25–nay); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2025-10-16–nay); Ủy viên Bộ Chính trị · Bộ Chính trị (2022-01-08–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Chủ nhiệm · Ủy ban Kiểm tra Trung ương (2018-05-09–2025-01-23); Phó Chủ nhiệm · Ủy ban Kiểm tra Trung ương (2015-03-06–2018-05-09); Bí thư · Tỉnh ủy Thái Bình (2011-08-20–2015-03-06); Phó Chủ nhiệm · Ủy ban Kiểm tra Trung ương (2011-01-19–2011-08-20); Ủy viên · Ủy ban Kiểm tra Trung ương (2009-01-13–2011-01-19).

### 10. Nguyễn Hòa Bình làm Chánh án Tòa án nhân dân tối cao từ năm nào đến năm nào?

*Đáp án kiểm chứng:* 2016 đến 2024

**Nguyễn Hòa Bình** (Phó Bí thư · Đảng ủy Chính phủ):
- **Đang đương nhiệm:** Phó Bí thư · Đảng ủy Chính phủ (2025-12-01–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Phó Bí thư Thường trực · Đảng ủy Chính phủ (–2026-06-19); Phó Thủ tướng Thường trực · Chính phủ (2024-08-26–2026-04-08); Chánh án · Tòa án nhân dân tối cao (2016-04-08–2024-08-26); Bí thư Trung ương Đảng · Ban Bí thư (2016-01-27–2024-08-26); Viện trưởng · Viện kiểm sát nhân dân tối cao (2011-07-26–2016-04-08); Bí thư · Tỉnh ủy Quảng Ngãi (2010-06-05–2011-08-11); Ủy viên Bộ Chính trị · Bộ Chính trị (2021-01-31–2026-01-23).

### 11. Bùi Thanh Sơn giữ chức Bộ trưởng Bộ Ngoại giao trong giai đoạn nào?

*Đáp án kiểm chứng:* 2021-04-08 đến 2025-10-24

**Bùi Thanh Sơn** (Nguyên Phó Thủ tướng · Chính phủ):
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Phó Thủ tướng · Chính phủ (2024-08-26–2026-04-08); Bộ trưởng · Bộ Ngoại giao (2021-04-08–2025-10-24); Thứ trưởng · Bộ Ngoại giao (2009-11-02–2021-04-08); Đại biểu Quốc hội · Quốc hội (2016-05-22–2026-03-21); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2016-01-26–2026-01-22).

### 12. Trước khi làm Chủ tịch UBND TP.HCM, Nguyễn Văn Được giữ chức vụ gì?

*Đáp án kiểm chứng:* Bí thư Tỉnh ủy Long An (2020–2025), Chủ tịch HĐND tỉnh Long An

**Nguyễn Văn Được** (Chủ tịch · Ủy ban nhân dân thành phố Hồ Chí Minh; Phó Bí thư · Thành ủy Thành phố Hồ Chí Minh):
- **Đang đương nhiệm:** Chủ tịch · Ủy ban nhân dân thành phố Hồ Chí Minh (2025-03-05–nay); Phó Bí thư · Thành ủy Thành phố Hồ Chí Minh (2025-02-19–nay); Ủy viên Trung ương Đảng · Ban Chấp hành Trung ương Đảng (2021-01-30–nay).
- **Đã thôi giữ / Lịch sử nhiệm kỳ:** Chủ tịch · Hội đồng nhân dân tỉnh Long An (2020-11-11–2025-02-20); Bí thư · Tỉnh ủy Long An (2020-10-15–2025-02-19); Phó Bí thư Thường trực · Tỉnh ủy Long An (2019-04–2020-10); Phó Chủ tịch · Ủy ban nhân dân tỉnh Long An (2015-12-10–2019-04); Bí thư · Huyện ủy Tân Thạnh (2013-04–2016-01).

### 13. Ai là Tổng Thanh tra Chính phủ sau Đoàn Hồng Phong?

*Đáp án kiểm chứng:* Nguyễn Quốc Đoàn (từ 2026-04-08)

### Tổng Thanh Tra Chính Phủ

Người giữ chức **Tổng Thanh Tra Chính Phủ** là **Nguyễn Quốc Đoàn** (ghi nhận gần nhất **2026-09-19**).
- **Nguyễn Quốc Đoàn** — giữ chức *tổng thanh tra chính phủ* (đương nhiệm từ `2026-04-08`, ghi nhận gần nhất trên báo: `2026-09-19`).

### 14. Ai đang là Chủ tịch UBND TP.HCM?

*Đáp án kiểm chứng:* Nguyễn Văn Được (từ 2025-03-05)

### Chủ Tịch Ủy Ban Nhân Dân Thành Phố Hồ Chí Minh

Người giữ chức **Chủ Tịch Ủy Ban Nhân Dân Thành Phố Hồ Chí Minh** là **Nguyễn Văn Được** (theo hồ sơ đương nhiệm).
- **Nguyễn Văn Được** — giữ chức *chủ tịch ủy ban nhân dân thành phố hồ chí minh* (đương nhiệm từ `2025-03-05`).

### 15. Phạm Minh Chính và Trần Hồng Hà có quan hệ công tác gì với nhau?

*Đáp án kiểm chứng:* Trần Hồng Hà là Phó Thủ tướng (2023–2026) dưới quyền Thủ tướng Phạm Minh Chính (cấp phó / lãnh đạo trực tiếp)

**Phạm Minh Chính** và **Trần Hồng Hà** có liên kết trực tiếp:
- **Phạm Minh Chính** chỉ đạo **Trần Hồng Hà** (2026-03-03).
- **Phạm Minh Chính** lãnh đạo trực tiếp (Thủ tướng -> Phó Thủ tướng; Thủ tướng -> Bộ trưởng) **Trần Hồng Hà** (2021-04-05).
