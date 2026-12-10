# Phase 3: giảm block và kế thừa trọng số

**Bộ trình bày 09/12:** [sáu notebook Phase 3](../../notebooks/ban_doc_20261209/phase03/README.md) · [sơ đồ A4 đồng bộ](../trinh_bay/dong_bo_09_20261209/README.md). Notebook nguồn bên dưới giữ để đối chiếu phương thức kiểm theo mốc.

Phase 3 đã hoàn tất thực thi và bàn giao local ngày 08/12/2026. A10/10 lấy trọng số từ teacher merged ORIGINAL của Phase 2, giảm từ 12 xuống 10 block ở cả encoder và decoder. Hai phía dùng mapping `[0,1,2,4,5,6,7,9,10,11]`. Không huấn luyện lại hoặc dùng bản dịch teacher làm nhãn train.

**Chủ dự án chọn A10/10 cùng glossary tạm và chấp nhận các hạn chế đã ghi.** Chất lượng validation/test giảm so teacher; đúng phép chép trọng số không bảo đảm mọi câu dịch đúng. B/C/D và phục hồi chưa kích hoạt. [Kết quả, metric và manifest](current/COMPLETION.md), [quyết định 60 mẫu](../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md).

| Cần tìm | Tài liệu |
|---|---|
| Đầu vào → tạo A → kiểm → đánh giá → bàn giao | [Bản trình bày hiện hành](../trinh_bay/PHASE03.md) |
| Sơ đồ A4 và kết quả thực tế | [Bộ sơ đồ mới](../trinh_bay/README.md) |
| Block giữ/bỏ và cách chép teacher 12/12 → A10/10 | [Sơ đồ A4 chi tiết](../trinh_bay/thu_nho_a10_20261209/README.md) |
| Tiếp nhận model và hồ sơ cho ứng dụng | [Tra nhanh bàn giao](../trinh_bay/BAN_GIAO.md), [hướng dẫn đầy đủ](TIEP_NHAN_APP_PRODUCT.md) |
| Manifest chính thức, metric và hạn chế | [COMPLETION](current/COMPLETION.md) |
| Nguồn teacher, mapping và kiểu dữ liệu | [TEACHER_INPUT](current/TEACHER_INPUT.md), [CANDIDATE_A](current/CANDIDATE_A.md), [PREPARATION](current/PREPARATION.md) |
| Luồng xử lý và hợp đồng kỹ thuật | [WORKFLOW](current/WORKFLOW.md), [TECHNICAL_PLAN](current/TECHNICAL_PLAN.md) |
| Mã, kiểm lại bằng CPU/file và giới hạn | [IMPLEMENTATION](current/IMPLEMENTATION.md) |
| Mốc thực hiện và trạng thái theo thời điểm | [STAGES](current/STAGES.md), [STATUS](current/STATUS.md) |
| CMD, checkpoint và thời gian | [RUN_FROM_CMD](current/RUN_FROM_CMD.md), [PAUSE_RESUME](current/PAUSE_RESUME.md), [TIME_ESTIMATES](current/TIME_ESTIMATES.md) |
| Notebook chỉ đọc | [Notebook Phase 3](../../notebooks/phase03/README.md) |
| Lựa chọn chưa kích hoạt | [Phương án bổ sung](PHUONG_AN_NGHIEN_CUU_BO_SUNG.md), [OPTIONS](current/OPTIONS.md) |
| Công bố runtime và tài liệu lịch sử | [GIT_RUNTIME](GIT_RUNTIME.md), [LICH_SU_PIN_TAI_LIEU](LICH_SU_PIN_TAI_LIEU.md) |

Bàn giao hiện là tham chiếu local, `portable=false`, chưa phải gói tự chứa. Chưa có xác nhận App Product đã nhận 9th; UI/API/Phase 4 chưa triển khai. Danh sách 22 file runtime và LFS mới được chuẩn bị, chưa track/push. [Kiểm bàn giao](../../artifacts/phase03/handoff-cmd-review-20261208-001/README.md).

Glossary chỉ tra thuật ngữ trên câu B sau dịch, không sửa B/input/model. v50/r02 có 3.105 mục nhưng mới 50/240 batch và chưa duyệt nghĩa toàn bộ. Matcher không phân nghĩa theo ngữ cảnh; khớp span không chứng minh nghĩa phù hợp.

Merge A của Phase 2 và A10/10 của Phase 3 khác nhau. [Đối chiếu merge](../phase02/current/MERGE_COMPARISON.md) báo chênh lệch, không đòi output giống hệt. Test đã được mở ở Phase 2, không dùng để chọn lại hoặc tune A/glossary. Các câu “chưa test/chưa có model” trong mốc 07/12 là lịch sử; kết quả hiện hành nằm ở COMPLETION và STATUS.

[Vai trò hỗ trợ và review](../AI_VA_NGUON_GOC.md).
