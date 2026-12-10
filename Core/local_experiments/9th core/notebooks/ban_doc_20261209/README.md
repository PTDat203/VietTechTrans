# Bản đọc notebook ngày 09/12/2026

Đọc theo Phase 1 → 2 → 3, mỗi phase gồm sáu notebook, tổng cộng 18 notebook.

| Bộ notebook | Nội dung |
|---|---|
| [Phase 1 — Dữ liệu và bộ thuật ngữ](phase01/README.md) | Sao nguyên sáu notebook từ bản 08 đã duyệt: khóa tập đánh giá, tiếp nhận raw, làm sạch, chốt train, xuất ba tập và glossary |
| [Phase 2 — Fine-tune EnViT5 bằng LoRA](phase02/README.md) | Chuẩn bị/train LoRA, chọn checkpoint, merge ORIGINAL, so sánh baseline trên validation/test và bàn giao teacher |
| [Phase 3 — Teacher 12/12 → A10/10](phase03/README.md) | Giảm block/chép trọng số, so sánh teacher–A, tài nguyên, ví dụ glossary và bàn giao local |

Dataset Phase 1 đã bàn giao; glossary v50/r02 vẫn mới 50/240 batch, chưa duyệt nghĩa toàn bộ. Phase 2 chỉ học LoRA rồi merge vào model nền để tạo teacher ORIGINAL 12/12. Phase 3 lấy đúng teacher này để tạo A10/10, không train lại. Merge A của Phase 2 là nhánh khác với A10/10 của Phase 3.

Validation/test giữ danh sách mẫu đã khóa: mỗi tập có 4.000 cặp, mỗi model dịch hai hướng thành 8.000 đầu ra. Ba nhóm là `general`, `it_communication`, `it_technical`; `all` là tổng các nhóm, không phải nhóm thứ tư. Phase 2 ghi Δ=teacher−baseline; Phase 3 ghi Δ=A−teacher. Điểm tổng teacher giảm so baseline và A giảm tiếp so teacher; không suy từ việc chạy/chép thành công rằng chất lượng tăng.

Bàn giao Phase 3 là tham chiếu local, `portable=false`; chưa có xác nhận ứng dụng đã tiếp nhận hoặc triển khai Phase 4. Các giới hạn chất lượng và glossary tiếp tục được giữ.

Output cũ trong Phase 1 và notebook 01 Phase 2 phản ánh mốc của bản nguồn. Run All trên bộ này chỉ đọc/kiểm kết quả, không train, merge, tạo A hoặc đo GPU lại. [Kết quả kiểm cả 18 notebook và đối chiếu ba phase](../../artifacts/notebooks/review-three-phases-20261209-001/README.md) được lưu trên các bản sao thực thi riêng. Bộ 08, notebook nguồn, dữ liệu, model và bằng chứng cũ giữ nguyên.

[Sơ đồ A4 Phase 1–3](../../docs/trinh_bay/README.md) · [Cơ chế và vị trí LoRA](../../docs/phase02/README.md) · [Block giữ/bỏ và cách chép A10/10](../../docs/phase03/README.md).
