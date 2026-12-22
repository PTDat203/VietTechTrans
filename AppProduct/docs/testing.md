# Kiểm thử

Lệnh chạy trong `AppProduct/` (PowerShell, đặt `JAVA_HOME` và `ANDROID_HOME` như README).
`JAVA_HOME` phải là Temurin 21 như README. JBR 25 của Android Studio làm tiến trình test văng
(`EXCEPTION_ACCESS_VIOLATION` trong `msvcp140.dll` khi ONNX Runtime khởi tạo, ghi lại 2026-10-22).
Từ 2026-10-07 chỉ còn một bản build (DR-09), không còn task theo flavor.

## 1. Test JVM (không cần emulator)

```bat
gradlew.bat :app:testDebugUnitTest
```

JVM chạy test có heap 2 GB (`maxHeapSize` trong `app/build.gradle.kts`): với 512 MB mặc định của Gradle, bộ đủ hết heap
(`Java heap space`) ở `AppSmokeTest` sau các test parity T5 (2026-12-11).

Kết quả ngày 2026-10-07: 67/67 test qua. Ngày 2026-10-22: 74/74 (thêm `TermProtectorTest`, DR-07 §15). Ngày 2026-10-23:
85/85 sau chính sách rule dịch text v1 (DR-07 §16): thêm `mt/rules/` và các test policy, bỏ `TermProtectorTest` và
`VietnameseDiacriticsTest` vì đã gỡ code tương ứng. Sau đợt rà soát đối kháng: 90/90. Ngày 2026-11-26 (Dịch ảnh, lối vào
từ app khác, hướng dẫn lượt nói): 108/108 (thêm `OcrTextTest`, `IncomingTest`, `TurnGuideTest`, `ConversationTranscriptTest`).
Sau khi thêm dịch trên ảnh (DR-10 §12): 111/111. Ngày 2026-12-11 (Student v2, DR-11): 187 test, 0 lỗi, 7 bỏ qua
(5 test `MarianGoldenTest` và 2 test `MarianTokenizerParityTest` cần gói v2, nên bỏ qua khi gói cài là v3); thêm các test
`mt/t5/`, `mt/glossary/`, `MtPackageV3Test`, `TurnRunnerTest`, `TermsCardTest`. Sau đó thêm
`AppSmokeTest.doubleTapOnBackKeepsTheConversation` và chạy riêng `AppSmokeTest`: 8/8; chạy lại cả bộ: 188 test, 0 lỗi,
7 bỏ qua (vẫn 7 test Marian trên). Sau hai đợt rà soát đối kháng (ký hiệu tokenizer không đọc được ở R08/R12, ký hiệu
điều khiển trong R12, thẻ thuật ngữ theo từng dòng, literal dính ký hiệu ở cuối, lý do R12 trên bong bóng và trong lịch
sử): 196 test, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên). Sau đợt rà soát thứ ba (literal gõ riêng dính emoji ở R03,
emoji mới hơn bộ Unicode của máy, R12 vẫn nêu dấu đổi cách vẽ trong code, giá trị ngay sau `=`, ViewModel giữ lý do R12):
199 test, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên); `TextRulesCalibrationTest` với q4r và với `-Pvtt.rulesData=core9` ra
`calibration.json` và `calibration_cases.jsonl` trùng từng byte với `evidence/phase04/mt_rules_v1/` và `mt_rules_v1_core9/`.
Sau đợt rà soát thứ tư (giữ cả chuỗi giá trị sau `=` như `--sep='•'`, `--icon=❤️`; chat kiểu `Gia=150k😍` không còn bị coi
là code; R03 chỉ giữ URL, đường dẫn ổ đĩa, flag có giá trị gõ riêng mà mẫu chạy qua dấu dính ở cuối; R12 nêu cả ký tự mô hình đọc thành ký tự khác
như `…` trong `fetch(…)` và ghi ký tự không hiện ra dạng `U+200D`; emoji vừa là dấu toán không còn ghi chú R08): 202 test,
0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên); hai lần chạy `TextRulesCalibrationTest` trên vẫn trùng từng byte với evidence.
Sau đợt rà soát thứ năm (IPv4 trước dấu chấm cuối câu vẫn là địa chỉ; số tiền không còn là địa chỉ, `k:/` trong chat và
`--hết--` không còn là literal; số mũ sau chữ số có ghi chú R08; `▁` được tính là ký tự đọc thành ký tự khác; thông báo R12 bọc tên viết từ
phải sang trái): 209 test, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên); hai lần chạy hiệu chỉnh vẫn trùng từng byte với
evidence. Sau đợt rà soát thứ sáu (R12 đòi literal đứng nguyên trong bản dịch; gạch đôi quanh lời văn không phải flag;
ổ đĩa chữ thường có tên bắt đầu bằng dấu vẫn là đường dẫn; R08 tính cả số mũ dạng chữ, bỏ qua công thức trong ngoặc và
đuôi số thứ tự; thông báo R12 ghi rõ chữ cái kèm U+FE0F, ký tự trống, tối đa 4 ký tự ẩn mỗi cụm): 210 test, 0 lỗi,
7 bỏ qua (vẫn 7 test Marian trên); hiệu chỉnh Core 9 vẫn trùng từng byte với `mt_rules_v1_core9/`, hiệu chỉnh q4r thêm
2 câu R12 (`digiKam` → `digiKamName`) nên `mt_rules_v1/` được ghi lại. Sau đợt rà soát thứ bảy (tên miền không bị cắt
trước `.nhãn` như `dantri.com.vn`; output giữ nguyên câu nguồn không bao giờ mất literal, kiểm trên mọi câu Validation;
mũi tên `-->` không đóng cặp gạch; ký hiệu ASCII kèm ký tự ẩn được ghi rõ trong thông báo R12): 212 test, 0 lỗi, 7 bỏ
qua (vẫn 7 test Marian trên); hai lần chạy hiệu chỉnh trùng từng byte với evidence. Sau đợt rà soát thứ tám đến thứ
mười (địa chỉ dừng trước từ mở đầu câu sau gõ liền không cách như `example.com.Sau đó`, `example.com.I think`,
`example.com.Bật/Tắt`, còn tên lớp `java.io.File`, mã quốc gia `www.lazada.com.my`, khóa `info.app.name=…`,
`info.app.Name=…` vẫn nguyên khối; cổng vẫn thuộc địa chỉ ở `localhost:3000.Sau đó`,
`dantri.com.vn:8080.Sau đó`; mã HTTP dính chữ số phiên bản `HTTP/1.1404` không bị coi là mất):
212 test, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên); hai lần chạy hiệu chỉnh trùng từng byte với evidence, không câu
Validation nào có địa chỉ đứng trước từ gõ liền.
Ngày 2026-12-20 (đánh dấu thuật ngữ IT và chú thích khi chạm, DR-12): cả bộ 229 test, 0 lỗi, 7 bỏ qua. Sau đợt sửa theo
kiểm tra mâu thuẫn (Hội thoại báo không khả dụng, không dùng mark của bản dịch khác, trace có mã request và definitions,
đọc tệp glossary theo manifest), chạy lại cả bộ: 233 test, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian trên). Thêm
`TermMarksTest` (7), `GlossaryLoaderTest` (3), `ConversationTermMarksTest` (4), `TermMarkedTextTest` (5); thêm 1 test vào
`TermsCardTest` và 1 test vào `GlossaryAssetTest`. Cùng ngày, sau khi thêm `NON_IT_SENSE` (platform, transfer) và lần
kiểm tra mâu thuẫn thứ hai (link của chú thích dựng lại sau mỗi lần tra), chạy lại cả bộ: vẫn 233 test, 0 lỗi, 7 bỏ qua.

| Package | Nội dung | Mốc |
|---|---|---|
| `mt/` | `DirectionTest`; parity `MtInputNormalizer` với `core_norm_parity.json`; `MtPackageManifest` v2 và validator | M1 |
| `mt/` | `MtPackageV3Test` (12 test): đọc manifest schema 3.0 ([mt_package_v3.md](contracts/mt_package_v3.md) mục 3); `MtPackageV3Validator` bắt từng lỗi (trường của gói như id, phiên bản, kiến trúc T5, runtime và ABI; số lớp và head của model; tokenizer và id đặc biệt; greedy; tiền tố `"en: "`/`"vi: "` và `vi:`/`en:`; một model cho cả hai chiều; giới hạn đầu vào; `files[]`; glossary; `core_refs`); giao diện chung `MtPackage` của v2 và v3; `CoreMtProvider.parse` chọn theo schema (3 → T5, 2 → Marian, khác thì báo lỗi) | 2026-12-11 (DR-11) |
| `mt/rules/` | `TextRulesTest` (19 test): bảng "Bộ test bắt buộc" của chính sách rule dịch text v1 (R02–R08, R12), cả 41 case của `assets/text/mt_rule_cases_v1.json`, các ca tìm thấy khi rà soát (biểu tượng cảm xúc, lệnh trùng từ thường như "brew install node" / "brew coffee", "I love phở" gõ ở chiều Anh) và bộ lọc ký hiệu không đọc được của bổ sung R08 (`TextRules.unreadableSymbols`: giữ tiền tệ, dấu toán, đơn vị, chữ cái; bỏ gạch ngang, ngoặc kép cong, emoji, kể cả emoji vừa là dấu toán như `◾`, `↔️`, còn `↔` viết thường thì giữ); dấu câu, ký hiệu hay emoji dính sát cuối URL, đường dẫn, flag không thuộc literal (`…/docs👍`, `«…/a»`, `…/docs…`, cả ký tự bộ Unicode của máy chưa biết và ký tự dùng riêng), chữ cái như `ü` thì vẫn thuộc, cả chuỗi dấu bắt đầu ngay sau `=` cũng vậy (`--sep=•`, `--sep='•'`, `--sep="•"`, `--icon=❤️` giữ trọn emoji, `?flag=🇻🇳`; bản dịch làm mất giá trị thì R12 từ chối), khung keycap sau chữ số thì không (`--level=2️⃣` → `--level=2`); URL có scheme, `www.` hay đường dẫn, đường dẫn ổ đĩa, flag có giá trị gõ riêng mà mẫu chạy qua emoji hay gạch ngang dính sát ở cuối vẫn được giữ nguyên (R03: `https://vnexpress.net/thời-sự👍`, `--output=báo-cáo.pdf👍`, `D:\Nhạc\…\Lạc-Trôi.mp3🎵`), còn `vnexpress.net👍`, `/api/users👍`, `--force👍`, `192.168.1.1👍`, `Python 3.12 👍`, `• https://example.com`, `tien = hanh phuc 💰`, `goodMorning☀️`, `index.html👍`, `Cảm ơn 👍` vẫn dịch như trước; địa chỉ IPv4 trước dấu chấm cuối câu, cả khi có cổng (`Máy chủ ở 192.168.1.10.`, `192.168.1.1:8080.`), vẫn là literal nên bản dịch đổi số bị R12 từ chối, còn phiên bản 5 phần (`1.2.3.4.5`, `10.0.0.1.5`, `IP 192.168.1.1.5`) thì không và `192.168.1.1.nip.io` là một tên miền; URL, email, đường dẫn và code phải đứng nguyên trong bản dịch (`TextRules.wholeIn`): `192.168.1.10` → `192.168.1.100`, `10.0.0.2` → `10.0.0.25`, `:80` → `:8080`, `--port=80` → `--port=8080`, `…\desktop` → `…\desktop2`, `getUserById` → `getUserByIds`, `mr.dat@example.com`, `example.com.vn`, `dantri.com.vn` → `dantri.com` bị từ chối, mã HTTP chỉ khi thêm chữ số (`504` → `5040`; `504s` và `HTTP/1.1404` giữ nguyên thì không), còn dấu câu, ngoặc, dấu nháy, đổi hoa thường tên miền, dấu cách trong code, code dính từ kề bên của câu gốc (`Name=ExternalTaskbar`, `oi=djqas_q=…`, `[.cpp_BAR_.c]`) và tên miền, tên tệp giữ nguyên (`dantri.com.vn`, `tuyensinh.hust.edu.vn`, `docker-compose.dev.yml`, `localhost.localdomain`) thì không; output giữ nguyên câu nguồn không bao giờ mất literal (`dantri.com.vn`, `moh.gov.vn`, `fptshop.com.vn/dien-thoai` là một URL; `docker-compose.dev.yml`, `tsconfig.app.json`, `socket.io.js`, `localhost.localdomain` không phải URL; cả `a.C:\Users\x`); địa chỉ dừng trước từ mở đầu câu sau gõ liền không cách (`example.com.Sau đó`, `www.example.com.Sau đó`, `example.com.Vui lòng`, `example.com.Đăng nhập`, `example.com.Bật/Tắt`, `github.com.Con`, `example.com.Then`, `example.com.I already…`, `www.example.com.I think…`, `example.com.So`, `example.com.Log in`) nên bản dịch tách câu của Student v2 hợp lệ, còn bản dịch làm mất hay đổi địa chỉ vẫn bị từ chối; cổng vẫn thuộc địa chỉ (`localhost:3000.Sau đó`, `example.com:8080.Sau đó`, `dantri.com.vn:8080.Sau đó`, `10.0.0.1:8080.Sau đó`); nhãn viết thường và tên lớp, gói, khóa, tệp vẫn nguyên khối (`www.lazada.com.my`, `www.india.gov.in/hoi-dap`, `google.com.my`, `info.app.name=payment-service`, `com.example.app.work`, `example.com.sau`, `example.com.Sau/abc`, `www.example.com.Sau/abc`, `com.example.app.R`, `java.io.FileNotFoundException`, `android.app.Activity`, `com.example.app.ui`, `hcm.gov.vn.bak`, `dantri.com.vn.html`; R03 vẫn giữ nguyên `www.lazada.com.my`, `info.app.name=MyService`, `info.app.Name=MyService`), khối code giữ nguyên từ khi tách câu vẫn hợp lệ (`example.com.Click` → `example.com. Click`); số tiền `1.000.000.000/tháng` không phải địa chỉ; `k:/` (trước đây R03 giữ như đường dẫn ổ đĩa, nay đi qua mô hình), `k:/.`, `k:/)`, `--hết--`, `--het--` và gạch đôi quanh lời văn (`--anh trai tôi--`, `--vui quá--`, `--as I said--`) không phải literal, còn `--force`, `--amend --no-edit`, `--force-with-lease`, `--force` trước `Settings-->General`, `--prod` trước `dev-->staging` vẫn là flag và `D:/`, `c:/Users/Dat`, `C:\`, `c:\Windows\Temp`, `c:\.vscode\settings.json`, `c:\$Recycle.Bin`, `c:/%APPDATA%/x`, `d:\[Phim]\a.mkv`, `d:\(Backup)\a.zip` vẫn là đường dẫn; bổ sung R08 cho số mũ (`TextRules.rewrittenNumbers`): số mũ hay chỉ số dưới sau chữ số hoặc sau `)` có chữ số ngay trước (`2³²`, `10⁹`, `2ⁿ`, `(n+1)²`, `1010₂`, `(1010)₂`, cả chữ ngoài khối Superscripts như `2ˣ`, `O(2ᵏ)`) thì ghi chú, sau chữ cái hay công thức trong ngoặc (`50m²`, `CO₂`, `C₆H₁₂O₆`, `x²`, `Ca(OH)₂`, `(NH₄)₂SO₄`, `(a+b)²`) và đuôi số thứ tự (`1ˢᵗ`, `2ⁿᵈ`, `3ʳᵈ`, `4ᵗʰ`) thì không, `TextRules.symbolsToNote` gộp hai nguồn; token `x=y` có emoji dính (`Gia=150k😍 re qua`, `Làm 8h=>17h💼`) là chat, không phải code, nên bản dịch đúng không bị R12 từ chối. `TextRulesCalibrationTest` (2 test): output giữ nguyên câu nguồn không mất literal nào trên mọi câu của 4 tập Validation (`everySourceKeepsItsOwnLiterals`), và số lần mỗi rule kích hoạt trên 4 tập Validation (nguồn và output q4r của Student v1; `-Pvtt.rulesData=core9` thì đọc output Student v2 trong `evidence/phase04/mt_core9_q44_b16c/`, chưa có file thì bỏ qua), có ngân sách báo thừa; ghi `app/build/mt_rules_calibration.json`, thêm `-Pvtt.rulesEvidence=../evidence/phase04/mt_rules_v1` để ghi vào evidence. `TextRulesCohortTest`: quyết định rule cho từng câu của 4 tập Validation (đầu vào, R11, R12/R08 trên output app, Student v1 và bản dịch tham chiếu), ghi `app/build/mt_rules_cohort_rows.jsonl` cho `tools/mt/score_rule_cohort.py` | 2026-10-23 (DR-07 §16), 2026-10-24 (§18), 2026-12-11 (DR-11) |
| `mt/marian/` | `MarianTokenizerParityTest` (id khớp Hugging Face, 4 873 câu/chiều), `MarianGoldenTest` (Kotlin + ONNX Runtime desktop ra đúng từng token như `tools/mt/marian_ref.py`; tách câu dài), `BeamSearchTest` (gồm `preferFinished`), `OutputCleanupTest` (gộp lặp, parity với `marian_ref.collapse_repeats` qua `mt_collapse_repeats.json`); `MarianGoldenTest` có thêm câu ngắn "chào bạn", "vâng", "không", "xin chao" với giới hạn độ dài (DR-07 mục 12), `policyCasesOnTheRealGraph` (R05 và R08 trên graph thật: "không" → "none", "Tôi đang học Javascript" → "I'm learning Vocabulary" và bị gắn cờ JavaScript; giống `marian_ref.py`), `overlongInputIsSplitWithoutLoss` (R09: "a." × 250 = 501 id được tách, không mất chữ, URL không bị cắt) (DR-07 mục 16). Hai test đầu cần gói v2 (Student v1, `package_mt.py --source phase03`) và fixture `.cache/mt/fixtures`, không có thì bỏ qua ([mt_package_v2.md](contracts/mt_package_v2.md) mục 9). Từ 2026-12-11 gói mặc định là v3 nên 7 test này (5 `MarianGoldenTest`, 2 `MarianTokenizerParityTest`) bỏ qua; `BeamSearchTest` và `OutputCleanupTest` vẫn chạy (R11 `OutputCleanup.collapseRepeats` dùng chung cho T5) | Phase 04; 2026-12-11 |
| `mt/t5/` | `T5TokenizerParityTest` (8 test): `T5Tokenizer` ra đúng id và chữ như `T5TokenizerFast` của Hugging Face trên fixture (encode 15 278/15 278 dòng, decode 15 654/15 654), bỏ tiền tố đầu ra như `validation.remove_prefix` của Core, câu 500 ký tự mã hoá dưới 20 ms trên JVM desktop; `T5Tokenizer.unreadable` khớp encode trên mọi dòng encode (14 955 dòng không gõ `<unk>`, 4 066 dòng có `<unk>`, 128 trong đó chỉ vì dấu đổi cách vẽ): `all` khác rỗng khi và chỉ khi id có `<unk>`, mỗi cụm trong đó mã hoá riêng ra `<unk>`; `content` là phần của `all` bỏ các cụm chỉ mất dấu đổi cách vẽ (biến thể emoji, khung keycap, ZWJ), và khi `content` rỗng thì bỏ các dấu đó đi là hết `<unk>`; `2️⃣`, `ℹ️`, `Việt‍Nam` chỉ có trong `all`, `👍🏽`, `x̶`, `ẍ` có cả trong `content`; `rewritten` (2 838 dòng) là cụm đọc được nhưng thành ký tự khác (`…`, `²`, `™`, `ﬁ`, `Ａ`, `▁`, khoảng trắng độ rộng 0 hay không ngắt): không cụm nào trong đó encode ra `<unk>` hay giải mã ra lại đúng như đã gõ; chiều ngược lại, quét 68 048 ký tự (BMP từ U+0020, khối emoji U+1F000–U+1FFFF, tag và dấu chọn kiểu U+E0000–U+E01EF) giữa "a" và "b": 67 813 ký tự được nêu, 235 ký tự còn lại đều giải mã ra lại đúng như đã gõ (so dạng NFC); `drawingOnly` gồm biến thể emoji, ZWJ/ZWNJ, CGJ, tông da, tag, khung U+20DD–U+20DF, U+20E2–U+20E4, không gồm dấu cấm U+20E0, dấu số Kirin U+0488/U+0489, dấu thanh, gạch xoá, gạch nối mềm. `GreedyDecodeTest` (8 test, không cần ONNX Runtime): argmax (bằng nhau thì lấy id nhỏ), dừng ở `</s>` hoặc ở giới hạn, cờ `unfinished`, huỷ giữa hai bước, giới hạn R10 `min(391, 2 × số id nguồn + 20)`. `T5GoldenTest` (3 test): gói v3 qua validator, từng file đúng kích thước và SHA-256; 40 câu `golden.jsonl` ra đúng từng id như `tools/mt/t5_ref.py` trên graph của gói (ONNX Runtime desktop); R09 trên engine của gói. `T5VariantParityTest` (2 test): Kotlin + ONNX Runtime desktop ra đúng id, cờ `unfinished` và chữ như `t5_ref.py compare` trên mẫu Phase 03 Validation của `evidence/phase04/mt_core9_variants/` (mặc định cứ 8 câu lấy 1 của biến thể gói đang cài; `VTT_T5_PARITY=full`: mọi câu của mọi biến thể có cả graph và evidence; `VTT_T5_PARITY_VARIANTS=q44_b16c` chỉ chạy các biến thể nêu tên. Kết quả 2026-12-11: `q44_b16c` của gói 400/400 câu, 6 biến thể khác 2 400/2 400); model ánh xạ bộ nhớ (`MappedByteBuffer`) ra cùng id. `T5SegmentationTest` (7 test): R09 (`Segmenter`, dùng chung với Marian) theo tokenizer T5: mỗi đoạn ≤ 500 id, không mất chữ, không cắt trong URL hay đoạn code. `T5TranslatorTest` (3 test, graph `q4r_b16c` trong `.cache/mt/core9`): một engine cho cả hai chiều, các trường kết quả app ghi log, vòng đời RAM (đổi chiều không nạp lại; nhả dần đến hết thì giải phóng sau thời gian chờ, nhả cả hai chiều thì giải phóng ngay; `close` ngay sau khi nhả một chiều không lỗi). `T5ModelFilesTest` (6 test): đường lùi khi `model.onnx` bị nén trong APK: chép một lần ra `noBackupFilesDir/mt/` có kiểm kích thước và SHA-256, gói mới thay bản chép cũ, byte sai thì từ chối, hết chỗ thì báo trước khi đọc để lùi sang đọc thẳng vào bộ nhớ (`readDirect`). Gói v3, graph trong `.cache/mt/core9` (`build_t5_onnx.py`) và fixture trong `.cache/mt/fixtures` (`t5_tokenizer_fixtures.py`) không có trong git: thiếu thì test cần chúng bỏ qua | 2026-12-11 (DR-11) |
| `mt/glossary/` | `GlossaryTest` (12 test): khớp thuật ngữ trên glossary nhỏ tự dựng, kết quả mong đợi đã đối chiếu với `core9.phase03.lookup.lookup` của Core: ranh giới từ, thuật ngữ dài nhất thắng và bỏ chồng lấn, hoa thường như `str.casefold`, chữ tổ hợp giữ offset của nó, chuỗi khoảng trắng khớp một dấu cách, offset UTF-16, chỉ mục của ngôn ngữ cần tra theo thứ tự đọc, mỗi mục một lần đến giới hạn, bản dịch nhiều dòng tra riêng từng dòng (không khớp qua chỗ xuống dòng), đọc bundle (bỏ qua khoá lạ) và từ chối file không phải bundle của Core. `GlossaryParityTest` (3 test): Kotlin = lookup của Core trên 27 619 câu fixture, 0 khác; bundle là Core 9 v50/r02 (3 105 mục, `complete=false`); tra bản dịch dài cỡ 500 ký tự (giới hạn R02): trung vị dưới 10 ms trên JVM desktop. `GlossaryUnicodeTest` (5 test): `PyUnicode` và NFC của JVM khớp các hàm Python mà lookup của Core dùng, trên mọi code point (ký tự JVM chưa biết thì đếm và cho qua). `GlossaryAssetTest` (2 test, Robolectric): `assets/mt/glossary.json` của gói v3 nạp ra đúng bundle v50/r02; gói không có glossary thì `null`, không lỗi; `GlossaryLoader` báo gói trong APK là Ready (SHA-256 `5e08fe3f…f472` khớp manifest), bundle có đủ các mục Core nêu ở TIEP_NHAN §6, platform và transfer vẫn mang nghĩa giao thông (bản dịch và định nghĩa khoá cứng), đúng 11 mục tiếng Việt một từ viết thường (DR-12 §7.3). `TermMarksTest` (7 test): chính sách hiển thị (`TermDisplay.doubtOf`: mục Core nêu, platform/transfer nghĩa giao thông, mục tiếng Việt một từ viết thường; GPS, Wi-Fi, check-in, station vẫn gạch chân), `Glossary.marks` tra từng dòng với offset trên cả bản dịch, không khớp qua chỗ xuống dòng, chỉ mục của ngôn ngữ đích, thẻ tách mục gạch chân và mục không gạch chân, chuỗi trace `lookup`/`shown` (cùng mã request, hash, hai definitions) đúng từng ký tự, đổi package fixture thì đổi kết quả tra mà bản dịch giữ nguyên. `GlossaryLoaderTest` (3 test): Ready khi hash và các trường khớp manifest; từng lý do Unavailable (chưa có gói, manifest hỏng, không có khối glossary, thiếu tệp, sai SHA-256 kể cả khi đổi 1 byte, tệp hỏng mà hash vẫn khớp, lệch revision hay số mục); `loadFrom` đọc đúng tệp manifest ghi ở `glossary.file`, từ chối tên có `/`, `\`, `..` hay rỗng. `GlossaryParityTest` và `GlossaryUnicodeTest` cần fixture của `python -I tools/mt/glossary_fixtures.py`, thiếu thì bỏ qua | 2026-12-11 (DR-11) |
| `text/` | `TextProcessingTest`: `SttPostProcessor` (làm sạch, lọc vô nghĩa), `TtsTextNormalizer` (lexicon, tách đoạn). Phát hiện gõ không dấu nay là R07 trong `mt/rules/` | M3–M4 |
| `speech/` | `ListenSessionTest`: hết lượt khi im 1,5 s, 6 s không có giọng, 60 s | M4 |
| `turn/` | `ConversationReducerTest` (19 test): Cắt, ngắt khi đang đọc, sửa câu, chuyển cuộc, lượt nền; câu gõ và câu sửa được dịch nhưng không tự đọc (R13), literal giữ nguyên không gọi model (R03), bản dịch bị R12 từ chối (lý do đi kèm `SetTranslation.message` để bong bóng giữ lại); fuzz 10 000 chuỗi với các bất biến cũ, thêm "câu gõ không bao giờ tự đọc". `TurnTimingsTest` (2 test): câu gõ chỉ hiện "MT n ms", câu nói hiện đủ STT · MT · TTS | M6, 2026-10-07; 2026-10-23 |
| `turn/` | `TurnRunnerTest` (15 test): bước dịch của lượt (`MtStep`) với bộ dịch giả. Bổ sung R08: câu có ký hiệu mô hình không đọc được và làm đổi nghĩa (₫, µ, °, ℃…) thì có ghi chú `UNREADABLE_SYMBOLS` và mục `R08_unreadable_symbols` (`symbols`), bản dịch giữ nguyên, gạch ngang/emoji không báo, input nhiều dòng gộp ký hiệu của mọi dòng. R12 nêu tên ký hiệu điều khiển (`control_tokens`) hoặc ký tự không đọc được trong literal bị mất (`unreadable`), kể cả dấu đổi cách vẽ: `` `2️⃣` `` thành `` `2` `` thì R12 nêu `2️⃣`, còn "Bước 2️⃣" trong câu thường thì R08 không báo; R12 cũng nêu ký tự đọc thành ký tự khác (`` `fetch(…)` `` → `…`, `TranslationResult.rewritten`) và emoji giá trị sau `=` (`--icon=❤️`); ký tự không hiện ra được ghi dạng `U+200D` (`TurnRunner.shown`: `t (U+200D)`, `U+00AD`, cả ký tự tag và dấu chọn kiểu ngoài BMP: `c (U+E0048 U+E0049)`, `a (U+E0100)`), emoji và ký hiệu thì để nguyên (cả `‼️`, `⁉️`, `ℹ️`, `〰️`, `〽️`, cờ England), chữ cái kèm U+FE0F và ký hiệu ASCII kèm ký tự ẩn thì vẫn ghi rõ (`ệ (U+FE0F)`, `= (U+200D)`, `+ (U+200C)`; keycap `#️⃣` để nguyên), ký tự lấp chỗ Hangul và ô chữ nổi trống cũng ghi (`U+3164`, `U+2800`), mỗi cụm ghi tối đa 4 ký tự ẩn rồi `…`; tên có chữ viết từ phải sang trái hay chữ số Ả Rập–Ấn được bọc giữa U+2068 và U+2069; số mũ sau chữ số (`2³²` đọc thành `232`) có ghi chú R08 và mục `R08_unreadable_symbols`, `50m²` thì không; ký tự đọc thành ký tự khác ở dòng nào của input nhiều dòng cũng tới R12. R10 cho gói greedy: bản dịch chưa kết thúc (`unfinished`) hiện đúng chữ mô hình sinh, kèm ghi chú "Bản dịch có thể chưa hết…" và mục `R10_unfinished_output` trong nhật ký rule (`source_ids`, số đoạn, package ID, hash manifest/model); ghi chú đứng giữa R08 và R11; một dòng bị cắt thì cả bản dịch mang ghi chú; R12 vẫn từ chối bản dịch bị cắt mất literal; ghi chú tới cả câu gõ, câu nói, câu bị ngắt và được lưu vào lịch sử; R06 khi người dùng vẫn gửi được ghi kèm thông tin gói; bản dịch đã kết thúc giữ kết quả và nhật ký như trước | 2026-12-11 (DR-11) |
| `ocr/` | `OcrTextTest` (10 test): khối giữ vị trí và cùng thứ tự với các dòng (`place`); dòng i của bản dịch thuộc khối i chỉ khi ô còn mỗi khối một dòng (`linesForBlocks`); màu nền và màu chữ để vẽ lên ảnh (`OverlayColors`: chữ tối trên nền trắng, chữ trắng trên nút xanh, khối mờ thì dùng đen); cùng 7 test cũ: dòng trong một khối thành một câu, khối thành dòng riêng, nối từ gạch nối cuối dòng (không nối "Wi-" + "Fi" hay "10 -" + "12"), bỏ khối toàn ký hiệu, chuẩn hoá R01 không đổi hoa thường, sửa "Häy" → "Hãy" chỉ trong khối tiếng Việt ("Zürich" giữ nguyên), ảnh không có chữ ra chuỗi rỗng | 2026-11-26 (DR-10) |
| (gốc) | `IncomingTest` (4 test, Robolectric): chữ bôi đen (`PROCESS_TEXT`), chữ và ảnh chia sẻ (`SEND`), hai lối tắt, intent không dùng được thì bỏ qua | 2026-11-26 |
| `ui/conversation/` | `TurnGuideTest` (3 test): bước và người được hướng dẫn theo từng trạng thái (bắt đầu, đang nghe, đang dịch, đang đọc, đọc lại, đến lượt người kia theo câu mới nhất) | 2026-11-26 |
| `ui/conversation/` | `ChatMessageTest` (2 test): lý do R12 trên bong bóng (`ChatMessage.invalidMessage`): kết quả INVALID ghi lý do, lần dịch sau (`withTranslation`) hay sửa câu ✎ (`withSource`) thì xoá; lưu vào lịch sử rồi mở lại vẫn còn (`toStored`/`toChat`) | 2026-12-11 |
| `history/` | `ConversationTranscriptTest`: chữ chia sẻ của một cuộc (tiêu đề, giờ, câu gốc và bản dịch theo thứ tự lượt) | 2026-11-26 |
| `history/` | `ConversationStoreTest` (5 test): lưu/đọc, mới nhất trước, đổi tên, xoá không hồi sinh, file hỏng, xoá tất cả, quy tắc id và tiêu đề; lý do R12 (`invalidMessage`) lưu được, file cũ không có trường này vẫn đọc được | 2026-10-07, 2026-12-11 |
| `ui/` | `AppSmokeTest` (8 test, Robolectric): mở app ở Hội thoại; ☰ mở Dịch nhanh, Cài đặt, Hướng dẫn; từ Dịch nhanh chạm ← hai lần liên tiếp vẫn về Hội thoại, không ra màn trắng (`doubleTapOnBackKeepsTheConversation`; mọi lệnh điều hướng trong `ui/AppNav.kt` bọc `dropUnlessResumed`); gõ câu thì câu hiện và được lưu vào ☰; R03 + R13 (gõ "JavaScript": giữ nguyên, có nhãn, không có STT/TTS hay thông báo micro); R06 ("Hello, how are you?" gửi tiếng Việt thì hỏi, "Đổi sang English" gửi bằng tiếng Anh); R02 (ô trống báo "Hãy nhập nội dung cần dịch.", 501 ký tự khoá nút gửi); Dịch nhanh theo cùng rule (ô trống báo lỗi, gõ "CI/CD" thì giữ nguyên, có nhãn, không có STT/TTS) | 2026-10-07; 2026-10-23; 2026-12-11 |
| `ui/translate/` | `TermsCardTest` (4 test, Robolectric): thẻ "Thuật ngữ trong bản dịch": tiêu đề là heading; TalkBack đọc mỗi mục thành một câu (thuật ngữ, cách dịch, định nghĩa tiếng Việt) thay cho dòng có mũi tên; dòng "Còn N thuật ngữ khác trong bản dịch."; ghi chú có phiên bản glossary, ghi "bản tạm" khi `complete=false`; dòng hướng dẫn chạm vào từ gạch chân, tiêu đề "Không gạch chân vì có thể không hợp ngữ cảnh" và lý do của từng mục (DR-12) | 2026-12-11 (DR-11), 2026-12-20 (DR-12) |
| `ui/common/` | `TermMarkedTextTest` (5 test, Robolectric, đồ hoạ native để chữ được đo thật): chạm vào từ gạch chân mở chú thích (thuật ngữ → bản dịch, hai định nghĩa, dòng nguồn "bản tạm"), không kích hoạt chạm của bong bóng, "Đóng" tắt chú thích, chữ bản dịch giữ nguyên; chạm chỗ khác và chạm vào mục không gạch chân ("mục" trong "thư mục") vẫn tới bong bóng; không có bộ thuật ngữ thì không gạch chân; chạm thuật ngữ trong bản dịch chọn được chữ (`SelectionContainer`, như Dịch nhanh) vẫn mở chú thích; bản dịch mới (cùng bộ thuật ngữ, cũng có thuật ngữ đó) hay lần tra mới trên cùng bản dịch đóng chú thích đang mở, và sau lần tra mới chạm vào thuật ngữ vẫn mở chú thích (bấm Dịch lại cùng câu) | 2026-12-20 (DR-12) |
| `ui/conversation/` | `ConversationTermMarksTest` (4 test): chỉ tra bản dịch của mô hình (OK, NOT_PLAYED; không tra tin đang dịch, INVALID, FAILED, giữ nguyên chữ, thuật ngữ ngữ cảnh); tra theo ngôn ngữ người nghe, mã request `turn#N` và hash đi theo chú thích; giữ kết quả cũ khi tin không đổi, tra lại khi bản dịch đổi; bong bóng có bản dịch khác bản đã tra (dịch lại, hội thoại mở lại dùng lại số lượt) hay không còn là bản dịch của mô hình thì không nhận mark cũ | 2026-12-20 (DR-12) |

## 2. Test instrumentation trên AVD

Cần AVD `VTT_API35_4GB` đang chạy:

```bat
gradlew.bat :app:connectedDebugAndroidTest
```

| Test | Mốc |
|---|---|
| Asset smoke: nạp đủ model | M2 |
| Căn thời gian VAD | M4 |
| Luồng UI (đã chuyển sang `AppSmokeTest` chạy trên JVM) | M7 |

## 3. Test tool Python

```bat
..\.venv\Scripts\python.exe -m unittest discover -s tools\tests -v
```

Kết quả ngày 2026-10-23: 42 test qua, 1 bỏ qua (file IT Train cũ không có trên máy này). Ngày 2026-11-26: 43 test qua, 1 bỏ qua
(thêm `test_ocr_models_are_required_and_not_leftovers`: APK thiếu thư viện hay mô hình Latin của ML Kit thì FAIL, file
`.tflite` của ML Kit không bị báo là model lạc chỗ). Trong đó `test_check_apk.py` (2026-10-23) có 19 test: mỗi lỗi `check_apk.py` phải bắt (quyền INTERNET, file MT bị đổi hay thiếu,
gói q8 cũ, graph không trùng evidence q4r, decision Core đã đổi, model giọng nói từ lock khác, role thừa,
file model lạc chỗ, ABI 32-bit, ELF sai máy hoặc căn 4 KB, debuggable) được dựng thành một APK giả nhỏ.
Một trong 19 test đọc `AndroidManifest.xml` của APK release thật (bỏ qua khi chưa build).
Ngày 2026-12-11 (Student v2, DR-11): 92 test, 91 qua, 1 bỏ qua (vẫn file IT Train cũ); theo module:
`test_build_text_fixtures.py` 12 (1 bỏ qua), `test_check_apk.py` 33, `test_fetch_artifacts.py` 11, `test_t5_ref.py` 36.
`test_check_apk.py` thêm `CheckApkV3Test` (12 test) dựng APK giả mang gói v3: gói đúng thì PASS (cả `--record`), FAIL khi
`model.onnx` không phải graph hay khác quantization ghi trong `evidence/phase04/mt_core9_<biến thể>/run.json`, model bị nén
trong APK, `assets/mt/LICENSE_NOTES.md` khác `tools/mt/LICENSE_NOTES.md` (bản checkout CRLF cùng nội dung thì vẫn qua), còn
file của gói Marian cũ (`en_to_vi/…`), thiếu hay lệch file tokenizer, handoff không phải của Core 9, schema khác 3.x, tiền
tố, cách giải mã, tokenizer, giới hạn đầu vào, glossary hay candidate khác Core 9, kiến trúc không phải T5, golden thiếu một
chiều, `quality.exported` khác evidence của repo; thêm một test: báo cáo của gói schema 2 ghi schema `2.0` và evidence q4r.
`test_t5_ref.py` (sổ sách evidence của `tools/mt/t5_ref.py`) dùng stub cho mô hình, tokenizer, metric, teacher forcing và
tiến trình con của `ram`, file nằm trong thư mục tạm (không mở phiên ONNX Runtime, không ghi vào `evidence/`). Nó kiểm:
`--onnx NAME=PATH` của `compare`, `bench`, `ram` (NAME trùng kể cả chỉ khác hoa thường, `hf_fp32`, ký tự tên file Windows
không cho phép, tên thiết bị, file thiếu: dừng trước khi làm gì); dự đoán và `teacher_forced.json` nào được dùng lại, gắn
vào `summary.json` hay đổi tên `.stale.json` (cả file không đọc được: BOM, ghi dở, UTF-16, không phải object); `write_json`
bị ngắt vẫn giữ nguyên file cũ; `summarize` gộp shard; `--summary` nào `record` nhúng (cùng quy tắc với
`package_mt.py --quality`).

Sau khi build, kiểm chính APK (chỉ đọc, không sửa APK):

```bat
..\.venv\Scripts\python.exe tools\check_apk.py
..\.venv\Scripts\python.exe tools\check_apk.py app\build\outputs\apk\release\app-x86_64-release.apk
```

Kết quả đúng: `APP_APK_CHECK=PASS`. Thêm `--record` để ghi `evidence/builds/<tên APK>_<sha12>.json`.

Gói MT được kiểm theo schema của `assets/mt/manifest.json`. Gói v3 (Student v2, gói mặc định từ 2026-12-11, DR-11):
`package_id` `vtt-core9-a10-<biến thể>`, schema 3.x, T5; `assets/mt/` chỉ có manifest và các file trong `files[]` (model,
`tokenizer/vocab.txt` một dòng mỗi id, `tokenizer/merges.txt`, `tokenizer/charsmap.bin`, `golden.jsonl` có câu cả hai
chiều, `glossary.json`, `LICENSE_NOTES.md`), mỗi file đúng kích thước và SHA-256; `model.onnx` trùng SHA-256 và
quantization ghi trong `evidence/phase04/mt_core9_<biến thể>/run.json`, và phải nằm trong APK ở dạng không nén
(`ZIP_STORED`, nhờ `noCompress` trong `app/build.gradle.kts`) để app ánh xạ thẳng từ APK; tiền tố, greedy, id tokenizer,
giới hạn đầu vào, glossary, hash handoff và manifest candidate đúng bản Core 9 đã ghim. Gói v2 (Student v1 q4r) vẫn được
kiểm như trước. `--package-id` buộc đúng một gói, `--evidence` trỏ tới file evidence khác.

| Tool | Marker | Mốc |
|---|---|---|
| `fetch_artifacts.py` | `APP_ARTIFACTS` | M-pre |
| `build_text_fixtures.py` | `APP_TEXT_FIXTURES` | M-pre |
| `check_apk.py` | `APP_APK_CHECK` | M2, viết 2026-10-23 (DR-07 §17); gói v3 2026-12-11 (DR-11) |
| `validate_app_evidence.py` | `APP_EVIDENCE`, `APP_OFFLINE_E2E` | M3 |
| `mix_noise.py` | | M8 |
| `ocr/make_test_images.py`, `ocr/score_ocr.py` | `OCR_TEST_IMAGES`, `OCR_SCORE` | 2026-11-26 (DR-10) |
| `mt/run_rule_tiers_t5.py` | `APP_MT_RULE_TIERS` | 2026-12-11 (DR-11) |

### Đo Dịch ảnh

```bat
..\.venv\Scripts\python.exe tools\ocr\make_test_images.py evidence\phase04\ocr_mlkit_v1
```

Chép các ảnh vào máy (`adb push … /sdcard/Pictures/` rồi `adb shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Pictures/<tên>.png`),
mở từng ảnh bằng lối tắt Dịch ảnh, ghi chữ trong ô và dòng "Đọc được N dòng chữ (X ms)" vào `app_results.jsonl`
(mỗi dòng `{"id", "ocr", "lines", "ocr_ms", "translation"}`), rồi chấm:

```bat
..\.venv\Scripts\python.exe tools\ocr\score_ocr.py evidence\phase04\ocr_mlkit_v1
```

Kết quả 2026-11-26: `OCR_SCORE lang=vi … cer=0.7%`, `OCR_SCORE lang=en … cer=0.0%`
([evidence](../evidence/phase04/ocr_mlkit_v1/README.md)).

### Bộ case rule dịch, tầng 1–2 (Student v2)

Bản T5 của `tools/mt/run_rule_tiers.py` (Student v1): chạy bộ case `assets/text/mt_rule_cases_v1.json` ở tầng 1–2 của
[mt_app_rule_policy_v1.md](contracts/mt_app_rule_policy_v1.md) mục 8 cho gói v3 đang cài.

```bat
..\.venv\Scripts\python.exe -I tools\mt\run_rule_tiers_t5.py
```

Tầng 1: candidate Core 9 fp32 bằng Hugging Face, giải mã như Core 9 (greedy, `max_new_tokens` 391). Tầng 2: graph của gói
qua ONNX Runtime, một lần giải mã như Core (`tier2_pure`), một lần theo app (giới hạn R10, cờ `unfinished`, R11;
`tier2_app`). Không áp R09 và các rule giao diện (R03–R08, R12). Tool dừng nếu graph khác `model.onnx` của gói hoặc
candidate khác nguồn ghi trong manifest. Tầng 3 là APK (Cài đặt → Bộ case rule dịch (v1)); thêm `--tier3 <file JSONL kéo
từ máy>` để chép file đó vào cùng thư mục và so với tầng 2. Kết quả ghi vào `evidence/phase04/mt_rules_v1_core9/`
(`tiers_summary.json`), dòng cuối `APP_MT_RULE_TIERS=RECORDED`.

Kết quả 2026-12-11 (`tiers_summary.json`): 40 case có chữ; tầng 2 `pure` trùng tầng 1 ở 35/40, `app` trùng `pure` ở
38/40 (r02-500 và r02-501 dừng ở giới hạn R10 286 id thay vì 391); tầng 3 (APK trên emulator) 41/41 case đúng quyết định
chính sách, 19/19 câu dịch một đoạn trùng tầng 2 `app`.

## 4. Kiểm tra khi xong mốc

- [ ] **M-pre:** `fetch_artifacts.py --verify` ra `APP_ARTIFACTS=PASS`;
  `build_text_fixtures.py` ra `APP_TEXT_FIXTURES=PASS` (fixture parity sinh từ Core).
- [x] **M0:** build được và cài lên AVD (từ 2026-10-07: `assembleRelease`, một bản).
- [ ] **M1:** test parity pass toàn bộ ca.
- [x] **M2:** bản release nạp đủ 5 engine trên AVD, không lỗi JNI hay R8;
  `check_apk.py` ra `APP_APK_CHECK=PASS` trên cả APK arm64-v8a và x86_64 (2026-10-23; lại PASS 2026-11-26 với mục `ocr`;
  2026-12-11 với gói v3 Student v2: 7 file, `mt/model.onnx` không nén, DR-11).
  Quyền hệ thống duy nhất là `RECORD_AUDIO`, cộng quyền nội bộ
  `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` của AndroidX (khớp `aapt2 dump permissions`).
- [ ] **M3:** giọng VI và EN đọc được, dừng đọc tức thì; run kéo về ra
  `APP_EVIDENCE=PASS`.
- [ ] **M4:** loopback cả hai ngôn ngữ ra text và có CER/WER; `test_wavs` decode
  ra text; test căn VAD pass.
- [ ] **M5:** trên AVD với host mic: nói VI/EN ra transcript (có partial); bật
  Airplane, nói → dịch → đọc bằng giọng đích, cả hai chiều.
- [ ] **M6:** 10 000 chuỗi giữ đủ bất biến; thử tay: Cắt, chen khi đang đọc,
  "Dừng đọc", gõ, sửa câu (✎).
- [ ] **M7:** lịch sử: tạo cuộc, ＋, mở lại cuộc cũ sau khi tắt app, đổi tên, xoá,
  xoá tất cả; nghe lại được cả hai ngôn ngữ; RAM giảm khi app vào nền.
- [x] **Dịch ảnh, lối vào từ app khác (2026-11-26, AVD, Chế độ máy bay):** lối tắt Dịch ảnh → bộ chọn ảnh → đọc → R06 →
  dịch; ML Kit dùng mô hình trong APK (log); bôi đen chữ `PROCESS_TEXT` "The server is not responding." → "Máy phục vụ
  không đáp ứng."; chia sẻ chữ "Tôi cần sao lưu dữ liệu." → "I need to back up the data."; ☰ → ⋮ → Chia sẻ; Cài đặt →
  Giọng đọc; thẻ luật, thanh hướng dẫn, "Đến lượt bạn", chạm bản dịch để phóng to và xoay.
- [ ] **Điện thoại thật:** cài `app-arm64-v8a-release.apk`, chạy Cài đặt → Kiểm tra
  máy này, chép kết quả vào [bao_cao/thong_so_may_toi_thieu.md](bao_cao/thong_so_may_toi_thieu.md)
  mục 4; thử các trường hợp ở [bao_cao/quy_trinh_va_xu_ly_loi.md](bao_cao/quy_trinh_va_xu_ly_loi.md).
  Student v2 (DR-11) chưa có số đo nào trên máy thật; tốc độ MT trên điện thoại ARM mới chỉ là ước lượng.

## 5. Kiểm tra offline trên emulator

```bat
adb shell cmd connectivity airplane-mode enable
```

Cài bản release, chạy `model_load`, `tts_prompts`, `loopback`,
`wav_turns`, kéo run về và chạy validator
([evidence_app_v1.md](contracts/evidence_app_v1.md) mục 9). Kết quả cần:
`APP_EVIDENCE=PASS`, `APP_OFFLINE_E2E=WAITING`. Kết quả emulator chỉ kiểm tra
chức năng.

## 6. Bộ nhớ và dung lượng

- PSS/VmHWM theo engine và theo màn: suite `model_load`.
- Rò rỉ bộ nhớ: xu hướng RSS qua các lần lặp.
- Kiểm tay: `adb shell dumpsys meminfo vn.viettechtrans.app`.
- Kích thước APK: `check_apk.py`.
- Thời gian mở app: `adb shell am start -W -n vn.viettechtrans.app/.MainActivity`.

## 7. Ma trận giao diện

| Cấu hình | Lệnh bật | Lệnh trả lại |
|---|---|---|
| Màn 720p | `adb shell wm size 720x1280` | `adb shell wm size reset` |
| Mật độ 320 dpi | `adb shell wm density 320` | `adb shell wm density reset` |
| Cỡ chữ 1.3 / 2.0 | `adb shell settings put system font_scale 1.3` (hoặc `2.0`) | `adb shell settings put system font_scale 1.0` |
| Dark mode | `adb shell cmd uimode night yes` | `adb shell cmd uimode night no` |
| Xoay ngang | Xoay emulator | Xoay lại |
| TalkBack | Bật trong Settings → Accessibility | Tắt |

Với mỗi cấu hình, xem lần lượt: Hội thoại (cả ngăn ☰, thẻ luật, thanh hướng dẫn), Dịch nhanh (có ảnh, bản dịch và thẻ
"Thuật ngữ trong bản dịch"), màn phóng to, Cài đặt, Hướng dẫn.
