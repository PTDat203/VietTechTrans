# Triển khai Phase 2

Hiện trạng ngày08/12/2026: Phase2 đã hoàn tất thực thi và bàn giao teacher merged ORIGINAL; Phase3 cũng đã hoàn tất tạo/kiểm/đánh giá, freeze/test và bàn giao local A10/10 (`portable=false`). [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi trạng thái hiện hành sau mốc bàn giao nguồn07/12 bên dưới. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Các lệnh trong trang giữ làm SOP đã dùng, không yêu cầu chạy lại.

Phạm vi view test/handoff cập nhật08/12: ngoài kiểm summary/report/hash/binding/flags, view source-v2 đối chiếu ID/pair/group/hướng/thứ tự của từng prediction với metadata audit nguồn và tính lại metric từ prediction/reference đã lưu. View legacy chỉ kiểm ID duy nhất và metric, chưa xác nhận membership theo audit. Hai view luôn ghi rõ reference so với corpus đã khóa chưa được đối chiếu trong view (`verification_scope.reference_checked_against_locked_corpus=false`, check chờ); notebook không mở corpus test. Metric được tính lại không chứng minh reference đúng corpus hoặc chất lượng tốt. Gate producer handoff vẫn kiểm membership/reference bằng reader đã được cấp phép; không dùng view thay gate đó. [Hồ sơ sửa phạm vi](../../../artifacts/reconciliation-view-scope-20261208-001/).

**Mốc lịch sử ngày07/12/2026, tại lúc bàn giao nguồn Phase2 và trước thực thi Phase3:**

Xác nhận 07/12/2026: **Phase 2 đã hoàn tất về thực thi và bàn giao**. Teacher freeze2 original, test source-v2 freeze3, test đủ 8.000 output mỗi model và handoff-v2 schema3 exit0 đã được kiểm refs/hash bằng CPU/file. [Tổng kết và manifest](COMPLETION.md). Nguồn test605, không truncate/skip; train327/target55 và cap sinh391 giữ nguyên. Các lệnh dưới đây là SOP đã dùng, không yêu cầu chạy lại. Chưa thực nghiệm Phase 3 hoặc xác minh chất lượng student.

Train thật đã hoàn tất; original và A đã kiểm8.000output, khác lần lượt35và38. Chủ dự án **chọn original**, đưa A và không merge thành [phương án phụ](../supplementary/README.md). [Chính sách tài liệu mới](MERGE_COMPARISON.md) báo chênh lệch thay đạt/trượt theo exact. Đã triển khai **prepare-release CPU → freeze schema2 → test gate → handoff schema2** theo quyết định original. Compare_exact chỉ xác minh file legacy, không là gate chất lượng. Các bước đã chạy; nguồn bàn giao hiện hành là test source-v2/handoff schema3, không dùng handoff schema2 legacy thay thế. Mọi lệnh model vẫn có guard --execute/config/pin; config mặc định đóng.

Mốc05/12: TorchEngine/TrainingRunner có `amp-replay-v1`, backoff/replay cùng accumulation với RNG/buffers/cursor, bounded budget giữ qua checkpoint. Legacy engine identity/config/recipe không đổi để đọc checkpoint cũ; thay đổi policy vận hành được ghi riêng vào events/progress mới, không giả proof GPU cũ đã kiểm nhánh mới. 110tests CPU đạt (12kiểm overflow mới), checkpoint thật4700 và toàn bộ pin giữ nguyên; chưa chạy lại GPU. [Contract](OPERATIONS.md#phục-hồi-gradient-overflow-amp-replay-v1), [bằng chứng](../../../artifacts/phase02/overflow-recovery-20261205-001/README.md).

| Module / script | Trách nhiệm |
|---|---|
| `configuration.py`, `data.py`, `dataset.py` | Kiểm config, view hai hướng, reader chọn split; test chỉ qua load_frozen_test |
| `local_model.py`, `tokenization.py` | Pin local model/tokenizer/environment, audit, prefix/padding không truncate |
| `runner.py`, `torch_engine.py`, `checkpoint.py`, `workspace.py` | Update, progress/stop lỗi, full state/pause/resume, atomic checkpoint và writer lock |
| `backend.py`, `preflight.py` | Nối train/baseline/checkpoint validation và proof GPU |
| `validation.py` | Generation, predictions/flags, corpus metric/signature, atomic report; validation/test tách binding/kind |
| `completion.py` | Review/select, merge, reload/so chính xác, freeze thật, test và bàn giao |
| `merge_export.py` | A: delta/cộng FP32 trên base đã nạp, cast một lần về dtype base, unload adapter không merge thêm |
| `manual.py`, `configs/phase02/manual-run.json` | Profile CMD có ref/hash, ready chỉ đọc, chọn đúng một thao tác |
| `notebook_views.py`, `notebooks/phase02/` | Sáu màn trình bày read-only, chưa có artifact thì báo chờ |
| `scripts/phase02/run_phase2.cmd` | Wrapper offline, Python local, không tự nối bước |

CLI cơ sở `scripts/phase02/teacher.py` có audit/preflight/baseline-validation/train/checkpoint-validation/pause/resume và review-prepare/select/merge/verify-merged-validation/prepare-release/freeze/test/handoff. Dùng [wrapper CMD](RUN_FROM_CMD.md) để tránh nhập sai ref/hash/run-id. `dataset-check` chỉ cho train/validation, metadata freeze giả không mở được test.

Artifact sau train ở `jobs/phase02/<run_id>/`: `review/`, `release/selection.json`, `release/teacher-merged/`, `evaluation/validation/merged/`, `release/merge-verification.json`, `release/freeze.json`, `evaluation/test/{baseline,merged}/`, `release/test-summary.json`, `release/phase03-handoff.json`.

Bản merged chứa đầy đủ model/tokenizer độc lập, manifest hash mọi file, không còn adapter ngoài; cấm symlink/shard/tokenizer trỏ ra ngoài snapshot. Verifier freeze đọc file thật, checkpoint/selection/validation, quyết định original và report chênh lệch đã công bố, tính lại số liệu rồi đối chiếu toàn payload/pins. Nó không yêu cầu accepted=true ở legacy proof. Reader test xác minh chuỗi này trước corpus test; freeze schema1 chỉ được validator thuần đọc như lịch sử, không tự mở test ở runtime mới. Không sửa accepted trong artifact cũ.

Selection chứa snapshot review, không phụ thuộc draft tiếp tục bị sửa. Chọn checkpoint gắn đúng report đã chấm; không lấy latest thay vì được chấm. Giữ resume checkpoint tách bản inference merged. Writer lock ngăn train/release ghi đồng thời trong cùng run; pause là yêu cầu điều khiển riêng.

Nhánh A: CLI completion có `--release-variant merge-a`; wrapper có merge-a/verify-merged-validation-a và các action mốc6–7 hậu tố-a. TeacherWorkspace định tuyến release/evaluation, load_frozen_test và handoff cùng nhánh; selection/checkpoint/recipe dùng chung. Manifest A có merge_policy riêng; không nhận snapshot/report/proof original cho gate A. Notebook mặc định giữ original; `load_view(..., release_variant='merge-a')` xem A. [Contract/lệnh A](MERGE_A.md). Không có pause/resume từng câu hoặc targeted35probe trong lượt này.

Tests dùng fixture trong tests/.synthetic_runs, T5 cực nhỏ/CPU và PEFT thật trong môi trường sẵn có. Loader CPU fixture thay phần đặt EnViT5 lên CUDA, không thay phép merge/save/reload hoặc giả metric. Không lấy kiểm CPU làm bằng chứng full EnViT5 FP16. [Báo cáo kiểm](../../../artifacts/phase02/remaining-preparation-20261204-001/README.md).

Kiểm nhánh A ngày06/12: 12 kiểm mới và toàn bộ 122 tests Phase2 đạt trên CPU, không skip; bao phủ phép cộng/cast, mixed dtype, tensor ngoài LoRA, save/reload, giữ artifact cũ, định tuyến snapshot/report/freeze/test/handoff trong fixture. [Log và giới hạn](../../../artifacts/phase02/merge-a-preparation-20261206-001/README.md). Sau mốc CPU, người dùng đã chạy A trên EnViT5 thật:38/8.000output khác; A được giữ làm phương án phụ. Không chạy lại suite trong lượt sửa tài liệu.

## Contract release original mới

`contracts.py` kiểm metadata quyết định/freeze schema2; `release_policy.py` đọc quyết định và tính thống kê chênh lệch. Config mới `configs/phase02/merged-release.json` có content hash, authority của chủ dự án, run/config/selection/artifact/reference-validation/merged-validation/legacy-verification pins. Đây là config local tin cậy ghi lại chỉ định chủ dự án; self-checksum chứng minh consistency, không phải chữ ký xác thực bên ngoài. Không thay profile/config/weights đã pin.

`prepare-release` chạy CPU dưới cùng writer lock, kiểm toàn chuỗi và publish immutable `release/merge-comparison.json`; replay cùng bytes được, khác evidence bị từ chối. Lệnh không tự freeze/test. Freeze schema2 thêm release_variant=original, policy=report-differences-no-exact-gate-v1, release_decision và merge_comparison pins; validation status=compared. Handoff schema2 mang cùng pins và giữ legacy merge_verification làm lịch sử. Decision.ref là ref từ project root; các ref model/report là ref từ run root. Reader luôn kiểm file thật, không chỉ tin metadata.

Mốc kiểm chuẩn bị06/12 trước khi chạy release thật:138tests CPU đạt199,576giây, không skip, gồm16kiểm policy. [Evidence](../../../artifacts/phase02/freeze-comparison-preparation-20261206-001/README.md). Tại mốc kiểm CPU đó chưa chạy release/test thật; trạng thái hiện hành07/12 đã hoàn tất freeze2/freeze3, test-v2 và handoff-v2 schema3 theo [COMPLETION](COMPLETION.md).

Thống kê gồm số/tỷ lệ dòng và nội dung khác, IDs, field khác, từng hướng/group, metric trước/sau/delta và generation statistics. Không accepted/tolerance/chấm đạt chất lượng trong summary. Legacy flags/reports giữ bytes. Nhánh A bị chặn ở prepare-release/freeze/test/handoff trước thực thi; không fallback sang A khi original lỗi. [Sổ CMD](AFTER_STAGE5.md).

## Kiểm viewer và ready sau rà soát07/12

Notebook05 kiểm summary đúng schema/run/protocol, đủ baseline và merged, count bằng hai hướng của test đã pin, ref/hash và identity mỗi model đúng freeze/config/source-v2. Thiếu một report hoặc đổi binding dù tính lại checksum vẫn bị chặn; viewer chỉ đọc metadata/report, không mở corpus test hoặc chạy model.

`ready` đọc status train cùng run. Khi training_completed với counters đủ, trả training_completed=true và next_action=null; không đề xuất resume hoặc tự chuyển bước. Đây là trạng thái train đã lưu, không thay phép kiểm release/handoff. [Kiểm hồi quy/bảo toàn](../../../artifacts/phase02/reconciliation-20261207-001/verification.json).

## Test source-v2 và binding

`test_policy.py` audit toàn nguồn bằng tokenizer local CPU, kiểm parent teacher freeze2 và config policy riêng; prepare-test-v2 tính lại tokens/audit trước publish immutable release/test-source-v2/freeze.json(schema3, teacher_test_freeze). Không sửa freeze2 hoặc train profile; source_max605là max audit test, không giới hạn kiến trúc/train. Reader source-v2 kiểm freeze2/3/policy/audit trước I/O test và examples hash/count sau đọc. Collator test-v2 dùng cap riêng, hai model cùng policy; lỗi báo rõ source_tokens/source_limit và phân biệt input rỗng, không truncate/skip.

Input policy nằm trong identity.binding của cả hai model; merged checkpoint pin test freeze3, baseline vẫn pretrained kèm cùng test policy. Output evaluation/test/source-v2/{baseline,merged}, summary release/test-source-v2/test-summary.json(schema2), handoff cùngfolder/schema3. Handoff.freeze giữ parent teacher freeze2, thêm test_freeze, test_input_policy/audit và test_protocol. Refs config/audit là project-root, model/release/report là run-root. Legacy report không có binding mới nên bị từ chối khi copy/reuse.

`test`/`handoff` legacy bị chặn khi config source-v2 có mặt, báo dùng action-v2 thay vì auto fallback. Reader legacy vẫn phục vụ kiểm/audit kỹ thuật sau teacher freeze2; source-v2 cần chỉ định protocol và test freeze3 hợp lệ. Không có per-sentence resume: evaluator giữ predictions trong RAM đến hết view rồi publish; phần dở có thể phải chạy lại. Pending/failure cũ không xóa hoặc sửa.
