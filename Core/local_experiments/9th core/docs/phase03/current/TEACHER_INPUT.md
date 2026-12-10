# Thông số teacher merged cho Phase 3

Nguồn xác nhận 07/12/2026: **Phase 2 đã hoàn tất và bàn giao teacher merged ORIGINAL**, handoff-v2 schema3/source-v2 exit0. Đã kiểm manifest và refs/hash bằng CPU/file; [TEACHER_INPUT](TEACHER_INPUT.md) và [tổng kết Phase2](../../phase02/current/COMPLETION.md). Test đủ8.000output mỗi model/tổng16.000, nguồn605/không truncate-skip/cap sinh391. Sau nhận nguồn, chủ dự án đã tự tạo/kiểm/đánh giá A và chọn làm kết quả cuối nhánh chính; freeze/test/handoff local A đã hoàn tất ngày08/12/2026. Bên nhận xem [hướng dẫn App Product](../TIEP_NHAN_APP_PRODUCT.md); không đổi pin teacher do cập nhật tài liệu. Trạng thái mới tại [STATUS](STATUS.md); không sửa hash teacher hoặc bằng chứng bàn giao nguồn.

Cập nhật 06/12/2026. **Chủ dự án đã chọn EnViT5 sau train, snapshot merged ORIGINAL làm teacher để bàn giao Phase 3.** Snapshot, teacher freeze2, test source-v2 freeze3 và handoff hợp lệ đã có. Việc nhận nguồn không tự cấp quyền nạp/chuyển teacher hoặc chạy thực nghiệm Phase3.

## Nguồn teacher đã chọn

ORIGINAL Phase2 là teacher EnViT5 đã fine-tune bằng LoRA, rồi merge adapter vào trọng số model nền và xuất thành snapshot weights đầy đủ. ORIGINAL là tên nhánh merge ban đầu đã được chọn; khi nạp đúng snapshot này không cần nạp riêng adapter LoRA. Phase3 A10/10 được tạo bằng cách giảm số block và chép trọng số từ bản merged ORIGINAL này. Merge A của Phase2 là nhánh thử cách merge, được giữ riêng trong hồ sơ phương án phụ.

| Mục | Giá trị |
|---|---|
| Model gốc | VietAI/envit5-translation |
| Revision base/tokenizer | 840bc88104d5a4277af740eaedb024df8c3093e7 |
| Run Phase 2 | r4-teacher-cmd-20261204-001 |
| Checkpoint được chọn | step-00017948-ba08d6592be14e068a7c2cb7adbbc7c1 |
| Lượt học | Một epoch, 17.948 update, 143.582 mẫu có hướng |
| Adapter đã merge | Một LoRA chung hai hướng, q/v, r4/alpha8/dropout0 |
| Snapshot teacher | jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/ |
| Weights đầy đủ | model.safetensors; không còn tensor LoRA riêng trong header |

Lựa chọn gắn đúng checkpoint đã tạo report validation, không đổi sang latest chỉ vì checkpoint mới hơn. Các nguồn kiểm được: [selection](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/selection.json), [manifest merged](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/artifact.json), [config merged](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/config.json).

## Cấu trúc đọc trực tiếp từ bản merged

| Thông số | Giá trị |
|---|---|
| Class / model_type | T5ForConditionalGeneration / t5 |
| Encoder / decoder | 12 / 12 block, index 0–11 ở mỗi phía |
| d_model / d_ff | 768 / 2048 |
| num_heads / d_kv | 12 / 64 |
| vocab_size | 50.048 |
| Feed-forward | gated-gelu, dense_act_fn=gelu_new |
| Dropout / layer norm epsilon | 0,1 / 1e-6 |
| Relative attention | 32 bucket, max_distance=128 |
| tie_word_embeddings | false: giữ lm_head riêng với embedding |
| Embedding encoder/decoder | Dùng shared embedding theo cấu trúc T5 |
| pad / eos / decoder_start | 0 / 1 / 0 |
| dtype trong config | float16 |
| use_cache trong config | false |
| Transformers ghi trong config | 4.57.6 |

Đây là thông số của snapshot merged hiện có, không còn chỉ suy từ pretrained config. Không tự thay vocabulary, head, kích thước ẩn, activation, token IDs hoặc quan hệ chia sẻ weights khi chọn phương án giảm block.

## Dtype và kích thước weights thực tế

Đã đọc header safetensors và đối soát hash file theo manifest; không nạp giá trị tensor hoặc khởi tạo model.

| Mục | Quan sát từ file |
|---|---|
| Tensor được lưu | 282 |
| Tổng phần tử trọng số được lưu | 275.102.976 |
| F16 | 258 tensor, 237.354.240 phần tử |
| F32 | 24 tensor, 37.748.736 phần tử |
| File model.safetensors | 625.737.120 byte, khoảng 596,75 MiB |
| shared.weight / lm_head.weight | Hai tensor riêng, mỗi tensor có shape [50048,768], dtype F16 |
| 24 tensor F32 | DenseReluDense.wo.weight: 12 encoder + 12 decoder, mỗi tensor shape [768,2048] |

**Không coi toàn bộ weights là F16 chỉ vì config ghi float16.** Khi chép lớp phải giữ dtype của từng tensor và kiểm lại khi lưu/nạp. Không tự ép các tensor wo sang F16 như một thay đổi phụ không được ghi nhận. Nếu muốn đổi precision để giảm thêm dung lượng thì tách thành phương án/đánh giá riêng.

Do có cả F16/F32, không lấy số tham số × 2 byte để nhận là dung lượng thực tế. Dung lượng file cũng không phải RAM/VRAM khi model chạy.

## Điều kiện dịch và mốc chất lượng đã có

Giữ tokenizer đi cùng snapshot: tokenizer.json, tokenizer_config.json, spiece.model và special_tokens_map.json. Đầu vào hai hướng giữ prefix `en:`/`vi:` theo [encoding hiện hành](../../../src/core9/phase02/tokenization.py).

Protocol Phase 2 đang dùng: greedy, num_beams=1, do_sample=false, max_new_tokens=391, use_cache=false; cap_hit_policy=record_and_score. Train/validation source327; target55 là giới hạn nhãn train, không phải giới hạn sinh391. Test dùng policy riêng source605, không truncate/skip, giống nhau cho base và teacher; max_new_tokens391 không đổi. Cấu hình đầy đủ tại [profile đã pin](../../../artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json).

Adapter được chọn đã có đủ 8.000 output validation, 0 cap-hit. Review 60 mẫu gồm 43 mẫu chấp nhận và 17 mẫu có vấn đề; chủ dự án vẫn chọn teacher này. Tổng metric sau train giảm so với base ở cả hai hướng. [Review và metric](../../../jobs/phase02/r4-teacher-cmd-20261204-001/review/README.md).

Đó là kết quả base+adapter trước merge, không lấy thay số của merged khi có chênh lệch. [Đối chiếu original](../../phase02/current/MERGE_COMPARISON.md) ghi metric trước/sau và chênh lệch thật; không khẳng định tương đương chính xác. Phase3 vẫn đánh giá model nhỏ với reference thật, không dùng bản dịch teacher làm nhãn train.

## Hash nhận diện snapshot đang quan sát

| File | Byte SHA256 |
|---|---|
| selection.json | cfe4a8401fd173fb88e5106e07a122ec5b0a5915f17a7f92c87ab3e93f00fc3e |
| teacher-merged/artifact.json | 0b2dd111274de83d36de3de7bd75e359f4f9b5e1a6ecfed71807d824ff2828e1 |
| teacher-merged/config.json | f839a71b029b04748328c0de00189cbfac0950705108d9978a39f57ebb7150f4 |
| teacher-merged/model.safetensors | 3342ffaaf2bef4cd903abbafa650e51deb196b29b3b759517c74c758f396b32c |

Manifest merged chứa hash/byte count của các file tokenizer và generation config còn lại. Các giá trị trên giúp nhận diện snapshot để soạn lý thuyết, không thay bộ kiểm handoff Phase 2.

## Bàn giao đã xác minh và trạng thái sử dụng nguồn

Quyết định mới nhất06/12/2026: chủ dự án chọn **merged original** ở bảng hash phía trên. [MERGE_COMPARISON Phase2](../../phase02/current/MERGE_COMPARISON.md) đổi đối chiếu thành báo mức khác nhau, không gán đạt/trượt theo exact. Original có35/8.000output khác(0,4375%),22EN→VI/13VI→EN,0cap-hit. Báo cáo cũ vẫn ghi accepted=false/metrics_equal=false dưới tiêu chí lúc chạy; giữ nguyên bytes và SHA256 `6a3a8487f610c6fe1964937b18f2d9a95d2a1db65b820725c0217016f9747bf2`, không sửa để mở gate.

Merge A đã có lượt thật38output khác và được đưa vào [nghiên cứu phụ](../../phase02/supplementary/MERGE_A.md), cùng [base+LoRA không merge](../../phase02/supplementary/BASE_LORA_UNMERGED.md). Không tự đổi nguồn sang A; merge A Phase2 không phải ứng viên A10/10 Phase3.

Nguồn chính thức là [release/test-source-v2/phase03-handoff.json](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json), schema3/test_protocol=source-v2/release_variant=original. Manifest trỏ đúng original ở bảng hash trên; không dùng release/phase03-handoff.json legacy hoặc merge-a thay thế.

- Project root: `C:/DoAn/Core/local_experiments/9th core`; run root: `jobs/phase02/r4-teacher-cmd-20261204-001/`.
- `model_ref=release/teacher-merged`, refs `release/` và `evaluation/` tính từ run root; refs `configs/` và `artifacts/` tính từ project root.
- Byte SHA256 handoff: `aa2421ce5a285610b651a18c95a83cc31f7712f1291516b992459ed817afb2f0`.
- `content_sha256=6b080c83c22d8598d6b76c2a7390109fefe9e56b07e1f02fe52cbb6e1fd73f32` là hash canonical payload, không phải byte hash cả file.
- Đã đối chiếu refs/hash teacher freeze2, test freeze3, selection, decision original, merge comparison, policy/audit source-v2, model/tokenizer và hai report/summary test. [Danh sách liên kết và hashes](../../phase02/current/COMPLETION.md#những-thành-phần-phải-giữ-cùng-nguồn-teacher). Giữ tất cả file được tham chiếu; handoff riêng lẻ không tự chứa model/evidence.

Test cuối của chính teacher original đã khóa thấp hơn base ở metric tổng hai hướng; [bảng test](../../phase02/current/COMPLETION.md#kết-quả-test-phải-được-giữ-đúng). Hoàn tất bàn giao không chứng minh teacher cải thiện hoặc student đã đạt. Manifest ghi shrink-t5-and-copy-compatible-weights, teacher_generated_training_labels=false, glossary_role=independent-lookup-on-output-B, student_quality_verified=false. execution_enabled của config Phase2 chỉ là provenance, không mở quyền Phase3.

Khi được yêu cầu thực nghiệm thật, consumer vẫn phải kiểm lại toàn bộ files/hash/config/tokenizer/binding ngay trước khi nạp/chuyển weights. Đã có consumer schema3/loader/CLI và đã dùng tạo/kiểm A thật; [IMPLEMENTATION](IMPLEMENTATION.md) phân biệt phần code/CPU giả với thực thi do chủ dự án tự CMD. Không cần chạy lại Phase2 để lấy nguồn; không tự tạo lại handoff hoặc sửa accepted/hash trong JSON cũ.

Mapping A10/10 và dtype/tensor theo [CANDIDATE_A](CANDIDATE_A.md) giữ nguyên. Code/kiểm CPU model giả đã được cấp phép và không cần handoff thật; phạm vi đó không mở GPU/inference/model nhỏ từ teacher thật. Teacher v2.1 vẫn là dự phòng chưa kích hoạt.
