"""Schema chuẩn hóa hướng của các loại quan hệ trên đồ thị Person -> Person.

Tiêu chí phân loại ("kiểm thử hoán đổi vai" / role-swap test):
- Quan hệ ĐỐI XỨNG (vô hướng, directed=False): "A rel B" <=> "B rel A" về mặt ngữ nghĩa,
  không có vai tác nhân (agent) hay đối tượng chịu tác động (patient). Khi lưu trữ và dựng cạnh,
  cặp đỉnh được chuẩn hóa theo thứ tự từ điển (min(a, b), max(a, b)) để gộp thành 1 cạnh duy nhất.
- Quan hệ BẤT ĐỐI XỨNG (có hướng, directed=True): A là chủ thể / cấp trên / người khởi phát /
  bên thực hiện hành động; B là đối tượng tiếp nhận / cấp dưới / bên chịu tác động.
"""
from __future__ import annotations

REL_SCHEMA: dict[str, dict] = {
    # ---- Quan hệ ĐỐI XỨNG (vô hướng) ----
    "PHOI_HOP": {
        "directed": False,
        "group": "CO_QUAN",
        "src_role": "bên tham gia",
        "dst_role": "bên tham gia",
        "rationale": "Quan hệ ngang vai / liên ngành (A phối hợp với B <=> B phối hợp với A).",
    },
    "THAM_DU_CUNG": {
        "directed": False,
        "group": "SU_KIEN",
        "src_role": "người đồng tham dự",
        "dst_role": "người đồng tham dự",
        "rationale": "Đồng tham dự cùng hội nghị/sự kiện/đoàn công tác, không phân vai trên-dưới.",
    },
    "CUNG_CHUC_VU": {
        "directed": False,
        "group": "CHUC_VU",
        "src_role": "đồng nhiệm",
        "dst_role": "đồng nhiệm",
        "rationale": "Cùng giữ một chức vụ nhiều ghế tại cùng cơ quan trong thời gian giao nhau.",
    },
    "CUNG_CO_QUAN": {
        "directed": False,
        "group": "CO_QUAN",
        "src_role": "đồng cơ quan",
        "dst_role": "đồng cơ quan",
        "rationale": "Cùng công tác tại một cơ quan cụ thể trong thời gian giao nhau.",
    },
    "CUNG_DIA_PHUONG": {
        "directed": False,
        "group": "DIA_PHUONG",
        "src_role": "người cùng địa bàn",
        "dst_role": "người cùng địa bàn",
        "rationale": "Cùng gắn với một tỉnh/thành phố (quan hệ đối xứng).",
    },
    "DONG_HUONG": {
        "directed": False,
        "group": "DIA_PHUONG",
        "src_role": "đồng hương",
        "dst_role": "đồng hương",
        "rationale": "Cùng quê quán/nơi sinh (quan hệ đối xứng).",
    },
    "LAM_VIEC_VOI": {
        "directed": False,
        "group": "SU_KIEN",
        "src_role": "bên tham gia làm việc",
        "dst_role": "bên tham gia làm việc",
        "rationale": "Quan hệ làm việc/trao đổi song phương cùng cấp hoặc giữa các bên (A làm việc với B <=> B làm việc với A).",
    },
    "TIEP_GAP_MAT": {
        "directed": False,
        "group": "SU_KIEN",
        "src_role": "bên gặp mặt",
        "dst_role": "bên gặp mặt",
        "rationale": "Quan hệ gặp gỡ/tiếp xúc/đối thoại song phương (A gặp mặt B <=> B gặp mặt A).",
    },

    # ---- Quan hệ BẤT ĐỐI XỨNG (có hướng) ----
    "CHI_DAO": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người chỉ đạo",
        "dst_role": "người/đại diện nhận chỉ đạo",
        "rationale": "Hành động điều hành từ cấp trên xuống cấp dưới hoặc đơn vị thực hiện.",
    },
    "CHU_TRI": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người chủ trì",
        "dst_role": "lãnh đạo đơn vị được chủ trì",
        "rationale": "Người chủ trì cuộc họp/hội nghị hướng tới đơn vị/đối tượng tham gia.",
    },
    "BO_NHIEM": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người/cấp có thẩm quyền bổ nhiệm",
        "dst_role": "người được bổ nhiệm",
        "rationale": "Tác nhân trao quyết định -> người nhận chức vụ.",
    },
    "DIEU_DONG": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người/cấp điều động",
        "dst_role": "người được điều động",
        "rationale": "Tác nhân ra quyết định điều động/luân chuyển -> người chịu tác động.",
    },
    "MIEN_NHIEM": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người/cấp miễn nhiệm",
        "dst_role": "người bị miễn nhiệm",
        "rationale": "Tác nhân ra quyết định miễn nhiệm/cho thôi chức -> người liên quan.",
    },
    "KY_LUAT": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "người/cơ quan ra quyết định kỷ luật",
        "dst_role": "người bị kỷ luật",
        "rationale": "Cấp có thẩm quyền thi hành kỷ luật -> cá nhân bị kỷ luật.",
    },
    "KIEM_TRA": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "bên kiểm tra/giám sát",
        "dst_role": "bên được kiểm tra/giám sát",
        "rationale": "Chủ thể kiểm tra/thanh tra -> đối tượng chịu kiểm tra.",
    },
    "THANH_TRA": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "bên thanh tra/kiểm toán",
        "dst_role": "bên bị thanh tra/kiểm toán",
        "rationale": "Chủ thể thanh tra/kiểm toán -> đơn vị bị thanh tra (gộp vào KIEM_TRA khi dựng đồ thị).",
    },
    "BAO_CAO_DE_XUAT": {
        "directed": True,
        "group": "SU_KIEN",
        "src_role": "bên báo cáo/đề xuất",
        "dst_role": "bên tiếp nhận báo cáo/đề xuất",
        "rationale": "Luồng thông tin/trình kiến nghị từ bên báo cáo lên cấp có thẩm quyền.",
    },
    "LANH_DAO_TRUC_TIEP": {
        "directed": True,
        "group": "CHUC_VU",
        "src_role": "cấp trên trực tiếp",
        "dst_role": "cấp dưới trực tiếp",
        "rationale": "Quan hệ thứ bậc hành chính từ lãnh đạo cấp trên xuống cấp dưới.",
    },
    "KE_NHIEM": {
        "directed": True,
        "group": "CHUC_VU",
        "src_role": "người kế nhiệm",
        "dst_role": "người tiền nhiệm",
        "rationale": "Chiều kế nhiệm theo thời gian từ người kế nhiệm trỏ về người tiền nhiệm.",
    },
    "CAP_PHO": {
        "directed": True,
        "group": "CHUC_VU",
        "src_role": "cấp phó",
        "dst_role": "cấp trưởng",
        "rationale": "Quan hệ thứ bậc từ cấp phó trỏ về cấp trưởng cùng cơ quan.",
    },
}

SYMMETRIC_RELS: frozenset[str] = frozenset(r for r, v in REL_SCHEMA.items() if not v["directed"])
DIRECTED_RELS: frozenset[str] = frozenset(r for r, v in REL_SCHEMA.items() if v["directed"])


def is_symmetric(rel: str) -> bool:
    """Trả về True nếu quan hệ là đối xứng (vô hướng)."""
    return rel in SYMMETRIC_RELS


def canonical_pair(rel: str, a: str, b: str) -> tuple[str, str, bool]:
    """Chuẩn hóa cặp (src, dst) cho quan hệ đối xứng theo thứ tự từ điển.

    Trả về (src_out, dst_out, swapped). Với quan hệ có hướng, giữ nguyên (a, b, False).
    """
    if is_symmetric(rel) and a > b:
        return b, a, True
    return a, b, False
