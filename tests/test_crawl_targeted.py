from datetime import date
from types import SimpleNamespace

from crawler import crawl_targeted as crawler


def test_rss_includes_body_only_matches_and_uses_candidate_budget(monkeypatch):
    items = "".join(
        f'<item><title>Hội nghị tổng kết</title><link>https://nhandan.vn/bai-{i}</link>'
        '<source url="https://nhandan.vn/">Nhân Dân</source></item>' for i in range(21)
    )
    response = SimpleNamespace(content=f"<rss><channel>{items}</channel></rss>".encode())
    monkeypatch.setattr(crawler, "_get", lambda *_args, **_kwargs: response)
    stats = crawler.Counter()

    hits = crawler.discover_google('"Nguyễn Văn A"', 1, stats)

    assert len(hits) == 20
    assert stats["rss_items"] == 21
    assert stats["rss_candidate_limit"] == 1


def test_coverage_rss_budget_can_pass_urls_already_in_corpus(monkeypatch):
    items = "".join(
        f'<item><title>Hội nghị tổng kết</title><link>https://nhandan.vn/bai-{i}</link>'
        '<source url="https://nhandan.vn/">Nhân Dân</source></item>' for i in range(4)
    )
    response = SimpleNamespace(content=f"<rss><channel>{items}</channel></rss>".encode())
    monkeypatch.setattr(crawler, "_get", lambda *_args, **_kwargs: response)
    stats = crawler.Counter()
    seen = {"https://nhandan.vn/bai-0", "https://nhandan.vn/bai-1"}

    hits = crawler.discover_google('"Nguyễn Văn A"', 1, stats, max_results=1, existing_urls=seen)

    assert [hit["url"] for hit in hits] == ["https://nhandan.vn/bai-2"]
    assert stats["already_in_raw"] == 2


def test_article_checks_all_discovered_targets_against_full_text(monkeypatch):
    data = {"title": "Hội nghị tổng kết", "date": "2026-06-01",
            "text": "Đại biểu Nguyễn Văn A của Ủy ban Tư pháp tham dự hội nghị. " * 10}
    monkeypatch.setattr(crawler, "_robots_allowed", lambda _url: True)
    monkeypatch.setattr(crawler, "_get", lambda _url: SimpleNamespace(text="html"))
    monkeypatch.setattr(crawler.trafilatura, "bare_extraction",
                        lambda *_args, **_kwargs: SimpleNamespace(as_dict=lambda: data))
    item = {
        "url": "https://nhandan.vn/bai-1",
        "backend": "google_news_rss",
        "targets": {
            "per:b": {"target_id": "per:b", "target_name": "Lê Văn B", "target_type": "Person"},
            "per:a": {"target_id": "per:a", "target_name": "Nguyễn Văn A", "target_type": "Person",
                      "target_context": "Ủy ban Tư pháp"},
        },
    }

    article, status = crawler._extract_article(item, date(2022, 1, 1), date(2026, 12, 9))

    assert status == "context"
    assert article["target_id"] == "per:a"


def test_coverage_requires_context_in_same_clause_and_full_name():
    target = {"target_name": "Nguyễn Khánh", "target_type": "Person", "nearby_orgs": ["Công ty Việt Nguyên"]}

    def match(text):
        return crawler._target_match(target, crawler._search_text(text), text)

    assert match("Ông Nguyễn Khánh, Giám đốc Công ty Việt Nguyên, dự hội nghị.") == "context"
    assert match("Bà Nguyễn Khánh Vân, Giám đốc Công ty Việt Nguyên, dự hội nghị.") == "name_only"
    assert match("Ông Nguyễn Khánh dự hội nghị; Công ty Việt Nguyên là nhà tài trợ.") == "name_only"


def test_partner_coverage_counts_multiple_labels_and_directions_once():
    from crawler import person_coverage

    people = [{"id": pid} for pid in ("a", "b", "c")]
    edges = [{"src": "a", "dst": "b", "rel": "CHI_DAO"},
             {"src": "b", "dst": "a", "rel": "THAM_DU_CUNG"},
             {"src": "b", "dst": "c", "rel": "CAP_PHO"}]
    partners, events = person_coverage._partners(people, edges)
    assert partners == {"a": {"b"}, "b": {"a", "c"}, "c": {"b"}}
    assert events == {"a": {"b"}, "b": {"a"}, "c": set()}


def test_prepare_window_selection_rotation_and_post_merger_org_replacement(tmp_path, monkeypatch):
    import json
    from crawler import person_coverage

    root = tmp_path
    graph = root / "data" / "processed" / "graph"
    processed = root / "data" / "processed"
    interim = root / "data" / "interim"
    audit = root / "data" / "eval"
    for d in (graph, processed, interim, audit):
        d.mkdir(parents=True, exist_ok=True)

    # Corpus: 2022-H1 ít bài nhất (1), 2022-H2 (2), 2025-H2 (5), 2026-H1 (10)
    docs = (
        [{"doc_id": "d1", "date": "2022-03-01"}] * 1
        + [{"doc_id": "d2", "date": "2022-09-01"}] * 2
        + [{"doc_id": "d3", "date": "2025-09-01"}] * 5
        + [{"doc_id": "d4", "date": "2026-02-01"}] * 10
    )
    (interim / "news_docs.jsonl").write_text(
        "\n".join(json.dumps(d) for d in docs) + "\n", encoding="utf-8"
    )

    # Graph & processed CSVs
    (graph / "nodes_person.csv").write_text(
        "id,name,verification_status,wiki_title,co_quan,news_article_count\n"
        "per:p1,Nguyễn Văn A,needs_review,,,3\n",
        encoding="utf-8",
    )
    (graph / "edges.csv").write_text("src,dst,rel\n", encoding="utf-8")
    (processed / "nodes_org.csv").write_text("id,name\n", encoding="utf-8")
    (processed / "nodes_org_news.csv").write_text("id,name\n", encoding="utf-8")
    (processed / "nodes_person.csv").write_text("id,name,wiki_title\n", encoding="utf-8")
    (processed / "edges_wiki.csv").write_text("src,dst,rel,role,start,end,current\n", encoding="utf-8")
    (processed / "edges_news.csv").write_text("src,dst,rel,role,start,end,current\n", encoding="utf-8")
    # p1 đã có bài ở 2022-H1 và 2026-H1, nhưng chưa có ở 2022-H2 (corpus=2) và 2025-H2 (corpus=5)
    (processed / "person_mentions_news.csv").write_text(
        "person_id,name,url,date,evidence\n"
        "per:p1,Nguyễn Văn A,https://nhandan.vn/a1,2022-04-01,Ông Nguyễn Văn A phát biểu.\n"
        "per:p1,Nguyễn Văn A,https://nhandan.vn/a2,2026-03-01,Ông Nguyễn Văn A phát biểu.\n",
        encoding="utf-8",
    )
    (audit / "entity_resolution_audit.csv").write_text("from_id,to_id,action\n", encoding="utf-8")
    (audit / "person_identity_sample_review.csv").write_text("person_id,source_url,review_action\n", encoding="utf-8")

    triage_rows = [{
        "person_id": "per:p1", "name": "Nguyễn Văn A", "verification_status": "needs_review",
        "scope": "public", "decision": "crawl_with_org_context", "level": "tinh",
        "role": "Phó Giám đốc", "organization": "Sở Nông nghiệp và Môi trường Vĩnh Long",
        "province": "Vĩnh Long", "rank": "", "article_urls": 2, "publisher_hosts": 1,
        "same_name_linked_ids": "", "merge_target_ids": "", "all_roles": "", "all_orgs": "", "example_evidence": "",
    }]
    monkeypatch.setattr(crawler, "ROOT", root)
    monkeypatch.setattr(crawler, "GRAPH", graph)
    monkeypatch.setattr(crawler, "PROCESSED", processed)
    monkeypatch.setattr(person_coverage, "AUDIT", audit)
    monkeypatch.setattr(person_coverage.identity_triage, "triage", lambda _people: triage_rows)
    monkeypatch.setattr(person_coverage.identity_triage, "write", lambda *_a, **_kw: None)
    # Chỉ xét 4 cửa sổ để kiểm thử gọn
    windows = [
        ("2022-H1", "2022-01-01", "2022-07-01"),
        ("2022-H2", "2022-07-01", "2023-01-01"),
        ("2025-H2", "2025-07-01", "2026-01-01"),
        ("2026-H1", "2026-01-01", "2026-07-01"),
    ]
    monkeypatch.setattr(person_coverage, "_half_year_windows", lambda today=None, start_year=2022: windows)

    history = tmp_path / "attempts.jsonl"
    # Lịch sử cũ không có trường "window" -> coi là cửa sổ mới nhất (2026-H1)
    history.write_text(json.dumps({"entity_id": "per:p1", "query": "old"}) + "\n", encoding="utf-8")

    # Lần 1: chọn 2022-H2 (0 bài của p1, corpus=2 < 5). Trước 2025-07-01 -> thay cơ quan sau sáp nhập bằng tỉnh!
    out1 = tmp_path / "out1"
    rows1 = person_coverage.prepare(out1, goal=5, batch_size=10, history=history, today=date(2026, 6, 1))
    assert len(rows1) == 1
    assert rows1[0]["window"] == "2022-H2"
    assert "after:2022-07-01 before:2023-01-01" in rows1[0]["query"]
    assert '"Vĩnh Long"' in rows1[0]["query"]
    assert "Nông nghiệp và Môi trường" not in rows1[0]["query"]
    assert rows1[0]["nearby_orgs"] == ["Vĩnh Long"]

    # Ghi nhận đã thử 2022-H2 -> lần 2 xoay sang 2025-H2 (0 bài của p1, sau 2025-07-01 -> giữ tên cơ quan!)
    with history.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"entity_id": "per:p1", "window": "2022-H2"}) + "\n")
    out2 = tmp_path / "out2"
    rows2 = person_coverage.prepare(out2, goal=5, batch_size=10, history=history, today=date(2026, 6, 1))
    assert rows2[0]["window"] == "2025-H2"
    assert "after:2025-07-01 before:2026-01-01" in rows2[0]["query"]
    assert "Sở Nông nghiệp và Môi trường" in rows2[0]["query"]
    assert any("Sở Nông nghiệp và Môi trường" in o for o in rows2[0]["nearby_orgs"])

    # Ghi nhận đã thử 2025-H2 -> lần 3 chọn 2022-H1 (1 bài của p1, chưa thử; không chọn 2026-H1 vì lịch sử cũ tính vào 2026-H1)
    with history.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"entity_id": "per:p1", "window": "2025-H2"}) + "\n")
    out3 = tmp_path / "out3"
    rows3 = person_coverage.prepare(out3, goal=5, batch_size=10, history=history, today=date(2026, 6, 1))
    assert rows3[0]["window"] == "2022-H1"
