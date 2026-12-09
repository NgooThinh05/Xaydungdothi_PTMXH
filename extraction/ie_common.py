"""Schema, prompt và hàm tiện ích dùng chung cho tầng 2 (SLM trích xuất sự kiện có neo thực thể).

Dùng được cả local (Ollama) lẫn Kaggle (vLLM / transformers): không phụ thuộc thư viện ngoài.
"""
from __future__ import annotations

import json
import re

EVENT_TYPES = {
    "GIU_CHUC_VU": "người giữ chức vụ tại cơ quan (từ cụm chức danh đi kèm tên, kể cả chức cũ)",
    "PHAT_BIEU": "phát biểu/nhấn mạnh/khẳng định/cho biết/đánh giá/chúc mừng: đối tượng = chủ đề hoặc đối tượng được nhắc tới",
    "CHI_DAO": "chỉ đạo/yêu cầu/đề nghị/giao/chỉ thị cho ai làm gì",
    "CHU_TRI": "chủ trì/điều hành hội nghị, phiên họp, hoặc cơ quan chủ trì nhiệm vụ",
    "THAM_DU": "tham dự sự kiện, hội nghị, tiếp xúc cử tri",
    "LAM_VIEC_VOI": "làm việc với / thăm và làm việc với cơ quan",
    "TIEP_GAP": "tiếp, hội kiến, hội đàm, điện đàm, gặp mặt",
    "KY_BAN_HANH": "ký/ban hành quyết định, chỉ thị, công điện, văn bản (đối tượng = văn bản)",
    "BO_NHIEM": "bổ nhiệm, phân công, chỉ định giữ chức",
    "DIEU_DONG": "điều động, luân chuyển, biệt phái",
    "MIEN_NHIEM": "miễn nhiệm, cho thôi giữ chức, nghỉ hưu",
    "BAU": "bầu giữ chức (HĐND/Quốc hội/Đại hội bầu ai)",
    "KY_LUAT": "kỷ luật, cảnh cáo, khiển trách, cách chức, khai trừ",
    "THANH_TRA": "thanh tra, kiểm toán",
    "KIEM_TRA": "kiểm tra, giám sát",
    "PHOI_HOP": "phối hợp, ký thỏa thuận/quy chế hợp tác giữa các cơ quan",
    "BAO_CAO_DE_XUAT": "báo cáo, kiến nghị, trình, đề xuất lên cấp trên",
    "TRAO_TANG": "trao tặng huân chương, bằng khen, quyết định",
    "TO_TUNG": "khởi tố, bắt, truy tố, xét xử, tuyên án",
}

SYSTEM = (
    "Bạn là hệ trích xuất thông tin cho đồ thị tri thức chính trị – hành chính Việt Nam từ báo chí.\n"
    "Chỉ trích những gì CÂU ĐÍCH nêu (ngữ cảnh chỉ dùng để xác định ai là 'ông/bà/đồng chí/Thủ tướng...').\n"
    "1) entities: tên riêng trong câu đích. type PER (người Việt Nam), PER_FOREIGN (người nước ngoài), "
    "ORG (cơ quan, tổ chức có tên riêng, kể cả cơ quan nằm trong cụm chức danh như 'Bộ Công an' trong "
    "'Thứ trưởng Bộ Công an'). Không gán địa danh, quốc gia, di tích, cụm chung số nhiều ('các sở, ngành', "
    "'UBND các xã, phường', 'hai bên'). Nếu hai cơ quan nối bằng dấu '-' (vd 'Tổng cục An ninh - Bộ Công an'), "
    "tách thành 2 ORG riêng. Tên người phải đầy đủ đúng như trong câu.\n"
    "2) events: mỗi hành động/quan hệ THỰC SỰ ĐƯỢC THỰC HIỆN trong câu đích có chủ thể xác định. Loại hợp lệ:\n"
    + "\n".join(f"   - {k}: {v}" for k, v in EVENT_TYPES.items())
    + "\n   agent = tên người/cơ quan thực hiện. Nếu chủ thể là chức danh hoặc đại từ trong câu đích, thay bằng TÊN NGƯỜI "
    "tìm được trong ngữ cảnh; nếu không tìm được thì ghi chức danh với tiền tố '~' (ví dụ '~Phó Thủ tướng'). "
    "KHÔNG tự thêm chủ thể từ ngữ cảnh nếu câu đích không nhắc tới chủ thể đó.\n"
    "   target = người/cơ quan/văn bản/sự kiện chịu tác động (ngắn gọn). Nếu danh sách nhiều người cùng nhận quyết định "
    "(bổ nhiệm/điều động/kỷ luật), TÁCH thành nhiều event riêng cho từng người. Với TRAO_TANG: target = người/tổ chức nhận, "
    "role = tên huân chương/bằng khen.\n"
    "   role = chức vụ, nội dung ngắn, hoặc ghi chú.\n"
    "   factuality = 'asserted' (hành động đã/đang diễn ra), 'assigned' (nhiệm vụ được giao chưa diễn ra, vd 'giao Bộ A phối hợp với Bộ B'), "
    "'proposed' (mới ở mức đề nghị/kiến nghị xem xét), 'quoted' (nhắc lại văn bản/chỉ đạo đã có trước đó).\n"
    "   Với GIU_CHUC_VU: agent = người, target = cơ quan (để trống nếu chức danh tự hàm ý như 'Thủ tướng'), role = chức danh.\n"
    "QUY TẮC ÂM TÍNH (BẮT BUỘC): Câu quy phạm pháp luật, câu mô tả năng lực/trách nhiệm chung ('chịu trách nhiệm toàn diện', "
    "'luôn sẵn sàng hỗ trợ'), hoặc câu chỉ nhắc văn bản cũ ('theo tinh thần Chỉ thị số 18/CT-TTg') -> events = [].\n"
    "hints là thực thể do bộ luật phát hiện: có thể thiếu hoặc sai, hãy sửa theo câu gốc. Chỉ trả về JSON."
)

FEWSHOT = [
    ({"context": ["Sáng 5/3, Bộ Tài chính tổ chức hội nghị triển khai nhiệm vụ năm 2026."],
      "sentence": "Bộ trưởng Bộ Tài chính Nguyễn Văn An chủ trì hội nghị và yêu cầu Kho bạc Nhà nước phối hợp với Bộ Xây dựng đẩy nhanh giải ngân vốn đầu tư công.",
      "hints": ["PER: Nguyễn Văn An", "ORG: Bộ Tài chính"]},
     {"entities": [{"type": "PER", "text": "Nguyễn Văn An"}, {"type": "ORG", "text": "Bộ Tài chính"},
                   {"type": "ORG", "text": "Kho bạc Nhà nước"}, {"type": "ORG", "text": "Bộ Xây dựng"}],
      "events": [{"type": "GIU_CHUC_VU", "agent": "Nguyễn Văn An", "target": "Bộ Tài chính", "role": "Bộ trưởng", "factuality": "asserted"},
                 {"type": "CHU_TRI", "agent": "Nguyễn Văn An", "target": "hội nghị triển khai nhiệm vụ năm 2026", "role": "", "factuality": "asserted"},
                 {"type": "CHI_DAO", "agent": "Nguyễn Văn An", "target": "Kho bạc Nhà nước", "role": "đẩy nhanh giải ngân vốn đầu tư công", "factuality": "asserted"},
                 {"type": "PHOI_HOP", "agent": "Kho bạc Nhà nước", "target": "Bộ Xây dựng", "role": "đẩy nhanh giải ngân vốn đầu tư công", "factuality": "assigned"}]}),
    ({"context": ["Chiều 12/4, Phó Thủ tướng Trần Văn Bình làm việc với UBND tỉnh Hòa Lạc về tiến độ dự án cao tốc."],
      "sentence": "Ông đề nghị tỉnh sớm hoàn thành giải phóng mặt bằng; Phó Thủ tướng cũng ký Quyết định số 12/QĐ-TTg giao Bộ Xây dựng chủ trì thẩm định.",
      "hints": []},
     {"entities": [{"type": "ORG", "text": "Bộ Xây dựng"}],
      "events": [{"type": "CHI_DAO", "agent": "Trần Văn Bình", "target": "UBND tỉnh Hòa Lạc", "role": "hoàn thành giải phóng mặt bằng", "factuality": "asserted"},
                 {"type": "KY_BAN_HANH", "agent": "Trần Văn Bình", "target": "Quyết định số 12/QĐ-TTg", "role": "", "factuality": "asserted"},
                 {"type": "CHI_DAO", "agent": "Trần Văn Bình", "target": "Bộ Xây dựng", "role": "chủ trì thẩm định", "factuality": "asserted"}]}),
    ({"context": [], "sentence": "UBKT Trung ương quyết định thi hành kỷ luật Cảnh cáo các đồng chí Lê Văn A, Trần Văn B.",
      "hints": ["ORG: UBKT Trung ương", "PER: Lê Văn A", "PER: Trần Văn B"]},
     {"entities": [{"type": "ORG", "text": "UBKT Trung ương"}, {"type": "PER", "text": "Lê Văn A"}, {"type": "PER", "text": "Trần Văn B"}],
      "events": [{"type": "KY_LUAT", "agent": "UBKT Trung ương", "target": "Lê Văn A", "role": "Cảnh cáo", "factuality": "asserted"},
                 {"type": "KY_LUAT", "agent": "UBKT Trung ương", "target": "Trần Văn B", "role": "Cảnh cáo", "factuality": "asserted"}]}),
    ({"context": [], "sentence": "Phương án bố trí phải gắn với yêu cầu cơ cấu lại đội ngũ công chức theo tinh thần Chỉ thị số 18/CT-TTg ngày 15/5/2025 của Thủ tướng Chính phủ.",
      "hints": []},
     {"entities": [], "events": []}),
    ({"context": [], "sentence": "Người sử dụng lao động có trách nhiệm đóng bảo hiểm xã hội theo quy định tại Điều 38 Luật Bảo hiểm xã hội.",
      "hints": []},
     {"entities": [], "events": []}),
]

SCHEMA = {
    "type": "object",
    "properties": {
        "entities": {"type": "array", "items": {"type": "object", "properties": {
            "type": {"type": "string", "enum": ["PER", "PER_FOREIGN", "ORG"]}, "text": {"type": "string"}},
            "required": ["type", "text"]}},
        "events": {"type": "array", "items": {"type": "object", "properties": {
            "type": {"type": "string", "enum": list(EVENT_TYPES)}, "agent": {"type": "string"},
            "target": {"type": "string"}, "role": {"type": "string"},
            "factuality": {"type": "string", "enum": ["asserted", "assigned", "proposed", "quoted"]}},
            "required": ["type", "agent", "target", "role", "factuality"]}},
    },
    "required": ["entities", "events"],
}


def user_msg(context, sentence, hints) -> str:
    return json.dumps({"context": context, "sentence": sentence, "hints": hints}, ensure_ascii=False)


def build_messages(context, sentence, hints) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM}]
    for inp, out in FEWSHOT:
        msgs.append({"role": "user", "content": user_msg(inp["context"], inp["sentence"], inp["hints"])})
        msgs.append({"role": "assistant", "content": json.dumps(out, ensure_ascii=False)})
    msgs.append({"role": "user", "content": user_msg(context, sentence, hints)})
    return msgs


def parse_output(text: str) -> dict:
    """Đọc JSON mô hình trả về; chịu được rác quanh JSON. Lọc loại sự kiện ngoài schema."""
    obj = None
    try:
        obj = json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text or "", re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
            except Exception:
                obj = None
    if not isinstance(obj, dict):
        return {"entities": [], "events": [], "parse_error": True}
    ents = [{"type": e.get("type", ""), "text": str(e.get("text", "")).strip()}
            for e in obj.get("entities", []) or [] if isinstance(e, dict) and e.get("text")]
    ents = [e for e in ents if e["type"] in ("PER", "PER_FOREIGN", "ORG")]
    evs = []
    for v in obj.get("events", []) or []:
        if isinstance(v, dict) and v.get("type") in EVENT_TYPES and v.get("agent"):
            ev = {k: str(v.get(k, "") or "").strip() for k in ("type", "agent", "target", "role")}
            fac = str(v.get("factuality", "asserted") or "asserted").strip().lower()
            ev["factuality"] = fac if fac in ("asserted", "assigned", "proposed", "quoted") else "asserted"
            evs.append(ev)
    return {"entities": ents, "events": evs}
