# Phase 1 — Dữ liệu và bộ thuật ngữ

Sáu notebook dưới đây được sao **nguyên byte** từ Phase 1 của `ban_doc_20261208` đã duyệt. Nội dung, code, output và metadata giữ nguyên; không sao thư mục checkpoint tự động của Jupyter. [Bảng kê nguồn và hash](nguon.json).

| Notebook | Nội dung |
|---|---|
| [01 — Khóa validation/test](01_khoa_validation_test.ipynb) | Nguồn dữ liệu đánh giá, số cặp theo nhóm, danh sách mẫu cố định và quyền sử dụng |
| [02 — Tiếp nhận raw](02_tiep_nhan_raw.ipynb) | 1.907 file, 72.000 cặp chưa làm sạch, cấu trúc và ví dụ thật |
| [03 — Làm sạch và đối soát](03_lam_sach_va_audit.ipynb) | 10 bước kiểm, số cặp giữ/loại và ví dụ trùng |
| [04 — Chốt train](04_chot_train.ipynb) | 71.791 cặp train đã chốt, nguồn và kiểm toàn vẹn |
| [05 — Xuất và kiểm ba tập](05_xuat_va_kiem_split.ipynb) | 71.791 train, 4.000 validation, 4.000 test; không chia lại mẫu |
| [06 — Bộ thuật ngữ](06_glossary.ipynb) | Nguồn clean IT, 240 batch chuẩn bị, gói v50/r02 và giới hạn |

Dataset đã bàn giao cho [Phase 2](../phase02/README.md). Glossary là nhánh riêng: mới nhập 50/240 batch, có 3.105 mục, `complete=false`, chưa duyệt nghĩa toàn bộ. Không gọi toàn bộ Phase 1 hoàn tất hoặc lấy glossary làm điều kiện mở train teacher. Gói này được [Phase 3](../phase03/README.md) dùng để tra câu B sau dịch; không huấn luyện model hoặc sửa B.

Chọn kernel có Python `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`, mở notebook từ cây project 9th core rồi Run All. Notebook tự tìm root, chỉ đọc và kiểm file; không chạy lại cleaner, chia tập, xuất dữ liệu hoặc nhập glossary. Nhãn ngày 08/12 và output lưu trong notebook là thông tin của bản nguồn, không phải lần chạy mới ngày 09/12. Kết quả Run All mới được giữ ở [bản sao kiểm tra riêng](../../../artifacts/notebooks/review-three-phases-20261209-001/README.md).

[Trạng thái Phase 1](../../../docs/phase01/current/STATUS.md) · [Quy trình](../../../docs/phase01/current/WORKFLOW.md) · [Bộ 08 giữ nguyên](../../ban_doc_20261208/README.md) · [Mục lục ba phase](../README.md).
