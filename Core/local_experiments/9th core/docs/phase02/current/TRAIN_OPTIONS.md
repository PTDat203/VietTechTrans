# Phương án train tham khảo trước khi chốt

> Tài liệu tham khảo các phương án trước quyết định. Recipe hiện hành đã chốt r4/alpha8,LR2e-4,1epoch,gradient checkpointing; audit/probe và baseline đã có. Theo [PREPARATION](PREPARATION.md) và [STATUS](STATUS.md) khi chạy, không dùng trạng thái dự kiến bên dưới thay kết quả hiện tại.

**Quyết định mới nhất03/12/2026:** đã chọn q/v r4/alpha8/dropout0, LR2e-4,1epoch, bật gradient checkpointing; FP16/batch1/accum8, linear/warmup0, seed42. Xem [PREPARATION](PREPARATION.md) và teacher.json. Chỉ cập nhật thông số, chưa chạy test/preflight/train, chờ chủ dự án yêu cầu kiểm. Các bảng A–D, chữ “mặc định/hiện hành” và trạng thái “chưa chọn” bên dưới mô tả mốc đề xuất r8 trước quyết định này, không phải config hiện tại và không cấp quyền thực thi. Các số thời gian/đĩa giả định vẫn không phải benchmark.

Mốc03/12/2026. Đây là đề xuất, chưa đổi recipe mặc định hoặc cấp phép chạy. Train ver1:71.791cặp=143.582mẫu hai hướng/epoch. Mặc định một LoRA chung q/v r8/alpha16/dropout0, FP16/batch1/accum8, AdamW2e-4/linear/warmup0, seed42. [Backend/giới hạn](BACKEND.md), [counts bàn giao](PREPARATION.md).

## Bốn lựa chọn

| Option | Khác mặc định | Dữ liệu/lịch/update | Length/coverage | Hợp lý và đánh đổi |
|---|---|---|---|---|
| A — thăm dò ngắn | Pause sau200update, checkpoint/resume thử; không chọn làm teacher cuối | Cùng binding/full sampler; dừng sau1.600mẫu có hướng đầu tiên, khoảng1,11%epoch; effective8; schedule vẫn2epoch | Không truncate; số pair có đủ cả hai hướng/group phải báo từ sampler, không giả là800cặp đủ hai hướng. Cần stress các mẫu dài trong preflight trước; 200bước ngẫu nhiên không chứng minh full tập vừaVRAM | Nên đi trước. Kiểm loss/VRAM/tốc độ/I/O/resume sớm; không chứng minh chất lượng hoặc full coverage. Baseline full validation riêng có thể tốn hơn đoạn train ngắn |
| B — ưu tiên giảm activation memory | Bật gradient_checkpointing=true, use_reentrant=false; giữ r8/batch1/accum8 và recipe khác | Toàn71.791cặp × tối đa2epoch; effective8,35.896update; có thể dừng/chọn epoch1 | Caps sau audit phải phủ đủ train; không cắt/bỏ câu để vừa máy. Input validation cũng không truncate | Có căn cứ giảm lưu activation bằng tính lại forward, nên thử nếu A/default sát/vượtVRAM. Chậm thêm bao nhiêu chưa đo; không bảo đảm4GB đủ và không giảm base/optimizer state |
| C — recipe hiện hành | Không thay: gradient_checkpointing=false | Toàn tập × tối đa2epoch, effective8;17.948update/epoch,35.896tổng; tail6mẫu/epoch | Full coverage nếu audit và preflight đạt; dynamic padding, không chọn512/256 chỉ vì phổ biến | Ít thay đổi nhất và có validation sau mỗi epoch. Có thể nhanh hơn B nếu đủVRAM; còn rủi ro OOM/overflow hoặc quality giảm ở một hướng/General |
| D — một epoch đầy đủ | Chốt max_epochs=1 trước run, linear cho1epoch; config bản riêng, không sửa run2epoch đang resume | Toàn tập ×1epoch; effective8;17.948update,143.582mẫu | Full coverage một lượt, cùng length policy | Tiết kiệm ngân sách và đủ so sánh trước/sau ban đầu; không khẳng định học ít tốt hơn. Nếu muốn có lựa chọn tiếp epoch2 bằng cùng schedule, dùng C rồi đánh giá epoch1 thay vì kéo dài D |

Tất cả giữ base đóng băng, một adapter hai hướng, không glossary và không test để chọn. Bật checkpointing hoặc chọn1epoch chỉ khi chủ dự án chọn config mới; hiện mặc định vẫn C với2epoch/checkpointing=false. A là kiểm khả thi, không thay kiểm worst-length hoặc baseline/final evaluation. Nếu B vẫn không vừa các câu phải giữ, dừng và báo; không tự truncate, giảm coverage, rank hoặc đổi thiết bị.

Trình tự A: audit/pin → GPU preflight riêng (2update trên16mẫu train, save/reload/resume + generation train) → baseline validation đủ →200update thăm dò có pause. Preflight không nạp validation; mẫu review validation phải được pin trước khi sinh baseline. Proof GPU/preflight thật hiện chưa có; số200không được dùng thay proof này. Nếu A đạt và giữ recipe C, có thể resume cùng run/schedule; đổi sang B/D là config/experiment khác.

## Số tính được và giả định thời gian

**Tính được:** ceil(143582/8)=17.948update/epoch;17.947nhóm đủ8 +6mẫu cuối. C/B có287.164mẫu/2epoch. A200update có1.600mẫu nếu mọi update đạt; không có skipAMP theo chính sách strict. **Chưa đo:** throughput, độ dài token, peak VRAM, kích thước checkpoint, thời gian validation/save/load. CPU/T5 nhỏ không được dùng làm throughput EnViT5.

Train thuần `T = số mẫu có hướng / throughput thực`, hoặc `số update × giây/update`. Bảng **kịch bản giả định**, không phải benchmark/cam kết:

| Khối lượng | 1mẫu/giây | 2mẫu/giây | 4mẫu/giây |
|---|---:|---:|---:|
| A:1.600mẫu | 26,7phút | 13,3phút | 6,7phút |
| D:143.582mẫu | 39,88giờ | 19,94giờ | 9,97giờ |
| C:287.164mẫu | 79,77giờ | 39,88giờ | 19,94giờ |

Với B phải đo throughput riêng; không lấy số C rồi mặc định cùng tốc độ hoặc gán phần trăm chậm tùy ý. Tổng thời gian còn có kiểm pin/load/token audit/preflight, baseline, validation từng epoch, checkpoint, review và sau này merge/test. Mỗi lượt validation đủ4.000cặp tạo8.000predictions; baseline+1epoch=16.000, baseline+2epoch=24.000; lượt kiểm merged cộng8.000nữa. `T_validation = 8000 / tốc_độ_generate_thực`; tốc độ generate khác tốc độ train. A qua lệnh train vẫn cần baseline trước, và200update chưa kết thúc epoch nên không có validation cuối epoch tự động.

## VRAM

Chưa có số VRAM EnViT5 mới cho bất kỳ option. Với P tham số LoRA và N tham số base, tham khảo cấu phần: base FP16≈2Nbyte; adapter/gradient FP32≈8Pbyte; hai Adam moments≈8Pbyte; cộng activation, logits, temporary buffers, CUDA/runtime và phần reserved. Không dùng tổng trọng số để kết luận vừa4GB. Validation/generation với beam search có peak riêng, phải đo cả train và generate.

P có thể tính từ `sum(r*(d_in+d_out))` trên các q/v thực tế; hiện chưa kiểm model snapshot nên không gánP/GB cụ thể. B giảm nhu cầu giữ activation theo cơ chế recomputation; rank/batch/optimizer vẫn như C. A chỉ ngắn hơn, không tự giảm peak nếu gặp cùng câu dài. D ít epoch hơn cũng không tự giảm peak. Không mặc định rank lớn/câu dài/train lâu hơn làm chất lượng tốt hơn.

## Đĩa/checkpoint

Gọi M=bytes gói base/tokenizer local, S=bytes một full resume checkpoint đo thật, V=predictions/logs/reports, R=artifact merged sau này. Gần đúng `disk ≥ M + K*S + 2*S + V + R + dự phòng`; haiS dành snapshot/file tạm đang công bố. Full checkpoint gồm adapter+optimizer+scaler/RNG/sampler/config, không dùng kích thước adapter thayS.

Chính sách code hiện chỉ keep_all, chưa xóa tự động. Với chu kỳ100update, thêm save đầu run/cuối epoch/sau validation, không pause/crash bổ sung: A khoảng3snapshot đến pause200; D khoảng182; C/B khoảng363. Các K này chỉ tính run chính; preflight riêng còn khoảng3snapshot với sampler nhỏ. Pause, retry validation hoặc file dở có thể tăng; S giữa các snapshot có thể khác. Đây là số theo đường code, không phải file đã tạo trên dữ liệu thật.

| K | Nếu S=10MiB | Nếu S=20MiB | Nếu S=50MiB |
|---|---:|---:|---:|
| 3 — A | 0,029GiB | 0,059GiB | 0,146GiB |
| 182 — D | 1,777GiB | 3,555GiB | 8,887GiB |
| 363 — C/B | 3,545GiB | 7,090GiB | 17,725GiB |

Các S ở bảng là **giả định minh họa**, chỉ tính phần K*S; vẫn phải cộng M/V/R/temp/dự phòng. Nếu đĩa không đủ keep_all, chốt/triển khai retention có kiểm trước run, không âm thầm xóa checkpoint hoặc đổi chu kỳ sau lỗi.

Checkpoint preflight chỉ chứa sampler16mẫu nên chưa đại diện S của full run: riêng order143.582chỉ số ở định dạng JSON hiện hành khoảng0,85MiB (tính từ số chữ số/comma), chưa gồm RNG/progress. Dùng snapshot của đoạn A trên full sampler để đo S thực và steady throughput; không dùng thời gian hai update/load lại model làm benchmark cả epoch.

## Đề xuất thứ tự và quyết định cần chốt

Đề xuất **A trước** để có số đo và kiểm phục hồi, sau khi đủ môi trường/pin/audit. Sau đó chọn C nếu headroom bộ nhớ đủ; thử B nếu activation memory là điểm nghẽn; chọn D nếu ngân sách chỉ cho một lượt đầy đủ. Chưa có căn cứ chọn “tốt nhất” trước benchmark và validation.

Trước preflight cần chọn: gói pretrained/tokenizer local và revision/provenance đúng; môi trường CUDA có PEFT/Accelerate đã pin; caps nguồn/đích sau audit với full coverage; beam/max_new_tokens và mẫu validation review; bật/tắt gradient checkpointing; ngân sách đĩa/keep_all; phạm vi thăm dò A. Không cần chọn lại data/group/glossary.

Trước train chính cần chốt thêm số epoch/schedule (C hay D), checkpoint interval/retention và kết quả preflight về loss/gradient/scaler, VRAM train+generation, throughput/độ dài đại diện, checkpoint bytes/time và pause/resume. Chỉ sau đó mới cập nhật config của phương án được chọn. Owner chưa chọn thì không mở preflight hoặc train. Tiêu chí merge/quality được chốt riêng trước merge; test vẫn đóng.
