from crawler import identity_triage as tri


def _scope(name, sentence):
    clues = tri.mention_clues(name, sentence)
    return clues, [scope for _, _, scope in clues["affiliations"]]


def test_public_official_gets_org_and_province():
    clues, scopes = _scope("Cao Đoàn Ngọc Thủy", "Ngày 25.8, bà Cao Đoàn Ngọc Thủy, Phó chủ tịch UBND phường Bình Trưng, "
                                                 "cho biết phường đã ban hành kế hoạch.")
    assert scopes == ["public"]
    assert clues["affiliations"][0][1] == "UBND phường Bình Trưng"
    assert tri.level_of(clues["affiliations"][0][1]) == "xa_phuong"


def test_broken_title_chain_falls_back_to_clause_after_name():
    clues, scopes = _scope("Trần Chí Tiến", "Đồng chí Trần Chí Tiến, Tỉnh ủy viên, Giám đốc Sở Tư pháp.")
    assert "public" in scopes
    assert any(org == "Sở Tư pháp" for _, org, _ in clues["affiliations"])


def test_truncated_enterprise_name_is_extended_and_out_of_scope():
    clues, scopes = _scope("Nguyễn Thu Phương", "Ở góc độ doanh nghiệp, bà Nguyễn Thu Phương, Giám đốc Chuỗi Khách sạn "
                                                "Vinpearl (Tập đoàn Vingroup), nhận định APEC là cơ hội.")
    assert scopes == ["enterprise"]
    assert clues["affiliations"][0][1].startswith("Chuỗi Khách sạn Vinpearl")


def test_public_agency_named_after_enterprises_stays_public():
    assert tri.classify_affiliation("Phó Cục trưởng", "Cục Khởi nghiệp và Doanh nghiệp công nghệ") == "public"
    assert tri.classify_affiliation("Đại sứ", "Việt Nam") == "public"


def test_country_word_inside_vietnamese_name_is_not_foreign():
    clues = tri.mention_clues("Nguyễn Xuân Thái", "Ông Nguyễn Xuân Thái, con trai Phó chủ tịch Sacombank "
                                                  "Nguyễn Đức Thụy, đang làm Phó chủ tịch doanh nghiệp này.")
    assert not clues["foreign"]
    clues = tri.mention_clues("Dương Vạn Minh", "Ông Dương Vạn Minh cảm ơn Chủ tịch Quốc hội đã gặp các nhân sĩ "
                                                "hữu nghị Trung Quốc.")
    assert clues["foreign"]


def test_military_rank_without_title_keeps_unit_and_academic_titles_are_not_ranks():
    clues = tri.mention_clues("Đặng Quyết Thắng", "Trung tá Đặng Quyết Thắng, Chính trị viên Ban Chỉ huy quân sự "
                                                  "xã Phù Đổng cho biết đơn vị đã sẵn sàng.")
    assert clues["rank"] == "Trung tá"
    assert clues["unit"].startswith("Chính trị viên Ban Chỉ huy quân sự xã Phù Đổng")
    clues = tri.mention_clues("Hoàng Dương Tùng", "Theo Tiến sĩ Hoàng Dương Tùng, ô nhiễm không khí có tính liên vùng.")
    assert clues["rank"] == "" and clues["academic"]


def test_triage_decisions_and_merge_candidate():
    people = [
        {"id": "per:a", "name": "Võ Chí Vương", "verification_status": "needs_review"},
        {"id": "per:b", "name": "Nguyễn Thu Phương", "verification_status": "needs_review"},
        {"id": "per:c", "name": "Lê Văn Xem", "verification_status": "corroborated"},
        {"id": "per:d", "name": "Hoàng Vũ Thảnh", "verification_status": "needs_review"},
        {"id": "per:d2", "name": "Hoàng Vũ Thảnh", "verification_status": "linked", "tinh_thanh": "TP.HCM",
         "danh_sach_chuc_vu": "Giám đốc · Sở Tài chính TP.HCM", "co_quan": "Sở Tài chính TP.HCM"},
    ]
    mentions = [
        {"person_id": "per:a", "name": "Võ Chí Vương", "url": "https://baokhanhhoa.vn/x",
         "evidence": "Dự buổi làm việc có ông Võ Chí Vương - Giám đốc Sở Nội vụ."},
        {"person_id": "per:b", "name": "Nguyễn Thu Phương", "url": "https://baochinhphu.vn/y",
         "evidence": "Bà Nguyễn Thu Phương, Giám đốc Chuỗi Khách sạn Vinpearl (Tập đoàn Vingroup), nhận định."},
        {"person_id": "per:c", "name": "Lê Văn Xem", "url": "https://baotintuc.vn/z",
         "evidence": "Ông Lê Văn Xem, em họ liệt sỹ Huỳnh Văn Quên cho rằng chiến dịch rất ý nghĩa."},
        {"person_id": "per:d", "name": "Hoàng Vũ Thảnh", "url": "https://vnexpress.net/w",
         "evidence": "Ông Hoàng Vũ Thảnh, Giám đốc Sở Tài chính TP.HCM, cho biết thành phố sẽ giải ngân."},
    ]
    rows = {r["person_id"]: r for r in tri.triage(people, mentions, remap={})}
    assert set(rows) == {"per:a", "per:b", "per:c", "per:d"}
    assert rows["per:a"]["decision"] == "crawl_with_org_context"
    assert rows["per:b"]["decision"] == "exclude_out_of_scope"
    assert rows["per:c"]["decision"] == "hold_no_context"
    assert rows["per:d"]["decision"] == "merge_candidate"
    assert rows["per:d"]["merge_target_ids"] == "per:d2"
