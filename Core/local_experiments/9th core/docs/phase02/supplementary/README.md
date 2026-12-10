# Phương án nghiên cứu bổ sung — danh mục chi tiết Phase 2

Mục lục thống nhất hiện hành: [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md). Giữ các đường dẫn chi tiết bên dưới để không làm mất tham chiếu lịch sử.

Ngày 06/12/2026. Nhánh chính đã chọn **teacher merged original**; đối chiếu validation trước/sau merge báo mức chênh lệch theo [quyết định hiện hành](../current/MERGE_COMPARISON.md). Các tài liệu dưới đây giữ căn cứ và đánh đổi cho nghiên cứu, không tự thay phương án chính hoặc cấp phép chạy thử.

| Phương án | Tài liệu | Trạng thái |
|---|---|---|
| Merge A: cộng FP32, cast một lần | [MERGE_A](MERGE_A.md) | Đã có code/kiểm CPU và lượt validation thật do người dùng chạy; 38/8.000 output khác, không được chọn làm nguồn chính |
| Không merge: giữ base + LoRA riêng | [BASE_LORA_UNMERGED](BASE_LORA_UNMERGED.md) | Phân tích lý thuyết; chưa triển khai bàn giao/thu nhỏ PEFT hoặc benchmark |
| Bổ sung data và đối chứng teacher v2.1 | [Kế hoạch dự phòng](../current/TEACHER_V2_1_PLAN.md) | Chưa kích hoạt; không tự tạo data/config/run hoặc train lại |

Đây là nhóm tài liệu bổ sung. Các report, checkpoint và bằng chứng đã pin vẫn ở vị trí gốc; không chuyển hoặc viết lại lịch sử để sắp xếp tài liệu.
