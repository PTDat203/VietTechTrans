# Phase 1 - Dataset và glossary, phiên hiện tại

**Ghi chú hiện hành08/12/2026:** sơ đồ, PDF đi kèm và các nhãn trạng thái trong bản này phản ánh mốc04/12/2026; “phiên hiện tại” trong tiêu đề là phiên được ghi nhận khi đó. Hiện nay matcher Python và lookup đã có ở Phase3; UI/API/tích hợp Phase4 chưa triển khai. Xem [tổng kết Phase3](../phase03/current/COMPLETION.md). Bản Markdown trước ghi chú được giữ nguyên byte trong [snapshot](../../artifacts/docs-followup-20261208-001/before/docs/phase01/so_do_quy_trinh.md); không sửa PDF, Mermaid hoặc output cũ để phản ánh trạng thái mới.

Sơ đồ từ trên xuống dưới; bản PDF đi kèm là một trang A4 dọc, khung cách mép giấy 15 mm. Mốc đối chiếu: 04/12/2026. `[ĐÃ]`: đã thực hiện theo artifact; `[TẠM]`: đã có kết quả một phần, chưa hoàn tất toàn bộ glossary.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"14px","lineColor":"#54636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":16,"rankSpacing":9,"padding":3,"wrappingWidth":500,"diagramPadding":2}}}%%
flowchart TD
  H0["[ĐÃ] Nguồn thật đủ điều kiện"] --> H1["[ĐÃ] Kiểm quyền / credit / provenance"]
  H1 --> H2["[ĐÃ] Chọn không trùng; khóa validation/test"]
  H2 --> T0["[ĐÃ] AI sinh raw theo ba group"]
  T0 --> T1["[ĐÃ] Lưu batch / manifest dataset"]
  T1 --> T2["[ĐÃ] Làm sạch và audit - 10 bước (1-10)"]
  H2 -.->|So trùng| T2
  T2 --> T3["[ĐÃ] Báo số vào / giữ / loại"]
  T3 --> T4["[ĐÃ] Chốt train theo số thực tế"]
  H2 --> E["[ĐÃ] Xuất và kiểm ba split"]
  T4 --> E
  T4 --> G0["[ĐÃ] Clean train hai group IT<br/>Chia batch / template"]
  G0 --> G1["[TẠM] Glossary (G1-G4)<br/>Package r02 và reader"]
  classDef done fill:#edf4f7,stroke:#405b6b,color:#172731,stroke-width:1.3px;
  classDef partial fill:#fff7e7,stroke:#755b2a,color:#33291b,stroke-width:1.3px,stroke-dasharray:5 3;
  class H0,H1,H2,T0,T1,T2,T3,T4,E,G0 done;
  class G1 partial;
```

## Làm sạch và audit - đúng 10 tên bước trong WORKFLOW

1. **Tiếp nhận raw.**
2. **Kiểm tra cấu trúc và nhãn group.**
3. **Audit trước làm sạch.**
4. **Loại lỗi cơ học rõ ràng.**
5. **Chuẩn hóa và bảo toàn nội dung kỹ thuật.**
6. **Loại cặp trùng holdout.**
7. **Loại cặp trùng train.**
8. **Loại cặp chỉ chứa địa chỉ URL/email.**
9. **Ghi clean và cập nhật số lượng.**
10. **Audit sau làm sạch và đối soát số lượng.**

## Glossary - quy trình con G1-G4

G1. AI hỗ trợ tìm và định nghĩa thuật ngữ IT (EN/VI độc lập).

G2. Python kiểm contract; gộp trùng ngôn ngữ + term, giữ mục đầu.

G3. Sửa có phạm vi, giữ lịch sử; giữ định nghĩa sửa, chặn khóa đã loại.

G4. Package và reader riêng; chỉ phục vụ tra cứu sau dịch, không train/sinh B.


Chỉ danh từ/cụm danh từ mang nghĩa IT từ clean train của hai group IT. Mỗi entry có term, language, translation, groups và hai định nghĩa EN/VI ngắn; hai mục EN và VI độc lập. Định nghĩa mỗi ngôn ngữ tối đa 8 từ/64 ký tự. Không dùng General hoặc holdout làm nguồn glossary. Bản sửa hiện hành giữ hai định nghĩa đã sửa và chặn bốn khóa đã loại khi cập nhật tiếp.

## Điều kiện và kết quả

- **Ba group:** General: ngôn ngữ đời thường; it_communication: giao tiếp IT; it_technical: giải thích / hướng dẫn kỹ thuật IT.
- **Holdout:** Hai hướng dùng cùng membership. Test không development; giữ quyền, credit, locator và context. Không chia ngẫu nhiên lại sau clean.
- **Làm sạch:** Exact xét cả EN và VI sau chuẩn hóa; NFC bảo toàn literal. Mỗi cặp loại có một nguyên nhân chính. Kiểm cơ học không chứng minh nghĩa.
- **Dừng / tiếp tục:** Batch lỗi hoặc giữ thêm 0 cặp: dừng. Lỗi local giữ pending; xử lý lại batch pending cùng target/hash. Batch đã commit không cộng lại.

- Chốt/xuất theo accepted-clean thực tế: dữ liệu không rỗng, không pending/stop và integrity đạt; không có điều kiện phải đủ số kế hoạch hoặc nhánh tự sinh bù.
- Dataset đã xuất: **71.791 train + 4.000 validation + 4.000 test = 79.791 cặp**; raw 72.000 cặp không đồng nghĩa clean.
- Glossary **v50/r02: 3.105 mục (1.687 EN / 1.418 VI), 50/240 batch, complete=false**. Chưa duyệt nghĩa toàn bộ; sửa có phạm vi không chứng minh tất cả mục đúng nghĩa.
- **Ghi nhận tại mốc04/12/2026:** đây là phiên được ghi nhận khi đó, không nhận 240 batch glossary đã hoàn tất. Bộ tìm khớp/UI chưa triển khai tại mốc đó; reader/package không đồng nghĩa đã tích hợp tra cứu giao diện. Cập nhật08/12: matcher Python/lookup đã có ở Phase3, UI/API/Phase4 chưa triển khai.

## Căn cứ local và giới hạn đối chiếu

- [Rule 10 bước / group / chốt theo số thực](current/WORKFLOW.md)
- [API / atomic / replay / reader r02](current/IMPLEMENTATION.md)
- [Trạng thái Phase 1](current/STATUS.md)
- [Rule glossary](current/GLOSSARY.md)
- [Manifest dataset đã xuất](../../exports/phase01/manual-v1/manifest.json)
- [Active holdout](../../configs/phase01/active_holdout.json)
- [Active glossary](../../configs/phase01/active_glossary.json)
- [Package glossary r02](../../data/glossary/dataset_ver_1/corrections/r02/package.json)
- [Gói phiên Phase 1 bất biến](../../exports/phase01/session-20261204-v1/manifest.json)

Hash payload của manifest dataset: `23597c38cfb3eb3db172a0ef97fcdc05f57302aa04cb945dd849eb277b2c020c`.

Hash payload glossary r02: `64b4d8fbbbfaeab16e2b3f36e40b1ae304555057757653f52f75f63a370c8bff`.

Một số đoạn triển khai legacy còn ghi chưa có export/glossary thật; đây là mô tả mốc cũ, trái artifact hiện có. Sơ đồ lấy kết quả từ manifest đã xuất, active binding và r02, đối chiếu phần trạng thái mới nhất. Không sửa các tài liệu/bằng chứng cũ để làm khớp sơ đồ. Chỉ đọc tài liệu, config và artifact bất biến; không chạy lại pipeline/kernel hoặc ghi dữ liệu.

## Bản in

PDF đi kèm dùng A4 dọc 210 × 297 mm, khung cách mép 15 mm; font Arial được nhúng. Chữ chú giải tối thiểu 10,1 pt, chữ sơ đồ 10,5 pt. In ở 100% / Actual size, không dùng Fit to page. Mermaid được parse và render bằng thư viện local; bố cục trang in được kiểm riêng.
