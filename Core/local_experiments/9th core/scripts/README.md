# Lệnh theo phase

- [phase01](phase01/): raw.py lưu raw; dataset.py làm sạch/xem tiến độ/chốt train/xuất split; glossary_prepare.py chuẩn bị batch; glossary_update.py cập nhật gói glossary.
- [phase01/sources](phase01/sources/): thu thập/nhập/kiểm nguồn thật; không chạy lại chỉ vì tổ chức thư mục.
- phase01/legacy_*.py và trial.py: đường cũ/thử nghiệm, không dùng thay dataset.py cho official.
- [phase02/teacher.py](phase02/teacher.py): CLI Phase2 đã có kế hoạch, runner CPU synthetic, backend teacher thật và các bước release/test/handoff. Action thực thi cần `--execute` cùng config và bằng chứng hợp lệ; vận hành từng bước qua [sổ lệnh CMD](../docs/phase02/current/RUN_FROM_CMD.md) và [mốc sau merge](../docs/phase02/current/AFTER_STAGE5.md). [Phase2 đã hoàn tất thực thi và bàn giao](../docs/phase02/current/STATUS.md); không chạy lại action chỉ để xem trạng thái.

Dùng --help xem tham số. Lệnh không tự mở action hoặc cấp quyền đọc/chạy dữ liệu. [Quy trình Phase1](../docs/phase01/current/WORKFLOW.md) · [Cấu trúc/tên chức năng](../docs/STRUCTURE.md).
