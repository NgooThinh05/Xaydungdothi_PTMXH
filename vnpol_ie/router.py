# -*- coding: utf-8 -*-
"""Bộ định tuyến chọn lọc (Selective Router) quyết định câu nào cần tăng cường bằng VnCoreNLP."""
from __future__ import annotations

import re

ORG_CUE_RE = re.compile(
    r"\b(?:Ủy ban|Uỷ ban|UBND|HĐND|Hội|Hiệp hội|Trung tâm|Tiểu ban|Ban|Sở|Bộ|Cục|Vụ|Viện|"
    r"Trường|Đại học|Học viện|Công ty|Tập đoàn|Tổng công ty|Đội|Phòng|Nhà xuất bản|Liên minh|"
    r"LĐBĐ|Tòa án|VKSND|Ngân hàng|Đài|Báo)\b"
)
EVENT_CUE_RE = re.compile(
    r"\b(?:bổ nhiệm|điều động|luân chuyển|miễn nhiệm|kỷ luật|cảnh cáo|khiển trách|khai trừ|"
    r"chỉ đạo|yêu cầu|đề nghị|chủ trì|thanh tra|kiểm tra|giám sát|phối hợp|báo cáo|kiến nghị|hội kiến|tiếp)\b",
    re.I,
)
UNCOVERED_CAP_RE = re.compile(r"\b[A-ZĐÀ-Ỹ][a-zđà-ỹ]+(?:\s+[A-ZĐÀ-Ỹ][a-zđà-ỹ]+){2,3}\b")


def needs_vncorenlp(sentence: str, mentions) -> bool:
    """Trả về True khi câu còn dấu hiệu chứa thực thể PER/ORG chưa được tầng Gazetteer/Regex phủ kín."""
    if not sentence:
        return False
    masked = list(sentence)
    for m in mentions:
        if getattr(m, "start", -1) >= 0 and getattr(m, "end", -1) <= len(masked):
            masked[m.start:m.end] = "#" * (m.end - m.start)
    remainder = "".join(masked)
    if ORG_CUE_RE.search(remainder):
        return True
    if UNCOVERED_CAP_RE.search(remainder):
        return True
    unabsorbed = [m for m in mentions if not getattr(m, "absorbed", False)]
    if EVENT_CUE_RE.search(sentence) and len(unabsorbed) < 2:
        return True
    return False
