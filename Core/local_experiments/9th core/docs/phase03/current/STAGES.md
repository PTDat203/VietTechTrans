# Các mốc Phase 3 và trách nhiệm

Cập nhật08/12/2026: các mốc0–7 đã hoàn tất và bàn giao local; [tổng kết](COMPLETION.md); [bằng chứng kiểm artifact](../../../artifacts/phase03/test-cmd-review-20261208-001/README.md). A10 encoder/10 decoder và mapping `[0,1,2,4,5,6,7,9,10,11]` hai phía giữ nguyên. Không đặt ngưỡng chất lượng/tài nguyên. Đã bổ sung [checkpoint/pause/resume](PAUSE_RESUME.md) cho sáu stage dài; [mốc thời gian có điều kiện](TIME_ESTIMATES.md). Xem [lệnh CMD](RUN_FROM_CMD.md), [code và giới hạn kiểm](IMPLEMENTATION.md).

| Mốc theo thứ tự | Mục đích và đầu ra | Trạng thái hiện hành08/12/2026 | Phạm vi chuẩn bị/kiểm CPU | Chủ dự án tự gọi bằng CMD |
|---|---|---|---|---|
| 0. Thiết kế | Đặc tả A, mapping, hợp đồng dtype/alias và khung đánh giá | A10/10 và mapping đã được chọn làm kết quả cuối nhánh chính; không kết luận tốt nhất A/B/C/D | Rà lý thuyết, giữ bộ chuyển đã kiểm | Chưa thao tác model |
| 1. Nhận teacher | Xác minh handoff schema3, selection → ORIGINAL → freeze2 → test source-v2/freeze3 → handoff | Đã hoàn tất ready và xác minh nguồn thật schema3/source-v2 | Reader/pin/ref/path, ca lỗi và chuỗi giả | `ready` CPU/file |
| 2. Tạo và kiểm A | Snapshot đầy đủ config/weights/tokenizer, copy report, đọc lại snapshot rồi kiểm độc lập so nguồn | Đã create-a/verify-a thật24/24 exit0; snapshot/report giữ nguyên | Mixed F16/F32, key/shape/bytes, alias, lm_head riêng, relative bias/index, lưu/nạp và lỗi I/O | `create-a`, sau đó `verify-a`; CPU nhưng nạp teacher thật nên chỉ chủ dự án chạy |
| 3. Validation | Dịch đủ cùng membership/reference; chrF++/BLEU từng hướng/group, cap/EOS và chênh lệch so teacher | Đã đủ8.000output và metric;7cap-hit/khôngEOS. Lỗi loader/cursor0 là lịch sử đã xử lý | Reader/protocol/coverage/metric/artifact, dừng lỗi | `validation`; GPU, nguồn327, cap391, không truncate/skip |
| 4. Tài nguyên và lookup | Hai báo cáo đo cùng thiết bị/mẫu/phương pháp; package glossary đã pin và matches trên B | Đã benchmark teacher/A mỗi bên60mẫu×3lượt và lookup60B. Package v50/r02 chưa đủ batch/duyệt nghĩa, chủ dự án chấp nhận dùng tạm | Công thức thống kê, phạm vi đo, pin package, Unicode/span/ranh giới/cụm dài, B bất biến | `benchmark-teacher`, `benchmark-a` GPU từng lệnh; `lookup` CPU |
| 5. Review và khóa | Review 60 mẫu validation đã pin trước; quyết định người dùng; freeze model/protocol/evidence/code/config | Đã hoàn thiện60rating/note theo ủy quyền,40acceptable/20problem; chọn A/chấp nhận glossary tạm; freeze CPU/file exit0 | Chuẩn bị mẫu/draft; kiểm quyết định đầy đủ và bindings, không tự duyệt chất lượng | `review-prepare` CPU; tự đọc/sửa bản quyết định riêng; `freeze` CPU nếu đồng ý dùng A để test |
| 6. Test A đã khóa | Báo cáo test và so teacher cùng source-v2; giữ nguyên lựa chọn đã khóa | Đã test exit0 và kiểm artifact:8.000output,13cap-hit/khôngEOS; tính lại metric/statistics khớp, không tune/chọn lại | Kiểm thứ tự gate, history, coverage và báo cáo giả | `test` GPU; nguồn605/cap391, chỉ sau freeze |
| 7. Bàn giao Phase4 | Quyết định sau test, manifest liên kết snapshot/teacher/freeze/validation/resources/glossary/test | Đã handoff-prepare/handoff exit0; manifest Phase4 và các pin đã xác minh, portable=false; giữ quyết định/hạn chế sau test | Reader/hash, không tự nhận đạt chất lượng | `handoff-prepare` CPU → chủ dự án quyết định → `handoff` CPU |

Mỗi bước là một lệnh riêng; model thật/GPU do chủ dự án tự CMD. Freeze trong lượt hoàn thiện này chỉ CPU/file, không nạp model hoặc mở test. Mốc3/4/6 không phải train; không có command train, KD hoặc phục hồi. Giao diện ứng dụng và gói phân phối độc lập máy thuộc Phase4, chưa triển khai ở đây.

## Đầu vào và điều kiện chuyển bước

Teacher chính thức là [handoff Phase2](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json), byte SHA256 `aa2421ce5a285610b651a18c95a83cc31f7712f1291516b992459ed817afb2f0`. Config Phase3 giữ pin ngoài; content hash JSON không thay byte hash. Policy Phase2 là báo khác biệt, không đòi legacy `accepted=true`. Consumer không sửa chứng cứ cũ.

Mốc2 phải chép đúng tensor và nạp lại đúng mới sang validation. Mốc5 cần đủ báo cáo và **quyết định có lý do của chủ dự án**; không đặt thêm ngưỡng chất lượng/tài nguyên. Nếu chưa đồng ý thì dừng trước freeze; không tự chuyển B/C/D hoặc train. Mốc6 kiểm freeze trước mở dataset/model. Bàn giao sau test còn cần quyết định riêng, không tự suy từ lệnh test exit0.

Config benchmark mặc định một lượt warmup trên mẫu đầu và ba lần đo toàn bộ 60 mẫu review validation. Đây là phương pháp đo được công khai để chạy được runner, không phải mục tiêu tài nguyên hoặc ma trận tìm cấu trúc. Hai process đo lần lượt cùng `cuda:0`, batch1, cùng dtype/tokenizer/cache/decoding. Độ dài output có thể khác; báo độ dài, cap/EOS và token/s cùng thời gian chờ, không quy mọi khác biệt tốc độ cho số lớp.

## Lịch sử dữ liệu đánh giá

Train AI sinh và holdout thực tế được giữ như Phase1/2. Phase3 không đọc train để chuyển weights, không dùng nhãn teacher sinh và không sửa split. Validation đã được dùng chọn teacher; 60 ID review cũng đã dùng ở Phase2, nay tái sử dụng và ghi rõ nguồn, không gọi là mẫu độc lập mới.

Test hiện tại **đã mở ở Phase2** cho base và teacher. A/mapping được chốt trước test Phase3; không dùng câu/lỗi/điểm test để chọn lại A, chỉnh glossary hoặc sửa decoding rồi báo là lần test độc lập. Runner tái dùng reference/membership đã khóa, ghi `phase02_test_already_open=true`, `test_used_for_phase03_selection=false` như cam kết quy trình. Các cờ này không tự chứng minh hành vi ngoài runner. Nếu nghiên cứu tiếp bị ảnh hưởng bởi kết quả test thì cần kế hoạch đánh giá riêng, không xóa lịch sử.

## Cách đọc kết quả

Copy đúng là kết luận kỹ thuật; chất lượng dịch được chấm với reference, không với output teacher. Giảm tham số, payload/file, RSS RAM, CUDA allocated/reserved và độ trễ là các đại lượng riêng. Không dùng giảm12,01% tham số làm kết quả bộ nhớ/tốc độ; không gọi CPU fake pass là A thật đã dùng được. Kết quả thật, giới hạn và các mốc chưa chạy nằm tại [STATUS](STATUS.md).

[Hồ sơ quyết định và vai trò review](../../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md) · [Freeze](../../../jobs/phase03/a10-10-20261207-001/release/freeze.json) · [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md). 60rating do trợ lý đối chiếu theo ủy quyền, không phải chủ dự án tự chấm từng câu; lựa chọn tổng thể không yêu cầu mọi mẫu acceptable.
