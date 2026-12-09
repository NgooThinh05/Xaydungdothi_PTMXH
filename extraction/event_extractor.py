# -*- coding: utf-8 -*-
"""
Module trích xuất sự kiện chi tiết (Event Extraction & Argument Labeling).
Bổ sung các tham số sự kiện cho Đồ thị Tri thức:
- CHI_DAO: action_content (chỉ đạo làm gì), deadline (thời hạn), urgency (mức độ khẩn)
- BO_NHIEM / DIEU_DONG: role (chức vụ), appoint_type (bổ nhiệm như thế nào), tenure (nhiệm kỳ), legal_doc (số quyết định)
- KY_LUAT: penalty_form (hình thức kỷ luật), violation_reason (lý do/hành vi vi phạm)
- THANH_TRA / KIEM_TRA: subject_matter (nội dung thanh tra, kiểm tra)
- CHU_TRI: meeting_name (tên cuộc họp/hội nghị)

Sử dụng:
- Hệ thống quy tắc cú pháp – ngữ nghĩa chuyên biệt cho văn bản hành chính – chính trị Việt Nam
  (phân tách mệnh đề hành động, nhận diện số hiệu văn bản, thời hạn, chức vụ mới, hình thức kỷ luật).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

# Regex bóc tách số hiệu văn bản pháp lý
LEGAL_DOC_RE = re.compile(
    r"(?:[Qq]uyết định|[Nn]ghị quyết|[Cc]hỉ thị|[Cc]ông điện|[Tt]hông báo|[Kk]ết luận|[Vv]ăn bản)"
    r"(?:\s+số)?\s+([0-9]+/[A-ZĐa-z0-9_-]+(?:\s*-\s*[A-ZĐa-z0-9]+)?)",
    re.I
)

# Regex bóc tách thời hạn (deadline)
DEADLINE_RE = re.compile(
    r"(?:trước ngày|chậm nhất là|chậm nhất|hoàn thành trước|trước)\s+"
    r"(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{4}|\s+h[ằà]ng năm)?|\d{1,2}\s+tháng\s+\d{1,2}(?:\s+năm\s+\d{4})?|quý\s+(?:IV|III|II|I)(?:[/-]\d{4}|\s+năm\s+\d{4})?|\d{4})"
    r"|trong\s+(?:(?:chiều|sáng|tối|ngày)\s+\d{1,2}[/-]\d{1,2}(?:[/-]\d{4})?|tháng\s+\d{1,2}(?:[/-]\d{4}|\s+năm\s+\d{4})?|quý\s+(?:IV|III|II|I)(?:[/-]\d{4}|\s+năm\s+\d{4})?)",
    re.I
)

# Mức độ khẩn cấp
URGENCY_RE = re.compile(r"\b(khẩn trương|quyết liệt|ngay lập tức|tập trung|chủ động|kịp thời|nghiêm túc)\b", re.I)

# Thời hạn / Nhiệm kỳ bổ nhiệm
TENURE_RE = re.compile(
    r"(?:thời hạn\s+(?:bổ nhiệm\s+(?:là\s+)?)?(\d+\s+năm)|nhiệm kỳ\s+(\d{4}\s*[-–]\s*\d{4}))",
    re.I
)

# Hình thức bổ nhiệm / miễn nhiệm (đặt bãi nhiệm/miễn nhiệm trước phê chuẩn để tránh "phê chuẩn kết quả miễn nhiệm" bị gắn nhầm)
APPOINT_TYPES = [
    (re.compile(r"bãi nhiệm", re.I), "Bãi nhiệm"),
    (re.compile(r"miễn nhiệm", re.I), "Miễn nhiệm"),
    (re.compile(r"cho thôi giữ chức", re.I), "Cho thôi giữ chức vụ"),
    (re.compile(r"bổ nhiệm lại", re.I), "Bổ nhiệm lại"),
    (re.compile(r"điều động,\s*bổ nhiệm|điều động và bổ nhiệm", re.I), "Điều động và bổ nhiệm"),
    (re.compile(r"phê chuẩn", re.I), "Phê chuẩn"),
    (re.compile(r"chỉ định", re.I), "Chỉ định"),
    (re.compile(r"chuẩn y", re.I), "Chuẩn y"),
    (re.compile(r"điều động", re.I), "Điều động"),
    (re.compile(r"luân chuyển", re.I), "Luân chuyển"),
    (re.compile(r"biệt phái", re.I), "Biệt phái"),
    (re.compile(r"bổ nhiệm", re.I), "Bổ nhiệm mới"),
]

# Hình thức kỷ luật
PENALTY_FORMS = [
    (re.compile(r"khai trừ(?: ra)?(?: khỏi Đảng)?", re.I), "Khai trừ khỏi Đảng"),
    (re.compile(r"xóa tư cách chức vụ", re.I), "Xóa tư cách chức vụ"),
    (re.compile(r"cách chức tất cả các chức vụ|cách chức", re.I), "Cách chức"),
    (re.compile(r"cảnh cáo", re.I), "Cảnh cáo"),
    (re.compile(r"khiển trách", re.I), "Khiển trách"),
]

# Lý do vi phạm kỷ luật
VIOLATION_RE = re.compile(
    r"(?:do|vì|có những vi phạm, khuyết điểm|có vi phạm, khuyết điểm(?: trong)?|đã có vi phạm, khuyết điểm(?: trong)?|"
    r"suy thoái về tư tưởng chính trị|thiếu trách nhiệm|buông lỏng lãnh đạo|vi phạm nguyên tắc tập trung dân chủ|"
    r"vi phạm quy định về|vi phạm quy định của Đảng|vi phạm pháp luật|lợi dụng chức vụ|gây hậu quả nghiêm trọng|"
    r"liên quan đến vụ án)\s*([^.;]{8,220})",
    re.I
)

# Tên cuộc họp / hội nghị (CHU_TRI)
MEETING_RE = re.compile(
    r"(?:chủ trì)\s+((?:(?:buổi|cuộc|phiên)\s+)?(?:họp|hội nghị|làm việc|lễ|tọa đàm|hội thảo)[^.;,]{0,120})",
    re.I
)
ATTEND_ACTIVITY_RE = re.compile(
    r"\b(?:tham dự|cùng dự|dự)\s+"
    r"((?:hội nghị|hội thảo|tọa đàm|phiên họp|cuộc họp|kỳ họp|đại hội|buổi lễ|lễ|buổi làm việc)\b"
    r"(?:(?!\s+có\b|\s+gồm\b)[^.;,:!?]){0,115})",
    re.I,
)

# Nội dung thanh tra / kiểm tra
INSPECTION_SUBJECT_RE = re.compile(
    r"(?:thanh tra|kiểm tra|giám sát)(?:\s+trách nhiệm của[^.;,]+)?\s+(?:trong việc|về việc|đối với việc|về)\s+([^.;]+)",
    re.I
)


def extract_legal_doc(sentence: str) -> str:
    """Trích xuất số hiệu văn bản pháp lý (Quyết định, Công điện, Chỉ thị...)."""
    m = LEGAL_DOC_RE.search(sentence)
    return m.group(0).strip() if m else ""


def extract_deadline(sentence: str) -> str:
    """Trích xuất thời hạn hoàn thành (deadline)."""
    m = DEADLINE_RE.search(sentence)
    return m.group(0).strip() if m else ""


def extract_urgency(sentence: str) -> str:
    """Trích xuất mức độ khẩn cấp."""
    m = URGENCY_RE.search(sentence)
    return m.group(1).lower() if m else ""


def extract_appointment_details(sentence: str, trigger: str, event_type: str = "") -> Dict[str, str]:
    """Bóc tách chi tiết hình thức bổ nhiệm, thời hạn và số quyết định."""
    res = {}

    # 1. Hình thức bổ nhiệm (ưu tiên trigger trước, sau đó mới quét cả câu)
    if event_type == "DIEU_DONG" and not re.search(r"bổ nhiệm", sentence, re.I):
        if re.search(r"luân chuyển", trigger or sentence, re.I):
            res["appoint_type"] = "Luân chuyển"
        elif re.search(r"biệt phái", trigger or sentence, re.I):
            res["appoint_type"] = "Biệt phái"
        else:
            res["appoint_type"] = "Điều động"
    else:
        for pat, label in APPOINT_TYPES:
            if pat.search(trigger):
                res["appoint_type"] = label
                break
        if "appoint_type" not in res:
            for pat, label in APPOINT_TYPES:
                if pat.search(sentence):
                    res["appoint_type"] = label
                    break
        # Nâng cấp "Bổ nhiệm mới" -> "Điều động và bổ nhiệm" khi câu có cả điều động + bổ nhiệm
        if res.get("appoint_type") == "Bổ nhiệm mới" and re.search(r"điều động", sentence, re.I):
            res["appoint_type"] = "Điều động và bổ nhiệm"
            
    # 2. Thời hạn / Nhiệm kỳ
    tenure_m = TENURE_RE.search(sentence)
    if tenure_m:
        res["tenure"] = tenure_m.group(0).strip()
        
    # 3. Số quyết định
    doc = extract_legal_doc(sentence)
    if doc:
        res["legal_doc"] = doc
        
    return res


def extract_disciplinary_details(sentence: str, target_text: str = "") -> Dict[str, str]:
    """Bóc tách hình thức kỷ luật và lý do vi phạm (ưu tiên hình thức gắn gần target_text nhất)."""
    res = {}
    matches: list[tuple[int, int, str]] = []
    for idx, (pat, form) in enumerate(PENALTY_FORMS):
        for m in pat.finditer(sentence):
            matches.append((m.start(), idx, form))
    if matches:
        t_pos = sentence.lower().find(target_text.lower()) if target_text else -1
        if t_pos >= 0 and len(matches) > 1:
            # Ưu tiên hình thức kỷ luật đứng ngay trước hoặc gần target_text nhất
            matches.sort(key=lambda x: (0 if x[0] <= t_pos else 1, abs(t_pos - x[0]), x[1]))
            res["penalty_form"] = matches[0][2]
        else:
            matches.sort(key=lambda x: (x[1], x[0]))
            res["penalty_form"] = matches[0][2]

    v_m = VIOLATION_RE.search(sentence)
    if v_m:
        res["violation_reason"] = v_m.group(1).strip(" ,")

    return res


def extract_directive_action(sentence: str, target_end_pos: int = -1, trigger_pos: int = -1, target_text: str = "") -> Dict[str, str]:
    """
    Bóc tách nội dung hành động của lệnh chỉ đạo ("chỉ đạo làm gì").
    Sử dụng kết hợp chunking của underthesea và phân tách cú pháp mệnh đề.
    """
    res = {}
    
    # Bóc deadline và urgency trước
    deadline = extract_deadline(sentence)
    if deadline:
        res["deadline"] = deadline
        
    urgency = extract_urgency(sentence)
    if urgency:
        res["urgency"] = urgency

    # Xác định vùng text chứa hành động sau target hoặc trigger
    start_pos = 0
    if target_end_pos > 0 and target_end_pos < len(sentence):
        start_pos = target_end_pos
    elif trigger_pos > 0 and trigger_pos < len(sentence):
        start_pos = trigger_pos
        
    tail = sentence[start_pos:].strip(" ,;:")
    if not tail:
        return res
        
    # Loại bỏ cụm đối tượng đồng phối hợp dính ở đầu ("và cơ quan chủ trì soạn thảo tiếp tục...")
    tail_clean = re.sub(
        r"^(?:và|cùng)\s+(?:các\s+)?(?:cơ quan|bộ|ngành|địa phương|đơn vị)[^,.;]{0,45}?\s+"
        r"(?=(?:tiếp tục|tập trung|khẩn trương|rà soát|xây dựng|tổ chức|thực hiện|triển khai|"
        r"hoàn thiện|phối hợp|bảo đảm|nghiên cứu|chỉ đạo|cần|phải)\b)",
        "",
        tail,
        flags=re.I,
    )
    # Loại bỏ các từ đệm mở đầu như: "phải", "cần", "có trách nhiệm" (giữ "tiếp tục", "tập trung")
    tail_clean = re.sub(r"^(?:phải|cần|có trách nhiệm)\s+", "", tail_clean, flags=re.I)

    # Ngắt câu tại dấu chấm hoặc liên từ chuyển ý mạnh; tránh cắt cụt mệnh đề mục đích ngắn
    chunks = re.split(r"[.]|\bđồng thời\b", tail_clean)
    candidate_action = chunks[0].strip(" ,;:")
    if len(candidate_action) > 220:
        sub_chunks = re.split(r"[;]|\bnhằm\b", candidate_action)
        if len(sub_chunks[0].strip()) >= 40:
            candidate_action = sub_chunks[0].strip(" ,;:")

    # Lọc bỏ phần deadline nếu nó dính ở đuôi
    if deadline and deadline in candidate_action:
        before_dl = candidate_action.split(deadline)[0].strip(" ,-")
        if len(before_dl) >= 10:
            candidate_action = before_dl

    # Loại bỏ trigger và tên đối tượng ở đầu nếu còn dính
    candidate_action = re.sub(
        r"^(?:chỉ đạo|yêu cầu|đề nghị|giao cho|giao)\s+(?:các |đồng chí |ông |bà )?[^,;]{0,50}?(?:phải|cần)?\s*",
        "",
        candidate_action,
        flags=re.I,
    )
    if target_text and candidate_action.lower().startswith(target_text.lower()):
        candidate_action = candidate_action[len(target_text):].strip(" ,:")
    candidate_action = candidate_action.strip(" ,;:")

    if len(candidate_action) > 320:
        candidate_action = candidate_action[:320].rsplit(" ", 1)[0].strip(" ,;:")

    if len(candidate_action) >= 5:
        res["action_content"] = candidate_action

    return res


def extract_event_arguments(
    sentence: str,
    event_type: str,
    trigger: str,
    agent_text: str = "",
    target_text: str = "",
    target_end_pos: int = -1
) -> Dict[str, Any]:
    """
    Hàm tổng hợp trích xuất toàn bộ các tham số chi tiết của sự kiện.
    """
    args: Dict[str, Any] = {
        "event_type": event_type,
        "trigger": trigger,
        "action_content": "",
        "role": "",
        "appoint_type": "",
        "tenure": "",
        "legal_doc": "",
        "deadline": "",
        "urgency": "",
        "penalty_form": "",
        "violation_reason": "",
        "subject_matter": ""
    }
    
    # 1. Văn bản pháp lý & thời hạn chung
    doc = extract_legal_doc(sentence)
    if doc:
        args["legal_doc"] = doc
    dl = extract_deadline(sentence)
    if dl:
        args["deadline"] = dl

    # 2. Xử lý chuyên biệt theo từng loại sự kiện
    if event_type in ("CHI_DAO", "BAO_CAO_DE_XUAT"):
        if target_end_pos <= 0 and target_text:
            # Tự xác định vị trí kết thúc target sau trigger để cắt đúng action_content
            t_idx = sentence.lower().find(trigger.lower()) if trigger else -1
            search_from = max(0, t_idx)
            pos = sentence.lower().find(target_text.lower(), search_from)
            if pos >= 0:
                target_end_pos = pos + len(target_text)
        trig_pos = sentence.lower().find(trigger.lower()) if trigger else -1
        act = extract_directive_action(sentence, target_end_pos=target_end_pos, trigger_pos=trig_pos, target_text=target_text)
        args.update(act)

    elif event_type in ("BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM"):
        app = extract_appointment_details(sentence, trigger, event_type=event_type)
        args.update(app)
        # Bóc chức vụ mới (loại trừ "thôi giữ chức ..." khi bổ nhiệm/điều động sang chức vụ mới)
        if event_type in ("BO_NHIEM", "DIEU_DONG"):
            role_m = re.search(
                r"(?:(?<!thôi )giữ chức(?: vụ)?|(?<!thôi )giữ chức danh|bầu giữ chức|kết quả\s+bầu\s+chức vụ)\s+([^,.;]{3,90})",
                sentence,
                re.I,
            )
        else:
            role_m = re.search(
                r"(?:giữ chức(?: vụ)?|giữ chức danh|bầu giữ chức|kết quả\s+(?:bầu|miễn nhiệm|bãi nhiệm)\s+chức vụ|chức vụ)\s+([^,.;]{3,90})",
                sentence,
                re.I,
            )
        if not role_m:
            role_m = re.search(r"\blàm\s+([^,.;]{3,80})", sentence)
        if role_m:
            r_str = role_m.group(1).strip()
            r_str = re.split(r"\b(?:thời hạn|nhiệm kỳ|kể từ ngày|đối với|đối ông|đối bà)\b", r_str, flags=re.I)[0].strip(" ,")
            args["role"] = r_str

    elif event_type == "KY_LUAT":
        disc = extract_disciplinary_details(sentence, target_text=target_text)
        args.update(disc)

    elif event_type in ("THANH_TRA", "KIEM_TRA"):
        sub_m = INSPECTION_SUBJECT_RE.search(sentence)
        if sub_m:
            args["subject_matter"] = sub_m.group(1).strip(" ,")
        elif "trách nhiệm" in sentence:
            args["subject_matter"] = "thanh tra trách nhiệm thực hiện nhiệm vụ"

    elif event_type == "CHU_TRI":
        meet_m = MEETING_RE.search(sentence)
        if meet_m:
            args["action_content"] = meet_m.group(1).strip(" ,")

    elif event_type == "THAM_DU_CUNG":
        activity = ATTEND_ACTIVITY_RE.search(sentence)
        if activity:
            args["action_content"] = activity.group(1).strip()

    elif event_type == "LAM_VIEC_VOI":
        meet_m = MEETING_RE.search(sentence)
        if meet_m:
            args["action_content"] = meet_m.group(1).strip(" ,")
        else:
            work_m = re.search(r"(?:làm việc (?:với|tại)[^.;]{3,80}?\s+)((?:cho ý kiến về|về việc|về)\s+[^.;]{8,180})", sentence, re.I)
            if work_m:
                args["action_content"] = work_m.group(1).strip(" ,")

    elif event_type == "PHOI_HOP":
        # Tìm nội dung phối hợp (mở rộng động từ hành động sau cụm cơ quan phối hợp; chấp nhận dấu phẩy ngay sau động từ như "rà soát, đánh giá...")
        ph_m = re.search(
            r"(?:rà soát|hướng dẫn|tăng cường|mang|xác định|đẩy mạnh|nghiên cứu|tham mưu|hoàn thiện|tổng hợp|"
            r"tổ chức|triển khai|thực hiện|xây dựng)(?:\s+|,\s+)[^.;]{5,200}",
            sentence[max(0, sentence.lower().find("phối hợp")):],
            re.I,
        )
        if ph_m:
            act_ph = ph_m.group(0).strip(" ,")
            if dl and dl in act_ph:
                act_ph = act_ph.split(dl)[0].strip(" ,-")
            args["action_content"] = act_ph

    return args
