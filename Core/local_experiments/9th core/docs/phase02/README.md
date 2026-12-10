# Phase 2: huấn luyện và bàn giao teacher

## Chọn sơ đồ để trình bày

**Một sơ đồ Phase 2 hoàn chỉnh:** [PNG](so_do_phase02.png) · [PDF một trang A4](so_do_phase02.pdf). PNG 200 dpi, 1.654 × 2.339 pixel; in PDF A4 dọc ở 100%. Sơ đồ có đủ sáu mốc của notebook bộ 09 và các kết quả/giới hạn đã lưu.

![Sơ đồ Phase 2](so_do_phase02.png)

Các phiên bản theo mốc được giữ ở [nháp](nháp/README.md), có bảng chuyển đường dẫn/hash. Không sửa manifest/proof cũ theo vị trí mới. Mã vẽ và SVG đặt trong `current/so_do_phase02/` để thư mục đọc chỉ có một PDF cùng PNG.

## Tài liệu chi tiết

**Bộ trình bày 09/12:** [sáu notebook Phase 2](../../notebooks/ban_doc_20261209/phase02/README.md) · [sơ đồ A4 đồng bộ](../trinh_bay/README.md). Notebook nguồn bên dưới giữ để đối chiếu phương thức kiểm theo mốc.

Phase 2 đã hoàn tất ngày 07/12/2026. Teacher EnViT5 được fine-tune bằng một LoRA chung cho hai hướng dịch, sau đó merge, tức gộp adapter vào trọng số nền, để xuất snapshot ORIGINAL đầy đủ. Khi nạp snapshot này không cần adapter rời.

Teacher ORIGINAL đã khóa, test và bàn giao cho Phase 3. Test có 8.000 đầu ra mỗi model, gồm model gốc và teacher, tổng 16.000 đầu ra. **Metric tổng của teacher thấp hơn model gốc ở cả hai hướng**; hoàn tất huấn luyện không đồng nghĩa chất lượng tốt hơn. [Kết quả và manifest](current/COMPLETION.md).

| Cần tìm | Tài liệu |
|---|---|
| Đầu vào → xử lý → đầu ra, thông số và kết quả | [Bản trình bày hiện hành](../trinh_bay/PHASE02.md) |
| Sơ đồ đầy đủ theo A4 | [PNG chính](so_do_phase02.png), [PDF A4](so_do_phase02.pdf) |
| Cơ chế LoRA và vị trí gắn q/v | [Sơ đồ chính, mốc 02–03](so_do_phase02.pdf) |
| Phương pháp và quy tắc | [WORKFLOW](current/WORKFLOW.md) |
| Cấu hình, dữ liệu và số bước train | [PREPARATION](current/PREPARATION.md) |
| Theo dõi, dừng lỗi, pause/resume | [OPERATIONS](current/OPERATIONS.md) |
| Chọn ORIGINAL và chênh lệch trước/sau merge | [MERGE_COMPARISON](current/MERGE_COMPARISON.md) |
| Vì sao test dùng source605 | [TEST_SOURCE_POLICY](current/TEST_SOURCE_POLICY.md) |
| Kết quả, hash và giới hạn bàn giao | [COMPLETION](current/COMPLETION.md) |
| Mã nguồn, backend và phạm vi kiểm | [IMPLEMENTATION](current/IMPLEMENTATION.md), [BACKEND](current/BACKEND.md) |
| Trạng thái theo mốc | [STATUS](current/STATUS.md), [các mốc đã hoàn tất](current/REMAINING_STAGES.md) |
| Notebook và cách đọc output cũ | [Notebook Phase 2](../../notebooks/phase02/README.md) |
| Các lệnh CMD đã dùng | [AFTER_STAGE5](current/AFTER_STAGE5.md), [RUN_FROM_CMD](current/RUN_FROM_CMD.md) |

ORIGINAL khác 35/8.000 đầu ra so với base+adapter trước merge trên validation (0,4375%). Đây là báo cáo chênh lệch, không còn là điều kiện đạt/trượt do phải giống hệt. [Sơ đồ v5](nháp/so_do_quy_trinh_khai_quat_v5.md) giữ mốc nội dung 07/12; v1–v4, bản chi tiết 04/12 và PDF/ảnh cũ giữ lịch sử. Sơ đồ chính hiện hành là PDF/PNG một trang ở đầu trang này.

Merge A của Phase 2 là nhánh thử cách merge, khác A10/10 của Phase 3. Merge A đã chạy nhưng không chọn; base+LoRA riêng và teacher v2.1 chưa kích hoạt. [Phương án phụ](supplementary/README.md), [kế hoạch v2.1](current/TEACHER_V2_1_PLAN.md), [các lựa chọn train](current/TRAIN_OPTIONS.md), [kiểm runner CPU theo mốc](current/RUNNER_CPU.md).

Glossary là gói tra cứu sau dịch, không tham gia train hoặc sinh câu. [Quy trình glossary](current/GLOSSARY.md).

Config mặc định vẫn đóng; profile CMD pin riêng cấu hình đã dùng. Không đổi profile hoặc chạy lại model để cập nhật tài liệu. Các cờ exact/accepted=false và lỗi test legacy được giữ trong bằng chứng cũ, không sửa theo tiêu chí mới.
