# Phase 2 — teacher merged original

Bản nội dung cập nhật07/12/2026 theo [quyết định mới](current/MERGE_COMPARISON.md). Đối chiếu trước/sau merge báo mức khác nhau trên validation, không rẽ nhánh đạt/trượt theo exact. Chọn snapshot original; merge A và không merge nằm ở [nghiên cứu phụ](supplementary/README.md). Bản này là Markdown/Mermaid, chưa xuất hoặc kiểm bố cục PDF mới.

```mermaid
flowchart TD
  A["1. Đọc dataset và kiểm manifest"] --> B["2. Pin base, tokenizer và môi trường"]
  B --> C["3. Audit, preflight và baseline validation"]
  C --> D["4. Train một LoRA chung hai hướng"]
  D --> E["5. Validation, review và chọn checkpoint"]
  D -.->|Tạm dừng| P["Lưu full checkpoint và xác nhận paused"]
  P -.->|Tiếp tục| D
  E --> F["6. Merge đúng adapter, lưu và nạp lại teacher"]
  F --> R["Báo mức khác nhau trước/sau trên validation"]
  R --> O["Chọn original: 35/8000 output khác, 0 cap-hit"]
  O --> H["Người dùng chạy prepare-release CPU: kiểm quyết định và báo chênh lệch"]
  H --> K["7. Teacher freeze2 original; prepare-test-v2 tạo test freeze3"]
  K --> T["Test-v2: pretrained và merged, mỗi model 8000 output"]
  T --> L["Handoff-v2 schema3 original cho Phase 3"]
```

Train/review/select, xuất/nạp lại và đối chiếu merge đã có kết quả thật. Prepare-release, teacher freeze2, test source-v2 freeze3, test-v2 và handoff-v2 schema3 đã hoàn tất theo [manifest thật](current/COMPLETION.md). Sơ đồ là tài liệu trình bày, không tự mở test hoặc cấp quyền chạy Phase3. Lỗi hash/binding/coverage/I/O vẫn dừng; không đổi flags/log cũ.

Giữ nguyên v1–v4, bản chi tiết04/12 và PDF/ảnh cũ làm lịch sử dưới tiêu chí lúc xuất. Không coi chúng là hướng dẫn hiện hành về điều kiện exact. [WORKFLOW](current/WORKFLOW.md) · [STATUS](current/STATUS.md) · [Các mốc còn lại](current/REMAINING_STAGES.md).
