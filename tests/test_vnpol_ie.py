# -*- coding: utf-8 -*-
"""Kiểm thử đơn vị cho thư viện vnpol_ie."""
import unittest
from unittest.mock import patch

from vnpol_ie import ExtractionResult, PipelineConfig, VNPolIEPipeline, needs_vncorenlp


class VNPolIELibraryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipe = VNPolIEPipeline(PipelineConfig(mode="fast", use_title_chain=True, extract_event_args=True))

    def test_single_sentence_extraction_and_arguments(self):
        s = (
            "Thủ tướng Chính phủ Phạm Minh Chính ký Quyết định số 2075/QĐ-TTg ngày 30/10/2026 "
            "điều động, bổ nhiệm bà Nguyễn Thị Loan giữ chức Thứ trưởng Bộ Nông nghiệp và Môi trường."
        )
        res = self.pipe.extract(s)
        self.assertIsInstance(res, ExtractionResult)
        per_names = {e.text for e in res.entities if e.kind == "PER"}
        self.assertIn("Phạm Minh Chính", per_names)
        self.assertIn("Nguyễn Thị Loan", per_names)

        bo_nhiem = [r for r in res.relations if r.rel == "BO_NHIEM"]
        self.assertTrue(bo_nhiem, res.relations)
        self.assertEqual(bo_nhiem[0].arguments.get("legal_doc"), "Quyết định số 2075/QĐ-TTg")
        self.assertIn("Thứ trưởng", bo_nhiem[0].arguments.get("role", ""))

        payload = res.to_dict()
        self.assertIn("entities", payload)
        self.assertIn("relations", payload)

    def test_title_chain_enriches_giu_chuc_vu(self):
        s = "Phó Bí thư Tỉnh ủy, Chủ tịch HĐND tỉnh Phú Thọ Bùi Đức Hinh chủ trì buổi lễ."
        res = self.pipe.extract(s)
        giu = [r for r in res.relations if r.rel == "GIU_CHUC_VU" and r.src_text == "Bùi Đức Hinh"]
        roles = {r.role for r in giu}
        self.assertTrue(any("Phó Bí thư" in r for r in roles), roles)
        self.assertTrue(any("Chủ tịch" in r for r in roles), roles)

    def test_selective_router_flags_uncovered_org(self):
        s = "Hội Khoa học kinh tế Việt Nam phối hợp tổ chức tọa đàm."
        self.assertTrue(needs_vncorenlp(s, []))

    def test_batch_extract_preserves_order(self):
        sents = [
            "Thủ tướng Phạm Minh Chính chỉ đạo Bộ Tài chính khẩn trương hoàn thiện dự thảo.",
            "Thượng tướng Lê Văn Tuyến, Thứ trưởng Bộ Công an chủ trì buổi lễ.",
        ]
        out = self.pipe.extract_batch(sents)
        self.assertEqual(len(out), 2)
        self.assertTrue(any(r.rel == "CHI_DAO" for r in out[0].relations))
        self.assertTrue(any(r.rel == "CHU_TRI" for r in out[1].relations))

    def test_organization_names_keep_boundaries_and_fold_parenthetical_alias(self):
        sentence = (
            "Phó Thủ tướng đề nghị Trung tâm Pháp luật và Tác quyền "
            "phối hợp với Liên minh châu Âu (EU) về đề án."
        )
        result = self.pipe.extract(sentence)
        entities = {e.text for e in result.entities if e.kind == "ORG"}
        self.assertEqual(entities, {"Trung tâm Pháp luật và Tác quyền", "Liên minh châu Âu"})
        self.assertTrue(any(r.rel == "CHI_DAO" and r.src_text == "Phó Thủ tướng" for r in result.relations))

    def test_mission_keeps_location_inside_organization_name(self):
        sentence = "Thương vụ Việt Nam tại Singapore hỗ trợ kết nối doanh nghiệp."
        result = self.pipe.extract(sentence)
        self.assertEqual([e.text for e in result.entities if e.kind == "ORG"], ["Thương vụ Việt Nam tại Singapore"])

    def test_party_alias_exposes_linked_name_and_keeps_relation_evidence(self):
        sentence = "Thường trực Thành ủy Đà Nẵng báo cáo Bộ Tài chính về tiến độ."
        result = self.pipe.extract(sentence)
        org = next(e for e in result.entities if e.text == "Thành ủy Đà Nẵng")
        self.assertEqual(sentence[org.start:org.end], org.text)
        self.assertTrue(any(
            r.rel == "BAO_CAO_DE_XUAT" and r.src == org.id and r.src_text == "Thường trực Thành ủy Đà Nẵng"
            for r in result.relations
        ))

    def test_selective_uses_vncorenlp_mentions_as_relation_arguments(self):
        sentence = "Nguyễn Văn An chủ trì cuộc họp của Hội Khoa học kinh tế Việt Nam."
        tokens = [
            {"index": 1, "wordForm": "Nguyễn_Văn_An", "nerLabel": "B-PER"},
            {"index": 2, "wordForm": "Hội_Khoa_học_kinh_tế_Việt_Nam", "nerLabel": "B-ORG"},
        ]
        pipeline = VNPolIEPipeline(PipelineConfig(mode="selective"))
        with patch.object(pipeline, "_get_vncorenlp") as get_model:
            get_model.return_value.annotate_sentences.return_value = [tokens]
            result = pipeline.extract(sentence)
        self.assertTrue(result.routed_to_vncorenlp)
        self.assertTrue(any(r.rel == "CHU_TRI" and r.dst_text == "Hội Khoa học kinh tế Việt Nam" for r in result.relations))
        for entity in result.entities:
            self.assertEqual(sentence[entity.start:entity.end], entity.text)

    def test_discipline_accepts_named_party_organizations_in_a_list(self):
        sentence = (
            "Ủy ban Kiểm tra Trung ương thi hành kỷ luật Chi bộ Nhà xuất bản Hội Nhà văn "
            "và Đảng ủy Cơ quan Hội Nhà văn Việt Nam."
        )
        result = self.pipe.extract(sentence)
        targets = {r.dst_text for r in result.relations if r.rel == "KY_LUAT"}
        self.assertEqual(targets, {"Chi bộ Nhà xuất bản Hội Nhà văn", "Đảng ủy Cơ quan Hội Nhà văn Việt Nam"})

    def test_selective_rejects_historical_roles_and_verbs_inside_organization_names(self):
        texts = [
            "Chủ tịch Hồ Chí Minh từng quan tâm đến hoạt động giáo dục.",
            "Chủ tịch nước đề nghị Ngân hàng hợp tác với Bộ Tài chính.",
        ]
        tokens = [
            [{"index": 1, "wordForm": "Hồ_Chí_Minh", "nerLabel": "B-PER"}],
            [{"index": 1, "wordForm": "Ngân_hàng_hợp_tác", "nerLabel": "B-ORG"}],
        ]
        pipeline = VNPolIEPipeline(PipelineConfig(mode="full_vncorenlp"))
        with patch.object(pipeline, "_get_vncorenlp") as get_model:
            get_model.return_value.annotate_sentences.return_value = tokens
            historic, bank = pipeline.extract_batch(texts)
        self.assertFalse(any(e.text == "Hồ Chí Minh" for e in historic.entities))
        self.assertFalse(any(r.src_text == "Hồ Chí Minh" for r in historic.relations))
        self.assertFalse(any(e.text == "Ngân hàng hợp tác" for e in bank.entities))
        self.assertFalse(any(r.dst_text == "Ngân hàng hợp tác" for r in bank.relations))

    def test_passive_discipline_does_not_treat_another_target_as_agent(self):
        sentence = (
            "Chi bộ Nhà xuất bản Hội Nhà văn và Đảng ủy Cơ quan Hội Nhà văn Việt Nam "
            "bị thi hành kỷ luật."
        )
        result = self.pipe.extract(sentence)
        self.assertFalse(any(r.rel == "KY_LUAT" for r in result.relations))


if __name__ == "__main__":
    unittest.main()
