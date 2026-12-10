# Phương pháp Phase 2 — teacher EnViT5

Teacher là model nguồn để Phase3 kế thừa trọng số; baseline là model gốc dùng làm mốc so sánh. Membership là danh sách mẫu thuộc từng tập, không chỉ số lượng. [Tra thuật ngữ](../../trinh_bay/THUAT_NGU.md).

[Nhận xét nguồn dữ liệu và giới hạn bằng chứng](COMPLETION.md#giả-thuyết-về-chênh-lệch-nguồn-dữ-liệu--chưa-xác-định-nguyên-nhân): khả năng train AI sinh khác holdout thực tế là giả thuyết chưa được kiểm soát, không phải nguyên nhân đã xác định. Chưa chạy thêm thực nghiệm; kế hoạch v2.1 vẫn dự phòng.

Xác nhận 07/12/2026: **Phase 2 đã hoàn tất về thực thi và bàn giao**. Teacher freeze2 original, test source-v2 freeze3, test đủ 8.000 output mỗi model và handoff-v2 schema3 exit0 đã được kiểm refs/hash bằng CPU/file. [Tổng kết và manifest](COMPLETION.md). Nguồn test605, không truncate/skip; train327/target55 và cap sinh391 giữ nguyên. Các lệnh dưới đây là SOP đã dùng, không yêu cầu chạy lại. Tại thời điểm nhận nguồn07/12 chưa đánh giá student; sau đó Phase3 đã tạo/kiểm/đánh giá và bàn giao local A10/10 ngày08/12. Xem [COMPLETION Phase3](../../phase03/current/COMPLETION.md). Các cờ trong manifest Phase2 giữ trạng thái lúc tạo, không sửa để phản ánh bước sau.

Ngày cập nhật: 06/12/2026. Train, validation và review/select đã hoàn tất. **Chọn merged original làm bản dùng tiếp.** Đối chiếu trước/sau merge là báo cáo chênh lệch trên validation, không gán đạt/trượt theo exact: original35/8.000output khác; merge A38/8.000 và hướng không merge là nghiên cứu phụ. [Quyết định và số liệu](MERGE_COMPARISON.md), [phương án phụ](../supplementary/README.md). Teacher freeze2, test source-v2 freeze3, test cuối và handoff-v2 đã hoàn tất; xem [tổng kết](COMPLETION.md). [Các mốc](REMAINING_STAGES.md), [CMD](RUN_FROM_CMD.md), [STATUS](STATUS.md).

## 1. Mục tiêu và phạm vi

Huấn luyện thích nghi một teacher dịch hai hướng EN→VI và VI→EN, tăng khả năng dịch nội dung IT và theo dõi chất lượng General. So sánh EnViT5 gốc với checkpoint sau train trên validation và test mới. Đây không phải huấn luyện model từ đầu hoặc khảo sát lại tất cả model dịch.

Glossary là package riêng được chuẩn bị ở phase1, đã có gói tạm và còn review nghĩa, chưa coi hoàn tất. Không đưa mục từ, translation hoặc định nghĩa vào train/input dịch. Gói dùng để tra thuật ngữ trên câu B sau khi model dịch A→B, không sửa B. Contract phase3–4 tại [GLOSSARY](GLOSSARY.md). Phase2 chấm chất lượng dịch trên B nguyên bản, độc lập với tra cứu.

Student v1 chỉ là nguồn tham khảo phương pháp, cấu hình và phần cứng. Không lấy checkpoint đã thích nghi, dataset, predictions hoặc kết quả cũ làm đầu vào/kết quả của9th. Teacher khởi tạo từ checkpoint pretrained gốc được pin rõ.

## 2. Đầu vào và vai trò dữ liệu

Đọc dataset finalized/export của chính9th và manifest/hash đã khóa, không dùng raw hoặc trial. Số lượng từng split/group lấy từ artifact thực tế; không suy từ template config.

Dataset ver1 đã bàn giao:71.791train,4.000validation,4.000test. Kiểm integrity toàn gói là thao tác bàn giao riêng; reader train/preflight/audit token không tự mở test. Giữ nguyên records/evidence và membership Phase1, không clean/split lại.

- Train: cập nhật trọng số, audit token và preflight trên phần train.
- Validation: đánh giá model gốc/checkpoint, xem lỗi và lựa chọn teacher. Không dùng làm nhãn học.
- Test: chỉ đánh giá báo cáo sau khi teacher và điều kiện chạy đã khóa; không dùng chọn epoch, learning rate hoặc cách tích hợp glossary.

General là một phần của train mới, không gọi là tập ngoài miền như thiết kế Student v1. Shuffle các cặp thuộc ba group có trong split, không thêm trọng số group hoặc một giai đoạn train riêng chỉ IT trong thiết kế khởi đầu.

Một membership gốc cho hai hướng. Trước chạy phải kiểm counts thực tế, quyền, unique/disjoint, checksum và định dạng mà không đổi các record/split. Log chỉ ghi IDs/hash cần thiết; không đưa holdout vào nguồn sinh hoặc sửa glossary từ validation/test.

## 3. Model và biểu diễn hai hướng

Model là `VietAI/envit5-translation`, cùng tokenizer của checkpoint. Model card chính thức hỗ trợ hai hướng và tiền tố nguồn `en:`/`vi:`: [VietAI](https://huggingface.co/VietAI/envit5-translation).

Pin model/tokenizer revision và hash thực tế trước train; không dùng ref `main` trôi nổi trong hồ sơ run. Revision `840bc88104d5a4277af740eaedb024df8c3093e7` là mốc đã dùng ở Student v1 để tham khảo xác minh, không thay thế việc kiểm checkpoint gốc của run9th.

| Hướng | Input model | Nhãn học |
|---|---|---|
| EN→VI | `en: <câu EN>` | `vi: <câu VI>` |
| VI→EN | `vi: <câu VI>` | `en: <câu EN>` |

Mỗi cặp tạo hai mẫu có hướng; số mẫu mỗi epoch được tính từ số cặp train thực tế, không tạo thêm cặp gốc. Hai hướng được trộn với tỷ lệ1:1, giữ nguồn pair_id/group/direction để audit. Dùng một checkpoint chung cho cả hai hướng; không chọn epoch1 cho một hướng và epoch2 cho hướng còn lại rồi vẫn gọi là một teacher.

Input/labels do adapter dữ liệu tạo trong bộ nhớ; không sửa bytes câu hoặc file phase1. Giữ đầy đủ language-control prefix trong nhãn học. Khi chấm điểm, chỉ bỏ đúng prefix ngôn ngữ đầu ra đã quy định; không hậu sửa nội dung để tăng điểm.

Mục tiêu train là dự đoán chuỗi đích từ câu nguồn bằng loss seq2seq chuẩn, bỏ qua padding của labels. Chưa thêm loss thuật ngữ, tác vụ viết định nghĩa hoặc nhãn do teacher sinh.

## 4. Phương pháp thích nghi và cấu hình khởi đầu

Chọn **LoRA** cho phương án triển khai đầu trên RTX3050Ti Laptop4GB. Khởi tạo đúng EnViT5 pretrained, đóng băng trọng số base và gắn **một adapter LoRA chung cho cả hai hướng**. Chỉ tham số LoRA được optimizer cập nhật; base vẫn tham gia tính toán để model dịch. Trước train phải kiểm các tham số trainable đúng phạm vi LoRA: [PEFT LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora).

Một adapter chung giúp quản lý/bàn giao một teacher hai hướng; chưa có bằng chứng tốt hơn hai adapter riêng hoặc giảm một nửa thời gian. Train chung hai hướng không gọi là merge. Merge là bước sau train, cộng điều chỉnh LoRA đã học vào trọng số base (`W_merged = W_base + (alpha/r)BA` với LoRA chuẩn), tạo teacher đầy đủ không cần nạp adapter riêng. Merge không phải train thêm, không tự tăng chất lượng và không giảm kiến trúc: [PEFT checkpoint/merge](https://huggingface.co/docs/peft/main/en/developer_guides/checkpoint#merge-the-weights). File adapter nhỏ cũng không phải model đã thu nhỏ kiến trúc.

Đối chiếu Student v1: đường đánh giá phase2 dùng `PeftModel.from_pretrained(base_model, checkpoint_path)` trong [baseline.py](../../../../../src/core_mt/baseline.py); teacher inference phase3 cũng nạp base + adapter trong [run_phase03_teacher_targets.py](../../../../../tools/run_phase03_teacher_targets.py). Hai đường này chưa merge teacher. Phase3 Student v1 sinh nhãn cho MarianMT; 9th không áp lại cơ chế đó. Không mô tả merge là bước đã làm ở Student v1.

[Preflight Student v1](../../../../../docs/phase_02/lora_hardware_feasibility.md) ghi full FT FP16/AdamW batch1 khoảng 5,75–5,76 GiB reserved, vượt 4 GiB; LoRA FP16/accumulation8 khoảng 3,59–3,62 GiB. Đây là phép đo cũ, không phải VRAM của dataset9th hoặc bằng chứng full FT bất khả thi với mọi optimizer. Full FT/Adafactor/checkpointing chỉ là phương án nghiên cứu khác, chưa mở trong run đã khai báo và không được tự fallback khi lỗi.

| Tham số | Cấu hình khởi đầu để kiểm trước run |
|---|---|
| Teacher | Một EnViT5, hai hướng |
| Method | LoRA, task_type=`SEQ_2_SEQ_LM`, bias=`none` |
| Target modules | `q`, `v` |
| Rank / alpha / dropout | 4 / 8 / 0; chủ dự án chốt thay recipe tham chiếu r8/alpha16 |
| Gradient checkpointing | Bật, use_reentrant=false; use_cache=false |
| Precision | FP16 mixed precision |
| Micro-batch / accumulation | 1 / 8, effective batch8 trên một GPU |
| Learning rate | `2e-4` |
| Optimizer / scheduler | AdamW / linear |
| Warmup ratio | 0, tham khảo run cũ; chưa có bằng chứng là tối ưu |
| Seed / data seed | 42 / 42 |
| Trần train | 1epoch; lịch linear cho1epoch ngay từ đầu |
| Đánh giá checkpoint | Sau mỗi epoch đã hoàn tất |
| Padding | Theo batch, label padding=`-100` |
| Data loading ban đầu | Một tiến trình, không worker/prefetch riêng làm khó phục hồi vị trí |
| Lưu phục hồi | Mỗi100optimizer update thành công, cuối epoch và khi pause an toàn; chi tiết [OPERATIONS](OPERATIONS.md) |

LR2e-4 và một số tham số dùng Student v1 làm tham chiếu; r4/alpha8 và gradient checkpointing là lựa chọn đã chốt cho9th. Run thật đã hoàn tất một epoch; metric tổng validation giảm so base, không nhận model tốt hơn base. Thay method/rank/batch/LR/precision/scheduler/dữ liệu phải tạo cấu hình/run phù hợp, không giả thành resume cùng run. Không tự tìm hàng loạt cấu hình khi validation không đạt.

Lập scheduler cho1epoch ngay từ đầu; số optimizer update được tính từ dữ liệu thực tế và effective batch. Theo counts đã bàn giao, kế hoạch là17.948update/143.582mẫu có hướng, có một update cuối6mẫu. Không train một epoch đến LR=0 rồi tăng số epoch để gọi là tiếp tục cùng lịch cũ. Resume chỉ tiếp tục phần còn lại của run1epoch; muốn mở thêm epoch phải có quyết định experiment/lịch học riêng.

## 5. Audit token và preflight

Trước train chính:

1. Kiểm bản dữ liệu/manifest và tokenizer đã pin; thống kê source/target token theo group/hướng, phân vị và cực đại, kể cả prefix/EOS. Không đổi dữ liệu hoặc bỏ cặp dài để làm vừa GPU.
2. Chốt chính sách độ dài source/target và sinh bản dịch từ audit. Không suy giới hạn input512 từ `generate(max_length=512)` trong ví dụ model card; không bật truncation mặc định.
3. Dùng các cặp train dài để kiểm forward/backward/optimizer update và kiểm đủ một chu kỳ accumulation. Chạy trong scope preflight riêng, không lưu thành checkpoint teacher hoặc tính là epoch chính.
4. Dùng mẫu train đại diện độ dài/ba group/hai hướng để đo tốc độ sau warmup. Không lấy toàn câu dài nhất làm tốc độ trung bình; không suy đủ VRAM chỉ từ batch ngắn.
5. Kiểm loss/gradient hữu hạn, scaler, VRAM allocated/reserved, RAM, dung lượng checkpoint và khả năng ghi/đọc lại. Không dựa vào shared GPU memory để tuyên bố chạy vừa VRAM.

Nếu không chạy vừa hoặc gặp lỗi: dừng và báo cấu hình/IDs/độ dài; chưa mở train chính. Không tự cắt câu, giảm dữ liệu, đổi optimizer/precision hoặc chuyển CPU để giữ job chạy. Quyết định sửa phương án được ghi riêng rồi kiểm lại trước một run phù hợp.

## 6. Theo dõi, dừng lỗi và pause/resume

Ba chức năng vận hành đã có trên runner chung, kiểm CPU/fault injection và probe GPU giới hạn; pause/resume qua process riêng đã đối chiếu với lượt liên tục. Baseline CMD hoàn tất không thay full train. [OPERATIONS](OPERATIONS.md), [BACKEND](BACKEND.md).

Chỉ mở train chính khi đã triển khai và kiểm chứng đủ cả ba: theo dõi tiến trình trực tiếp, dừng khi phát hiện lỗi, pause/resume không phải train lại từ đầu. Không dùng cờ config hoặc kết quả kiểm metadata để thay bằng chứng chạy chức năng.

Người chạy phải nhìn được tiến trình trực tiếp; lỗi dữ liệu, non-finite, OOM hoặc lỗi checkpoint dừng an toàn; pause chủ động lưu đầy đủ tại ranh giới optimizer update; resume đọc trạng thái đã kiểm, không khởi tạo optimizer hoặc chạy lại từ epoch0. Crash/mất điện phục hồi từ checkpoint hợp lệ gần nhất nên vẫn có thể lặp phần tính toán sau lần lưu đó; không hứa không mất một bước trong mọi kiểu sự cố.

Ngoại lệ có kiểm soát đã chốt05/12: gradient overflow do AMP được scaler skip/giảm scale thì replay nguyên accumulation, không bỏ mẫu/tăng counter/scheduler. Tối đa4replay/update và scale>=1, giữ budget qua pause/resume; ngoài điều kiện đó vẫn dừng. LR2e-4/1epoch/r4-alpha8/FP16/batch1-accum8/gradient checkpointing không đổi. [Contract và bằng chứng theo mốc](OPERATIONS.md#phục-hồi-gradient-overflow-amp-replay-v1). Lượt sửa05/12 chỉ kiểm CPU; sau đó người dùng đã tiếp tục run thật và hoàn tất train/validation, không coi proof GPU trước sửa là proof cho policy replay mới.

## 7. Đánh giá, lựa chọn và khóa teacher

### Validation

Trước train, đánh giá EnViT5 gốc trên4.000validation theo cả hai hướng. Sau mỗi epoch, đánh giá cùng membership/cách chạy: mỗi checkpoint có8.000bản dịch. Lọc output theo group để chấm; không cần dịch lại toàn validation cho mỗi group.

Theo cấu hình đã chốt, so sánh model gốc với checkpoint cuối epoch1. Chỉ thêm epoch2 nếu có quyết định experiment mới, không tự mở từ kết quả validation. Giữ cố định decoding và chính sách độ dài/normalization; luôn chấm B nguyên bản. Validation có thể dùng chọn checkpoint; loss train giảm không đủ để chọn teacher.

Quyết định04/12/2026 sau baseline v1 dừng: giữ max_new_tokens391, greedy1/do_samplefalse/use_cachefalse và dùng evaluation.cap_hit_policy=record_and_score. Mẫu chạm trần vẫn giữ nguyên output thực, gắn cap_hit/eos_found/generated_tokens và được tính cùng tất cả mẫu trong metric; không thêm EOS, sửa output, bỏ mẫu hoặc retry từng câu. Báo số/IDs cap-hit và thiếu EOS theo hướng/group cùng metric; output có cờ không được mô tả là bản dịch hoàn tất. Áp dụng đúng cùng policy cho baseline và validation checkpoint/merged. Lỗi dữ liệu, OOM, non-finite khi train, I/O hoặc sinh dừng dưới cap mà chưa EOS vẫn phải dừng. Config lịch sử thiếu khóa policy giữ stop, không sửa bằng chứng v1. Protocol v2 pin riêng trước chạy lại, không dùng số liệu của lượt dở làm baseline hoàn tất.

Metric chính là chrF++, bổ sung SacreBLEU. Cấu hình tham khảo Student v1: chrF++ beta2/word_order2; BLEU tokenize=`none`, lowercase=false, effective_order=false; record phiên bản/signature thật trước khi chạy và giữ cùng cấu hình cho hai model. Chấm theo corpus, tổng từng hướng và riêng ba group; không lấy trung bình điểm hai hướng hoặc tạo weighted score. Nền tảng metric: [SacreBLEU](https://github.com/mjpost/sacrebleu).

Mẫu review validation được chọn và ghi IDs trước khi xem predictions, có đủ ba group và dùng lại cho mọi checkpoint/hai hướng. Người review ghi lỗi dịch, lỗi thuật ngữ, thiếu/thêm nội dung hoặc hỏng literal. Không lấy test hoặc kết quả AI tự chấm làm cách thay thế review đã khai báo.

Ưu tiên chất lượng IT communication/technical ở cả hai hướng, đồng thời báo General. Nếu checkpoint sau cải thiện IT nhưng giảm General hoặc giảm một hướng, đọc lỗi và ghi đánh đổi; không có ngưỡng chất lượng tự đặt hoặc phép chọn tự động che các ô giảm. Cấu hình hiện chỉ có epoch1; không tự thêm epoch2 để tìm điểm tốt hơn. Nếu adaptation không có lợi đủ căn cứ, giữ baseline làm mốc tham chiếu và ghi chưa chọn được teacher thích nghi; không tạo quyết định merge/freeze giả hoặc mặc định checkpoint mới nhất là teacher tốt nhất.

### Chọn adapter, merge, kiểm và khóa trước test

Sau review validation chọn **một checkpoint adapter chung**, ghi lý do và giữ nguyên checkpoint phục hồi train. Nếu dừng ở epoch1 vẫn được chọn checkpoint này, không bắt buộc hoàn tất epoch2. Trình tự bắt buộc:

1. Nạp đúng base revision/tokenizer và adapter đã chọn, kiểm binding/precision; không dùng adapter mới nhất thay adapter đã chọn.
2. Merge LoRA vào base, xuất teacher đầy đủ và tokenizer, lưu vào artifact riêng. Không ghi đè base hoặc checkpoint phục hồi.
3. Nạp lại teacher merged đã lưu bằng đường model độc lập, không dựa vào adapter/cache đang sống trong bộ nhớ để giả là đã nạp thành công.
4. Đối chiếu toàn bộ output/cờ generation và metric validation giữa base+adapter đã chọn với teacher merged nạp lại, giữ cùng dataset/tokenizer/preprocessing/decoding/metric. Báo số/tỷ lệ output khác, IDs theo hướng/group, thay đổi cờ và metric sau−trước. Không gán đạt/trượt hoặc yêu cầu output giống hệt; không sửa output hoặc cấu hình để làm giảm sai khác. Integrity, hash/binding và đủ coverage vẫn bắt buộc.
5. Sau khi công bố báo cáo chênh lệch đầy đủ và xác minh đúng snapshot được chọn, khóa artifact/hash teacher **merged**, tokenizer, base/adapter provenance, inference/metric config và evidence lựa chọn/đối chiếu. Glossary không tham gia sinh/chấm B; ref package là bàn giao tra cứu riêng khi đã có. Bước CPU `prepare-release` xác minh quyết định original và tạo báo cáo chênh lệch có pin/hash; sau đó mới freeze schema2. Không sửa accepted trong report cũ. Run thật đã hoàn tất prepare-release, teacher freeze2 và test source-v2 freeze3; test-v2 đủ hai model và handoff-v2 schema3 đã công bố. [Manifest và kết quả](COMPLETION.md).

Quyết định mới ngày06/12/2026 tại [MERGE_COMPARISON](MERGE_COMPARISON.md) thay tiêu chí exact ngày04/12: báo mức khác nhau, không success/fail do khác output/metric và không đặt tolerance thay thế. Report/log/JSON cũ giữ nguyên flags dưới tiêu chí cũ. Ba chức năng vận hành trước train và kiểm integrity vẫn độc lập, không bị bỏ.

Sau khi khóa mới chạy 4.000 test cho cả model gốc và teacher merged đã khóa, mỗi model hai hướng. Đây là so sánh trước/sau train theo phiên bản model; không có nghĩa phải chạy test của model gốc trước ngày train. Test không chạy mỗi epoch, không dùng chọn lại adapter, quyết định sửa merge hoặc cấu hình. Báo cáo kết quả tốt/xấu và giới hạn; không mở lại lựa chọn theo test.

| Phiên bản | Validation | Test |
|---|---|---|
| EnViT5 gốc | Mốc trước train | Chạy sau khi teacher khóa |
| Checkpoint theo epoch | Dùng lựa chọn | Không chạy tất cả checkpoint |
| Base + adapter đã chọn | Evidence lựa chọn và đối chiếu merge | Không dùng thay artifact merged để báo kết quả cuối |
| Teacher merged đã nạp lại/kiểm/khóa | Kiểm merge trước khi khóa | Báo cáo cuối đối chiếu model gốc |

### Glossary trong đánh giá

Đối chiếu chính model gốc/adapted dùng câu nguồn thông thường và B nguyên bản; glossary không nằm trong train, input hoặc decoding. Không cần một lượt dịch bật/tắt glossary để chứng minh train tốt hơn: chức năng đã chốt chỉ bổ sung tra cứu sau B, nên không được thay đổi metric dịch.

Ở phase3–4, kiểm riêng package có thật sự được truy vấn, khớp đúng term/vị trí, trả đúng translation/definitions và hiển thị thông tin trong khi giữ nguyên B. Tìm thấy một term không chứng minh model đã dịch đúng. Không cập nhật glossary hoặc chọn cơ chế khớp bằng test. Chi tiết và giới hạn nhiều nghĩa tại [GLOSSARY](GLOSSARY.md).

## 8. Đầu ra bàn giao

Thời gian và tốc độ chỉ ghi theo phép đo thực tế của run; không ngoại suy từ số lượng dữ liệu chưa có.

Đầu ra cần có: experiment record và snapshot cấu hình/môi trường; dữ liệu/ref/hash; checkpoint phục hồi đầy đủ; logs/evidence validation và review; quyết định teacher; báo cáo test sau khóa; tokenizer/runtime settings và bản glossary đã pin nếu tích hợp.

Bàn giao phase3 đúng teacher merged đã kiểm/khóa và dùng khi test, kèm tokenizer/provenance/config/evidence; không merge một bản khác sau test rồi coi đó là artifact đã được chấm. Không dùng bản merged chỉ chứa trọng số thay checkpoint phục hồi optimizer. Phase3 giảm cấu trúc trong cùng họ T5 encoder–decoder, giữ các kích thước/tensor cần kế thừa tương thích; các tensor teacher merged đã chứa điều chỉnh LoRA. Không tạo nhãn/bản dịch teacher để train student. Ứng viên đầu đã chốt [A10/10](../../phase03/current/CANDIDATE_A.md), cùng mapping nguồn `[0,1,2,4,5,6,7,9,10,11]` cho encoder và decoder. Chưa thực nghiệm/model nhỏ thật hoặc xác minh chất lượng student; không thêm huấn luyện phục hồi trong phạm vi đã chốt và không cam kết giữ nguyên chất lượng. Xem [PIPELINE](../../PIPELINE.md).
