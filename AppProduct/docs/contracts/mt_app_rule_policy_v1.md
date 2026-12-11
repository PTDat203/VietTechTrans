# Chính sách rule dịch text trên app v1

**Trạng thái:** đã triển khai trong AppProduct (`mt/rules/`) và kiểm tra trên fixed cases: 41 case của
`mt_rule_cases_v1.json` chạy ở ba tầng (checkpoint PyTorch, graph q4r trên PC, APK trên emulator) cùng
test JVM; evidence ở `evidence/phase04/mt_rules_v1/`, ghi ở DR-07 §16  
**Giới hạn:** chưa phải bằng chứng Student v1 tăng chất lượng dịch. So sánh trên toàn bộ cohort sau rule đã có
(DR-07 §18, `evidence/phase04/mt_rules_v1_cohort/`) nhưng chạy trên PC (bộ giải mã Python + code rule Kotlin),
chưa chạy trên điện thoại  
**Phạm vi:** AppProduct, luồng nhập bằng text EN↔VI, chạy offline với gói `vtt-main-core-phase03-q4r`; từ 2026-12-11
áp dụng cả cho gói mặc định `vtt-core9-a10-q44_b16c` (Student v2, giải mã greedy; DR-11), điểm khác ghi ở phần bổ sung
của R10  
**Không thuộc phạm vi:** train, checkpoint, tokenizer, prefix, metric lịch sử của Student v1 Core  
**Ghi chú 2026-12-11:** các chỗ "Student v2" trong thân tài liệu viết khi chưa có Student v2, nghĩa là student kế tiếp
của Core. Student v2 hiện là Core 9th A10/10 (DR-11); kết quả trên bộ case ở `evidence/phase04/mt_rules_v1_core9/`,
trong đó hai ví dụ `staging` và `React` vẫn dịch sai

## 1. Mục đích và nguyên tắc

Các rule này giảm hành vi gây hại trong ứng dụng: gửi input rỗng/quá dài, dịch nhầm chiều,
để một thuật ngữ kỹ thuật đơn lẻ bị sinh thành từ vô nghĩa, tìm kiếm beam quá lâu, hoặc hiển thị
trạng thái voice trong demo text. Rule không được dùng để tuyên bố Student v1 hiểu thêm ngữ nghĩa IT.

Đã triển khai rule trong app ≠ đã cải thiện năng lực dịch của Student v1. Rule lo an toàn khi chạy,
literal, input lỗi và UX; rule không biến lỗi ngữ nghĩa của Student thành đúng. Ví dụ case
`r08-sentence` trên APK: `Deploy CI/CD lên staging trước khi merge vào main.` được dịch thành
`Delloy CI/CD to staging ahead of merge in the main.` R08 chỉ gắn `Cần kiểm tra thuật ngữ` cho
`deploy`, không sửa bản dịch. Làm vậy là đúng chính sách, và ca này vẫn là dữ kiện cho Student v2.

Student v1 trong `Core/evidence/phase03/main_core_decision.json` là checkpoint đã freeze. Mọi rule
trong tài liệu này được thực hiện ở AppProduct, trước hoặc sau khi gọi `MarianTranslator`; không sửa
checkpoint, `generation_config`, prefix, SentencePiece, vocab hay kết quả Phase 03.

Ngôn ngữ người dùng chọn quyết định hướng dịch. Phát hiện ngôn ngữ chỉ để cảnh báo nhập nhầm, không
tự đổi model hay chiều dịch.

## 2. Hai giới hạn cần phân biệt

| Giới hạn | Đơn vị | Hành động | Lý do |
|---|---:|---|---|
| Nhập liệu | Tối đa 500 ký tự hiển thị sau chuẩn hoá | Chặn gửi nếu vượt giới hạn | Quy tắc UX của app |
| Model | Tối đa 500 `source_ids` sau tokenizer | Tách đoạn, không cắt nội dung | Tránh vượt giới hạn vị trí Marian 512 token |
| Sinh câu | `min(512, 2 × source_ids + 20)` token đích | Dừng tìm kiếm theo Rule R10 | Chặn beam chạy vô ích ở câu ngắn |

Một ký tự hiển thị gồm cả khoảng trắng, xuống dòng và emoji. Bộ đếm UI và kiểm tra lúc gửi phải
dùng cùng cách đếm. `source_ids` là kết quả tokenizer Marian, không phải số ký tự hoặc số từ.

## 3. Thứ tự xử lý bắt buộc

```text
text thô
  → R01 chuẩn hoá
  → R02 rỗng / 500 ký tự
  → R03-R05 phân loại input đơn lẻ
  → R06 chiều ngôn ngữ, R07 tiếng Việt không dấu
  → quyết định giữ nguyên / chờ người dùng xác nhận / gọi Marian
  → R09 tách theo source_ids nếu cần
  → R10 sinh câu, R11 gộp lặp
  → R12 kiểm tra output cấu trúc
  → bubble kết quả và cảnh báo
```

Mỗi message xử lý độc lập, giữ nguyên người nói và thứ tự hội thoại. Với text demo, không đi qua STT;
TTS chỉ chạy nếu người dùng bấm nghe sau khi đã có bản dịch.

## 4. Rule đầu vào

### R01 — Chuẩn hoá contract

- Chuẩn hoá Unicode NFC và whitespace đúng contract `phase01_nfc_whitespace_v1`.
- Bỏ whitespace đầu/cuối; nếu chỉ còn whitespace, xử lý như input rỗng.
- Không tự thêm dấu tiếng Việt, sửa chính tả, đổi chữ hoa/thường của code hay thay thuật ngữ.

Ví dụ: `  tôi   cần kiểm tra API  ` trở thành `tôi cần kiểm tra API`.

### R02 — Input rỗng và tối đa 500 ký tự

| Điều kiện | Hành động |
|---|---|
| Rỗng sau R01 | Không gọi model, hiện “Hãy nhập nội dung cần dịch.” |
| Từ 1 đến 500 ký tự | Cho đi tiếp |
| Trên 500 ký tự | Khóa gửi, hiện “Nội dung tối đa 500 ký tự.” và giữ nguyên text để người dùng sửa |

Không tự cắt phần cuối input.

### R03 — Bỏ qua dịch cho literal kỹ thuật độc lập

Nếu toàn bộ input là literal kỹ thuật độc lập (có thể kèm dấu câu đơn giản), không gọi Marian.
Bubble đích giữ nguyên literal và có nhãn `Thuật ngữ/ký hiệu được giữ nguyên`.

Các loại literal:

- URL, email, đường dẫn, tên tệp, phiên bản, HTTP status, số.
- Code inline, lệnh, identifier, class/function/exception.
- Acronym và tên công nghệ trong `preserve_exact` của lexicon đã review.

Ví dụ: `API`, `CI/CD`, `JavaScript`, `Docker`, `404`, `dev@example.com`,
`await fetch('/api/users')`, `/api/users`, `NullPointerException`.

Không dùng R03 cho một câu có literal kỹ thuật, ví dụ `API returns timeout`. Câu này vẫn đi qua R08.

Bổ sung 2026-12-11 (Student v2): một URL (có scheme, `www.` hoặc đường dẫn), đường dẫn ổ đĩa hay flag có giá trị gõ
riêng, có dấu câu, ký hiệu hay emoji không phải ASCII dính sát ở cuối mà mẫu nhận dạng chạy qua được các dấu đó
(`https://vnexpress.net/thời-sự👍`, `--output=báo-cáo.pdf👍`, `D:\Nhạc🎵`), vẫn được giữ nguyên như đã gõ
(`TechLiterals.whole`), như trước khi R12 tách các dấu này khỏi literal (xem R12). Dạng mà mẫu dừng trước dấu đó
(`vnexpress.net👍`, `/api/users👍`, `--force👍`, `192.168.1.1👍`), dấu đứng sau dấu cách, hay dấu dính vào chữ không phải
địa chỉ, đường dẫn, flag, thì vẫn đi qua mô hình như trước: `Python 3.12 👍`, `• https://example.com`,
`tien = hanh phuc 💰`, `goodMorning☀️`.

### R04 — Cụm kỹ thuật ngắn phụ thuộc ngữ cảnh

Nếu toàn bộ input là một từ hoặc cụm kỹ thuật ngắn trong `keep_with_context_warning`, không gọi Marian.
Giữ nguyên input và hiện `Từ kỹ thuật ngắn có thể có nhiều nghĩa. Hãy nhập cả câu nếu cần dịch theo ngữ cảnh.`

Ví dụ: `timeout`, `production`, `staging`, `deployment`, `migration`, `database connection pool`,
`foreign key constraint`, `merge`, `branch`.

Lý do: `production` có thể là “sản xuất” hoặc “môi trường production”; `timeout` có thể là “hết thời
gian chờ”. Giữ nguyên an toàn hơn sinh `Performion` hay `heartout`.

### R05 — Từ giao tiếp ngắn

Nếu input là từ/cụm giao tiếp trong `short_dialogue_words`, vẫn gọi Marian vì nghĩa thông dụng đủ rõ.

| Chiều | Ví dụ input | Kết quả mong đợi |
|---|---|---|
| EN→VI | `yes`, `no`, `hello`, `thanks`, `please` | `có`, `không`, `xin chào`, `cảm ơn`, … |
| VI→EN | `ừ`, `vâng`, `không`, `chào`, `cảm ơn`, `xin lỗi` | `yes`, `no`, `hello`, `thank you`, … |

Input một từ không nằm trong R03–R05 không được gắn nhãn “dịch đúng” chỉ vì model có output. Hiện
cảnh báo `Nội dung rất ngắn; kết quả có thể thiếu ngữ cảnh`, nhưng vẫn cho người dùng gửi nếu không
phải literal kỹ thuật hoặc sai chiều rõ ràng.

### R06 — Cảnh báo sai chiều ngôn ngữ

Trước khi nhận diện ngôn ngữ, bỏ qua span của URL, code, literal R03 và acronym. Detector offline chỉ
trả `vi_high`, `en_high`, `mixed`, hoặc `uncertain`.

| Chiều được chọn | Detector | Hành động |
|---|---|---|
| VI→EN | `vi_high` hoặc `mixed` | Cho dịch |
| EN→VI | `en_high` hoặc `mixed` | Cho dịch |
| VI→EN | `en_high` | Không gửi ngay; cho `Đổi sang English` hoặc `Vẫn dịch` |
| EN→VI | `vi_high` | Không gửi ngay; cho `Đổi sang Tiếng Việt` hoặc `Vẫn dịch` |
| Bất kỳ | `uncertain` | Không tự đổi chiều; xử lý theo R03–R05 hoặc cho dịch với cảnh báo nhẹ |

Ví dụ: chọn VI→EN rồi nhập `Hello, how are you?` phải cảnh báo; chọn VI→EN rồi nhập
`Tôi cần deploy API lên production.` vẫn phải cho dịch. Khi người dùng chọn `Vẫn dịch`, ghi cờ
`language_mismatch_overridden` vào log test.

### R07 — Cảnh báo tiếng Việt không dấu

Chỉ xét khi người dùng chọn VI→EN. Sau khi bỏ literal kỹ thuật, nếu text có tín hiệu tiếng Việt không
dấu đủ mạnh, hiện `Câu tiếng Việt không dấu có thể dịch sai. Hãy thêm dấu nếu có thể.` rồi vẫn cho dịch.

Không cảnh báo chỉ vì text không có dấu. Không cảnh báo các input như `database connection pool`,
`CPU`, URL, email, code hay `API timeout 504`. Không tự khôi phục dấu trước khi gọi model.

### R08 — Câu có thuật ngữ IT

Với câu tự nhiên chứa thuật ngữ, gọi Marian cho cả câu. Không tự dùng từ điển để thay output hay ép
`staging` thành một bản dịch cụ thể.

- Literal bất biến như URL, email, code, HTTP status phải còn trong output; nếu mất, xử lý R12.
- Các từ phụ thuộc ngữ cảnh như `timeout`, `staging`, `production`, `pool` không bị bypass chỉ vì có
  mặt trong câu.
- Nếu output làm biến dạng thuật ngữ, hiển thị output thật và gắn `Cần kiểm tra thuật ngữ`; lưu ca này
  vào evidence. Không âm thầm “vá” bản dịch.

Ví dụ: `Deploy CI/CD lên staging trước khi merge vào main.` được dịch như một câu; nếu `staging` thành
`stash`, đây là lỗi cần ghi nhận cho Student v2/glossary đã kiểm chứng, không phải lý do thay từ sau dịch.

Bổ sung 2026-12-11 (Student v2, DR-11 §9): tokenizer Core 9 chỉ có ASCII, chữ cái tiếng Việt và `– ’ “ ”` (234 ký
tự; Student v1: 557). Ký tự khác thành `<unk>` nên không bản dịch nào giữ được. Mất gạch ngang dài, ngoặc kép cong hay
emoji thì câu không đổi nghĩa; mất ký hiệu tiền tệ, dấu toán, đơn vị hay chữ cái thì có: `120µs` thành `120s`,
`500.000₫` thành `500.000 bảng`, `25°C ± 2` thành `25C2`. Khi câu nguồn có ký tự như vậy, app gắn ghi chú
`Câu có ký hiệu mô hình dịch không đọc được hoặc đọc sai (…)` (`RuleNote.UNREADABLE_SYMBOLS`) và ghi `R08_unreadable_symbols`
(trường `symbols`) vào nhật ký rule. Đầu vào: `TranslationResult.unreadableContent` (`T5Tokenizer.unreadable(text).content`:
các cụm ký tự encode thành `<unk>`, trừ cụm chỉ mất dấu đổi cách vẽ như biến thể emoji, khung keycap của `2️⃣`, ZWJ: mô
hình vẫn đọc chữ hay số trong cụm đó), lọc bằng `TextRules.unreadableSymbols` (chữ cái, chữ số, ký hiệu tiền tệ và toán học,
`° ′ ″ ‴ ‰ ‱ ℃ ℉`; emoji vừa là dấu toán như `◽ ◾`, hay `↔️ ⤴️ ◻️` viết với dấu kiểu emoji U+FE0F, vẫn tính là emoji,
còn `↔` viết thường là dấu toán). Cùng ghi chú đó cho số mũ hay chỉ số dưới (ký tự có ánh xạ tương thích `<super>` hay
`<sub>`: `² ⁹ ⁿ ₂`, cả chữ như `ˣ ᵏ`; trừ `ª º ™ ℠`) đứng ngay sau chữ số, hay sau `)` mà ngay trước nó là chữ số (hay sau
một chuỗi ký tự như vậy bắt đầu ở đó): tokenizer đọc chúng thành chữ số hay chữ cái bình thường (không còn là số mũ) nên số bị đổi (`2³²` thành `232`, `10⁹` thành
`109`, `2ⁿ` thành `2n`, `2ˣ` thành `2x`, `(n+1)²` thành `(n+1)2`); đầu vào là `TranslationResult.rewritten`, lọc bằng
`TextRules.rewrittenNumbers`. Sau chữ cái thì đó là đơn vị hay công thức vẫn giữ nghĩa (`50m²` đọc thành `50m2`, `CO₂`
thành `CO2`, `Ca(OH)₂` thành `Ca(OH)2`), không ghi chú; `(a+b)²` cũng không, như `x²`. Đuôi số thứ tự tiếng Anh (`1ˢᵗ`,
`2ⁿᵈ`, `3ʳᵈ`, `4ᵗʰ`) đọc thành `2nd`, giữ nghĩa, không ghi chú. `TextRules.symbolsToNote`
gộp hai nguồn cho cả lượt dịch lẫn Bộ case rule dịch. Bản dịch vẫn hiện đúng như mô hình trả về; không thay ký hiệu trước khi dịch, không vá sau khi
dịch. Trên 32 498 câu nguồn Phase 03 Validation, 0,31 % câu có ghi chú này (2,4 % có ký tự không đọc được, phần lớn là
`— ‘ « »`). Chỉ gói T5 báo các ký tự này; Marian không báo.

## 5. Rule runtime q4r

### R09 — Tách đoạn theo token

Sau khi tokenizer, nếu input vượt 500 `source_ids`:

1. Tách tại xuống dòng hoặc sau `.`, `!`, `?`, `…`, `;`, `:`.
2. Gom các câu mà mỗi đoạn không vượt 500 `source_ids`.
3. Một câu vẫn quá dài: tách theo whitespace.
4. Không tách bên trong URL, email, code hoặc literal kỹ thuật.
5. Dịch từng đoạn rồi nối bằng một khoảng trắng; ghi `segment_count`.

Không cắt bỏ nội dung. Rule này là hàng rào kỹ thuật sau R02; với giới hạn 500 ký tự, nó hiếm khi kích
hoạt nhưng vẫn cần cho các token hoá bất thường.

### R10 — Giới hạn sinh và hypothesis hoàn thành

Giữ beam theo manifest (`EN→VI = 4`, `VI→EN = 6`). Không thay `generation_config` của Core.

```text
max_output_ids = min(512, 2 × source_ids + 20)
```

Khi chạm ngưỡng, trả hypothesis hoàn thành tốt nhất nếu có. Chỉ ép EOS nếu chưa có hypothesis hoàn
thành. Đây là policy hiện hữu trong `GenerationParams.maxLengthFor` và `BeamSearch(preferFinished = true)`.

**Bổ sung 2026-12-10: gói greedy (Student v2, `mt_package_v3.md` §6, DR-11).** Hai đoạn trên áp dụng cho gói beam v2.
Gói v3 giải mã greedy đúng protocol đánh giá của Core 9 (`protocol.decoding` trong report validation/test:
`num_beams=1`, `do_sample=false`, `max_new_tokens=391`), ghi ở khối `generation` của manifest; app không đổi các
giá trị này, chỉ thêm cap R10 dưới đây.

- Cùng công thức, 512 thay bằng `max_new_tokens` của gói:

  ```text
  max_output_ids = min(max_new_tokens, 2 × source_ids + 20)
  ```

  `source_ids` gồm tiền tố `en: `/`vi: ` và `</s>`.
- Greedy chỉ giữ một hypothesis nên không có hypothesis hoàn thành để chọn. Chạm ngưỡng mà chưa sinh `</s>` thì output
  chưa kết thúc (`TranslationResult.unfinished`). App hiển thị đúng output đã sinh, gắn cảnh báo
  `Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài trước khi kết thúc câu.` và ghi sự kiện
  `R10_unfinished_output` vào nhật ký rule trên máy (`files/mt_rules/log.jsonl`, Cài đặt → Nhật ký rule dịch): output
  thô, `source_ids`, số đoạn, số bước giải mã, package ID, hash manifest/model. Không ép EOS, không viết tiếp, không sửa
  output. Hướng dẫn tiếp nhận Core 9 (§4) yêu cầu UI hiển thị trạng thái chưa kết thúc khi thiếu EOS, không coi đó là
  bản dịch hoàn tất.
- Input nhiều dòng hoặc nhiều đoạn R09: chỉ cần một đoạn bị cắt là cả bản dịch mang cảnh báo.
- R11 và R12 vẫn chạy sau R10 như cũ. Output bị cắt mà mất literal bất biến thì R12 vẫn từ chối; log ghi cả hai sự kiện,
  mọi sự kiện R08/R10/R12 đều có cờ `unfinished`.
- R09 giữ 500 `source_ids` mỗi lần gọi, dưới giới hạn 605 Core đã đánh giá trên test (`mt_package_v3.md` §3).
- Số hiệu chỉnh R08/R12 (DR-07 §16, `TextRulesCalibrationTest`) và phép so theo rule (DR-07 §18) đo trên output
  Student v1 q4r. Đã đo lại hiệu chỉnh trên output của gói Student v2 (2026-12-11,
  `evidence/phase04/mt_rules_v1_core9/calibration.json`, DR-11 §10): đạt ngân sách, R12 115 câu (v1: 145), R08 169 câu
  (v1: 272) trên 32 498 câu Phase 03 Validation. Phép so theo rule (DR-07 §18) chưa chạy lại cho Student v2.

Kiểm chứng: `TurnRunnerTest` (translator giả trả `unfinished = true`: ghi chú, sự kiện log, thứ tự R08/R10/R11, input
nhiều dòng, R12 trên output bị cắt, ghi chú đi theo tin nhắn và lưu trong lịch sử; output đã kết thúc giữ nguyên kết quả
cũ). Bộ case cố định của §8 chạy lại cho Student v2 (2026-12-11), evidence ở `evidence/phase04/mt_rules_v1_core9/`:
tầng 1–2 bằng `tools/mt/run_rule_tiers_t5.py` (tầng 1: candidate fp32 qua `generate()` của Hugging Face, giải mã như
Core 9; tầng 2: graph đã đóng gói chạy trên PC, giải mã thuần và theo cap R10 + R11 của app), tầng 3 từ APK (Cài đặt →
Bộ case rule dịch) trên emulator: 41/41 case đúng quyết định của chính sách (DR-11 §10).

### R11 — Gộp lặp output

Sau giải mã, nếu một cụm từ dài 1–3 từ lặp liên tiếp từ bốn lần trở lên, chỉ giữ một lần và đặt cờ
`repeat_cleanup_applied`.

| Output thô | Output hiển thị |
|---|---|
| `Please please please please deploy.` | `Please deploy.` |
| `No no no.` | Giữ nguyên, vì chỉ lặp ba lần |

## 6. Kiểm tra output và hiển thị

### R12 — Output không hợp lệ về cấu trúc

Nếu output rỗng, chỉ có whitespace, hoặc làm mất URL/email/code/HTTP status có trong source:

- Không tạo bubble dịch thành công.
- Hiện `Không thể tạo bản dịch hợp lệ. Hãy thử lại hoặc nhập câu rõ hơn.`
- Giữ nguyên source để người dùng sửa/gửi lại.
- Ghi lỗi và thông tin package vào log.

URL, email, đường dẫn và code phải đứng nguyên trong output (`TextRules.wholeIn`, bổ sung 2026-12-11 sau vòng rà soát 6
đến 10). Nếu literal bắt đầu hay kết thúc bằng chữ cái, chữ số hoặc `_` thì ở đầu hay cuối đó output không được dính thêm
chữ, số hay `_` (với URL, email và đường dẫn cũng không được thêm một dấu chấm rồi chữ). Vì vậy `10.0.0.2` → `10.0.0.25`,
`192.168.1.10` → `192.168.1.100`, cổng `:80` → `:8080`, `--port=80` → `--port=8080`, `…\desktop` → `…\desktop2`,
`getUserById` → `getUserByIds`, `dat@example.com` → `mr.dat@example.com` và `example.com` → `example.com.vn` đều bị từ
chối. Dấu câu, ngoặc, dấu nháy hay cổng ngay sau literal thì vẫn được (`192.168.1.10.`, `(192.168.1.10)`,
`example.com:8080`). Phần chính câu nguồn đã dính liền literal cũng được giữ, nên output giữ nguyên câu nguồn không bao
giờ mất literal (`TextRulesCalibrationTest.everySourceKeepsItsOwnLiterals` kiểm trên mọi câu Validation). Code vẫn được
thêm hay bớt khoảng trắng, kể cả khoảng trắng giữa nó và từ kề bên trong câu nguồn: `Name=ExternalTaskbar` vẫn giữ
`Name=External` của `Name=External Taskbar`. Mã HTTP chỉ đổi khi thêm chữ số (`504` → `5040` bị từ chối, `504s` thì
không); chữ số câu nguồn đã dính liền ngay trước mã thì không tính (`HTTP/1.1404`). Tên miền không bị cắt trước
`.nhãn`: `dantri.com.vn`, `tuyensinh.hust.edu.vn`, `www.lazada.com.my`, `www.india.gov.in/hoi-dap` là một địa chỉ (bản
dịch giữ nguyên thì hợp lệ, bản dịch còn `dantri.com` thì bị từ chối); `docker-compose.dev.yml`, `socket.io.js`,
`localhost.localdomain` không phải địa chỉ (hai tên đầu là tên tệp, không bất biến); tên lớp, gói, khóa cấu hình như
`java.io.File`, `android.app.Activity`, `info.app.name=payment-service` là một khối code. Chỉ khi sau dấu chấm là từ mở
đầu câu tiếp theo gõ liền không cách thì địa chỉ dừng ở đó (`TechLiterals.proseAfterHost`): từ có chữ ngoài ASCII
(`example.com.Đăng`, `example.com.Bật/Tắt`), hoặc từ ASCII chỉ viết hoa chữ cái đầu, không có `=` hay `/` ngay sau, là từ
thường gặp tiếng Việt hay tiếng Anh (cả `I`, `A`) hay, nếu dài từ hai chữ cái, là âm tiết tiếng Việt không dấu hoặc đuôi
tệp. Với `example.com.Sau đó`, `example.com.Vui lòng`, `example.com.Then`, `example.com.I think`, `example.com.Log in` thì
`example.com` là địa chỉ, nên bản dịch `See example.com. Then log in.` hợp lệ. Nhãn viết thường không dấu luôn thuộc cả
tên (mã quốc gia `.my`, `.in`, khóa `.name=`, gói `.work`), từ ASCII có `=` hay `/` ngay sau cũng vậy
(`info.app.Name=…`); tên lớp viết hoa trùng các dạng trên (`com.example.app.Dao`) thì cũng bị tách như vậy (đánh đổi đã
chấp nhận). Từ khác (`example.com.Click`, `example.com.sau`) thì cả cụm thường vẫn là một khối: code (bản dịch phải giữ
đủ cả cụm, chỉ được thêm dấu cách, nên bản dịch tách câu mà giữ nguyên từ đó vẫn hợp lệ, còn dịch hay đổi hoa thường từ
đó thì bị từ chối), URL nếu có `www.` (bản dịch tách câu bị từ chối), tên tệp nếu là đuôi tệp viết thường
(`example.com.so`, không bất biến nên R12 không kiểm địa chỉ); một chữ cái viết thường (`example.com.i`) thì không thành
literal nào. Vì vậy nên gõ dấu cách sau dấu chấm. Cổng vẫn thuộc địa chỉ (`localhost:3000.Sau đó`, `dantri.com.vn:8080.Sau đó`: bản dịch đổi thành `:3001` hay
tách thành `: 8080` bị từ chối).

Bổ sung 2026-12-11: literal bị mất là ký hiệu điều khiển của tokenizer có trong source (`</s>`, `<pad>`, `<unk>`, với
T5 cả `<extra_id_N>`; `Translator.controlTokens`). Tokenizer đọc các chuỗi này thành id điều khiển cả khi nằm trong
chữ người dùng (mặc định của Hugging Face, đúng cách Core chấm), nên output không bao giờ giữ được chúng và "thử lại"
vô ích. R12 vẫn từ chối như trên, nhưng thông báo nêu tên ký hiệu và bảo bỏ hoặc viết khác
(`TurnRunner.controlTokenMessage`); log có thêm `control_tokens`. Không đổi cách tách token (hợp đồng
`mt_package_v3.md` §5). Tương tự khi literal bị mất chứa ký tự tokenizer đọc thành `<unk>` (bổ sung R08 ở trên), ví dụ
`` `x ≥ 0` `` hay địa chỉ web có `ü`: thông báo nêu ký hiệu (`TurnRunner.unreadableLiteralMessage`), log có `unreadable`.
Ở đây dùng `TranslationResult.unreadable`, gồm cả cụm chỉ mất dấu đổi cách vẽ: `` `2️⃣` `` trong code thành `` `2` `` thì
R12 vẫn nêu `2️⃣`, dù R08 không ghi chú cho cụm đó. Cả `TranslationResult.rewritten`: ký tự tokenizer đọc thành ký tự
khác (`…` thành `...`, `²` thành `2`, `™` thành `TM`, khoảng trắng độ rộng 0, khoảng trắng không ngắt và `▁` thành dấu
cách; tokenizer không bỏ hẳn ký tự nào). Nghĩa thường không đổi nên R08 không báo (trừ số mũ sau chữ số, xem bổ sung R08),
nhưng không bản dịch nào viết lại đúng như đã gõ: `` `fetch(…)` `` luôn bị R12 từ chối, và thông báo nêu `…`. Hàm
`TurnRunner.unwritableInLost` chọn các ký tự này cho cả lượt dịch lẫn Bộ case rule dịch. Ký tự không hiện ra (ZWJ, gạch
nối mềm, dấu chọn kiểu, ký tự tag, dấu hướng chữ, ký tự lấp chỗ Hangul, ô chữ nổi trống) được ghi dạng `U+200D` trong
thông báo (`TurnRunner.shown`; tối đa 4 ký tự mỗi cụm, sau đó `…`), trừ khi nó chỉ đổi cách vẽ một emoji hay ký hiệu
(`❤️`, `‼️`, cờ England, `#️⃣`); chữ cái hay ký hiệu ASCII kèm ký tự ẩn vẫn được ghi rõ (`ệ (U+FE0F)`, `= (U+200D)`). Tên có chữ viết từ phải sang trái
hay chữ số Ả Rập–Ấn được bọc giữa U+2068 và U+2069 để danh sách giữ đúng thứ tự trong câu thông báo.
Dấu câu, ký hiệu hay emoji không phải ASCII dính sát cuối URL, đường dẫn hay flag (`…/docs👍`, `«…/a»`, `…/docs…`)
không thuộc literal (`TechLiterals.trimEnd`): Student v2 không viết được chúng nên giữ chúng trong literal thì R12 từ
chối cả bản dịch đã giữ đúng địa chỉ. Ký tự mà bộ Unicode của máy chưa biết (emoji mới hơn bản Android) và ký tự dùng
riêng cũng vậy. Chữ cái (kể cả `ü`), chữ số và dấu kết hợp vẫn thuộc literal, trừ dấu chỉ đổi cách vẽ (biến thể emoji,
khung keycap, dấu nối CGJ). Cả chuỗi dấu như vậy bắt đầu ngay sau `=` (kể cả dấu nháy mở; dấu nháy ASCII đóng vẫn bị cắt
như dấu câu) cũng thuộc literal vì đó là giá trị (`--sep=•`, `--sep='•` của `--sep='•'`, `?q=€`, `--icon=❤️` giữ trọn
emoji): bản dịch mất nó thì R12 vẫn từ chối và nêu ký hiệu. Token dạng `x=y` có emoji dính (`Gia=150k😍`) vẫn là chat như
trước, không phải code. Địa chỉ IPv4 đứng trước dấu chấm cuối câu vẫn là địa chỉ (`Máy chủ ở 192.168.1.10.`, cả cổng như
`192.168.1.1:8080.`), nên bản dịch đổi hay thêm số bị R12 từ chối. Số tiền viết như IPv4 (`1.000.000.000/tháng`: có nhóm
`000` bắt đầu bằng 0) không phải địa chỉ (chỉ là số phiên bản, không bất biến). `k:/`, `k:/.` hay `k:/)` trong chat không
phải literal: ổ đĩa chữ thường phải có tên sau `:/` hay `:\`, tên có thể bắt đầu bằng `. $ % ~ @ # ( [` (`c:\.vscode`,
`c:\$Recycle.Bin`, `d:\[Phim]`). Gạch đôi quanh lời văn cũng không phải flag: tên flag phải kết thúc bằng chữ cái, chữ
số hoặc `_`, không dính chữ tiếng Việt hay `-` (`--hết--`, `--het--`), và flag không có `=` mà `--` kế tiếp trên dòng
dính sau một từ là cặp gạch quanh lời văn (`--anh trai tôi--`, `--as I said--`); mũi tên `-->` (`Settings-->General`)
không đóng cặp nào.

Không có rule tự động đáng tin để kết luận mọi output “vô nghĩa” như `Name` hay `Commodorescript`.
R03–R04 ngăn các ca thuật ngữ đơn lẻ; các lỗi còn lại phải được ghi thành test/evidence.

### R13 — Giao diện text-only

Khi message tạo từ bàn phím:

- Chỉ hiển thị `MT <thời gian> ms`.
- Không hiện `STT --`, `TTS --`, tổng thời gian gồm STT/TTS, hay toast `Không nghe thấy giọng nói`.
- Toast microphone chỉ xuất hiện sau thao tác voice thất bại.
- Bubble hiển thị ngôn ngữ nguồn, source, output và cảnh báo rule đã kích hoạt.

## 7. Lexicon đặc biệt từ Phase 1

Phase 1 có bốn nhóm chính: `Hỗ trợ kỹ thuật / xử lý sự cố`, `Software / UI`, `CLI / Command`,
`Code & Technical Reference`; và tag `has_error`, `has_command`, `has_ui`, `has_code_or_api`,
`has_path`, `has_config`, `has_version`. Chúng là nguồn lấy ứng viên, không phải glossary runtime.

Không dùng trực tiếp `AppProduct/docs/data/it_term_candidates.tsv`: file này được sinh cho TTS từ release
legacy và có token nhiễu hoặc từ thông thường như `Name`, `of`, `App`, `Core`, `game`.

Tạo lexicon app version riêng, được review thủ công, với ba nhóm không chồng lấp:

```json
{
  "schema_version": "1.0",
  "preserve_exact": {
    "acronyms": ["API", "CPU", "RAM", "JWT", "HTTP", "HTTPS", "SDK", "SQL", "CI/CD"],
    "technologies": ["JavaScript", "TypeScript", "React", "Docker", "Kubernetes", "PostgreSQL", "MySQL", "Git", "Linux"],
    "patterns": ["url", "email", "file_path", "code", "http_status", "version", "identifier"]
  },
  "keep_with_context_warning": [
    "timeout", "production", "staging", "deployment", "migration", "database",
    "pool", "commit", "merge", "branch", "request", "response", "cache", "token"
  ],
  "short_dialogue_words": {
    "en_to_vi": ["yes", "no", "hello", "thanks", "please", "sorry"],
    "vi_to_en": ["ừ", "vâng", "không", "chào", "cảm ơn", "xin lỗi"]
  }
}
```

Ánh xạ từ Phase 1 vào review:

| Nguồn Phase 1 | Nhóm lexicon cần xem xét | Không được suy ra tự động |
|---|---|---|
| `has_code_or_api` | `preserve_exact` cho code, API, identifier, công nghệ | Mọi từ tiếng Anh trong câu |
| `has_command`, `has_path`, `has_version` | pattern bất biến | Dịch hay không dịch cả câu lệnh |
| `has_error`, `has_config`, `has_ui` | `keep_with_context_warning` | Gán một nghĩa cố định cho `error`, `settings`, `timeout` |
| Nhóm primary | Chọn mẫu review/test đa miền | Tự coi nhóm là nhãn glossary |

Quy trình thêm term: lấy ứng viên theo tag → loại token phổ thông/nhiễu → phân vào đúng một nhóm →
thêm test dạng một từ và trong câu → tăng version lexicon. Không thêm term vào `preserve_exact` nếu nó
có thể cần dịch theo ngữ cảnh.

## 8. Evidence và nghiệm thu

Mỗi lần thay lexicon hoặc rule phải lưu: input chuẩn hoá, chiều đã chọn, rule/cảnh báo kích hoạt,
`source_ids`, số đoạn, output thô, output sau cleanup, package ID, hash manifest/model và thời gian MT.

Đánh giá ba tầng, cùng bộ case cố định:

| Tầng | Mục tiêu |
|---|---|
| Student v1 trước nén | Xác định lỗi vốn có của checkpoint |
| q4r reference runner | Đo export/quantization, chưa áp dụng policy UI nếu đo tổn thất thuần |
| APK Android sau toàn bộ rule | Đo chất lượng triển khai thực tế và UX |

Không gọi kết quả tầng APK là “tổn thất quantization”. Policy app, segment, length cap và cleanup đều có
thể thay output.

### Bộ test bắt buộc

| Case | Kết quả bắt buộc |
|---|---|
| `JavaScript`, `API`, `404`, URL, email, code | R03, giữ nguyên, không gọi Marian |
| `timeout`, `production`, `database connection pool` | R04, giữ nguyên và cảnh báo ngữ cảnh |
| `yes`, `no`, `hello`, `ừ`, `cảm ơn` | R05, dịch |
| Chọn VI→EN + `Hello, how are you?` | R06, cảnh báo sai chiều |
| Chọn VI→EN + `Tôi cần deploy API lên production.` | Cho dịch, không chặn câu trộn |
| `toi can kiem tra loi API` | R07, cảnh báo thiếu dấu, vẫn dịch |
| `Deploy CI/CD lên staging trước khi merge vào main.` | R08, dịch cả câu và ghi review nếu term biến dạng |
| 500 / 501 ký tự | Cho gửi / chặn gửi |
| Input >500 `source_ids` | R09, tách đoạn không mất nội dung |
| Output lặp bốn lần | R11, gộp lặp |
| Text-only | Không xuất hiện STT/TTS hay toast microphone |

## 9. Việc không làm

- Không sửa Student v1, checkpoint hash, metric Phase 03, tokenizer, prefix hoặc `generation_config`.
- Không tự đổi chiều dịch chỉ vì detector nghi ngờ.
- Không tự khôi phục dấu, sửa chính tả hay ép nghĩa từ IT.
- Không dùng dictionary để âm thầm thay output model trong câu.
- Không dùng output q4r hoặc output đã cleanup làm nhãn train Student v2.
- Không đưa toàn bộ term candidates Phase 1 vào lexicon runtime khi chưa review và test.

Lỗi nghĩa còn lại như `foreign key constraint` dịch sai hoặc `staging` thành `stash` là evidence cho
Student v2 hoặc một glossary có đánh giá riêng; không được báo là đã giải quyết chỉ bằng rule app.
