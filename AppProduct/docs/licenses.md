# Giấy phép thành phần bên thứ ba

Bảng này gồm mọi thành phần bên thứ ba dự kiến dùng trong app. Phiên bản, URL và
SHA-256 chính xác của AAR sherpa-onnx và các model giọng nói: `artifacts.lock.json`;
của mô hình dịch và bộ thuật ngữ: `assets/mt/manifest.json` (gói MT, DR-11). Nội dung
chính cũng hiển thị trong app (mục Giấy phép trong Hướng dẫn).

**Giả định mặc định (cần thầy xác nhận):** app chỉ dùng cho đồ án, phi thương
mại. Chấp nhận espeak-ng GPL-3.0 (link tĩnh trong runtime) và giọng Việt có
nguồn gốc dữ liệu chỉ cho nghiên cứu. **Chưa chốt:** khi phát APK cho người
khác, mã nguồn sẽ được cung cấp bằng cách nào (repository công khai, hoặc gửi
kèm mã nguồn cùng APK). Nếu thầy không đồng ý: đổi sang `vivos-x_low`, MMS hoặc
giọng khác (cũng cần kiểm license).

## Thành phần trong app

| Thành phần | Dùng ở | License | Nghĩa vụ, ghi chú |
|---|---|---|---|
| sherpa-onnx 1.13.8 (`sherpa-onnx-static-link-onnxruntime-1.13.8.aar`) | Runtime VAD, STT, TTS | Apache-2.0 | Giữ file license, ghi nguồn |
| ONNX Runtime (link tĩnh trong AAR trên) | Chạy model ONNX | MIT | Giữ thông báo bản quyền |
| espeak-ng (link tĩnh trong AAR trên, qua piper-phonemize) | Chuyển chữ sang âm vị cho giọng Piper | GPL-3.0-or-later | Phát tán APK thì phải cung cấp mã nguồn tương ứng theo GPL-3.0 và app phải theo điều khoản tương thích; cách cung cấp mã nguồn: chưa chốt (xem giả định ở trên) |
| espeak-ng-data (chỉ giữ vi, en) | Dữ liệu cho espeak-ng | GPL-3.0-or-later | Như dòng trên |
| Silero VAD (`silero_vad.onnx`) | Phát hiện giọng nói | MIT | Giữ thông báo bản quyền |
| `sherpa-onnx-zipformer-vi-30M-int8-2026-02-09` (hynt/Zipformer-30M-RNNT-6000h) | STT tiếng Việt | CC BY-NC-ND 4.0 | Chỉ phi thương mại; phân phối nguyên bản, không sửa; ghi công tác giả. Chọn ngày 2026-10-01 thay bản 77 MB (Apache-2.0) để giảm dung lượng |
| `sherpa-onnx-moonshine-tiny-en-quantized-2026-02-27` | STT tiếng Anh | MIT | Giữ thông báo bản quyền |
| `vits-piper-vi_VN-vais1000-medium` (fp32 của k2-fsa, trọng số nén int8 bằng `tools/tts/piper_weight_only.py`, DR-04) | TTS tiếng Việt | Trọng số: MIT (repo piper-voices). Dữ liệu VAIS-1000: CC BY 4.0. Fine-tune từ giọng lessac, dữ liệu Blizzard 2013 chỉ cho nghiên cứu, cấm dùng thương mại | Ghi công VAIS-1000; chỉ dùng phi thương mại (đồ án) |
| `vits-piper-en_US-ljspeech-medium` (fp32 của k2-fsa, trọng số nén int8 bằng `tools/tts/piper_weight_only.py`, DR-04) | TTS tiếng Anh | Trọng số: MIT (repo piper-voices). Dữ liệu LJ Speech: public domain | Ghi nguồn |
| ONNX Runtime Android 1.30.0 (`com.microsoft.onnxruntime:onnxruntime-android`) | Chạy gói MT | MIT | Giữ thông báo bản quyền |
| Main-Core MT: Student v2 (Core 9th A10/10), một mô hình T5 cho cả EN→VI và VI→EN (`assets/mt/`: `model.onnx`, `tokenizer/`; gói `vtt-core9-a10-q44_b16c`, chuyển ONNX và lượng tử hoá bằng `tools/mt/build_t5_onnx.py`, DR-11) | Dịch | OpenRAIL (mô hình nền `VietAI/envit5-translation`: model card ở revision `840bc88104d5a4277af740eaedb024df8c3093e7` khai báo `license: openrail`, đối chiếu 2026-12-11) | Dẫn xuất từ EnViT5: teacher là EnViT5 được nhóm tinh chỉnh một LoRA chung cho hai chiều, Student v2 là teacher giảm từ 12/12 xuống 10/10 block, chép nguyên trọng số; tokenizer của EnViT5. Giới hạn sử dụng (use-based restrictions) của OpenRAIL áp dụng cho mọi mô hình dẫn xuất: teacher, Student v2 và gói trong app. Ghi công VietAI (EnViT5; dữ liệu train của EnViT5 là MTet và PhoMT, model card trích MTet, arXiv 2210.05610). Chi tiết trong `assets/mt/LICENSE_NOTES.md`; sha256 từng file trong `assets/mt/manifest.json` |
| Bộ thuật ngữ Core 9 v50/r02 (`assets/mt/glossary.json`, 3 105 mục; giữ nguyên byte bundle `lookup/package.json` của Core 9) | Gạch chân thuật ngữ và chú thích khi chạm ở Dịch nhanh và Hội thoại, thẻ "Thuật ngữ trong bản dịch" ở Dịch nhanh (DR-12) | Nhóm xây dựng (Core 9), có AI hỗ trợ tìm thuật ngữ, bản dịch và định nghĩa | Bản tạm (`complete=false`): mới xong 50/240 batch, chưa duyệt nghĩa toàn bộ; thẻ ghi rõ là bản tạm. Chỉ hiển thị: không đưa vào đầu vào dịch, không sửa bản dịch |
| AndroidX, Jetpack Compose, Navigation | Toàn app | Apache-2.0 | Giữ file license |
| Material Symbols (icon vector trong `res/drawable`) | Icon điều hướng, nút | Apache-2.0 | Giữ thông báo bản quyền |
| Be Vietnam Pro (4 độ đậm, `res/font`, ~0.5 MB) | Font chữ toàn app (thiết kế cho dấu tiếng Việt) | SIL OFL 1.1 | Kèm file license `third_party/fonts/BeVietnamPro-OFL.txt`; không bán riêng font |
| Kotlin stdlib, kotlinx.coroutines, kotlinx.serialization | Toàn app | Apache-2.0 | Giữ file license |
| Google ML Kit Text Recognition v2, bộ đọc Latin, bản đóng gói (`com.google.mlkit:text-recognition:16.0.1`; kéo theo `play-services-basement/base/tasks`, `firebase-components`, `datatransport`; thư viện `libmlkit_google_ocr_pipeline.so` và `assets/mlkit-google-ocr-models/`) | Dịch ảnh (DR-10) | ML Kit Terms of Service (mã đóng, miễn phí; thư viện Play services và Firebase đi kèm theo Android SDK License / Apache-2.0) | Không phải mã nguồn mở: không sửa, không tách mô hình ra dùng riêng; ghi nguồn trong mục Giấy phép của app. Mô hình chạy trên máy; APK không có quyền Internet nên thư viện ghi số liệu `datatransport` không gửi được gì |

Chỉ dùng khi test trên PC, không có trong APK: JUnit 4 (EPL-1.0), Robolectric
(MIT), AndroidX Test và Compose UI Test (Apache-2.0).

GTCRN (`gtcrn_simple.onnx`, MIT, khử nhiễu cho TN-02) đã bỏ khỏi APK ngày 2026-10-23
vì app không nạp (`tools/check_apk.py` báo là model thừa). Khi làm TN-02 thì thêm lại
vào `artifacts.lock.json` (<https://github.com/Xiaobin-Rong/gtcrn>).

Student MarianMT EN→VI, VI→EN (khởi tạo từ `Helsinki-NLP/opus-mt-en-vi`, `opus-mt-vi-en`,
Apache-2.0) đã bỏ khỏi APK ngày 2026-12-11, thay bằng Student v2 (DR-11). Mã Marian
(`mt/marian/`) chỉ còn để app chạy được gói Marian cũ (hợp đồng gói MT v2); nếu đóng gói
lại Student v1 (`tools/mt/package_mt.py --source phase03`) thì thêm lại dòng Apache-2.0 của
OPUS-MT vào bảng.

## Nguồn

- sherpa-onnx: <https://github.com/k2-fsa/sherpa-onnx>
- espeak-ng: <https://github.com/espeak-ng/espeak-ng>
- Silero VAD: <https://github.com/snakers4/silero-vad>
- zipformer-vi: <https://huggingface.co/zzasdf/viet_iter3_pseudo_label>
- Moonshine: <https://github.com/moonshine-ai/moonshine>
- Giọng vais1000: <https://huggingface.co/rhasspy/piper-voices/raw/main/vi/vi_VN/vais1000/medium/MODEL_CARD>
- Dữ liệu lessac (Blizzard 2013): <https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html>
- Giọng ljspeech: <https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/ljspeech/medium/MODEL_CARD>
- EnViT5 (mô hình nền của Student v2): <https://huggingface.co/VietAI/envit5-translation>
- MTet (bài báo được model card EnViT5 trích): <https://arxiv.org/abs/2210.05610>
- ONNX Runtime: <https://github.com/microsoft/onnxruntime>
- ML Kit Text Recognition v2: <https://developers.google.com/ml-kit/vision/text-recognition/v2/android>; điều khoản: <https://developers.google.com/ml-kit/terms>
