# Mốc tham chiếu thời gian Phase 3 trên G5 MD

**Hiện trạng ngày 08/12/2026:** Phase 3 đã hoàn tất thực thi và bàn giao local. Benchmark A10/10 và teacher đã có, mỗi bên 60 ID × 3 lượt, tức 180 phép đo. Xem [kết quả và giới hạn](COMPLETION.md#đánh-đổi-và-hạn-chế-phải-giữ-khi-dùng-tiếp), [report A](../../../jobs/phase03/a10-10-20261207-001/benchmark-a/report.json) và [report teacher](../../../jobs/phase03/a10-10-20261207-001/benchmark-teacher/report.json).

**Phần ước lượng bên dưới giữ mốc chuẩn bị ngày 07/12/2026, trước khi đo A.** Các câu “A chưa timing”, “chưa đo” và “sau khi chủ dự án tự chạy” trong phần này phản ánh thông tin lúc lập bảng, không phải trạng thái hiện nay.

Benchmark đã có đo từng lần dịch theo protocol cụ thể, loại thời gian load/warmup/pause/checkpoint/glossary. Nó không tự xác nhận ETA cho toàn bộ 8.000 đầu ra, thời gian chạy đầy đủ hoặc test source605; không dùng median benchmark để thay các khoảng ước lượng cũ bằng một cam kết thời gian mới.

Đây là ước lượng có điều kiện từ bằng chứng đã có, không mở benchmark/inference/model thật để lấy số. Máy đã kiểm kê tại [OPTIONS](OPTIONS.md#máy-sử-dụng-đã-được-xác-định): GIGABYTE G5 MD, i5-11400H, RAM khoảng31,78GiB, RTX3050Ti Laptop4GiB. GPU train vẫn không tự là lựa chọn sản phẩm cuối.

## Nguồn timing dùng được

Run Phase2 có một lượt validation cuối epoch trên cùng máy,8.000output có hướng, source327, cap391/greedy/use_cache=false. Hai event `validation_started` và `validation_completed` trong session `7268807fabe04a06976b70c82a60a0b0` cho elapsed **4.893,561giây, khoảng81,56phút**; report hoàn tất khớp selection epoch. Đây là **base+LoRA trước merge**, không phải timing merged ORIGINAL hoặc A10/10. Căn cứ producer [backend callback](../../../src/core9/phase02/backend.py:153), [runner bracket](../../../src/core9/phase02/runner.py:273) và [metadata timing đã trích](../../../artifacts/phase03/pause-resume-cpu-20261207-001/historical-timing.json).

Đọc log này chỉ để trích metadata timestamp/progress phục vụ yêu cầu ước lượng: không đọc corpus/predictions hoặc tensor.800khoảng progress, mỗi khoảng10output, có tốc độ tính theo giây/output: P10=0,3343; median=0,4578; P90=1,125; trung bình toàn lượt khoảng0,612. Phân vị là phân bố **các nhóm10câu trong lượt cũ**, không khoảng tin cậy cho tổng thời gian một lượt mới hoặc cho model A. Tổng cũ còn bao phần ghi metric/report và logging; không gọi là latency GPU thuần.

## Ước lượng và giới hạn từng mốc

| Mốc | Số lượng công việc biết được | Khoảng/kịch bản có thể nêu | Phần chưa đủ căn cứ |
|---|---|---|---|
| ready CPU/file | Hash khoảng600MiB weights cùng chuỗi metadata/evidence | Chưa có duration được ghi trong artifact; không chốt khoảng đáng tin cậy | Cache OS, ổ đĩa và kiểm hash; exit0 cũ chỉ chứng minh integrity |
| create-a CPU |24nhóm checkpoint, toàn weights A, lưu/nạp/kiểm snapshot | Chưa ước tính đáng tin cậy | Chưa timing CPU thật cho đường mới; không đổi byte payload/số lớp thành giây |
| verify-a CPU |24nhóm, nạp hai model và đối chiếu bytes/binding | Chưa ước tính đáng tin cậy | Hash/finite/model init và filesystem mới chưa đo |
| validation A GPU |8.000output, cùng membership/protocol validation teacher | **Kịch bản tham chiếu44,6–150phút**, nếu tốc độ mỗi output nằm trong dải P10–P90 của nhóm cũ; mốc trung bình teacher cũ81,6phút | Không phải dự báo đã kiểm cho A. Dtype/runtime, độ dài output, checkpoint mỗi câu, load và số lần pause có thể làm ngoài dải |
| benchmark mỗi model GPU |60mẫu×3lượt=180phép đo +1warmup cho mỗi process | Nếu giữ dải throughput lịch sử trên: khoảng**1,0–3,4phút** cho181lần sinh, mốc trung bình khoảng1,85phút; **chưa cộng load/checkpoint/report** |60ID không bảo đảm cùng phân bố độ dài với8.000mẫu. A chưa timing; mỗi resume thêm load/warmup. Không dùng dải này làm kết quả benchmark |
| lookup/review-prepare CPU |60mẫu validation và package đã pin | Chưa có timing thật đủ căn cứ | Kích thước package, matcher và I/O; không lấy test CPU giả làm dự báo |
| review của chủ dự án |60mẫu, metric/resources/lookup và quyết định | Không ước lượng thời gian người dùng | Tùy mức lỗi và nhu cầu xem xét |
| freeze/handoff CPU/file | Kiểm/pin evidence và quyết định | Chưa chốt khoảng đáng tin cậy | Hash/I/O và evidence thực tế chưa timing |
| test A GPU |8.000output, source605/cap391 sau freeze | **Chưa ước tính đáng tin cậy** | Không có timestamp test source-v2 đủ đầu/cuối; không lấy validation327 làm cam kết test605, không giả A nhanh hơn theo số lớp |

Dải44,6–150phút chỉ là phép nhân `8000×[0,3343;1,125]/60`; benchmark là `181×[0,3343;1,125]/60`. Các giả định được ghi để lập kế hoạch có điều kiện; không phải ngưỡng tài nguyên, CI thống kê, cam kết kết thúc hoặc chứng minh tăng tốc. Không cộng các dải thành một tổng giờ “Phase3 sẽ xong”, vì nhiều mốc còn thiếu số đo và review là quyết định của người dùng.

Checkpoint mới ghi bền sau mỗi câu/phép đo, khác logger10câu của lượt cũ; overhead flush/fsync chưa đo trên đường model thật. Pause không tính vào latency dịch nhưng vẫn kéo dài thời gian lịch thực tế; startup/integrity/warmup có thể lặp. Sau khi chủ dự án tự chạy, console/progress/checkpoint/report mới là căn cứ cập nhật ETA, không tự mở thực nghiệm chỉ để cải thiện bảng này.

Không dùng thời gian suite CPU giả, mức giảm2block hoặc12,01% tham số làm bằng chứng giảm thời gian thật. Chưa thay đổi teacher/data/config/pin/evidence Phase2.
