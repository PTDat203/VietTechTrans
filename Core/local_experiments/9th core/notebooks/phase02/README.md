# Notebook Phase 2

**So sánh kết quả:** [07: Tổng hợp trước và sau train đã merge](07_tong_hop_ket_qua.ipynb) đọc lại validation/test source-v2 theo hướng và nhóm, có chênh lệch điểm và ví dụ validation. [Bảng kiểm Run All toàn bộ notebook](../../artifacts/notebooks/runall-20261208-001/README.md) phân biệt hồ sơ đúng phiên với output lịch sử.

**Bản đọc hiện hành:** [mở bộ notebook tiếng Việt](../ban_doc_20261209/phase02/README.md). Bản đọc dùng tiêu đề “Tổng kết” và bỏ phần thao tác CMD; các file gốc bên dưới giữ để đối chiếu. [Tra thuật ngữ](../../docs/trinh_bay/THUAT_NGU.md).

Sáu view nguồn 01 → 06 giải thích từng bước; notebook 07 tổng hợp điểm trước/sau train đã merge. Lượt trước gồm 13 bản sao Phase 2 (bảy nguồn và sáu bản đọc 08) đã Run All đạt, giữ hồ sơ ở trên. Bộ 09 có sáu notebook với cách chia mốc khác, đã kiểm trong [lượt 18/18 mới](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). Nếu cần thực thi, mỗi file dùng kernel mới. Notebook chỉ đọc kết quả; không train, gọi CUDA, sinh bản dịch, mở corpus test hoặc ghi file. Xem [chú giải hiện hành](../../docs/trinh_bay/NOTEBOOK.md) và [sơ đồ A4 đồng bộ](../../docs/trinh_bay/README.md).

| Notebook | Câu hỏi chính |
|---|---|
| [01: Chuẩn bị và baseline](01_chuan_bi_va_baseline.ipynb) | Model gốc và dữ liệu tham chiếu nào được dùng? |
| [02: Train và pause/resume](02_train_va_pause_resume.ipynb) | Loss/update/checkpoint nằm đâu; trạng thái đã lưu khác process đang chạy thế nào? |
| [03: Đánh giá và chọn teacher](03_danh_gia_va_chon_teacher.ipynb) | Quyết định chọn dựa trên validation/review nào? |
| [04: Merge và kiểm lại](04_merge_va_kiem_lai.ipynb) | Vì sao chọn ORIGINAL; trước/sau merge khác bao nhiêu? |
| [05: Khóa và test](05_khoa_va_test_cuoi.ipynb) | Test source-v2 có đủ hai model/đầu ra và đúng policy không? |
| [06: Bàn giao Phase 3](06_ban_giao_phase03.ipynb) | Model/tokenizer/config và bằng chứng nào phải giữ cùng nhau? |
| [07: Tổng hợp kết quả](07_tong_hop_ket_qua.ipynb) | Điểm validation/test trước và sau train đã merge khác nhau thế nào theo hướng/nhóm; ví dụ nào tốt hơn hoặc còn lỗi? |

Phase 2 đã hoàn tất teacher freeze2, test source-v2 freeze3, test-v2 và handoff-v2 schema3. Mỗi model có 8.000 đầu ra. [Manifest/kết quả](../../docs/phase02/current/COMPLETION.md). Code cell/output cũ được giữ như ảnh chụp theo mốc, không dùng số chờ cũ thay trạng thái của artifact hiện hành.

View source-v2 kiểm ID/thứ tự theo audit nguồn và tính lại metric từ prediction/reference đã lưu. Reference so với corpus đã khóa vẫn hiện **Chờ** trong view; notebook không mở corpus test. Legacy chưa kiểm membership theo audit. Metric khớp không chứng minh reference đúng corpus hoặc teacher tốt hơn model gốc. [Phạm vi triển khai](../../docs/phase02/current/IMPLEMENTATION.md).

Artifact chưa có hiện chờ; artifact sai/hash sai thì dừng. Progress chỉ là trạng thái đã ghi, không xác nhận process còn sống. Không xem report khi writer đang chạy.

Chọn kernel dùng `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`; tên hiển thị không tự đăng ký kernel/cài môi trường. [CMD đã dùng](../../docs/phase02/current/AFTER_STAGE5.md) chỉ là tài liệu đối soát, không cần chạy lại model để mở notebook.
