// Thuộc tính hiển thị trên Neo4j Browser cho mô hình 1 loại nút (:Person) và 4 nhóm cạnh chính.

MATCH (p:Person)
SET p.hien_thi = p.name + CASE WHEN coalesce(p.chuc_vu, '') = '' THEN '' ELSE ' · ' + p.chuc_vu END;

MATCH ()-[r]->()
WITH r, {
  CUNG_CHUC_VU: 'cùng chức vụ',
  LANH_DAO_TRUC_TIEP: 'cấp trên của',
  KE_NHIEM: 'kế nhiệm',
  CAP_PHO: 'cấp phó của',
  CUNG_CO_QUAN: 'cùng cơ quan',
  PHOI_HOP: 'phối hợp',
  CUNG_DIA_PHUONG: 'cùng địa bàn',
  DONG_HUONG: 'đồng hương',
  CHI_DAO: 'chỉ đạo',
  CHU_TRI: 'chủ trì',
  BO_NHIEM: 'bổ nhiệm',
  DIEU_DONG: 'điều động',
  KY_LUAT: 'kỷ luật',
  LAM_VIEC_VOI: 'làm việc với',
  MIEN_NHIEM: 'miễn nhiệm',
  KIEM_TRA: 'kiểm tra'
} AS vi
SET r.nhan = coalesce(vi[type(r)], type(r))
    + CASE WHEN coalesce(r.org_name, '') <> '' THEN ' (' + r.org_name + ')'
           WHEN coalesce(r.province, '') <> '' THEN ' (' + r.province + ')'
           ELSE '' END
    + CASE WHEN coalesce(r.weight, 1) > 1 THEN ' ×' + toString(r.weight) ELSE '' END;
