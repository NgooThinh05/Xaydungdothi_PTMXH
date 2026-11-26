"""Crawl dữ liệu Wikipedia tiếng Việt mới nhất (live, bỏ qua cache cũ) cho toàn bộ 2.485 chính trị gia.

Đầu vào : data/processed/graph/nodes_person.csv (2.485 chính trị gia)
Đầu ra  :
  - data/raw/wikipedia/latest_2485_pages.jsonl   (dữ liệu thô wikitext + revid + timestamp + summary)
  - data/processed/wikipedia_latest_2485.csv     (bảng hồ sơ đã bóc tách Infobox mới nhất)
  - Cập nhật làm giàu trực tiếp vào data/processed/graph/nodes_person.csv (wiki_summary, wiki_url,
    wiki_updated_at, birth_year, birth_place, hometown, chức vụ/cơ quan mới nhất từ Infobox).

Cách chạy:
  python gazetteer/crawl_latest_2485.py
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import mwparserfromhell as mw
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gazetteer"))
sys.path.insert(0, str(ROOT / "extraction"))

from s03_parse_infobox import parse_person, plain  # noqa: E402

GRAPH_DIR = ROOT / "data" / "processed" / "graph"
PERSON_CSV = GRAPH_DIR / "nodes_person.csv"
RAW_OUT = ROOT / "data" / "raw" / "wikipedia" / "latest_2485_pages.jsonl"
PROC_OUT = ROOT / "data" / "processed" / "wikipedia_latest_2485.csv"

VIWIKI_API = "https://vi.wikipedia.org/w/api.php"
UA = "MXH-VN-Politics-Graph/1.0 (student SNA coursework; polite batch fetch)"

POLITICIAN_SIGNAL_RE = re.compile(
    r"(thông tin viên chức|thông tin chính khách|thông tin quân nhân|infobox officeholder|infobox politician|"
    r"đại biểu quốc hội|ủy viên ban chấp hành trung ương|bộ trưởng|thứ trưởng|bí thư tỉnh ủy|bí thư thành ủy|"
    r"chủ tịch ủy ban nhân dân|chủ tịch hội đồng nhân dân|chính khách việt nam|chính trị gia việt nam|"
    r"tướng lĩnh quân đội nhân dân|tướng lĩnh công an nhân dân|đảng cộng sản việt nam|chính phủ việt nam)",
    re.I,
)

HOMETOWN_RE = re.compile(r"^[ \t]*\|[ \t]*(?:quê quán|quê|hometown)[ \t]*=[ \t]*([^\r\n|{}][^\r\n]*)$", re.I | re.M)
DEATH_RE = re.compile(r"^[ \t]*\|[ \t]*(?:ngày mất|năm mất|death_date|mất)[ \t]*=[ \t]*([^\r\n|{}][^\r\n]*)$", re.I | re.M)
YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")


class LiveWikiFetcher:
    def __init__(self, min_interval: float = 0.20):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.min_interval = min_interval
        self._last = 0.0

    def _post(self, params: dict, timeout: int = 45) -> dict:
        payload = {**params, "format": "json", "formatversion": 2, "maxlag": 5}
        for attempt in range(5):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.s.post(VIWIKI_API, data=payload, timeout=timeout)
                if r.status_code == 200:
                    data = r.json()
                    if "error" in data and data["error"].get("code") == "maxlag":
                        time.sleep(4)
                        continue
                    return data
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(3 * (attempt + 1))
                    continue
                print(f"      [HTTP {r.status_code}] bỏ qua lô", flush=True)
                return {}
            except requests.RequestException as exc:
                print(f"      [Retry {attempt+1}] {exc}", flush=True)
                time.sleep(3 * (attempt + 1))
        return {}

    def fetch_wikitext_batch(self, titles: list[str], batch_size: int = 25, label: str = "fetch") -> tuple[dict[str, dict], dict[str, str]]:
        """Tải mới nhất (wikitext + revid + timestamp + wikidata) bằng POST theo lô 25 trang (tránh lỗi URL quá dài)."""
        pages_out: dict[str, dict] = {}
        alias_map: dict[str, str] = {}
        total_batches = (len(titles) + batch_size - 1) // batch_size
        for b_idx, i in enumerate(range(0, len(titles), batch_size), 1):
            chunk = titles[i : i + batch_size]
            data = self._post({
                "action": "query",
                "prop": "revisions|pageprops",
                "rvprop": "content|ids|timestamp",
                "rvslots": "main",
                "ppprop": "wikibase_item",
                "redirects": 1,
                "titles": "|".join(chunk),
            })
            q = data.get("query") or {}
            for k in ("normalized", "redirects"):
                for item in q.get(k, []):
                    alias_map[item["from"]] = item["to"]
            for p in q.get("pages", []):
                if p.get("missing") or "revisions" not in p:
                    continue
                rev = p["revisions"][0]
                content = (rev.get("slots", {}).get("main") or {}).get("content", "")
                pages_out[p["title"]] = {
                    "title": p["title"],
                    "pageid": p.get("pageid"),
                    "revid": rev.get("revid"),
                    "timestamp": rev.get("timestamp", ""),
                    "wikidata": (p.get("pageprops") or {}).get("wikibase_item", ""),
                    "wikitext": content,
                }
            if b_idx % 10 == 0 or b_idx == total_batches:
                print(f"      [{label}] Lô {b_idx}/{total_batches} -> đã tải {len(pages_out)} trang", flush=True)
        return pages_out, alias_map


def extract_lead_summary(wikitext: str) -> str:
    """Tách đoạn mở đầu sạch (2-3 câu đầu tiên trước mục ==) trực tiếp từ wikitext mới nhất."""
    lead = re.split(r"\n==\s*", wikitext, maxsplit=1)[0]
    try:
        code = mw.parse(lead)
        # Xóa toàn bộ template (infobox, chú thích, banner...) và thẻ ref
        for tpl in list(code.filter_templates(recursive=False)):
            try:
                code.remove(tpl)
            except ValueError:
                pass
        for tag in list(code.filter_tags()):
            if str(tag.tag).lower() in ("ref", "table", "gallery", "nowiki"):
                try:
                    code.remove(tag)
                except ValueError:
                    pass
        txt = code.strip_code(normalize=True, collapse=True)
    except Exception:
        txt = plain(lead)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"\[\d+\]", "", txt)
    txt = re.sub(r"\s+", " ", txt).strip(" ,;*")
    # Giữ 3 câu đầu tiên (tối đa 550 ký tự)
    sents = re.split(r"(?<=[.!?])\s+", txt)
    summary = " ".join(s for s in sents[:3] if len(s) > 10).strip()
    return summary[:550]


def resolve_title(orig: str, alias_map: dict[str, str]) -> str:
    cur = orig
    seen = set()
    while cur in alias_map and cur not in seen:
        seen.add(cur)
        cur = alias_map[cur]
    return cur


def extract_extra_fields(wikitext: str) -> tuple[str, bool]:
    hometown = ""
    m_ht = HOMETOWN_RE.search(wikitext)
    if m_ht:
        raw_ht = m_ht.group(1).split("<br")[0].split("\n")[0]
        cleaned = plain(raw_ht).strip(" |=")
        if cleaned and not cleaned.startswith(("|", "}")) and "=" not in cleaned:
            hometown = cleaned[:120]
    m_death = DEATH_RE.search(wikitext)
    death_val = plain(m_death.group(1)) if m_death else ""
    is_deceased = bool(death_val and YEAR_RE.search(death_val))
    return hometown, is_deceased


def format_positions(parsed: dict | None) -> tuple[str, str, str, str]:
    """Trả về (chuc_vu_ngan, co_quan_chinh, danh_sach_chuc_vu, status)."""
    if not parsed or not parsed.get("positions"):
        return "", "", "", ""
    pos_list = parsed["positions"]
    # Ưu tiên chức vụ đương nhiệm hoặc chức vụ đầu tiên trên Infobox (Wikipedia luôn để chức vụ cao nhất/mới nhất lên đầu)
    ordered = sorted(
        enumerate(pos_list),
        key=lambda kv: (not kv[1].get("current"), kv[0]),
    )
    short_roles: list[str] = []
    orgs: list[str] = []
    full_hist: list[str] = []
    has_current = False

    for _, p in ordered:
        role = (p.get("role") or "").strip()
        org = (p.get("org") or p.get("org_link") or "").strip()
        title_raw = (p.get("title_raw") or "").strip()
        start = p.get("start") or ""
        end = p.get("end") or ""
        is_cur = bool(p.get("current")) or (bool(start) and not end)
        if is_cur:
            has_current = True

        disp = f"{role} · {org}" if (role and org and org.lower() not in role.lower()) else (title_raw or role or org)
        if disp and disp not in short_roles:
            short_roles.append(disp)
        if org and org not in orgs:
            orgs.append(org)
        period = f" ({start}–{end or 'nay'})" if start else ""
        hist_item = f"{disp}{period}"
        if hist_item not in full_hist:
            full_hist.append(hist_item)

    return (
        "; ".join(short_roles[:2]),
        orgs[0] if orgs else "",
        " | ".join(full_hist[:8]),
        "đương nhiệm" if has_current else "đã nghỉ/nguyên",
    )


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-raw", action="store_true", help="Bóc tách lại từ data/raw/wikipedia/latest_2485_pages.jsonl đã tải")
    args = ap.parse_args()

    t0 = time.time()
    with PERSON_CSV.open(encoding="utf-8") as f:
        persons = list(csv.DictReader(f))
    print(f"[1/5] Đã đọc {len(persons)} chính trị gia từ {PERSON_CSV.name}", flush=True)

    if args.from_raw and RAW_OUT.exists():
        print(f"[2/5] Đang đọc lại {RAW_OUT.name} để chuẩn hóa Infobox sạch...", flush=True)
        raw_by_pid = {}
        with RAW_OUT.open(encoding="utf-8") as fr:
            for line in fr:
                d = json.loads(line)
                raw_by_pid[d["person_id"]] = d
        proc_rows = []
        parsed_infobox_cnt = 0
        for p in persons:
            pid = p["id"]
            # Xóa dữ liệu hometown bị dính ký tự '|' từ lần bóc trước nếu có
            if "|" in (p.get("hometown") or "") or "=" in (p.get("hometown") or ""):
                p["hometown"] = ""
            rec = raw_by_pid.get(pid)
            if not rec:
                continue
            parsed = parse_person(rec)
            hometown, is_deceased = extract_extra_fields(rec["wikitext"])
            cv_new, cq_new, hist_new, st_new = format_positions(parsed)
            if parsed and parsed.get("positions"):
                parsed_infobox_cnt += 1
            if hometown:
                p["hometown"] = hometown
            p["status"] = "đã mất" if is_deceased else (st_new or "đương nhiệm")
            if cv_new:
                p["chuc_vu"] = cv_new
            if cq_new:
                p["co_quan"] = cq_new
            if hist_new:
                p["danh_sach_chuc_vu"] = hist_new
            p["hien_thi"] = p["name"] + (f" · {p['chuc_vu']}" if p.get("chuc_vu") else "")
            proc_rows.append({
                "person_id": pid, "name": p["name"], "wiki_title": rec["title"],
                "wikidata": rec.get("wikidata", ""), "wiki_url": rec["wiki_url"],
                "wiki_revid": rec.get("revid", ""), "wiki_updated_at": rec.get("timestamp", ""),
                "birth_year": p.get("birth_year", ""), "birth_place": p.get("birth_place", ""),
                "hometown": p.get("hometown", ""), "latest_chuc_vu": cv_new or p.get("chuc_vu", ""),
                "latest_co_quan": cq_new or p.get("co_quan", ""),
                "num_positions_wiki": len(parsed["positions"]) if parsed else 0,
                "status": p["status"], "wiki_summary": rec.get("wiki_summary", ""),
            })
        proc_fields = [
            "person_id", "name", "wiki_title", "wikidata", "wiki_url", "wiki_revid", "wiki_updated_at",
            "birth_year", "birth_place", "hometown", "latest_chuc_vu", "latest_co_quan",
            "num_positions_wiki", "status", "wiki_summary",
        ]
        with PROC_OUT.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=proc_fields)
            w.writeheader()
            w.writerows(proc_rows)
        person_fields = [
            "id", "name", "hien_thi", "chuc_vu", "co_quan", "tinh_thanh", "danh_sach_chuc_vu",
            "wiki_title", "wikidata", "wiki_url", "wiki_summary", "wiki_updated_at",
            "birth_year", "hometown", "birth_place", "status", "source",
            "news_article_count", "verification_status",
        ]
        with PERSON_CSV.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=person_fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(persons)
        print(f"Đã làm sạch {len(proc_rows)} hồ sơ Wikipedia (Infobox: {parsed_infobox_cnt}) trong {time.time()-t0:.1f}s!", flush=True)
        return

    fetcher = LiveWikiFetcher(min_interval=0.30)

    # Bước 1: Crawl mới nhất cho tất cả người đã có wiki_title
    existing_titles = sorted({p["wiki_title"].strip() for p in persons if (p.get("wiki_title") or "").strip()})
    print(f"[2/5] Đang crawl LIVE từ vi.wikipedia.org cho {len(existing_titles)} trang đã có wiki_title...", flush=True)
    pages_known, alias_known = fetcher.fetch_wikitext_batch(existing_titles, batch_size=25, label="known")
    print(f"      -> Tải thành công {len(pages_known)}/{len(existing_titles)} trang Wiki hiện hành.", flush=True)

    # Bước 2: Tra cứu bổ sung cho các chính trị gia phát hiện từ báo (chưa có wiki_title)
    news_only = [p for p in persons if not (p.get("wiki_title") or "").strip()]
    probe_titles = []
    for p in news_only:
        nm = p["name"].strip()
        if nm:
            probe_titles.append(nm)
            probe_titles.append(f"{nm} (chính khách)")
    probe_titles = sorted(set(probe_titles))
    print(f"[3/5] Đang kiểm tra trang Wiki mới cho {len(news_only)} chính trị gia từ báo ({len(probe_titles)} tiêu đề ứng viên)...", flush=True)
    pages_probe, alias_probe = fetcher.fetch_wikitext_batch(probe_titles, batch_size=30, label="probe")

    # Lọc nghiêm ngặt: chỉ nhận trang thực sự là chính trị gia / viên chức Việt Nam
    verified_new: dict[str, dict] = {}
    for p in news_only:
        nm = p["name"].strip()
        for cand in (f"{nm} (chính khách)", nm):
            resolved = resolve_title(cand, alias_probe)
            page = pages_probe.get(resolved)
            if page and POLITICIAN_SIGNAL_RE.search(page["wikitext"]):
                verified_new[p["id"]] = page
                break
    print(f"      -> Khớp xác thực thêm {len(verified_new)}/{len(news_only)} chính trị gia mới có trang Wikipedia!", flush=True)

    # Gộp toàn bộ trang tải được & trích tóm tắt mở đầu trực tiếp từ wikitext mới nhất
    all_pages: dict[str, dict] = {**pages_known}
    for page in verified_new.values():
        all_pages[page["title"]] = page

    print(f"[4/5] Đang bóc tách Infobox & tóm tắt mở đầu cho {len(all_pages)} trang Wikipedia...", flush=True)
    extracts = {t: extract_lead_summary(pg["wikitext"]) for t, pg in all_pages.items()}

    # Lưu bản raw JSONL + bóc tách Infobox mới nhất + cập nhật nodes_person.csv
    RAW_OUT.parent.mkdir(parents=True, exist_ok=True)
    proc_rows = []
    updated_existing = 0
    enriched_news = 0
    parsed_infobox_cnt = 0

    with RAW_OUT.open("w", encoding="utf-8") as fraw:
        for p in persons:
            pid = p["id"]
            wt = (p.get("wiki_title") or "").strip()
            page = None
            is_new = False
            if wt:
                resolved = resolve_title(wt, alias_known)
                page = pages_known.get(resolved) or pages_known.get(wt)
            elif pid in verified_new:
                page = verified_new[pid]
                is_new = True

            if not page:
                p.setdefault("wiki_url", "")
                p.setdefault("wiki_summary", "")
                p.setdefault("wiki_updated_at", "")
                continue

            title = page["title"]
            summary = extracts.get(title, "")
            wiki_url = "https://vi.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))
            fraw.write(
                json.dumps(
                    {
                        "person_id": pid,
                        "name": p["name"],
                        "title": title,
                        "pageid": page["pageid"],
                        "revid": page["revid"],
                        "timestamp": page["timestamp"],
                        "wikidata": page["wikidata"],
                        "wiki_url": wiki_url,
                        "wiki_summary": summary,
                        "wikitext": page["wikitext"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

            parsed = parse_person(page)
            hometown, is_deceased = extract_extra_fields(page["wikitext"])
            cv_new, cq_new, hist_new, st_new = format_positions(parsed)
            if parsed and parsed.get("positions"):
                parsed_infobox_cnt += 1

            # Cập nhật vào dòng Person trong nodes_person.csv
            p["wiki_title"] = title
            if page.get("wikidata"):
                p["wikidata"] = page["wikidata"]
            p["wiki_url"] = wiki_url
            p["wiki_summary"] = summary
            p["wiki_updated_at"] = page["timestamp"]

            if parsed and parsed.get("birth_year"):
                p["birth_year"] = str(parsed["birth_year"])
            if parsed and parsed.get("birth_place"):
                p["birth_place"] = parsed["birth_place"]
            if hometown and not p.get("hometown"):
                p["hometown"] = hometown
            if is_deceased:
                p["status"] = "đã mất"
            elif st_new and not p.get("status"):
                p["status"] = st_new

            if cv_new:
                p["chuc_vu"] = cv_new
            if cq_new:
                p["co_quan"] = cq_new
            if hist_new:
                p["danh_sach_chuc_vu"] = hist_new
            p["hien_thi"] = p["name"] + (f" · {p['chuc_vu']}" if p.get("chuc_vu") else "")

            if is_new:
                enriched_news += 1
            else:
                updated_existing += 1

            proc_rows.append({
                "person_id": pid,
                "name": p["name"],
                "wiki_title": title,
                "wikidata": page.get("wikidata", ""),
                "wiki_url": wiki_url,
                "wiki_revid": page.get("revid", ""),
                "wiki_updated_at": page.get("timestamp", ""),
                "birth_year": p.get("birth_year", ""),
                "birth_place": p.get("birth_place", ""),
                "hometown": p.get("hometown", ""),
                "latest_chuc_vu": cv_new or p.get("chuc_vu", ""),
                "latest_co_quan": cq_new or p.get("co_quan", ""),
                "num_positions_wiki": len(parsed["positions"]) if parsed else 0,
                "status": p.get("status", ""),
                "wiki_summary": summary,
            })

    # Lưu bảng tổng hợp Wikipedia mới nhất
    proc_fields = [
        "person_id", "name", "wiki_title", "wikidata", "wiki_url", "wiki_revid", "wiki_updated_at",
        "birth_year", "birth_place", "hometown", "latest_chuc_vu", "latest_co_quan",
        "num_positions_wiki", "status", "wiki_summary",
    ]
    with PROC_OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=proc_fields)
        w.writeheader()
        w.writerows(proc_rows)

    # Ghi đè nodes_person.csv đã làm giàu mới nhất
    person_fields = [
        "id", "name", "hien_thi", "chuc_vu", "co_quan", "tinh_thanh", "danh_sach_chuc_vu",
        "wiki_title", "wikidata", "wiki_url", "wiki_summary", "wiki_updated_at",
        "birth_year", "hometown", "birth_place", "status", "source",
        "news_article_count", "verification_status",
    ]
    with PERSON_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=person_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(persons)

    elapsed = time.time() - t0
    print(f"\n[5/5] HOÀN TẤT CRAWL WIKIPEDIA MỚI NHẤT trong {elapsed:.1f}s!")
    print(f"  - Tổng số chính trị gia kiểm tra : {len(persons)}")
    print(f"  - Cập nhật mới từ Wiki có sẵn    : {updated_existing}")
    print(f"  - Tìm thấy & xác thực mới từ Wiki: {enriched_news}")
    print(f"  - Tổng có dữ liệu Wiki mới nhất  : {len(proc_rows)} ({100*len(proc_rows)/len(persons):.1f}%)")
    print(f"  - Bóc tách thành công Infobox    : {parsed_infobox_cnt}")
    print(f"  - File thô JSONL : {RAW_OUT}")
    print(f"  - File bảng CSV  : {PROC_OUT}")
    print(f"  - Đã cập nhật    : {PERSON_CSV}")


if __name__ == "__main__":
    main()
