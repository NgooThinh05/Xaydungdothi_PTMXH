# Độ chính xác cạnh trích xuất từ tin tức

Mẫu: `data\eval\self_review_claude.csv`

| Quan hệ | Đúng / Đã gán | Precision | KTC 95% (Wilson) |
|---|---|---:|---:|
| `BO_NHIEM` | 9 / 10 | 90.0% | 59.6% – 98.2% |
| `CHI_DAO` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `CHU_TRI` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `DIEU_DONG` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `GIU_CHUC_VU` | 9 / 10 | 90.0% | 59.6% – 98.2% |
| `KIEM_TRA` | 8 / 10 | 80.0% | 49.0% – 94.3% |
| `KY_LUAT` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `LAM_VIEC_VOI` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `MIEN_NHIEM` | 9 / 10 | 90.0% | 59.6% – 98.2% |
| `PHOI_HOP` | 10 / 10 | 100.0% | 72.2% – 100.0% |
| `THANH_TRA` | 4 / 4 | 100.0% | 51.0% – 100.0% |
| **Tổng** | **99 / 104** | **95.2%** | **89.2% – 97.9%** |

## Độ đồng thuận giữa 2 người chấm (Cohen's Kappa, PABAK & Gwet's AC1)

- Số mẫu chấm chéo: **103**
- Tỷ lệ đồng thuận quan sát ($P_o$): **84.47%**
- Tỷ lệ đồng thuận ngẫu nhiên ($P_e$): **82.00%**
- Hệ số **Cohen's Kappa ($\kappa$)**: **0.1372** — *Thấp (Fair/Poor, <= 0.40)*
- Chỉ số **PABAK** (Prevalence-Adjusted Bias-Adjusted Kappa): **0.6893**
- Chỉ số **Gwet's AC1** (kháng lệch phân phối nhãn): **0.8116**

> *Lưu ý thống kê:* Khi tỷ lệ nhãn dương rất cao (Precision > 80%), $P_e$ tiến sát $P_o$ gây ra **Nghịch lý Kappa (Prevalence Paradox)** khiến $\kappa$ bị kéo thấp dù đồng thuận quan sát đạt >80%. Cần báo cáo đồng thời **PABAK** và **Gwet's AC1** cùng ma trận nhầm lẫn bên dưới.

| | Rater 2 = 1 (Đúng) | Rater 2 = 0 (Sai) |
|---|---:|---:|
| **Rater 1 = 1 (Đúng)** | 85 | 13 |
| **Rater 1 = 0 (Sai)** | 3 | 2 |

