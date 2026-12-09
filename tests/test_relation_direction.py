"""Kiểm thử schema hướng quan hệ, chuẩn hóa cặp đối xứng và clique THAM_DU_CUNG."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extraction"))
sys.path.insert(0, str(ROOT / "graph"))

from build_graph import EDGE_GROUP_MAP  # noqa: E402
from event_identity import assertion_id  # noqa: E402
from ner_link import Mention  # noqa: E402
from relation_schema import REL_SCHEMA, canonical_pair, is_symmetric  # noqa: E402
import relations  # noqa: E402


def test_schema_covers_all_graph_relations():
    assert set(EDGE_GROUP_MAP.keys()).issubset(set(REL_SCHEMA.keys()))
    assert "CUNG_SU_KIEN_BAO" not in REL_SCHEMA
    for rel in ("PHOI_HOP", "THAM_DU_CUNG", "CUNG_CHUC_VU", "CUNG_CO_QUAN", "CUNG_DIA_PHUONG",
                "DONG_HUONG", "LAM_VIEC_VOI", "TIEP_GAP_MAT"):
        assert is_symmetric(rel)
    for rel in ("CHI_DAO", "CHU_TRI", "BO_NHIEM", "DIEU_DONG", "MIEN_NHIEM", "KY_LUAT", "KIEM_TRA", "THANH_TRA",
                "BAO_CAO_DE_XUAT", "LANH_DAO_TRUC_TIEP", "KE_NHIEM", "CAP_PHO"):
        assert not is_symmetric(rel)


def test_graph_keeps_people_with_no_extracted_relationship(monkeypatch, tmp_path):
    import csv

    import build_graph

    observed = {
        "nodes_person.csv": [{"id": "per:a", "name": "Nguyễn Văn An", "wiki_title": "Nguyễn Văn An"}],
        "nodes_person_news.csv": [{"id": "per:b", "name": "Trần Văn Bình"}],
        "person_mentions_news.csv": [{"person_id": "per:a"}, {"person_id": "per:b"}],
    }
    monkeypatch.setattr(build_graph, "ROOT", tmp_path)
    monkeypatch.setattr(build_graph, "OUT", tmp_path / "graph")
    monkeypatch.setattr(build_graph, "read", lambda name: observed.get(name, []))

    build_graph.main(min_people=1)

    with (build_graph.OUT / "nodes_person.csv").open(encoding="utf-8", newline="") as f:
        exported = {row["id"]: row["verification_status"] for row in csv.DictReader(f)}
    with (build_graph.OUT / "edges.csv").open(encoding="utf-8", newline="") as f:
        assert not list(csv.DictReader(f))
    assert exported == {"per:a": "linked", "per:b": "needs_review"}
    with pytest.raises(ValueError, match="cần ít nhất 2"):
        build_graph.main(min_people=2)
    with (build_graph.OUT / "nodes_person.csv").open(encoding="utf-8", newline="") as f:
        assert {row["id"] for row in csv.DictReader(f)} == set(exported)


def test_corroboration_requires_distinct_sources_and_evidence():
    from build_graph import corroborated_people

    first = {"person_id": "per:a", "name": "Nguyễn Văn An",
             "url": "https://nhandan.vn/1", "evidence": "Giám đốc Nguyễn Văn An phát biểu."}
    syndication = dict(first, url="https://baotintuc.vn/2")
    second = dict(syndication, evidence="Nguyễn Văn An, Giám đốc Sở Nội vụ, dự hội nghị.")

    assert not corroborated_people([first, syndication], {}, {"per:a"})
    assert corroborated_people([first, second], {}, {"per:a"}) == {"per:a"}


def test_gazetteer_prefix_does_not_shorten_a_full_person_name():
    from ner_link import Linker

    linker = Linker()
    linker.per_lookup.update({"Nguyễn Khánh": {"per:short"}, "Phạm Minh Chính": {"per:leader"}})
    variants = [
        ("Bà Nguyễn Khánh Vân phát biểu.", "Nguyễn Khánh Vân"),
        ("Ông Phạm Minh Chính Chủ tịch hội đồng phát biểu.", "Phạm Minh Chính"),
    ]
    for text, name in variants:
        assert linker.find_persons_raw(text, [])[0][2] == name


def test_mention_evidence_retains_name_late_in_long_article_sentence():
    sentence = "Danh sách khách mời, " * 40 + "ông Lại Văn Bình, Chủ tịch huyện."
    evidence = relations.person_evidence(sentence, sentence.index("Lại Văn Bình"))
    assert len(evidence) <= 500
    assert "Lại Văn Bình, Chủ tịch huyện" in evidence


def test_canonical_pair():
    assert canonical_pair("PHOI_HOP", "per:z", "per:a") == ("per:a", "per:z", True)
    assert canonical_pair("PHOI_HOP", "per:a", "per:z") == ("per:a", "per:z", False)
    assert canonical_pair("THAM_DU_CUNG", "per:c", "per:b") == ("per:b", "per:c", True)
    assert canonical_pair("BO_NHIEM", "per:z", "per:a") == ("per:z", "per:a", False)
    assert canonical_pair("CAP_PHO", "per:z", "per:a") == ("per:z", "per:a", False)


def test_assertion_id_symmetric_vs_directed():
    sym_1 = assertion_id("doc1", 3, "PHOI_HOP", "org:a", "org:b", "phối hợp với")
    sym_2 = assertion_id("doc1", 3, "PHOI_HOP", "org:b", "org:a", "phối hợp với")
    assert sym_1 == sym_2

    dir_1 = assertion_id("doc1", 3, "BO_NHIEM", "org:a", "per:b", "bổ nhiệm")
    dir_2 = assertion_id("doc1", 3, "BO_NHIEM", "per:b", "org:a", "bổ nhiệm")
    assert dir_1 != dir_2


def test_tham_du_cung_emits_clique_pairs():
    sent = "Sáng nay, ông Trần Văn C, bà Nguyễn Thị A và ông Lê Văn B cùng tham dự hội nghị tổng kết."
    mentions = [
        Mention("PER", 14, 24, "Trần Văn C", "per:c"),
        Mention("PER", 29, 41, "Nguyễn Thị A", "per:a"),
        Mention("PER", 49, 57, "Lê Văn B", "per:b"),
    ]
    extracted = [r for r in relations.extract_sentence(sent, mentions) if r["rel"] == "THAM_DU_CUNG"]
    pairs = {frozenset((r["src"], r["dst"])) for r in extracted}
    assert len(extracted) == 3
    assert pairs == {
        frozenset(("per:c", "per:a")),
        frozenset(("per:c", "per:b")),
        frozenset(("per:a", "per:b")),
    }


def test_tham_du_cung_keeps_people_with_their_own_activity():
    from event_extractor import extract_event_arguments

    sent = ("Ông Trần Văn C và bà Nguyễn Thị A tham dự hội nghị tổng kết; "
            "ông Lê Văn B và bà Phạm Thị D tham dự lễ trao giải.")
    names = ["Trần Văn C", "Nguyễn Thị A", "Lê Văn B", "Phạm Thị D"]
    mentions = [Mention("PER", sent.index(name), sent.index(name) + len(name), name, name) for name in names]
    extracted = [r for r in relations.extract_sentence(sent, mentions) if r["rel"] == "THAM_DU_CUNG"]
    assert [(r["src"], r["dst"]) for r in extracted] == [(names[0], names[1]), (names[2], names[3])]
    assert [extract_event_arguments(r["event_clause"], r["rel"], r["trigger"])["action_content"]
            for r in extracted] == ["hội nghị tổng kết", "lễ trao giải"]


def test_relations_main_canonicalizes_symmetric_output():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        interim, processed, evaluation = (root / x for x in ("interim", "processed", "eval"))
        for d in (interim, processed, evaluation):
            d.mkdir()
        (interim / "news_docs.jsonl").write_text(json.dumps({
            "doc_id": "d1", "url": "https://example.com/1", "date": "2026-11-10",
            "sents": ["Bộ Tài chính phối hợp với Bộ Công Thương triển khai nhiệm vụ."],
        }, ensure_ascii=False) + "\n", encoding="utf-8")
        with patch.object(relations, "INTERIM", interim), patch.object(relations, "PROC", processed), patch.object(relations, "EVAL", evaluation):
            relations.main()
        csv_txt = (processed / "edges_news.csv").read_text(encoding="utf-8")
        assert "PHOI_HOP" in csv_txt
        import csv
        rows = [r for r in csv.DictReader((processed / "edges_news.csv").open(encoding="utf-8")) if r["rel"] == "PHOI_HOP"]
        assert rows
        for r in rows:
            assert r["src"] <= r["dst"]
