# Lệnh dataset Phase 1 hiện hành

Entry point hiện hành là [scripts/phase01/dataset.py](../../../scripts/phase01/dataset.py). Tên `process_official.py` trong [README raw đã pin](../../../data/datasets/dataset_ver_1/README.md) là tên lịch sử; dùng bảng chuyển đường ở [STRUCTURE](../../STRUCTURE.md#tra-đường-dẫn-trước-tổ-chức-lại). README raw giữ nguyên làm bằng chứng, không dùng tên lệnh cũ để chạy.

Từ thư mục gốc 9th core, xem trợ giúp mà không mở action hoặc đọc corpus:

```powershell
& 'C:/Users/ADMIN/anaconda3/python.exe' -B scripts/phase01/dataset.py --help
```

CLI có `process`, `resume`, `pause`, `status`, `finalize`, `export`. `process` và `resume` nhận một manifest được chỉ định hoặc danh sách `--file`; không tự quét nguồn. Với dataset ver1, tham số manifest là `--manifest data/datasets/dataset_ver_1/manifest.json`. Không dùng `--received-from` hoặc đổi target khi chọn manifest, vì nguồn và target đã được pin trong manifest.

Mọi thao tác trên vẫn cần `--execute` và action tương ứng. Processing cần action `processing`; finalize/export cần thêm `export`. Các action và dispatch hiện đóng. Tài liệu này không cấp quyền bật action, xử lý lại run đã finalized hoặc xuất lại dataset.

Dataset ver1 đã chốt/xuất 71.791 train, 4.000 validation và 4.000 test; đọc [manifest bàn giao](../../../exports/phase01/manual-v1/manifest.json) và [notebook05 chỉ đọc](../../../notebooks/phase01/05_xuat_va_kiem_split.ipynb) để xem kết quả. Dataset đã bàn giao cho Phase2; glossary v50/r02 còn190batch, tiếp tục riêng và không là điều kiện mở train teacher. [Điều kiện hoàn thành từng nhánh](WORKFLOW.md#hoàn-thành).
