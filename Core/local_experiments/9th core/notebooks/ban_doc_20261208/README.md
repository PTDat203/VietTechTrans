# Notebook bản đọc tiếng Việt - 08/12/2026

**Bộ trình bày mới có bảng kết quả:** [Phase 2 — fine-tune LoRA và so sánh baseline](../ban_doc_20261209/phase02/README.md) · [Phase 3 — A10/10, chất lượng, tài nguyên/glossary và bàn giao](../ban_doc_20261209/phase03/README.md). Các notebook ngày 08/12 bên dưới vẫn giữ nguyên code/output cũ để đối chiếu.

Bộ bản đọc được tạo ngày 08/12/2026: phần giải thích bằng tiếng Việt, tiêu đề cuối **Tổng kết**, không có thao tác CMD. Mã, output và metadata được sao từ nguồn; lúc tạo chưa chạy lại kernel. Ngày 08–09/12, 18 bản đọc này cùng 19 notebook nguồn đã Run All trên **37 bản sao thực thi mới, đều đạt**; [mở output mới](../../artifacts/notebooks/runall-20261208-001/README.md). Các file bản đọc bên dưới giữ kết quả tại mốc sao chép, không bị ghi đè bởi lượt Run All.

[Tra thuật ngữ](../../docs/trinh_bay/THUAT_NGU.md) · [Chú giải bản gốc](../../docs/trinh_bay/NOTEBOOK.md) · [Bảng kê nguồn](nguon.json).

## Phase 1

| Notebook bản đọc | Đọc để biết |
|---|---|
| [P1-01: Khóa validation/test](phase01/01_khoa_validation_test.ipynb) | membership = danh sách mẫu thuộc từng tập; disjoint = các tập không trùng |
| [P1-02: Tiếp nhận raw](phase01/02_tiep_nhan_raw.ipynb) | manifest = bảng kê file; contract = yêu cầu cấu trúc; raw chưa phải clean |
| [P1-03: Làm sạch và đối soát](phase01/03_lam_sach_va_audit.ipynb) | audit = thống kê/đối soát trước–sau; literal là phần ký tự kỹ thuật cần giữ |
| [P1-04: Chốt train](phase01/04_chot_train.ipynb) | accepted = cặp đã nhận; finalized = đã chốt; counts là số lượng thực tế |
| [P1-05: Xuất ba tập](phase01/05_xuat_va_kiem_split.ipynb) | split = tập dữ liệu; unique/disjoint kiểm ID và cặp chuẩn hóa, không chỉ số lượng |
| [P1-06: Bộ thuật ngữ](phase01/06_glossary.ipynb) | reader = phần đọc/kiểm; version theo batch; revision là lần sửa riêng |

## Phase 2

[07: Tổng hợp kết quả mới](../phase02/07_tong_hop_ket_qua.ipynb) so sánh validation/test trước và sau train đã merge, theo hướng/nhóm, kèm ví dụ. Đây là notebook mới có hồ sơ thực thi riêng, ngoài sáu bản đọc sao chép bên dưới. [Kiểm Run All](../../artifacts/notebooks/runall-20261208-001/README.md).

| Notebook bản đọc | Đọc để biết |
|---|---|
| [P2-01: Mốc so sánh gốc](phase02/01_chuan_bi_va_baseline.ipynb) | baseline là model gốc làm mốc so sánh; metric là chỉ số đánh giá |
| [P2-02: Huấn luyện LoRA](phase02/02_train_va_pause_resume.ipynb) | epoch = một lượt qua dữ liệu; update = lần cập nhật trọng số; checkpoint là trạng thái phục hồi |
| [P2-03: Chọn teacher](phase02/03_danh_gia_va_chon_teacher.ipynb) | validation dùng khi phát triển; selection gắn đúng checkpoint được chọn |
| [P2-04: Gộp LoRA](phase02/04_merge_va_kiem_lai.ipynb) | merge = gộp adapter vào trọng số nền; snapshot là bản model đã lưu |
| [P2-05: Khóa và test](phase02/05_khoa_va_test_cuoi.ipynb) | freeze khóa model/bằng chứng, không xác nhận chất lượng; view không mở corpus test |
| [P2-06: Bàn giao](phase02/06_ban_giao_phase03.ipynb) | handoff = hồ sơ bàn giao; giữ các file tham chiếu, không chỉ JSON |

## Phase 3

| Notebook bản đọc | Đọc để biết |
|---|---|
| [P3-01: Mốc và trạng thái](phase03/01_moc_va_trang_thai.ipynb) | metadata là thông tin mô tả; NOT_RUN là chưa có bằng chứng của bước đó |
| [P3-02: Nguồn ORIGINAL](phase03/02_nguon_teacher.ipynb) | binding = liên kết nguồn; byte hash kiểm file, khác content_sha256 |
| [P3-03: Kế thừa trọng số](phase03/03_ke_thua_va_snapshot.ipynb) | mapping = ánh xạ nguồn–đích; dtype = kiểu số; alias = dùng chung trọng số |
| [P3-04: Chất lượng](phase03/04_chat_luong_validation.ipynb) | reference = bản tham chiếu; cap-hit/EOS là trần sinh/dấu kết thúc |
| [P3-05: Tài nguyên và tra thuật ngữ](phase03/05_tai_nguyen_va_glossary.ipynb) | benchmark = phép đo theo điều kiện cụ thể; span = đoạn khớp trên B |
| [P3-06: Test và bàn giao](phase03/06_khoa_test_ban_giao.ipynb) | portable=false = chưa tự chứa đủ môi trường/file; kết quả test không thay quyết định nhận |

## Cách đọc kết quả

Danh sách mẫu thuộc từng tập phải giữ nguyên; chỉ cùng số lượng không đủ. Các cờ kiểm kỹ thuật không thay kết luận chất lượng. File bản đọc ngày 08/12 có thể còn output Chờ/rỗng theo mốc sao chép; các bản thực thi liên kết ở trên có output Run All mới. Với nguồn Phase 3, tại mốc kiểm 09/12 số 01–03 có output/counter, 04–06 còn rỗng. Xem [chú giải nguồn/bản thực thi](../../docs/trinh_bay/NOTEBOOK.md) và COMPLETION từng phase khi cần hiện trạng model.

Nguồn gốc và vai trò review giữ theo [ghi nhận chung](../../docs/AI_VA_NGUON_GOC.md). Lệnh vận hành nằm trong tài liệu phase, không cần chạy lại để đọc bộ này. Notebook `lam_sach.ipynb` đã bỏ khỏi thư mục làm việc; [ghi nhận lịch sử](../../docs/trinh_bay/LICH_SU_NOTEBOOK.md).
