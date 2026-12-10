# Phương án nghiên cứu bổ sung — Phase 1

Ngày 07/12/2026. Trước lượt tổng hợp này chưa có file nghiên cứu bổ sung độc lập trong docs/phase01. Tài liệu này tạo mục lục mới; không đổi tên WORKFLOW/GLOSSARY, không thay dataset hoặc package đã pin.

| Hướng | Phần đã có | Phần chưa thực hiện / giới hạn |
|---|---|---|
| Tiếp tục hoàn thiện glossary | Package v50/r02, 50/240 batch, cơ chế tiếp nhận và cập nhật theo binding | Còn 190 batch và chưa duyệt nghĩa toàn bộ. Phase 3 chấp nhận dùng bản tạm có giới hạn, không coi đó là hoàn tất glossary; chưa nhập batch mới trong nhánh hoàn tất này |
| Rà tính phù hợp translation và hai định nghĩa | Có quy trình [GLOSSARY](current/GLOSSARY.md), phiên sửa r02 và bằng chứng giữ riêng | Cần phạm vi duyệt nội dung riêng nếu triển khai. Chưa sửa entry theo các ví dụ validation/test; không mở nghiên cứu phân nghĩa ngữ cảnh |
| Dataset bổ sung phục vụ teacher v2.1 | Dataset hiện hành đã chốt/xuất; [kế hoạch Phase 2](../phase02/current/TEACHER_V2_1_PLAN.md) mới là phương án dự phòng | Chưa sinh/tiếp nhận/làm sạch hoặc chốt phiên mới. Chỉ dùng đặc điểm chung để lập kế hoạch nếu được phép, không lấy câu/ID/reference/lỗi holdout làm nguồn sinh |

Luồng glossary vẫn là A → model → B → tìm thuật ngữ trên B → trả translation và hai định nghĩa. Không sửa B hoặc đưa glossary vào train/input dịch. Khớp chuỗi đúng không bảo đảm nghĩa entry phù hợp câu.

Nếu kích hoạt nghiên cứu tiếp phải chốt phạm vi, provenance và kế hoạch đánh giá riêng; giữ nguyên phiên hiện có và lịch sử test đã mở. Không có job hoặc ma trận thực nghiệm được mở bởi tài liệu này. [Mục lục chung](INDEX.md).
