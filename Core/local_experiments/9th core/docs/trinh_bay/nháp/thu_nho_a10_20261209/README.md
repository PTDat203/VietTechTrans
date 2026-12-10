# Thu nhỏ teacher 12/12 thành A10/10

[Mở PDF một trang A4](teacher_12_12_thanh_A10_10_a4.pdf) · [Mở SVG](teacher_12_12_thanh_A10_10_a4.svg). Khổ A4 dọc, in ở kích thước 100%. Bản bổ sung ngày 09/12/2026, giữ nguyên bộ sơ đồ và bằng chứng cũ.

Teacher nguồn là EnViT5 ORIGINAL **đã merge LoRA**, có 12 block encoder (mã hóa) và 12 block decoder (giải mã). A10/10 có 10 block ở mỗi phía. Đây là bước giảm block và kế thừa trọng số trong Phase 3; không huấn luyện lại hoặc lấy bản dịch teacher làm nhãn train.

## Đọc đường nối

Xanh lam: block nguồn giữ lại. Đỏ: block nguồn bỏ. Xanh lục: block đích. Mỗi mũi tên chỉ việc chép trọng số từ một block nguồn sang một block đích; hai phía dùng cùng mapping sau:

| Block đích của A | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Block nguồn của teacher | 0 | 1 | 2 | 4 | 5 | 6 | 7 | 9 | 10 | 11 |

Chỉ số bắt đầu từ 0. Bỏ block nguồn `3` và `8`, tương ứng block thứ 4 và thứ 9 khi đếm từ 1. Đây là cấu hình đã chọn của dự án; chưa có bằng chứng rằng đó là cách chọn block tối ưu.

## Chép trọng số

Ví dụ, `encoder.block.3.layer.0.SelfAttention.q.weight` của A nhận giá trị từ `encoder.block.4.layer.0.SelfAttention.q.weight` của teacher. Cùng quy tắc đổi chỉ số áp dụng cho toàn bộ tensor thuộc các block được giữ, ở cả encoder và decoder.

Chép nguyên giá trị tensor (mảng trọng số), giữ kích thước và kiểu số F16/F32 đã có; không cộng, nội suy hoặc lấy trung bình các block. Các trọng số ngoài block giữ tên tương ứng, gồm embedding dùng chung, lớp chuẩn hóa cuối và `lm_head` riêng (lớp tạo điểm dự đoán từ vựng). Tokenizer được giữ cùng model. Model đích có vùng lưu trọng số riêng, không ghi đè teacher nguồn.

Báo cáo cũ có 238 mục ánh xạ tên trọng số, bao gồm tên dùng chung; số này khác 236 tensor lưu trong model. Đợt bổ sung sơ đồ chỉ đối chiếu 238 mục ánh xạ với cấu hình và mã nguồn, đọc trạng thái kiểm chép đã lưu; **không nạp model, chép lại trọng số hoặc chạy lại thực nghiệm**. Chép đúng trọng số không bảo đảm giữ nguyên chất lượng dịch. Kết quả đánh giá nằm trong [COMPLETION](../../phase03/current/COMPLETION.md).

## Tra cứu nguồn

- [Cấu hình mapping](../../../configs/phase03/candidate-a.json), [mã kế thừa trọng số](../../../src/core9/phase03/transfer.py), [giải thích candidate A](../../phase03/current/CANDIDATE_A.md).
- [Manifest candidate đã có](../../../jobs/phase03/a10-10-20261207-001/candidate/manifest.json), [báo cáo kiểm chép đã có](../../../jobs/phase03/a10-10-20261207-001/verification/report.json).
- [Notebook mốc 3: tạo A và kiểm trọng số](../../../notebooks/ban_doc_20261209/phase03/03_tao_A10_10_va_kiem_trong_so.ipynb).
- [Metadata nguồn dùng khi vẽ](nguon_mapping.json), [tọa độ và 20 đường nối](layout.json), [mã xuất PDF/SVG](xuat_so_do.py).
- [Hồ sơ kiểm lần bổ sung này](../../../artifacts/phase03/shrinking-diagram-20261209-001/README.md).

Mã xuất dùng ReportLab và Arial, chỉ đọc metadata của dự án. Script từ chối ghi đè PDF đã có. Khi sửa sơ đồ, dùng phiên mới hoặc lưu bản xuất cũ vào hồ sơ trước; render PDF và kiểm tra lại bố cục sau khi xuất. Không dùng thay đổi sơ đồ để sửa config, model hoặc bằng chứng thực nghiệm.
