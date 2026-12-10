# PHASE 2 · HUẤN LUYỆN TEACHER

Khối vuông là bước xử lý; khối chữ nhật bo góc là kết quả. Các bước giữ nguyên phương pháp của 9th core.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"14px","lineColor":"#53636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":24,"rankSpacing":20,"padding":3,"wrappingWidth":540,"diagramPadding":4},"themeCSS":".edgeLabel .background { fill:#ffffff !important; opacity:1 !important; } .edgeLabel:has(.label[data-id=\"L_D_P_0\"]) { translate:-44px 0px; } .edgeLabel:has(.label[data-id=\"L_P_D_0\"]) { translate:36px 0px; } .edgeLabel:has(.label[data-id=\"L_F_RF_0\"]) { translate:-41px 0px; } .edgeLabel:has(.label[data-id=\"L_F_X_0\"]) { translate:51px 0px; } "}}%%
flowchart TD
  A["1. Kiểm tra dữ liệu đầu vào<br/>Đọc dataset và kiểm manifest"]
  A --> RA("các split đúng phiên bản")
  RA --> B["2. Chuẩn bị mô hình và môi trường<br/>Xác định pretrained, tokenizer và cấu hình"]
  B --> RB("bộ điều kiện chạy được cố định")
  RB --> C["3. Kiểm thử trước huấn luyện<br/>Audit token, kiểm GPU và phục hồi checkpoint<br/>Đánh giá baseline trên validation"]
  C --> RC("cấu hình chạy và mốc so sánh")
  RC --> D["4. Huấn luyện teacher hai hướng<br/>Một LoRA chung, chỉ học từ train"]
  D --> RD("checkpoint và nhật ký huấn luyện")
  RD --> E["5. Đánh giá và chọn checkpoint<br/>Validation cùng quy trình đánh giá baseline"]
  D -.->|Tạm dừng| P["Lưu checkpoint đầy đủ<br/>Xác nhận đã dừng"]
  P -.->|Tiếp tục| D
  E --> RE("checkpoint được chọn có căn cứ")
  RE --> F["6. Hợp nhất và khóa teacher<br/>Merge vào đúng base, lưu và nạp lại<br/>Validation khớp chính xác mới khóa"]
  F -->|Kiểm đạt| RF("teacher và cấu hình đã khóa")
  F -->|Không khớp| X["Dừng và giữ bằng chứng"]
  RF --> G["7. Đánh giá cuối và bàn giao<br/>Test model gốc và teacher đã khóa"]
  G --> RG("báo cáo và teacher cho Phase 3")
  classDef main fill:#DCEBFA,stroke:#2F5D8A,color:#1F2937,stroke-width:1.4px;
  classDef control fill:#DCEBFA,stroke:#2F5D8A,color:#1F2937,stroke-width:1.3px,stroke-dasharray:5 3;
  classDef output fill:#FFE7C2,stroke:#A65E00,color:#1F2937,stroke-width:1.4px;
  class A,B,C,D,E,F,G main;
  class P,X control;
  class RA,RB,RC,RD,RE,RF,RG output;
```

[Quy trình chuẩn](current/WORKFLOW.md) · [Bản khái quát trước](so_do_quy_trinh_khai_quat.md) · [Tham khảo bố cục Student v1](../../../../docs/phase_02/workflow.svg).

Bản in: A4 dọc 210 × 297 mm, khung 15 mm; in 100% / Actual size. Phần chú giải dưới sơ đồ đã bỏ khỏi bản này.
