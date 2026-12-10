# Sơ đồ A4 đồng bộ bộ notebook 09/12/2026

[Mở PDF bảy trang A4](so_do_phase01_03_a4.pdf). In khổ A4 dọc ở kích thước 100%. Đây là phiên trình bày mới từ kết quả đã lưu, không tạo thực nghiệm mới. Các PDF/SVG và bằng chứng cũ giữ nguyên.

| Trang | Sơ đồ SVG | Đối chiếu notebook bộ 09 |
|---|---|---|
| 1 | [Tổng quan ba phase](00_tong_quan.svg) | [Mục lục đủ 18 notebook](../../../notebooks/ban_doc_20261209/README.md) |
| 2 | [Dataset và glossary](01_dataset.svg) | [Phase 1: 01 khóa tập; 02 raw; 03 làm sạch; 04 chốt; 05 xuất; 06 glossary](../../../notebooks/ban_doc_20261209/phase01/README.md) |
| 3 | [10 bước làm sạch](02_lam_sach.svg) | [P1-03](../../../notebooks/ban_doc_20261209/phase01/03_lam_sach_va_audit.ipynb); số 1–10 là bước xử lý bên trong notebook |
| 4 | [Chuẩn bị/train LoRA và merge](03_teacher.svg) | [Phase 2: 01 baseline, 02 chuẩn bị/train/chọn LoRA, 03 merge](../../../notebooks/ban_doc_20261209/phase02/README.md) |
| 5 | [Validation, test, bàn giao teacher](04_teacher_ban_giao.svg) | [Phase 2: 04 validation, 05 test, 06 bàn giao](../../../notebooks/ban_doc_20261209/phase02/README.md) |
| 6 | [Từ teacher đến A10/10 và đánh giá](05_a10.svg) | [Phase 3: 01 tổng quan, 02 nguồn, 03 tạo/kiểm A, 04 validation, 05 tài nguyên/glossary](../../../notebooks/ban_doc_20261209/phase03/README.md) |
| 7 | [Test và bàn giao local A10/10](06_a_ban_giao.svg) | [P3-06](../../../notebooks/ban_doc_20261209/phase03/06_test_va_ban_giao.ipynb) |

Các nhãn 01–06 chỉ số notebook của bộ 09. Một notebook có thể gồm nhiều thao tác, nên nhãn có thể lặp trong nhiều hộp. Trên trang 3, số 1–10 chỉ mười bước làm sạch. Trình tự vẫn giữ chọn checkpoint trước merge và quyết định/freeze trước test; không diễn giải việc đọc báo cáo là đang chạy lại bước đó.

Màu xanh lam: đầu vào/xử lý; vàng: mốc kiểm; xanh lục: sản phẩm; đỏ nhạt: phần chờ hoặc giới hạn. Hộp có nhãn chữ, đường nối nằm ngoài chữ. Dataset và glossary tách nhánh từ clean đã chốt, không nối glossary vào train teacher.

## Sơ đồ chi tiết dùng cùng bộ này

- [LoRA hoạt động và vị trí q/v trong EnViT5](../lora_20261209/README.md): hai trang A4, tương ứng P2-02 và P2-03. Đây là cấu hình đã chọn, chưa chứng minh tối ưu.
- [Teacher 12/12 → A10/10](../thu_nho_a10_20261209/README.md): một trang A4, tương ứng P3-03; chỉ rõ block bỏ/giữ và chép trọng số. Mapping đã chọn, chưa chứng minh tối ưu.

## Nguồn và giới hạn

[18/18 notebook Run All trên bản sao riêng](../../../artifacts/notebooks/review-three-phases-20261209-001/README.md) là hồ sơ kiểm bộ 09. Phase 1 được sao nguyên bản 08 đã duyệt. Các điểm validation/test và giới hạn từ [Phase 2](../../phase02/current/COMPLETION.md), [Phase 3](../../phase03/current/COMPLETION.md) được giữ nguyên. Phase 2 ghi Δ=teacher−baseline, Phase 3 ghi Δ=A−teacher; cả hai bước giảm điểm tổng. Reference test trong phần đọc Phase 2/3 chưa được đối chiếu lại corpus gốc. Glossary mới 50/240 batch, chưa duyệt nghĩa toàn bộ; `portable=false`, chưa có xác nhận ứng dụng nhận hoặc triển khai Phase 4.

[Nguồn nội dung](so_do_a4.json), [mã xuất](xuat_so_do.py), [bố cục hộp](layout.json). Mã chỉ vẽ tài liệu bằng ReportLab/Arial, không import core9 hoặc nạp model; từ chối ghi đè PDF đã có. [Hồ sơ đồng bộ và kiểm](../../../artifacts/docs-sync-09-20261209-001/README.md) giữ snapshot tài liệu trước sửa, inventory sơ đồ và kết quả bảo toàn.
