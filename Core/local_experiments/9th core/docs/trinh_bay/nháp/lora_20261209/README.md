# Hai sơ đồ A4 về LoRA trong EnViT5

Bổ sung ngày 09/12/2026 cho Phase 2. [Mở cả hai trang PDF](lora_co_che_va_vi_tri_a4.pdf). Khổ A4 dọc 210 × 297 mm, in 100%; chữ chính 10–12 pt. Hai trang này được xuất riêng để giữ nguyên các PDF/SVG lịch sử.

| Trang | Nội dung | PDF riêng | SVG |
|---|---|---|---|
| 1 | Cách LoRA tính hai nhánh, tham số nào được học và merge thế nào | [Cơ chế LoRA](01_co_che_lora_a4.pdf) | [Hình vector](01_co_che_lora_a4.svg) |
| 2 | Vị trí q/v ở encoder/decoder, self-attention và cross-attention | [Vị trí trong EnViT5](02_vi_tri_qv_envit5_a4.pdf) | [Hình vector](02_vi_tri_qv_envit5_a4.svg) |

## Cách đọc

- **Xanh lục:** phép chiếu có LoRA; chỉ các ma trận A/B được học. Trọng số nền của chính phép chiếu đó vẫn giữ cố định khi train.
- **Xám:** trọng số nền hoặc phép chiếu không gắn LoRA, giữ cố định khi train.
- **Xanh lam:** đầu vào, xử lý hoặc đầu ra. **Vàng:** giới hạn kết luận.

Trang 1 minh họa một phép chiếu q hoặc v của cấu hình đã dùng. Đầu vào 768 chiều đi qua A để còn 4 chiều, qua B để trở lại 768 chiều; r=4 không phải số block của model. Hệ số alpha/r=8/4=2 cố định trong cấu hình này. Cùng đầu vào còn đi qua trọng số nền W; hai nhánh được cộng lại. Merge gộp phần đã học vào trọng số của **bản xuất mới**, không huấn luyện thêm. Đây là cơ chế LoRA chuẩn và khả năng merge được mô tả trong [tài liệu PEFT](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora).

Trang 2 chỉ minh họa vị trí LoRA, không mô tả đầy đủ mọi phép toán của T5. Trong self-attention (tự chú ý), q/k/v được tạo từ cùng biểu diễn đầu vào của cụm. Trong cross-attention (chú ý chéo) của decoder, q lấy từ decoder; k/v lấy từ đầu ra encoder. q là phép chiếu tạo truy vấn, k tạo khóa để đối chiếu, v tạo thông tin để kết hợp, o chiếu ra sau bước chú ý. Xem [tài liệu T5](https://huggingface.co/docs/transformers/model_doc/t5) và các lớp `T5Attention`, `T5LayerSelfAttention`, `T5LayerCrossAttention` của thư viện đang dùng.

## Cấu hình và bằng chứng thực tế của dự án

[Loader](../../../src/core9/phase02/local_model.py) đóng băng model nền, tìm mọi lớp tuyến tính có tên cuối là q/v, gắn LoRA và kiểm rằng chỉ A/B là tham số được học. [Cấu hình](../../../configs/phase02/teacher.json) ghi `target_modules=[q,v]`, r4, alpha8, dropout0, bias none. Bộ xuất còn đối chiếu cấu hình thực thi đã lưu trong handoff của run, không dùng cờ mặc định `execution_enabled=false` để suy lần train thật chưa chạy.

[Nguồn cấu hình đã đối chiếu](nguon_va_cau_hinh.json) lưu ref/hash metadata checkpoint và model config:

- EnViT5 nguồn có 12 block encoder và 12 block decoder.
- Encoder self-attention: 12 × 2 = 24 vị trí q/v.
- Decoder self-attention: 12 × 2 = 24 vị trí q/v.
- Decoder cross-attention: 12 × 2 = 24 vị trí q/v.
- Tổng cộng 72 phép chiếu được gắn LoRA, tương ứng 144 ma trận A/B, khớp danh sách `trainable` trong checkpoint đã chọn. Một adapter chung chứa nhiều cặp A/B; con số 72 không phải số model hoặc số block.

**Đây là cấu hình đã chọn và đã thực thi. Chưa có so sánh thực nghiệm các vị trí gắn để chứng minh q/v tốt nhất trong dự án.** Hình không khẳng định q/v luôn tốt hơn k/o, gắn thêm các lớp khác, hoặc cấu hình khác. Số vị trí đúng chỉ xác nhận cấu trúc, không chứng minh chất lượng hay lợi ích tài nguyên.

[Notebook chuẩn bị/train LoRA](../../../notebooks/ban_doc_20261209/phase02/02_chuan_bi_va_train_lora.ipynb) · [Notebook merge](../../../notebooks/ban_doc_20261209/phase02/03_merge_lora_vao_envit5.ipynb) · [Kết quả Phase 2](../../phase02/current/COMPLETION.md).

## Tái tạo và kiểm tra

[xuat_so_do_lora.py](xuat_so_do_lora.py) là nguồn nội dung và bố cục, dùng ReportLab/Arial để xuất cùng nội dung thành PDF/SVG; không import hoặc nạp model. [layout.json](layout.json) giữ vị trí chữ và đường nối. Script từ chối ghi đè PDF đã có; khi sửa cần phiên xuất mới hoặc lưu bản nháp mới riêng trước. Các font phải có trên máy xuất; không phát hành kèm file font của Windows.

Bằng chứng render, kiểm kích thước A4, nội dung, nguồn cấu hình và bảo toàn nằm tại `artifacts/phase02/lora-diagrams-20261209-001/`. Không thay dữ liệu, weights, notebook cũ hoặc pin/bằng chứng lịch sử để cập nhật sơ đồ.
