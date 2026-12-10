# Triển khai Phase3 — đường chính thức và giới hạn bàn giao

Trạng thái08/12/2026: Phase3 đã hoàn tất test/handoff local; [COMPLETION](COMPLETION.md) và [tiếp nhận App Product](../TIEP_NHAN_APP_PRODUCT.md) là điểm vào hiện hành. Matcher Python đã có, UI/API/Phase4 chưa triển khai, chưa xác nhận bên app nhận đủ bộ file.

Mốc vận hành07/12 trước test: tạo/kiểm A, validation8.000output, benchmark teacher/A, lookup/review đã hoàn tất; chủ dự án chọn A và glossary tạm có giới hạn; freeze CPU/file exit0, chưa test/handoff. Lỗi GenerationConfig/cursor0 đã được xử lý và giữ làm lịch sử. [GENERATION_CONFIG_FIX](GENERATION_CONFIG_FIX.md) bổ sung loader chuẩn và audit chuyển source hash có giới hạn, không sửa snapshot/report/session cũ. Các mô tả phạm vi chuẩn bị dưới đây nói về việc Codex đã kiểm, không phủ nhận các lệnh thật do chủ dự án tự chạy.

Mốc chuẩn bị07/12/2026 trước các lệnh CMD thật. Đã chuẩn bị code/config/CLI/runner/notebook cho teacher schema3 hợp lệ; chỉ kiểm model/dữ liệu giả trên CPU và kiểm nguồn thật bằng metadata/hash. Chưa nạp/chuyển teacher thật, tạo A thật, GPU, inference, benchmark, train hoặc mở nội dung test corpus. Bằng chứng19/21/22tests cũ giữ nguyên tại [STATUS](STATUS.md).

[STAGES](STAGES.md) ghi đầu vào/đầu ra/trách nhiệm. [RUN_FROM_CMD](RUN_FROM_CMD.md) hướng dẫn từng lệnh CMD, không có chuỗi chạy toàn bộ.

## Module và điểm tích hợp

| Module | Trách nhiệm |
|---|---|
| [transfer.py](../../../src/core9/phase03/transfer.py) | Giữ kernel đã rà: mapping A, key/shape/dtype/bytes/finite, shared embedding/lm_head riêng và runtime T5 |
| [synthetic_snapshot.py](../../../src/core9/phase03/synthetic_snapshot.py) | I/O fixture cũ chỉ nhận SyntheticWorkspace; không đổi thành loader thật |
| [handoff.py](../../../src/core9/phase03/handoff.py) | Consumer schema3 có external byte pin; ORIGINAL/selection/adapter/freeze2/test source-v2/freeze3/report/snapshot; không giải mã tensor/corpus |
| [model_io.py](../../../src/core9/phase03/model_io.py) | Nạp safetensors CPU giữ dtype; tạo/lưu/nạp A đầy đủ, tokenizer/generation files giữ bytes; kiểm lại so nguồn |
| [workspace.py](../../../src/core9/phase03/workspace.py) | Scope jobs/phase03/run, chống traversal/reparse, một writer, pending và công bố không overwrite |
| [evaluation.py](../../../src/core9/phase03/evaluation.py) | Tái dùng reader dataset/view/collator/generate_details/metric Phase2; report kind Phase3, reference thật |
| [resources.py](../../../src/core9/phase03/resources.py) | CUDA sync timing, median/p95/token/s, RSS lấy mẫu; không suy từ số lớp |
| [lookup.py](../../../src/core9/phase03/lookup.py) | Cụm dài/NFC/casefold/whitespace/ranh giới với span trên B gốc; không sửa B/phân nghĩa |
| [runner.py](../../../src/core9/phase03/runner.py) | Một stage/lệnh, gate model/test, review/freeze/handoff; không train/KD/chọn cấu trúc khác |
| [cli.py](../../../src/core9/phase03/cli.py) | Command tường minh, --execute cho write/model, exit0/2/130 |
| [notebook_views.py](../../../src/core9/phase03/notebook_views.py) | Chỉ đọc metadata/report; không nạp model/corpus/predictions, từ chối khi writer sống |

Config [candidate-a.json](../../../configs/phase03/candidate-a.json), wrapper [run_phase3.cmd](../../../scripts/phase03/run_phase3.cmd), sáu [notebook chỉ đọc](../../../notebooks/phase03/README.md). Không sửa module/config/artifact Phase2; chỉ tái dùng API reader/metric, không gọi writer/action Phase2.

## Đúng nguồn trước khi nạp

Ready kiểm external byte pin → JSON content binding → refs đúng hai root → selection/checkpoint adapter hash → manifest ORIGINAL → release decision/comparison → freeze2 → policy/audit/freeze3 → test summary/report/predictions hash. Dataset manifest và báo cáo integrity đã pin được đọc dạng metadata, không mở split. Không đọc optimizer/RNG hoặc tensor checkpoint; chỉ hash component adapter để đối chiếu provenance. Snapshot được hash streaming, không decode safetensors ở ready.

Consumer nhận policy report-differences-no-exact-gate-v1; không yêu cầu legacy accepted=true hoặc sửa false thành true. Merge comparison schema1 thực tế không có policy top-level: policy lấy từ handoff/quyết định/freeze. Consumer đã sửa theo producer, không sửa/repin producer.

Không nhận base pretrained, adapter chưa merge, checkpoint probe, merge-a hoặc một folder weights đơn lẻ thay handoff. Hash/inventory tự chứa chỉ kiểm nhất quán; nếu cả snapshot và binding được tạo lại thì không tự xác thực nguồn. External handoff pin và chuỗi provenance là phần riêng; đây không phải chữ ký xác thực độc lập.

## Kế thừa và snapshot

Kernel chỉ nhận T5 thuần CPU12/12, không LoRA/subclass; config đích chỉ khác hai độ sâu10. Chép mapping đã chốt, không broadcast/cast nguồn. Embedding cùng Parameter/storage dưới ba tên; lm_head riêng, nguồn/đích độc lập. Giữ block0 cho relative bias, runtime index đích0–9; kiểm role/head/d_kv/bucket/distance/dropout/norm epsilon ngoài state dict. Căn cứ T5 local tại [PREPARATION](PREPARATION.md#quy-tắc-chép-trọng-số).

Loader không dùng from_pretrained(dtype=...) cho model. Nạp safetensors CPU trực tiếp, dựng T5 rồi gán dtype từng Parameter và phục hồi aliases. Lưu shared tensor một lần; inventory unique tensor ghi shape/dtype/hash. Reader kiểm scope trong run và reparse của manifest trước khi đọc JSON, rồi kiểm từng file/inventory trước load weights. Snapshot gồm mọi file teacher trừ artifact.json, thay config/weights và thêm manifest Phase3. Tokenizer/generation config giữ bytes, nạp offline và kiểm pad/EOS/vocab. GPU chỉ .to(device=...), không đổi dtype hoặc bật autocast mới. T5 local giữ wo FP32 theo nguồn, không ép toàn model F16.

Create-a kiểm trước lưu và sau đọc lại so nguồn; verify-a nạp độc lập hai snapshot để kiểm lại. Báo kernel giữ teacher_handoff_verified=false vì không có reader provenance; envelope chính thức ghi true sau consumer. Hai phạm vi riêng, không đổi cờ kernel để giả xác thực nguồn. Chưa chạy hai command này trên teacher thật.

## Đánh giá, tài nguyên và glossary

Validation source327, test605/no truncate-skip; greedy1/cap391/use_cache=false/record_and_score và metric/reference đã pin. Runner gọi verifier freeze trước reader test; không mở train. Report lưu raw output/cap/EOS, coverage/examples hash và metric từng hướng/group; comparison báo student−teacher, không exact output gate. Test đã mở Phase2 và validation đã dùng chọn teacher; ghi lịch sử tại [STAGES](STAGES.md#lịch-sử-dữ-liệu-đánh-giá), không gọi là holdout mới.

Resource runner hiện hỗ trợ cuda:0, không fallback CPU. Hai command đo process riêng trên cùng60ID validation và cùng phương pháp. RSS10ms có thể bỏ lỡ peak; CUDA allocated/reserved không phải tổng VRAM card. Load time gồm kiểm/nạp CPU/move GPU/tokenizer; A thêm kiểm inventory nên là thời gian vận hành có validation, không disk latency thuần hoặc chỉ tác động kiến trúc. Chưa đo CPU inference/UI đầu cuối. Benchmark tiếp tục phải warmup lại, cùng hardware/protocol và tách phiên; aggregate nhiều phiên chỉ mô tả, freeze ghi segmented-descriptive-only khi thích hợp. Không tính pause/load/warmup/checkpoint vào latency hoặc gọi kết quả nhiều phiên là lượt liên tục. Không tự đặt ngưỡng.

Glossary đọc qua active binding đã pin; lưu bundle/matches riêng. Tra trên B của60mẫu validation, theo ngôn ngữ đích, ưu tiên cụm dài; trả entry/translation/hai định nghĩa và span. Không sửa B/input/weights/metric. v50/r02 còn tạm/chưa duyệt nghĩa; freeze cần chủ dự án ghi nhận hạn chế, không tự coi hoàn chỉnh. Matcher không fuzzy/stemming/phân nghĩa hoặc bỏ dấu; casefold có ánh xạ offsets, C++/C# có ranh giới. Chưa UI.

## Khóa và vận hành

Báo cáo bind run/config/handoff/candidate/hash code và synthetic đúng scope. Freeze pin verification/validation/resources/lookup/package/matches/review và hai protocol. Review cần60ID, rating/note, quyết định có lý do và history test đã mở. Không dùng ngưỡng để tự duyệt. Test kiểm freeze trước I/O corpus/model; không chọn lại A qua test. Handoff-prepare tạo draft sau test; handoff cần quyết định riêng gắn test_report. Bản local portable=false trỏ snapshot và bằng chứng, chưa app/gói phân phối độc lập.

Một writer; [checkpoint.py](../../../src/core9/phase03/checkpoint.py) lưu unit bất biến và head atomic, [resumable_transfer.py](../../../src/core9/phase03/resumable_transfer.py) chuyển/kiểm theo24nhóm. Evaluation lưu từng câu, benchmark từng phép đo kèm phiên/hardware/memory. [PAUSE_RESUME](PAUSE_RESUME.md) ghi ranh giới, commit/head/receipt/publication, CLI và các ca crash. Pause chỉ báo khi đọc lại checkpoint/receipt đạt; exit3 không phải completed. Resume kiểm identity/runtime/code/model/tokenizer/protocol/membership/order/cursor và prefix đã lưu. Pending/orphan giữ riêng, không tự nhận hoặc ghi đè; stale writer không tự gỡ. Kill chỉ phục hồi head hoàn tất gần nhất, phần chưa commit có thể lặp; chưa chứng minh mất điện vật lý.

## Kiểm và giới hạn

Sửa rà soát chung08/12: recheck trả `historical_code_binding_verified=true` sau kiểm binding metadata, đồng thời ghi `historical_source_bytes_verified=false`; đã bỏ cờ `historical_code_preserved`. Reader không kiểm byte archive và không tự nhận source đã được giữ từ một danh sách hash. Kiểm byte mã lịch sử là bước riêng, được ghi bằng inventory/ref/hash trong [hồ sơ sửa chung](../../../artifacts/reconciliation-phase01-03-20261208-001/), không sửa pin cũ. Bộ kiểm toàn Phase1–3 dùng [runner CPU có guard CUDA](../../../scripts/checks/run_cpu_tests.py).

Lệnh chạy riêng Phase3 nằm ở [tests/README](../../../tests/README.md), gồm PYTHONPATH trỏ src, CPU/offline, interpreter đã pin và trả lỗi nếu suite rỗng hoặc có skip. Không dùng kết quả phụ thuộc thứ tự import của full-suite làm bằng chứng chạy độc lập.

Sửa rà soát08/12: validation/test gate đối chiếu từng ID/thứ tự/source/target/reference/group/direction và flags với split đã pin, rồi tính lại metric/signature và cap/EOS từ predictions. Resource gate tính lại median/P95/token/s, thời gian/coverage phiên và phạm vi segmented; không đặt ngưỡng chất lượng/tốc độ. Notebook kiểm schema/kind/run/config/source/candidate/synthetic và binding giữa các report, chỉ kiểm metadata, không đọc câu hoặc tính lại metric.

Mã mới làm source hash khác mã đã thực thi. Giữ freeze/report/handoff cũ nguyên bytes, không repin hoặc tự nhận mã mới đã tạo kết quả cũ. Runner chạy/resume vẫn yêu cầu source hiện hành khớp. Kiểm hồ sơ đã hoàn tất bằng [recheck.py](../../../src/core9/phase03/recheck.py): cần external byte pin của handoff Phase4, kiểm closure/binding theo source lịch sử trong freeze và tính lại kết quả bằng validator mới. Reader này không có quyền chạy/resume stage, không nạp model hoặc gọi inference; có đọc predictions/corpus đã mở để đối chiếu.

Ví dụ kiểm chỉ đọc run đã bàn giao, từ root project trong PowerShell (môi trường CPU/offline như tests/README):

```powershell
$env:PYTHONPATH=(Join-Path (Get-Location) 'src')
& 'C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe' -B -m core9.phase03.recheck --handoff-ref jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json --handoff-sha256 88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2
```

[Test cũ](../../../tests/phase03/test_transfer.py) giữ22kiểm; [test mới](../../../tests/phase03/test_official.py) thêm chain schema3, hash/repin mâu thuẫn, official snapshot giả, gate trước test, scripted validation/cap/metric, timing giả, lookup Unicode, review/freeze/handoff, CLI/path/writer/ngắt/notebook views. [Fixture](../../../tests/phase03/fixtures.py) dựng chain/teacher/dataset giả dưới tests/.synthetic_runs; tái dùng helper dataset giả Phase1/2, không chạy suite Phase1/2.

Model chỉ khởi tạo/chép/lưu/nạp CPU, không gọi forward/generate. Các dòng validation/test trong log là generator lập trình sẵn; CUDA counters/hardware được mock, timing core dùng đồng hồ giả. Không chứng minh CUDA/tokenizer EnViT5 thật/VRAM4GiB/chất lượng/thời gian. Kết quả và log cuối tại [STATUS](STATUS.md).
