# Quy trình khái quát Phase 1 - Chuẩn bị dataset và glossary

Mỗi khối trình bày việc chính và kết quả dùng cho bước sau, tham khảo cách bố trí dọc của Student v1. Đây là sơ đồ phương pháp, không phải báo cáo tiến độ; không ghi số lượng, hash, phiên bản glossary hoặc trạng thái chạy.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"16px","lineColor":"#53636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":24,"rankSpacing":10,"padding":6,"wrappingWidth":540,"diagramPadding":4}}}%%
flowchart TD
  A["1. Chuẩn bị validation/test<br/>Kiểm nguồn thật, quyền sử dụng và tính không trùng<br/>Kết quả: validation/test được khóa"]
  A --> B["2. Tiếp nhận dữ liệu raw<br/>AI cung cấp cặp EN-VI theo ba group<br/>Kết quả: batch raw và manifest dữ liệu"]
  B --> C["3. Làm sạch và audit<br/>Python kiểm tra, chuẩn hóa và loại trùng<br/>Kết quả: clean train và thống kê giữ/loại"]
  C --> D["4. Chốt tập train<br/>Kiểm tính nhất quán, ghi nhận số lượng thực tế<br/>Kết quả: clean train đã chốt"]
  D --> E["5. Xuất và kiểm dataset<br/>Giữ nguyên validation/test đã khóa<br/>Kết quả: train / validation / test"]
  D --> G["6. Tạo glossary IT<br/>Từ clean train hai group IT<br/>AI hỗ trợ tìm và định nghĩa EN/VI<br/>Python kiểm, gộp trùng và giữ lịch sử<br/>Kết quả: gói glossary riêng"]
  E --> O["Bàn giao dataset cho Phase 2"]
  G --> Q["Glossary chỉ dùng tra cứu sau dịch"]
  classDef main fill:#edf4f7,stroke:#405b6b,color:#182b35,stroke-width:1.4px;
  classDef glossary fill:#fff8eb,stroke:#75603e,color:#352e22,stroke-width:1.4px;
  classDef output fill:#f1f5f1,stroke:#556d57,color:#273c29,stroke-width:1.4px;
  class A,B,C,D,E main;
  class G glossary;
  class O,Q output;
```

## Chú giải

- General: ngôn ngữ đời thường. Hai group IT: giao tiếp IT và kỹ thuật IT.
- Validation/test khóa trước train; hai hướng dùng cùng membership. Không chia ngẫu nhiên lại sau làm sạch.
- Làm sạch theo 10 bước trong WORKFLOW; báo số vào/giữ/loại và chốt train theo số thực tế.
- Glossary lấy từ clean train hai group IT, tách khỏi dữ liệu huấn luyện; không tham gia sinh hoặc sửa bản dịch.

- Giữ nguyên raw và nguồn gốc dữ liệu; kiểm quyền/credit, locator/context và development của holdout. Test không development.
- Cleaner không dịch lại, không gán group lại; exact xét cả EN và VI sau chuẩn hóa, bảo toàn literal. Lỗi batch hoặc zero-progress thì dừng; lỗi local giữ pending.
- Khi chốt/xuất: dữ liệu không rỗng, không pending/stop và integrity đạt. Không tự sinh bù hoặc đòi đạt số kế hoạch.
- Glossary: AI hỗ trợ tìm và định nghĩa thuật ngữ IT, Python kiểm contract và giữ mục nhận đầu khi trùng theo ngôn ngữ + term chuẩn hóa. Bản sửa giữ lịch sử, giữ định nghĩa sửa và chặn khóa đã loại. Không coi package có sẵn là đã duyệt nghĩa toàn bộ.

## Tài liệu tham khảo

- Rule của 9th core: [WORKFLOW](current/WORKFLOW.md), [GLOSSARY](current/GLOSSARY.md).
- Chi tiết triển khai và trạng thái thực tế: [IMPLEMENTATION](current/IMPLEMENTATION.md), [STATUS](current/STATUS.md).
- Tham khảo cách trình bày: [sơ đồ Phase 1 Student v1](../../../../docs/phase_01/workflow.svg). Không lấy rule phân nhóm, split, tập ngoài miền hoặc gate của Student v1 áp sang 9th core.
- [Bản sơ đồ có trạng thái chi tiết trước đây](so_do_quy_trinh.md) được giữ nguyên.

PDF cùng tên: một trang A4 dọc 210 × 297 mm, khung 15 mm; font Arial nhúng. In ở 100% / Actual size.
