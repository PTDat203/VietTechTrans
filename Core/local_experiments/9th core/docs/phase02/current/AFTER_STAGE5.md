# SOP mốc6B–7 bằng CMD — source-v2 đã hoàn tất

Hiện trạng ngày08/12/2026: Phase2 đã hoàn tất thực thi và bàn giao teacher merged ORIGINAL; Phase3 cũng đã hoàn tất tạo/kiểm/đánh giá, freeze/test và bàn giao local A10/10 (`portable=false`). [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi trạng thái hiện hành sau mốc bàn giao nguồn07/12 bên dưới. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Các lệnh trong trang giữ làm SOP đã dùng, không yêu cầu chạy lại.

**Mốc lịch sử ngày07/12/2026, tại lúc bàn giao nguồn Phase2 và trước thực thi Phase3:**

Xác nhận07/12/2026: người dùng đã chạy prepare-test-v2, test-v2 và handoff-v2; test đủ8.000output mỗi model/tổng16.000, handoff schema3 exit0 đã được kiểm file/hash. [Tổng kết/manifest](COMPLETION.md), [STATUS](STATUS.md). Các lệnh dưới đây là SOP đã dùng, **không cần chạy lại** hoặc tạo lại manifest. Chưa thực nghiệm Phase3. Lỗi legacy ở đoạn tiếp là lịch sử trước lượt source-v2 hoàn tất.

Cập nhật07/12/2026. Prepare-release và freeze teacher original schema2 **đã xong**. Test-baseline cũ dừng ở mẫu388token vì dùng nhầm trần nguồn327; chưa có report hoàn chỉnh, chưa đến teacher test/handoff. Giữ freeze2/teacher/config/evidence cũ, không train/merge/baseline validation lại. [Nguyên nhân, policy và số đo CPU](TEST_SOURCE_POLICY.md).

Mốc chuẩn bị CPU trước khi người dùng chạy: code/config đã kiểm, lúc đó chưa có action-v2 thật. Hiện cả ba action đã hoàn tất; giữ các điều kiện và lệnh dưới đây để tra quy trình, không dán thành chuỗi chạy lại.

## Điều kiện vào

- Teacher original ở run r4-teacher-cmd-20261204-001, freeze2 hợp lệ tại release/freeze.json (SHA2560554e5213c20b02e6faa8f61ff5a1bf53110754b3857e6d05ef27794a584c7d4).
- Config test riêng configs/phase02/test-source-v2.json có sẵn, SHA2560e33358f803d4a1e9bb8e8b6d393ef90a4d6fb5083767c98d71dd48bf284b1f4; source605, no truncation/skip, cùng policy cho hai model. Không sửa train source327/target55 hoặc decoding391.
- Writer cũ đã thoát; không có action khác ghi cùng run. Giữ pending/log/failure cũ; không xóa writer.lock. Keep_all/mức đĩa trống tối thiểu8GiB giữ nguyên, không là cam kết tổng dung lượng hoặc VRAM đủ605.
- CMD thường được; wrapper gọi đúng Python Anaconda/offline local, không cần activate/download/install.

```bat
cd /d "C:\DoAn\Core\local_experiments\9th core"
```

Sau **mỗi action**: đợi về dấu nhắc rồi nhập ngay `echo %ERRORLEVEL%`. Khác0hoặc thiếu artifact thì dừng để kiểm; không đổi hash/config, skip mẫu hoặc fallback A. Exit0chỉ xác nhận action hoàn tất, không chấm chất lượng dịch đạt.

## 1. Chuẩn bị phiên test mới — chỉ CPU/tokenizer

```bat
scripts\phase02\run_phase2.cmd prepare-test-v2
```

Lệnh xác minh parent freeze2/policy/audit, nạp tokenizer trên CPU, kiểm lại đủ8.000input không cắt rồi lưu **test freeze3 riêng**, không sửa teacher freeze2. Không model/GPU/generation. Có thể cần chờ lúc đọc hash/tính lại metric validation và audit tokenizer.

Cần exit0; console: protocol=source-v2, directed_examples=8000, source_max_tokens=605, model_loaded=false, gpu_queried=false, inference_run=false, automatic_next_action=false. File cần có:

```text
jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/freeze.json
```

Record schema_version=3/kind=teacher_test_freeze, source_policy/audit và teacher_freeze pins đúng, giữ source_max_tokens605. Lệnh không tự chạy bước2. Không chạy lại prepare-release hoặc freeze để sửa bytes parent cũ.

## 2. Chạy lại test — GPU do người dùng gọi

**Chỉ khi bước1thành công và người dùng muốn bắt đầu GPU:**

```bat
scripts\phase02\run_phase2.cmd test-v2
```

Baseline phải chạy lại **từ1/8000**, không resume từ5850; lượt cũ chỉ giữ predictions trong RAM và pending rỗng. Sau baseline mới đến teacher original. Console `[test-baseline] .../8000`, rồi `[test-merged] .../8000`, tổng16.000output. Source605giữ nguyên mọi câu; cap sinh391không đổi, cap-hit vẫn ghi cờ/tính metric theo record_and_score.

Chờ về CMD, kiểm exit0và đủ:

```text
jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/baseline/report.json
jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/baseline/predictions.jsonl
jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/merged/report.json
jobs/phase02/r4-teacher-cmd-20261204-001/evaluation/test/source-v2/merged/predictions.jsonl
jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/test-summary.json
```

Summary schema2, test_protocol=source-v2, count_per_model=8000, có baseline/merged và freeze trỏ test freeze3. Không nhận log8000/8000hoặc một report riêng là test đã hoàn tất. Report đúng phiên gắn test_input_policy; report cũ sai identity không được tái sử dụng/ghi đè.

Nếu OOM hoặc lỗi khác, dừng và giữ evidence. Chưa có kiểm GPU605ở lượt sửa này, không tự giảm cap, chia/cắt câu, bỏ mẫu hoặc đổi model. Không dùng metric/nội dung test để chọn lại teacher hoặc train/tune model.

## 3. Handoff Phase3 — CPU/file sau test đầy đủ

```bat
scripts\phase02\run_phase2.cmd handoff-v2
```

Chỉ sau test-v2đủ hai model và cả freeze2/freeze3còn hợp lệ. Lệnh đọc lại report/membership đã chấm để kiểm, không nạp model/GPU và không tự chạy Phase3. Cần exit0và:

```text
jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json
```

Handoff schema3: model_ref=release/teacher-merged, freeze vẫn teacher freeze2, có thêm test_freeze/schema3, test_input_policy/audit, test_protocol=source-v2 và test_summary mới. Giữ toàn bộ file được tham chiếu. Refs configs/artifacts tính từ project root; refs release/evaluation/model tính từ run root. Không lấy release/phase03-handoff.json hoặc nhánh A thay phiên này.

## Dừng và gọi lại

Không action nào trên đọc pause/resume train, không có resume inference từng câu. Ctrl+Cngắt action; chờ process thoát, giữ log/pending và xử lý nguyên nhân trước khi gọi lại **đúng action-v2**. Prepare/handoff cùng bytes có thể replay; khác evidence thì từ chối ghi đè. Test tái dùng report model đã công bố đúng identity; model dở có thể phải chạy lại từ đầu. Không tự xóa evidence hoặc đổi run/config.

Lệnh `test`/`handoff` cũ bị chặn khi policy source-v2 đã được khai báo, để tránh vô tình dùng lại327; không tự chuyển phiên/fallback. Không dùng các action-a. [STATUS](STATUS.md) · [Contract và giới hạn](TEST_SOURCE_POLICY.md).
