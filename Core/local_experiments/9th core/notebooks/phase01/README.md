# Sáu notebook trình bày Phase 1

**Bản đọc hiện hành:** [Phase 1 trong folder 09](../ban_doc_20261209/phase01/README.md), sao nguyên từ bản 08 đã duyệt. [18/18 Run All bộ 09](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). Các notebook nguồn dưới đây giữ để đối chiếu.

Mở theo thứ tự01→06. Mỗi notebook độc lập, tự tìm root và chỉ đọc/kiểm artifact thật khi RunAll. Không gọi select/process/finalize/export/prepare/update, không bật action hoặc gọi AI. Rule chính duy nhất ở [WORKFLOW](../../docs/phase01/current/WORKFLOW.md); notebook giải thích và đối soát kết quả đã có.

| Notebook | Mốc | Nội dung để trình bày |
|---|---|---|
| [01_khoa_validation_test.ipynb](01_khoa_validation_test.ipynb) | Khóa validation/test | Nguồn, quyền/credit, group, disjoint và development |
| [02_tiep_nhan_raw.ipynb](02_tiep_nhan_raw.ipynb) | Tiếp nhận raw | Manifest, contract/hash/count và mẫu raw nguyên văn |
| [03_lam_sach_va_audit.ipynb](03_lam_sach_va_audit.ipynb) | Làm sạch và audit | 10bước, audit trước/sau và ví dụ trùng thật |
| [04_chot_train.ipynb](04_chot_train.ipynb) | Chốt train | Finalized schema2, accepted/counts và metadata trước–sau |
| [05_xuat_va_kiem_split.ipynb](05_xuat_va_kiem_split.ipynb) | Xuất và kiểm split | Train/V/T, binding/evidence, unique/disjoint và file bàn giao |
| [06_glossary.ipynb](06_glossary.ipynb) | Glossary | File prepared → reader v50/r02, số mục EN/VI, khóa loại, định nghĩa sửa và giới hạn |

## Mở bằng Anaconda Prompt

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
"C:\Users\ADMIN\anaconda3\python.exe" -m notebook "notebooks\phase01\01_khoa_validation_test.ipynb"
```

Giữ cửa sổ Prompt mở. Chọn Python3(ipykernel), kiểm đường Python in ở ô đầu. Với từng file, dùng Kernel → Restart Kernel and Run All Cells. Mỗi file dùng kernel riêng, không cần chạy notebook khác trước. Có thể mở từ root hoặc folder notebook; không cần cài thư viện.

Đọc mục đích/đầu vào, xem các bảng kết quả, rồi bảng kiểm và kết luận. Ref/hash đầy đủ nằm trong phần chi tiết có thể mở rộng cuối notebook. Thiếu file hoặc sai hash làm ô dừng với lỗi; không có fallback số mẫu. Không RunAll khi writer liên quan đang chạy; guard chặn đọc checkpoint/package live. Notebook06 chỉ đọc gói qua binding đã kiểm; không đọc hay nhập thêm inbox. Complete=false phản ánh mới nhận50/240batch, không là lỗi thực thi và không chứng minh nghĩa đã duyệt toàn bộ.

## Bản lịch sử giữ nguyên

`lam_sach.ipynb` đã được bỏ khỏi thư mục làm việc theo yêu cầu chủ dự án. [Vị trí lưu và hash lịch sử](../../docs/trinh_bay/LICH_SU_NOTEBOOK.md) giải thích các tham chiếu cũ; không phục hồi một file khác cùng đường dẫn hoặc dùng output cũ như kết quả của sáu notebook mới. SHA256 lịch sử `fcc348ef6bf8c11888fe11bbac3bfd32a42943b3121c105dbce8487c84e0cb21` không phải hash một file hiện còn ở đường dẫn này.

Notebook06 trước cập nhật được giữ nguyên byte tại [snapshot](../../artifacts/phase01/session-20261204-v1/history/06_glossary-before.ipynb), SHA256 a48d27b155b3425ba8c78d41611c970d6b862365aa74af445b3c518d751be66a. [Metadata/output/proof gốc](../../artifacts/phase01/session-20261204-v1/history/notebook-before.json) giải thích refs cũ; không repin execution001/002. Bản06 hiện hành đã chạy7ô code trong kernel mới,0error; [bằng chứng](../../artifacts/phase01/session-20261204-v1/notebook-execution.json). Notebook01–05 không chạy lại kernel thật trong lượt này.

Sáu notebook không chạy fixture trong phần trình bày. Fixture và kiểm guard ở tests/phase01/test_notebook_views.py. Dữ liệu/raw/holdout/finalized/export/proof cũ không ghi lại. Notebook/lượt đóng gói này không chạy Phase2. [Gói phiên hiện tại](../../exports/phase01/session-20261206-v2/README.md) chỉ tham chiếu local, không là bản di chuyển sang máy khác tự chạy được.

## Sơ đồ hỗ trợ vấn đáp

Dùng [bộ A4 đồng bộ folder 09, trang 2–3](../../docs/trinh_bay/README.md) để trình bày dataset/glossary và đủ 10 bước làm sạch. [Khái quát v4](../../docs/phase01/nháp/so_do_quy_trinh_khai_quat_v4.pdf), [bản chi tiết cũ](../../docs/phase01/nháp/so_do_quy_trinh.pdf) và [Mermaid theo mốc](../../docs/phase01/README.md#chọn-sơ-đồ-để-trình-bày) giữ để đối chiếu lịch sử. Notebook/output hiện có giữ nguyên.
