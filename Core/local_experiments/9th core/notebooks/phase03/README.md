# Sáu notebook Phase 3

**Bản đọc hiện hành:** [mở bộ notebook tiếng Việt](../ban_doc_20261209/phase03/README.md), đã kiểm trong [lượt 18/18 bộ 09](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). Bộ mới có bảng điểm tính lại từ predictions, ví dụ dịch và glossary; các view nguồn bên dưới giữ phạm vi kiểm riêng để đối chiếu. [Tra thuật ngữ](../../docs/trinh_bay/THUAT_NGU.md).

Mỗi notebook độc lập ở kernel mới và chỉ đọc metadata/report. Không nạp model, sinh bản dịch, chạy benchmark/train hoặc đọc nội dung câu/prediction test. [Chú giải notebook](../../docs/trinh_bay/NOTEBOOK.md), [luồng A4](../../docs/trinh_bay/README.md).

| Notebook | Câu hỏi chính |
|---|---|
| [01: Mốc và trạng thái](01_moc_va_trang_thai.ipynb) | Đang đọc run nào, mốc nào đã có file? |
| [02: Nguồn teacher](02_nguon_teacher.ipynb) | Handoff ORIGINAL, config và hash có đúng nguồn không? |
| [03: Kế thừa và snapshot](03_ke_thua_va_snapshot.ipynb) | A10/10 lấy block nào; phép chép trọng số được kiểm ra sao? |
| [04: Chất lượng validation](04_chat_luong_validation.ipynb) | Metric từng hướng/group và cap-hit khác teacher thế nào? |
| [05: Tài nguyên và glossary](05_tai_nguyen_va_glossary.ipynb) | Benchmark đo ở điều kiện nào; lookup có giới hạn gì? |
| [06: Khóa, test và bàn giao](06_khoa_test_ban_giao.ipynb) | Freeze/test/handoff tham chiếu bộ file nào? |

**Cập nhật 09/12/2026:** sáu view nguồn và sáu bản đọc Phase 3 đã được Run All trên 12 bản sao mới, đều đạt; [mở output và hồ sơ](../../artifacts/notebooks/runall-20261208-001/README.md). Các bản này đọc metadata/report thật trong kernel CPU mới, không nạp teacher/A hoặc chạy lại thực nghiệm model. Nguồn gốc 01–03 hiện có output/counter; 04–06 còn rỗng. Không suy Run All chỉ từ counter hoặc nhận output cũ là kết quả mới. Thực nghiệm model thật vẫn ở CLI/CMD và [hồ sơ hoàn tất](../../docs/phase03/current/COMPLETION.md). Thiếu report hiện NOT_RUN, không điền số mẫu.

Chọn kernel dùng `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`. Display name không tự đăng ký kernel hoặc cài môi trường. Chờ writer kết thúc trước mở report; lúc đang chạy xem console/progress.

[STAGES](../../docs/phase03/current/STAGES.md) dẫn từng mốc, [RUN_FROM_CMD](../../docs/phase03/current/RUN_FROM_CMD.md) giữ quy trình đã dùng, [PAUSE_RESUME](../../docs/phase03/current/PAUSE_RESUME.md) mô tả checkpoint/resume. Notebook không điều khiển process hoặc chứng minh mọi stage thật đã thử pause/resume.
