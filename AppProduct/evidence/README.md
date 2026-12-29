# Evidence của app

Định dạng chi tiết: [docs/contracts/evidence_app_v1.md](../docs/contracts/evidence_app_v1.md)
(bản nháp, hoàn thiện ở M3).

## Cấu trúc

```text
evidence/
  builds/<tên APK>_<12 ký tự đầu SHA-256>.json
                            do tools/check_apk.py --record ghi khi APP_APK_CHECK=PASS: kích thước,
                            SHA-256, gói MT, model giọng nói, quyền, ABI
  runs/<run-id>/
    run.json                app ghi trên máy
    items.jsonl             app ghi trên máy
    summary.json            tools/validate_app_evidence.py ghi trên PC
```

Run ID: `<yyyyMMddTHHmmssZ>_<flavor>-<buildType>_<device>_<suite>`, ví dụ
`20261015T083012Z_offline-release_sdk-gphone64-x86-64_model_load`.

## Quy tắc

- App ghi vào `<run-id>.running/` rồi đổi tên thành `<run-id>/` khi xong. Thư
  mục còn `.running` không bao giờ là evidence (đã có trong `.gitignore`).
- Run đã hoàn tất không sửa. Đổi build, model hay tham số thì chạy run mới.
- Chỉ commit run có `APP_EVIDENCE=PASS`. Run của bản `dev` không phải evidence.
- Run trên emulator (`is_emulator = true`) chỉ kiểm tra chức năng; không dùng số
  liệu tốc độ hay RAM của emulator để kết luận cho máy thật.
- `APP_OFFLINE_E2E` chỉ PASS khi có run của bản offline release + Core MT +
  Airplane mode + máy thật + cả hai chiều; hiện tại là
  `WAITING reason=no_core_mt,no_real_device`.

## Kéo run về PC

Chạy trong `AppProduct/`:

```bat
adb pull /sdcard/Android/data/vn.viettechtrans.app/files/evidence/<run-id> evidence/runs/
..\.venv\Scripts\python.exe tools\validate_app_evidence.py evidence\runs\<run-id>
```

## Evidence Phase 04 của app

| Thư mục | Nội dung |
|---|---|
| `phase04/mt_export_q8`, `mt_export_q4b16c`, `mt_export_q4r`, `mt_length_cap` | Student v1 (MarianMT): chất lượng gói MT sau khi chuyển ONNX (DR-07) |
| `phase04/mt_term_protect`, `mt_rules_v1`, `mt_rules_v1_cohort` | Student v1: rule dịch text v1 (DR-07 §15–16) |
| `phase04/mt_core9_variants` | Student v2 (Core 9th A10/10): các biến thể lượng tử hoá so với HF fp32 trên 400 câu Phase 03 Validation (dữ liệu của Student v1, không phải validation/test của Core 9): bước trùng, chrF++, tốc độ và RAM trên PC; graph fp32 khớp HF ([README](phase04/mt_core9_variants/README.md), DR-11 §4) |
| `phase04/mt_core9_q44_b16c` | Student v2, graph đã đóng gói `q44_b16c`: `run.json` (SHA-256 mô hình, lượng tử hoá, hash candidate và handoff của Core 9) và chấm toàn bộ Phase 03 Validation bằng chính graph đó, đầu ra theo cap R10 của app (DR-11 §10) |
| `phase04/mt_rules_v1_core9` | Student v2: bộ case rule dịch text v1 (`mt_rule_cases_v1`), tầng 1 HF fp32, tầng 2 graph đã đóng gói trên ONNX Runtime ở PC, tầng 3 APK trên emulator; tổng hợp ở `tiers_summary.json` (DR-11 §10) |
| `phase04/mt_core9_short_sentences` | Student v2 với câu ngắn và câu kiểu nói (không dấu câu): 121 câu thử tay, thử thêm dấu cuối câu trên 600 câu Phase 03 Validation, 48 câu tiếng Anh do giọng máy đọc qua bộ nhận dạng của app; PC, đúng mô hình trong APK ([README](phase04/mt_core9_short_sentences/README.md), DR-11 §9) |
| `phase04/glossary_runtime_v1` | Student v2: gạch chân thuật ngữ IT chạy trên emulator (APK release 2026-12-20, AVD thử trên D:): trace `VttGlossary` `lookup`/`shown` của hai lần tra, ảnh chú thích, mục "platform" chỉ liệt kê, ảnh `en_dialog.png` ([README](phase04/glossary_runtime_v1/README.md), DR-12 §7.6, §10) |
| `phase04/glossary_marks_v1` | Student v2: đánh dấu thuật ngữ IT (glossary Core 9 v50/r02) trên 32 498 bản dịch Validation của app, theo chính sách hiển thị của app; bộ tìm so với matcher của Core; 100 dòng mẫu chờ người review ([README](phase04/glossary_marks_v1/README.md), DR-12 §10) |
| `phase04/ocr_mlkit_v1` | Dịch ảnh: 8 ảnh thử, CER/WER, log chứng minh dùng mô hình trong APK ([README](phase04/ocr_mlkit_v1/README.md), DR-10) |
| `phase04/ocr_overlay_v1` | Dịch trên ảnh: ảnh gốc cạnh ảnh dịch của 8 ảnh thử ([README](phase04/ocr_overlay_v1/README.md), DR-10 §12) |
| `phase04/ocr_overlay_v1_core9` | Dịch trên ảnh chạy lại với Student v2 trên APK build từ commit `d931af3` ([README](phase04/ocr_overlay_v1_core9/README.md), DR-10 §12, DR-11 §10) |
| `phase04/voice_pipeline_v1` | Cả luồng nghe → dịch → đọc ở Hội thoại với 20 câu ghi âm giọng máy trên emulator: câu app nghe được, bản dịch, thời gian từng bước; kết quả Kiểm tra máy này cùng APK ([README](phase04/voice_pipeline_v1/README.md)) |

## Danh sách run

Chưa có run (cập nhật ở M8).
