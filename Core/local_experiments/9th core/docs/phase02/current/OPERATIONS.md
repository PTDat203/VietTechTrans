# Vận hành train: theo dõi, dừng và phục hồi

Hiện trạng ngày08/12/2026: Phase2 đã hoàn tất thực thi và bàn giao teacher merged ORIGINAL; Phase3 cũng đã hoàn tất tạo/kiểm/đánh giá, freeze/test và bàn giao local A10/10 (`portable=false`). [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi trạng thái hiện hành sau mốc bàn giao nguồn07/12 bên dưới. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Các lệnh trong trang giữ làm SOP đã dùng, không yêu cầu chạy lại.

**Mốc lịch sử ngày07/12/2026, tại lúc bàn giao nguồn Phase2 và trước thực thi Phase3:**

Xác nhận 07/12/2026: **Phase 2 đã hoàn tất về thực thi và bàn giao**. Teacher freeze2 original, test source-v2 freeze3, test đủ 8.000 output mỗi model và handoff-v2 schema3 exit0 đã được kiểm refs/hash bằng CPU/file. [Tổng kết và manifest](COMPLETION.md). Nguồn test605, không truncate/skip; train327/target55 và cap sinh391 giữ nguyên. Các lệnh dưới đây là SOP đã dùng, không yêu cầu chạy lại. Chưa thực nghiệm Phase 3 hoặc xác minh chất lượng student.

Ngày cập nhật:04/12/2026. Runner chung đã kiểm CPU/fault injection, probe EnViT5 GPU giới hạn và pause/resume qua process riêng; baseline CMD đã hoàn tất. Executor đã được dùng cho train/merge/test thật; xem [tổng kết ngày07/12](COMPLETION.md), phân biệt với bằng chứng chuẩn bị ngày04/12. [BACKEND](BACKEND.md) ghi tail/AMP/validation/resume mới; [RUNNER_CPU](RUNNER_CPU.md) ghi phạm vi kiểm CPU. Cấu hình học tại [WORKFLOW](WORKFLOW.md).

## Điều kiện bắt buộc trước train chính

Runner phải có đủ ba chức năng **theo dõi tiến trình trực tiếp**, **dừng khi phát hiện lỗi** và **pause/resume từ checkpoint đầy đủ mà không train lại từ đầu**. Chỉ cho phép train chính sau khi cả ba đã được triển khai và kiểm chứng theo mục kiểm bên dưới; config bật cờ hoặc kiểm metadata đơn thuần chưa đáp ứng điều kiện này. CPU fixtures đã kiểm điều khiển/state thật; backend teacher/AMP/CUDA và preflight vẫn cần kiểm trước train chính.

Pause chủ động phải lưu thành công tại ranh giới update an toàn trước khi thông báo đã dừng; resume khôi phục trạng thái học và vị trí dữ liệu, không chỉ nạp trọng số. Mất điện/kill process chỉ phục hồi tới checkpoint hoàn tất gần nhất, phần tính toán chưa lưu có thể phải chạy lại. Không hứa khôi phục toàn bộ bước chưa lưu.

## Theo dõi trực tiếp

Chọn giao diện ban đầu đơn giản: progress bar/console trực tiếp, log sự kiện JSONL chỉ thêm và status.json đọc được khi job đang chạy. Không cần dựng server/dashboard mới. Nội dung phải có:

- Run ID, trạng thái, giai đoạn load/audit/preflight/train/validation/save và thời điểm cập nhật gần nhất.
- Epoch hiện tại/trần; micro-batch và vị trí trong accumulation; số mẫu có hướng đã xử lý và optimizer update thực sự thành công/tổng dự kiến.
- Loss gần nhất/trung bình cửa sổ và learning rate. Scaler được lưu trong checkpoint; loss/state không hữu hạn hoặc skip không giải thích được bằng AMP overflow thì dừng. Gradient overflow theo policy bên dưới có giảm scale và replay cùng nhóm, không đếm thành update.
- Tốc độ sau warmup, thời gian chạy thực, tổng thời gian pause và ETA có nhãn ước tính. Pause không được làm sai tốc độ train.
- VRAM allocated/reserved/total, RAM nếu đọc được, checkpoint hoàn tất gần nhất và trạng thái save/readback. Giá trị không đọc được là unavailable, không giả thành0.

Progress thay đổi theo micro-batch, không chỉ in khi hết epoch. Log tóm tắt mặc định mỗi10optimizer update; checkpoint mỗi100update thành công, cuối epoch và khi pause. Khi chưa có bước thành công hoặc đang load/save, hiển thị đúng giai đoạn thay vì tăng phần trăm giả. Watchdog/timeout nếu được thêm phải phân biệt bước chậm với lỗi thật; không hứa dừng tức thì khi CUDA/OS đang treo.

## Trạng thái run

Luồng train: `prepared → preflight_passed → running → pausing → paused → running → training_completed`.

Sau train, luồng lý thuyết: `validation_evaluated → adapter_selected → merging → merge_compared → frozen → tested → handed_off`. `merge_compared` là cách gọi trong tài liệu, chưa phải state mới đã triển khai. Lượt validation theo epoch thuộc vòng train/đánh giá. Train và selection đã xong; chủ dự án chọn merged original và báo chênh lệch35/8.000output theo [chính sách mới](MERGE_COMPARISON.md). Merge A38/8.000output là phương án phụ. Prepare-release, teacher freeze2 và source-v2 test/handoff đã hoàn tất ở run thật. Pause/resume train không điều khiển merge hoặc kiểm merge độc lập.

Tại bất kỳ bước nào có thể chuyển sang `failed`; lỗi được lưu loại, thời điểm, stage, step, IDs/hashes cần thiết và checkpoint hợp lệ gần nhất. `training_completed` chỉ xác nhận hết phần train đã chọn; `frozen` chỉ sau chọn adapter, merge, lưu/nạp lại và kiểm validation. Một job bắt đầu hoặc một checkpoint xuất hiện không đủ để đánh dấu hoàn tất.

Chỉ một writer train/resume cho một run. Status là thông tin tiến trình, không thay manifest checkpoint/evidence đã kiểm. Chưa chạy code không được tạo status/approval giả để mở bước tiếp theo.

## Khi nào phải dừng

| Tình huống | Hành vi bắt buộc |
|---|---|
| Sai dữ liệu/schema/quota/hash, source–target hoặc direction binding | Dừng trước optimizer update tiếp theo, giữ đầu vào và báo record liên quan |
| Loss NaN/Inf, state không hữu hạn hoặc gradient non-finite không phục hồi được theo policy AMP | Không cập nhật trọng số lỗi, dừng và giữ checkpoint tốt trước đó; không che lỗi bằng log loss hữu hạn giả |
| CUDA OOM, lỗi device/driver hoặc tài nguyên | Dừng; không tự cắt câu, đổi batch/precision/optimizer/CPU hoặc bỏ cặp |
| Lỗi đọc/ghi, thiếu dung lượng, save/hash/readback không đạt | Không công bố checkpoint mới hoặc cập nhật latest; giữ checkpoint hoàn tất cũ |
| Mất binding model/tokenizer/config/RNG/data khi resume | Từ chối resume; không repin hoặc khởi tạo lại để tiếp tục |
| Lệnh pause chủ động | Kết thúc tại ranh giới optimizer update hợp lệ, lưu/kiểm checkpoint rồi chuyển paused |

AMP GradScaler là một phần trạng thái train; bước bị scaler bỏ qua không được đếm là optimizer update thành công. Policy ban đầu strict dừng trước khi scaler giảm scale. Ngày05/12/2026 chủ dự án cấp phép sửa nhánh overflow theo contract bên dưới và kiểm synthetic trước, chưa chạy lại GPU. Kiểm trọng số adapter sau update; nếu trở thành non-finite thì đánh dấu failed, không công bố checkpoint đó và chỉ phục hồi từ checkpoint tốt trước.

### Phục hồi gradient overflow: amp-replay-v1

1. Loss phải hữu hạn; khi gradient sau unscale không hữu hạn và GradScaler đang bật, kiểm weights/optimizer/scaler còn hữu hạn. Không áp phục hồi cho lỗi loss, data/binding, OOM hoặc I/O.
2. Gọi GradScaler.step/update bình thường với hook xác nhận optimizer **không chạy**, scale mới thực sự giảm. Skip không kèm gradient overflow hoặc không giảm scale là lỗi; không tăng scheduler/update.
3. Xóa gradient lỗi. Khôi phục RNG Python/NumPy/Torch CPU/CUDA, model buffers, cursor và counters về đầu nhóm accumulation. Giữ scale vừa giảm, tính lại **cùng toàn bộ nhóm mẫu**, kể cả nhóm tail ngắn; không bỏ mẫu hoặc chỉ tính lại micro cuối.
4. Tối đa4lần replay/update, scale mới tối thiểu1. Đây là giới hạn vận hành, không đổi LR/rank/alpha/epoch/batch/precision. Overflow vượt giới hạn vẫn failed; không retry vô hạn hoặc đổi cấu hình. Budget của update đang retry được lưu qua pause/resume để không reset giới hạn.
5. `amp_policy` ghi chuyển từ strict-v1 khi nạp checkpoint lịch sử. `amp_overflow_retry`/`amp_overflow_exhausted` ghi old/new scale, retry, discarded sample IDs và counters_rolled_back; console báo rõ. Progress lưu policy/version, số overflow, số micro tính toán lỗi đã hủy (`amp_discarded_micro_batches`) và retry budget. Raw events có thể chứa micro của lần thử thất bại; dùng event rollback và update_committed để xác định coverage, không đếm mọi dòng micro thành mẫu học thành công. Thời gian retry vẫn thuộc thời gian hoạt động thật.
6. Pause đến giữa nhóm có overflow: hủy lần tính lỗi, khôi phục đầu nhóm và lưu checkpoint an toàn với scale mới/RNG/cursor/budget; chỉ sau commit mới báo paused. Resume tính lại nhóm còn thiếu. Crash chỉ dùng checkpoint hoàn tất gần nhất; lần giảm scale chưa lưu có thể phải thực hiện lại.

Recipe/config/engine identity và file checkpoint lịch sử giữ nguyên; policy vận hành được ghi bổ sung vào events/status và checkpoint mới, không giả chính sách này đã có trong run cũ. Checkpoint mới có policy khác hoặc thiếu counters/budget bị từ chối. Kiểm CPU dùng GradScaler thật và hook tiêm Inf trên bài toán giả; chưa chứng minh overflow FP16/CUDA thật đã phục hồi, không dùng proof GPU strict cũ làm bằng chứng nhánh mới. [Bằng chứng](../../../artifacts/phase02/overflow-recovery-20261205-001/README.md).

Dừng khi phát hiện lỗi có nghĩa là dừng ở điểm kiểm an toàn gần nhất mà runner còn điều khiển được. Đứt điện/OS kill hoặc kernel không trả quyền điều khiển có thể không ghi được status cuối; lúc khởi động phải nhận ra run chưa kết thúc sạch. Không tiếp tục học từ trạng thái nghi ngờ sau OOM/non-finite để ghi thành checkpoint tốt.

## Checkpoint phải lưu những gì

Không chỉ lưu model/adapter. PyTorch mô tả checkpoint tiếp tục train cần cả trạng thái optimizer và vị trí train; Transformers hỗ trợ `resume_from_checkpoint` và các tùy chọn liên quan: [PyTorch](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html#saving-loading-a-general-checkpoint-for-inference-and-or-resuming-training), [Trainer](https://huggingface.co/docs/transformers/v4.57.1/en/main_classes/trainer). Phase2 đã có code pause/checkpoint/binding kiểm CPU; tích hợp PEFT/CUDA đã có và kiểm probe giới hạn; không coi là full run.

Mỗi checkpoint phục hồi phải giữ:

1. Adapter weights/config; ref/revision/hash model gốc và tokenizer; cấu hình model/precision. Model gốc đã pin dùng chung, không cần nhân bản toàn bộ vào từng checkpoint LoRA.
2. Optimizer state, LR scheduler state và FP16 GradScaler state.
3. Global optimizer step thành công, epoch, số mẫu đã commit và vị trí mẫu tiếp theo trong thứ tự shuffle.
4. Python/NumPy/PyTorch CPU/CUDA RNG state; seed, sampler/generator state hoặc thứ tự shuffle xác định và cursor đủ phục hồi. Với thiết kế ban đầu không có worker/prefetch riêng cần phục hồi thêm.
5. Cấu hình run, version thư viện/hardware liên quan, hash dữ liệu/manifest và thứ tự hai hướng. Giữ cùng chế độ padding/normalization. Lưu stage, số thời gian hoạt động/pause và trạng thái đánh giá đã hoàn tất để resume không làm sai tiến trình.
6. Manifest liệt kê file/hash, loại checkpoint, trạng thái completed và thời điểm công bố.

Chỉ lưu tại ranh giới optimizer update, khi accumulation đã về0; không cần lưu nửa bộ gradient. Nếu pause đến giữa accumulation, xử lý nốt update hiện tại nếu không có lỗi rồi lưu. Không dùng `save_only_model=true` cho checkpoint phục hồi; file model để inference hoặc bản đã merge không đủ thay thế checkpoint này.

Ghi vào thư mục tạm cùng filesystem, flush/readback/hash, công bố thư mục checkpoint hoàn tất và manifest trước, rồi cập nhật con trỏ latest sau cùng. Checkpoint chưa hoàn tất/đang save không được chọn để resume hoặc làm teacher. Giữ nguyên checkpoint tốt khi lỗi ghi, không sửa hash của snapshot cũ. Ghi trước ngân sách dung lượng cho model gốc, checkpoint và file tạm; retention hiện chốt keep_all, không tự xóa checkpoint.

## Pause và resume chủ động

### Pause

1. Người chạy gửi yêu cầu pause; runner ghi nhận và hiển thị `pausing`.
2. Runner đi đến ranh giới update an toàn, không nhận thêm update sau điểm dừng. Nếu update phát sinh lỗi thì đi nhánh failed thay vì paused.
3. Lưu checkpoint đầy đủ, đọc lại manifest/hash và vị trí next sample.
4. Chỉ sau khi save đạt mới thông báo `paused`, nêu checkpoint và bước đã commit. Dừng không làm mất phần update đã commit trước điểm pause.

Ctrl+C lần đầu chuyển thành yêu cầu pause an toàn, không lập tức xóa trạng thái; nhấn cưỡng bức lần nữa hoặc kill process được xem là dừng đột ngột. CLI `synthetic-pause/resume` và SIGINT đã kiểm trên fixture CPU. Mô tả chưa chạy PEFT/FP16/CUDA thuộc mốc scaffold cũ; probe GPU và pause/resume qua process riêng đã có, run thật đã được người dùng tiếp tục và hoàn tất. Giữ proof cũ theo policy/thời điểm đã chạy, không lấy riêng kiểm CPU làm bằng chứng phục hồi teacher thật. Console là giao diện hiện có, chưa có nút giao diện riêng.

Nếu yêu cầu pause đến trong validation, dừng ở ranh giới mẫu/batch suy luận và giữ checkpoint train hoàn tất trước đó. Ghi evaluation chưa hoàn tất; khi resume có thể chạy lại lượt validation dở, không train lại epoch đã lưu. Nếu đang save, hoàn tất hoặc báo save lỗi trước khi xác nhận paused. Trước khi có checkpoint train đầu tiên, chưa thể hứa phục hồi phần tính toán chưa được lưu.

### Resume

1. Chỉ chọn checkpoint completed của đúng run; kiểm đủ file/hash, model/tokenizer, dữ liệu, cấu hình và cursor. Một checkpoint cũ hơn latest chỉ được dùng khi rollback được ghi rõ, không giả đã giữ các bước sau nó.
2. Nạp lại model/adapter, optimizer, scheduler, scaler và RNG; phục hồi epoch, shuffle/cursor và counters.
3. Bắt đầu từ mẫu tiếp theo sau phần đã commit, không quay về epoch0, không nhân đôi hai hướng hoặc reset budget/LR.
4. Ghi sự kiện resumed và liên kết checkpoint nguồn; tiếp tục log/tiến trình cùng run. Pause không tăng số epoch hoặc đổi lịch học.

Nếu thiếu optimizer/RNG/cursor, báo không đủ điều kiện resume; không tự tạo optimizer mới rồi gọi đó là tiếp tục chính xác. Đổi dữ liệu, số epoch tối đa/scheduler, method hoặc batch được xem là thay đổi experiment, cần ghi riêng. Phục hồi chức năng không đồng nghĩa bảo đảm bitwise giống nhau trên GPU/môi trường khác.

## Mất điện, crash hoặc dừng khẩn cấp

Phục hồi từ checkpoint hoàn tất gần nhất, không từ file đang ghi dở. Với chu kỳ100update, có thể phải tính lại phần sau lần lưu gần nhất; tối đa100update tương đương khoảng800mẫu có hướng trong cấu hình batch1/accumulation8 nếu sự cố xảy ra trước lần công bố kế tiếp. Nếu checkpoint đến hạn lưu mà thất bại, run phải dừng, không tiếp tục làm khoảng rollback tăng vô hạn.

Không hứa giữ toàn bộ bước cuối khi máy mất điện. Cam kết cần kiểm chứng là không phải bắt đầu từ đầu nếu còn checkpoint đầy đủ/hợp lệ, dữ liệu và model gốc vẫn còn. Một log nói đã chạy đến bướcN không thay thế checkpoint mới nhất thực sự đã commit.

## Kiểm chứng bắt buộc trước train chính

- Synthetic: chạy liên tục và pause/resume ở ranh giới đã chọn; kiểm counters, LR/optimizer/scaler/RNG, thứ tự mẫu và trọng số trong môi trường kiểm xác định.
- Pause giữa accumulation: không checkpoint nửa update, không lặp/bỏ mẫu đã commit sau resume.
- Tiêm lỗi NaN/Inf, I/O và save dở: không optimizer update lỗi, không đổi latest, checkpoint tốt vẫn đọc được.
- Kill/crash mô phỏng: checkpoint chưa công bố bị bỏ qua, rollback được ghi rõ; không reset từ đầu khi còn checkpoint hợp lệ.
- Resume sai hash/data/config, thiếu file, writer thứ hai: đều bị từ chối, không tự sửa hoặc repin.
- Theo dõi trực tiếp: progress cập nhật khi chạy thật, log/status khớp số update và vị trí; resume giữ counters và phân biệt thời gian pause.
- GPU preflight thật trên train mới: xác nhận bộ nhớ, số học và một lần save/reload thực tế; toy/synthetic không đủ chứng minh vừa4GB hoặc chất lượng dịch.

Đã kiểm thực thi CPU gồm update/model/optimizer/scaler/RNG thật, pause/resume qua tiến trình khác, fault injection và hard process exit. Probe GPU/AMP/CUDA/EnViT5 và resume qua process riêng đã có; full train đã hoàn tất. Không suy các số probe thành phép đo tổng dung lượng checkpoint hoặc benchmark mọi độ dài. Phân biệt kết quả tại [IMPLEMENTATION](IMPLEMENTATION.md) và [RUNNER_CPU](RUNNER_CPU.md); không lấy tests phase1 hoặc kiểm metadata làm bằng chứng thay phần thực thi còn thiếu.

## Lệnh vận hành hiện hành

Người dùng tự chạy từng bước bằng CMD, không khởi chạy/polling GPU qua Codex. Xem [RUN_FROM_CMD](RUN_FROM_CMD.md). Notebook chỉ đọc file đã lưu, không tự xác nhận process sống hoặc tự resume.

Trước mỗi checkpoint, runner kiểm mức trống tối thiểu đã pin (8 GiB); dưới mức thì dừng và giữ checkpoint cũ. keep_all không tự xóa, tổng nhu cầu đĩa chưa đo trên full sampler.

Sau merge, báo số/tỷ lệ output khác và chênh lệch metric/cờ sinh trên validation; không gán đạt/trượt do không giống hệt. Các JSON/log accepted=false/MERGE_MISMATCH cũ giữ nguyên. Code mới dùng quyết định original và report chênh lệch; prepare-release/freeze là CPU, test thật chỉ khi người dùng chủ động gọi sau freeze hợp lệ. Run thật đã hoàn tất test source-v2 và handoff; không tự đổi flags/hash hoặc gọi lại action để chọn lại teacher. Bước test chỉ đọc corpus sau xác minh chuỗi artifact/evidence thật.
