# Phase 2 — Fine-tune EnViT5 bằng LoRA

Đọc 01 → 06. Đây là bộ trình bày kết quả đã thực hiện, không khởi chạy lại huấn luyện hoặc merge model khi Run All.

| Notebook | Cần xem được gì? |
|---|---|
| [01 — Chuẩn bị và baseline](01_chuan_bi_va_baseline.ipynb) | Giữ nguyên byte bản 01 ngày 08/12 theo yêu cầu; điểm model gốc làm mốc so sánh |
| [02 — Chuẩn bị và train LoRA](02_chuan_bi_va_train_lora.ipynb) | Model nền được giữ cố định, cấu hình LoRA, dữ liệu/cấu hình đã pin, update/loss, checkpoint được chọn trước merge |
| [03 — Merge LoRA vào EnViT5](03_merge_lora_vao_envit5.ipynb) | Đầu vào là model nền và LoRA đã học; đầu ra là teacher ORIGINAL đầy đủ; đối chiếu trước/sau merge |
| [04 — Validation so với baseline](04_validation_va_so_sanh_baseline.ipynb) | Model gốc so với teacher đã fine-tune và merge, hai hướng và ba nhóm; điểm, chênh lệch, ví dụ dịch |
| [05 — Test so với baseline](05_test_va_so_sanh_baseline.ipynb) | Cùng tập test source-v2 đã khóa; điểm hai model theo hướng/nhóm, chạm trần sinh và giới hạn kiểm reference |
| [06 — Bàn giao Phase 3](06_ban_giao_phase03.ipynb) | Đúng snapshot ORIGINAL, tokenizer/config, handoff chính thức, refs/hash và giới hạn cần mang theo |

**Hai phép so sánh khác nhau:** notebook 03 đối chiếu model đã học LoRA trước/sau merge; notebook 04–05 so sánh EnViT5 gốc trước train với teacher đã train và merge. Điểm tổng teacher giảm so với model gốc; merge thành công không tự chứng minh dịch tốt hơn.

Phần chọn checkpoint nằm cuối 02 để giữ đúng trình tự thực tế trước merge. Các ví dụ ở 04 lấy từ validation đã được dùng trong review, không dùng câu test để điều chỉnh model. Notebook 06 trình bày bàn giao Phase 2 cho Phase 3; tình trạng tích hợp ứng dụng hoặc bàn giao Phase 4 là phạm vi khác.

Mỗi notebook 02–06 tự chạy độc lập trong kernel mới dùng `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`. Mở từ cây 9th core; chạy lần lượt các ô hoặc Run All để đọc kết quả. Cần giữ file `_trinh_bay.py` cùng bộ này. Các bảng chỉ đọc report/predictions/hồ sơ đã lưu, không nạp model, huấn luyện, merge hoặc sinh bản dịch mới.

Nguồn thực nghiệm: `jobs/phase02/r4-teacher-cmd-20261204-001/`. Hồ sơ Run All của bộ trình bày mới lưu riêng tại `artifacts/phase02/presentation-20261209-001/`. Bản 01 được sao chép nguyên byte, gồm output cũ; không nhận là đã chạy lại 01 trong lượt này.

[Bộ tổng hợp validation/test trước đây](../../phase02/07_tong_hop_ket_qua.ipynb) · [Ghi nhận nguồn và vai trò review](../../../docs/AI_VA_NGUON_GOC.md) · [Kết quả bàn giao Phase 2](../../../docs/phase02/current/COMPLETION.md).
