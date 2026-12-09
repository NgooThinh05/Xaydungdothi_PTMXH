"""Rà soát các hồ sơ Person chưa có cạnh (needs_review / corroborated).

Với mỗi hồ sơ, đọc lại mọi câu báo đã nhắc tên, tách chức danh và cơ quan bằng
``title_chain.extract_giu`` (không phụ thuộc gazetteer), rồi xếp vào một phạm vi:

* ``public``        chức danh thuộc cơ quan Đảng, Nhà nước, Mặt trận, lực lượng vũ trang
* ``rank``          chỉ có cấp hàm quân đội/công an, chưa rõ đơn vị
* ``title_only``    có chức danh hành chính nhưng câu không nêu cơ quan
* ``enterprise``    lãnh đạo doanh nghiệp (kể cả doanh nghiệp nhà nước), ngân hàng thương mại
* ``professional``  trường, viện, bệnh viện, hội nghề nghiệp, luật sư, nghệ sĩ...
* ``foreign``       quan chức nước ngoài
* ``unknown``       câu chỉ có tên, không có chức danh

Từ phạm vi và các dấu hiệu trùng tên suy ra ``decision``: crawl bù theo cơ quan,
kiểm tra hợp nhất với hồ sơ đã liên kết, hay loại khỏi phạm vi mạng chính trị.
Kết quả: ``data/eval/needs_review_triage.csv`` và ``report/needs_review_triage.md``.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
from title_chain import TITLE_AT_START, _canon_title, _expand_org, _last_province, _org_prefix, extract_giu  # noqa: E402

GRAPH = ROOT / "data" / "processed" / "graph"
PROCESSED = ROOT / "data" / "processed"
EVAL = ROOT / "data" / "eval"
OUT_CSV = EVAL / "needs_review_triage.csv"
OUT_MD = ROOT / "report" / "needs_review_triage.md"

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

PUBLIC_ORG = re.compile(
    r"(?<!\w)(?:UBND|HĐND|Ủy ban [Nn]hân dân|Hội đồng [Nn]hân dân|Tỉnh ủy|Thành ủy|Huyện ủy|Quận ủy|Thị ủy|"
    r"Đảng ủy|Đảng bộ|Đảng đoàn|Chi bộ|Ban [Cc]án sự|Ban Thường vụ|Ban Chấp hành|Bộ Chính trị|Ban Bí thư|"
    r"Sở|Bộ|Cục|Vụ|Tổng cục|Ban|Văn phòng|Thanh tra|Kiểm toán [Nn]hà nước|Kho bạc|Bảo hiểm [Xx]ã hội|"
    r"Công an|Bộ Chỉ huy|Bộ Tư lệnh|Quân khu|Quân đoàn|Quân chủng|Binh chủng|Sư đoàn|Lữ đoàn|Trung đoàn|"
    r"Biên phòng|Cảnh sát|Hải quan|Thuế|Tòa án|TAND|Viện [Kk]iểm sát|VKSND|Mặt trận|MTTQ|Ủy ban MTTQ|"
    r"Tỉnh đoàn|Thành đoàn|Đoàn [Tt]hanh niên|Trung ương Đoàn|Hội Liên hiệp [Pp]hụ nữ|Hội Nông dân|"
    r"Hội Cựu chiến binh|Liên đoàn [Ll]ao động|Quốc hội|Đoàn ĐBQH|Đoàn đại biểu Quốc hội|Chính phủ|"
    r"Ngân hàng Nhà nước|Ngân hàng Chính sách|Ủy ban|Đại sứ quán|Tổng Lãnh sự|Phòng|Ban [Qq]uản lý|"
    r"xã|phường|đặc khu|thị trấn|huyện|quận|tỉnh|thành phố|TP\.?)(?!\w)")
ENTERPRISE = re.compile(
    r"(?<!\w)(?:Công ty|Tập đoàn|Tổng [Cc]ông ty|Ngân hàng|Khách sạn|[Dd]oanh nghiệp|HĐQT|Hội đồng quản trị|"
    r"CTCP|JSC|Group|Corporation|Chuỗi|[Nn]hà máy|Hợp tác xã|HTX|Quỹ|Startup|[Cc]ửa hàng|[Gg]ara|Resort|"
    r"Bất động sản|Chứng khoán|Bảo hiểm(?! [Xx]ã hội| [Yy] tế)|Hãng|Hàng không)(?!\w)")
PROFESSIONAL = re.compile(
    r"(?<!\w)(?:Trường|Đại học|ĐH|Học viện|Viện(?! [Kk]iểm sát)|Bệnh viện|Trung tâm|Nhà hát|Bảo tàng|"
    r"Báo|Tạp chí|Đài|Nhà xuất bản|Hội(?! Liên hiệp [Pp]hụ nữ| Nông dân| Cựu chiến binh| đồng)|"
    r"Nghiệp đoàn|Câu lạc bộ|CLB|Liên đoàn(?! [Ll]ao động)|Hiệp hội|Văn phòng [Ll]uật|Công đoàn)(?!\w)")
PROFESSIONAL_TITLES = {"luật sư", "bác sĩ", "nghệ sĩ", "nghệ sĩ nhân dân", "nghệ sĩ ưu tú", "nhà báo", "nhà văn",
                       "kiến trúc sư", "kỹ sư", "giáo sư", "phó giáo sư", "tiến sĩ", "ts", "pgs.ts", "gs", "gs.ts",
                       "thạc sĩ", "ths", "nhà nghiên cứu", "chuyên gia", "hiệu trưởng", "phó hiệu trưởng",
                       "viện trưởng", "phó viện trưởng", "tổng biên tập", "phó tổng biên tập"}
PUBLIC_TITLES = {"đại sứ", "tổng lãnh sự", "đại sứ đặc mệnh toàn quyền", "chủ tịch nước", "thủ tướng",
                 "phó thủ tướng", "bộ trưởng", "thứ trưởng", "đại biểu quốc hội"}
ENTERPRISE_TITLES = {"tổng giám đốc", "phó tổng giám đốc", "chủ tịch hội đồng quản trị", "chủ tịch hđqt",
                     "giám đốc điều hành", "nhà sáng lập", "ceo"}
MILITARY_RANK = re.compile(r"(?<!\w)(?P<r>(?:Đại|Thượng|Trung|Thiếu)\s+(?:tướng|tá|úy|uý)|Đô đốc|Phó Đô đốc|"
                           r"Chuẩn Đô đốc|Thượng sĩ|Trung sĩ|Hạ sĩ)\s+$", re.I)
ACADEMIC_HONORIFIC = re.compile(r"(?<!\w)(?:GS|PGS|TS|ThS|Giáo sư|Phó Giáo sư|Tiến sĩ|Tiến sỹ|Thạc sĩ|Luật sư|"
                                r"Bác sĩ|BS|KTS|Nhà báo|Nghệ sĩ|NSND|NSƯT)[\s.,]*(?:TS|ThS|KTS)?[\s.,]*$")
FOREIGN_COUNTRY = re.compile(r"(?<!\w)(?:Trung Quốc|Hàn Quốc|Nhật Bản|Hoa Kỳ|Campuchia|Thái Lan|Singapore|Malaysia|"
                             r"Indonesia|Philippines|Liên bang Nga|Đài Loan|Hồng Kông|Triều Tiên|Ấn Độ|Australia|"
                             r"Thượng Hải|Bắc Kinh|Quảng Tây|Vân Nam|Trùng Khánh)(?!\w)")
FOREIGN_HINT = re.compile(r"(?<!\w)(?:thị trưởng|nghị sĩ|thượng nghị sĩ|tổng thống|thủ hiến|CCDI|Việt kiều|"
                          r"kiều bào|nhân sĩ hữu nghị|Đảng Cộng sản Trung Quốc|Đảng Nhân dân Cách mạng Lào|"
                          r"Đảng Nhân dân Campuchia|người nước ngoài|quốc tịch)(?!\w)", re.I)
CLAUSE_END = re.compile(r"\.\s|[;:!?\"“”]|\s(?:cho biết|cho hay|nhấn mạnh|phát biểu|khẳng định|chia sẻ|nói|"
                        r"đề nghị|cho rằng|nhận định|thông tin|trao đổi|báo cáo|đã|được|vừa|sẽ|đang)(?!\w)")
ORG_STOP = {"do", "bầu", "đánh", "ông", "bà", "đồng", "chí", "tổ", "kiểm", "yêu", "chỉ", "thăm", "dự", "ký",
            "cho", "nhấn", "phát", "đã", "được", "cũng", "đang", "sẽ", "vừa", "khẳng", "chia", "nhận", "đề",
            "khi", "tại", "trong", "về", "là", "làm", "với", "thì", "mà", "nói", "báo", "trao", "thông",
            "giới", "kiêm", "đồng", "cùng", "từ", "đến", "nhằm", "để", "theo", "trước", "sau"}
LEVEL_RULES = (
    ("trung_uong", re.compile(r"(?<!\w)(?:Bộ(?! Chỉ huy)|Trung ương|Quốc hội|Chính phủ|Tổng cục|Cục|Vụ|Bộ Chính trị|"
                              r"Ban Bí thư|Văn phòng Chủ tịch nước|Ngân hàng Nhà nước|Kiểm toán [Nn]hà nước|"
                              r"Tòa án nhân dân tối cao|Viện kiểm sát nhân dân tối cao|Quân khu|Quân chủng|"
                              r"Bộ Tư lệnh|Đại sứ)(?!\w)")),
    ("xa_phuong", re.compile(r"(?<!\w)(?:xã|phường|đặc khu|thị trấn|huyện|quận)(?!\w)", re.I)),
    ("tinh", re.compile(r"(?<!\w)(?:tỉnh|thành phố|TP\.?|Tỉnh ủy|Thành ủy|Sở|Bộ Chỉ huy|Công an|Tỉnh đoàn|"
                        r"Thành đoàn)(?!\w)")),
)


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").casefold().split())


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def classify_affiliation(role: str, org: str) -> str:
    """Phạm vi của một cặp chức danh – cơ quan."""
    role_key = _norm(role.split(" (")[0])
    if role_key in PUBLIC_TITLES:
        return "public"
    if org:
        if PUBLIC_ORG.match(org) and not re.match(r"(?:Ban|Phòng|Văn phòng|Hội đồng)", org):
            return "public"
        if ENTERPRISE.search(org):
            return "enterprise"
        if PROFESSIONAL.search(org) and not PUBLIC_ORG.match(org) and "hành chính công" not in org:
            return "professional"
        if PUBLIC_ORG.search(org):
            return "public"
    if role_key in ENTERPRISE_TITLES:
        return "enterprise"
    if role_key in PROFESSIONAL_TITLES:
        return "professional"
    return "title_only" if role else "unknown"


def level_of(org: str) -> str:
    for level, pattern in LEVEL_RULES:
        if pattern.search(org or ""):
            return level
    return ""


def org_phrase(sentence: str, org: str) -> str:
    """Kéo dài tên cơ quan bị ``_org_prefix`` cắt ("Quỹ Phát" -> "Quỹ Phát triển ...") tới dấu ngắt mệnh đề."""
    if not org or len(org.split()) > 2:
        return org
    at = sentence.find(org)
    if at < 0:
        return org
    words = []
    for token in sentence[at:at + 160].split():
        core = token.strip(",;:()\"“”.")
        if not core or (words and core.casefold() in ORG_STOP):
            break
        words.append(core)
        if token != core and token[-1] in ",;:()\"“”" or len(words) >= 14:
            break
    phrase = " ".join(words)
    return phrase if len(phrase) > len(org) else org


def _fallback_affiliations(name: str, sentence: str, hit: re.Match) -> list[tuple[str, str]]:
    """Chức danh đồng vị sau tên khi chuỗi bị ngắt bởi cụm lạ ("Tỉnh ủy viên", "cổ đông chủ chốt").

    Chỉ nhận đoạn bắt đầu bằng chức danh trong chuỗi ", đoạn, đoạn" ngay sau tên; chức danh của người khác
    nằm giữa mệnh đề ("cảm ơn Chủ tịch Quốc hội") không được tính.
    """
    after = sentence[hit.end():hit.end() + 180]
    if not re.match(r"\s*(?:,|\(|\s[–-]\s)", after):
        return []
    cut = CLAUSE_END.search(after)
    after = after[:cut.start()] if cut else after
    out = []
    for segment in re.split(r"\s*[,(]\s*|\s[–-]\s", after)[1:]:
        match = TITLE_AT_START.match(segment)
        if match and match.group("t")[0].isupper():
            title = _canon_title(match.group("t"))
            out.append((title, _expand_org(title, _org_prefix(segment[match.end():].strip()))))
    return out


def mention_clues(name: str, sentence: str) -> dict:
    """Chức danh, cơ quan, cấp hàm và dấu hiệu nước ngoài trong một câu."""
    sentence = unicodedata.normalize("NFC", sentence or "")
    found = [(x["role"], x["target"]) for x in extract_giu(sentence, [name]) if _norm(x["agent"]) == _norm(name)]
    hit = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence)
    if hit and not found:
        found = _fallback_affiliations(name, sentence, hit)
    affiliations = []
    for role, target in found:
        org = re.sub(r"\s*\([^)]*$", "", target).strip(" ,;:-–")
        org = org_phrase(sentence, org)
        affiliations.append((role, org, classify_affiliation(role, org)))
    rank = academic = ""
    if hit:
        before = sentence[max(0, hit.start() - 40):hit.start()]
        match = MILITARY_RANK.search(before)
        rank = match["r"] if match else ""
        academic = bool(ACADEMIC_HONORIFIC.search(before))
        window = sentence[max(0, hit.start() - 90):hit.end() + 90]
        close = sentence[max(0, hit.start() - 60):hit.end() + 60]
    else:
        window = close = sentence
    public = any(scope == "public" for _, _, scope in affiliations)
    foreign = not public and bool(FOREIGN_HINT.search(window) or FOREIGN_COUNTRY.search(close))
    unit = ""
    if hit and rank and not affiliations:
        tail = sentence[hit.end():hit.end() + 160]
        cut = CLAUSE_END.search(tail)
        unit = " ".join((tail[:cut.start()] if cut else tail).strip(" ,–-()").split()[:12])
    return {"affiliations": affiliations, "rank": rank, "unit": unit, "academic": academic, "foreign": foreign,
            "province": _last_province([o for _, o, _ in affiliations]) or _last_province([window])}


def _linked_index(people: list[dict]) -> dict[str, list[dict]]:
    index = defaultdict(list)
    for p in people:
        if p.get("verification_status") == "linked":
            index[_norm(p["name"])].append(p)
    return index


def triage(people: list[dict] | None = None, mentions: list[dict] | None = None,
           remap: dict[str, str] | None = None) -> list[dict]:
    people = people if people is not None else read_csv(GRAPH / "nodes_person.csv")
    if mentions is None:
        mentions = read_csv(PROCESSED / "person_mentions_news.csv")
    if remap is None:
        remap = {r["from_id"]: r["to_id"] for r in read_csv(EVAL / "entity_resolution_audit.csv")
                 if r.get("action") == "MERGED"}
    pending = {p["id"]: p for p in people if p.get("verification_status") in {"needs_review", "corroborated"}}
    linked = _linked_index(people)
    by_person = defaultdict(list)
    for m in mentions:
        pid = remap.get(m["person_id"], m["person_id"])
        if pid in pending:
            by_person[pid].append(m)

    rows = []
    for pid, p in pending.items():
        votes, roles, orgs, ranks, provinces, units = (Counter() for _ in range(6))
        urls, hosts, foreign, examples = set(), set(), 0, []
        for m in sorted(by_person[pid], key=lambda r: r.get("date") or "", reverse=True):
            clues = mention_clues(m.get("name") or p["name"], m.get("evidence", ""))
            urls.add(m.get("url", ""))
            hosts.add(re.sub(r"^(?:https?://)?(?:www\.|m\.)?([^/]+).*$", r"\1", m.get("url", "")))
            foreign += clues["foreign"]
            for role, org, scope in clues["affiliations"]:
                votes[scope] += 1
                roles[role] += 1
                if org:
                    orgs[org] += 1
            if clues["rank"]:
                ranks[clues["rank"]] += 1
                if clues["unit"]:
                    units[clues["unit"]] += 1
                if not clues["affiliations"]:
                    votes["rank"] += 1
            if clues["province"]:
                provinces[clues["province"]] += 1
            if clues["academic"] and not clues["affiliations"] and not clues["rank"]:
                votes["professional"] += 1
            elif not clues["affiliations"] and not clues["rank"]:
                votes["unknown"] += 1
            if len(examples) < 2 and m.get("evidence"):
                examples.append(f"{m.get('url', '')} :: {m['evidence'][:260]}")

        scopes = {s for s in votes if s != "unknown"}
        if foreign and not votes["public"]:
            scope = "foreign"
        elif "public" in scopes and scopes & {"enterprise", "professional"}:
            scope = "mixed"
        elif scopes:
            order = ("public", "rank", "title_only", "enterprise", "professional")
            scope = max(scopes, key=lambda s: (votes[s], -order.index(s)))
        else:
            scope = "unknown"

        top_org = orgs.most_common(1)[0][0] if orgs else units.most_common(1)[0][0] if units else ""
        top_prov = provinces.most_common(1)[0][0] if provinces else ""
        same_name = linked.get(_norm(p["name"]), [])
        merge_hits = [q["id"] for q in same_name
                      if (top_prov and top_prov in (q.get("tinh_thanh", "") + q.get("danh_sach_chuc_vu", "")))
                      or (top_org and _norm(top_org) in _norm(q.get("danh_sach_chuc_vu", "") + q.get("co_quan", "")))]
        if merge_hits:
            decision = "merge_candidate"
        elif same_name and scope in {"public", "rank", "title_only", "mixed"}:
            decision = "check_homonym"
        elif scope == "mixed":
            decision = "check_homonym"
        elif scope == "public":
            decision = "crawl_with_org_context"
        elif scope == "rank":
            decision = "crawl_with_rank_context"
        elif scope == "title_only":
            decision = "crawl_with_title_context"
        elif scope in {"enterprise", "foreign"}:
            decision = "exclude_out_of_scope"
        elif scope == "professional":
            decision = "low_priority_professional"
        else:
            decision = "hold_no_context"

        rows.append({
            "person_id": pid, "name": p["name"], "verification_status": p["verification_status"],
            "scope": scope, "decision": decision, "level": level_of(top_org),
            "role": roles.most_common(1)[0][0] if roles else "", "organization": top_org,
            "province": top_prov, "rank": ranks.most_common(1)[0][0] if ranks else "",
            "article_urls": len(urls - {""}), "publisher_hosts": len(hosts - {""}),
            "same_name_linked_ids": " | ".join(q["id"] for q in same_name),
            "merge_target_ids": " | ".join(merge_hits),
            "all_roles": " | ".join(roles), "all_orgs": " | ".join(orgs),
            "example_evidence": " || ".join(examples),
        })
    return sorted(rows, key=lambda r: (r["decision"], r["scope"], r["name"], r["person_id"]))


def write(rows: list[dict], csv_path: Path = OUT_CSV, md_path: Path | None = OUT_MD) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) if rows else ["person_id"])
        writer.writeheader()
        writer.writerows(rows)
    if md_path is None:
        return
    decisions = Counter(r["decision"] for r in rows)
    scopes = Counter(r["scope"] for r in rows)
    levels = Counter(r["level"] or "chưa rõ" for r in rows if r["scope"] == "public")
    status = Counter(r["verification_status"] for r in rows)
    lines = [
        "# Rà soát hồ sơ Person chưa có cạnh",
        "",
        f"Tổng {len(rows):,} hồ sơ: " + ", ".join(f"{k} {v:,}" for k, v in status.most_common()) + ".",
        "Phân loại dựa trên chức danh và cơ quan tách từ chính các câu báo đã nhắc tên.",
        "",
        "## Phạm vi", "", "| Phạm vi | Số hồ sơ |", "|---|---:|",
        *[f"| {k} | {v:,} |" for k, v in scopes.most_common()],
        "", "## Quyết định", "", "| Quyết định | Số hồ sơ |", "|---|---:|",
        *[f"| {k} | {v:,} |" for k, v in decisions.most_common()],
        "", "## Cấp của hồ sơ thuộc cơ quan công quyền", "", "| Cấp | Số hồ sơ |", "|---|---:|",
        *[f"| {k} | {v:,} |" for k, v in levels.most_common()],
        "", f"Chi tiết từng hồ sơ: `{_display(csv_path)}`.",
    ]
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def load(path: Path = OUT_CSV) -> dict[str, dict]:
    return {r["person_id"]: r for r in read_csv(path)}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT_CSV)
    parser.add_argument("--report", type=Path, default=OUT_MD)
    args = parser.parse_args()
    rows = triage()
    write(rows, args.output, args.report)
    print(f"Rà soát {len(rows):,} hồ sơ chưa có cạnh -> {args.output}")
    for key, value in Counter(r["decision"] for r in rows).most_common():
        print(f"  {key:28s} {value:6,}")


if __name__ == "__main__":
    main()
