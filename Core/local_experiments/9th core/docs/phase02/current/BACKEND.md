# Backend teacher và các bước sau train

Hiện trạng ngày08/12/2026: Phase2 đã hoàn tất thực thi và bàn giao teacher merged ORIGINAL; Phase3 cũng đã hoàn tất tạo/kiểm/đánh giá, freeze/test và bàn giao local A10/10 (`portable=false`). [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi trạng thái hiện hành sau mốc bàn giao nguồn07/12 bên dưới. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Các lệnh trong trang giữ làm SOP đã dùng, không yêu cầu chạy lại.

**Mốc lịch sử ngày07/12/2026, tại lúc bàn giao nguồn Phase2 và trước thực thi Phase3:**

Xác nhận 07/12/2026: **Phase 2 đã hoàn tất về thực thi và bàn giao**. Teacher freeze2 original, test source-v2 freeze3, test đủ 8.000 output mỗi model và handoff-v2 schema3 exit0 đã được kiểm refs/hash bằng CPU/file. [Tổng kết và manifest](COMPLETION.md). Nguồn test605, không truncate/skip; train327/target55 và cap sinh391 giữ nguyên. Các lệnh dưới đây là SOP đã dùng, không yêu cầu chạy lại. Chưa thực nghiệm Phase 3 hoặc xác minh chất lượng student.

Backend nối reader → tokenizer → EnViT5 pretrained + LoRA → runner → validation. Các bước release nằm trong completion.py. Nhánh merge A dùng merge_export.py và đường release/evaluation riêng; selection/checkpoint không đổi. [Contract và lệnh A](MERGE_A.md). Xem [lệnh chạy](RUN_FROM_CMD.md), [triển khai](IMPLEMENTATION.md), [quy trình](WORKFLOW.md).

Train chỉ tối ưu LoRA. AdamW/scheduler/scaler và RNG CPU/CUDA được lưu cùng adapter/config/sampler/progress. Policy `amp-replay-v1` ngày05/12 cho phép AMP skip vì gradient overflow rồi giảm scale và replay nguyên accumulation, không tăng optimizer counter/scheduler hoặc bỏ mẫu. Khôi phục RNG và model buffers trước replay; policy/counters/scale/IDs và rollback được ghi rõ, không đổi recipe/pin cũ. Tối đa4replay cho một update, scale mới>=1; budget giữ qua checkpoint pause/resume. Loss/weights/state không hữu hạn, skip không giải thích được bằng overflow, lỗi dữ liệu/I/O/OOM và overflow dai dẳng vẫn dừng. Phần accumulation cuối dùng đúng số mẫu còn lại, không bỏ tail. Gradient checkpointing dùng use_reentrant=false. [Contract overflow](OPERATIONS.md#phục-hồi-gradient-overflow-amp-replay-v1).

Validation dùng eval/inference_mode, giữ và khôi phục mode/RNG quanh callback để việc chấm không đổi chuỗi RNG train. Sau epoch, runner công bố checkpoint trước validation và checkpoint chứa evidence validation sau đó. Selection bám checkpoint ghi trong identity report; latest có thể là bản snapshot trạng thái mới hơn của cùng weights.

Generation giữ nguyên text/cờ cap_hit/eos_found/generated_tokens. Với policy record_and_score, chạm391 vẫn lưu và tính metric đầy đủ, báo IDs theo hướng/group. Thiếu EOS dưới cap, OOM, non-finite, binding hoặc I/O lỗi thì dừng. Probe generate_sample vẫn strict cap; không đổi bằng chứng cũ.

Review dựa trên validation cố định, đủ hai hướng và từng group; không tự chọn theo điểm tổng. Nhánh chính đã chọn merged original, dùng adapter đúng hash và merge chuẩn PEFT, lưu/nạp độc lập. Chính sách tài liệu hiện hành báo chênh lệch predictions/flags/metric, không gán đạt/trượt do exact. `prepare-release` chỉ đọc evidence validation đã có, xác minh quyết định original rồi công bố báo cáo chênh lệch mới. Compare_exact chỉ kiểm format legacy, không là gate chất lượng. Freeze schema2/reader/handoff dùng quyết định và báo cáo có pin/hash; A không được release. [Quyết định](MERGE_COMPARISON.md).

Freeze xác minh file/hash model/tokenizer/config và toàn bộ chuỗi lựa chọn/kiểm merge. Test reader chỉ mở sau verifier thật, không tin một JSON accepted đơn lẻ. Test lần lượt baseline và merged trong cùng run/config; kết quả không quay lại select. Handoff chứa ref/hash/config/evidence; không sinh teacher labels cho phase 3.

Đã hoàn tất train và validation thật; original và A đều có snapshot/validation8.000output. Chủ dự án chọn original, đưa A và base+LoRA riêng vào [nghiên cứu phụ](../supplementary/README.md). Chuỗi release đã vận hành: prepare-release/teacher freeze2, test source-v2 freeze3, test và handoff-v2 schema3 hoàn tất. Bộ kiểm CPU nhỏ không chứng minh chất lượng sau thu nhỏ hoặc tốc độ thật.

Lịch sử05/12: train dừng ở lần thử update4745 và checkpoint4700 giữ nguyên; sửa overflow lúc đó chỉ kiểm CPU. Run đã được người dùng tiếp tục và hoàn tất sau mốc này. Proof GPU cũ thuộc policy strict trước sửa, không giả là bằng chứng đã kiểm nhánh replay mới.
