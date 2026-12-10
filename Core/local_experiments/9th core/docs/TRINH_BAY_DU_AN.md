# Trình bày và tra cứu dự án 9th core

Mốc nội dung phương pháp/model: 08/12/2026; tài liệu và sơ đồ đồng bộ bộ notebook 09/12/2026. Đây là lớp thuyết minh hiện hành; không sửa dữ liệu, kết quả hoặc bằng chứng theo mốc. Khi có câu hỏi, đi từ phần giải thích ngắn đến code/config và file kết quả được dẫn, không cần nhớ toàn bộ hash.

## Đọc theo thứ tự nào?

1. Xem [tổng quan và sơ đồ A4](trinh_bay/README.md) để nắm luồng Phase 1 → 2 → 3.
2. Chọn [Phase 1](trinh_bay/PHASE01.md), [Phase 2](trinh_bay/PHASE02.md) hoặc [Phase 3](trinh_bay/PHASE03.md). Mỗi trang có mục tiêu, đầu vào, xử lý, kết quả và nơi tìm chi tiết.
3. Mở [bộ 09 đủ 18 notebook](../notebooks/ban_doc_20261209/README.md); [18/18 bản sao Run All đạt](../artifacts/notebooks/review-three-phases-20261209-001/README.md) chứa output kiểm mới. Phase 1 sao nguyên bản 08; Phase 2/3 trình bày lại sáu mốc với bảng điểm/ví dụ. [Chú giải notebook](trinh_bay/NOTEBOOK.md) phân biệt các bộ và phạm vi kiểm. Lượt 37 bản sao trước đây vẫn giữ làm hồ sơ theo mốc.
4. Dùng [tra nhanh bàn giao](trinh_bay/BAN_GIAO.md) khi người nhận hỏi cần những file nào, nạp từ đâu và còn thiếu gì.

## Khi được hỏi, tìm ở đâu?

| Câu hỏi | Điểm bắt đầu | Bằng chứng/chi tiết |
|---|---|---|
| Dữ liệu lấy từ đâu, phần nào sinh bằng AI? | [Phase 1](trinh_bay/PHASE01.md) | [Nguồn dữ liệu](../data/README.md), [AI và nguồn gốc](AI_VA_NGUON_GOC.md) |
| Vì sao 72.000 raw còn 71.791 train? | [10 bước làm sạch](trinh_bay/PHASE01.md#cách-xử-lý) | [Report official](../data/train/processed/official/manual-v1/report.json) |
| Validation/test có bị chia lại hoặc lẫn train không? | [WORKFLOW Phase 1](phase01/current/WORKFLOW.md) | [Lock](../data/holdout/80k-v4/final-v2/lock.json), [manifest xuất](../exports/phase01/manual-v1/manifest.json) |
| ORIGINAL là model gốc hay đã fine-tune? | [Phase 2](trinh_bay/PHASE02.md) | [Manifest/kết quả teacher](phase02/current/COMPLETION.md) |
| LoRA, epoch và batch được đặt ở đâu? | [PREPARATION](phase02/current/PREPARATION.md) | [Config teacher](../configs/phase02/teacher.json), profile/pin thực thi trong PREPARATION |
| Tại sao sau merge không yêu cầu output giống hệt? | [MERGE_COMPARISON](phase02/current/MERGE_COMPARISON.md) | [Báo chênh lệch](../jobs/phase02/r4-teacher-cmd-20261204-001/release/merge-comparison.json) |
| Merge A khác A10/10 thế nào? | [Phase 3](trinh_bay/PHASE03.md) | [CANDIDATE_A](phase03/current/CANDIDATE_A.md), [nghiên cứu phụ Phase 2](phase02/supplementary/README.md) |
| A có tốt hơn teacher không? | [Kết quả Phase 3](phase03/current/COMPLETION.md) | Metric hai hướng/ba nhóm, lỗi, cap-hit và quyết định chấp nhận có giới hạn |
| Đã kiểm đúng phép chép weights chưa? | [IMPLEMENTATION Phase 3](phase03/current/IMPLEMENTATION.md) | [Candidate manifest](../jobs/phase03/a10-10-20261207-001/candidate/manifest.json) |
| Glossary có sửa câu dịch hoặc được train vào model không? | [Glossary](phase01/current/GLOSSARY.md) | [Phase 3](trinh_bay/PHASE03.md): chỉ tra trên B, không sửa B |
| Số test đạt chứng minh được gì? | [tests/README](../tests/README.md) | Phân biệt fixture CPU, kiểm file và thực nghiệm model thật |
| View test/handoff đã đối chiếu corpus chưa? | [Chú giải notebook](trinh_bay/NOTEBOOK.md) | [IMPLEMENTATION Phase 2](phase02/current/IMPLEMENTATION.md) |
| Đã có app hoặc đã đẩy GitHub chưa? | [Bàn giao](trinh_bay/BAN_GIAO.md) | Chưa xác nhận app nhận; UI/API/Phase 4 chưa triển khai; chưa commit/push |

## Thuật ngữ dùng trong tài liệu

[Bảng tra thuật ngữ đầy đủ](trinh_bay/THUAT_NGU.md) giải thích từ dùng trong notebook, báo cáo và mã. Các cách nói thường gặp:

| Thuật ngữ | Cách hiểu ngắn |
|---|---|
| membership | Danh sách mẫu thuộc từng tập; giữ đúng danh sách, không chỉ số lượng |
| split / holdout | Tập train/validation/test / phần dữ liệu để riêng cho đánh giá |
| manifest / hash | Bảng kê file và thông tin kiểm tra / mã kiểm tra nội dung theo thuật toán đã ghi |
| pin / binding / provenance | Chốt phiên để đối chiếu / liên kết các thành phần / hồ sơ nguồn gốc |
| preflight / baseline | Kiểm trước khi chạy / mốc gốc để so sánh |
| freeze / handoff | Khóa model/cấu hình/bằng chứng trước test / bàn giao cùng các file tham chiếu |
| checkpoint / snapshot | Trạng thái đã lưu để tiếp tục hoặc đối chiếu / bản model tại một mốc |
| lookup / span | Tra cứu / đoạn ký tự khớp trong bản dịch B |

Tên file, API, key JSON/config, lệnh và mã kiểm tra giữ nguyên để tra mã. Khóa nguồn không chứng nhận chất lượng; cùng số mẫu không chứng minh hai tập có cùng danh sách hoặc không trùng nhau.

## Cách đọc hiện trạng và lịch sử

Mục lục hiện hành: [Phase 1 INDEX](phase01/INDEX.md), [Phase 2](phase02/README.md), [Phase 3](phase03/README.md). STATUS giữ nhật ký theo mốc; COMPLETION Phase 2/3 giữ kết quả bàn giao. Một câu “chưa chạy” trong mốc cũ không thay trạng thái hiện hành.

Notebook/output và sơ đồ cũ đã pin được giữ nguyên. Phần chú giải mới nằm ở [hướng dẫn notebook](trinh_bay/NOTEBOOK.md); sơ đồ trình bày mới có ngày riêng. Việc thuyết minh lại không phải lần thực nghiệm mới. [Giới hạn tài liệu lịch sử](phase03/LICH_SU_PIN_TAI_LIEU.md) vẫn giữ nguyên; không nhận đã khôi phục các phiên byte còn thiếu.

[Nguồn dữ liệu và vai trò hỗ trợ](AI_VA_NGUON_GOC.md). Hướng dẫn này phục vụ tra cứu, không thay việc giải thích/bảo vệ sản phẩm hoặc đối chiếu quy định của đơn vị tiếp nhận.
