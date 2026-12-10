# Runner phase 2: kiểm thực thi CPU

Mốc bổ sung05/12/2026: nhánh `amp-replay-v1` có12kiểm synthetic mới bằng GradScaler CPU thật, trong110tests Phase2 đạt. Gradient overflow được backoff/replay có giới hạn, không tính update/scheduler hoặc bỏ mẫu; loss/state/I/O/OOM lỗi vẫn dừng. [Contract hiện hành](OPERATIONS.md#phục-hồi-gradient-overflow-amp-replay-v1), [bằng chứng](../../../artifacts/phase02/overflow-recovery-20261205-001/README.md). Nội dung mốc02/12 bên dưới là mô tả kiểm strict trước sửa, không thay bằng chứng CPU mới hoặc kiểm GPU.

Mốc 02/12/2026. Vòng `TrainingRunner` và `CheckpointStore` nằm trong source phase2 để tiếp tục nối teacher về sau. Hiện chỉ mở backend PyTorch CPU nhỏ và workspace dưới `tests/.synthetic_runs`; các handler teacher có guard và cấu hình thật vẫn đóng; nhánh PEFT/CUDA chưa chạy, xem BACKEND.md. Đây là huấn luyện số học trên dữ liệu giả có backward/optimizer thật, không phải kiểm JSON hoặc đổi counters giả.

## Thành phần đang chạy được

- Console cập nhật mỗi micro-batch: stage/status, epoch, micro/update/accumulation, loss, LR, tốc độ và ETA ước tính. Status có loss trung bình cửa sổ. Checkpoint/save/paused/failed có event riêng; summary theo logging_updates.
- `status.json` atomic và `events/<session_id>.jsonl` append/flush/fsync. Mỗi phiên có log riêng, không sửa/xóa log dở của phiên crash. Micro event lưu sample_id, không ghi toàn payload dữ liệu.
- Strict finite loss trước backward, gradient trước optimizer và weights/optimizer/scaler sau update. Lỗi data/binding, model/device/OOM mô phỏng, logging hoặc checkpoint dừng; không skip mẫu/đổi cấu hình hoặc save state nghi ngờ.
- Pause bằng yêu cầu trong runner, Ctrl+C lần đầu hoặc file request có binding. Nếu đang accumulation thì xử lý nốt update hợp lệ, save/readback/commit rồi mới báo paused. Ctrl+C lần hai là dừng cưỡng bức, có thể mất phần chưa lưu.
- Resume trong đối tượng/tiến trình mới: load model state, AdamW momentum/counters, scheduler/LR, scaler nếu có, RNG Python/NumPy/Torch CPU, thứ tự shuffle/RNG sampler/cursor, counters và config/binding. Không tái khởi tạo optimizer rồi giả là resume.

Model fixture có base đóng băng và adapter rất nhỏ, loss regression dùng cả ba RNG để kiểm phục hồi có ý nghĩa. Test thêm GradScaler CPU; không phải kiểm FP16/CUDA. Role adapter_weights của fixture chứa toàn state model nhỏ, không được dùng làm adapter/teacher EnViT5.

## Cách dùng CLI

Từ root `9th core`, dùng folder fixture mới. Lệnh tạo directory chỉ chuẩn bị workspace giả, không tác động config/data phase1:

```powershell
New-Item -ItemType Directory -Path 'tests/.synthetic_runs/manual-phase02'
& 'C:\Users\ADMIN\anaconda3\python.exe' -B scripts/phase02/teacher.py synthetic-run --workspace tests/.synthetic_runs/manual-phase02 --config configs/phase02/synthetic-runner.json --pause-after-micro 1
& 'C:\Users\ADMIN\anaconda3\python.exe' -B scripts/phase02/teacher.py synthetic-resume --workspace tests/.synthetic_runs/manual-phase02 --config configs/phase02/synthetic-runner.json
```

`--pause-after-micro 1` gửi yêu cầu giữa accumulation; với accumulation2, runner pause sau micro2/update1. Khi đang chạy một phiên lâu hơn, cửa sổ console khác có thể dùng:

```powershell
& 'C:\Users\ADMIN\anaconda3\python.exe' -B scripts/phase02/teacher.py synthetic-pause --workspace tests/.synthetic_runs/manual-phase02
```

Lệnh pause chỉ xác nhận **đã gửi yêu cầu**, không thông báo paused thay runner. Kiểm status/event paused sau save thành công. Output luôn có mode=synthetic_cpu, teacher_trained=false. Không chạy lại synthetic-run trên run đã có; dùng resume, không reset hoặc tự xóa. Có thể kiểm bằng unittest mà không để lại job demo.

Config [synthetic-runner.json](../../../configs/phase02/synthetic-runner.json) schema1 độc lập với teacher.json: mode, epochs, accumulation, chu kỳ checkpoint/log và seed/data_seed. Không có cờ mở train thật. Giới hạn thực thi hiện tại: 1–64 sample_id giả, model CPU tối đa4096tham số, tối đa4epoch/accumulation16; guard này chưa được bỏ hoặc mở theo cờ CLI.

## File và giao dịch checkpoint

Trong một workspace fixture:

```text
run.json                          # recipe/binding của run bất biến
writer.lock                       # OS lock, file giữ lại để tái dùng
pause.request.json                # yêu cầu, không phải xác nhận paused
status.json
events/<session_id>.jsonl
latest.json                       # ref/hash manifest checkpoint hoàn tất
checkpoints/.pending-<id>/...      # chưa được resume
checkpoints/step-<step>-<id>/...    # state files + manifest.json
```

Checkpoint giữ 9 role của contract schema1. Từng file được ghi/flush/fsync/readback/hash; manifest/binding/cursor được kiểm; thư mục pending được rename rồi kiểm lại, latest cập nhật cuối bằng replace file tạm cùng filesystem. Checkpoint lỗi không thay latest tốt; thư mục dở/orphan được giữ để kiểm, không tự quét chọn bước lớn nhất. Snapshot hoàn tất cũ không bị xóa. Không có retention tự động trong phiên kiểm nhỏ này; ngân sách/retention teacher thật còn chờ.

OS byte lock trên Windows (flock trên hệ khác) từ chối writer thứ hai và được OS giải phóng khi tiến trình bị kill; không cần xóa “stale lock” theo phỏng đoán PID. Cơ chế dùng [msvcrt.locking](https://docs.python.org/3/library/msvcrt.html#msvcrt.locking). Tính nguyên tử/flush này không phải bảo đảm chống hỏng đĩa hoặc mọi kiểu mất điện.

Resume chỉ theo latest có manifest/hash đúng; từ chối sai model/recipe/data/config/hash, thiếu role/file/cursor/RNG/optimizer hoặc sai vị trí scheduler. Binding trong fixture dùng digest identity model làm base_revision và identity “không tokenizer”; không phải revision Hugging Face đã xác minh. Teacher reader/config chưa được nối vào đường này.

Chỉ checkpoint ở accumulation0; phần cuối epoch ngắn hơn accumulation vẫn được chuẩn hóa loss đúng số mẫu rồi update, không bỏ mẫu. Sau pause chủ động, không lặp/bỏ mẫu đã commit. Sau crash, counter/weight quay về latest; event resumed ghi rollback so với status còn đọc được và nêu phần chưa báo có thể tồn tại. Không có checkpoint hợp lệ thì từ chối resume, không âm thầm bắt đầu từ đầu.

Tốc độ/ETA dùng active_seconds cộng dồn, thời gian giữa paused và resume nằm riêng paused_seconds. Không lấy thời gian nghỉ làm thời gian train; ETA chỉ là ước tính gồm chi phí runner, không phải benchmark GPU. Sau crash, thời gian hoạt động phục hồi từ checkpoint; chi phí chưa lưu có thể chưa được tính, cần dùng log để đối soát. CPU không đọc VRAM/RAM: giá trị unavailable/null, không giả0. Nếu thiết bị/log/storage treo ngoài quyền điều khiển runner thì không hứa dừng tức thì.

## Bằng chứng và giới hạn

[test_runner.py](../../../tests/phase02/test_runner.py) kiểm chạy liên tục so với pause/resume trong đối tượng mới và **hai tiến trình Python riêng**: thứ tự/độ phủ mẫu, counters, LR, model weights, optimizer/scheduler/scaler và ba RNG trùng trong môi trường CPU kiểm. Kiểm frozen base giữ nguyên, adapter có cập nhật; không chỉ đối chiếu số bước.

Các kiểm khác: pause giữa accumulation/ranh giới epoch/nhóm cuối ngắn; SIGINT; status đang chạy; thời gian pause; non-finite loss/gradient/weights; OOM/read I/O mô phỏng; partial write/commit/latest replace lỗi; metadata/hash/state/cursor thiếu; writer thứ hai; hard process exit và rollback; checkpoint/log dở được giữ và bỏ qua đúng; CLI scope guard và run/resume thật.

Môi trường kiểm: Python Anaconda có sẵn, PyTorch **2.14.0+cpu**, NumPy **2.4.6**. Chưa cài package hoặc chạy CUDA. Tái lập theo tài liệu [checkpoint PyTorch](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html) cần state học đầy đủ; equality CPU ở đây không bảo đảm equality khi đổi GPU/precision/môi trường.

Code reader/model pin/collator/LoRA state/CUDA RNG/AMP/VRAM/validation đã nối trong backend. Còn thiếu pin và dependency thật, kiểm EnViT5/PEFT/GPU/save-reload, cùng driver preflight/selection/merge/freeze/test. CPU kiểm chưa chứng minh EnViT5 vừa4GB hoặc dịch tốt, không cấp phép mở train thật.
