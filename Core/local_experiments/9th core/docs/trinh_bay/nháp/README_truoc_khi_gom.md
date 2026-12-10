# Sơ đồ A4 hiện hành của Phase 1–3

**Khi đọc riêng Phase 1:** dùng [một sơ đồ đầy đủ](../phase01/README.md), có PNG và PDF A4. Mười file phiên bản Phase 1 cũ đã gom vào [nháp](../phase01/nháp/README.md). Bộ bảy trang dưới đây vẫn giữ để xem liên kết cả ba phase.

[Tra thuật ngữ](THUAT_NGU.md) · [Notebook bản đọc](../../notebooks/ban_doc_20261209/README.md).

Bộ hiện hành đồng bộ folder 09: [PDF bảy trang A4 mới](dong_bo_09_20261209/so_do_phase01_03_a4.pdf), [mục lục và bảng đối chiếu đủ 18 notebook](dong_bo_09_20261209/README.md). Mỗi nhãn 01–06 trên sơ đồ mới chỉ notebook của bộ 09; một notebook có thể gồm nhiều thao tác.

Bảng dưới là **bộ sơ đồ theo mốc 08/12/2026**, giữ nguyên PDF/SVG: [PDF 7 trang cũ](so_do_phase01_03_a4.pdf). Bản này thuyết minh kết quả đã có, không phải bằng chứng thực nghiệm mới. Giữ nguyên các sơ đồ/PDF cũ theo mốc, không xuất đè hoặc repin chúng.

| Trang PDF | Nội dung | Nguồn SVG có thể mở riêng | Giải thích và bằng chứng |
|---|---|---|---|
| 1 | Tổng quan nối Phase 1 → 2 → 3 | [Tổng quan](00_tong_quan.svg) | [Tra cứu chung](../TRINH_BAY_DU_AN.md) |
| 2 | Phase 1: dataset và nhánh glossary | [Dataset/glossary](01_dataset.svg) | [Phase 1](PHASE01.md) |
| 3 | Phase 1: đủ 10 bước làm sạch | [Làm sạch](02_lam_sach.svg) | [WORKFLOW](../phase01/current/WORKFLOW.md) |
| 4 | Phase 2: fine-tune LoRA và teacher ORIGINAL | [Teacher](03_teacher.svg) | [Phase 2](PHASE02.md) |
| 5 | Phase 2: đối chiếu merge, khóa, test, handoff | [Bàn giao teacher](04_teacher_ban_giao.svg) | [COMPLETION](../phase02/current/COMPLETION.md) |
| 6 | Phase 3: tạo A, kiểm, validation, tài nguyên/lookup | [A10/10](05_a10.svg) | [Phase 3](PHASE03.md) |
| 7 | Phase 3: test và bàn giao local, phần còn chờ | [Bàn giao A](06_a_ban_giao.svg) | [Tra nhanh bàn giao](BAN_GIAO.md) |

## LoRA trong Phase 2 — bổ sung 09/12/2026

[Bộ PDF hai trang A4](lora_20261209/lora_co_che_va_vi_tri_a4.pdf): trang 1 giải thích cơ chế LoRA và merge; trang 2 chỉ rõ q/v ở encoder, decoder self-attention và cross-attention. [Mục lục PDF/SVG và nguồn cấu hình](lora_20261209/README.md). Màu phân biệt trọng số nền giữ cố định với ma trận LoRA được học. q/v là cấu hình dự án đã chọn, chưa được chứng minh tối ưu bằng so sánh các vị trí. Bộ PDF bảy trang phía trên giữ nguyên.

## Thu nhỏ teacher trong Phase 3 — bổ sung 09/12/2026

[PDF một trang A4: teacher 12/12 → A10/10](thu_nho_a10_20261209/teacher_12_12_thanh_A10_10_a4.pdf) đặt encoder và decoder cạnh nhau, chỉ rõ block giữ/bỏ và từng đường chép trọng số. [Giải thích mapping và nguồn kiểm chứng](thu_nho_a10_20261209/README.md). Bỏ chỉ số nguồn 3 và 8 ở cả hai phía; đây là cấu hình đã chọn, chưa được chứng minh tối ưu. Các bản sơ đồ cũ giữ nguyên.

## Cách đọc và in

Khổ A4 dọc 210 × 297 mm, in 100% kích thước trang. Chữ chính 10–12 pt, có tiêu đề và số trang. Màu xanh lam: đầu vào/xử lý; vàng: mốc kiểm; xanh lục: sản phẩm; đỏ nhạt: phần còn chờ/giới hạn. Mỗi hộp có tên chức năng nên không cần dựa riêng vào màu. Mũi tên chỉ nối luồng, không đặt chữ đè lên đường.

Phase 1 tách dataset và glossary thành hai nhánh lấy từ clean đã chốt. Phase 2/3 tách quá trình tạo model khỏi khóa/test/bàn giao để tránh thu nhỏ chữ. Mỗi trang có kết quả hoặc giới hạn riêng cùng đường dẫn nơi xem chi tiết.

## Nội dung nguồn và cách xuất

[so_do_a4.json](so_do_a4.json) là nguồn nội dung chung; [xuat_so_do.py](xuat_so_do.py) vẽ PDF và SVG từ cùng dữ liệu, có kiểm chữ nằm trong hộp và mốc bố cục trong [layout.json](layout.json). Đây là công cụ tài liệu dùng ReportLab/font Arial, không import core9, nạp model hoặc chạy dữ liệu.

Script từ chối ghi đè PDF đã có. Khi sửa sau này, tạo phiên mới hoặc lưu bản cũ vào hồ sơ trước, rồi render và xem lại từng trang. Không dùng việc sửa sơ đồ để đổi số liệu, quyết định, config hoặc pin thực nghiệm.

Sơ đồ cũ xem [README Phase 1 theo mốc](../phase01/README.md#chọn-sơ-đồ-để-trình-bày) và [v5 Phase 2 theo mốc 07/12](../phase02/so_do_quy_trinh_khai_quat_v5.md). Bản chi tiết/PDF cũ có thể nói “chưa train” hoặc dùng exact gate theo lúc xuất; chúng không thay trạng thái và quy tắc trong tài liệu hiện hành.
