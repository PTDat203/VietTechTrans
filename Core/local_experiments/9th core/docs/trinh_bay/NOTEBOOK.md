# Đọc notebook và tra thuật ngữ

## Bộ hiện hành: folder 09, đủ 18 notebook

[Mục lục ba phase](../../notebooks/ban_doc_20261209/README.md) · [Run All 18/18 đạt](../../artifacts/notebooks/review-three-phases-20261209-001/README.md) · [Sơ đồ A4 đồng bộ](README.md).

Phase 1 sao nguyên sáu notebook từ bản 08 đã duyệt, kể cả output và nhãn ngày nguồn. Phase 2 mới đặt chọn checkpoint cuối notebook 02, merge ở 03, validation ở 04, test ở 05 và bàn giao ở 06. Phase 3 có sáu mốc tương ứng bảng dưới. Số thứ tự giữa bộ nguồn/08 và bộ 09 không phải lúc nào cũng cùng nội dung; tra theo tên chức năng.

| Mốc bộ 09 | Mở notebook hiện hành |
|---|---|
| P1-01 | [01 - Khóa validation và test](../../notebooks/ban_doc_20261209/phase01/01_khoa_validation_test.ipynb) |
| P1-02 | [02 - Tiếp nhận dữ liệu chưa làm sạch](../../notebooks/ban_doc_20261209/phase01/02_tiep_nhan_raw.ipynb) |
| P1-03 | [03 - Làm sạch và đối soát](../../notebooks/ban_doc_20261209/phase01/03_lam_sach_va_audit.ipynb) |
| P1-04 | [04 - Chốt tập huấn luyện](../../notebooks/ban_doc_20261209/phase01/04_chot_train.ipynb) |
| P1-05 | [05 - Xuất và kiểm ba tập dữ liệu](../../notebooks/ban_doc_20261209/phase01/05_xuat_va_kiem_split.ipynb) |
| P1-06 | [06 - Bộ thuật ngữ: file chuẩn bị và gói hiện hành](../../notebooks/ban_doc_20261209/phase01/06_glossary.ipynb) |
| P2-01 | [01 - Chuẩn bị và mốc so sánh gốc](../../notebooks/ban_doc_20261209/phase02/01_chuan_bi_va_baseline.ipynb) |
| P2-02 | [02 — Chuẩn bị và fine-tune EnViT5 bằng LoRA](../../notebooks/ban_doc_20261209/phase02/02_chuan_bi_va_train_lora.ipynb) |
| P2-03 | [03 — Merge LoRA đã học vào EnViT5](../../notebooks/ban_doc_20261209/phase02/03_merge_lora_vao_envit5.ipynb) |
| P2-04 | [04 — Đánh giá validation và so sánh với baseline](../../notebooks/ban_doc_20261209/phase02/04_validation_va_so_sanh_baseline.ipynb) |
| P2-05 | [05 — Test cuối và so sánh với baseline](../../notebooks/ban_doc_20261209/phase02/05_test_va_so_sanh_baseline.ipynb) |
| P2-06 | [06 — Bàn giao teacher ORIGINAL cho Phase 3](../../notebooks/ban_doc_20261209/phase02/06_ban_giao_phase03.ipynb) |
| P3-01 | [01 — Phase 3 làm gì và đã có kết quả gì?](../../notebooks/ban_doc_20261209/phase03/01_muc_tieu_va_ket_qua.ipynb) |
| P3-02 | [02 — Nhận đúng teacher và chuẩn bị đầu vào](../../notebooks/ban_doc_20261209/phase03/02_nguon_teacher_va_chuan_bi.ipynb) |
| P3-03 | [03 — Tạo A10/10 và kiểm kế thừa trọng số](../../notebooks/ban_doc_20261209/phase03/03_tao_A10_10_va_kiem_trong_so.ipynb) |
| P3-04 | [04 — Validation: teacher so với A10/10](../../notebooks/ban_doc_20261209/phase03/04_validation_teacher_va_A10_10.ipynb) |
| P3-05 | [05 — Tài nguyên và ví dụ tra glossary](../../notebooks/ban_doc_20261209/phase03/05_tai_nguyen_va_vi_du_glossary.ipynb) |
| P3-06 | [06 — Test cuối và bàn giao A10/10](../../notebooks/ban_doc_20261209/phase03/06_test_va_ban_giao.ipynb) |

Lượt kiểm mới chạy cả 18 notebook trong kernel độc lập trên bản sao riêng; không ghi đè output công khai. Không cộng 18 và 37 thành một lượt Run All của cùng bộ. Hai hồ sơ thuộc các tập file và phiên khác nhau.

Bộ 09 đọc/kiểm báo cáo đã có, không train, merge, tạo A, dịch hoặc benchmark lại. Phase 2 có bốn ví dụ validation; Phase 3 có bốn ví dụ validation và bốn ví dụ glossary. Phase 2 ghi Δ=teacher−baseline; Phase 3 ghi Δ=A−teacher. Reference test chưa được đối chiếu lại corpus gốc trong phần trình bày Phase 2/3. Các cờ lịch sử và giới hạn source bytes giữ nguyên.

## Bộ nguồn và bản đọc trước đây


[Tổng hợp kết quả Phase2 mới](../../notebooks/phase02/07_tong_hop_ket_qua.ipynb) đọc lại bốn bộ report/predictions, so sánh điểm theo hướng/nhóm và năm ví dụ validation. [Bảng kiểm Run All](../../artifacts/notebooks/runall-20261208-001/README.md) liệt kê từng notebook, hash, counter/output và hồ sơ đúng phiên.

Mốc hướng dẫn: **09/12/2026**. [Bộ bản đọc ngày 08/12](../../notebooks/ban_doc_20261208/README.md) dùng tiếng Việt, tiêu đề cuối “Tổng kết” và không có thao tác CMD. Khi tạo bộ này, mã/output/metadata được sao từ nguồn, chưa chạy kernel riêng. Lượt Run All sau đó lưu output vào bản sao thực thi mới, không ghi đè các file nguồn/bản đọc.


## Hồ sơ Run All trước bộ 09: ngày 08–09/12/2026

**37/37 bản sao đạt, 0 lỗi thực thi**, mỗi bản dùng kernel mới độc lập. Có 121 ô mã nguồn giữ nguyên và 74 ô guard/hồ sơ được thêm riêng, tổng 195 ô đã chạy; 52 kiểm bổ sung đối chiếu bảng điểm, count và Δ từ report đã lưu đều đạt. [Hồ sơ từng notebook và output mới](../../artifacts/notebooks/runall-20261208-001/README.md) ghi interpreter, PID, thời điểm, source/output hash và giới hạn kiểm.

| Phase | Notebook nguồn | Bản đọc ngày 08/12 | Bản sao Run All đạt |
|---|---:|---:|---:|
| 1 | 6 | 6 | 12 |
| 2 | 7: sáu view 01–06 và tổng hợp 07 | 6 | 13 |
| 3 | 6 | 6 | 12 |

Output của 21 bản hoàn tất trước gián đoạn ở `artifacts/notebooks/runall-20261208-001/executed-notebooks/`; 16 bản chạy tiếp ở `executed-resume-20261209/` trong cùng thư mục hồ sơ. Bản bị gián đoạn thứ 22 chưa có proof hoàn tất, đã được chạy lại trong kernel mới; bản dở vẫn giữ riêng. 89 bản lịch sử/cache trong inventory đầu lượt và bốn cache phát sinh không thuộc phạm vi chạy lại.

### Phân biệt ba loại file

- **Notebook nguồn:** 19 file ở `notebooks/phase01/`, `phase02/`, `phase03/`; output/counter phản ánh lần lưu của từng file.
- **Bản đọc ngày 08/12:** 18 file ở `notebooks/ban_doc_20261208/`; phần giải thích dễ đọc hơn, kết quả sao từ mốc nguồn. Lời mở đầu “không chạy lại kernel” trong các file này nói về lần tạo bản đọc, không phủ định lượt Run All sau đó.
- **Bản sao thực thi mới:** 37 file được trỏ trong hồ sơ Run All. Output cũ đã xóa trên bản sao trước chạy; ô mã nguồn được giữ nguyên, có thêm guard và hồ sơ kernel. Phần Markdown giữ theo nguồn có thể chứa mốc cũ; không lấy một câu lịch sử thay trạng thái mới hoặc nhận lần đọc report là thực nghiệm model mới.

Tại mốc kiểm 09/12, nguồn Phase 3 số 01–03 có output/counter, 04–06 còn rỗng. Bốn nguồn gốc (Phase 1 số 01/02 và Phase 3 số 02/03) đã đổi output/counter trước khi tiếp tục Run All, nhưng code không đổi; hồ sơ [ghi nhận lúc tiếp tục](../../artifacts/notebooks/runall-20261208-001/resume-observation-20261209.json) giữ cả snapshot trước và bản quan sát. Vì vậy không khẳng định mọi notebook gốc giữ nguyên bytes hoặc đã Run All đúng phiên hiện tại chỉ từ counter. Lượt Run All được kiểm soát chỉ ghi output vào bản sao mới.

[Bảng kiểm trước lượt chạy đủ 37 bản](../../artifacts/phase02/summary-notebook-20261208-001/RUN_ALL.md) là ghi nhận lịch sử khi mới xác nhận notebook tổng hợp 07; giữ nguyên nội dung/hash của hồ sơ đó, không dùng làm trạng thái mới nhất.

## Membership nghĩa là gì?

Trong notebook P1-01, câu “membership được giữ cố định trước train” nghĩa là **danh sách mẫu thuộc validation/test phải giữ nguyên trong suốt quá trình huấn luyện và đánh giá**. Hai tập đều có 4.000 mẫu vẫn có thể chứa các mẫu khác nhau; chỉ giữ số lượng chưa đủ. Bản đọc mới viết trực tiếp ý này trong mục đích.

[Bảng tra thuật ngữ](THUAT_NGU.md) giải thích split, holdout, binding, manifest, pin/hash, checkpoint, baseline, freeze/handoff, fixture, cap-hit/EOS và các từ trong bảng kỹ thuật. Tên trường/file/API giữ nguyên để đối chiếu.

## Tra nguồn và bản 08 theo mốc lịch sử

| Notebook | Bản đọc dễ hiểu | Cụm từ cần hiểu trong bản gốc |
|---|---|---|
| [P1-01: Khóa validation/test](../../notebooks/phase01/01_khoa_validation_test.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/01_khoa_validation_test.ipynb) | membership = danh sách mẫu thuộc từng tập; disjoint = các tập không trùng |
| [P1-02: Tiếp nhận raw](../../notebooks/phase01/02_tiep_nhan_raw.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/02_tiep_nhan_raw.ipynb) | manifest = bảng kê file; contract = yêu cầu cấu trúc; raw chưa phải clean |
| [P1-03: Làm sạch và đối soát](../../notebooks/phase01/03_lam_sach_va_audit.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/03_lam_sach_va_audit.ipynb) | audit = thống kê/đối soát trước–sau; literal là phần ký tự kỹ thuật cần giữ |
| [P1-04: Chốt train](../../notebooks/phase01/04_chot_train.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/04_chot_train.ipynb) | accepted = cặp đã nhận; finalized = đã chốt; counts là số lượng thực tế |
| [P1-05: Xuất ba tập](../../notebooks/phase01/05_xuat_va_kiem_split.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/05_xuat_va_kiem_split.ipynb) | split = tập dữ liệu; unique/disjoint kiểm ID và cặp chuẩn hóa, không chỉ số lượng |
| [P1-06: Bộ thuật ngữ](../../notebooks/phase01/06_glossary.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase01/06_glossary.ipynb) | reader = phần đọc/kiểm; version theo batch; revision là lần sửa riêng |
| [P2-01: Mốc so sánh gốc](../../notebooks/phase02/01_chuan_bi_va_baseline.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/01_chuan_bi_va_baseline.ipynb) | baseline là model gốc làm mốc so sánh; metric là chỉ số đánh giá |
| [P2-02: Huấn luyện LoRA](../../notebooks/phase02/02_train_va_pause_resume.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/02_train_va_pause_resume.ipynb) | epoch = một lượt qua dữ liệu; update = lần cập nhật trọng số; checkpoint là trạng thái phục hồi |
| [P2-03: Chọn teacher](../../notebooks/phase02/03_danh_gia_va_chon_teacher.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/03_danh_gia_va_chon_teacher.ipynb) | validation dùng khi phát triển; selection gắn đúng checkpoint được chọn |
| [P2-04: Gộp LoRA](../../notebooks/phase02/04_merge_va_kiem_lai.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/04_merge_va_kiem_lai.ipynb) | merge = gộp adapter vào trọng số nền; snapshot là bản model đã lưu |
| [P2-05: Khóa và test](../../notebooks/phase02/05_khoa_va_test_cuoi.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/05_khoa_va_test_cuoi.ipynb) | freeze khóa model/bằng chứng, không xác nhận chất lượng; view không mở corpus test |
| [P2-06: Bàn giao](../../notebooks/phase02/06_ban_giao_phase03.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase02/06_ban_giao_phase03.ipynb) | handoff = hồ sơ bàn giao; giữ các file tham chiếu, không chỉ JSON |
| [P2-07: Tổng hợp kết quả](../../notebooks/phase02/07_tong_hop_ket_qua.ipynb) | [Mở output đã Run All](../../artifacts/notebooks/runall-20261208-001/executed-notebooks/notebooks/phase02/07_tong_hop_ket_qua.ipynb) | Δ là điểm sau − trước; so sánh pretrained với merged ORIGINAL, tách khỏi trước/sau merge |
| [P3-01: Mốc và trạng thái](../../notebooks/phase03/01_moc_va_trang_thai.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/01_moc_va_trang_thai.ipynb) | metadata là thông tin mô tả; NOT_RUN là chưa có bằng chứng của bước đó |
| [P3-02: Nguồn ORIGINAL](../../notebooks/phase03/02_nguon_teacher.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/02_nguon_teacher.ipynb) | binding = liên kết nguồn; byte hash kiểm file, khác content_sha256 |
| [P3-03: Kế thừa trọng số](../../notebooks/phase03/03_ke_thua_va_snapshot.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/03_ke_thua_va_snapshot.ipynb) | mapping = ánh xạ nguồn–đích; dtype = kiểu số; alias = dùng chung trọng số |
| [P3-04: Chất lượng](../../notebooks/phase03/04_chat_luong_validation.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/04_chat_luong_validation.ipynb) | reference = bản tham chiếu; cap-hit/EOS là trần sinh/dấu kết thúc |
| [P3-05: Tài nguyên và tra thuật ngữ](../../notebooks/phase03/05_tai_nguyen_va_glossary.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/05_tai_nguyen_va_glossary.ipynb) | benchmark = phép đo theo điều kiện cụ thể; span = đoạn khớp trên B |
| [P3-06: Test và bàn giao](../../notebooks/phase03/06_khoa_test_ban_giao.ipynb) | [Mở bản đọc](../../notebooks/ban_doc_20261208/phase03/06_khoa_test_ban_giao.ipynb) | portable=false = chưa tự chứa đủ môi trường/file; kết quả test không thay quyết định nhận |

## Kết quả lưu và phạm vi kiểm

Đọc mục đích → đầu vào → bảng kết quả → bảng kiểm → Tổng kết. Một bảng hiển thị chỉ chứng minh đã đọc file, không tạo lần thực nghiệm mới. Thiếu/sai file phải đọc thông báo Chờ/lỗi; không thay bằng số minh họa. Không mở báo cáo khi tiến trình ghi liên quan còn chạy.

Phase 1/2 có output nguồn theo mốc; trạng thái Chờ cũ không phủ định artifact được hoàn tất về sau. Để xem kết quả mới, mở đúng bản sao thực thi và proof được dẫn ở phần Run All trên. Model thật đã được chạy qua CLI/CMD trước đó; Run All mới chỉ đọc/kiểm file, không train, merge, inference, benchmark hoặc chạy GPU.

View test/handoff Phase2 kiểm đúng ID/thứ tự theo audit nguồn và tính lại chỉ số từ prediction/reference đã lưu. `reference_checked_against_locked_corpus=false` vẫn là Chờ: view không đối chiếu bản tham chiếu với corpus đã khóa. Legacy chưa kiểm danh sách mẫu theo audit. [Phạm vi triển khai](../phase02/current/IMPLEMENTATION.md).

Các view nguồn Phase 3 và bản đọc 08 chỉ kiểm metadata/binding; hồ sơ Run All cũ không mở rộng phạm vi của các view đó. Bộ 09 dùng helper riêng để tính lại metric từ predictions, kiểm ID/reference giữa teacher và A, đối chiếu validation với nguồn đã khóa; test không đối chiếu lại corpus gốc. Cả hai bộ đều không xác nhận source hiện hành chính là bytes source đã thực nghiệm. `accepted=false` của phép exact cũ và `student_quality_verified=false` tại mốc bàn giao Phase 2 giữ nguyên lịch sử; không sửa cờ/pin để phản ánh bước sau.

Phase2/3 dùng kernel của interpreter `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe` nếu cần mở phiên Python. [tests/README](../../tests/README.md) giữ lệnh kiểm thử; các lệnh vận hành nằm trong tài liệu phase, không đặt thành phần thao tác trong bản đọc này.

## Notebook cũ đã bỏ khỏi thư mục làm việc

Theo yêu cầu chủ dự án, `notebooks/phase01/lam_sach.ipynb` đã được xóa khỏi thư mục notebook. [Ghi nhận vị trí lưu lịch sử](LICH_SU_NOTEBOOK.md) giúp đối chiếu các tham chiếu cũ; không thay notebook này bằng file khác cùng đường dẫn hoặc sửa manifest cũ.
