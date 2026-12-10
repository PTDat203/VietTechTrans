# Phương án nghiên cứu bổ sung — Phase 3

Ngày 07/12/2026. Chủ dự án đã chọn A10/10 hiện tại của run `a10-10-20261207-001` làm kết quả cuối nhánh chính, chấp nhận glossary tạm với hạn chế. Đây không phải kết quả tìm phương án tốt nhất trong A/B/C/D; chỉ A đã có model và phép đo thật. Không kích hoạt hướng dưới đây để hoàn tất nhánh chính.

| Hướng | Cấu trúc / phạm vi | Trạng thái và đánh đổi cần nghiên cứu nếu được phép |
|---|---|---|
| B | 8 encoder / 8 decoder | Chỉ phép tính cấu trúc và mapping đề xuất trong [OPTIONS](current/OPTIONS.md); chưa tạo model hoặc đo chất lượng/tài nguyên |
| C | 12 encoder / 6 decoder | Giữ encoder, giảm decoder; chưa có số đo để kết luận giữ chất lượng hoặc giảm thời gian chờ tốt hơn A |
| D | 6 encoder / 6 decoder | Giảm block sâu hơn; chưa có model hoặc bằng chứng chất lượng/khả năng dùng được |
| Huấn luyện phục hồi A | Bản A10/10 sau chuyển weights | Chỉ hướng nghiên cứu dự phòng; chưa recipe, dữ liệu hoặc ngân sách, chưa train; không sửa snapshot A đã chọn |
| Huấn luyện phục hồi B | B8/8 nếu sau này được tạo hợp lệ | Chưa triển khai; không mặc định phục hồi sẽ bù được phần giảm chất lượng |
| Huấn luyện phục hồi C | C12/6 nếu sau này được tạo hợp lệ | Chưa triển khai; cần thiết kế và đánh giá riêng |
| Huấn luyện phục hồi D | D6/6 nếu sau này được tạo hợp lệ | Chưa triển khai; không suy lợi ích từ số lớp hoặc kết quả A |

Không dùng bản dịch teacher sinh làm nhãn train, không tự thêm KD, đổi precision hoặc mapping. Các mapping B/C/D trong OPTIONS vẫn là đề xuất, không phải các job đã chốt. Mọi kích hoạt cần quyết định riêng về phạm vi, dữ liệu, vận hành và đánh giá; không có lịch chạy nối tiếp hoặc ma trận mặc định.

Giữ nguyên teacher ORIGINAL, A10/10 với mapping hai phía `[0,1,2,4,5,6,7,9,10,11]`, F16/F32 từng tensor, tokenizer, shared embedding/lm_head riêng và output đã có. Test A chỉ đánh giá lựa chọn đã khóa; không dùng để chọn lại A/B/C/D, phục hồi hoặc sửa glossary. Nếu nghiên cứu sau chịu ảnh hưởng kết quả test thì phải ghi lịch sử đó và có kế hoạch đánh giá riêng.

Glossary vẫn độc lập trên B; việc chấp nhận package tạm không kích hoạt sửa package hoặc nghiên cứu phân nghĩa ngữ cảnh. Không đặt ngưỡng chất lượng/tài nguyên trong nhánh hiện hành. [Quy trình chính](current/WORKFLOW.md) · [Mục lục chung](README.md).
