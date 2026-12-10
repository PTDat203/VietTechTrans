# Quy trình khái quát Phase 2 - Huấn luyện và bàn giao teacher

Mỗi khối trình bày việc chính và kết quả dùng cho bước sau, tham khảo cách bố trí dọc của Student v1. Đây là sơ đồ phương pháp, không phải báo cáo tiến độ; không ghi số lượng, recipe chi tiết, hash hoặc trạng thái chạy.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"16px","lineColor":"#53636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":24,"rankSpacing":10,"padding":6,"wrappingWidth":540,"diagramPadding":4}}}%%
flowchart TD
  A["1. Kiểm tra dữ liệu đầu vào<br/>Đọc dataset và kiểm manifest<br/>Kết quả: các split đúng phiên bản"]
  A --> B["2. Chuẩn bị mô hình và môi trường<br/>Xác định pretrained, tokenizer và cấu hình<br/>Kết quả: bộ điều kiện chạy được cố định"]
  B --> C["3. Kiểm thử trước huấn luyện<br/>Audit token, kiểm GPU và phục hồi checkpoint<br/>Đánh giá baseline trên validation<br/>Kết quả: cấu hình chạy và mốc so sánh"]
  C --> D["4. Huấn luyện teacher hai hướng<br/>Một LoRA chung, chỉ học từ train<br/>Kết quả: checkpoint và nhật ký huấn luyện"]
  D --> E["5. Đánh giá và chọn checkpoint<br/>Validation cùng quy trình đánh giá baseline<br/>Kết quả: checkpoint được chọn có căn cứ"]
  D -.->|Tạm dừng| P["Lưu checkpoint đầy đủ<br/>Xác nhận đã dừng"]
  P -.->|Tiếp tục| D
  E --> F["6. Hợp nhất và khóa teacher<br/>Merge vào đúng base, lưu và nạp lại<br/>Validation khớp chính xác mới khóa<br/>Kết quả: teacher và cấu hình đã khóa"]
  F -->|Kiểm đạt| G["7. Đánh giá cuối và bàn giao<br/>Test model gốc và teacher đã khóa<br/>Kết quả: báo cáo và teacher cho Phase 3"]
  F -->|Không khớp| X["Dừng và giữ bằng chứng"]
  classDef main fill:#edf4f7,stroke:#405b6b,color:#182b35,stroke-width:1.4px;
  classDef control fill:#fff8eb,stroke:#75603e,color:#352e22,stroke-width:1.3px,stroke-dasharray:5 3;
  classDef output fill:#f1f5f1,stroke:#556d57,color:#273c29,stroke-width:1.4px;
  class A,B,C,D,E,F main;
  class P,X control;
  class G output;
```

## Chú giải

- Chỉ train cập nhật LoRA; base đóng băng. Validation dùng đánh giá/chọn checkpoint, test chỉ sau khi teacher đã khóa.
- Model gốc, checkpoint và teacher sau hợp nhất được đánh giá cùng một quy trình.
- Có lỗi: dừng, giữ bằng chứng. Tiếp tục train từ checkpoint đầy đủ, không khởi tạo lại từ đầu; bản merged không thay checkpoint phục hồi.
- Glossary là gói tra cứu riêng sau dịch, không đưa vào train, decoding hoặc sửa bản dịch.

- 9th core dùng một EnViT5 pretrained và một LoRA chung EN→VI/VI→EN; không khảo sát lại nhiều candidate hoặc chọn hai Core riêng như Student v1.
- Kiểm trước train gồm audit token, GPU, save-reload/pause-resume và baseline validation. Probe nhỏ không thay kết quả full train.
- Validation giữ cùng membership, tokenizer, decoding và metric; output chạm cap theo record_and_score, không bỏ mẫu/sửa output. Sinh thiếu EOS dưới cap vẫn dừng.
- Pause ở ranh giới update sau lưu đầy đủ adapter/optimizer/scheduler/scaler/RNG/sampler/cursor và binding. Crash chỉ phục hồi checkpoint hoàn tất gần nhất. Nhánh pause thuộc runner train, không mô tả resume giữa chừng của merge/test.
- Huấn luyện LoRA và merge là hai bước khác nhau. Sau merge phải lưu/nạp độc lập rồi đối chiếu output và metric validation khớp chính xác trước khóa; sai khác thì dừng, không tự nới ngưỡng.
- Test chỉ dùng báo cáo sau khóa, không quay lại chọn checkpoint/cấu hình. Bàn giao đúng teacher merged đã kiểm/khóa/test cùng tokenizer, cấu hình và bằng chứng.

## Tài liệu tham khảo

- Rule của 9th core: [WORKFLOW](current/WORKFLOW.md), [vận hành](current/OPERATIONS.md).
- Chi tiết triển khai và trạng thái thực tế: [IMPLEMENTATION](current/IMPLEMENTATION.md), [STATUS](current/STATUS.md).
- Tham khảo cách trình bày: [sơ đồ Phase 2 Student v1](../../../../docs/phase_02/workflow.svg), [mô tả quy trình Student v1](../../../../docs/phase_02/workflow.md). Không áp screening nhiều model, hai Core hoặc tập General ngoài miền sang 9th core.
- [Bản sơ đồ có trạng thái chi tiết trước đây](so_do_quy_trinh.md) được giữ nguyên.

PDF cùng tên: một trang A4 dọc 210 × 297 mm, khung 15 mm; font Arial nhúng. In ở 100% / Actual size.
