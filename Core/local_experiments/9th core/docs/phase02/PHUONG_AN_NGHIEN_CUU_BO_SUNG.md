# Phương án nghiên cứu bổ sung — Phase 2

Ngày 07/12/2026. Nhánh chính đã hoàn tất và bàn giao **teacher merged ORIGINAL**. Các hướng dưới đây không thay nguồn Phase 3 hoặc yêu cầu chạy lại Phase 2.

| Phương án | Căn cứ / tài liệu chi tiết | Trạng thái |
|---|---|---|
| Merge A: cộng FP32 rồi cast một lần về dtype nguồn | [MERGE_A](supplementary/MERGE_A.md) | Đã có code, kiểm CPU và validation thật: 38/8.000 output khác trước merge, không cap-hit. Không được chọn; original có 35 output khác. Số câu khác không tự chứng minh chất lượng tốt hơn/kém hơn |
| Base + LoRA không merge | [BASE_LORA_UNMERGED](supplementary/BASE_LORA_UNMERGED.md) | Phân tích lý thuyết; chưa triển khai đường bàn giao/thu nhỏ PEFT hoặc benchmark. Không coi adapter chưa merge là teacher chính thức |
| Teacher v2.1 với phiên data bổ sung và train đối chứng | [TEACHER_V2_1_PLAN](current/TEACHER_V2_1_PLAN.md) | Dự phòng, chưa kích hoạt. Giữ recipe hiện hành cho lượt đối chứng đầu nếu sau này được phép; ma trận nhỏ chỉ cân nhắc riêng khi cần, không mở trong nhánh hoàn tất |

Các giả thuyết về chênh lệch train sinh và holdout thực tế chưa có kiểm chứng nguyên nhân; không kết luận tăng data hoặc đổi recipe sẽ cải thiện. Test hiện tại đã mở, không dùng để tune/chọn lại model rồi mô tả là test độc lập mới.

Giữ nguyên đường dẫn tài liệu chi tiết, run/config/checkpoint/manifest và report lịch sử. File này thống nhất tên hiển thị và mục lục, không di chuyển hoặc repin bằng chứng. [Tổng kết chính](current/COMPLETION.md) · [Mục lục chung](README.md) · [Danh mục chi tiết cũ](supplementary/README.md).
