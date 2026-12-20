"""Hậu xử lý + ghép đầu ra các hệ IE trên tập thí điểm 150 câu.

  python extraction/ie_combine.py post  pred_slm_Qwen2_5-7B-Instruct.jsonl post_qwen.jsonl
  python extraction/ie_combine.py hybrid post_qwen.jsonl hybrid_qwen.jsonl [--ents post|regex|union]

post   : thực thể -> clean_entities (bỏ kính ngữ, tên cơ quan trơn, cụm chung; neo lại vào câu) + bỏ trùng;
         sự kiện cùng (loại, chủ thể) gộp làm một, đối tượng nối bằng " và ".
         ORG là địa danh/quốc gia, cụm viết thường, chức danh, tên văn bản bị loại (org_ok).
         GIU_CHUC_VU không gộp (mỗi chức vụ một sự kiện).
hybrid : GIU_CHUC_VU = regex + bộ phân tích chuỗi chức danh (title_chain.py) + GIU của LLM có chủ thể là PER
         trong câu; bỏ trùng theo (người, cơ quan);
         các sự kiện khác lấy từ file post; thực thể lấy theo --ents (mặc định post: LLM đã làm sạch).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kaggle"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ie_pilot_eval import DIR, GIU, norm, overlap  # noqa: E402
try:
    from ner_student import clean_entities, uniq  # noqa: E402
except ImportError:
    _HONOR_STRIP_RE = re.compile(
        r"^(?:đồng chí|ông|bà|gs\.?\s*ts\.?|pgs\.?\s*ts\.?|ts\.?|ths\.?|đại tướng|thượng tướng|trung tướng|thiếu tướng|đại tá)\s+",
        re.I,
    )

    def uniq(ents: list[dict]) -> list[dict]:
        seen: set[tuple[str, str]] = set()
        out: list[dict] = []
        for e in ents:
            key = (e.get("type", ""), norm(e.get("text", "")))
            if key[1] and key not in seen:
                seen.add(key)
                out.append(e)
        return out

    def clean_entities(sent: str, ents: list[dict]) -> list[dict]:
        out: list[dict] = []
        s_low = sent.lower()
        for e in ents:
            t = (e.get("text") or "").strip(" ,.;:()\"'")
            et = e.get("type", "")
            if et == "PER":
                t = _HONOR_STRIP_RE.sub("", t).strip()
            if not t or t.lower() not in s_low:
                continue
            out.append({**e, "text": t})
        return uniq(out)
from title_chain import TITLE_RE, extract_giu  # noqa: E402


def load(fn):
    return {json.loads(l)["sid"]: json.loads(l) for l in (DIR / fn).open(encoding="utf-8") if l.strip()}


def dump(rows, fn):
    p = DIR / fn
    p.write_text("".join(json.dumps(rows[s], ensure_ascii=False) + "\n" for s in sorted(rows)), encoding="utf-8")
    print("->", p)


def _places():
    pc = json.loads((ROOT / "config" / "provinces_2025.json").read_text(encoding="utf-8"))
    names = set(pc["central_cities"]) | set(pc["merge"]) | {o for v in pc["merge"].values() for o in v}
    names |= {"Việt Nam", "Lào", "Campuchia", "Trung Quốc", "Pháp", "Mỹ", "Hoa Kỳ", "Nga", "Nhật Bản", "Hàn Quốc",
              "Singapore", "Thái Lan", "Ấn Độ", "Đức", "Anh", "Úc", "Australia", "Algeria", "Indonesia",
              "Malaysia", "Philippines", "Cuba", "Châu Âu", "TP.HCM", "TPHCM", "TP HCM"}
    return {norm(x) for x in names}


PLACES = _places()
ADMIN_RE = re.compile(r"^(?:tỉnh|thành phố|tp\.?|xã|phường|quận|huyện|thị xã|thị trấn|đặc khu)\s+(?!ủy\b)", re.I)
TITLE_RE = re.compile(r"^(?:Phó\s+)?(?:Chủ tịch|Bộ trưởng|Thứ trưởng|Bí thư|Giám đốc|Trưởng ban|Thủ tướng)\b")
DOC_RE = re.compile(r"^(?:Nghị quyết|Nghị định|Quyết định|Chỉ thị|Thông tư|Công điện|Luật|Chương trình|Kế hoạch|"
                    r"Đề án|Hiến pháp)\b")
GENERIC_PLURAL_ORG_RE = re.compile(
    r"\b(?:các\s+(?:xã|phường|tỉnh|thành phố|huyện|quận|sở|ban|ngành|bộ|cơ quan|đơn vị|địa phương))\b", re.I
)
NON_ORG_MONUMENT_RE = re.compile(r"^(?:Văn Miếu|Quốc Tử Giám|Đền |Chùa |Lăng |Bảo tàng |Khu di tích )", re.I)
ORG_HEAD_RE = re.compile(
    r"^(?:Bộ|Sở|Ban|Ủy ban|UBND|HĐND|Tỉnh ủy|Thành ủy|Đảng ủy|Tổng cục|Cục|Vụ|Viện|Phòng|Đội|"
    r"Tập đoàn|Tổng công ty|Công ty|Ngân hàng|Đài|Báo|Thông tấn|Hội|Đoàn|Trường|Đại học|Học viện|"
    r"Quốc hội|Chính phủ|Công an|Tòa án|Viện kiểm sát|Thanh tra|Kiểm toán|Đại sứ quán|Thương vụ|Tiểu ban)\b",
    re.I,
)
REF_DOC_ONLY_RE = re.compile(r"\b(?:theo\s+(?:tinh thần\s+)?(?:Chỉ thị|Nghị quyết|Quyết định|Kết luận|Công điện)|chịu trách nhiệm toàn diện|luôn sẵn sàng hỗ trợ)\b", re.I)
ACTION_VERB_RE = re.compile(r"\b(?:yêu cầu|chỉ đạo|giao|đề nghị|chỉ thị|ban hành|ký|quyết định|bổ nhiệm|điều động|miễn nhiệm|kỷ luật|chủ trì|kiểm tra|thanh tra|phối hợp|hội kiến|tiếp|gặp mặt|trao tặng|trao)\b", re.I)
PERSON_SPLIT_RE = re.compile(r"\s*,\s*|\s+và\s+")


def org_ok(text: str) -> bool:
    """Bỏ ORG là địa danh/quốc gia, cụm chung số nhiều, di tích, chức danh, tên văn bản."""
    t = text.strip()
    if not t[:1].isupper() or norm(t) in PLACES:
        return False
    if GENERIC_PLURAL_ORG_RE.search(t) or NON_ORG_MONUMENT_RE.match(t):
        return False
    # Chặn địa danh/tên ngắn không có tiền tố cơ quan nếu không phải viết tắt HOA (EU, ASEAN, EVN...)
    if len(t.split()) <= 2 and not t.isupper() and not ORG_HEAD_RE.match(t):
        return False
    return not (ADMIN_RE.match(t) or TITLE_RE.match(t) or DOC_RE.match(t))


def expand_compound_orgs(ents: list[dict]) -> list[dict]:
    """Tách ORG bị LLM ghép 2 cơ quan qua dấu ' - ' (vd: 'Tổng cục An ninh - Bộ Công an')."""
    out = []
    for e in ents:
        if e.get("type") == "ORG" and re.search(r"\s+[-–]\s+", e.get("text", "")):
            parts = [p.strip() for p in re.split(r"\s+[-–]\s+", e["text"]) if p.strip()]
            if len(parts) == 2 and ORG_HEAD_RE.match(parts[0]) and ORG_HEAD_RE.match(parts[1]):
                for p in parts:
                    out.append({"type": "ORG", "text": p})
                continue
        out.append(e)
    return out


def filter_slm_events(sentence: str, evs: list[dict], pers: list[str]) -> list[dict]:
    """Lọc bớt False Positive của SLM (câu quy phạm/nhắc văn bản cũ, PHOI_HOP được giao) và tách target danh sách người."""
    out = []
    pers_norm = {norm(x) for x in pers}
    is_ref_only = bool(REF_DOC_ONLY_RE.search(sentence)) and not bool(ACTION_VERB_RE.search(sentence))
    has_delegation = bool(re.search(r"\b(?:giao|yêu cầu|đề nghị|chỉ đạo)\b.{0,120}\bphối hợp\b", sentence, re.I))
    for v in evs:
        et = v.get("type", "")
        if et == GIU:
            out.append(v)
            continue
        if v.get("factuality") in ("assigned", "quoted"):
            continue
        if is_ref_only and et in ("CHI_DAO", "KY_BAN_HANH"):
            continue
        if et == "PHOI_HOP" and has_delegation:
            continue
        # Loại sự kiện mà chủ thể là câu mô tả/bịa không nằm trong câu khi là CHI_DAO trên câu quy phạm
        if et == "CHI_DAO" and REF_DOC_ONLY_RE.search(sentence) and not re.search(r"\b(?:yêu cầu|chỉ đạo|giao|đề nghị|chỉ thị)\b", sentence, re.I):
            continue
        # Tách target danh sách nhiều người (vd: "Lê Tấn Dũng, Doãn Mậu Diệp") cho sự kiện nhân sự / kỷ luật
        tgt = (v.get("target") or "").strip()
        if et in ("KY_LUAT", "BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM") and ("," in tgt or " và " in tgt):
            parts = [p.strip() for p in PERSON_SPLIT_RE.split(tgt) if p.strip()]
            if len(parts) >= 2 and all(norm(p) in pers_norm for p in parts):
                for p in parts:
                    out.append({**v, "target": p})
                continue
        out.append(v)
    return out


def merge_events(evs):
    out, idx = [], {}
    for v in evs:
        if v["type"] == GIU:  # mỗi chức vụ là một sự kiện riêng, không gộp
            out.append({x: v.get(x, "") for x in ("type", "agent", "target", "role")})
            continue
        k = (v["type"], v["agent"])
        if k in idx:
            o = out[idx[k]]
            if v.get("target") and norm(v["target"]) not in norm(o.get("target", "")):
                o["target"] = f"{o['target']} và {v['target']}" if o.get("target") else v["target"]
            continue
        idx[k] = len(out)
        out.append({x: v.get(x, "") for x in ("type", "agent", "target", "role")})
    return out


def post(src, dst):
    gold = load("gold.jsonl")
    pred = load(src)
    rows = {}
    for sid, p in pred.items():
        sent = gold[sid]["sentence"]
        ents = uniq(expand_compound_orgs(clean_entities(sent, p.get("entities", []))))
        ents = [e for e in ents if e["type"] != "ORG" or org_ok(e["text"])]
        pers = [e["text"] for e in ents if e["type"] == "PER"]
        evs = filter_slm_events(sent, merge_events(p.get("events", [])), pers)
        rows[sid] = {"sid": sid, "entities": ents, "events": evs}
    dump(rows, dst)


def same_giu(a, b) -> bool:
    """Cùng người + cùng chức danh + cùng cơ quan (hoặc một bên thiếu cơ quan).

    Không gộp chỉ theo cơ quan: "Tỉnh ủy Bắc Giang" và "UBND tỉnh Bắc Giang" trùng >= 60% âm tiết."""
    if not overlap(a["agent"], b["agent"]):
        return False
    ra, rb = (norm(x.get("role", "").split(" (")[0].replace("nguyên ", "")) for x in (a, b))
    if ra != rb and not (ra and rb and (ra.startswith(rb + " ") or rb.startswith(ra + " "))):
        return False  # "Chủ tịch Quốc hội" ~ "Chủ tịch"; "Phó Chủ tịch" khác "Chủ tịch"
    ta, tb = a.get("target", ""), b.get("target", "")
    return not (ta and tb) or overlap(ta, tb)


def hybrid(src, dst, ents_from, giu_union=True):
    gold, reg, pst = load("gold.jsonl"), load("pred_regex.jsonl"), load(src)
    rows = {}
    for sid in gold:
        r, p = reg.get(sid, {}), pst.get(sid, {})
        if ents_from == "regex":
            ents = r.get("entities", [])
        elif ents_from == "post":
            ents = p.get("entities", [])
        else:  # union: regex đã làm sạch + post, bỏ trùng (lọc ORG trùng overlap)
            reg_clean = [e for e in clean_entities(gold[sid]["sentence"], r.get("entities", []))
                         if e["type"] != "ORG" or org_ok(e["text"])]
            base = list(p.get("entities", []))
            for e in reg_clean:
                if e["type"] == "PER":
                    if not any(x["type"] == "PER" and norm(x["text"]) == norm(e["text"]) for x in base):
                        base.append(e)
                else:
                    if not any(x["type"] == "ORG" and overlap(x["text"], e["text"]) for x in base):
                        base.append(e)
            ents = uniq(base)
        evs = [v for v in r.get("events", []) if v["type"] == GIU]
        if giu_union:
            g = gold[sid]
            pers = [e["text"] for e in ents if e["type"] == "PER"]
            # 1) bộ phân tích chuỗi chức danh; 2) GIU của LLM khi chủ thể là PER có trong câu
            cands = extract_giu(g["sentence"], pers, g.get("context", []))
            cands += [v for v in p.get("events", []) if v["type"] == GIU and v.get("target")
                      and not v["target"].startswith("~") and norm(v["agent"]) in {norm(x) for x in pers}
                      and TITLE_RE.search(v.get("role", ""))]  # vai trò phải là chức danh thật
            for v in cands:
                if not any(same_giu(v, x) for x in evs):
                    evs.append(v)
        evs += [v for v in p.get("events", []) if v["type"] != GIU]
        rows[sid] = {"sid": sid, "entities": ents, "events": evs}
    dump(rows, dst)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["post", "hybrid"])
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--ents", default="post", choices=["post", "regex", "union"])
    ap.add_argument("--giu-regex-only", action="store_true", help="GIU_CHUC_VU chỉ lấy từ regex (cách cũ)")
    a = ap.parse_args()
    post(a.src, a.dst) if a.cmd == "post" else hybrid(a.src, a.dst, a.ents, not a.giu_regex_only)
