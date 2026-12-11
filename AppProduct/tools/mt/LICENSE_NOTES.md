# Giấy phép và nguồn gốc gói dịch (Student v2 = Core 9th A10/10)

Gói này chứa một mô hình dịch T5 dùng cho cả hai chiều Anh↔Việt (chọn chiều bằng tiền tố `en: ` / `vi: `), đã chuyển
sang ONNX và lượng tử hoá để chạy trên điện thoại, kèm tokenizer và bộ thuật ngữ (glossary) của Core. Biến thể lượng
tử hoá ghi trong `manifest.json` (`package_id`, `quantization`). Trọng số gốc nằm ở
`Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/candidate/`; gói chỉ chứa bản đã chuyển đổi.

| Thành phần | Nguồn | Giấy phép / điều kiện |
|---|---|---|
| Mô hình nền (kiến trúc T5, trọng số khởi tạo, tokenizer) | `VietAI/envit5-translation`, revision `840bc88104d5a4277af740eaedb024df8c3093e7` (Core 9: `docs/phase02/current/PREPARATION.md`) | OpenRAIL: model card ở revision này (đầu nhánh main, 2022-11-21) khai báo `license: openrail` (đối chiếu 2026-12-11). Card không thêm điều khoản riêng; giới hạn sử dụng là của văn bản OpenRAIL. Tài liệu Core 9 không ghi giấy phép này. |
| Teacher (Phase 2 của Core 9) | Nhóm fine-tune EnViT5 bằng một LoRA chung cho hai chiều (q/v, r 4, alpha 8, một epoch) trên tập train của Core 9, rồi gộp adapter vào trọng số (snapshot ORIGINAL) | Mô hình dẫn xuất của EnViT5: theo giấy phép của mô hình nền |
| Student v2 = A10/10 (Phase 3 của Core 9) | Nhóm giảm từ 12/12 xuống 10/10 block (bỏ block 3 và 8 ở mỗi phía) và chép nguyên trọng số tương ứng từ teacher; không train lại, không phục hồi, không dùng bản dịch của teacher làm nhãn (Core 9: `docs/trinh_bay/PHASE03.md`) | Như trên |
| `model.onnx` | App Product chuyển sang ONNX và lượng tử hoá (`AppProduct/tools/mt/build_t5_onnx.py`), đóng gói bằng `AppProduct/tools/mt/package_mt.py` | Như trên |
| `tokenizer/` | Xuất nguyên từ `tokenizer.json` của candidate (tokenizer của EnViT5, không đổi) | Như mô hình nền |
| `glossary.json` | Bundle `lookup/package.json` của Core 9, giữ nguyên byte: v50/r02, 3 105 mục | Nhóm xây dựng, có AI hỗ trợ (mục Dữ liệu) |

## Dữ liệu

- **Train** (71 791 cặp; General, IT communication, IT technical): raw do AI sinh theo ba nhóm, Python làm sạch và
  kiểm tra (Core 9: `docs/AI_VA_NGUON_GOC.md`, `docs/phase01/`). Gói không chứa câu train nào.
- **Validation / test** (mỗi tập 4 000 cặp): câu thật lấy từ đúng 16 nguồn công khai có đóng góp, mỗi nguồn đã được
  kiểm quyền và giữ ghi công, phạm vi sử dụng là đánh giá nội bộ (Core 9: `docs/phase01/current/STATUS.md`). Hai tập
  này chỉ dùng để chấm điểm, không dùng để train và không có trong gói.
- **Glossary** v50/r02 (`complete=false`): mới xong 50/240 batch; AI hỗ trợ tìm thuật ngữ, bản dịch và định nghĩa;
  chưa duyệt nghĩa toàn bộ, một số nghĩa không hợp ngữ cảnh IT. App chỉ tra trên bản dịch để hiển thị (ghi rõ là bản
  tạm), không đưa vào đầu vào dịch và không sửa bản dịch.

## Ghi chú

- App là đồ án tốt nghiệp, dùng cho học tập, phi thương mại.
- Giữ ghi công VietAI (EnViT5; dữ liệu train của EnViT5 là MTet và PhoMT, model card trích MTet, arXiv 2210.05610).
  Các giới hạn sử dụng (use-based restrictions) của OpenRAIL áp dụng cho mọi mô hình dẫn xuất: teacher, A10/10 và
  gói này.
- Giấy phép và ghi công từng nguồn của validation/test nằm trong hồ sơ dữ liệu của Core; dữ liệu đó không phát tán
  trong app.
