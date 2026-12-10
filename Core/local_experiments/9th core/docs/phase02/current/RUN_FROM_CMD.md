# Chạy các mốc còn lại của Phase 2 bằng CMD

Hiện trạng ngày08/12/2026: Phase2 đã hoàn tất thực thi và bàn giao teacher merged ORIGINAL; Phase3 cũng đã hoàn tất tạo/kiểm/đánh giá, freeze/test và bàn giao local A10/10 (`portable=false`). [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi trạng thái hiện hành sau mốc bàn giao nguồn07/12 bên dưới. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Các lệnh trong trang giữ làm SOP đã dùng, không yêu cầu chạy lại.

**Mốc lịch sử ngày07/12/2026, tại lúc bàn giao nguồn Phase2 và trước thực thi Phase3:**

Xác nhận 07/12/2026: **Phase 2 đã hoàn tất về thực thi và bàn giao**. Teacher freeze2 original, test source-v2 freeze3, test đủ 8.000 output mỗi model và handoff-v2 schema3 exit0 đã được kiểm refs/hash bằng CPU/file. [Tổng kết và manifest](COMPLETION.md). Nguồn test605, không truncate/skip; train327/target55 và cap sinh391 giữ nguyên. Các lệnh dưới đây là SOP đã dùng, không yêu cầu chạy lại. Chưa thực nghiệm Phase 3 hoặc xác minh chất lượng student.

Quyết định mới nhất06/12: chọn **merged original**; đối chiếu validation báo35/8.000output khác(0,4375%) thay điều kiện đạt/trượt theo exact. A38output khác và không merge là [nghiên cứu phụ](../supplementary/README.md). [Chính sách hiện hành](MERGE_COMPARISON.md). Prepare-release/teacher freeze2 và source-v2 test/handoff đã hoàn tất. [SOP đã sử dụng](AFTER_STAGE5.md) giữ để đối chiếu, không yêu cầu chạy lại. Không chạy lại merge/validation để thay nhãn, không sửa report cũ. Train đã hoàn tất; các đoạn05/12 là lịch sử trước khi resume xong.

Cập nhật 04/12/2026. Baseline (mốc 1) đã hoàn tất: 4.000 cặp/8.000 output/3 cap-hit. Người dùng tự chạy từng bước dưới đây; không dán mọi lệnh thành một chuỗi chạy tự động. Hướng dẫn này không khởi chạy GPU hoặc mở test.

Mốc05/12/2026: train thật đã dừng `Non-finite gradient`, latest tốt update4700. Đã sửa nhánh `amp-replay-v1` để giảm scale/replay cùng accumulation có giới hạn và kiểm synthetic CPU; chưa chạy lại GPU hoặc thực hiện resume run thật. Các lệnh phía dưới là sổ thao tác, không phải yêu cầu chạy lại ngay. Giữ checkpoint/config/pin cũ; trước khi mở GPU tiếp cần đọc [bằng chứng và giới hạn](../../../artifacts/phase02/overflow-recovery-20261205-001/README.md).

## Quy ước chung

Mở **Command Prompt (CMD)**. Các lệnh dưới đây dùng thư mục:

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
```

Giữ nguyên run `r4-teacher-cmd-20261204-001` cho train và các bước sau vì baseline đúng binding đã nằm trong run này. Không chạy lại `run_baseline.cmd`, không đổi run-id, không sửa file đã pin hoặc bật config mặc định để vượt kiểm.

Wrapper `scripts\phase02\run_phase2.cmd` dùng Python CUDA có sẵn, chế độ offline và [manual-run.json](../../../configs/phase02/manual-run.json). Không cần activate conda, install hoặc tải lại model. Profile thực thi trỏ tới `artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json`; config mặc định `configs/phase02/teacher.json` vẫn `execution_enabled=false`.

Trong hướng dẫn, **thư mục run** là `jobs/phase02/r4-teacher-cmd-20261204-001/`, tính từ workspace trên. Mỗi lệnh chỉ làm một action. Sau khi lệnh trả về CMD, có thể gõ `echo %ERRORLEVEL%` ngay lập tức: 0 là không báo lỗi; số khác 0 phải đọc lỗi trước khi tiếp tục. Exit 0 riêng lẻ không thay điều kiện artifact/trạng thái ở từng mốc.

## Phạm vi pause/resume theo mốc

**Hai action `pause`/`resume` chỉ dùng cho train ở mốc 3**, bao gồm validation cuối epoch do chính runner train thực hiện. Không dùng chúng để điều khiển các mốc release sau train.

| Mốc/action đang chạy | Pause/resume được hỗ trợ | Khi bị ngắt |
|---|---|---|
| Mốc 2: `ready` | Không dùng pause/resume train | Đọc lỗi; có thể gọi lại ready sau khi xử lý nguyên nhân |
| Mốc 3: `train`/`resume`, gồm validation cuối epoch trong runner | Có, sau khi runner đã khởi tạo; theo hướng dẫn bên dưới | Pause an toàn rồi resume; crash chỉ phục hồi checkpoint hoàn tất gần nhất |
| Mốc 4: `review-prepare`/`select` | Không dùng pause/resume train | Giữ draft/evidence; kiểm phần đã công bố, không xóa folder review để tạo lại |
| Mốc 5: `merge` | Không đọc yêu cầu pause của runner | Giữ pending/snapshot để kiểm; snapshot đã có thì merge từ chối ghi đè |
| Mốc 5: `verify-merged-validation` | Không có pause/resume từng câu, không đọc yêu cầu pause của runner | Sau xử lý nguyên nhân và writer cũ thoát, chủ động gọi lại đúng action; report hợp lệ được kiểm/tái dùng, lượt chưa công bố có thể phải chạy lại |
| Mốc 6: `freeze` | Không dùng pause/resume train | Kiểm lỗi và artifact đã công bố; không sửa metadata để mở test |
| Mốc 6: `test` | Không có pause/resume từng câu, không đọc yêu cầu pause của runner | Sau xử lý nguyên nhân và writer cũ thoát, chủ động gọi lại test; report hợp lệ được kiểm/tái dùng, lượt chưa công bố có thể phải chạy lại |
| Mốc 7: `handoff` | Không dùng pause/resume train | Kiểm lỗi và manifest/evidence đã công bố, không ghi đè tùy ý |

Không gửi `pause` trong lúc merge/kiểm merge/test hoặc các action release khác đang chạy: lệnh này chỉ có thể ghi yêu cầu vào run train, **không dừng action release hiện tại**. Cũng không gọi `resume` của train để tiếp tục một action release bị ngắt. Việc chạy lại action inference không phải quy tắc retry chung cho mọi mốc; đặc biệt `merge` và `review-prepare` có chặn ghi đè/tạo lại riêng.

## Mốc 2 — Kiểm sẵn sàng trước train

Mục đích: xác nhận đúng pin, base local, baseline, số update và dung lượng trước khi mở train. Chạy:

```bat
scripts\phase02\run_phase2.cmd ready
```

Kết quả cần đọc:

| Trường | Kỳ vọng |
|---|---|
| `run_id` | `r4-teacher-cmd-20261204-001` |
| `baseline_outputs`, `baseline_cap_hits` | 8000 và 3 |
| `planned_updates` | 17948 |
| `minimum_free_bytes`, `retention` | 8589934592 (8 GiB), `keep_all` |
| `existing_training_run` | `false` trước lần train đầu tiên |
| `model_loaded`, `gpu_queried`, `test_opened` | Đều `false` |
| `automatic_next_action` | `false` |

`ready` chỉ kiểm trên CPU và không tự train. Nó không chứng minh GPU còn trống, không kiểm lại hiệu năng và không thay preflight khi máy/môi trường thay đổi. Nếu lỗi pin/hash/file/đĩa thì dừng; giữ log và xử lý nguyên nhân, không sửa hash hoặc repin tùy ý.

Nếu `existing_training_run=true`, không gọi `train` lại. Đọc `status.json` và mục phục hồi bên dưới; `next_action=resume` chỉ là gợi ý theo sự tồn tại của run, không tự chứng minh đủ điều kiện resume.

Được sang mốc 3 khi `ready` không lỗi, đúng run/baseline và đã xác định đây là lần train mới hay cần resume. Ngưỡng 8 GiB là mức trống tối thiểu, không phải cam kết toàn run chỉ cần 8 GiB. `keep_all` không tự xóa checkpoint; dung lượng toàn sampler/checkpoint chưa đo đủ trên full train.

## Mốc 3 — Train một epoch và validation cuối epoch

### Bắt đầu lần đầu

Chỉ dùng khi chưa có training run:

```bat
scripts\phase02\run_phase2.cmd train
```

Thông số giữ nguyên: EnViT5 pretrained, base đóng băng, một LoRA chung hai hướng q/v r4/alpha8/dropout0; LR 2e-4; một epoch; FP16, micro-batch 1, accumulation 8; gradient checkpointing bật. Một epoch gồm 143.582 mẫu có hướng và 17.948 update (17.947 update đủ 8 mẫu, update cuối 6 mẫu); không bỏ phần cuối hoặc cắt ngầm câu.

Để cửa sổ này mở. Console có trạng thái/stage, epoch, micro/update, accumulation, loss/LR, tốc độ, ETA ước tính và bộ nhớ đọc được. Loading/save/validation có thể mất thời gian; ETA đầu lượt chưa phải số đo thời gian toàn epoch.

Runner lưu full checkpoint ban đầu, mỗi 100 update thành công, cuối epoch và khi pause an toàn; kiểm mức trống trước checkpoint. Sau phần train, **cùng lệnh tiếp tục chấm validation 8.000 output**. Đạt 17.948 update chưa đủ để đóng cửa sổ hoặc chuyển sang review.

### Xem số mẫu validation của tiến trình đang chạy

Console mới hiện `validation=<completed>/<total> (<percent>%)` khi stage là validation, không dùng ETA train bằng0 làm ETA validation. Tiến trình đã nạp code cũ không tự đổi hiển thị; không cần dừng/nạp lại nó. Mở CMD thứ hai và dùng viewer chỉ đọc:

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
scripts\phase02\watch_validation.cmd
```

Viewer đọc `validation_progress` từ status atomic đã lưu, kiểm mỗi5giây và chỉ in khi giá trị đổi. Backend hiện lưu mốc mỗi10mẫu; ví dụ `validation=1250/8000 (15.6%)`. Không nạp model/GPU, không ghi vào run/checkpoint, không gửi pause/resume. Ctrl+C trong cửa sổ viewer chỉ đóng viewer; nó tự thoát khi status là paused/failed/training_completed. Trạng thái đã lưu không tự chứng minh process còn sống. `watch_validation.cmd --once` đọc một lần rồi thoát. Giá trị chưa có hiện unavailable, không giả số0.

### Pause an toàn: dùng hai cửa sổ CMD

1. Giữ cửa sổ thứ nhất đang chạy train/resume. **Đợi console có `[running/train]`, tốt nhất đã thấy micro/update thực tế, rồi mới gửi pause.**
2. Mở cửa sổ CMD thứ hai và nhập:

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
scripts\phase02\run_phase2.cmd pause
```

3. Lệnh này chỉ gửi yêu cầu. Kết quả `pause_requested=true, paused=false` có nghĩa **chưa dừng xong**.
4. Quay lại cửa sổ train. Chờ runner xử lý hết update đang tích lũy, lưu/readback/commit full checkpoint rồi báo `[paused/idle]` hoặc `status=paused` và trả về dấu nhắc CMD.
5. Chỉ đóng cửa sổ/tắt máy sau khi đã `paused` và tiến trình thoát, hoặc đã hoàn tất mốc 3 hợp lệ như tình huống ngay bên dưới. Nếu save lỗi hoặc trạng thái `failed`, không coi là pause thành công.

**Lần train đầu còn đang khởi tạo:** code nạp model trước khi runner tạo `run.json`. Nếu gửi pause quá sớm, lệnh có thể báo không tìm thấy `run.json`; khi đó yêu cầu **chưa được ghi nhận**, không có hàng đợi tự xử lý sau. Đợi console xuất hiện tiến trình `[running/train]`/micro/update rồi chủ động gửi lại lệnh pause ở cửa sổ thứ hai. Chưa thấy báo lỗi không thay điều kiện phải đợi runner xác nhận paused.

**Runner đã hoạt động:** khi `run.json` đã có và lệnh pause ghi nhận yêu cầu thành công, runner có thể đang xử lý update/save/generation và cần đợi điểm kiểm an toàn; không hứa dừng tức thì. Nếu yêu cầu đến trong validation cuối epoch của runner, lượt validation chưa công bố sẽ dừng ở ranh giới suy luận an toàn và giữ epoch đã train. Không nhấn liên tục để ép xác nhận.

**Train hoàn tất sát lúc gửi pause:** nếu cửa sổ train đã trả về CMD và trạng thái là `training_completed`, `teacher_trained=true`, đủ counters cùng report/predictions validation cuối epoch hợp lệ, thì mốc 3 đã xong. Chuyển sang review ở mốc 4; không gọi resume chỉ để đợi trạng thái paused. `pause_requested=true, paused=false` chỉ xác nhận gửi yêu cầu, không xác nhận runner còn chạy hay đã nhận xử lý. Nếu trạng thái không rõ, đọc status và kiểm tiến trình đã thoát trước khi quyết định; không tự suy ra hoàn tất từ việc cửa sổ đã trả về CMD.

Kiểm trạng thái đã lưu bằng đường dẫn đầy đủ, dùng được từ bất kỳ thư mục CMD nào:

```bat
type "C:\DoAn\Core\local_experiments\9th core\jobs\phase02\r4-teacher-cmd-20261204-001\status.json"
```

**Ctrl+C lần đầu** trong train/resume cũng yêu cầu pause khi handler runner đã được cài. Lúc wrapper hỏi `Terminate batch job (Y/N)?`, không chọn kết thúc cưỡng bức nếu đang chờ pause an toàn; ưu tiên cửa sổ thứ hai. Ctrl+C lần hai, đóng cửa sổ, kill hoặc mất điện là ngắt đột ngột, có thể rollback về checkpoint hoàn tất gần nhất. Trong giai đoạn load trước handler không được coi Ctrl+C là pause đã lưu.

### Resume sau pause

Chỉ dùng khi train còn việc phải tiếp tục: đã paused an toàn hoặc cần phục hồi sau sự cố đã được kiểm nguyên nhân. Nếu mốc 3 đã hoàn tất hợp lệ thì sang review, không resume. Đảm bảo tiến trình trước đã thoát và không còn writer chạy cho run, rồi nhập:

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
scripts\phase02\run_phase2.cmd resume
```

Resume nạp đúng checkpoint hoàn tất qua `latest.json`, kiểm binding/config/base/dataset, khôi phục adapter, optimizer, scheduler, scaler, RNG CPU/CUDA, sampler/cursor và counters rồi đi tiếp. Không gọi `train` để tiếp tục; không sửa số epoch, LR, batch, dữ liệu hoặc pin giữa chừng. Adapter đơn lẻ và teacher merged không thay full checkpoint.

Pause chủ động đã lưu thành công thì tiếp tục từ mẫu kế tiếp sau checkpoint đó. Sau crash có thể phải tính lại phần chưa lưu; sự kiện `resumed` ghi rollback. Nếu validation cuối epoch dở, resume chạy lại phần validation chưa công bố, không học lại epoch đã lưu. Không có resume từng câu inference.

### Khi lỗi hoặc mất điện

- Đọc lỗi cuối ở console; trạng thái train ở `status.json`, lịch sử trong `events/*.jsonl`. `failed` hoặc lỗi OOM/non-finite/binding/I/O không phải hoàn tất.
- Giữ nguyên log, `latest.json`, checkpoints và file pending. Không tự xóa `writer.lock`: file lock tồn tại không chứng minh có process sống; OS lock ngăn writer thứ hai và giải phóng khi process thoát.
- Xác minh nguyên nhân và tiến trình cũ đã dừng trước khi chủ động `resume`. Không tự đổi recipe hoặc lặp resume để vượt lỗi non-finite/binding.
- Với `amp-replay-v1`, console có thể báo `amp_overflow_retry`, scale giảm và counters quay về đầu nhóm để tính lại đúng nhóm mẫu. Đây không phải optimizer update thành công; không cần tự gửi resume khi process vẫn đang replay. Nếu báo `amp_overflow_exhausted`/`failed`, dừng để kiểm, không lặp resume nhằm reset budget. Budget giữ qua pause/resume.
- Resume từ checkpoint tốt gần nhất; không nạp state trong RAM sau lỗi. Nếu thiếu/hỏng checkpoint hoặc sai binding thì dừng để kiểm code/evidence, không tự tạo optimizer/RNG mới hoặc sửa pointer/hash.
- Hai process train/resume đồng thời bị từ chối. Không gửi `pause` khi run đã dừng vì đây là yêu cầu điều khiển đang chạy, không phải công cụ kiểm trạng thái.

### Nhận biết hoàn tất mốc 3

Phải có `status=training_completed`, `teacher_trained=true`, đủ counters đã chọn và report/predictions validation cuối epoch được công bố, tiến trình train đã trả về CMD. Khi đủ các điều kiện này, chuyển review kể cả vừa gửi pause; không cần resume để chờ paused. `status=running`/`stage=validation` là trạng thái đang làm việc đã ghi gần nhất, không tự chứng minh process còn sống; `paused` có thể resume khi muốn tiếp tục; `failed` cần xử lý lỗi.

Xem trạng thái đã ghi sau khi lệnh kết thúc bằng:

```bat
type "C:\DoAn\Core\local_experiments\9th core\jobs\phase02\r4-teacher-cmd-20261204-001\status.json"
```

Có thể mở notebook `02_train_va_pause_resume.ipynb` để xem dễ hơn; notebook chỉ đọc và không xác nhận process đang sống. `checkpoint-validation` là công cụ chấm checkpoint cuối epoch riêng, không thay `resume` để hoàn tất vòng train.

Được sang mốc 4 khi train và validation cuối epoch hoàn tất; không chỉ dựa vào progress 100% hoặc một file adapter.

## Mốc 4 — Review và chọn checkpoint chung

### Chuẩn bị bảng review

Khi mốc 3 đã xong, chạy:

```bat
scripts\phase02\run_phase2.cmd review-prepare
```

Thư mục run có `review/metrics.json`, `review/comparison.csv`, `review/draft.json`. Nếu đã có folder review, lệnh từ chối tạo lại để giữ nội dung; mở các file hiện có, không xóa folder để chạy lại. Nếu lần tạo trước lỗi giữa chừng, giữ evidence và kiểm phần thiếu.

### Người review phải đọc và điền

Mở ba file bằng trình soạn thảo UTF-8; ví dụ:

```bat
notepad "jobs\phase02\r4-teacher-cmd-20261204-001\review\metrics.json"
notepad "jobs\phase02\r4-teacher-cmd-20261204-001\review\comparison.csv"
notepad "jobs\phase02\r4-teacher-cmd-20261204-001\review\draft.json"
```

1. Đọc metric baseline/candidate theo **cả hai hướng và từng group**; xem chrF++, BLEU và cap-hit. Không suy ra nên chọn chỉ từ điểm tổng tăng.
2. Đọc đủ **60 mẫu đã pin** trong CSV: source, reference, baseline, candidate và cap_hit. So nghĩa, thuật ngữ IT, thêm/bỏ ý, lặp và lỗi ở General; không sửa câu hoặc thay mẫu cho đẹp kết quả.
3. Trong `draft.json`, chỉ điền các trường được phép:

| Trường | Cách điền |
|---|---|
| `reviewer` | Tên/người thực hiện review, không để trống |
| `reason` | Lý do tổng thể, nêu ô hướng/group tăng giảm, vấn đề và đánh đổi chấp nhận/từ chối |
| `decision` | Đổi `pending` thành `accept` hoặc `reject` |
| Mỗi item: `verdict` | Đổi `pending` thành `acceptable` hoặc `problem` |
| Mỗi item: `note` | Nhận xét cụ thể, bắt buộc không rỗng kể cả mẫu acceptable |

Ví dụ một item có thể đổi thành `"verdict": "problem", "note": "Bỏ mất điều kiện ở cuối câu."` khi thực sự quan sát thấy lỗi. Không tự điền đồng loạt PASS hoặc dùng nhận xét mẫu thay review.

Giữ nguyên `schema_version`, toàn bộ `evidence`, `sample_id`, số lượng/thứ tự items và các khóa khác. JSON phải dùng dấu nháy kép, không comment hoặc dấu phẩy thừa. Không ghi đè CSV/metrics/report để làm chúng khớp quyết định.

### Công bố lựa chọn

Sau khi review đủ và quyết định accept:

```bat
scripts\phase02\run_phase2.cmd select
```

Đầu ra cần có: `release/selection.json`, chứa bản review được chấp nhận và hash checkpoint/report. Code chọn checkpoint gắn đúng validation đã chấm, không tự lấy latest. Với recipe một epoch, đây là quyết định chấp nhận/từ chối candidate cuối epoch, không phải tìm kiếm nhiều epoch.

Nếu draft chưa đủ/sai hoặc decision reject, lệnh chặn trước merge. Reject thì dừng nghiên cứu kết quả, không sửa thành accept chỉ để đi tiếp. Selection đã công bố không đổi theo việc sửa draft về sau và không được ghi đè bằng nội dung mới.

Được sang mốc 5 khi selection hợp lệ và review chấp nhận.

## Mốc 5 — Merge và báo độ khác nhau trên validation

Original và A đã chạy đủ; original được chọn dùng tiếp. Các lệnh merge/verify bên dưới là mô tả action đã có, không yêu cầu chạy lại. JSON/log exact cũ giữ nguyên làm lịch sử. Code hiện trả summary chênh lệch và không ném MERGE_MISMATCH chỉ vì khác output; prepare-release tạo report mới từ evidence đã có, không chạy lại model.

### Xuất teacher đầy đủ

```bat
scripts\phase02\run_phase2.cmd merge
```

Chờ lệnh kết thúc. Cần có `release/teacher-merged/artifact.json` cùng model/tokenizer đầy đủ bên trong folder này. Merge nạp đúng base và adapter được chọn, cộng điều chỉnh LoRA vào trọng số; không train thêm hoặc thu nhỏ kiến trúc. Snapshot độc lập này dùng inference/bàn giao, không thay checkpoint resume.

Nếu lỗi hoặc chỉ có `.pending-merge-*`, giữ nguyên để kiểm; chưa coi snapshot đã công bố. Nếu snapshot hoàn tất đã tồn tại thì `merge` từ chối ghi đè; không xóa để chạy lại tùy ý.

### Nạp lại và đối chiếu

Sau merge thành công, chạy riêng:

```bat
scripts\phase02\run_phase2.cmd verify-merged-validation
```

Bước này nạp snapshot độc lập và dịch lại 8.000 output validation theo cùng điều kiện. Cần có `evaluation/validation/merged/{report.json,predictions.jsonl}` và `release/merge-verification.json`.

Đây là action độc lập, không đọc yêu cầu pause của runner train. Nếu ngắt giữa chừng, không gọi pause/resume train; sau khi xử lý nguyên nhân và writer cũ đã thoát, chủ động gọi lại `verify-merged-validation`. Report hoàn tất đúng identity/hash được kiểm/tái dùng; lượt chưa công bố có thể phải chạy lại từ đầu, không resume từng câu.

Theo [MERGE_COMPARISON](MERGE_COMPARISON.md), báo số/tỷ lệ output khác, IDs, metric sau−trước và cờ sinh theo hướng/group, không gán đạt/trượt do exact. Report/log accepted=false/MERGE_MISMATCH cũ giữ nguyên. Code mới không dùng accepted như gate chất lượng; prepare-release kiểm lại legacy proof rồi tạo báo chênh lệch có pin quyết định original. Sai integrity/binding/coverage vẫn phải dừng.

Trước freeze, người dùng gọi riêng `scripts\phase02\run_phase2.cmd prepare-release` và kiểm exit0/report release/merge-comparison.json. Bước này chỉ CPU, không nạp model/GPU hoặc mở test; không tự chuyển bước. Code/schema mới đã chuẩn bị nhưng chưa chạy các action này trên run thật.

## Mốc 6 — Freeze rồi mới test cuối

**Các lệnh dưới đây là SOP phiên legacy; run hiện tại đã hoàn tất bằng source-v2. Không chạy lại hoặc dùng test/handoff legacy thay phiên đã bàn giao.** Theo [sổ thao tác hiện hành](AFTER_STAGE5.md), cần prepare-release CPU trước freeze schema2, từng action riêng; test chỉ khi người dùng chủ động gọi sau freeze hợp lệ.

### Khóa artifact

```bat
scripts\phase02\run_phase2.cmd freeze
```

Cần có `release/freeze.json` schema_version=2, release_variant=original, validation_verification.status=compared và pin release_decision/merge_comparison. Lệnh xác minh file/hash và chuỗi selection/checkpoint/validation/decision/comparison thật; không yêu cầu legacy accepted=true. Metadata tự điền không mở test; lỗi binding/hash/evidence vẫn dừng.

### Chạy test cuối

Chỉ sau freeze hợp lệ:

```bat
scripts\phase02\run_phase2.cmd test
```

Đây là lệnh **mở tập test thật**. Nó chạy baseline rồi teacher merged, mỗi model cùng 4.000 cặp/8.000 output, tổng 16.000 output. Cần có:

- `evaluation/test/baseline/{report.json,predictions.jsonl}`.
- `evaluation/test/merged/{report.json,predictions.jsonl}`.
- `release/test-summary.json`, đủ hai report và 8.000 output/model.

Dùng test cho báo cáo cuối, không chọn lại adapter, sửa cấu hình hay teacher dựa vào test. Không nhầm baseline test với baseline validation đã làm xong.

Action test độc lập không đọc yêu cầu pause của runner train. Nếu inference bị ngắt trước công bố thì không có resume từng câu; không gọi pause/resume train để tiếp tục test. Sau khi xác định lỗi đã được xử lý, đúng config/artifact và writer cũ đã thoát, chủ động gọi lại `test`; report hoàn tất hợp lệ được kiểm/tái sử dụng, phần dở chưa công bố có thể phải chạy lại từ đầu. Không xóa output/pending hoặc tự đổi run để bỏ qua lỗi. Quy tắc gọi lại này không áp tùy tiện cho merge hoặc các bước tạo review/selection.

Được sang mốc 7 khi freeze còn hợp lệ và test-summary đủ hai model; exit 0/một report riêng không thay điều kiện này.

## Mốc 7 — Bàn giao teacher cho Phase 3

```bat
scripts\phase02\run_phase2.cmd handoff
```

Cần có `release/phase03-handoff.json`. Manifest kiểm freeze/test và dẫn tới teacher merged, tokenizer, config, selection, merge verification, metric/evidence cùng hash. Không chỉ chép mỗi file manifest: giữ nguyên các artifact được nó tham chiếu và checkpoint/evidence của run.

Lệnh không chạy Phase 3. Phase 3 nghiên cứu giảm cấu trúc cùng họ T5 và chép trọng số tương thích từ teacher merged; không dùng bản dịch teacher làm nhãn học lại. Chưa cam kết chất lượng sau thu nhỏ. Glossary vẫn package tra thuật ngữ trên B sau dịch, không đưa vào train hoặc quá trình sinh B.

## Đường dẫn cần giữ

Mọi đường dẫn dưới đây ở trong thư mục run đã nêu:

| Đường dẫn | Ý nghĩa |
|---|---|
| `run.json`, `status.json`, `events/*.jsonl` | Binding/recipe, tiến trình và lỗi; không tự chứng minh process đang sống |
| `latest.json`, `checkpoints/*/manifest.json` và các file state | Full-state resume; giữ cả pointer và thư mục đích |
| `evaluation/validation/baseline/` | Mốc trước train đã hoàn tất |
| `evaluation/validation/epoch-*/` | Chấm candidate cuối epoch |
| `review/`, `release/selection.json` | Review và lựa chọn có binding |
| `release/teacher-merged/` | Model/tokenizer đầy đủ và manifest hash |
| `evaluation/validation/merged/`, `release/merge-verification.json` | Kiểm chính xác sau merge |
| `release/freeze.json` | Khóa trước test |
| `evaluation/test/`, `release/test-summary.json` | Kết quả test cuối hai model |
| `release/phase03-handoff.json` | Manifest bàn giao Phase 3 |

[Trạng thái hiện hành](STATUS.md) · [Các mốc](REMAINING_STAGES.md) · [Notebook chỉ đọc](../../../notebooks/phase02/README.md) · [Bằng chứng chuẩn bị CPU](../../../artifacts/phase02/remaining-preparation-20261204-001/README.md) · [Bằng chứng baseline](../../../artifacts/phase02/baseline-cmd-review-20261204-001/README.md).

Các lượt baseline v1 lỗi cap và v2 bị dừng trước CMD vẫn giữ làm lịch sử; không resume chúng hoặc thay baseline CMD đã hoàn tất. Bản ghi kiểm chuẩn bị cũ giữ nguyên hash theo thời điểm kiểm, không cập nhật fingerprint cũ vì hướng dẫn này được bổ sung sau đó. Lượt viết hướng dẫn không chạy lại tests, CMD ready hoặc bất kỳ action model nào.
