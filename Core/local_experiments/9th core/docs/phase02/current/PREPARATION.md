# Đầu vào và thông số đã chuẩn bị

## Dữ liệu và số bước

| Split | Số cặp | Vai trò |
|---|---:|---|
| Train | 71.791 | Học LoRA; audit/probe dùng train |
| Validation | 4.000 | Baseline, chọn checkpoint và kiểm merge |
| Test | 4.000 | Chỉ đánh giá sau freeze |

Train gồm 23.813 General, 23.997 IT communication, 23.981 IT technical. Mỗi cặp có hai hướng nên một epoch gồm **143.582 mẫu**, batch vật lý 1, cộng gradient 8 mẫu/update. `ceil(143582/8)=17.948 update`: 17.947 nhóm đủ 8 và nhóm cuối 6; không bỏ phần dư hoặc nhân 8 epoch.

## Recipe đang dùng

| Thành phần | Giá trị |
|---|---|
| Base | VietAI/envit5-translation pretrained gốc |
| Revision model/tokenizer | 840bc88104d5a4277af740eaedb024df8c3093e7 |
| LoRA | Một adapter chung hai hướng; q/v; r4, alpha8, dropout0, bias none |
| Base weights | Đóng băng khi train; vẫn tham gia forward/backward |
| Optimizer | AdamW, LR0.0002, betas0.9/0.999, eps1e-8, weight decay0 |
| Scheduler | Linear, warmup0 |
| Epoch/batch/accumulation | 1 / 1 / 8 |
| Precision/bộ nhớ | FP16, gradient checkpointing use_reentrant=false |
| Seed/data seed | 42 / 42 |
| Độ dài train/validation | Nguồn327; nhãn train55; không truncate |
| Độ dài test source-v2 | Nguồn605; không truncate/skip, áp dụng cùng hai model; cap sinh391 giữ nguyên |
| Sinh validation/test | Greedy, num_beams1, do_sample=false, max_new_tokens391, use_cache=false |
| Cap-hit | record_and_score: giữ output/cờ và tính đủ mọi mẫu |
| Review | 30 cặp / 60 mẫu có hướng, 10 cặp mỗi group, IDs đã pin |
| Checkpoint/log | Lưu mỗi100 update và các mốc pause/epoch/validation; log summary mỗi10 update |
| Đĩa/retention | Mức trống tối thiểu8 GiB; keep_all; kiểm lại trước checkpoint |

Profile thao tác tay [manual-run.json](../../../configs/phase02/manual-run.json) gom run-id, ref/hash config, audit và GPU proof đã có. Không sửa config pinned đã dùng cho baseline. Config mặc định vẫn false; mọi lệnh thực thi cần --execute do wrapper truyền khi bạn chủ động gọi một bước.

Baseline đã xong trong run `r4-teacher-cmd-20261204-001`; train dùng cùng workspace. `ready` xác minh các file/hash/baseline và đĩa mà không hỏi GPU hoặc mở test; run đã training_completed/counters đủ thì next_action=null, không đề xuất resume hoặc tự chuyển Phase3. Nếu thay môi trường/GPU/model/config, không tái dùng proof cũ để giả hợp lệ; backend kiểm lại pin khi thực thi.

Chưa có phép đo đại diện cho tốc độ toàn epoch hoặc dung lượng mọi checkpoint với sampler đầy đủ. Số probe không dùng để hứa thời gian chạy. [Hướng dẫn CMD](RUN_FROM_CMD.md), [mốc còn lại](REMAINING_STAGES.md).
