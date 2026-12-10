# Đối chiếu trước và sau merge

Quyết định ngày 06/12/2026: chủ dự án giữ hướng teacher merged và **chọn snapshot original để dùng tiếp**. Việc đối chiếu trước/sau merge chuyển thành báo cáo mức khác nhau, không gán đạt/trượt theo việc output hoặc metric có giống hệt hay không. Merge A và base + LoRA riêng là [phương án nghiên cứu phụ](../supplementary/README.md), không phải nguồn bàn giao hiện hành.

## Phạm vi và cách đọc kết quả

Đây là đối chiếu trên **validation 4.000 cặp / 8.000 output có hướng**, không phải mở tập test cuối. Mốc trước merge là base + adapter **đã train và đã chọn**; mốc sau merge là snapshot teacher đã lưu và nạp độc lập. Không nhầm phép so này với so model pretrained trước train và model sau train.

Giữ cùng membership, tokenizer, prefix/preprocessing, precision suy luận, decoding và metric/signatures. Báo riêng:

- Số output cùng/khác nội dung, tỷ lệ khác trên tổng output; IDs và phân bố từng hướng/ba group.
- Sai khác toàn dòng prediction và sai khác riêng prediction/raw_prediction, generated_tokens, cap_hit/eos_found. Không mặc định mọi field khác là câu dịch khác hoặc dịch sai.
- chrF++ và BLEU trước/sau theo từng hướng/group; chênh lệch = sau merge − trước merge. Không gộp thành một điểm để che hướng/group giảm.
- Số cap-hit, thiếu EOS và các thay đổi cờ sinh; giữ nguyên mọi output thật, không sửa hoặc bỏ câu để làm giống.
- Artifact/config/selection/checkpoint/report refs và hashes; ghi đúng cách merge và môi trường.

Không có ngưỡng chênh lệch, tolerance tự động hoặc nhãn success/fail về chất lượng/tính giống nhau trong báo cáo này. Không gọi kết quả là tương đương chính xác khi đã có sai khác. Sai khác có thể gồm cách diễn đạt đúng hoặc lỗi dịch; phải đọc câu cụ thể mới kết luận được chất lượng.

Lỗi integrity vẫn phải dừng: sai dữ liệu/membership/binding/hash, thiếu output, model không nạp được, non-finite, I/O/OOM hoặc snapshot dở không được coi là một báo cáo đối chiếu hoàn tất. Việc bỏ điều kiện exact không bỏ các kiểm kỹ thuật này.

## Snapshot original đã chọn

Tên ORIGINAL chỉ nhánh merge ban đầu đã được chọn: teacher EnViT5 đã fine-tune bằng LoRA, sau đó adapter được merge vào trọng số model nền và xuất thành snapshot weights đầy đủ. Nạp đúng snapshot ORIGINAL không cần nạp adapter LoRA riêng. Merge A ở bảng đối chiếu bên dưới là nhánh thử cách merge của Phase2; model A10/10 của Phase3 giảm số block và chép trọng số từ teacher merged ORIGINAL, là một bước tạo model sau bàn giao teacher.

Run: `r4-teacher-cmd-20261204-001`. Checkpoint adapter vẫn là `step-00017948-ba08d6592be14e068a7c2cb7adbbc7c1`; không thay bằng latest.

| Artifact | Ref trong run | SHA256 |
|---|---|---|
| Selection adapter | release/selection.json | cfe4a8401fd173fb88e5106e07a122ec5b0a5915f17a7f92c87ab3e93f00fc3e |
| Manifest merged original | release/teacher-merged/artifact.json | 0b2dd111274de83d36de3de7bd75e359f4f9b5e1a6ecfed71807d824ff2828e1 |
| Weights merged original | release/teacher-merged/model.safetensors | 3342ffaaf2bef4cd903abbafa650e51deb196b29b3b759517c74c758f396b32c |
| Validation sau merge | evaluation/validation/merged/report.json | f5f8e7b1d6ed91c6342dad8a50ff2a8884b2622259c083d95af99130494ade3f |

Snapshot original dùng merge chuẩn PEFT; lựa chọn này giữ phương án đơn giản và ít xử lý riêng. Không suy từ việc khác ít output hơn A rằng original chắc chắn dịch tốt hơn.

## Số liệu đã quan sát

| Nội dung | Original được chọn | Merge A — tham khảo |
|---|---:|---:|
| Output đã đối chiếu | 8.000 | 8.000 |
| Output khác nội dung trước merge | 35 | 38 |
| Tỷ lệ khác | 0,4375% | 0,4750% |
| Output cùng nội dung | 7.965 | 7.962 |
| EN→VI khác | 22 | 21 |
| VI→EN khác | 13 | 17 |
| Cap-hit sau merge | 0 | 0 |

Trong hai lượt này, số dòng khác trùng số output khác prediction/raw_prediction. A có 22 ID cùng khác với original, 13 ID của original trở lại khớp và 16 ID mới khác. Chỉ là quan sát, không chứng minh một cách merge luôn gần hơn trên mọi dữ liệu.

Metric tổng của **bản original được chọn**, hiển thị làm tròn 6 chữ số; số đầy đủ giữ trong report:

| Hướng / metric | Trước merge | Sau merge | Chênh lệch |
|---|---:|---:|---:|
| EN→VI / chrF++ | 58,225533 | 58,210457 | −0,015076 |
| EN→VI / BLEU | 34,268867 | 34,247487 | −0,021380 |
| VI→EN / chrF++ | 60,752887 | 60,756560 | +0,003674 |
| VI→EN / BLEU | 29,863628 | 29,870303 | +0,006675 |

Không lấy metric trước merge thay cho metric của snapshot sau merge. Không kết luận teacher sau train tốt hơn pretrained: kết quả so trước/sau train và review đã biết vẫn giữ nguyên.

## Lịch sử và trạng thái triển khai

Các report/JSON/log cũ có `accepted=false`, `metrics_equal=false`, `MERGE_MISMATCH` và exit lỗi là kết quả thật dưới tiêu chí exact trước quyết định này. **Giữ nguyên bytes, hash và flags**; không đổi false thành true, không sửa log hoặc ghi đè snapshot. Báo cáo đối chiếu mới phải tham chiếu kết quả cũ và quyết định đổi cách diễn giải.

Đã triển khai bước CPU `prepare-release` để xác minh quyết định chủ dự án tại `configs/phase02/merged-release.json` và tạo riêng `release/merge-comparison.json`. Nó tính lại số liệu từ predictions/report đã có, không nạp model hoặc mở corpus test. Code `compare_exact` chỉ còn xác minh format legacy và giữ file cũ, không là gate chất lượng. `verify-merged-validation` trả summary chênh lệch, không ném MERGE_MISMATCH chỉ vì output khác. Notebook/view hiển thị chênh lệch và phân biệt flags lịch sử. Mốc07/12: prepare-release/teacher freeze2, test source-v2 đủ8.000output mỗi model và handoff-v2 schema3 đã hoàn tất. Lỗi legacy388>327 giữ làm lịch sử; [policy test riêng](TEST_SOURCE_POLICY.md), [tổng kết/bàn giao](COMPLETION.md).

Luồng thủ công hiện có: `prepare-release` → `freeze` → `test` → `handoff`, từng action riêng và chỉ do người dùng gọi. Freeze schema2 giữ pin quyết định original và báo cáo chênh lệch, validation_verification.status=compared. Reader test/handoff tính lại toàn chuỗi trước dùng, chặn thiếu/sai quyết định, hash/config/selection/report, sai nhánh A hoặc metadata legacy đơn lẻ. Artifact thực tế đã công bố; test/handoff hiện dùng source-v2, không dùng phiên legacy dưới đây thay thế. [Hướng dẫn CMD](AFTER_STAGE5.md). Không mở test bằng cách sửa accepted hoặc bỏ verifier; bỏ exact không tự cấp phép GPU/test.

## Phần giữ nguyên

Recipe train, dataset/holdout, checkpoint/selection, precision suy luận và decoding không đổi. Phase3 vẫn A10/10, thu nhỏ T5 và chép tensor tương ứng từ teacher merged; không học nhãn dịch teacher sinh. Glossary vẫn tra riêng trên câu B sau dịch. [Trạng thái](STATUS.md) · [Mốc tiếp theo](AFTER_STAGE5.md).
