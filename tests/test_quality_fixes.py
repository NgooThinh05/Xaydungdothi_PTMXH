"""Kiểm thử hồi quy cho các lỗi chất lượng đã sửa: ngày sự kiện, lịch sử chức vụ, gán chức danh, tên cộng đồng."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "extraction"))

from event_identity import explicit_event_date  # noqa: E402
from graph.build_graph import consolidate_positions, norm_role, org_key  # noqa: E402
from stats.sna_analysis import infer_community_name, org_sector  # noqa: E402


class EventDateTest(unittest.TestCase):
    def test_skips_anniversary_legal_and_deadline_dates(self):
        self.assertEqual(explicit_event_date("Kỷ niệm 78 năm Ngày truyền thống (19/8/1947 - 19/8/2025) lực lượng.", "THAM_DU_CUNG", "2025-08-19"), "")
        self.assertEqual(explicit_event_date("Theo Nghị định số 54/2014/NĐ-CP ngày 29/5/2014, Bộ trưởng chỉ đạo.", "CHI_DAO", "2026-05-10"), "")
        self.assertEqual(explicit_event_date("Yêu cầu các bộ báo cáo trước ngày 20/8/2024.", "CHI_DAO", "2024-07-01"), "")

    def test_reads_leading_date_and_infers_year(self):
        self.assertEqual(explicit_event_date("Sáng 19/9, Thủ tướng chủ trì hội nghị.", "CHU_TRI", "2026-09-19"), "2026-09-19")
        self.assertEqual(explicit_event_date("Ngày 30/12, Bộ Chính trị điều động ông A.", "DIEU_DONG", "2026-01-03"), "2025-12-30")

    def test_personnel_decision_date_is_kept(self):
        self.assertEqual(
            explicit_event_date("Theo Quyết định số 12/QĐ-TTg ngày 25/2/2025, Thủ tướng bổ nhiệm ông A.", "BO_NHIEM", "2025-02-27"),
            "2025-02-25",
        )


def _pos(src, dst, role, start="", end="", current="", source="wikipedia:X", evidence=""):
    return {"src": src, "src_label": "Person", "rel": "GIU_CHUC_VU", "dst": dst, "dst_label": "Organization",
            "role": role, "start": start, "end": end, "current": current, "source": source, "evidence": evidence}


ORGS = {
    "org:ubnd_hcm": {"name": "Ủy ban nhân dân thành phố Hồ Chí Minh", "province": "Thành phố Hồ Chí Minh"},
    "org:chinh_phu": {"name": "Chính phủ", "province": ""},
    "org:thanh_tra_chinh_phu": {"name": "Thanh tra Chính phủ", "province": ""},
    "org:tinh_uy_son_la": {"name": "Tỉnh ủy Sơn La", "province": "Sơn La"},
}


class PositionHistoryTest(unittest.TestCase):
    def run_cp(self, edges):
        out, stats = consolidate_positions(edges, ORGS, date(2026, 12, 1))
        return [e for e in out if e["rel"] == "GIU_CHUC_VU"], stats

    def test_news_observation_closed_by_successor(self):
        recs, _ = self.run_cp([
            _pos("per:a", "org:ubnd_hcm", "Chủ tịch", "2024-05-04", current="True", source="https://x/1"),
            _pos("per:b", "org:ubnd_hcm", "Chủ tịch", "2025-03-05", current="True"),
        ])
        a = next(r for r in recs if r["src"] == "per:a")
        self.assertEqual((a["end"], a["current"]), ("2025-03-05", "False"))

    def test_news_observation_absorbed_into_wiki_term(self):
        recs, stats = self.run_cp([
            _pos("per:p", "org:chinh_phu", "Tổng Thanh tra", "2021-04-08", "2026-04-08", "False"),
            _pos("per:p", "org:thanh_tra_chinh_phu", "Tổng Thanh tra Chính phủ", "2025-10-28", current="True", source="https://x/2"),
        ])
        self.assertEqual(len(recs), 1)
        self.assertEqual((recs[0]["role"], recs[0]["dst"], recs[0]["end"]), ("Tổng Thanh tra", "org:thanh_tra_chinh_phu", "2026-04-08"))

    def test_same_day_structured_successor_closes_news_observation(self):
        recs, _ = self.run_cp([
            _pos("per:k", "org:tinh_uy_son_la", "Bí thư", "2025-10-15", current="True", source="https://x/3"),
            _pos("per:n", "org:tinh_uy_son_la", "Bí thư", "2025-10-15", current="True"),
        ])
        k = next(r for r in recs if r["src"] == "per:k")
        self.assertEqual(k["current"], "False")

    def test_former_news_mention_is_not_open_ended(self):
        recs, _ = self.run_cp([_pos("per:f", "org:tinh_uy_son_la", "nguyên Bí thư", "2026-01-27", current="False", source="https://x/4")])
        self.assertEqual((recs[0]["start"], recs[0]["end"]), ("", "2026-01-27"))

    def test_historical_mention_after_closed_term_does_not_reopen(self):
        recs, _ = self.run_cp([
            _pos("per:t", "org:ubnd_hcm", "Chủ tịch", "2011-08-03", "2019-11-20", "False"),
            _pos("per:t", "org:ubnd_hcm", "Chủ tịch", "2026-09-25", current="True", source="https://x/5"),
        ])
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["end"], "2019-11-20")

    def test_exit_clause_about_another_person_does_not_close(self):
        edges = [
            _pos("per:h", "org:ubnd_hcm", "Chủ tịch", "2025-06-09", current="True"),
            {"src": "org:x", "src_label": "Organization", "rel": "BO_NHIEM", "dst": "per:h", "dst_label": "Person",
             "date": "2025-06-28", "event_date": "", "evidence": "Thủ tướng phê chuẩn miễn nhiệm chức vụ Chủ tịch UBND thành phố "
             "Hồ Chí Minh đối với ông Trần Văn A và phê chuẩn kết quả bầu ông Lê Văn H giữ chức Chủ tịch UBND thành phố Hồ Chí Minh."},
        ]
        out, _ = consolidate_positions(edges, ORGS, date(2026, 12, 1), {"per:h": "Lê Văn H"})
        h = next(e for e in out if e["rel"] == "GIU_CHUC_VU")
        self.assertEqual(h["current"], "True")

    def test_norm_role_keeps_full_inspector_general_title(self):
        self.assertEqual(norm_role("Tổng Thanh tra Chính phủ", "Thanh tra Chính phủ", "org:thanh_tra_chinh_phu")[0], "Tổng Thanh tra")

    def test_org_key_aliases(self):
        self.assertEqual(org_key("Ủy ban Kinh tế và Tài chính của Quốc hội"), org_key("Ủy ban Kinh tế và Tài chính"))
        self.assertEqual(org_key("Sở Giáo dục và Đào tạo thành phố Hà Nội"), org_key("Sở Giáo dục và Đào tạo Hà Nội"))


class AppositiveRoleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ner_link import Linker
        cls.lk = Linker()

    def roles(self, s):
        from ner_link import DocContext, analyse_sentence
        return {m.text: m.roles for m in analyse_sentence(s, self.lk, DocContext(), doc_date="2026-06-01") if m.kind == "PER"}

    def test_dash_list_assigns_each_title_to_its_own_person(self):
        r = self.roles("Các Tổ phó, gồm: ông Hoàng Vũ Thảnh - Giám đốc Sở Tài chính TPHCM, ông Trương Minh Huy Vũ - "
                       "Giám đốc Sở Văn hóa và Thể thao TPHCM.")
        self.assertIn("org:so_tai_chinh_thanh_pho_ho_chi_minh", [o for _, o in r["Hoàng Vũ Thảnh"]])
        self.assertNotIn("org:so_tai_chinh_thanh_pho_ho_chi_minh", [o for _, o in r["Trương Minh Huy Vũ"]])

    def test_branch_or_subsidiary_not_linked_to_parent(self):
        r = self.roles("Phát biểu khai mạc, ông Võ Minh Tuấn, Giám đốc NHNN Chi nhánh Khu vực 2 cho biết.")
        self.assertEqual(r["Võ Minh Tuấn"], [])

    def test_province_name_before_person_is_not_part_of_name(self):
        r = self.roles("Trước vụ việc trên, Chủ tịch Hà Nội Vũ Đại Thắng giao UBND phường chủ trì kiểm tra.")
        self.assertIn("Vũ Đại Thắng", r)
        self.assertFalse(any(n.startswith("Hà Nội") for n in r))

    def test_title_after_with_phrase_belongs_to_speaker(self):
        r = self.roles("Với ông Lường Đức Thắng, Bí thư Tỉnh ủy Thái Nguyên đề nghị tập trung lãnh đạo, xây dựng phường Sông Công.")
        self.assertEqual(next(iter(r.values())), [])

    def test_city_party_committee_inside_province_not_mapped_to_province(self):
        r = self.roles("Phê chuẩn kết quả bầu đối với ông Dương Tất Thắng, Ủy viên Ban Thường vụ Tỉnh ủy, Bí thư Thành ủy, "
                       "Chủ tịch HĐND thành phố Hà Tĩnh.")
        orgs = [o for _, o in next(iter(r.values()))]
        self.assertNotIn("org:hoi_dong_nhan_dan_tinh_ha_tinh", orgs)
        self.assertFalse(any(t == "Bí thư" and o == "org:tinh_uy_ha_tinh" for t, o in next(iter(r.values()))))


class OrgProjectionOutputTest(unittest.TestCase):
    """Kiểm tra trên đồ thị đã dựng: sự kiện gửi tới cơ quan chỉ chiếu về người đứng đầu đúng thời điểm."""

    @classmethod
    def setUpClass(cls):
        import pandas as pd
        path = ROOT / "data" / "processed" / "graph" / "edges.csv"
        if not path.exists():
            raise unittest.SkipTest("chưa dựng đồ thị")
        cls.e = pd.read_csv(path, low_memory=False)

    def test_government_events_go_to_prime_minister_in_office(self):
        e = self.e
        gov = e[(e.org_name == "Chính phủ") & e.rel.isin(["CHI_DAO", "BAO_CAO_DE_XUAT", "KIEM_TRA", "CHU_TRI"])]
        self.assertFalse(((gov.dst == "per:pham_minh_chinh") & (gov.date > "2026-04-08")).any())
        self.assertFalse(((gov.dst == "per:le_minh_hung") & (gov.date < "2026-04-07")).any())

    def test_request_to_government_is_proposal_not_directive(self):
        e = self.e
        bad = e[(e.rel == "CHI_DAO") & e.evidence.fillna("").str.contains(r"(?:Đại biểu|đại biểu)[^.;]{0,60}đề nghị Chính phủ")]
        self.assertEqual(len(bad), 0)


class CommunityNameTest(unittest.TestCase):
    def test_sector_and_name_follow_member_majority(self):
        self.assertEqual(org_sector("Bộ Công an"), "Công an")
        self.assertEqual(org_sector("Ủy ban nhân dân tỉnh Long An"), "Địa phương")
        meta = {f"p{i}": {"raw_name": f"Người {i}", "co_quan": "Ủy ban nhân dân tỉnh Long An", "tinh_thanh": "Long An"} for i in range(6)}
        meta["p6"] = {"raw_name": "Đại biểu", "co_quan": "Quốc hội", "tinh_thanh": ""}
        name = infer_community_name(set(meta), meta, {"p0": 0.9, "p1": 0.5}, set())
        self.assertTrue(name.startswith("Địa phương: Long An"), name)
        self.assertNotIn("Quốc hội", name)


class ExtractionAccuracyFixesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from extraction.ner_link import Linker
        cls.lk = Linker()

    def test_coordinated_person_list_in_disciplinary_action(self):
        from extraction.ner_link import DocContext, analyse_sentence
        from extraction.relations import extract_sentence

        s = "Ủy ban Kiểm tra Trung ương đề nghị Ban Bí thư xem xét, thi hành kỷ luật các ông, bà Trịnh Trường Huy và Nguyễn Ngọc Thư."
        ms = analyse_sentence(s, self.lk, DocContext())
        rels = [r for r in extract_sentence(s, ms) if r["rel"] == "KY_LUAT"]
        targets = {r["dst_text"] for r in rels}
        self.assertIn("Trịnh Trường Huy", targets)
        self.assertIn("Nguyễn Ngọc Thư", targets)

    def test_passive_tiep_nhan_bo_nhiem(self):
        from extraction.ner_link import DocContext, analyse_sentence
        from extraction.relations import extract_sentence

        s = "Ông Trần Thế Thông được Ban Thường vụ Thành ủy TP.HCM tiếp nhận, bổ nhiệm giữ chức thư ký Bí thư Thành ủy TP.HCM Trần Lưu Quang."
        ms = analyse_sentence(s, self.lk, DocContext())
        rels = [r for r in extract_sentence(s, ms) if r["rel"] == "BO_NHIEM"]
        self.assertTrue(any(r["dst_text"] == "Trần Thế Thông" for r in rels), rels)

    def test_non_event_student_discipline_regulation(self):
        from extraction.ner_link import DocContext, analyse_sentence
        from extraction.relations import extract_sentence

        s = "Tại họp báo Chính phủ về sửa đổi quy định kỷ luật học sinh, Thứ trưởng Bộ Giáo dục và Đào tạo Đoàn Trung Kiên khẳng định quan điểm xử lý nghiêm."
        ms = analyse_sentence(s, self.lk, DocContext())
        rels = [r for r in extract_sentence(s, ms) if r["rel"] == "KY_LUAT"]
        self.assertEqual(rels, [])

    def test_deputy_proposal_to_national_assembly_is_bao_cao_de_xuat(self):
        from extraction.ner_link import DocContext, analyse_sentence
        from extraction.relations import extract_sentence

        s = "Vì vậy, đại biểu Phạm Trọng Nhân đề nghị Quốc hội cần có một đạo luật về phát triển kinh tế tư nhân."
        ms = analyse_sentence(s, self.lk, DocContext())
        rels = extract_sentence(s, ms)
        self.assertTrue(any(r["rel"] == "BAO_CAO_DE_XUAT" and r["src_text"] == "Phạm Trọng Nhân" for r in rels), rels)

    def test_event_extractor_new_role_and_meeting_and_phoi_hop(self):
        from extraction.event_extractor import extract_event_arguments

        s1 = "Đồng chí Trần Đăng Quỳnh thôi giữ chức Trợ lý Tổng Bí thư, được điều động giữ chức Phó Bí thư Tỉnh ủy Ninh Bình nhiệm kỳ 2025-2030."
        a1 = extract_event_arguments(s1, "DIEU_DONG", "điều động", "Bộ Chính trị", "Trần Đăng Quỳnh")
        self.assertEqual(a1["role"], "Phó Bí thư Tỉnh ủy Ninh Bình")

        s2 = "Thượng tướng Lê Văn Tuyến, Thứ trưởng Bộ Công an chủ trì buổi lễ."
        a2 = extract_event_arguments(s2, "CHU_TRI", "chủ trì", "Lê Văn Tuyến", "")
        self.assertEqual(a2["action_content"], "buổi lễ")

        s3 = "Bộ Xây dựng chủ trì, phối hợp với Bộ Công an rà soát, đánh giá các phương án vận hành trước ngày 31/12/2026."
        a3 = extract_event_arguments(s3, "PHOI_HOP", "phối hợp với", "Bộ Xây dựng", "Bộ Công an")
        self.assertTrue(a3["action_content"].startswith("rà soát, đánh giá"), a3)


if __name__ == "__main__":
    unittest.main()
