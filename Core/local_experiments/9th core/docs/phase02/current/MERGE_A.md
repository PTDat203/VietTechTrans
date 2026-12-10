# Merge A — chuyển thành phương án nghiên cứu phụ

Cập nhật06/12/2026. Chủ dự án đã chọn **merged original** để dùng tiếp. A đã xuất snapshot và đối chiếu đủ8.000output thật, có38output khác trước merge; không còn là chỉ mới kiểm CPU. A không phải nhánh triển khai chính.

Toàn bộ giải thích, kết quả, giới hạn và đường evidence A được trình bày tại [phương án phụ MERGE_A](../supplementary/MERGE_A.md). Base + LoRA không merge được lưu [riêng](../supplementary/BASE_LORA_UNMERGED.md). [Danh mục nghiên cứu phụ](../supplementary/README.md).

[Quyết định đối chiếu hiện hành](MERGE_COMPARISON.md) bỏ kết luận đạt/trượt theo exact và báo mức khác nhau. Giữ nguyên JSON/log cũ ghi accepted=false/MERGE_MISMATCH. Code/gate hiện chỉ release original theo quyết định chủ dự án; prepare-release/freeze/test/handoff nhánh A bị chặn. Không chạy lại A để đổi nhãn, không dùng action-a thay original; chưa chạy GPU hoặc mở tập test cuối.

Bản hướng dẫn CMD A trước quyết định mới được giữ trong [snapshot tài liệu](../../../artifacts/phase02/merge-comparison-policy-20261206-001/docs-before/docs/phase02/current/MERGE_A.md). Snapshot đó là lịch sử, không phải hướng dẫn vận hành hiện hành.
