"""Rà soát hồ sơ và lập kế hoạch crawl theo số đối tác khác nhau."""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crawler import crawl_targeted as news
from crawler import identity_triage

sys.path.insert(0, str(news.ROOT / "extraction"))
from ner_link import RANK_HON_END_RE, TITLE_ANY_RE, TITLE_END_RE, TITLE_START_RE  # noqa: E402

AUDIT = news.ROOT / "data" / "eval"
WORK = news.ROOT / "data" / "interim" / "person_coverage"
GOAL = 5
ACTIVITY_TERMS = ("cùng dự", "tham dự", "chủ trì", "làm việc", "phối hợp", "bổ nhiệm", "tiếp đoàn")
TRIAGE_LANES = {"crawl_with_org_context": "identity", "crawl_with_rank_context": "identity",
                "crawl_with_title_context": "identity_candidate"}
IN_SCOPE_DECISIONS = set(TRIAGE_LANES) | {"check_homonym", "merge_candidate"}
GENERIC_ORGS = {"quốc hội", "chính phủ", "ban bí thư", "bộ chính trị", "ban chấp hành trung ương đảng",
                "chủ tịch nước", "hội đồng thành viên", "hội đồng quản trị", "văn phòng chính phủ"}
MERGER_EFFECTIVE_DATE = "2025-07-01"


def _load_post_merger_keywords() -> tuple[str, ...]:
    path = news.ROOT / "config" / "org_mergers_2025.json"
    keywords = {"đặc khu"}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data.get("mergers", []):
            new_name = news._search_text(item.get("new", ""))
            if not new_name:
                continue
            keywords.add(new_name)
            if new_name.startswith("bộ "):
                keywords.add("sở " + new_name[3:])
            if new_name.endswith(" trung ương"):
                keywords.add(new_name[:-11].strip())
    return tuple(sorted(keywords))


POST_MERGER_ORG_KEYWORDS = _load_post_merger_keywords()


def _is_post_merger_org(org: str) -> bool:
    norm = news._search_text(org)
    return bool(norm) and any(kw in norm for kw in POST_MERGER_ORG_KEYWORDS)


def _half_year_windows(today: date | None = None, start_year: int = 2022) -> list[tuple[str, str, str]]:
    today = today or date.today()
    end_half = 1 if today.month <= 6 else 2
    windows = []
    for year in range(start_year, today.year + 1):
        for half in (1, 2):
            if year == today.year and half > end_half:
                break
            if half == 1:
                windows.append((f"{year}-H1", f"{year}-01-01", f"{year}-07-01"))
            else:
                windows.append((f"{year}-H2", f"{year}-07-01", f"{year + 1}-01-01"))
    return windows


def _date_to_half_year(iso: str) -> str:
    if not iso or len(iso) < 7 or not (iso[:4].isdigit() and iso[5:7].isdigit()):
        return ""
    month = int(iso[5:7])
    if not 1 <= month <= 12:
        return ""
    return f"{iso[:4]}-H{1 if month <= 6 else 2}"


def _pick_window(
    windows: list[tuple[str, str, str]],
    tried_windows: Counter,
    person_counts: Counter,
    corpus_counts: Counter,
) -> tuple[str, str, str]:
    return min(
        windows,
        key=lambda w: (tried_windows[w[0]], person_counts[w[0]], corpus_counts[w[0]], w[0]),
    )


def _jsonl(path: Path):
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(item, dict):
                    yield item


def _partners(people: list[dict], edges: list[dict]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    all_partners = {p["id"]: set() for p in people}
    event_partners = {p["id"]: set() for p in people}
    for e in edges:
        a, b = e["src"], e["dst"]
        if a == b or a not in all_partners or b not in all_partners:
            continue
        all_partners[a].add(b)
        all_partners[b].add(a)
        if e["rel"] in news.EVENT_RELS:
            event_partners[a].add(b)
            event_partners[b].add(a)
    return all_partners, event_partners


def snapshot(graph=None, goal=GOAL, triage: dict[str, dict] | None = None) -> dict:
    graph = graph or news.GRAPH
    people = news.read_csv(graph / "nodes_person.csv")
    triage = triage if triage is not None else identity_triage.load()
    edges = news.read_csv(graph / "edges.csv")
    if not people:
        raise ValueError(f"Thiếu danh sách đỉnh cá nhân trong {graph}")
    partners, events = _partners(people, edges)
    group_stats = {}
    for label, group in (
        ("all", people),
        ("supported", [p for p in people if p.get("verification_status") in {"linked", "corroborated"}]),
        ("needs_review", [p for p in people if p.get("verification_status") == "needs_review"]),
        ("wiki", [p for p in people if p.get("wiki_title")]),
        ("in_scope", [p for p in people if p.get("verification_status") == "linked"
                      or triage.get(p["id"], {}).get("decision") in IN_SCOPE_DECISIONS]),
    ):
        ds = [len(partners[p["id"]]) for p in group]
        es = [len(events[p["id"]]) for p in group]
        group_stats[label] = {
            "people": len(ds), "average_partners": round(statistics.mean(ds), 3) if ds else 0,
            "median_partners": statistics.median(ds) if ds else 0, "without_partners": ds.count(0),
            "at_goal": sum(n >= goal for n in ds), "remaining_partner_slots": sum(max(0, goal - n) for n in ds),
            "event_partners_under_five": sum(n < 5 for n in es),
            "without_event_partners": es.count(0), "event_partners_at_goal": sum(n >= goal for n in es),
        }
    return {"goal_partners": goal, "edge_rows": len(edges),
            "unique_person_pairs": sum(map(len, partners.values())) // 2, "groups": group_stats}


def _clues_for_mention(name: str, evidence: str, org_pattern: re.Pattern) -> tuple[str, list[str], bool]:
    prefix_match = False
    for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", evidence, re.I):
        before = re.split(r"[;!?]|\.\s", evidence[max(0, match.start() - 125):match.start()])[-1]
        after = re.split(r"[;!?]|\.\s", evidence[match.end():match.end() + 125], maxsplit=1)[0]
        if news._name_continues(after):
            prefix_match = True
            continue
        post = re.sub(r"^[ (,–—-]*(?:cựu\s+|nguyên\s+)?", "", after, flags=re.I)
        title = TITLE_START_RE.match(post)
        if title:
            org = org_pattern.match(post[title.end():].lstrip(" ,–—-"))
            if org:
                return title["t"], [org.group()], prefix_match
        for org in org_pattern.finditer(before):
            if not re.fullmatch(r"[ ,–—-]*(?:(?:ông|bà|đồng chí)\s+)?", before[org.end():], re.I):
                continue
            prior_titles = list(TITLE_ANY_RE.finditer(before[:org.start()]))
            if prior_titles and not before[prior_titles[-1].end():org.start()].strip(" ,–—-"):
                return prior_titles[-1]["t"], [org.group()], prefix_match
        title = title or TITLE_END_RE.search(before) or RANK_HON_END_RE.search(before)
        if title and title["t"].casefold() not in {"ông", "bà", "đồng chí", "các đồng chí"}:
            return title["t"], [], prefix_match
    return "", [], prefix_match


def identity_review(people: list[dict], org_names: list[str]) -> list[dict]:
    pending = {p["id"]: p for p in people if p.get("verification_status") == "needs_review"}
    remaps = {r["from_id"]: r["to_id"] for r in news.read_csv(AUDIT / "entity_resolution_audit.csv")
              if r["action"] == "MERGED"}
    mentions = defaultdict(list)
    for r in news.read_csv(news.PROCESSED / "person_mentions_news.csv"):
        pid = remaps.get(r["person_id"], r["person_id"])
        if pid in pending:
            mentions[pid].append(r)
    names = defaultdict(list)
    wiki = defaultdict(list)
    sampled = {r["person_id"]: r for r in news.read_csv(AUDIT / "person_identity_sample_review.csv")}
    review_candidates = defaultdict(list)
    for item in _jsonl(news.RAW / "targeted_news_partner_gap.jsonl"):
        if item.get("target_match") == "name_only" and item.get("target_id") in pending and item.get("url"):
            review_candidates[item["target_id"]].append(item["url"])
    for row in people:
        names[news._search_text(row["name"])].append(row["id"])
    for row in news.read_csv(news.PROCESSED / "nodes_person.csv"):
        if row.get("wiki_title"):
            wiki[news._search_text(row["name"])].append(row["wiki_title"])
    terms = sorted({n for n in org_names if len(n) >= 10 and news._search_text(n) not in GENERIC_ORGS},
                   key=lambda n: (-len(n), n))
    org_pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)" if terms else r"(?!)", re.I)

    results = []
    for pid, p in pending.items():
        key = news._search_text(p["name"])
        urls, hosts, passages = set(), set(), set()
        titles, orgs = Counter(), Counter()
        partial_names = 0
        examples = []
        for m in sorted(mentions[pid], key=lambda r: r["date"], reverse=True):
            url, evidence = m["url"], m["evidence"]
            host = (urlsplit(url).hostname or "").removeprefix("www.").removeprefix("m.")
            if url:
                urls.add(url)
            if host:
                hosts.add(host)
            if evidence:
                passages.add(re.sub(r"\W+", " ", news._search_text(evidence)).strip())
            role, clues, partial = _clues_for_mention(m["name"], evidence, org_pattern) if m["name"] else ("", [], False)
            partial_names += int(partial)
            if role:
                titles[role] += 1
                orgs.update(dict.fromkeys(clues).keys())
            if evidence and len(examples) < 4:
                examples.append((len(clues), url, evidence))
        related_ids = [x for x in names[key] if x != pid]
        wiki_names = list(dict.fromkeys(wiki[key]))
        checked = sampled.get(pid, {})
        if checked.get("source_url") not in urls:
            checked = {}
        independent = min(len(hosts), len(passages))
        if checked.get("review_action") == "use_affiliation" and checked.get("organization"):
            orgs[checked["organization"]] = len(urls) + 1
            decision = "crawl_with_org_context"
        elif checked:
            decision = checked["review_action"]
        elif related_ids or wiki_names:
            decision = "check_homonym"
        elif partial_names:
            decision = "check_name_span"
        elif orgs:
            decision = "crawl_with_org_context"
        elif independent < 2:
            decision = "needs_independent_source"
        else:
            decision = "needs_title_or_org_confirmation"
        results.append({
            "person_id": pid, "name": p["name"], "review_action": decision,
            "article_urls": len(urls), "publisher_hosts": len(hosts), "evidence_passages": len(passages),
            "possible_partial_name_mentions": partial_names,
            "titles": " | ".join(t for t, _ in titles.most_common(4)),
            "orgs": " | ".join(t for t, _ in orgs.most_common(4)),
            "same_name_person_ids": " | ".join(related_ids),
            "wiki_name_candidates": " | ".join(wiki_names),
            "sample_review_note": checked.get("assessment", ""),
            "sample_review_source": checked.get("source_url", ""),
            "source_urls": " | ".join(sorted(urls)),
            "crawl_candidates_needing_confirmation": " | ".join(dict.fromkeys(review_candidates[pid])),
            "example_evidence": " | ".join(f"{url} :: {text}" for _, url, text in sorted(examples, reverse=True)[:2]),
        })
    return sorted(results, key=lambda r: (r["review_action"], r["name"], r["person_id"]))


def prepare(output: Path, *, goal=GOAL, batch_size=40, history=WORK / "attempts.jsonl",
            today: date | None = None) -> list[dict]:
    people = news.read_csv(news.GRAPH / "nodes_person.csv")
    edges = news.read_csv(news.GRAPH / "edges.csv")
    partners, event_partners = _partners(people, edges)
    orgs = {r["id"]: r for f in ("nodes_org.csv", "nodes_org_news.csv") for r in news.read_csv(news.PROCESSED / f)}
    contexts = news._person_context(news.read_csv(news.PROCESSED / "edges_wiki.csv") +
                                   news.read_csv(news.PROCESSED / "edges_news.csv"), orgs)
    review = identity_review(people, [o["name"] for o in orgs.values()])
    review_by_id = {r["person_id"]: r for r in review}
    triage_rows = identity_triage.triage(people)
    triage = {r["person_id"]: r for r in triage_rows}

    windows = _half_year_windows(today=today)
    latest_window = windows[-1][0]
    tried = Counter()
    tried_windows: dict[str, Counter] = defaultdict(Counter)
    for r in _jsonl(history):
        eid = r.get("entity_id")
        if eid:
            tried[eid] += 1
            tried_windows[eid][r.get("window") or latest_window] += 1

    remaps = {r["from_id"]: r["to_id"] for r in news.read_csv(AUDIT / "entity_resolution_audit.csv")
              if r["action"] == "MERGED"}
    person_window_urls: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for m in news.read_csv(news.PROCESSED / "person_mentions_news.csv"):
        hy = _date_to_half_year(m.get("date", ""))
        if not hy:
            continue
        pid = remaps.get(m["person_id"], m["person_id"])
        person_window_urls[pid][hy].add(m.get("url") or m.get("doc_id") or "")
    person_window_counts: dict[str, Counter] = {
        pid: Counter({hy: len(urls) for hy, urls in by_hy.items()})
        for pid, by_hy in person_window_urls.items()
    }
    corpus_window_counts: Counter = Counter()
    for doc in _jsonl(news.ROOT / "data" / "interim" / "news_docs.jsonl"):
        hy = _date_to_half_year(doc.get("date", ""))
        if hy:
            corpus_window_counts[hy] += 1

    queues = defaultdict(list)
    for p in people:
        pid = p["id"]
        degree = len(partners[pid])
        if degree >= goal or not p.get("news_article_count") or int(p["news_article_count"]) < 1:
            continue
        tries = tried[pid]
        offset = sum(pid.encode("utf-8")) % 3
        term = ACTIVITY_TERMS[(tries + offset) % len(ACTIVITY_TERMS)]
        win_label, win_start, win_end = _pick_window(
            windows, tried_windows[pid], person_window_counts.get(pid, Counter()), corpus_window_counts
        )
        window_filter = f" after:{win_start} before:{win_end}"
        checked = triage.get(pid)
        if checked:
            lane = TRIAGE_LANES.get(checked["decision"])
            if not lane:
                continue  # ngoài phạm vi, chờ hợp nhất/đối chiếu trùng tên, hoặc chưa có ngữ cảnh
            org, rank, role = checked["organization"], checked["rank"], checked["role"].split(" (")[0]
            province = (checked.get("province") or "").strip()
            short_org = " ".join(org.split()[:7])
            replace_with_province = (
                lane == "identity"
                and win_start < MERGER_EFFECTIVE_DATE
                and bool(province)
                and _is_post_merger_org(org)
            )
            if checked["decision"] == "crawl_with_rank_context":
                anchor = f'"{rank} {p["name"]}"'
                clues = [rank] + ([province] if replace_with_province else ([short_org] if short_org else []))
            elif checked["decision"] == "crawl_with_org_context":
                if replace_with_province:
                    anchor = f'"{p["name"]}" "{province}"'
                    clues = [province]
                else:
                    anchor = f'"{p["name"]}" "{short_org}"'
                    clues = [short_org, org] + ([province] if province else [])
            else:
                anchor = f'"{p["name"]}" "{role}"'
                clues = [role]
            query = anchor if tries == 0 else f'{anchor} "{term}"'
            clues = list(dict.fromkeys(c for c in clues if c and len(c) >= 4))
        else:
            prior_context = contexts.get(pid, ([], 0, False))[0]
            org_clues = [p.get("co_quan", "")] + [ctx.split(" · ")[-1] for ctx in prior_context]
            clues = list(dict.fromkeys(o for o in org_clues
                                       if len(o) >= 10 and news._search_text(o) not in GENERIC_ORGS))
            if not clues:
                continue
            lane = "relationship"
            query = f'"{p["name"]}" "{term}"'
        queues[lane].append({
            "entity_id": pid, "entity_type": "Person", "name": p["name"], "kind": "event",
            "lane": lane, "triage_decision": checked["decision"] if checked else "",
            "window": win_label,
            "query": query + window_filter, "nearby_orgs": clues,
            "context": " · ".join(clues), "attempts": tries, "degree": degree,
            "event_partners": len(event_partners[pid]), "missing_partners": goal - degree,
            "article_count": int(p["news_article_count"]),
        })
    for queue in queues.values():
        queue.sort(key=lambda r: (r["attempts"], r["degree"], -min(r["article_count"], 15), r["name"], r["entity_id"]))
    relationship_limit = (3 * batch_size + 3) // 4
    isolated = [r for r in queues["relationship"] if r["degree"] == 0]
    connected = sorted((r for r in queues["relationship"] if r["degree"] > 0),
                       key=lambda r: (r["attempts"], r["missing_partners"], -r["event_partners"], r["name"], r["entity_id"]))
    relationships = isolated[:(relationship_limit + 2) // 3]
    relationships += connected[:relationship_limit - len(relationships)]
    selected_relationship_ids = {r["entity_id"] for r in relationships}
    relationship_reserve = [r for r in queues["relationship"] if r["entity_id"] not in selected_relationship_ids]
    spare = relationship_reserve[:relationship_limit - len(relationships)]
    relationships += spare
    candidates = queues["identity_candidate"][:min(batch_size - len(relationships), batch_size // 10)]
    identities = queues["identity"][:batch_size - len(relationships) - len(candidates)]
    selected = relationships + identities + candidates
    remaining = (relationship_reserve[len(spare):] + queues["identity"][len(identities):]
                 + queues["identity_candidate"][len(candidates):])
    selected.extend(remaining[:batch_size - len(selected)])
    output.mkdir(parents=True, exist_ok=True)
    with (output / "plan.jsonl").open("w", encoding="utf-8") as stream:
        for row in selected:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    if review:
        with (output / "person_identity_review.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(review[0]))
            writer.writeheader()
            writer.writerows(review)
    identity_triage.write(triage_rows)
    identity_triage.write(triage_rows, output / "needs_review_triage.csv", None)
    with (output / "person_partner_coverage.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["person_id", "name", "verification_status", "wiki_title",
                         "distinct_partners", "event_partners", "missing_to_goal", "review_action", "triage_decision"])
        for p in sorted(people, key=lambda row: (len(partners[row["id"]]), row["name"], row["id"])):
            pid = p["id"]
            degree = len(partners[pid])
            writer.writerow([pid, p["name"], p.get("verification_status", ""), p.get("wiki_title", ""),
                             degree, len(event_partners[pid]), max(0, goal - degree),
                             review_by_id.get(pid, {}).get("review_action", ""),
                             triage.get(pid, {}).get("decision", "")])
    summary = snapshot(goal=goal, triage=triage)
    summary["review_actions"] = dict(Counter(r["review_action"] for r in review))
    summary["triage_decisions"] = dict(Counter(r["decision"] for r in triage_rows))
    summary["eligible_for_contextual_crawl"] = {k: len(v) for k, v in queues.items()}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rà soát {len(review):,} hồ sơ, lập {len(selected)} truy vấn cho mục tiêu {goal} đối tác/người.", flush=True)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goal", type=int, default=GOAL)
    parser.add_argument("--batch-size", type=int, default=40)
    parser.add_argument("--output", type=Path, default=WORK / "audit")
    args = parser.parse_args()
    if args.goal < 1 or args.batch_size < 0:
        parser.error("--goal phải dương và --batch-size phải không âm")
    prepare(args.output, goal=args.goal, batch_size=args.batch_size)


if __name__ == "__main__":
    main()
