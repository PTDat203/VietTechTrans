# Lệnh Phase3

run_phase3.cmd chọn môi trường Conda hiện có bằng đường tuyệt đối, đặt offline/PYTHONPATH/UTF8 rồi gọi một stage. Không tự thêm --execute hoặc nối stage; không train/dispatch. Pause/resume sáu stage dài theo checkpoint thật, xem [PAUSE_RESUME](../../docs/phase03/current/PAUSE_RESUME.md). Mọi nạp/chuyển model thật do chủ dự án tự gọi, không thực thi bởi Codex trong lượt chuẩn bị.

[Danh sách lệnh và điều kiện](../../docs/phase03/current/RUN_FROM_CMD.md).
