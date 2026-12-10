# Phase 3: tạo A10/10 từ teacher đã merge

**Sơ đồ Phase 3 chính:** [PNG đầy đủ sáu mốc](../phase03/so_do_phase03.png) · [PDF một trang A4](../phase03/so_do_phase03.pdf). Các phiên bản cũ nằm trong thư mục `nháp`, không cần đọc hết để kiểm bộ 09.

**Đối chiếu bộ 09/12:** [sáu notebook Phase 3](../../notebooks/ban_doc_20261209/phase03/README.md), [sơ đồ A4 đồng bộ](README.md). Bản 08 và các file theo mốc vẫn giữ nguyên.

[Tra thuật ngữ](THUAT_NGU.md) · [Notebook bản đọc](../../notebooks/ban_doc_20261209/README.md).

[Tra cứu chung](../TRINH_BAY_DU_AN.md) · [Ba sơ đồ A4 chính](README.md) · [Notebook 01–06](NOTEBOOK.md)

## Mục tiêu và đầu vào

Giảm số block của teacher, chép trọng số tương ứng và kiểm model đã lưu. Đánh giá chất lượng, tài nguyên và tra glossary sau dịch trước khi khóa/test/bàn giao. Không train lại, phục hồi hoặc dùng bản dịch teacher làm nhãn train.

Nguồn là teacher merged ORIGINAL theo hồ sơ bàn giao Phase 2 schema3/source-v2, tokenizer, dataset/protocol đã pin và glossary v50/r02. [TEACHER_INPUT](../phase03/current/TEACHER_INPUT.md), [CANDIDATE_A](../phase03/current/CANDIDATE_A.md).

## Cách xử lý

1. Kiểm handoff/refs/hash và đúng teacher ORIGINAL; không thay bằng adapter chưa merge hoặc Merge A Phase 2.
2. Tạo A với 10 block encoder và 10 block decoder. Cả hai phía lấy block nguồn `[0,1,2,4,5,6,7,9,10,11]` từ teacher 12/12.
3. Chép tensor, giữ tokenizer, dtype F16/F32 từng tensor, shared embedding và lm_head riêng; lưu snapshot và kiểm lại 24/24.
4. Validation 8.000 đầu ra; đo tài nguyên teacher/A trên cùng 60 ID × 3 lượt; tra glossary trên 60 câu B đã lưu.
5. Review có ghi vai trò và lỗi; quyết định chọn A cùng hạn chế rồi freeze trước test.
6. Test A đã khóa, giữ đủ 8.000 đầu ra; quyết định sau test và handoff local cho bước tích hợp.

[STAGES](../phase03/current/STAGES.md) dẫn output từng mốc; [IMPLEMENTATION](../phase03/current/IMPLEMENTATION.md) nối module, validator và phạm vi kiểm. Đúng phép chép weights không đồng nghĩa chất lượng dịch đạt mọi trường hợp. A10/10 không phải Merge A Phase 2.

## Kết quả và hạn chế

| Mục | Kết quả đã có | Cách đọc |
|---|---|---|
| Tham số duy nhất | Teacher 275.102.976 → A 242.065.152 | Không suy cùng tỷ lệ giảm RAM/VRAM |
| Weights | Teacher 625.737.120 → A 547.073.016 byte | Khoảng 596,75 → 521,73 MiB |
| Median latency | Teacher 0,341 → A 0,305 giây | Chỉ máy/protocol đã đo, không phải tốc độ UI/CPU phổ quát |
| P95 latency | Teacher 1,615 → A 1,352 giây | Cùng 60 ID × 3 lượt; output length và cách lấy mẫu tài nguyên phải giữ trong mô tả |
| Cap-hit/thiếu EOS của A | Validation 7; test 13 | Giữ output và tính metric, không tự sửa hoặc bỏ mẫu |
| Review 60 mẫu | 40 acceptable / 20 problem | Trợ lý đối chiếu theo ủy quyền; không là review người độc lập |

[COMPLETION](../phase03/current/COMPLETION.md) là nguồn số liệu/bàn giao; [review và tài nguyên](../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md) ghi điều kiện đo và lỗi.

| Validation tổng | Teacher ORIGINAL chrF++ / BLEU | A10/10 chrF++ / BLEU |
|---|---:|---:|
| EN→VI | 58.2105 / 34.2475 | 57.0164 / 32.9918 |
| VI→EN | 60.7566 / 29.8703 | 57.1675 / 25.2790 |

Điểm làm tròn để trình bày; tính Δ từ số gốc. Bảng chi tiết từng nhóm và ví dụ nằm trong [notebook 04](../../notebooks/ban_doc_20261209/phase03/README.md); test ở 06. `all` là tổng ba nhóm, không phải nhóm thứ tư.

| Test tổng | Teacher chrF++ / BLEU | A chrF++ / BLEU |
|---|---:|---:|
| EN→VI | 58,3333 / 33,9149 | 56,5432 / 32,1521 |
| VI→EN | 60,9107 / 29,3785 | 57,1583 / 25,2338 |

Chất lượng giảm so teacher. Chủ dự án vẫn chọn A làm kết quả cuối nhánh chính cùng hạn chế; không nhận A tốt nhất A/B/C/D. Test đã mở ở Phase 2, không dùng để chọn lại/tune A hoặc sửa glossary rồi gọi là test độc lập.

Glossary có 3.105 mục nhưng mới 50/240 batch, chưa duyệt nghĩa toàn bộ. Matcher tìm đoạn khớp trong B để tra nghĩa, không sửa B hoặc phân nghĩa theo ngữ cảnh. Ví dụ resolution trong name resolution có thể nhận nghĩa hình ảnh không phù hợp; khớp span không chứng nhận chất lượng nghĩa. [Ghi nhận AI/review](../AI_VA_NGUON_GOC.md).

## Đầu ra và bàn giao

Phase 3 hoàn tất ngày 08/12/2026 với [manifest Phase 4](../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json), candidate và các file được tham chiếu. `portable=false`: bàn giao local chưa là gói tự chứa. [Tra nhanh bàn giao](BAN_GIAO.md), [hướng dẫn nhận đầy đủ](../phase03/TIEP_NHAN_APP_PRODUCT.md).

Chưa có xác nhận App Product đã nhận; UI/API/Phase 4 chưa triển khai. B/C/D/phục hồi chưa kích hoạt. Sáu notebook Phase 3 của bộ 09 đã Run All trong lượt kiểm đủ 18 notebook; [output và hồ sơ](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). Bộ này tính lại metric từ predictions/reference đã lưu, đối chiếu validation với nguồn khóa; test đối chiếu predictions/pin, không mở corpus test gốc. Notebook 04 có bốn ví dụ validation; 05 có bốn ví dụ glossary với câu B nguyên văn, không tô nền. Lượt 12 bản sao nguồn/bản 08 trước đó giữ [hồ sơ lịch sử riêng](../../artifacts/notebooks/runall-20261208-001/README.md). Đây không phải lần nạp model hoặc thực nghiệm mới; kết quả model do CLI/CMD đã ghi riêng. [Chú giải notebook](NOTEBOOK.md) phân biệt file nguồn, bản đọc và bản thực thi. Guard/source hiện hành khác pin thực thi cũ; không repin freeze hoặc coi việc sửa tài liệu là thực nghiệm mới.
