# PHASE 1 · CHUẨN BỊ DỮ LIỆU

Khối vuông là bước xử lý; khối chữ nhật bo góc là kết quả. Các bước giữ nguyên phương pháp của 9th core.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"16px","lineColor":"#53636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":24,"rankSpacing":24,"padding":3,"wrappingWidth":540,"diagramPadding":4}}}%%
flowchart TD
  A["1. Chuẩn bị validation/test<br/>Kiểm nguồn thật, quyền sử dụng và tính không trùng"]
  A --> RA("Kết quả: validation/test được khóa")
  RA --> B["2. Tiếp nhận dữ liệu raw<br/>AI cung cấp cặp EN-VI theo ba group"]
  B --> RB("Kết quả: batch raw và manifest dữ liệu")
  RB --> C["3. Làm sạch và audit<br/>Python kiểm tra, chuẩn hóa và loại trùng"]
  C --> RC("Kết quả: clean train và thống kê giữ/loại")
  RC --> D["4. Chốt tập train<br/>Kiểm tính nhất quán, ghi nhận số lượng thực tế"]
  D --> RD("Kết quả: clean train đã chốt")
  RD --> E["5. Xuất và kiểm dataset<br/>Giữ nguyên validation/test đã khóa"]
  E --> RE("Kết quả: train / validation / test<br/>Bàn giao dataset cho Phase 2")
  RD --> G["6. Tạo glossary IT<br/>Từ clean train hai group IT<br/>AI hỗ trợ tìm và định nghĩa EN/VI<br/>Python kiểm, gộp trùng và giữ lịch sử"]
  G --> RG("Kết quả: gói glossary riêng<br/>Chỉ dùng tra cứu sau dịch")
  classDef main fill:#DCEBFA,stroke:#2F5D8A,color:#1F2937,stroke-width:1.4px;
  classDef glossary fill:#DCEBFA,stroke:#2F5D8A,color:#1F2937,stroke-width:1.4px;
  classDef output fill:#FFE7C2,stroke:#A65E00,color:#1F2937,stroke-width:1.4px;
  class A,B,C,D,E main;
  class G glossary;
  class RA,RB,RC,RD,RE,RG output;
```

[Quy trình chuẩn](current/WORKFLOW.md) · [Bản khái quát trước](so_do_quy_trinh_khai_quat.md) · [Tham khảo bố cục Student v1](../../../../docs/phase_01/workflow.svg).

Bản in: A4 dọc 210 × 297 mm, khung 15 mm; in 100% / Actual size. Phần chú giải dưới sơ đồ đã bỏ khỏi bản này.
