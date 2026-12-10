# Phase 2 hoàn tất — teacher bàn giao Phase 3

Xác nhận ngày 07/12/2026. Người dùng đã tự chạy `test-v2` và `handoff-v2`, cả hai trả exit0. Đã đọc manifest thật và đối chiếu console handoff người dùng cung cấp; kiểm CPU/file cho thấy các refs/hash, hai report test, model/tokenizer và policy nhất quán. **Phase 2 hoàn tất về thực thi và bàn giao.** Lượt cập nhật tài liệu này không gọi lại action, model/GPU/test hoặc tạo lại manifest/evidence.

## Manifest chính thức và phạm vi refs

ORIGINAL Phase2 là teacher EnViT5 đã fine-tune bằng LoRA, rồi merge adapter vào trọng số model nền và xuất thành snapshot weights đầy đủ. Khi nạp đúng snapshot ORIGINAL không cần nạp riêng adapter LoRA; checkpoint adapter vẫn được giữ cho provenance/phục hồi. ORIGINAL là tên nhánh merge ban đầu đã được chọn. Merge A của Phase2 là nhánh thử cách merge; A10/10 của Phase3 được tạo bằng cách giảm số block và chép trọng số từ teacher merged ORIGINAL này.

[phase03-handoff.json](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json) có schema3, kind=phase03-teacher-handoff, test_protocol=source-v2, release_variant=original.

- Project root: `C:/DoAn/Core/local_experiments/9th core`.
- Run root: `jobs/phase02/r4-teacher-cmd-20261204-001/` tính từ project root.
- `model_ref=release/teacher-merged` và các refs `release/`, `evaluation/` tính từ run root.
- Refs `configs/`, `artifacts/` tính từ project root. Không ghép chúng vào run root.
- Giữ toàn bộ file được tham chiếu; chép riêng handoff.json không tạo thành gói tự chứa.

| Mục | Ref | Byte SHA256 |
|---|---|---|
| Handoff | release/test-source-v2/phase03-handoff.json | aa2421ce5a285610b651a18c95a83cc31f7712f1291516b992459ed817afb2f0 |
| Model manifest | release/teacher-merged/artifact.json | 0b2dd111274de83d36de3de7bd75e359f4f9b5e1a6ecfed71807d824ff2828e1 |
| Teacher freeze2 | release/freeze.json | 0554e5213c20b02e6faa8f61ff5a1bf53110754b3857e6d05ef27794a584c7d4 |
| Test freeze3 | release/test-source-v2/freeze.json | 442c2f3ebc1edc68985b5cb69747f4bbac897692e47e890ec95373d29ac6fbbb |
| Test summary | release/test-source-v2/test-summary.json | 3612dd7563007271832ae524a3caefd27a5f424157e7dd01f1cb04b9fbbb50c1 |

`content_sha256` trong handoff là **hash canonical payload**, giá trị `6b080c83c22d8598d6b76c2a7390109fefe9e56b07e1f02fe52cbb6e1fd73f32`; không dùng nó thay byte hash `aa2421…` của cả file. Hai loại hash đã được kiểm riêng.

## Những thành phần phải giữ cùng nguồn teacher

- [Model/tokenizer merged original](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/artifact.json): manifest pin từng file weights/config/tokenizer/generation config. Đã đối chiếu toàn bộ file với manifest, không nạp model. Header weights có282tensor:258F16/24F32; không tự cast toàn model theo config float16.
- [Selection adapter](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/selection.json), [quyết định original](../../../configs/phase02/merged-release.json), [báo chênh lệch merge](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/merge-comparison.json) và legacy merge-verification. Giữ checkpoint resume riêng; không thay bằng latest hoặc bản merged.
- [Test source policy](../../../configs/phase02/test-source-v2.json), [audit tokenizer](../../../artifacts/phase02/test-source-policy-20261207-001/source-audit.json), teacher freeze2 và test freeze3. Test source605, không truncate/skip; decoding giữ greedy1/do_sample=false/use_cache=false/max_new_tokens391, cap_hit_policy=record_and_score. Train source327/target55 và recipe LR2e-4/1epoch/r4-alpha8/gradient checkpointing giữ nguyên.
- [Baseline test report](../../../jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/baseline/report.json), [teacher test report](../../../jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/merged/report.json), predictions đi cùng và [test summary](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/test-summary.json).

## Kết quả test phải được giữ đúng

Hai model cùng4.000cặp, mỗi model8.000output có hướng, tổng16.000output; hash/count/membership và binding source-v2 khớp. Chênh lệch bên dưới là teacher−gốc, đơn vị điểm, làm tròn2chữ số:

| Hướng | Metric | EnViT5 gốc | Teacher merged | Chênh lệch |
|---|---|---:|---:|---:|
| EN→VI | chrF++ | 61,67 | 58,33 | −3,34 |
| EN→VI | BLEU | 38,49 | 33,91 | −4,58 |
| VI→EN | chrF++ | 63,10 | 60,91 | −2,19 |
| VI→EN | BLEU | 31,76 | 29,38 | −2,38 |

IT communication giảm mạnh nhất; IT technical cũng giảm ở cả hai hướng. General VI→EN tăng nhẹ(+1,37chrF++/+0,20BLEU). Cap-hit/without-EOS: gốc2/2, teacher1/1; các output này giữ nguyên và tính đủ metric theo policy, không coi là kết thúc bản dịch bình thường. Điểm cao hơn phản ánh gần bản tham chiếu hơn, không tự bảo đảm đúng nghĩa mọi câu.

Test chạy hoàn tất không có nghĩa teacher tốt hơn base. Giữ teacher original theo quyết định đã chốt, không chọn lại/tune/train dựa trên test. `selection_after_test=false` ghi nhận nguyên tắc này; không phải GPU/test lỗi. Các report lỗi/trần nguồn legacy và `accepted=false` của phép exact cũ giữ nguyên lịch sử, không sửa thành true.

## Giả thuyết về chênh lệch nguồn dữ liệu — chưa xác định nguyên nhân

Theo [quy trình Phase 1](../../phase01/current/WORKFLOW.md), train được sinh bằng AI; validation/test lấy từ dữ liệu thực tế và được khóa riêng trước khi sinh train. Validation trước/sau train dùng cùng membership. Điểm giảm đã xuất hiện ở base+adapter trước merge, theo [review và metric validation](../../../jobs/phase02/r4-teacher-cmd-20261204-001/review/README.md); vì vậy không có cơ sở quy mức giảm chính cho merge.

Một giả thuyết là train AI sinh khác holdout thực tế về dạng câu, văn phong, độ dài, mật độ thuật ngữ, thông báo/UI, placeholder/code và độ đa dạng. Model có thể thích nghi với kiểu dữ liệu sinh nhưng chuyển sang câu thực tế chưa tốt. Đây là hướng giải thích khả dĩ, **chưa có thực nghiệm kiểm soát để xác nhận hoặc lượng hóa đóng góp**. Không kết luận AI sinh mặc nhiên kém chất lượng hoặc là nguyên nhân chính/duy nhất. Chưa tách được ảnh hưởng nguồn dữ liệu với lượng/coverage, LR/recipe, rank và adapter chung hai hướng; so điểm trên bộ đánh giá khác của dự án khác cũng không chứng minh nhân quả.

[Teacher v2.1](TEACHER_V2_1_PLAN.md) chỉ lưu hướng kiểm tra dự phòng. Nếu sau này được yêu cầu, có thể đối chiếu thống kê/coverage train với validation rồi thiết kế thử nghiệm có kiểm soát riêng. Không lấy câu, IDs hoặc reference validation/test làm nguồn sinh hay đưa vào train. Test hiện tại đã mở: giữ nguyên dữ liệu và không dùng kết quả để tune/chọn lại teacher; nghiên cứu tương lai cần kế hoạch đánh giá riêng minh bạch. Chưa chạy thêm thống kê hoặc thực nghiệm cho giả thuyết này. Phase 2 vẫn hoàn tất, teacher merged original và handoff-v2 đã chọn không đổi.

## Bàn giao không tự mở Phase 3

Handoff ghi phase03_method=shrink-t5-and-copy-compatible-weights, teacher_generated_training_labels=false, glossary_role=independent-lookup-on-output-B, student_quality_verified=false. Cấu hình execution_enabled của Phase2 trong manifest là provenance run, không cấp quyền tự chạy Phase3.

Chat Phase3 đọc theo thứ tự:

1. [TEACHER_INPUT](../../phase03/current/TEACHER_INPUT.md): nguồn schema3 đã xác minh, refs/root, dtype và điều kiện sử dụng.
2. [CANDIDATE_A](../../phase03/current/CANDIDATE_A.md): giữ A10/10 và mapping `[0,1,2,4,5,6,7,9,10,11]` hai phía.
3. [TECHNICAL_PLAN](../../phase03/current/TECHNICAL_PLAN.md), sau đó [STATUS](../../phase03/current/STATUS.md): đọc thiết kế đã dùng và trạng thái thực thi, phân biệt fixture CPU với kết quả thật; không chạy lại các bước đã hoàn tất chỉ vì mở chat mới.

Tại thời điểm handoff nguồn07/12, student chưa được đánh giá nên manifest giữ `student_quality_verified=false`. Cập nhật08/12: Phase3 đã tạo/kiểm/đánh giá và hoàn tất [bàn giao local A10/10](../../phase03/current/COMPLETION.md), có các hạn chế đã chấp nhận. Không sửa cờ/hash trong manifest nguồn để phản ánh bước sau. Nguồn teacher đã nhận không tự cấp quyền thực nghiệm mới. Không tự mở phương án A merge, không merge hoặc teacher v2.1.
