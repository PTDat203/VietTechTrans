# Chạy từng mốc Phase 3 bằng CMD

Trạng thái run `a10-10-20261207-001` ngày08/12/2026: tạo/kiểm A, validation, hai benchmark, lookup/review, freeze và test đã hoàn tất. Artifact test đã kiểm khớp hash/membership/metric;13cap-hit/thiếuEOS vẫn được báo. **Handoff-prepare và handoff đã exit0; manifest Phase4 đã xác minh, bàn giao local hoàn tất.** [COMPLETION](COMPLETION.md) là trạng thái hiện hành; các lệnh dưới đây giữ làm SOP đã dùng, không phải yêu cầu chạy lại hoặc ghi đè output. Không chạy lại các stage đã có output hoặc sao chép draft đè hồ sơ đã hoàn thiện. Mỗi lần chỉ gọi một mốc rồi kiểm kết quả, không nối toàn pipeline. Model/GPU vẫn do chủ dự án tự CMD; [STATUS](STATUS.md) và [quyết định](../../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md).


Các lệnh model thật do **chủ dự án tự chạy bằng CMD**; kiểm CPU/fixture được ghi riêng tại [STAGES](STAGES.md). Không chạy các lệnh thành một chuỗi tự động.

## Thư mục, môi trường và exit code

Mở Windows CMD, không dán cú pháp PowerShell. Vào đúng workspace:

```cmd
cd /d "C:\DoAn\Core\local_experiments\9th core"
```

Wrapper dùng trực tiếp `C:\Users\ADMIN\anaconda3\envs\envi-it-mt-phase6-gpu\python.exe`, không cần activate Conda. Nó đặt PYTHONPATH, UTF8, Python unbuffered, offline Hugging Face và tắt TF/Flax. Không cài/tải thư viện/model. Nếu đường môi trường không tồn tại, exit2; không tự đổi Python hoặc fallback.

Config là [candidate-a.json](../../../configs/phase03/candidate-a.json), run `a10-10-20261207-001`; output chỉ dưới `jobs/phase03/a10-10-20261207-001/`. Không dùng execution flag của teacher như quyền Phase3. Mỗi thao tác ghi hoặc nạp model cần `--execute` rõ ràng.

Sau **mỗi** lệnh stage, chạy riêng:

```cmd
echo %ERRORLEVEL%
```

Exit0 của stage/resume là hoàn tất; exit0 của command pause chỉ là pause_requested. Exit3 là paused đã lưu và kiểm receipt, chưa chuyển mốc. Exit2 là lỗi/gate/I/O/writer/binding; không sang bước tiếp. Exit130 là Ctrl+C chưa có receipt pause hợp lệ; Windows kill có thể trả mã khác. Exit0 của inference không tự chấp nhận chất lượng. Chi tiết [PAUSE_RESUME](PAUSE_RESUME.md).

## 1. Ready — CPU/file, không nạp model

```cmd
set "CUDA_VISIBLE_DEVICES="
```

```cmd
scripts\phase03\run_phase3.cmd ready
```

Đối chiếu external byte pin của handoff schema3 cùng chuỗi original/selection/adapter hash/freeze2/test source-v2/freeze3/report/predictions hash và toàn snapshot. Predictions/weights chỉ đọc bytes để hash, không giải mã tensor/câu; metadata dataset không mở split. Không tạo run/artifact. Chuyển bước khi exit0 và `teacher_handoff_verified=true`, `model_loaded=false`, `corpus_opened=false`.

## 2. Tạo A — CPU, có nạp teacher thật

```cmd
scripts\phase03\run_phase3.cmd create-a --execute
```

Nạp safetensors ORIGINAL trên CPU, giữ dtype từng tensor, dựng A theo mapping, chép/kiểm, lưu snapshot pending rồi nạp lại/kiểm với nguồn trước công bố. Giữ nguyên tokenizer/generation config bằng bytes và kiểm tokenizer load offline. Không generate. Đầu ra `candidate/manifest.json`, config, model.safetensors, tokenizer/generation files. Số đếm/dung lượng thật chỉ có sau bước này; chưa có chất lượng hoặc peak VRAM.

## 3. Kiểm độc lập — CPU, nạp lại hai model thật

```cmd
scripts\phase03\run_phase3.cmd verify-a --execute
```

Đầu ra `verification/report.json`: handoff đã kiểm và báo cáo mapping/key/shape/dtype/bytes/alias/runtime. Chỉ exit0 mới sang validation. `technical_verified` không thay kết luận chất lượng. Cả hai bước2/3 có thể dùng nhiều RAM; không tự ép F16 để vượt lỗi.

## 4. Validation — GPU

Run này đã sửa loader/resume có audit và hoàn tất validation8.000output. [GENERATION_CONFIG_FIX](GENERATION_CONFIG_FIX.md) giữ hướng dẫn lịch sử và bằng chứng; không chạy lại validation hoặc áp audit lần nữa. Lệnh dưới là SOP khởi chạy lần đầu khi chưa có session ở run phù hợp.

Mở lại GPU số0 cho các process tiếp theo:

```cmd
set "CUDA_VISIBLE_DEVICES=0"
```

```cmd
scripts\phase03\run_phase3.cmd validation --execute
```

Giữ source327, greedy1, do_sample=false, use_cache=false, max_new_tokens391, batch1; không truncate/skip. Dùng đủ8.000mẫu có hướng từ4.000cặp validation, chấm chrF++/BLEU theo hướng/group với reference thật. Cap-hit/thiếu EOS giữ nguyên, record_and_score. `validation/{predictions.jsonl,report.json,comparison.json}` ghi metric, chênh lệch student−teacher và flags. Không yêu cầu output giống hệt teacher.

Console và `progress.json` cập nhật sau mỗi mẫu. Nếu OOM/lỗi source/tokenizer thì dừng; không tự đổi precision/cache/cap hoặc bỏ câu để chạy hết. Kiểm CPU không chứng minh VRAM; run thật đã hoàn tất validation/benchmark trên GPU4GiB, không suy mọi chiều dài/batch đều vừa.

## 5. Đo tài nguyên — GPU, hai lệnh riêng

```cmd
scripts\phase03\run_phase3.cmd benchmark-teacher --execute
```

Chờ kết thúc, kiểm exit0 trước lệnh sau:

```cmd
scripts\phase03\run_phase3.cmd benchmark-a --execute
```

Đây là đo mới trong Phase3, không chạy lại action Phase2 và không sửa artifact teacher. Mỗi lệnh là process riêng, chỉ một model resident; cùng60ID validation đã pin, một warmup mẫu đầu và ba lượt đo, cùng protocol validation. Không chạy đồng thời với GPU job khác. Output `benchmark-teacher/report.json` và `benchmark-a/report.json`.

Báo unique parameters, bytes file weights, thời gian load riêng, median/p95/token/s và từng mẫu với input/output length/cap/EOS. Độ trễ gồm tokenize/H2D/generate/decode, CUDA synchronize; không gồm load/glossary. RSS lấy mẫu10ms cả load và dịch, có thể bỏ lỡ peak; CUDA peak allocated/reserved không phải tổng VRAM toàn máy/driver. Chưa đo đường dịch CPU; GPU train không tự chứng minh CPU/GPU nào phù hợp hơn làm sản phẩm. Không đặt ngưỡng dùng để tự duyệt.

## 6. Lookup và review — CPU

```cmd
set "CUDA_VISIBLE_DEVICES="
```

```cmd
scripts\phase03\run_phase3.cmd lookup --execute
```

Đọc package qua active binding đã pin; lưu bundle vào `lookup/package.json`. Chỉ tra trên B của60mẫu validation, trả span/entry/translation/hai định nghĩa, không sửa B hoặc input. `lookup/report.json` và `matches.jsonl` tách khỏi metric dịch. Glossary v50/r02 hiện còn tạm/chưa duyệt nghĩa đầy đủ; matcher không làm nó hoàn chỉnh.

```cmd
scripts\phase03\run_phase3.cmd review-prepare --execute
```

Đầu ra `review/samples.json` có A/reference/teacher/student cho60ID cũ; `review/decision-template.json` vẫn có decision/rating rỗng vì là draft bất biến. Run hiện tại đã có `review-decision.json` hoàn thiện theo ủy quyền; không sửa draft hoặc copy đè quyết định đó. Đọc metric từng hướng/group, lỗi mẫu, cap/EOS, tài nguyên và matches trước quyết định. Không chỉ đọc điểm tổng.

SOP cho trường hợp chưa có hồ sơ: sao chép draft sang file riêng **nếu chưa có đích**. Run hiện tại đã có đích và đã freeze, nên bỏ qua các lệnh copy/notepad dưới đây; không sửa hồ sơ đã khóa:

```cmd
copy /-Y "jobs\phase03\a10-10-20261207-001\review\decision-template.json" "jobs\phase03\a10-10-20261207-001\review-decision.json"
```

```cmd
notepad "jobs\phase03\a10-10-20261207-001\review-decision.json"
```

Nếu đồng ý khóa A để test, điền `decision="use-A-10-10"`, `reason` có nội dung; từng item có rating `acceptable` hoặc `problem`, problem cần note. Giữ pin samples và hai cờ history đúng thực tế. `accept_partial_unreviewed_glossary=true` chỉ khi chủ dự án đồng ý ghi nhận hạn chế package tạm/chưa duyệt nghĩa; không tự đặt true để vượt gate. Nếu chưa đồng ý thì dừng tại đây, báo vấn đề để quyết định; không có runner tự đổi cấu trúc/train.

## 7. Freeze — CPU/file, đã hoàn tất ở run hiện tại

```cmd
scripts\phase03\run_phase3.cmd freeze --review-ref review-decision.json --execute
```

Run hiện tại đã có freeze exit0; lệnh trên chỉ giữ làm SOP, không chạy lại. Khóa `release/freeze.json` và bản review đã chọn; pin snapshot, verification, validation/comparison, hai resource report, glossary/matches, samples, config và source code. Thiếu ngưỡng số không chặn; thiếu bằng chứng/binding hoặc quyết định người dùng thì dừng. Không sửa config/code/evidence giữa freeze và test; không repin để che thay đổi.

## 8. Test A đã khóa — GPU

```cmd
set "CUDA_VISIBLE_DEVICES=0"
```

```cmd
scripts\phase03\run_phase3.cmd test --execute
```

Gate freeze được kiểm trước đọc split test và nạp model. Source605, cap391/record_and_score, không truncate/skip, cùng membership/reference/protocol teacher source-v2; đủ8.000output. Đầu ra `test/{predictions.jsonl,report.json,comparison.json}`. Test đã mở ở Phase2; lần này là đánh giá A cố định, không dùng kết quả chọn lại/tune. Chỉ đọc lỗi test sau khi khóa; không đổi model/glossary rồi gọi đánh giá lại là test độc lập.

## 9. Quyết định và bàn giao — CPU

```cmd
set "CUDA_VISIBLE_DEVICES="
```

```cmd
scripts\phase03\run_phase3.cmd handoff-prepare --execute
```

```cmd
copy /-Y "jobs\phase03\a10-10-20261207-001\handoff-review\decision-template.json" "jobs\phase03\a10-10-20261207-001\handoff-decision.json"
```

```cmd
notepad "jobs\phase03\a10-10-20261207-001\handoff-decision.json"
```

Run hiện tại đã có handoff-decision.json hoàn thiện, nên bỏ qua copy/notepad và không sửa draft. SOP chung: sau khi test đủ output và kiểm binding/integrity, hoàn thiện hồ sơ sau test theo chỉ định bàn giao và ghi các kết quả/lỗi thật. Không điền trước khi có test hoặc suy chấp nhận từ exit0. Khi có đủ bằng chứng thật: `decision="handoff-A-10-10"`, giữ test_report pin, điền `reason` và `limitations` (kể cả glossary tạm/test tái dùng nếu còn). Không tự suy từ exit0.

```cmd
scripts\phase03\run_phase3.cmd handoff --decision-ref handoff-decision.json --execute
```

Đầu ra `handoff/phase04-handoff.json` và bản quyết định bất biến. Đây là bàn giao local qua refs/hash vào snapshot đầy đủ ở candidate cùng các báo cáo/bundle, `portable=false`; cần giữ cây project và môi trường. Chưa là gói app/phân phối độc lập; không xuất bản model hoặc Git.

## Dừng, kiểm trạng thái và tiếp tục

Sáu stage dài hỗ trợ checkpoint: create-a/verify-a theo24nhóm block/tensor ngoài block; validation/test theo từng câu; hai benchmark theo từng phép đo. [PAUSE_RESUME](PAUSE_RESUME.md) giải thích head/receipt, crash, giới hạn và hai cửa sổ CMD. Chưa có tính năng này ở bản40tests cũ; không tự nhận pending cũ là checkpoint mới.

Ví dụ khi cửa sổ1 đang chạy validation, cửa sổ2 cùng root gửi riêng:

```cmd
scripts\phase03\run_phase3.cmd pause --stage validation --execute
```

Command này exit0 chỉ xác nhận yêu cầu. Chờ cửa sổ1 exit3/status=paused, sau đó mới đọc:

```cmd
scripts\phase03\run_phase3.cmd status
```

Đặt đúng GPU visibility như lúc bắt đầu trong cửa sổ dùng resume:

```cmd
set "CUDA_VISIBLE_DEVICES=0"
```

```cmd
scripts\phase03\run_phase3.cmd resume --stage validation --execute
```

Thay stage tương ứng; create-a/verify-a CPU phải giữ CUDA_VISIBLE_DEVICES rỗng như ban đầu. Resume kiểm binding/config/code/model/tokenizer/protocol/membership/cursor và output đã lưu, không bỏ/tính trùng. Lỗi sau khi có session dùng resume sau khi xác định nguyên nhân; không gọi stage thường để ghi đè hoặc chạy lại từ đầu.

Ctrl+C trong stage đã có session dùng cơ chế lưu/kiểm rồi paused nếu thành công. Crash/kill chỉ giữ prefix head hoàn tất gần nhất; tính toán chưa commit có thể lặp. Không tự gỡ stale writer; xác minh process đã chết và rà trạng thái trước xử lý thủ công. Đang chạy xem console/progress, không mở notebook/status/report khi writer sống. Output đã hoàn tất chỉ được resume dùng lại khi khớp publication; không ghi đè bằng chứng cũ.

Benchmark resume warmup lại và chia phiên; không cộng thời gian pause/load/checkpoint vào latency. Nếu report segmented=true, chỉ diễn giải là số đo mô tả nhiều phiên, không nhận như một lượt liên tục. [Ước lượng có điều kiện](TIME_ESTIMATES.md) dùng timing Phase2 đã có, không dùng suite CPU giả làm số đo model thật.

[Notebook01–06](../../../notebooks/phase03/README.md) chỉ đọc metadata/report đã công bố; NOT_RUN là chưa có kết quả. Không tự chạy stage sau, train hoặc Phase2.
