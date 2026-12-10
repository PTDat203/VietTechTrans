# Pause/resume Phase 3 — checkpoint bền vững

Trạng thái08/12/2026: A đã tạo/kiểm/đánh giá/chọn/freeze/test và handoff local; chưa tích hợp App Product/Phase4. [STATUS](STATUS.md). Phạm vi pause/resume kiểm trên fixture dưới đây vẫn là bằng chứng CPU giả, không nhận các stage thật đã thử pause/resume chỉ vì chạy hoàn tất.

Mốc chuẩn bị07/12/2026 bổ sung vận hành, giữ nguyên A10/10, mapping, dtype/alias, protocol và gate freeze/test. Code mới chỉ được kiểm CPU fixture; chưa nạp/chuyển teacher thật, inference/GPU/benchmark/test corpus. Bằng chứng40tests trước bổ sung này không chứng minh pause/resume.

## Ranh giới lưu và phần cần làm lại

| Stage | Đơn vị được commit | Resume giữ gì | Công việc có thể lặp |
|---|---|---|---|
| create-a CPU |24nhóm:20block đích cùng shared embedding, hai final norm, lm_head; mỗi nhóm kiểm từng tensor và safetensors riêng | Các nhóm đã lưu/kiểm đúng mapping/shape/dtype/bytes | Nạp teacher/khởi tạo đích và kiểm integrity; nhóm dở; lắp/lưu/nạp/kiểm snapshot cuối nếu chưa có publication hợp lệ |
| verify-a CPU | Cùng24nhóm, lưu bằng chứng so nguồn và inventory đích | Prefix nhóm đã xác minh với source/candidate file pins không đổi | Nạp model, kiểm cấu trúc/integrity; nhóm đang kiểm chưa commit |
| validation GPU | Mỗi câu có output/flags/reference đầy đủ | Predictions đã commit đúng thứ tự, không sinh lại chúng | Câu đang sinh chưa commit; nạp model/tokenizer, kiểm membership/prefix; tính metric cuối |
| test GPU | Mỗi câu, sau gate freeze | Như validation; checkpoint còn bind chính freeze | Như validation, vẫn kiểm freeze trước reader test khi resume |
| benchmark-teacher / benchmark-a GPU | Mỗi phép đo `(repeat,sample_id)`, kèm metadata phiên và bộ nhớ | Các phép đo đã commit; không đo lại chúng | Phép đo dở; nạp model và warmup lại mỗi process, kiểm hardware/protocol |

24nhóm là ranh giới I/O, không đổi cấu trúc model hoặc gộp weights. Shared embedding vẫn lưu một bản, khôi phục ba alias; lm_head riêng. Ngắt giữa một block có thể phải xử lý lại block đó; không hứa dừng giữa CUDA kernel, safetensors read/write, hash hoặc thao tác OS đang chạy.

Tạo A giữ thêm một bản weights đích trong checkpoint trước snapshot cuối. Payload dự kiến theo cấu trúc khoảng521,70MiB cho bản weights đó, chưa header/filesystem/metadata/orphan; không phải số đo dung lượng thật. Không tự dọn checkpoint hoặc pending để lấy lại chỗ trống.

## Cách commit và nhận pause

Checkpoint nằm trong `jobs/phase03/<run>/checkpoints/<stage>/`. Session bind run/config/hash code, handoff ORIGINAL, model/tokenizer/generation files, mapping, protocol, membership và runtime/library/thread/TF32/device visibility. Danh sách unit bất biến giữ đúng thứ tự.

Một unit được ghi vào pending mới: payload và tensor blob nếu có → flush/fsync → kiểm nội dung và hash → manifest liên kết checkpoint trước → công bố folder → cập nhật head atomic → đọc lại head/manifest. Chỉ sau head hợp lệ mới tăng progress. Commit cũ bất biến; head là con trỏ mutable tới prefix đã công bố. Không nhận folder mồ côi/pending hoặc log progress làm checkpoint.

Pause được yêu cầu bằng command điều khiển ở cửa sổ khác. Exit0 của command pause chỉ là **pause_requested**, chưa paused. Nếu stage kịp hoàn tất trước khi quan sát request thì completed/exit0; request không kéo artifact đã hoàn tất về paused. Writer tới ranh giới an toàn, đọc/kiểm lại toàn prefix đã commit rồi lưu và kiểm receipt. Chỉ khi thành công mới status=paused và exit3. Lỗi ghi/kiểm receipt là failed/exit2, không báo paused giả.

Ctrl+C sau khi session đã khởi tạo dùng cùng thủ tục pause: có thể giữ tới checkpoint hoàn tất gần nhất và trả3. Ctrl+C quá sớm, ngắt lần hai hoặc kill/đóng cửa sổ có thể không lưu/kiểm receipt; khi đó không nhận là pause chủ động thành công.

## Chạy từ hai cửa sổ CMD

Cả hai cửa sổ vào đúng thư mục:

```cmd
cd /d "C:\DoAn\Core\local_experiments\9th core"
```

Với stage GPU, đặt trong cửa sổ chạy **và cửa sổ dùng resume**:

```cmd
set "CUDA_VISIBLE_DEVICES=0"
```

Với create-a/verify-a CPU, dùng ở cả hai cửa sổ:

```cmd
set "CUDA_VISIBLE_DEVICES="
```

Cửa sổ1 chạy stage như [RUN_FROM_CMD](RUN_FROM_CMD.md), ví dụ:

```cmd
scripts\phase03\run_phase3.cmd validation --execute
```

Đợi có tiến trình/session; cửa sổ2 gửi yêu cầu:

```cmd
scripts\phase03\run_phase3.cmd pause --stage validation --execute
```

Chờ **cửa sổ1** kết thúc exit3 và xác nhận paused, rồi mới:

```cmd
scripts\phase03\run_phase3.cmd status
```

```cmd
scripts\phase03\run_phase3.cmd resume --stage validation --execute
```

Thay `validation` bằng `create-a`, `verify-a`, `benchmark-teacher`, `benchmark-a` hoặc `test`. Các stage khác không có pause/resume dài; không áp command này vào train Phase2. Mỗi lệnh riêng, không nối tự chạy toàn chuỗi.

Sau mỗi lệnh, kiểm riêng:

```cmd
echo %ERRORLEVEL%
```

Exit0 của stage/resume là completed; exit3 là paused đã lưu/kiểm; exit2 là lỗi/gate/writer/binding; exit130 là KeyboardInterrupt chưa có receipt hợp lệ. Windows kill có thể trả mã khác. Pause quá sớm chưa có session sẽ lỗi, không có hàng đợi tự động. Khi đang chạy, xem console/progress; không dùng notebook/status để đọc report dưới writer sống.

## Resume, crash và publication

Resume kiểm session/binding/runtime, mọi manifest/hash trong chuỗi head, cursor nguyên, danh sách unit/thứ tự và nội dung đã lưu. Từ chối đổi model/config/tokenizer/protocol/membership/code hoặc output bị sửa; không tự repin, bỏ mẫu, tính trùng hoặc dùng cache khác run. Chưa có checkpoint thì dùng lệnh stage lần đầu; đã có session thì phải dùng resume, không gọi stage thường để ghi đè.

Crash chỉ phục hồi prefix theo **head đã commit hoàn tất**. Phần tính toán/ghi file chưa được head trỏ tới có thể phải lặp; giữ orphan/pending để rà, không tự nhận chúng. Head/checkpoint thực sự hỏng thì dừng, không tự fallback sang bản cũ để che lỗi. Kill/mất điện có thể để stale `.writer`: runner không tự gỡ. Cần chủ dự án xác minh process đã chết và rà trạng thái trước thao tác phục hồi thủ công; gửi resume khi còn lock sẽ lỗi.

Khi đủ units, stage lắp output trong pending riêng, kiểm và lưu publication manifest trước rename cuối. Resume có thể hoàn tất rename hoặc dùng lại output đã công bố nếu đúng publication, không nạp model/generate lại. Không có publication tương ứng thì output cũ không được ghi đè. Output hoàn tất không phải checkpoint train.

Bản40tests cũ chưa có session/head này; pending từ bản đó không tự trở thành checkpoint resumable. Không sửa artifact/pin/bằng chứng cũ để giả tương thích. Ở mốc chuẩn bị52tests chưa có run/model thật. Sau đó chủ dự án đã tự tạo/kiểm A và có session validation cursor0; sửa loader cho trường hợp này cần audit riêng tại GENERATION_CONFIG_FIX, không phải tự nhận pending cũ.

## Benchmark khi có pause

Mỗi process nạp model, kiểm cùng hardware/runtime và warmup lại theo config trước các phép đo mới. Timer chỉ bao tokenize/H2D/generate/decode có CUDA synchronize; loại load/warmup/pause/checkpoint I/O. Phép đo bị ngắt trước commit không góp vào metric; resume đo lại nó. Không cộng thời gian hai phiên bằng mốc đồng hồ liên-process.

Mỗi row gắn phiên đo; report giữ count/thời gian từng phiên, load time riêng, peak RAM/VRAM lấy max qua các phiên đã ghi. `segmented=true` và `comparison_scope=segmented-descriptive-only` khi có nhiều phiên. Freeze cũng ghi phạm vi này nếu một bên bị tách phiên. Median/p95/token/s gộp khi đó là mô tả các phép đo được lưu, **không được gọi là một lượt liên tục hoặc bằng chứng tăng tốc sạch**. Hai model vẫn phải cùng hardware, input/protocol/method; nhiệt độ, xung, tải ngoài và việc ghi checkpoint có thể ảnh hưởng điều kiện dù tên GPU giống nhau. Không tự chạy lại/xóa bằng chứng để làm đẹp benchmark.

Chưa kiểm GPU thật, mất điện thật hoặc độ bền vật lý của filesystem. Kiểm CPU giả chứng minh luồng lưu/tiếp tục và thống kê theo hợp đồng; không chứng minh tốc độ/chất lượng A thật. [STATUS](STATUS.md) ghi kết quả mới nhất và nguồn bằng chứng riêng.

## Ngoại lệ có kiểm soát cho lỗi loader trước output0

[GENERATION_CONFIG_FIX](GENERATION_CONFIG_FIX.md) ghi audit pin ngoài cho session validation cụ thể chưa có output, giữ nguyên mọi binding ngoài code hash và ghi execution lineage mới. Không có audit thì code mismatch vẫn bị chặn; không áp dụng cho test hoặc output cũ.
