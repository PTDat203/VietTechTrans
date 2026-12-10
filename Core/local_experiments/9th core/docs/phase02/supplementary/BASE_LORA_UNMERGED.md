# Phương án phụ — giữ base + LoRA riêng

Ngày 06/12/2026. Chỉ phân tích, **không phải phương án đang chọn**. Nhánh chính dùng teacher merged original theo [quyết định hiện hành](../current/MERGE_COMPARISON.md). Chưa sửa loader/handoff/Phase3 để hỗ trợ hướng không merge, chưa benchmark hoặc chạy GPU cho phương án này.

## Cơ chế và khả năng kế thừa

Với LoRA chuẩn, một lớp chưa merge tính `Wx + (alpha/r)B(Ax)`; merge tạo `W_merged = W + (alpha/r)BA` trước khi chạy. Hai biểu thức tương đương trong số học lý tưởng; phép làm tròn và thứ tự thực thi thực tế có thể khác. Không merge tránh phép cộng vào trọng số lúc export nhưng không tự bảo đảm các lần chạy hoặc model sau giảm lớp cho cùng output.

Phase3 có thể tạo base T5 nhỏ 10 encoder/10 decoder và gắn adapter nhỏ tương ứng. Mapping đã chốt `[0,1,2,4,5,6,7,9,10,11]` áp dụng độc lập cho hai stack: mỗi block đích lấy base và các tensor A/B q/v từ cùng block nguồn, gồm self-attention và cross-attention của decoder. Giữ r4/alpha8/dropout0, scaling và dtype; base F16/F32 từng tensor như nguồn, adapter FP32. Embedding/lm_head/layer norm/bias giữ theo contract T5. Ví dụ block đích3 lấy block nguồn4 thì cả base lẫn A/B đều lấy từ nguồn4.

Không cần sinh bản dịch teacher làm nhãn hoặc train lại để thực hiện phép chép. Tuy nhiên, bỏ block nguồn3/8 đồng thời bỏ base và adapter của chúng. Chỉ kế thừa nguyên tensor của phần được giữ, không bảo toàn toàn bộ tri thức/chất lượng teacher. Chỉ chép base mà quên A/B sẽ mất phần điều chỉnh LoRA ở các lớp giữ lại.

Phải thực sự tạo base 10/10; giữ nguyên base12/12 và chỉ bớt adapter không đạt mục tiêu giảm số block. Adapter đích phải liên kết đúng base nhỏ, không để loader tự nạp lại pretrained12/12 theo đường base cũ.

## So sánh với merge

| Nội dung | Teacher/model nhỏ đã merge | Base nhỏ + LoRA riêng |
|---|---|---|
| Phần đã học | Đã cộng vào W | Giữ trong A/B riêng |
| Đường tính khi dịch | Không còn nhánh LoRA riêng | Thêm hai phép chiếu thấp hạng, scaling/cộng và có thể chuyển dtype |
| Đóng gói | Model/tokenizer độc lập | Base nhỏ + adapter/config/tokenizer đúng cặp và phiên bản |
| Đổi adapter | Cần giữ nguồn base/adapter riêng | Thuận tiện hơn |
| Kiểm kế thừa | Tensor đã gộp | Cả base và A/B theo mapping |
| Khả năng thu nhỏ 10/10 | Có | Có nếu triển khai thêm đường chép adapter |

Trên cùng kiến trúc/dtype/điều kiện sinh, merge bỏ công việc của nhánh LoRA nên có lợi về lượng tính toán. Không có phép đo RTX3050Ti4GB để khẳng định nhanh hơn bao nhiêu giây/phần trăm hoặc bảo đảm merge nhanh hơn trong mọi chế độ runtime. Phải đo cùng batch, độ dài, decoding/cache, warmup và thiết bị; báo latency, tokens/s, RAM/VRAM riêng. Dung lượng adapter nhỏ không đồng nghĩa chi phí thời gian bằng không.

Phép tính cấu trúc, không phải số đo: base12/12 có72ma trận q/v gắn LoRA; base10/10 có60. Với q/v768×768 và r4, mỗi adapter lớp có4×(768+768)=6.144tham số; tổng adapter đích368.640tham số FP32, payload1.40625MiB. Chưa gồm metadata, activation, allocator hoặc overhead PEFT; không dùng con số này làm tổng VRAM.

## Công việc nếu nghiên cứu tiếp

1. Contract teacher gồm base revision/hash, adapter checkpoint/config/hash, tokenizer và precision runtime. Kiểm nạp lại đầy đủ trước freeze/test; không dùng adapter đơn lẻ thay full checkpoint resume.
2. Bổ sung đường kế thừa base và A/B, đổi index theo mapping, kiểm đầy đủ q/v/self/cross và các tensor ngoài adapter. Tái dùng quy tắc mapping/shape/dtype/alias của Phase3 nhưng không bỏ validator chỉ vì PEFT không được hỗ trợ.
3. Kiểm CPU fixture identity12/12, chuyển10/10, lỗi thiếu/sai adapter, dtype/scaling, save/reload và liên kết base nhỏ. Sau đó mới xin phạm vi thực nghiệm thật để đo chất lượng/tài nguyên.

Code hiện tại [validate_cpu_t5](../../../src/core9/phase03/transfer.py:72) chỉ nhận T5 thuần và từ chối PEFT/LoRA chưa merge; chưa thể dùng ngay phương án này bằng cách thay đường dẫn đầu vào. Không áp yêu cầu output giống teacher12/12 cho model10/10; kiểm đúng tensor là một việc, chất lượng sau giảm lớp là việc khác.

Student v1 là tham khảo cách nạp teacher base + adapter trong [evaluation](../../../../../src/core_mt/baseline.py:101) và [teacher inference](../../../../../tools/run_phase03_teacher_targets.py:251). Student v1 dùng bản dịch teacher làm nhãn cho MarianMT, không phải bằng chứng đã thu nhỏ T5 và chép LoRA theo phương án trên. 9th không kế thừa cơ chế nhãn đó.

Nguồn kỹ thuật local: [loader 9th](../../../src/core9/phase02/local_model.py:124), [mapping Phase3](../../phase03/current/CANDIDATE_A.md), PEFT0.18.1 `peft/tuners/lora/layer.py` nhánh Linear.forward và get_delta_weight. Glossary không tham gia phép chuyển hoặc sinh bản dịch, vẫn là package tra B sau dịch.
