# AI và nguồn gốc nội dung

Ghi nhận ngày 08/12/2026 về nguồn dữ liệu và phạm vi công cụ hỗ trợ.

| Phạm vi | Vai trò thực tế đã ghi | Nơi đối chiếu |
|---|---|---|
| Sinh raw train | AI sinh cặp Anh–Việt theo ba nhóm; Python xử lý và ghi số giữ thực tế | [WORKFLOW Phase 1](phase01/current/WORKFLOW.md), [manifest raw](../data/datasets/dataset_ver_1/manifest.json) |
| Xây glossary | AI hỗ trợ tìm thuật ngữ/translation/định nghĩa từ clean train IT theo batch gửi thủ công; Python chia batch, kiểm cấu trúc và đóng gói | [GLOSSARY](phase01/current/GLOSSARY.md), [package r02](../data/glossary/dataset_ver_1/corrections/r02/package.json) |
| Soạn, rà tài liệu và hỗ trợ phát triển | Có sử dụng trợ lý hỗ trợ soạn/rà tài liệu và phát triển dự án | [Hồ sơ rà soát](../artifacts/audit-ai-framework-20261208-001/README.md), [bản trước biên tập](../artifacts/editorial-a4-20261208-001/before/) |
| Review 60 mẫu validation Phase 3 | Trợ lý đối chiếu theo ủy quyền; 40 acceptable/20 problem. Không phải chủ dự án tự chấm từng câu hoặc đánh giá người độc lập | [Quyết định review](../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md) |

Teacher và student là các model của hệ dịch. Các bước làm sạch, kiểm hash, ghi checkpoint, chép trọng số và tra thuật ngữ do mã Python thực hiện.

Glossary mới 50/240 batch, chưa duyệt nghĩa toàn bộ. Kiểm cấu trúc hoặc khớp từ không thay duyệt nghĩa.

Hồ sơ hiện chưa có quy định khai báo AI của đơn vị tiếp nhận; cần đối chiếu riêng khi có quy định cụ thể.
