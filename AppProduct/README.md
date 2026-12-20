# AppProduct

Ứng dụng Android dịch nói Anh ↔ Việt chạy offline của VietTechTrans:
giọng nói → STT → MT → TTS → giọng nói.

Giai đoạn hiện tại: hội thoại hai người (có hướng dẫn lượt nói), lịch sử kiểu ChatGPT (☰, ＋, sửa câu đã gửi,
chia sẻ), Dịch nhanh, dịch chữ trong ảnh, dịch chữ bôi đen hoặc chia sẻ từ app khác, và **dịch offline bằng Main-Core của Core** (Student v2 = Core 9th A10/10,
một model T5 cho cả hai chiều, chuyển sang ONNX 4-bit + 4-bit phần dư, chạy bằng ONNX Runtime trong app;
[DR-11](docs/decisions/DR-11_student_v2_core9.md)). Gói MT theo
[docs/contracts/mt_package_v3.md](docs/contracts/mt_package_v3.md), dựng bằng
`tools/mt/package_mt.py`. Chỉ có **một bản build, chạy offline hoàn toàn** (APK không có
quyền Internet); bản `dev` dùng ML Kit đã bỏ ngày 2026-10-07
([DR-09](docs/decisions/DR-09_thu_gon_app.md)).

Không sửa `Core/`. Đề xuất cho Core ghi trong [docs/design_check.md](docs/design_check.md).

## Tiến độ

| Mốc | Nội dung | Trạng thái |
|---|---|---|
| M-pre | `artifacts.lock.json`, `fetch_artifacts.py`, fixture parity từ Core, khung tài liệu | xong (2026-09-30) |
| M0 | Cài công cụ, khung Gradle + Compose, manifest offline | xong (2026-10-01) |
| M1 | Interface dịch (`mt/`) và test parity | xong (2026-10-01): 19 test, 544 ca parity với Core |
| M2 | Nối runtime sherpa-onnx, `check_apk.py` | xong: runtime 2026-10-01; `check_apk.py` 2026-10-23 (kiểm chính APK đã build: gói MT q4r trùng evidence, model, ABI, quyền; `APP_APK_CHECK=PASS` trên APK arm64-v8a và x86_64; bỏ model khử nhiễu GTCRN không dùng, DR-07 §17) |
| M3 | TTS và đường ống evidence | TTS xong (int8, phát song song); còn bộ đo evidence |
| M4 | STT trên file WAV | STT mic xong (VAD, chữ tạm thời); còn bộ đo WAV/loopback |
| M5 | Mic thật, màn Dịch, bộ dịch | xong (2026-10-02): màn Dịch có nút ⇄ |
| M6 | Hội thoại hai người | xong (2026-10-02); thu gọn 2026-10-07 (chỉ Cắt, chỉ khung chat, [DR-09](docs/decisions/DR-09_thu_gon_app.md)) |
| Phase 04 (app) | Gắn Main-Core MT | xong (2026-10-07); 2026-10-08 chuyển 4-bit khối 16 + lớp đầu ra 4+4 bit, 82,5 MB/chiều: chạy nhanh cả trên máy không có dotprod (8-bit mất 15–30 s/câu), chrF++ chỉ thấp hơn 8-bit 0,04–0,14 (DR-07 §13–14). 2026-10-23: áp dụng chính sách rule dịch text v1 của nhóm (R01–R13, `docs/contracts/mt_app_rule_policy_v1.md`): thuật ngữ, URL, code gõ riêng được giữ nguyên; câu có thuật ngữ bị model làm hỏng được gắn "Cần kiểm tra thuật ngữ" thay vì bị vá; bản dịch làm mất URL/code bị từ chối; câu gõ không tự đọc; evidence ba tầng trong `evidence/phase04/mt_rules_v1` (DR-07 §16; lớp `TermProtector` của §15 đã gỡ). Bản 8-bit cũ: chrF++ lệch ≤ 0,04 so với Student Phase 03 ([evidence](evidence/phase04/mt_export_q8/run.json)); chạy offline trên AVD |
| M7 | Lịch sử, chính sách RAM, cài đặt | xong (2026-10-07): lịch sử JSON ([DR-06](docs/decisions/DR-06_lich_su.md)), sửa câu, Kiểm tra máy trong Cài đặt |
| Dịch ảnh, tiện ích (2026-11-26) | OCR offline, lối vào từ app khác, chia sẻ, phóng to, tốc độ đọc, hướng dẫn lượt nói | xong: ML Kit Text Recognition đóng gói trong APK ([DR-10](docs/decisions/DR-10_dich_anh_ocr.md)), CER tiếng Việt 0,7 % / tiếng Anh 0 % trên 8 ảnh thử ([evidence](evidence/phase04/ocr_mlkit_v1/README.md)); bản dịch vẽ lên ảnh đúng chỗ từng khối chữ, chia sẻ được ảnh dịch ([evidence](evidence/phase04/ocr_overlay_v1/README.md)); bôi đen chữ hoặc chia sẻ chữ/ảnh sang app, lối tắt Dịch ảnh / Dịch nhanh; sao chép, chia sẻ, phóng to bản dịch, chia sẻ cả cuộc; Cài đặt → Giọng đọc; thanh Nghe › Dịch › Đọc song ngữ, "Đến lượt bạn", 6 luật nói chuyện ([architecture.md](docs/architecture.md)) |
| Student v2 (2026-12-11) | Đổi MT sang Student v2 = Core 9th A10/10 (một model T5 cho cả hai chiều), gói MT v3 | xong: gói `vtt-core9-a10-q44_b16c` (Linear và `lm_head` 4-bit + 4-bit phần dư khối 16, `model.onnx` 360,0 MB), gần HF fp32 nhất trong các bản chỉ dùng kernel 4-bit ([evidence](evidence/phase04/mt_core9_variants/README.md)); `mt/model.onnx` lưu không nén trong APK và ánh xạ thẳng từ APK vào bộ nhớ, không chép ra bộ nhớ trong; `check_apk.py` kiểm gói v3 và báo lỗi khi model bị nén; APK arm64 khoảng 521 MB (Student v1: 309 MB); ghi chú R10 khi bản dịch chưa hết, thẻ "Thuật ngữ trong bản dịch" ở Dịch nhanh; mới kiểm trên emulator, chưa đo trên máy thật ([DR-11](docs/decisions/DR-11_student_v2_core9.md)) |
| M8 | Hướng dẫn, báo cáo | Hướng dẫn trong app và bảng báo cáo xong (2026-10-07); màn Thực nghiệm đã bỏ (DR-09); chờ số đo trên điện thoại thật |

Mỗi mốc xong khi: test JVM xanh, build release được, có DR tương ứng.

## Thư mục

```text
AppProduct/
  artifacts.lock.json   URL, kích thước, SHA-256 của model và AAR
  app/                  module Android duy nhất (:app), package vn.viettechtrans.app   (từ M0)
  gradle/, gradlew*     Gradle wrapper và version catalog                           (từ M0)
  third_party/          AAR sherpa-onnx tải về (không commit)
  .cache/               file tải về (không commit)
  tools/                script Python (chỉ thư viện chuẩn) và tests/
  tools/mt/             dựng, kiểm và đóng gói Main-Core MT (cần torch, transformers, onnx, onnxruntime)
  tools/tts/            chuyển giọng Piper sang bản chỉ nén trọng số (fetch_artifacts gọi), so sánh các bản
  tools/ocr/            sinh bộ ảnh thử Dịch ảnh và chấm CER/WER (cần Pillow)
  docs/                 tài liệu (bảng dưới)
  evidence/             build và run đã kéo về PC
  Documents/            sketch, ghi chú gốc (không commit)
```

Model giọng nói được tải vào `app/src/main/assets/models/` bằng `tools/fetch_artifacts.py`;
gói dịch được dựng vào `app/src/main/assets/mt/` bằng `tools/mt/package_mt.py` từ run Core 9
`Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/` (cả hai đều không commit).

## Bắt đầu nhanh (Windows, chạy trong `AppProduct/`)

1. Cài công cụ theo [docs/setup_windows.md](docs/setup_windows.md).
2. Tải và kiểm tra model (lần đầu tải khoảng 264 MB):

   ```bat
   ..\.venv\Scripts\python.exe tools\fetch_artifacts.py
   ..\.venv\Scripts\python.exe tools\fetch_artifacts.py --verify
   ```

   Kết quả đúng: `APP_ARTIFACTS=PASS`.
   Dựng gói dịch Student v2 (cần run Core 9 trong
   `Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/`):

   ```bat
   ..\.venv\Scripts\python.exe -I -m pip install onnx==1.23.2 onnxruntime==1.30.0
   ..\.venv\Scripts\python.exe -I tools\mt\package_mt.py --source core9 --variant q44_b16c --quality evidence\phase04\mt_core9_q44_b16c
   ```

   Kết quả đúng: `APP_MT_PACKAGE=PASS`. Thiếu gói này thì app vẫn chạy, chỉ hiện câu gốc.
3. Chạy test và build (PowerShell; công cụ dòng lệnh đã cài theo
   [docs/setup_windows.md](docs/setup_windows.md)):

   ```powershell
   $env:JAVA_HOME = "$env:LOCALAPPDATA\Programs\Temurin\jdk-21.0.12.1+1"
   $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
   .\gradlew.bat :app:testDebugUnitTest
   .\gradlew.bat :app:assembleRelease "-Pvtt.abis=arm64-v8a,x86_64"
   ```

   `-Pvtt.abis` phải đặt trong dấu nháy khi dùng PowerShell. APK ra ở
   `app/build/outputs/apk/release/app-<abi>-release.apk` (arm64-v8a cho điện thoại,
   khoảng 521 MB; x86_64 cho máy ảo). Bản release ký bằng khoá debug để cài tay.
   Kiểm chính APK vừa build (chỉ đọc; `assets/mt` và `assets/models` không có trong git
   nên mỗi máy có thể đóng gói model khác nhau):

   ```bat
   ..\.venv\Scripts\python.exe tools\check_apk.py
   ```

   Kết quả đúng: `APP_APK_CHECK=PASS`. Mặc định kiểm `app-arm64-v8a-release.apk`; truyền
   đường dẫn để kiểm APK khác.
4. Cài lên điện thoại: chép APK sang máy rồi mở để cài (cho phép "Cài ứng dụng
   không rõ nguồn gốc"; máy cần khoảng 1,1 GB trống cho file APK và bản cài), hoặc
   `adb install -r <file.apk>` khi đã bật Gỡ lỗi USB.

## Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [app/src/main/assets/manual/huong_dan_vi.md](app/src/main/assets/manual/huong_dan_vi.md) | Hướng dẫn sử dụng (hiện trong app: ☰ → Hướng dẫn), gồm giới hạn đầu vào và lỗi thường gặp |
| [docs/bao_cao/thong_so_may_toi_thieu.md](docs/bao_cao/thong_so_may_toi_thieu.md) | Bảng thông số máy tối thiểu (cho báo cáo) |
| [docs/bao_cao/quy_trinh_va_xu_ly_loi.md](docs/bao_cao/quy_trinh_va_xu_ly_loi.md) | Bảng quy trình sử dụng, lỗi và cách xử lý, giới hạn đầu vào (cho báo cáo) |
| [docs/architecture.md](docs/architecture.md) | Kiến trúc, luồng xử lý, luồng chạy, xử lý lỗi, máy trạng thái lượt nói |
| [docs/setup_windows.md](docs/setup_windows.md) | Cài Android Studio, SDK, emulator trên máy này |
| [docs/testing.md](docs/testing.md) | Test JVM, test trên AVD, test tool Python, checklist theo mốc |
| [docs/licenses.md](docs/licenses.md) | Giấy phép của mọi thành phần bên thứ ba |
| [docs/design_check.md](docs/design_check.md) | Kiểm tra thiết kế so với Core, gửi anh (bản nháp) |
| [docs/contracts/mt_package_v3.md](docs/contracts/mt_package_v3.md) | Gói Main-Core MT hiện dùng (Student v2 = Core 9th A10/10, schema 3.0): graph T5 ONNX, tokenizer, greedy và R10, biến thể lượng tử hoá, glossary, kiểm chứng |
| [docs/contracts/mt_package_v2.md](docs/contracts/mt_package_v2.md) | Gói MT cũ (Student v1 MarianMT, schema 2.0; app vẫn đọc được): graph ONNX, tokenizer, beam search, lượng tử hoá, kiểm chứng |
| [docs/contracts/evidence_app_v1.md](docs/contracts/evidence_app_v1.md) | Định dạng evidence của app (bản nháp) |
| [docs/decisions/](docs/decisions/README.md) | Báo cáo quyết định DR-01…DR-11 |
| [docs/experiments/](docs/experiments/README.md) | Protocol thực nghiệm TN-01…TN-07 (làm ngoài app; màn Thực nghiệm đã bỏ) |
| [docs/data/it_term_candidates.tsv](docs/data/it_term_candidates.tsv) | Ứng viên lexicon TTS, sinh bởi `tools/build_text_fixtures.py` |
| [evidence/README.md](evidence/README.md) | Cách lưu và kiểm evidence |
