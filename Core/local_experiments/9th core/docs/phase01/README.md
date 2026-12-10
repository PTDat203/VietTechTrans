# Phase 1 — Dữ liệu và bộ thuật ngữ

## Chọn sơ đồ để trình bày

**Sơ đồ chính:** [mở PNG](so_do_phase01.png) · [PDF một trang A4](so_do_phase01.pdf).

![Sơ đồ Phase 1 đầy đủ](so_do_phase01.png)

Một sơ đồ cho đủ sáu mốc trong [bộ notebook 09](../../notebooks/ban_doc_20261209/phase01/README.md): khóa validation/test → tiếp nhận raw → làm sạch/đối soát → chốt train → hai nhánh xuất dataset và xây glossary. Bên trong mốc 03 có đủ 10 bước làm sạch. Sơ đồ không phải lệnh thực thi lại pipeline.

Dataset đã bàn giao: 71.791 train, 4.000 validation, 4.000 test. Glossary v50/r02 mới 50/240 batch, 3.105 mục, chưa hoàn tất hoặc duyệt hết nghĩa; không phải điều kiện mở train teacher.

| Đọc chi tiết | Tài liệu |
|---|---|
| Thuyết minh và kết quả | [PHASE01](../trinh_bay/PHASE01.md) |
| Quy tắc, 10 bước và nhóm dữ liệu | [WORKFLOW](current/WORKFLOW.md) |
| Mã, kiểm và đường dẫn file | [IMPLEMENTATION](current/IMPLEMENTATION.md) |
| Trạng thái và bằng chứng theo mốc | [STATUS](current/STATUS.md) |
| Xây dựng và tra glossary | [GLOSSARY](current/GLOSSARY.md) |
| Danh mục tài liệu | [INDEX](INDEX.md) |

## Sơ đồ cũ

Toàn bộ 10 file sơ đồ cũ đã chuyển nguyên byte vào [nháp](nháp/README.md). [Bảng đối chiếu đường dẫn/hash](nháp/doi_chieu_duong_dan.json) dùng để tra các tham chiếu theo mốc. README Phase 1 trước khi gom cũng giữ nguyên ở [bản lưu](nháp/README_PHASE01_truoc_khi_gom.md). Không sửa manifest/proof cũ để nhận bản mới khớp pin cũ.

## Nguồn vẽ

[Mã xuất](current/so_do_phase01/xuat_so_do.py), [SVG nguồn](current/so_do_phase01/so_do_phase01.svg), [tọa độ nội dung](current/so_do_phase01/layout.json). PNG xuất từ đúng PDF ở 200 dpi, kích thước 1.654 × 2.339 pixel. In PDF A4 dọc ở kích thước 100%. [Hồ sơ kiểm và chuyển file](../../artifacts/phase01/single-diagram-20261209-001/README.md).
