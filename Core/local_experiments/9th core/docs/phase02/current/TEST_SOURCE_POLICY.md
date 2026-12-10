# Chính sách độ dài test source-v2 — đã hoàn tất

Xác nhận07/12/2026: test-v2 đã chạy đầy đủ16.000output tổng hai model, handoff-v2 schema3 exit0. [Tổng kết/bàn giao](COMPLETION.md). Các mô tả test legacy dở và chưa GPU ở dưới ghi mốc điều tra/chuẩn bị CPU trước lượt chạy thật, không phải trạng thái cuối. Source605đã được dùng cho test hoàn tất; chưa có benchmark peakVRAM/tốc độ để suy cho cấu hình khác.

Cập nhật07/12/2026. Teacher **merged original** và toàn bộ trọng số/selection/recipe/data giữ nguyên. Người dùng đã chạy prepare-release và freeze schema2 thành công. Mốc6B đang dở: test-baseline dừng vì đầu vào dài hơn trần327 lấy từ train; chưa có report test hoàn chỉnh, chưa test teacher hoặc handoff.

## Nguyên nhân đã đo trên CPU

Đúng mẫu lỗi `real9-debian-installation-guide-20250803-deb13u1-vi-s01-54/en_to_vi` có **388token**, tính cả prefix `en:` và EOS qua tokenizer local đã pin, add_special_tokens=true/truncation=false. Input không rỗng; lỗi do388>327. Mẫu này ở vị trí5855trong view8.000output; console cuối5850là mốc in mỗi10mẫu, không phải checkpoint.

Kiểm toàn bộ4.000cặp/hai hướng bằng tokenizer CPU:8.000đầu vào, min4/max605token;7đầu vào vượt327. Không nguồn rỗng, EOS cuối được giữ. Toàn bộ input_ids/attention_mask của collator mới bằng tokenization nguyên câu; digest token IDs không đổi. Chỉ audit kỹ thuật độ dài/coverage, không sinh/chấm bản dịch hoặc dùng test để chọn model/train. [Kết quả CPU](../../../artifacts/phase02/test-source-policy-20261207-001/cpu-tokenizer-verification.json), [audit](../../../artifacts/phase02/test-source-policy-20261207-001/source-audit.json).

## Chính sách mới

Source-v2 chỉ là phiên chính sách đầu vào test, không phải teacher/dataset mới hoặc kích hoạt kế hoạch teacher v2.1.

| Thành phần | Quyết định |
|---|---|
| Train/validation hiện hành | Giữ source327/target55 và mọi recipe/binding cũ |
| Test source-v2 | Source tối đa605token, đúng max audit toàn test; không phải giới hạn kiến trúc hoặc cấu hình train mới |
| Truncation / skip | false / không bỏ mẫu; giữ đủ4.000cặp/8.000input mỗi model |
| Prefix, special tokens, EOS, padding | Giữ quy trình cũ; thêm thông báo lỗi rõ token count/limit và phân biệt input rỗng |
| Sinh bản dịch | Giữ max_new_tokens391, greedy1, do_sample=false, use_cache=false và cap_hit_policy=record_and_score |
| Hai model | Pretrained và teacher original dùng cùng source policy605 |
| Policy lỗi/OOM | Dừng, giữ evidence; không tự cắt câu, chia câu, skip hoặc fallback config |

Trần605là giới hạn vận hành theo tập test đã khóa; nó tách khỏi cap sinh391. Câu nguồn dài605không tự cho phép sinh605token. Audit CPU không chứng minh EnViT5 FP16/CUDA605vừa RTX3050Ti4GB; khi người dùng chạy thật có thể còn lỗi bộ nhớ/thực thi, phải dừng để xử lý riêng.

## Phiên riêng, giữ nguyên freeze và evidence cũ

Config mới: `configs/phase02/test-source-v2.json`, SHA256 `0e33358f803d4a1e9bb8e8b6d393ef90a4d6fb5083767c98d71dd48bf284b1f4`. Nó pin source-audit và binding teacher/tokenizer/dataset/config/decoding/metric. Parent teacher freeze2 giữ `release/freeze.json`, SHA256 `0554e5213c20b02e6faa8f61ff5a1bf53110754b3857e6d05ef27794a584c7d4`; original manifest vẫn `0b2dd111274de83d36de3de7bd75e359f4f9b5e1a6ecfed71807d824ff2828e1`.

Không sửa bytes/hash freeze2, merged-release decision, config train/profile, snapshot, reports hoặc failure/pending cũ. Phiên mới có đường riêng:

```text
release/test-source-v2/freeze.json                          (schema3, teacher_test_freeze)
evaluation/test/source-v2/baseline/{report.json,predictions.jsonl}
evaluation/test/source-v2/merged/{report.json,predictions.jsonl}
release/test-source-v2/test-summary.json                   (schema2, test_protocol=source-v2)
release/test-source-v2/phase03-handoff.json                 (schema3)
```

Reader kiểm parent freeze2 và test freeze3/policy/audit thật trước mở corpus; sau đọc kiểm examples hash/count đúng audit. Cả hai report bind test_input_policy, freeze3 và policy/audit pins. Report cũ dù copy sang folder mới cũng sai identity, không được reuse. Handoff liên kết teacher freeze2 và test freeze3 cùng snapshot original; Phase3 theo manifest mới, không lấy handoff cũ khác phiên.

`prepare-test-v2` chạy CPU: kiểm lại file/binding, nạp tokenizer local, audit lại đủ test và so với audit đã pin rồi công bố test freeze3 riêng. Không nạp model/GPU hoặc sinh bản dịch. Chưa chạy action này cho run thật trong lượt sửa; CPU audit độc lập chỉ ghi evidence/config ngoài run.

## Khả năng tiếp tục lượt dở

Code evaluator hiện giữ predictions trong RAM, chỉ ghi predictions.jsonl/report sau khi model chạy đủ toàn view. Folder `.pending-baseline-caffca32e4d44336a88e41441926cd35` cũ không có file predictions/report. Không có cơ chế checkpoint từng câu để resume từ5850; baseline source-v2 **phải chạy lại từ đầu**. Không train lại teacher.

Giữ nguyên pending/failure/log cũ, không xóa lock/file để ép chạy. Với source-v2, nếu một model đã có report hoàn chỉnh đúng binding thì có thể tái dùng report đó; phần model đang dở/chưa công bố có thể phải chạy lại toàn bộ. Không dùng pause/resume train cho test; Ctrl+C là ngắt action, không pause có checkpoint inference.

## Kiểm và trạng thái

Đã có kiểm riêng CPU/synthetic:15tests đạt43,265giây, gồm T5 nhỏ thực sự generate với source402token, kiểm token/prefix/EOS, train limit không bị nới, policy hai model, gate/hash/reuse, test/handoff source-v2 và tái chạy sau lỗi dở. **Hồi quy toàn153tests Phase2 đạt208,419giây, không skip**; source đã pin trước suite. [STATUS](STATUS.md), [báo cáo](../../../artifacts/phase02/test-source-policy-20261207-001/README.md). Không coi CPU/tiny T5 là bằng chứng EnViT5/GPU thật đã chạy.

[Hướng dẫn CMD tiếp tục](AFTER_STAGE5.md) · [Triển khai](IMPLEMENTATION.md).
