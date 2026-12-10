# Tài liệu và thực nghiệm Phase 1

Đọc [WORKFLOW](current/WORKFLOW.md) trước: đây là bộ rule duy nhất. Sau đó mở [sáu notebook theo thứ tự](../../notebooks/phase01/README.md) để xem đầu vào, kiểm và kết quả thật. [IMPLEMENTATION](current/IMPLEMENTATION.md) nối notebook với API; [STATUS](current/STATUS.md) ghi mốc đã chạy, còn [STRUCTURE](../STRUCTURE.md) tra vị trí file.

| Mốc / notebook | Câu hỏi vấn đáp |
|---|---|
| [01 — Khóa validation/test](../../notebooks/phase01/01_khoa_validation_test.ipynb) | Nguồn V/T ở đâu? Quyền/credit được giữ thế nào? Vì sao khóa trước train? |
| [02 — Tiếp nhận raw](../../notebooks/phase01/02_tiep_nhan_raw.ipynb) | Manifest khác file train gộp thế nào? Target/hash/count kiểm ở đâu? Raw trùng có được lưu không? |
| [03 — Làm sạch và audit](../../notebooks/phase01/03_lam_sach_va_audit.ipynb) | 10bước kiểm gì? Audit trước/sau khác nhau thế nào? Vì sao lần này chỉ thấy loại exact duplicate? |
| [04 — Chốt train](../../notebooks/phase01/04_chot_train.ipynb) | Finalized chứa gì? Chứng minh không cộng lại accepted và chỉ metadata finalized đổi bằng cách nào? |
| [05 — Xuất và kiểm split](../../notebooks/phase01/05_xuat_va_kiem_split.ipynb) | Train/V/T lấy membership từ đâu? Kiểm disjoint và credit ra sao? File bàn giao nằm đâu? |
| [06 — Glossary](../../notebooks/phase01/06_glossary.ipynb) | Prepared khác v50/r02 thế nào? Vì sao giữ khóa loại/định nghĩa sửa? Version50 và complete=false có nghĩa gì? |

Dataset đã chốt/xuất theo counts thực tế. Glossary có batch/template từ clean hai group IT; notebook06 đọc gói r02 đã kiểm và thay đổi so với base, không gọi AI hoặc nhập thêm kết quả. Không dùng kiểm cơ học để kết luận nghĩa/bản dịch/group hoặc near-duplicate đã được duyệt lại. Notebook/lượt đóng gói này không chạy Phase2.

[Gói Phase1 phiên hiện tại](../../exports/phase01/session-20261206-v2/README.md) tập hợp index/manifest refs+hash, gồm dataset đã xuất và glossary đang có. Đây là gói tham chiếu local, không đóng băng đủ240batch glossary hoặc tạo bản tự chứa mang sang máy khác.

Chi tiết glossary ở [GLOSSARY](current/GLOSSARY.md). Notebook lịch sử giữ riêng theo mục lục; dữ liệu giả chỉ dùng trong tests, không thay số thật khi thiếu artifact.

## Chọn sơ đồ để trình bày

| Mục đích | Mermaid | PDF |
|---|---|---|
| Khái quát, dùng trình bày | [Bản v4](so_do_quy_trinh_khai_quat_v4.md) | [Bản v4](so_do_quy_trinh_khai_quat_v4.pdf) |
| Giải thích đủ10bước làm sạch | [Bản chi tiết](so_do_quy_trinh.md) | [Bản chi tiết](so_do_quy_trinh.pdf) |

Các bản khái quát [không hậu tố](so_do_quy_trinh_khai_quat.md), [v2](so_do_quy_trinh_khai_quat_v2.md), [v3](so_do_quy_trinh_khai_quat_v3.md) và PDF cùng tên chỉ giữ làm lịch sử. Không sửa/vẽ lại sơ đồ trong lượt đồng bộ này.
