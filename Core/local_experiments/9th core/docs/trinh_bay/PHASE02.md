# Phase 2: từ EnViT5 gốc đến teacher ORIGINAL

**Sơ đồ Phase 2 chính:** [PNG đầy đủ sáu mốc](../phase02/so_do_phase02.png) · [PDF một trang A4](../phase02/so_do_phase02.pdf). Các phiên bản cũ nằm trong thư mục `nháp`, không cần đọc hết để kiểm bộ 09.

**Đối chiếu bộ 09/12:** [sáu notebook Phase 2](../../notebooks/ban_doc_20261209/phase02/README.md), [sơ đồ A4 đồng bộ](README.md). Bản 08 và các file theo mốc vẫn giữ nguyên.

[Tra thuật ngữ](THUAT_NGU.md) · [Notebook bản đọc](../../notebooks/ban_doc_20261209/README.md).

[Tra cứu chung](../TRINH_BAY_DU_AN.md) · [Ba sơ đồ A4 chính](README.md) · [Notebook 01–06 của bộ 09](../../notebooks/ban_doc_20261209/phase02/README.md)

## Mục tiêu và đầu vào

Fine-tune EnViT5 bằng một LoRA chung cho EN→VI và VI→EN, đánh giá trên validation, chọn teacher và xuất bản model đầy đủ để Phase 3 kế thừa trọng số.

Đầu vào là dataset Phase 1 đã chốt phiên/mã kiểm tra để đối chiếu, `VietAI/envit5-translation`, tokenizer và môi trường/cấu hình thực thi đã chốt. Glossary không tham gia train hoặc sinh câu. [PREPARATION](../phase02/current/PREPARATION.md) dẫn config/profile thực thi; không dùng config mặc định đang đóng như bằng chứng lệnh thật chưa chạy.

## Cách xử lý

| Mốc | Xử lý và điều kiện | Sản phẩm |
|---|---|---|
| Chuẩn bị | Kiểm refs/hash, độ dài và khả năng chạy; baseline validation trên model gốc | Audit, preflight, report baseline |
| Train | Đóng băng base, học adapter LoRA chung; theo dõi loss/update, dừng lỗi, checkpoint/pause/resume | Checkpoint đầy đủ và trạng thái |
| Chọn teacher | Đánh giá trên validation, review và quyết định đã ghi; không dùng test chọn lại | Selection adapter |
| Merge | Gộp adapter, lưu rồi nạp lại snapshot độc lập; báo chênh lệch validation | Teacher merged ORIGINAL và report |
| Khóa/test | prepare-release, teacher freeze2, test source-v2 freeze3; đúng hash/binding/coverage trước mở test | Report model gốc và teacher |
| Bàn giao | Kiểm các file tham chiếu, phát hành handoff-v2 schema3 | Nguồn teacher cho Phase 3 |

Thông số đã dùng: LR 2e-4, 1 epoch, LoRA r4/alpha8, FP16, batch1/accum8, gradient checkpointing. Một epoch có 143.582 micro-batch và 17.948 lần update. Đây là thông số thực nghiệm đã có, không phải lệnh chạy mới. [WORKFLOW](../phase02/current/WORKFLOW.md), [OPERATIONS](../phase02/current/OPERATIONS.md), [IMPLEMENTATION](../phase02/current/IMPLEMENTATION.md).

## Kết quả và cách hiểu

Bộ 09 chia rõ notebook 02 chuẩn bị/train/chọn LoRA, 03 merge và đối chiếu trước/sau merge, 04 validation so baseline, 05 test so baseline, 06 bàn giao. Notebook 04 có bốn ví dụ validation; Δ ở 04–05 là teacher−baseline. [18/18 notebook đã Run All trên bản sao riêng](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). [Notebook tổng hợp 07 trước đây](../../notebooks/phase02/07_tong_hop_ket_qua.ipynb) có năm ví dụ và hồ sơ riêng, không phải notebook thứ bảy của bộ 09.

ORIGINAL đã fine-tune bằng LoRA rồi merge vào trọng số nền. Snapshot chứa đủ weights và tokenizer, không cần adapter rời khi nạp đúng bản. Checkpoint phục hồi vẫn giữ riêng. ORIGINAL chỉ tên nhánh merge ban đầu đã chọn; không có nghĩa model chưa fine-tune.

Trên validation, 35/8.000 đầu ra khác trước/sau merge ORIGINAL (0,4375%), 0 cap-hit. Báo chênh lệch thay điều kiện phải giống hệt; không sửa accepted=false hoặc lỗi exact trong bằng chứng cũ. Merge A là nhánh thử khác, có 38/8.000 đầu ra khác và không được chọn. [Quyết định và số liệu](../phase02/current/MERGE_COMPARISON.md).

Test source-v2 dùng source605, không cắt/bỏ input; trần sinh giữ 391 token. Chính sách này sửa vấn đề độ dài legacy, không đổi recipe train source327/target55. Mỗi model có đủ 8.000 đầu ra từ 4.000 cặp, tổng 16.000. [TEST_SOURCE_POLICY](../phase02/current/TEST_SOURCE_POLICY.md), [COMPLETION](../phase02/current/COMPLETION.md).

| Validation tổng | Model gốc chrF++ / BLEU | Teacher ORIGINAL chrF++ / BLEU |
|---|---:|---:|
| EN→VI | 61.8007 / 39.7621 | 58.2105 / 34.2475 |
| VI→EN | 62.9024 / 32.3944 | 60.7566 / 29.8703 |

Điểm làm tròn để trình bày; tính Δ từ số gốc. Bảng chi tiết từng nhóm và ví dụ nằm trong [notebook 04](../../notebooks/ban_doc_20261209/phase02/README.md); test ở 05. `all` là tổng ba nhóm, không phải nhóm thứ tư.

| Test tổng theo hướng | Model gốc | Teacher ORIGINAL |
|---|---:|---:|
| EN→VI chrF++ / BLEU | 61,67 / 38,49 | 58,33 / 33,91 |
| VI→EN chrF++ / BLEU | 63,10 / 31,76 | 60,91 / 29,38 |

Số làm tròn 2 chữ số từ COMPLETION; chênh lệch tính từ số gốc, không từ bảng làm tròn. Teacher thấp hơn model gốc ở metric tổng cả hai hướng; không kết luận cải thiện. Cap-hit/thiếu EOS: model gốc 2/2, teacher 1/1; giữ output và tính đủ theo policy. Không dùng test để train/tune hoặc chọn lại model.

## Bàn giao và giới hạn kiểm

[Handoff chính thức](../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json) trỏ tới `release/teacher-merged` tính từ run root. Refs `configs/` và `artifacts/` tính từ project root; không ghép sai hai gốc. [Tra nhanh bàn giao](BAN_GIAO.md) dẫn byte hash và bộ file cần giữ.

Notebook test/handoff chỉ đọc report và metadata. View source-v2 kiểm ID/thứ tự theo audit và tính lại metric; đối chiếu reference với corpus đã khóa vẫn là **Chờ** trong view. Gate producer có phạm vi riêng; không dùng view thay gate. [Chú giải notebook](NOTEBOOK.md).

Phase 2 đã hoàn tất ngày 07/12/2026. Các sơ đồ/output theo mốc cũ giữ lịch sử; hướng dẫn CMD là quy trình đã dùng. Teacher v2.1/base+LoRA riêng là phương án chưa kích hoạt, không trộn vào kết quả chính.
