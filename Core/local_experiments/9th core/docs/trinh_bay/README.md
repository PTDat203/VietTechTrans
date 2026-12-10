# Ba sơ đồ chính của Phase 1–3

Mỗi phase dùng **một sơ đồ hoàn chỉnh**, có PNG để xem và PDF một trang A4 để in. File chính đặt trong thư mục từng phase; `trinh_bay` chỉ dẫn tới chúng, không tạo thêm bản sao.

| Phase | PNG | PDF A4 | Thuyết minh |
|---|---|---|---|
| 1 — Dữ liệu và glossary | [Mở PNG](../phase01/so_do_phase01.png) | [Mở PDF](../phase01/so_do_phase01.pdf) | [PHASE01](PHASE01.md) |
| 2 — Fine-tune EnViT5 bằng LoRA | [Mở PNG](../phase02/so_do_phase02.png) | [Mở PDF](../phase02/so_do_phase02.pdf) | [PHASE02](PHASE02.md) |
| 3 — Teacher 12/12 → A10/10 | [Mở PNG](../phase03/so_do_phase03.png) | [Mở PDF](../phase03/so_do_phase03.pdf) | [PHASE03](PHASE03.md) |

[Bộ notebook 09 đủ ba phase](../../notebooks/ban_doc_20261209/README.md) · [Chú giải notebook](NOTEBOOK.md) · [Tra thuật ngữ](THUAT_NGU.md) · [Bàn giao](BAN_GIAO.md).

## Cách đọc và in

Mỗi sơ đồ có sáu mốc tương ứng notebook 01–06 của bộ 09. Phase 1 chứa đủ 10 bước làm sạch và tách dataset/glossary. Phase 2 giải thích LoRA/q/v, train/merge và so sánh baseline. Phase 3 chỉ rõ mapping nguồn–đích, chép trọng số, chất lượng/tài nguyên/glossary và bàn giao.

PNG 200 dpi, kích thước 1.654 × 2.339 pixel. In PDF khổ A4 dọc ở kích thước 100%. Xanh lam là đầu vào/xử lý, vàng là mốc kiểm hoặc giới hạn, xanh lục là kết quả đã có. Phase 1 dùng vàng cho glossary còn hoàn thiện. Nội dung là kết quả đã lưu, không phải thao tác chạy lại dữ liệu/model.

## Sơ đồ cũ

Các bộ tổng quan bảy trang, SVG từng trang, hai trang LoRA, sơ đồ mapping A10/10 và nguồn vẽ cũ đã chuyển nguyên byte vào [nháp](nháp/README.md). Bảng chuyển đường dẫn/hash phục vụ các tham chiếu cũ; không sửa/repin manifest đã khóa. Sơ đồ chuyên sâu cũ vẫn có thể đọc trong nháp khi cần xem chi tiết, không phải sơ đồ chính thứ hai của mỗi phase.

## Nguồn vẽ và kiểm

Nguồn SVG/JSON và mã xuất nằm trong `docs/phase01/current/so_do_phase01/`, `docs/phase02/current/so_do_phase02/`, `docs/phase03/current/so_do_phase03/`. [Hồ sơ kiểm Phase 1](../../artifacts/phase01/single-diagram-20261209-001/README.md), [hồ sơ Phase 2/3 và sắp xếp trinh_bay](../../artifacts/single-diagrams-phase02-03-20261209-001/README.md). Dữ liệu, model, notebook và bằng chứng cũ được giữ nguyên.
