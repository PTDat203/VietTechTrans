# Kiểm thử theo phase

Dùng unittest và fixture viết tay; không dùng corpus thật làm fixture, không tải model hoặc chạy suite core khác. Tất cả output tạm nằm dưới tests/.synthetic_runs và được dọn sau kiểm.

| Folder | Phạm vi |
|---|---|
| [phase01](phase01/) | Contract, holdout/quyền/credit, raw/manifest, cleaner10bước, audit/counts/replay/pending, finalize/export và glossary |
| [phase02](phase02/) | Config/view hai hướng và runner CPU với model/dữ liệu rất nhỏ; checkpoint/pause/resume/crash recovery |
| [phase03](phase03/) | Chuyển T5 theo mapping A, giữ mixed dtype/alias, snapshot/hash/path/I/O trên CPU giả; không inference |

Chạy từ root project. Phase2 cần môi trường đã pin có PEFT/Torch/Transformers; Python Anaconda mặc định thiếu PEFT và có thể trả OK nhưng bỏ qua các ca release/merge/test policy. Kiểm Phase2 đầy đủ phải có số skip bằng0. Giữ CPU/offline cho mọi fixture:

```powershell
$env:CUDA_VISIBLE_DEVICES=''
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:PYTHONPATH=(Join-Path (Get-Location) 'src')
# Toàn bộ fixture, chỉ khi được giao kiểm toàn dự án
& 'C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe' -B scripts/checks/run_cpu_tests.py --phase all
# Chỉ Phase 1
& 'C:/Users/ADMIN/anaconda3/python.exe' -B -m unittest discover -s tests/phase01 -t tests -v
```

Cần -t tests khi chọn một phase để import đúng package. Không thêm dependency hoặc đổi vùng SyntheticWorkspace.

Runner đầy đủ [run_cpu_tests.py](../scripts/checks/run_cpu_tests.py) tự đặt src/tests và CPU/offline trước import Torch, chặn CUDA lazy init ngay từ discovery, trả lỗi nếu suite rỗng, failure/error/skip hoặc có lần thử khởi tạo CUDA. Có thể chọn --phase 01/02/03; --log nhận đường file mới trong project và không ghi đè log đã có. Chạy trong process Python mới. Chỉ đặt CUDA_VISIBLE_DEVICES rỗng chưa đủ: Torch2.14 có thể kiểm accelerator stream từ CPU optimizer. TorchEngine đã cách ly health check cho bước optimizer CPU và giữ kiểm tensor/state CPU; không bỏ assertion CUDA hoặc đổi đường chạy CUDA thật.

Chỉ Phase2, dùng runner dưới đây để trả mã lỗi nếu có failure/error, suite rỗng hoặc bất kỳ ca bị skip. Nó chỉ chạy fixture CPU, không gọi CMD model/GPU hoặc đọc corpus thật:

```powershell
@'
import unittest
suite = unittest.defaultTestLoader.discover('tests/phase02', top_level_dir='tests')
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() and result.testsRun > 0 and not result.skipped else 1)
'@ | & 'C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe' -B -
```

Đặt ba biến CPU/offline ở trên trước khi chạy. Nếu thiếu môi trường/dependency thì dừng và báo lỗi, không tự cài hoặc nhận kết quả có skip là đã kiểm đầy đủ. Dòng OK chỉ có ý nghĩa cùng số test thực chạy, failures/errors và skip; số ca thay đổi khi thêm hồi quy, không lấy153 của mốc trước làm số cố định.

Phase1 có [test_pipeline.py](phase01/test_pipeline.py) và các module theo chức năng; [test_raw_manifest.py](phase01/test_raw_manifest.py) kiểm manifest→pipeline, fixed-list/hash/target và notebook tắt. [demo_cleaning.py](phase01/demo_cleaning.py), [demo_dataset.py](phase01/demo_dataset.py), [demo_glossary.py](phase01/demo_glossary.py) chỉ minh họa bằng project/response giả, gọi cùng API; không có thuật toán riêng trong notebook.

Phase2 có [test_scaffold.py](phase02/test_scaffold.py), [test_runner.py](phase02/test_runner.py) và [worker.py](phase02/worker.py) cho subprocess fixture. Kiểm tensor/optimizer/RNG/checkpoint CPU không chứng minh backend EnViT5/LoRA/FP16/CUDA hoặc merge thật. Xem [RUNNER_CPU](../docs/phase02/current/RUNNER_CPU.md).

Kết quả từng mốc đọc STATUS của phase tương ứng. Đạt synthetic không có nghĩa đủ clean hoặc đã chạy dữ liệu/model thật. [Bảng chuyển đường cũ/mới](../docs/STRUCTURE.md#tra-đường-dẫn-trước-tổ-chức-lại).

Phase3 cần Torch/Transformers/safetensors trong môi trường đã có; chạy riêng theo [IMPLEMENTATION Phase3](../docs/phase03/current/IMPLEMENTATION.md#kiểm-và-giới-hạn), không dùng full-suite để mở thêm phần dữ liệu/model thật.

Chỉ Phase3, chạy từ root project trong PowerShell mới. Đặt đủ biến môi trường ở đây, không phụ thuộc module Phase1/2 đã vô tình thêm src vào sys.path trước đó. Runner trả lỗi nếu có failure/error, suite rỗng hoặc skip:

```powershell
$env:PYTHONPATH=(Join-Path (Get-Location) 'src')
$env:CUDA_VISIBLE_DEVICES=''
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
@'
import unittest
suite = unittest.defaultTestLoader.discover('tests/phase03', top_level_dir='tests')
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() and result.testsRun > 0 and not result.skipped else 1)
'@ | & 'C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe' -B -
```
