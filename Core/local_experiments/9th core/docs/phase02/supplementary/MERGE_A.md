# Phương án phụ — merge A

Ngày 06/12/2026. **Không được chọn làm teacher bàn giao hiện hành.** Chủ dự án chọn merged original; A được giữ làm tài liệu/bằng chứng nghiên cứu phụ. Không tự chạy lại A hoặc thay nguồn chính.

## Ý tưởng và triển khai đã có

Đường original dùng `merge_and_unload(safe_merge=True)` của PEFT. Khi adapter FP32 và base FP16, đường đã kiểm cast delta về dtype base trước phép cộng. A dùng **đúng giá trị base đã nạp**, tạm tính delta/cộng FP32 rồi chỉ cast kết quả cuối về dtype tensor base. Không lấy pretrained FP32 nguyên thủy thay effective base, không đổi precision inference hoặc recipe. Tensor ngoài LoRA/dtype riêng giữ nguyên, unload adapter không cộng thêm lần hai.

Code A ở [merge_export.py](../../../src/core9/phase02/merge_export.py), không sửa PEFT đã cài. Manifest ghi policy `fp32-add-cast-once-v1`. Các artifact A riêng trong run `r4-teacher-cmd-20261204-001`:

- `release/merge-a/teacher-merged/artifact.json`: SHA256 `0b847177cee9122bcf9d1970b40c08f2e999433ee8887b3282b3e171bafa22aa`.
- `evaluation/validation/merged-a/{report.json,predictions.jsonl}`; report SHA256 `7ce78dd3dd9d81895a62252ad24a8d85639eee3c3334bf75cb874d1bf25e398d`.
- `release/merge-a/merge-verification.json`, giữ nguyên policy/flags/log exact cũ.

## Kết quả thực tế

Người dùng đã tự chạy merge A và đủ8.000output validation. Có38output khác base + adapter được chọn:21EN→VI/17VI→EN; ba group lần lượt general6, IT communication10, IT technical22. Không cap-hit. So với original35output khác, A có22ID cùng khác,13ID trở lại khớp và16ID mới khác. Không kết luận A luôn tốt hơn hoặc kém hơn về chất lượng dịch chỉ theo số câu khác.

Metric tổng, làm tròn6chữ số:

| Hướng / metric | Trước merge | Sau A | Chênh lệch |
|---|---:|---:|---:|
| EN→VI / chrF++ | 58,225533 | 58,212984 | −0,012549 |
| EN→VI / BLEU | 34,268867 | 34,252339 | −0,016528 |
| VI→EN / chrF++ | 60,752887 | 60,757395 | +0,004509 |
| VI→EN / BLEU | 29,863628 | 29,867113 | +0,003485 |

CPU đã kiểm12tests A và toàn122tests Phase2, không skip; [bằng chứng tại thời điểm chuẩn bị](../../../artifacts/phase02/merge-a-preparation-20261206-001/README.md). CPU chỉ chứng minh phạm vi code/fixture, không bảo đảm output EnViT5 thật giống hệt. Lượt thật cho thấy A chưa làm mọi output trùng; làm tròn lúc export không phải yếu tố duy nhất có thể ảnh hưởng sự giống nhau, vì đường forward sau gộp khác nhánh base + adapter.

## Cách diễn giải và giới hạn sử dụng

Report cũ ghi `accepted=false`/`MERGE_MISMATCH` dưới tiêu chí exact lúc chạy. Giữ nguyên lịch sử. Quyết định mới dùng [báo cáo chênh lệch](../current/MERGE_COMPARISON.md), không gán đạt/trượt theo số câu khác; không sửa flags cũ thành true. Original được chọn vì đường chuẩn PEFT đơn giản và A chưa chứng minh lợi ích rõ, không phải vì một phép kiểm chất lượng mới đã chấm A thua.

Wrapper A còn tồn tại để truy vết: `merge-a`, `verify-merged-validation-a`, các action `freeze-a/test-a/handoff-a`. Chúng không phải chỉ dẫn chạy tiếp. Code mới vẫn cho đọc/đối chiếu A nhưng prepare-release/freeze/test/handoff A bị chặn vì chủ dự án chỉ chọn original; không còn dùng exact làm gate chất lượng original. Không ghi đè snapshot original hoặc A. Hai action merge/verify độc lập không có pause/resume từng câu; pause/resume train không điều khiển chúng. Không tự chuyển sang A sau khi original đã được chọn.

[Danh mục nghiên cứu phụ](README.md) · [Quyết định chính](../current/MERGE_COMPARISON.md).
