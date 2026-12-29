# Kiến trúc AppProduct

Tài liệu này mô tả thiết kế của app (khung app, STT, MT, TTS, hội thoại, lịch sử),
cập nhật theo code ngày 2026-10-07 (phần dịch: 2026-12-11, Student v2, DR-11). Bố cục theo mục 3.1 của dàn ý báo cáo
(`Documents/suggest báo cáo.docx`: người dùng → STT → MT → TTS → người dùng,
cùng model storage, runtime offline và xử lý lỗi) để dùng lại cho chương 3.

## 1. Luồng chính

```mermaid
flowchart LR
  A(["Người nói"]) -->|giọng nói| MIC["Micro<br/>16 kHz mono"]
  MIC --> VAD["VAD<br/>Silero"]
  VAD -->|đoạn có giọng| STT["STT<br/>VI: Zipformer · EN: Moonshine"]
  STT -->|text thô| POST["Xử lý sau STT<br/>làm sạch · lọc vô nghĩa"]
  KB["Bàn phím"] -->|text gõ| NORM
  IMG["Ảnh<br/>chụp · chọn · chia sẻ"] --> OCR["OCR<br/>ML Kit Latin (DR-10)"]
  OCR -->|text đọc được, người dùng sửa| NORM
  EXT["App khác<br/>bôi đen · chia sẻ chữ"] -->|text| NORM
  POST -->|văn bản nguồn| NORM["Chuẩn hoá đầu vào MT"]
  NORM --> MT["Translator<br/>Main-Core Student v2 T5<br/>(ONNX, 4-bit + phần dư 4-bit)"]
  MT -->|văn bản đích| PRE["Xử lý trước TTS<br/>lexicon · tách đoạn"]
  PRE --> TTS["TTS<br/>Piper VITS VI / EN"]
  TTS -->|PCM| SPK["Loa"]
  SPK -->|âm thanh bản dịch| B(["Người nghe"])
  POST -.-> H[("Lịch sử<br/>JSON, chỉ text")]
  MT -.-> H
```

- Chiều dịch luôn chọn rõ: thanh "[nguồn] ⇄ [đích]" ở màn Dịch nhanh; mỗi
  người một nút nói theo ngôn ngữ của mình ở màn Hội thoại. Không tự nhận diện
  ngôn ngữ.
- Bộ dịch là Main-Core Student v2 của Core 9th (A10/10, T5,
  [DR-11](decisions/DR-11_student_v2_core9.md)): một model cho cả hai chiều, chọn chiều
  bằng tiền tố `"en: "` / `"vi: "`, chạy offline bằng ONNX Runtime
  ([mt_package_v3.md](contracts/mt_package_v3.md)). Gói Student v1 (MarianMT, mỗi chiều
  một model, [mt_package_v2.md](contracts/mt_package_v2.md)) vẫn đọc được.
  Khi chưa dựng gói MT: không có bộ dịch, hiện banner và chỉ hiện câu gốc. Không tạo
  bản dịch giả.
- Model dừng ở giới hạn độ dài trước khi kết thúc câu thì app không sửa, không viết
  tiếp bản dịch mà gắn ⚠ "Bản dịch có thể chưa hết…" (R10). Thuật ngữ của glossary
  Core 9 (v50/r02, bản tạm) có trong bản dịch được gạch chân ở Dịch nhanh và Hội thoại;
  chạm vào mở chú thích (bản dịch thuật ngữ, hai định nghĩa). Màn Dịch nhanh còn có thẻ
  "Thuật ngữ trong bản dịch" (tối đa 6 mục gạch chân, rồi các mục không gạch chân kèm lý
  do). Khi bộ thuật ngữ không dùng được, Dịch nhanh báo dưới bản dịch, Hội thoại báo ở đầu
  khung chat. Chỉ để xem: không sửa bản dịch, không đưa
  vào đầu vào dịch ([DR-12](decisions/DR-12_danh_dau_thuat_ngu.md)). Câu gốc cũng
  được gạch chân như vậy, và app bổ sung từ mượn cùng phần giải thích riêng
  ([DR-13](decisions/DR-13_thuat_ngu_cau_goc_tu_muon.md)).
- Lịch sử lưu toàn bộ dạng text, không lưu audio; "Nghe lại" là TTS đọc lại text
  ([DR-06](decisions/DR-06_lich_su.md)).

## 2. Chuỗi xử lý văn bản

| Bước | Class | Việc |
|---|---|---|
| STT | `SttEngine.decode`, `splitForDecode` | Moonshine tiny (sherpa-onnx 1.13.8) trả chuỗi rỗng khi đoạn âm thanh ≥ 9,3 s (lỗi broadcast của ORT trong decoder, đo 2026-10-23), nên câu dài từng bị báo "Không nghe thấy giọng nói". Âm thanh dài hơn 8 s được cắt tại khung 32 ms yên nhất trong 2 s cuối mỗi đoạn rồi nhận dạng từng đoạn; zipformer-vi nhận dạng 60 s một lần, không cắt |
| Sau STT | `SttPostProcessor` | NFC, gộp khoảng trắng; zipformer-vi xuất chữ HOA nên chuyển thường theo locale vi rồi viết hoa chữ đầu (Moonshine giữ nguyên); bỏ từ đệm, gộp từ lặp ≥ 3 lần (bật/tắt, TN-03); bỏ kết quả rỗng hoặc chỉ có từ đệm |
| Đọc ảnh | `ImageTextReader`, `OcrText` | ML Kit trả khối và dòng; dòng trong khối nối bằng dấu cách, từ gạch nối cuối dòng được nối, mỗi khối một dòng, bỏ khối toàn ký hiệu; trong khối tiếng Việt đổi ä/ö/ü… về chữ có dấu ngã ([DR-10](decisions/DR-10_dich_anh_ocr.md)) |
| Trước MT | `MtInputNormalizer` (`phase01_nfc_whitespace_v1`) | Luôn chạy, không tắt được (R01); parity với `norm()` Phase 01 của Core; gói v3 vẫn khai chuẩn này ở `input_normalization` và app kiểm khi mở gói ([mt_package_v3.md](contracts/mt_package_v3.md) §3) |
| MT | `MtStep.translateLines` (`TurnRunner.kt`), `Segmenter`, `T5Tokenizer` (BPE Kotlin, khớp `T5TokenizerFast`), `T5Engine` | Chữ nhiều dòng dịch từng dòng rồi ghép lại (tiêu đề không dính vào đoạn văn); đoạn quá 500 id nguồn (gồm tiền tố và `</s>`) tách theo câu rồi dấu cách, không tách trong URL/code, không bỏ nội dung (R09); thêm tiền tố `"en: "` (EN→VI) / `"vi: "` (VI→EN), một model cho hai chiều; encoder chạy một lần mỗi đoạn, decoder từng bước có KV cache, greedy như Core 9 (`max_new_tokens` 391) với giới hạn R10 `min(391, 2 × số id nguồn + 20)`: chạm giới hạn mà chưa có `</s>` thì kết quả "chưa kết thúc" (`TranslationResult.unfinished`), không thêm `</s>`, không viết tiếp; bỏ tiền tố đầu ra `vi:`/`en:`, R11 gộp lặp, nối các đoạn |
| Sau MT | `TextRules.checkOutput`, `MtStep`; `Glossary.marks`, `TermDisplay`, `TermMarkedText`, `TermsCard` | R12 chặn bản dịch sai cấu trúc (rỗng, mất URL, e-mail, code, mã HTTP, kể cả khi URL, e-mail, đường dẫn hay code bị dính thêm chữ hay số như 192.168.1.10 → 192.168.1.100 và mã HTTP bị thêm chữ số, `TextRules.wholeIn`; nêu tên ký hiệu điều khiển hay ký tự mô hình không đọc hoặc không viết lại được nếu đó là lý do, `TurnRunner.unwritableInLost`), R08 báo thuật ngữ bị mất và ký hiệu làm đổi nghĩa mà mô hình không đọc được (`T5Tokenizer.unreadable`: ₫ € × ≥ ° µ…), R10 gắn ⚠ "Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài trước khi kết thúc câu.", R11 báo đã gộp lặp; sự kiện R08/R10/R12 ghi vào nhật ký rule (Cài đặt → Nhật ký rule dịch); bước này không sửa bản dịch. Tra glossary Core 9 trên bản dịch hiển thị (sau R11, từng dòng, ngôn ngữ đích) ở Dịch nhanh và Hội thoại: gạch chân, chạm mở chú thích, thẻ "Thuật ngữ trong bản dịch" ở Dịch nhanh; chỉ để xem (DR-12) |
| Trước TTS | `TtsTextNormalizer` (lexicon `assets/text/tts_lexicon_vi.tsv`, `chunks()`) | Lexicon IT cho giọng Việt (bật/tắt, TN-07); viết tắt HOA đọc theo tên chữ cái; `3.12` → "3 chấm 12" / "3 point 12"; tách camelCase, snake_case; tách câu tại dấu câu rồi ≤ 25 từ |

## 3. Lưu model và runtime offline

```mermaid
flowchart TB
  subgraph APK["APK (một bản, không quyền Internet)"]
    AAR["sherpa-onnx 1.13.8 AAR<br/>ONNX Runtime và espeak-ng link tĩnh"]
    MODELS["assets/models/<br/>manifest.json, VAD, STT, TTS, espeak-ng-data"]
    MTPKG["assets/mt/ (gói v3)<br/>manifest.json, model.onnx lưu không nén,<br/>tokenizer, golden, glossary.json"]
    ORT["onnxruntime-android 1.30.0"]
    OCRM["ML Kit Text Recognition 16.0.1<br/>libmlkit_google_ocr_pipeline.so<br/>assets/mlkit-google-ocr-models/"]
  end
  OCRM --> OCRR["ImageTextReader<br/>tạo bộ đọc mỗi ảnh rồi đóng"]
  MODELS --> MM["SpeechEngines<br/>nạp theo màn, mỗi lần 1 model"]
  AAR --> ENG["Engine sherpa-onnx<br/>VAD · STT_VI · STT_EN · TTS_VI · TTS_EN"]
  MM --> ENG
  MODELS -->|copy espeak-ng-data một lần, không tải mạng| FS["Bộ nhớ trong của app"]
  FS --> ENG
  MTPKG --> PROV["CoreMtProvider<br/>chọn engine theo schema của manifest"]
  PROV -->|schema 3| CMT["T5Translator<br/>luồng mt, 1 T5Engine cho cả hai chiều<br/>model.onnx ánh xạ thẳng từ APK"]
  PROV -.->|schema 2, gói cũ| MAR["MarianTranslator<br/>1 MarianEngine mỗi chiều"]
  ORT --> CMT
  ORT -.-> MAR
  MTPKG -->|glossary.json| GL["Glossary<br/>gạch chân + chú thích, thẻ thuật ngữ,<br/>chỉ hiển thị"]
```

- **Model trong APK:** mọi model nằm trong assets, không tải lần đầu. File do
  `tools/fetch_artifacts.py` tải trên PC theo `artifacts.lock.json` (kiểm
  SHA-256) và sinh `assets/models/manifest.json`. App đọc vai trò model từ
  manifest này, không hardcode tên file. Gói MT `assets/mt/` (362,4 MB) do
  `tools/mt/package_mt.py --source core9` dựng từ bàn giao của Core 9 (kiểm hash
  handoff, manifest candidate, glossary), ghi `manifest.json` schema 3.0.
- **Runtime:** `sherpa-onnx-static-link-onnxruntime-1.13.8.aar` (vendored, ghim
  SHA-256, không commit). ONNX Runtime link tĩnh vào JNI của sherpa nên app thêm
  `onnxruntime-android` 1.30.0 cho bộ dịch mà không trùng thư viện (chỉ phải bỏ file
  32-bit thừa trong AAR sherpa). Ghim 1.13.x vì bản 2.0 bỏ espeak-ng.
- **Bộ dịch:** `CoreMtProvider` đọc `assets/mt/manifest.json` một lần và chọn engine theo
  schema: 3 → `T5Translator`, 2 → `MarianTranslator` (gói Student v1 cũ vẫn chạy).
  `T5Translator` giữ một `T5Engine` (một phiên ONNX Runtime) cho cả hai chiều; nạp, dịch,
  giải phóng chạy tuần tự trên luồng "mt" nên không chồng nhau. Model được nạp khi có
  `prepare` hoặc `translate` mà chưa có model: khi Dịch nhanh hay Hội thoại hiện ra,
  `TranslatorRegistry.retainOnly` nạp nền chiều cần dùng; hai chiều dùng chung model nên
  chuyển màn hay đổi chiều không nạp lại. Nhả mọi chiều cùng lúc (app vào nền hoặc thiếu
  RAM: `onTrimMemory`, `onLowMemory`; Kiểm tra máy này) thì giải phóng ngay; nhả lẻ chiều
  cuối cùng (đổi chiều ở Dịch nhanh: `retainOnly` nhả chiều cũ ngay trước khi nạp chiều
  mới) thì giữ model thêm 3 s, hết 3 s mà không chiều nào cần mới giải phóng.
  `mt/model.onnx` được ánh xạ thẳng từ APK (`AssetManager.openFd` → `MappedByteBuffer`),
  không chép ra bộ nhớ trong; chỉ khi gặp bản build nén model, `T5ModelFiles` mới chép
  một lần ra `noBackupFilesDir/mt/` (kiểm kích thước và SHA-256). RAM đo trên emulator
  Pixel_10a (2026-12-11, chưa đo máy thật): 885 MB PSS ở Hội thoại khi đã nạp đủ 4 mô hình giọng nói và mô hình
  dịch (Student v1 với 4 + 2 mô hình: 797 MB).
- **Đóng gói:** model để nén trong APK (giải nén khi nạp, chạy nền), trừ `mt/model.onnx`
  (360,0 MB) lưu không nén (`androidResources.noCompress` trong `app/build.gradle.kts`)
  để ánh xạ thẳng từ APK; `tools/check_apk.py` báo lỗi nếu file này bị nén. Bản release dùng R8 với keep rule
  `com.k2fsa.sherpa.onnx.**`, `ai.onnxruntime.**`; `GIT_SHA` trong `BuildConfig`; task Gradle
  `verifyArtifacts` báo lỗi rõ khi chưa chạy script tải model.
- **ABI:** `arm64-v8a` và `x86_64` (emulator), bật ABI split. Không hỗ trợ máy
  32-bit.

## 4. Bản build

Từ 2026-10-07 chỉ còn **một bản** (bỏ flavor `dev` dùng ML Kit,
[DR-09](decisions/DR-09_thu_gon_app.md)):

| | Giá trị |
|---|---|
| applicationId | `vn.viettechtrans.app` |
| Quyền | Chỉ `RECORD_AUDIO` (Dịch ảnh dùng Photo Picker và app máy ảnh qua `FileProvider`, không cần quyền ảnh hay CAMERA). INTERNET và ACCESS_NETWORK_STATE bị xoá bằng `tools:node="remove"` trong `src/main/AndroidManifest.xml` (kể cả khi thư viện kéo vào) |
| Bộ dịch | Main-Core MT trong `assets/mt/`: gói v3 Student v2 `vtt-core9-a10-q44_b16c` (`tools/mt/package_mt.py --source core9`); thiếu gói thì không có bộ dịch (banner, chỉ hiện câu gốc) |
| Lệnh | `:app:testDebugUnitTest`, `:app:assembleRelease "-Pvtt.abis=arm64-v8a,x86_64"` |

## 5. Thành phần trong code (module `:app`)

| Package | Vai trò |
|---|---|
| `mt/` | `Lang`, `Direction`, `Translator` (`TranslationResult.unfinished` cho R10), `MtInputNormalizer`, `MtPackage` (giao diện chung gói v2/v3), `MtPackageManifest` + validator (v2), `MtPackageV3.kt` (`MtPackageManifestV3` + `MtPackageV3Validator`), `Segmenter` (R09, dùng chung v2/v3), `CoreMtProvider` (chọn engine theo schema), `TranslatorRegistry` |
| `mt/t5/` | Student v2 (gói v3): `T5Tokenizer` (BPE Kotlin như `T5TokenizerFast`), `T5Engine` (ONNX Runtime: encoder một lần, decoder từng bước có KV cache, cap R10, R11), `Greedy` (`greedyDecode`, `GreedyParams`), `T5Translator` (một engine cho hai chiều, luồng "mt"), `T5ModelFiles` (chép model ra bộ nhớ trong khi bản build nén nó) |
| `mt/glossary/` | `Glossary` (= `core9.phase03.lookup.lookup` của Core: tìm thuật ngữ trong bản dịch, `termsFound`), `GlossaryLoader`/`GlossaryStatus` (kiểm SHA-256 và các trường theo manifest; Ready hoặc Unavailable kèm lý do), `TermMarks.kt` (`Glossary.marks` tra từng dòng, `TermDisplay` quyết định gạch chân, `GlossaryTrace` log `VttGlossary`; DR-12), `PyUnicode` (các hàm chuỗi Python mà phép tra của Core dùng: casefold, combining, isalnum) |
| `mt/marian/` | Gói v2 (Student v1, MarianMT), giữ để vẫn đọc được gói cũ: `SentencePiece`, `MarianTokenizer`, `MarianEngine` (ONNX Runtime), `BeamSearch`, `MarianTranslator`; `OutputCleanup` (R11) dùng chung với `T5Engine` |
| `speech/` | `SpeechEngines` (nạp/giải phóng engine sherpa-onnx), `Listener` + `ListenSession` (VAD, hết lượt), `Speaker`, `EspeakDataInstaller`, `ModelManifest` |
| `audio/` | `MicRecorder`, `PcmPlayer` |
| `text/` | `SttPostProcessor` (làm sạch, lọc vô nghĩa), `TtsTextNormalizer` |
| `turn/` | `ConversationReducer` (`reduce(state, event)` thuần, test trên JVM), `TurnRunner` (nghe → làm sạch → dịch → đọc) + `MtStep` (R01 từng dòng, dịch, R12/R08, ghi chú R08/R10/R11, nhật ký rule), `TurnTimings` |
| `history/` | `ConversationStore`: mỗi cuộc trò chuyện một file JSON; `ConversationTranscript`: cả cuộc dạng chữ để chia sẻ |
| `ocr/` | `ImageTextReader` (giải mã ảnh, ML Kit, ảnh xem trước, Uri ảnh chụp), `OcrText` (văn bản cho bộ dịch, khối và vị trí), `ImageOverlay` + `OverlayColors` (vẽ bản dịch lên ảnh) |
| (gốc) | `Incoming` (chữ hay ảnh từ app khác, lối tắt), `AppPrefs` (tốc độ đọc, công tắc chú thích thuật ngữ IT) |
| `diagnostics/` | `DeviceCheck` (Cài đặt → Kiểm tra máy này); `Diagnostics.kt` ghi lý do thoát và lỗi gần nhất |
| `ui/` | Compose: Hội thoại (+ ngăn ☰ `HistoryDrawer`), Dịch nhanh (+ thẻ "Thuật ngữ trong bản dịch" `ui/translate/TermsCard.kt`, chỉ hiển thị), Cài đặt, Hướng dẫn; `ui/common/TermMarkedText.kt`: bản dịch có gạch chân thuật ngữ và chú thích khi chạm, dùng ở Dịch nhanh và Hội thoại (DR-12) |

DI thủ công (`AppContainer`); kotlinx.serialization; coroutines.

## 6. Luồng chạy (thread)

| Luồng | Việc |
|---|---|
| main | Chỉ UI |
| Thu âm | Đọc `AudioRecord` (VOICE_RECOGNITION, 16 kHz mono) |
| Phát âm | Ghi `AudioTrack` |
| Engine giọng nói | Mỗi engine (VAD, STT, TTS) chạy trên dispatcher riêng; một luồng TTS cho cả hai giọng vì espeak-ng giữ trạng thái toàn cục |
| Bộ dịch | Một luồng "mt" chạy tuần tự việc nạp, dịch, giải phóng; ONNX Runtime 2 luồng intra-op cho model chung hai chiều (gói v2: 2 luồng mỗi chiều) |
| Đọc ảnh | Giải mã và ML Kit trên `Dispatchers.Default`; ảnh xem trước trên `Dispatchers.IO`; vẽ ảnh dịch trên `Dispatchers.Default` |
| ViewModel | Reducer chạy tuần tự trên main; effect chạy trong coroutine |
| IO | Lưu lịch sử (`Dispatchers.IO` + `Mutex`), copy espeak-ng-data |

## 7. Model nạp theo màn hình

| Màn | Bộ model |
|---|---|
| Dịch nhanh (chiều d) | VAD, STT[nguồn của d], TTS[đích của d], MT[d] |
| Hội thoại | VAD, STT_VI, STT_EN, TTS_VI, TTS_EN, MT cả hai chiều |

- Khi màn hiện ra, `retainOnly` giải phóng model ngoài bộ và nạp nền các model còn thiếu,
  mỗi lần một model.
- Gói v3 chỉ có một model dịch: MT[d] và MT cả hai chiều là cùng một model, nên chuyển
  giữa hai màn hay đổi chiều không nạp lại (mục 3, **Bộ dịch**).
- `TRIM_MEMORY_BACKGROUND` trở lên, `TRIM_MEMORY_RUNNING_CRITICAL` hoặc low memory:
  dừng đọc và giải phóng hết (`VttApplication.onTrimMemory`).

## 8. Xử lý lỗi

Bảng đầy đủ (E-01…E-34, kèm việc người dùng cần làm):
[bao_cao/quy_trinh_va_xu_ly_loi.md](bao_cao/quy_trinh_va_xu_ly_loi.md). Tóm tắt:

| Tình huống | App làm gì |
|---|---|
| Không nghe thấy giọng | 6 s không có giọng thì báo "Không nghe thấy giọng nói" |
| Chỉ có từ đệm | Bỏ, không tạo câu |
| Nhận sai | Bấm ✎ trên câu, sửa, "Dịch lại"; câu được thay (nhãn "đã sửa") |
| Quá dài | Lượt tối đa 60 s thì tự kết thúc; chữ gõ tối đa 500 ký tự hiển thị (khoá gửi, không cắt chữ, R02); câu > 500 `source_ids` tách theo câu rồi dấu cách, không tách trong URL/code (R09); model dừng ở giới hạn độ dài trước khi kết thúc câu thì giữ nguyên bản dịch, gắn ⚠ "Bản dịch có thể chưa hết…" và ghi nhật ký (R10) |
| MT chậm | Sau 10 s báo "Mô hình dịch chưa phản hồi…" |
| MT lỗi | Câu có nhãn "dịch lỗi", sửa và dịch lại được |
| Bản dịch không hợp lệ (R12) | Không hiện bản dịch; bong bóng giữ lý do (nêu ký hiệu điều khiển hay ký hiệu mô hình không đọc hoặc không viết lại được nếu có, như `≥`, `…` trong code), sửa và dịch lại được |
| Ký hiệu mô hình dịch không đọc được (₫ × ≥ ° µ ü…) hoặc số mũ sau chữ số đọc thành chữ số, chữ cái bình thường (2³² → 232, 2ˣ → 2x) | Vẫn hiện bản dịch của mô hình, gắn ⚠ "Câu có ký hiệu mô hình dịch không đọc được hoặc đọc sai…" và ghi nhật ký (R08); emoji, gạch dài, ngoặc cong, số mũ sau chữ cái (m², CO₂) thì không báo |
| Chưa có quyền mic | "Cần quyền micro để nói. Bạn vẫn gõ được." |
| Chưa có bộ dịch | Banner "Chưa có mô hình dịch trong bản cài này…", chỉ hiện câu gốc; không có bản dịch giả |
| Cuộc trò chuyện đủ 500 câu | Báo, gợi ý bấm ＋ |

## 9. Máy trạng thái lượt nói

- **Trạng thái:** `Idle | Listening(p, t) | Processing(p, t) | Speaking`, cộng tập
  lượt chạy nền (lượt bị cắt).
- **Nút nói:** chạm để bắt đầu, chạm lại để dừng. Lượt cũng tự kết thúc khi im
  lặng 1,5 s hoặc đủ 60 s.
- **Half-duplex:** mic tắt khi TTS đọc; chạm để dừng đọc.
- **Chen lời chỉ theo cách Cắt** (quy tắc Chờ và luân phiên tự động đã bỏ, DR-09):

| Tình huống | App làm gì |
|---|---|
| B chạm khi A đang nói | Lượt A chạy nền (vẫn STT → MT → lưu, nhưng không phát, nhãn "chưa phát"). Mic chuyển sang B ngay |
| Ai đó chạm khi TTS đang đọc | Dừng đọc (nhãn "bị ngắt"), mở mic cho người chạm |
| TTS đọc xong | Về Idle |
| Sửa câu (✎) khi Idle hoặc đang đọc | Dừng đọc nếu có, thay câu gốc (qua rule R01–R07 như chữ gõ), dịch lại; không tự đọc, bấm 🔊 để nghe (R13) |
| Gõ câu (⌨) | Qua rule R01–R07 (giữ nguyên R03/R04, hỏi R06 khi có vẻ là ngôn ngữ kia), dịch, kiểm tra R08/R12; không tự đọc, dòng thời gian chỉ "MT … ms" (R13) |
| Sửa câu khi đang nghe hoặc đang dịch | Báo "Đợi lượt đang nói hoặc đang dịch xong rồi sửa" |
| Chuyển cuộc trò chuyện (＋, mở cuộc khác) | Dừng mic và đọc, về Idle; kết quả muộn của cuộc cũ bị bỏ |

Màn Dịch nhanh dùng một người và luôn theo quy tắc Cắt. Nói chồng (người kia nói vào
lúc mic của A đang mở) không tách được với một micro: lời nói đó vào lượt của A; ghi
rõ trong Hướng dẫn.

**Bất biến**, kiểm bằng fuzz test 10 000 chuỗi sự kiện:

1. Mic mở thì không có TTS phát.
2. Tối đa một người ở trạng thái `Listening`.
3. Mỗi lượt kết thúc đúng một lần và được lưu tối đa một lần.
4. Lượt đã bỏ phát thì không bao giờ phát.

## Cập nhật 2026-10-07: thu gọn app

- Màn chính là **Hội thoại** (khung chat): bong bóng Việt bên trái, Anh bên phải;
  dưới cùng 🎤 Tiếng Việt · ⌨ · 🎤 English. Mỗi câu có 🔊 nghe lại và ✎ sửa.
- **☰** mở danh sách cuộc trò chuyện (Hôm nay / Hôm qua / 7 ngày / 30 ngày / Cũ hơn,
  đổi tên, xoá), Dịch nhanh, Hướng dẫn, Cài đặt. **＋** tạo cuộc mới.
- Đã bỏ: thanh điều hướng dưới, màn Thực nghiệm, bố cục chia đôi, luân phiên tự động,
  quy tắc Chờ, bản `dev` ([DR-09](decisions/DR-09_thu_gon_app.md)). Bản 2026-10-02
  ở [DR-05](decisions/DR-05_hoi_thoai_chen_loi.md) giữ để tham khảo.

## Cập nhật 2026-11-26: dịch ảnh, dùng từ app khác, hướng dẫn lượt nói

Ba yêu cầu của người dùng: dịch bằng hình ảnh; thêm chức năng đơn giản mà đa dạng; làm rõ quy trình khi nói chuyện.

**Dịch ảnh** ([DR-10](decisions/DR-10_dich_anh_ocr.md)). Màn Dịch có **Chụp ảnh** và **Chọn ảnh** hai bên nút micro.
Chữ đọc được vào ô (cùng ảnh nhỏ, số dòng, thời gian đọc) rồi dịch như chữ gõ (R01–R07, không tự đọc theo R13).
Đo trên 8 ảnh thử: CER tiếng Việt 0,7 %, tiếng Anh 0 % (`evidence/phase04/ocr_mlkit_v1`).
Sau khi dịch, `ImageOverlay` vẽ bản dịch lên ảnh, đúng chỗ từng khối chữ (thẻ "Bản dịch trên ảnh", DR-10 §12). Dòng i
của bản dịch ứng với khối i, vì ô nhập có mỗi khối một dòng và `TurnRunner` dịch từng dòng.

**Lối vào từ app khác** (`Incoming`, `MainActivity` `singleTop` + `onNewIntent`, `AppNav` chuyển sang màn Dịch):

| Lối vào | Intent | App làm gì |
|---|---|---|
| Bôi đen chữ → "Dịch (VietTechTrans)" | `ACTION_PROCESS_TEXT` | Mở màn Dịch với đoạn chữ và dịch |
| Chia sẻ chữ → "Dịch bằng VietTechTrans" | `ACTION_SEND text/plain` | Như trên |
| Chia sẻ ảnh | `ACTION_SEND image/*` | Đọc chữ trong ảnh rồi dịch |
| Nhấn giữ biểu tượng app → Dịch ảnh / Dịch nhanh | lối tắt tĩnh `res/xml/shortcuts.xml` | Mở bộ chọn ảnh / mở màn Dịch |

Chiều dịch không tự đổi: chữ có vẻ là ngôn ngữ kia thì hỏi như R06.
Màn Dịch chỉ nhận yêu cầu khi đang ở trạng thái RESUMED (`repeatOnLifecycle`): lối tắt của launcher luôn xoá task cũ,
và màn Dịch của activity sắp bị huỷ (đã tạm dừng) không được lấy mất yêu cầu trước activity mới (lỗi tìm thấy khi thử
trên emulator 2026-11-26: mở lối tắt Dịch khi đang ở màn Dịch thì app về màn Hội thoại).

**Dùng kết quả** (`ui/common/TextActions.kt`): dưới bản dịch có Sao chép, Chia sẻ, Phóng to (toàn màn hình, chữ lớn, nút
xoay 180° cho người ngồi đối diện); trong Hội thoại chạm vào bản dịch để phóng to; ô nhập có nút dán; ☰ → ⋮ → Chia sẻ
gửi cả cuộc trò chuyện dạng chữ (`ConversationTranscript`). Cài đặt → **Giọng đọc**: Chậm 0,8 / Bình thường 1,0 /
Nhanh 1,2 (tham số `speed` của sherpa-onnx, lưu trong `SharedPreferences`).

**Hướng dẫn lượt nói** (`ui/conversation/TurnGuide.kt`). `guideOf(phase, messages)` suy ra từ máy trạng thái lượt nói
(mục 9) đang ở bước nào và ai nói tiếp:

| Trạng thái | Bước sáng | Dòng cho người đang dùng | Dòng cho người kia |
|---|---|---|---|
| Chưa có câu nào | — | Người nói trước chạm nút ngôn ngữ của mình | (tiếng Anh, cùng nội dung) |
| `Listening(p)` | Nghe | Mời nói; im 1,5 s hoặc chạm lại nút | Người kia đang nói, vui lòng chờ |
| `Processing(p)` | Dịch | Đang nhận dạng và dịch câu của bạn | Đang dịch, vui lòng chờ |
| `Speaking` | Đọc | App đang đọc cho người kia; chạm micro để ngắt | Nghe bản dịch rồi chạm nút của mình để trả lời |
| `Idle` sau một câu | — | Đến lượt người kia trả lời | Đến lượt bạn: chạm nút để trả lời; nút micro của họ ghi "Đến lượt bạn / Your turn" |

Cuộc trò chuyện trống hiện thẻ **Cách nói chuyện qua app** (6 luật, song ngữ); nút ⓘ ở thanh trên mở lại bất cứ lúc nào.
Luật và hướng dẫn không chặn thao tác nào: máy trạng thái và quy tắc Cắt giữ nguyên.

## Cập nhật 2026-12-11: bộ dịch Student v2 (Core 9th A10/10)

Core cập nhật lần thứ 9; app đổi bộ dịch cho phù hợp ([DR-11](decisions/DR-11_student_v2_core9.md)). Mục 1–8 ở trên
đã sửa theo thiết kế mới. Khác với Student v1:

- **Model:** MarianMT mỗi chiều một model → T5 A10/10 (10 + 10 lớp, 242 065 152 tham số), một model cho hai chiều, chọn
  chiều bằng tiền tố; beam 4 / 6 → greedy như Core 9.
- **Gói:** v2 → v3 `vtt-core9-a10-q44_b16c` 2.0.0, 362,4 MB ([mt_package_v3.md](contracts/mt_package_v3.md));
  `model.onnx` 360,0 MB: mọi lớp Linear và `lm_head` 4-bit + phần dư 4-bit khối 16, embedding 8-bit khối 64; phép nhân
  ma trận chỉ dùng kernel 4-bit (có kernel NEON cho mọi máy ARM64, kể cả máy không có dotprod). App vẫn đọc được gói v2.
- **APK:** `mt/model.onnx` lưu không nén và ánh xạ thẳng từ APK, không có bản chép trong bộ nhớ trong. APK release
  arm64-v8a khoảng 521 MB, x86_64 khoảng 531 MB (Student v1 arm64: khoảng 309 MB).
- **Giao diện:** ghi chú R10 "Bản dịch có thể chưa hết…" khi model dừng ở giới hạn độ dài; thẻ "Thuật ngữ trong bản
  dịch" ở màn Dịch nhanh, chỉ hiển thị.
- **Emulator Pixel_10a** (Android 17, x86_64, 4 GB RAM; chỉ kiểm chức năng và ước lượng): nạp MT 2,9 s; câu thường
  145–671 ms (trung vị khoảng 300 ms); so với Student v1 trên cùng bộ case thì từ ngang bằng đến chậm hơn khoảng 2 lần
  tuỳ lần đo (`evidence/phase04/mt_rules_v1_core9/speed_vs_v1.json`), trên 20 câu mẫu của "Kiểm tra máy này" thì chậm hơn
  1,8–2,8 lần (445 / 505 ms và 395 / 384 ms ở hai đợt đo, so với 157 / 215 ms); RAM 885 MB PSS ở Hội thoại (Student
  v1, 2026-10-07: 797 MB). Chưa đo trên máy ARM thật: cần chạy "Kiểm tra máy này" trên điện thoại.
