# Các mốc Phase 2 — đã hoàn tất

**Hiện trạng ngày 08/12/2026:** Phase 2 đã hoàn tất bàn giao teacher ORIGINAL. Phase 3 cũng đã tạo/kiểm/đánh giá A10/10, freeze/test và bàn giao local (`portable=false`); xem [tổng kết Phase 3](../../phase03/current/COMPLETION.md). Chưa có xác nhận App Product tiếp nhận; UI/API/Phase 4 chưa triển khai.

**Mốc bàn giao nguồn ngày 07/12/2026:** người dùng đã chạy test-v2 và handoff-v2 exit0. Manifest schema3 [handoff chính thức](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json) đã được đối chiếu refs/hash bằng CPU/file. [Tổng kết và nguồn bàn giao](COMPLETION.md).

| Mốc | Trạng thái / evidence |
|---|---|
| 1–2. Baseline/chuẩn bị | Hoàn tất, baseline validation8.000output/3cap-hit, model/tokenizer/dataset/profile/audit đã pin |
| 3. Train | Hoàn tất1epoch/17.948update và8.000output validation/0cap-hit |
| 4. Review/select | Review60mẫu, selection gắn checkpoint đã chấm; giữ lỗi/metric giảm đã biết |
| 5. Merge/đối chiếu | Original được chọn,35/8.000output khác; báo chênh lệch, không exact-gate chất lượng |
| 6A. Freeze | Teacher freeze2 và test input source-v2 freeze3 đã xác minh |
| 6B. Test | Hai report/predictions8.000output mỗi model, tổng16.000; summary schema2 đúng source-v2 |
| 7. Handoff | Handoff-v2 schema3 exit0; model/tokenizer/decision/comparison/freeze/test liên kết đúng |

Không còn action Phase2 bắt buộc phải chạy để hoàn tất lượt đã chốt. [SOP CMD](AFTER_STAGE5.md) giữ để đọc quy trình đã dùng, không là yêu cầu chạy lại. Giữ pending/failure legacy và tất cả artifact đã khóa; không sửa accepted/hash hoặc xóa evidence. Các action-v2 không có pause/resume từng câu; không lấy log progress làm artifact hoàn tất.

Hoàn tất test không chứng minh teacher tốt hơn base: metric tổng giảm ở cả hai hướng, nguyên tắc không chọn lại theo test giữ nguyên. Không train lại, đổi teacher, mở A/v2.1 hoặc ma trận thông số từ tài liệu này.

## Chuyển sang Phase 3 — ghi nhận lịch sử ngày 07/12/2026

Tại lúc bàn giao nguồn teacher, Phase 3 chưa chạy hoặc xác minh chất lượng student. Hướng tiếp theo khi đó là đọc [TEACHER_INPUT](../../phase03/current/TEACHER_INPUT.md), [A10/10](../../phase03/current/CANDIDATE_A.md), [TECHNICAL_PLAN](../../phase03/current/TECHNICAL_PLAN.md) và [STATUS](../../phase03/current/STATUS.md) để chuẩn bị. Handoff hợp lệ không tự cấp quyền thực nghiệm mới. Kết quả Phase 3 xuất hiện sau mốc này được ghi ở phần hiện trạng đầu trang.
