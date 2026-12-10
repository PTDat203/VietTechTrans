# Phase 3 — Từ teacher ORIGINAL đến A10/10

Mở 01 → 06. Bộ này trình bày trực tiếp kết quả nghiên cứu đã lưu: model được thu nhỏ thế nào, chất lượng/tài nguyên thay đổi ra sao, glossary trả gì và bàn giao những gì. Các notebook gốc và bộ đọc ngày 08/12 được giữ riêng, không ghi đè.

| Notebook | Nội dung cần nhìn thấy |
|---|---|
| [01 — Mục tiêu và kết quả](01_muc_tieu_va_ket_qua.ipynb) | Teacher 12/12 → A10/10, cách tạo, tham số/dung lượng và sáu mốc |
| [02 — Nguồn teacher và chuẩn bị](02_nguon_teacher_va_chuan_bi.ipynb) | Đúng teacher đã fine-tune LoRA và merge ORIGINAL; model/tokenizer/config, handoff và nguồn đánh giá |
| [03 — Tạo A10/10 và kiểm trọng số](03_tao_A10_10_va_kiem_trong_so.ipynb) | Mapping block nguồn–đích, bỏ index 3/8, snapshot và bằng chứng kiểm phép chép |
| [04 — Validation teacher–A](04_validation_teacher_va_A10_10.ipynb) | chrF++/BLEU, từng hướng/nhóm, chênh lệch, chạm trần và bốn ví dụ bản dịch |
| [05 — Tài nguyên và glossary](05_tai_nguyen_va_vi_du_glossary.ipynb) | Tham số, weights, RAM/VRAM, độ trễ/token mỗi giây; bốn ví dụ tra thuật ngữ ngay trên câu B |
| [06 — Test và bàn giao](06_test_va_ban_giao.ipynb) | Điểm test teacher–A, refs/hash bàn giao, model/glossary cần nhận và hạn chế còn giữ |

## Cách hiểu kết quả

A10/10 được tạo bằng giảm block và kế thừa trọng số của teacher 12/12. Phase 3 này không train lại, phục hồi hoặc dùng bản dịch teacher làm nhãn train. Model A nhỏ hơn có đánh đổi chất lượng; điểm tổng validation/test giảm so với teacher. Không nhận A tốt nhất A/B/C/D vì các phương án khác chưa có phép đo tương ứng.

Mỗi tập có 4.000 cặp, mỗi model dịch hai hướng thành 8.000 đầu ra. Bảng so sánh dùng teacher **merged ORIGINAL** của Phase 2, không dùng pretrained hoặc Merge A. Chênh lệch là A−teacher, đơn vị điểm. Trong bước đọc lại, chỉ số được tính từ prediction/reference đã lưu, không gọi model. Validation được đối chiếu với tập đã khóa; test được đối chiếu giữa hai bộ predictions và nguồn báo cáo đã pin, không mở corpus test gốc nên giữ rõ giới hạn xác minh reference test.

Các ví dụ validation cùng nhận xét lấy từ review đã lưu do trợ lý đối chiếu theo ủy quyền, không phải đánh giá người độc lập hoặc đại diện toàn tập. Glossary mới v50/r02, chưa hoàn tất và chưa duyệt nghĩa toàn bộ. Câu B hiển thị nguyên văn, không tô nền; thuật ngữ khớp và vị trí được ghi trong bảng tra. Các lỗi nghĩa như resolution trong name resolution được giữ để thể hiện giới hạn phân nghĩa.

## Mở và Run All

Chọn kernel dùng `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`. Mở từ cây project 9th core. Mỗi notebook tự chạy độc lập trong kernel mới; cần giữ `_trinh_bay_phase03.py` cùng bộ này. Run All chỉ đọc/kiểm dữ liệu kết quả đã lưu, không tạo A, nạp model, sinh bản dịch hoặc đo benchmark mới.

Nguồn: `jobs/phase03/a10-10-20261207-001/`, nguồn teacher và báo cáo Phase 2 được tham chiếu từ handoff. Các bảng không thay thế phép kiểm tensor/model thật hoặc xác nhận bytes source lịch sử; cờ và pin cũ giữ nguyên. Hồ sơ thực thi bộ mới nằm riêng ở `artifacts/phase03/presentation-20261209-001/`.

[Kết quả Phase 3](../../../docs/phase03/current/COMPLETION.md) · [Hướng dẫn tiếp nhận](../../../docs/phase03/TIEP_NHAN_APP_PRODUCT.md) · [Bộ Phase 2 mới](../phase02/README.md) · [Nguồn gốc và vai trò review](../../../docs/AI_VA_NGUON_GOC.md).
