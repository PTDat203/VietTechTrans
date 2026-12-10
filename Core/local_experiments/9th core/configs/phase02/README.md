# Cấu hình Phase 2

`teacher.json` là recipe mặc định đóng (`execution_enabled=false`), không dùng nó để giả run đã pin đầy đủ. `synthetic-runner.json` chỉ dành cho model/dữ liệu giả CPU.

`manual-run.json` là profile CMD: gom run-id đã có baseline, config/audit/preflight ref và byte SHA256. Trỏ đúng profile `artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json` đã dùng cho baseline; không sao chép/sửa file pinned để tránh thay binding. Profile này không tự chạy; người dùng chủ động gọi từng bước qua `scripts/phase02/run_phase2.cmd`.

[Thông số và số bước](../../docs/phase02/current/PREPARATION.md) · [CMD](../../docs/phase02/current/RUN_FROM_CMD.md).
