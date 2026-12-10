# Sửa loader GenerationConfig khi bắt đầu validation

Ngày07/12/2026, chủ dự án đã tự chạy ready, create-a và verify-a thành công. Snapshot A có manifest SHA256 `7eb59ceda217f983474de8ca3ec04ffffb0cec048724673330294b552352df9c`; báo cáo kiểm kế thừa SHA256 `8fb556dbec80cfd2d34d4253ed61170812b95c65b4071b66b8966118430d2362`. Lần validation tiếp theo dừng exit2 với AttributeError `_original_object_hash`; head cursor0, chưa có checkpoint output câu hoặc metric.

## Nguyên nhân và sửa

Loader Phase3 dùng `GenerationConfig.from_dict()` trên generation_config.json có `_from_model_config=true`. Transformers4.57.6 cần thuộc tính runtime `_original_object_hash` khi chuẩn bị generation config; `from_dict` không khởi tạo thuộc tính này theo đường loader đã dùng. Đã chuyển sang **GenerationConfig.from_pretrained(folder, local_files_only=True)**, chính API local của thư viện khởi tạo hash runtime. Không đổi file generation config, decoding, weights/dtype hoặc tokenizer.

Căn cứ local: [API load và khởi tạo hash](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/generation/configuration_utils.py:942>), [nhánh chuẩn bị config](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/generation/utils.py:1712>), [loader đã sửa](../../../src/core9/phase03/model_io.py). Thông báo T5TokenizerFast là khuyến nghị hiệu năng, không phải nguyên nhân AttributeError; tokenization/protocol giữ nguyên.

Kiểm trước dùng scripted generator nên không chạm nhánh Transformers này. Regression mới dùng T5 cực nhỏ/weights giả CPU, gọi `_prepare_generation_config`, cấm forward/generate, kiểm tham số decoding và inventory tensor không đổi. Nó xác minh nhánh chuẩn bị của thư viện, chưa chứng minh inference/CUDA thật.

## Vì sao resume cần audit riêng

Source hash cũ là `a13c168875714923fb9abe64629037ce41ca4f74b75810571d6a7f88e4348be6`. Report verify-a và session validation đã pin hash đó. Sửa loader làm hash code đổi; không được sửa report/session cũ hoặc bỏ gate code để tiếp tục.

[code_transition.py](../../../src/core9/phase03/code_transition.py) đọc audit được caller pin byte SHA256. Audit bind source code trước/sau, run/config/handoff, snapshot/report/session cụ thể và log CPU. Chỉ cho phép thay đổi loader cùng các guard/CLI cần cho chuyển tiếp; kernel transfer/resumable_transfer, evaluation, resources, tokenizer và protocol không thuộc danh sách được đổi. Default không có audit vẫn từ chối code mismatch.

Chỉ đăng ký khi **validation cursor0, không commit/orphan hoặc output/publication cũ**. Registration mới nằm tại compatibility/generation-config-loader-v1.json; receipt mới tại checkpoints/validation/code-transition.json. Session và báo cáo cũ giữ nguyên bytes. Checkpoint/receipt/publication mới bind thêm execution_sha256 để phân biệt code thực thi sau sửa với session gốc. Không chấp nhận output validation/test cũ bằng cơ chế tương thích này; chỉ report kiểm copy đã pin được tái sử dụng vì tensor kernel/source/artifact không đổi.

Resume tiếp theo của chính run có thể dùng registration đã kiểm, không cần lặp flags audit. Freeze sau này pin registration vào evidence để giữ lineage qua bàn giao local. Nếu code/model/runtime/protocol/membership khác audit hoặc checkpoint đã có output trước sửa thì dừng; không tự repin hoặc áp dụng như một cơ chế nâng cấp tùy ý.

## Phạm vi lượt sửa

Codex chỉ sửa code/kiểm CPU giả và chuẩn bị audit bằng metadata; không nạp/chuyển model thật, GPU, inference hoặc đọc corpus/test thật. Giữ snapshot A, checkpoint/session/report/status hiện tại và toàn Phase2. [STATUS](STATUS.md) ghi kết quả mới, [bằng chứng](../../../artifacts/phase03/generation-config-fix-20261207-001/README.md) giữ log lỗi trước sửa và kiểm sau sửa.

Kết quả cuối: **56tests CPU đạt379,960giây, không skip**;145file Phase3 thật và92file Phase2 giữ hash. Codex chỉ kiểm đọc audit metadata, chưa đăng ký vào job thật.

Giữ CUDA_VISIBLE_DEVICES=0 như lần validation trước. Từ root9th, chủ dự án tự chạy đúng một bước tiếp tục:

```cmd
scripts\phase03\run_phase3.cmd resume --stage validation --code-transition-ref artifacts/phase03/generation-config-fix-20261207-001/transition.json --code-transition-sha256 563e3503bc6f9f2780adffba81369cf85faf197f6361f166e34a205056f79385 --execute
```

Sau khi lệnh kết thúc, kiểm riêng echo %ERRORLEVEL%. Exit0 là validation hoàn tất;3 là paused đã lưu/kiểm;2 là lỗi/gate. Gửi kết quả trước mốc tiếp theo. Không gọi lại create-a/verify-a, không xóa hoặc sửa checkpoint để vượt gate.

Audit byte SHA256: `563e3503bc6f9f2780adffba81369cf85faf197f6361f166e34a205056f79385`. Lệnh tự đăng ký receipt nếu đúng scope rồi tiếp tục validation; không tự chạy mốc sau.
