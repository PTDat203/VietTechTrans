# DR-11 — Student v2 (Core 9th A10/10) trên app: engine T5 và gói MT v3

**Trạng thái:** đã chốt; phần hiển thị glossary bổ sung bởi [DR-12](DR-12_danh_dau_thuat_ngu.md) (2026-12-20: gạch chân, chú thích, Hội thoại, báo không khả dụng) · **Ngày:** 2026-12-11 · **Người viết:** Đạt (Claude soạn) ·
**Liên quan:** thay thế một phần [DR-07](DR-07_engine_dich_goi_mt.md) (model và gói Marian §6–7, lượng tử hoá §13–14;
giữ §12 giới hạn đầu ra R10, §16 chính sách rule dịch text v1, §17 kiểm APK); hợp đồng
[mt_package_v3.md](../contracts/mt_package_v3.md); Core `local_experiments/9th core` (commit `acd86f5`), run
`jobs/phase03/a10-10-20261207-001`; `tools/mt/{build_t5_onnx,t5_ref,package_mt,run_rule_tiers_t5}.py`;
`app/.../mt/t5/`, `mt/glossary/`, `mt/MtPackageV3.kt`, `mt/Segmenter.kt`; evidence
`evidence/phase04/mt_core9_variants/`, `mt_core9_q44_b16c/`, `mt_rules_v1_core9/`

## 1. Bối cảnh & ràng buộc

Core cập nhật lần thứ 9 (2026-12-07…10): dữ liệu mới (train 71 791 cặp; validation và test mỗi tập 4 000 cặp mỗi
chiều, câu thật từ 16 nguồn công khai), teacher mới (EnViT5 tinh chỉnh một LoRA chung cho hai chiều rồi gộp vào trọng
số) và Student mới: **A10/10**, giữ 10/10 block của teacher (bỏ block 3 và 8 ở mỗi phía), chép nguyên trọng số, không
train lại. Core bàn giao qua `handoff/phase04-handoff.json` (sha256 `88fe083b…a6a2`) và hướng dẫn
`docs/phase03/TIEP_NHAN_APP_PRODUCT.md`. Yêu cầu của người dùng (2026-12-10): "bên core vừa update … bạn hãy thay đổi
phần app sao cho phù hợp với core".

Ràng buộc:

- Offline hoàn toàn, APK không có quyền Internet, chỉ `RECORD_AUDIO` (DR-09). Không sửa gì trong `Core/`.
- Chất lượng là ưu tiên, tốc độ chỉ cần "không quá lâu" (người dùng chốt, DR-07 §14); app vẫn nhẹ nhất có thể.
- Chạy được trên mọi máy ARM64 app hỗ trợ, kể cả máy không có lệnh dotprod/i8mm: chỉ dùng `MatMulNBits` 4-bit, vì
  8-bit không có kernel nhanh trên các máy đó (DR-07 §13: 15–30 s mỗi câu).
- Chính sách rule dịch text v1 (DR-07 §16): không đổi chữ đầu vào ngoài R01, không vá bản dịch bằng từ điển.
- Theo hợp đồng của Core: tiền tố đầu vào `"en: "`/`"vi: "`, greedy `max_new_tokens` 391, bỏ tiền tố đầu ra
  `vi:`/`en:` như `validation.remove_prefix`; câu chưa kết thúc thì hiển thị trạng thái, không thêm `</s>`; glossary
  chỉ tra trên bản dịch để hiển thị.

## 2. Định nghĩa

- **Student v2 = A10/10:** T5 v1.1 (gated-GELU, RMSNorm), d_model 768, 10 + 10 lớp, 12 head × 64, vocab 50 048,
  `lm_head` riêng; 242 065 152 tham số. Một model cho cả hai chiều, chọn chiều bằng tiền tố.
- **Greedy:** mỗi bước lấy token có xác suất lớn nhất; dừng ở `</s>` hoặc giới hạn số token.
- **R10 (giới hạn đầu ra của app):** `min(391, 2 × số id nguồn + 20)`. Chạm giới hạn mà chưa có `</s>` thì kết quả
  được đánh dấu **chưa kết thúc** (`TranslationResult.unfinished`): app hiện ghi chú, ghi nhật ký, không cắt bớt hay
  viết tiếp bản dịch (R11 vẫn gộp cụm lặp như mọi bản dịch).
- **`q44`:** mọi lớp Linear và `lm_head` được lưu thành hai bảng 4-bit (trọng số và phần dư) nhân rồi cộng lại, gần
  độ chính xác 8-bit nhưng chỉ dùng kernel 4-bit; embedding tra bảng 8-bit khối 64. `b16`: khối 16 giá trị dùng chung
  một hệ số; `c`: tìm ngưỡng cắt từng khối (`--clip`); `accuracy_level` 4: activation int8 khi máy có kernel.
- **Lưu không nén + ánh xạ bộ nhớ:** file `mt/model.onnx` nằm trong APK ở dạng *stored*; app mở nó bằng
  `AssetManager.openFd` và ánh xạ thẳng vào bộ nhớ (`MappedByteBuffer`), không chép ra bộ nhớ trong.
- **Glossary Core 9 v50/r02:** bộ thuật ngữ IT của Core (3 105 mục, `complete=false`).

## 3. Quy trình hoạt động

```mermaid
flowchart LR
  IN["Chữ gõ / nghe / ảnh"] --> R0["R01 chuẩn hoá; R02–R07 rule đầu vào"]
  R0 --> SEG["Segmenter (R09): mỗi đoạn ≤ 500 id"]
  SEG --> TOK["T5Tokenizer: tiền tố en:/vi: + chữ + &lt;/s&gt;"]
  TOK --> ENG["T5Engine (ONNX Runtime, luồng 'mt'): encoder 1 lần, decoder từng bước có KV cache, greedy, cap R10"]
  ENG --> DEC["Giải mã, bỏ tiền tố vi:/en:, R11 gộp lặp, nối các đoạn"]
  DEC --> CHK["R08 / R12 kiểm đầu ra; R10 ghi chú 'có thể chưa hết'"]
  CHK --> UI["Hội thoại / Dịch nhanh"]
  DEC --> GL["Glossary.lookup trên bản dịch"] --> TC["Thẻ 'Thuật ngữ trong bản dịch' (chỉ màn Dịch)"]
```

`CoreMtProvider` đọc `assets/mt/manifest.json`: schema 3 → `T5Translator`, schema 2 → `MarianTranslator` (gói cũ
vẫn đọc được). `T5Translator` có một `T5Engine` (một phiên ONNX Runtime, 2 luồng intra-op) dùng cho cả hai chiều; mọi
việc nạp, dịch, giải phóng chạy trên một luồng nên không chồng nhau.

## 4. Ứng viên

**Biến thể lượng tử hoá** (đo trên PC i5-12500H, ONNX Runtime 1.30.0; mẫu 400 câu Phase 03 Validation, 100 câu mỗi
tập mỗi chiều; chi tiết và cách đo: `evidence/phase04/mt_core9_variants/README.md`):

| Biến thể | MB | Bước trùng HF fp32 EN→VI / VI→EN | chrF++ chênh HF EN→VI / VI→EN | ms/bước (int8 / không int8) | RAM một phiên | Chạy nhanh trên ARM không dotprod |
|---|---|---|---|---|---|---|
| `fp32` | 968,4 | 100 % / 100 % | 0 / 0 | 16,3 / — | 943 MB | — (chỉ để chứng minh khớp HF) |
| **`q44_b16c`** | **360,0** | **99,1 % / 99,1 %** | **+0,03 / −0,18** | 14,4 / 68 | 583 MB | có |
| `q44_b32c` | 302,7 | 98,9 % / 98,7 % | −0,23 / −0,30 | 11,4 / 54 | 426 MB | có |
| `q8_b32` | 280,2 | 98,9 % / 98,6 % | −0,22 / −0,32 | 7,4 / 292 | 343 MB | **không** |
| `q4re8_b16c` | 230,9 | 97,2 % / 96,9 % | −0,02 / −0,74 | 9,3 / 45 | 357 MB | có |
| `q4r_b16c` | 251,9 | 97,2 % / 96,8 % | −0,22 / −0,68 | 9,6 / — | 377 MB | có |
| `q4_b16c` | 190,6 | 94,2 % / 93,5 % | −1,19 / −1,40 | 8,4 / — | 301 MB | có |

**Cách đặt model vào APK:**

| Cách | APK arm64 | Bộ nhớ trong sau khi cài | Ghi chú |
|---|---|---|---|
| Nén như các asset khác, lần đầu chép ra `noBackupFilesDir/mt/` rồi nạp | nhỏ hơn khoảng 15 % phần model (~50 MB) | APK + bản chép 360 MB | lần mở đầu tiên chờ chép |
| **Lưu không nén (`noCompress`), ánh xạ thẳng từ APK** | 521 MB | chỉ APK | trang của file là bộ nhớ sạch, hệ thống thu hồi được khi thiếu RAM |

## 5. Tiêu chí

Theo thứ tự người dùng chốt (DR-07 §14): (1) gần HF fp32 nhất, tức gần số Core báo; (2) chạy được trên mọi máy ARM64
app hỗ trợ (chỉ kernel 4-bit); (3) dung lượng và RAM; (4) tốc độ "không quá lâu". Đúng hợp đồng Core (tiền tố, greedy,
bỏ tiền tố, glossary chỉ hiển thị) và chính sách rule v1.

## 6. Ứng viên được chọn

Gói `vtt-core9-a10-q44_b16c` 2.0.0, schema 3.0 (362,4 MB): `model.onnx` biến thể `q44` khối 16 + clip,
`accuracy_level` 4 (360 004 238 B, sha256 `24e95c3be436f5e1b2bfe8bd808f2ba13165ef694a27b73abc8ef1f7385016fa`),
tokenizer (vocab, merges, charsmap), `golden.jsonl` (40 câu), `glossary.json` (Core 9 v50/r02, giữ nguyên byte),
`LICENSE_NOTES.md`, `manifest.json`. `mt/model.onnx` lưu không nén trong APK và được ánh xạ từ APK.

## 7. Lý do chọn & thiết kế tích hợp

**Lý do:**

1. *Chất lượng:* `q44_b16c` gần HF nhất trong mọi biến thể chạy được bằng kernel 4-bit, gần hơn cả `q8`: 99,1 % bước
   trùng token HF; chrF++ chênh nằm trong nhiễu (khoảng tin cậy 95 % chứa 0). `q4re8_b16c` nhỏ hơn 129 MB nhưng VI→EN
   thấp hơn HF 0,74 chrF++ (khoảng tin cậy không chứa 0). Graph fp32 trùng HF 80/80 câu (id greedy) và 400/400 câu
   trên mẫu so sánh, nên phần chênh chỉ do lượng tử hoá.
2. *Máy không dotprod:* chỉ dùng `MatMulNBits` 4-bit (có kernel NEON cho mọi ARM64); loại `q8`.
3. *Dung lượng:* chấp nhận APK 521 MB để giữ chất lượng; lưu không nén nên sau khi cài không tốn thêm bản chép 360 MB.
4. *Tốc độ:* trên emulator, câu thường 145–671 ms (trung vị khoảng 300 ms) vẫn trong mức "không quá lâu". So với
   Student v1 trên cùng bộ case thì từ ngang bằng đến chậm hơn khoảng 2 lần, tuỳ lần đo (emulator dao động mạnh, §10);
   trên 20 câu mẫu của "Kiểm tra máy này" thì chậm hơn 1,8–2,8 lần (445 / 505 ms và 395 / 384 ms ở hai đợt đo, so với
   157 / 215 ms); câu chạm giới hạn độ dài chậm hơn rõ.

**Lùi khi cần** (RAM, dung lượng hoặc tốc độ trên máy thật không chấp nhận được): `q44_b32c` rồi `q4re8_b16c`; cùng
kiến trúc graph và code app, không sửa code, ba bước:

1. `python -I tools/mt/package_mt.py --source core9 --variant q44_b32c`;
2. `python -I tools/mt/t5_ref.py record --onnx app/src/main/assets/mt/model.onnx --summary
   evidence/phase04/mt_core9_variants/summary.json --out evidence/phase04/mt_core9_q44_b32c/run.json` (`check_apk.py`
   tìm evidence của gói ở `evidence/phase04/mt_core9_<biến thể>/run.json`);
3. build lại APK rồi chạy `check_apk.py`.

**Thiết kế tích hợp:**

- Python: `build_t5_onnx.py` (graph T5 có KV cache, tên input/output trong hợp đồng §4, build tất định);
  `t5_ref.py` (tham chiếu greedy, `verify/compare/eval/summarize/record`); `package_mt.py --source core9` (kiểm hash
  handoff, manifest candidate, glossary; ghi `manifest.json` schema 3.0); `check_apk.py` (gói v3 trong APK, model ở
  dạng stored); `run_rule_tiers_t5.py` (tier 1–2 của bộ case rule).
- Kotlin: `T5Tokenizer` (BPE như `T5TokenizerFast`), `T5Engine` (encoder, decoder từng bước, greedy, cap R10, R11),
  `T5Translator` (một engine cho hai chiều, luồng "mt", 2 luồng ORT; khi chỉ trả một chiều, như lúc đổi chiều dịch,
  model được giữ thêm 3 s để chiều mới dùng lại; trả cả hai chiều, như khi app chạy nền hay thiếu RAM, thì đóng ngay),
  `T5ModelFiles` (ánh xạ từ APK; chỉ chép ra `noBackupFilesDir/mt/` khi gặp bản build nén model), `Segmenter` (R09 dùng chung
  v2/v3), `MtPackageV3Validator`, `CoreMtProvider` (chọn engine theo schema).
- R10 với greedy: `TranslationResult.unfinished` → ghi chú "Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài
  trước khi kết thúc câu." và mục `R10_unfinished_output` trong nhật ký rule; bản dịch giữ nguyên.
- Ký tự tokenizer không đọc được: `T5Tokenizer.unreadable` → `TranslationResult.unreadable` (mọi cụm thành `<unk>`),
  `unreadableContent` (bỏ cụm chỉ mất dấu đổi cách vẽ: biến thể emoji, khung keycap, ZWJ) và `rewritten` (cụm đọc thành
  ký tự khác: `…` thành `...`, `²` thành `2`, `▁` và khoảng trắng độ rộng 0 thành dấu cách); R08 gắn ghi chú
  `UNREADABLE_SYMBOLS` cho ký hiệu làm đổi nghĩa trong `unreadableContent` (`TextRules.unreadableSymbols`) và cho số mũ
  hay chỉ số dưới sau chữ số, hoặc sau `)` có chữ số ngay trước, trong `rewritten` (`TextRules.rewrittenNumbers`: `2³²`
  đọc thành `232`, `2ˣ` thành `2x`; không tính `Ca(OH)₂` và đuôi số thứ tự `2ⁿᵈ`), R12 nêu ký hiệu (trong `unreadable`
  hoặc `rewritten`, `TurnRunner.unwritableInLost`) khi literal bị mất vì nó (chính sách v1, bổ sung R08/R12 ngày
  2026-12-11). `T5TokenizerParityTest` quét mọi ký tự BMP từ U+0020, emoji (U+1F000–U+1FFFF) và dấu chọn kiểu: ký tự nào
  không được nêu đều giải mã ra lại đúng như đã gõ (so sau chuẩn hoá NFC).
- Dấu câu, ký hiệu hay emoji không phải ASCII (không phải chữ cái, chữ số hay dấu kết hợp) dính sát cuối URL, đường
  dẫn, flag (`…/docs👍`) không thuộc literal (`TechLiterals.trimEnd`), trừ chuỗi dấu bắt đầu ngay sau `=` (đó là giá trị:
  `--sep='•'`, `--icon=❤️`): Student v2 không viết được chúng, nên tính chúng vào literal thì R12 từ chối cả bản dịch
  đúng. URL có scheme, `www.` hay đường dẫn, đường dẫn ổ đĩa, flag có giá trị gõ riêng mà mẫu chạy qua dấu dính ở cuối
  vẫn được giữ nguyên (R03), như trước; `vnexpress.net👍`, `/api/users👍`, `--force👍` vẫn dịch như trước. Mẫu đường dẫn
  ổ đĩa dùng lượng từ possessive vì R03 so cả token với nó: engine regex ICU của Android quay lui theo cấp số mũ trên
  `C:\aaa…a?` nếu để lượng từ thường.
- R12 so URL, email, đường dẫn và code như một khối nguyên (`TextRules.wholeIn`, sau vòng rà soát 6 đến 10): bản dịch
  dính thêm chữ, số hay `_` vào đầu hay cuối literal (với URL, email, đường dẫn cả dấu chấm rồi chữ) là mất literal, nên
  `192.168.1.10` → `192.168.1.100`, `--port=80` → `--port=8080` bị từ chối; mã HTTP chỉ xét chữ số thêm vào (`504` →
  `5040`; chữ số câu nguồn dính liền như `HTTP/1.1404` thì không). Code vẫn được bỏ dấu cách giữa nó và từ kề bên trong câu nguồn, và phần câu nguồn đã dính liền literal được
  giữ, nên output giữ nguyên câu nguồn không bao giờ mất literal (`everySourceKeepsItsOwnLiterals`, mọi câu Validation).
  Mẫu tên miền không cắt trước `.nhãn` (`dantri.com.vn` là một địa chỉ; `docker-compose.dev.yml` là tên tệp;
  `java.io.File` là code), trừ trước từ mở đầu câu sau gõ liền không cách (`example.com.Sau đó`: địa chỉ là
  `example.com`); nhãn viết thường không dấu thì vẫn thuộc cả tên (`www.lazada.com.my`, `info.app.name=…`); cổng vẫn
  thuộc địa chỉ (`localhost:3000.Sau đó`). Hiệu chỉnh
  Core 9 không đổi; Student v1 thêm 2 câu `digiKam` → `digiKamName` (R12 143 → 145).
- Glossary (`mt/glossary/Glossary.kt` = `core9.phase03.lookup.lookup` của Core): tra trên bản dịch theo ngôn ngữ đích;
  thẻ "Thuật ngữ trong bản dịch" ở màn Dịch nhanh, tối đa 6 mục (thuật ngữ → thuật ngữ ở ngôn ngữ kia, định nghĩa tiếng
  Việt) và ghi chú "bản tạm" vì `complete=false`. Không sửa bản dịch, không đưa vào đầu vào dịch.
- `app/build.gradle.kts`: `androidResources.noCompress += "mt/model.onnx"`.

## 8. Ưu điểm

- Một model cho hai chiều: một lần nạp (2,9 s trên emulator), không còn hai phiên Marian.
- Số trên app gần số Core báo (cùng tokenizer, cùng giải mã, graph fp32 trùng HF); bộ thuật ngữ của Core hiện trên màn
  Dịch.
- Sửa được các lỗi Student v1 người dùng gặp: "Tôi đang học Javascript" ra "I am studying JavaScript." (v1: "I'm
  learning Vocabulary"); giữ địa chỉ web (v1 làm hỏng nên R12 chặn); "không" ra "No." (v1 lặp "No, no, no…").
- Không tốn bộ nhớ trong cho bản chép model.
- Trên General Validation của Phase 03 (câu ngoài miền IT) hơn v1: chrF++ +2,7 EN→VI, +10,7 VI→EN (§10).

## 9. Nhược điểm & rủi ro

| Rủi ro | Cách giảm / phát hiện |
|---|---|
| APK 521 MB (v1: 309 MB); cài bằng file APK cần khoảng 1,1 GB trống (file APK + bản cài) | Ghi trong `docs/bao_cao/thong_so_may_toi_thieu.md`; lùi `q44_b32c` (−57 MB) hoặc `q4re8_b16c` (−129 MB): đóng gói lại, ghi `run.json`, build lại (§7), không sửa code |
| Câu thường trên emulator từ ngang bằng đến chậm hơn v1 khoảng 2 lần (hai lần đo v1 lệch nhau gần 2 lần), 20 câu mẫu chậm hơn 1,8–2,8 lần; câu 500 ký tự chạm giới hạn độ dài mất 10–19 s (v1: 0,8–5,7 s); máy ARM không dotprod ước 136–340 ms/bước (PC 68 ms/bước không int8, điện thoại chậm hơn 2–5 lần), tức khoảng 2–5 s mỗi câu mẫu (trung bình khoảng 14 bước, cộng một lần chạy encoder) | **Chưa đo trên máy thật**: chạy "Kiểm tra máy này"; nếu quá chậm thì lùi biến thể. Sau 10 s app hiện "Mô hình dịch chưa phản hồi…"; màn Dịch có nút Huỷ |
| RAM: 885 MB PSS ở màn Hội thoại khi đủ 4 mô hình giọng nói và mô hình dịch (v1: 797 MB với 6 mô hình) | Ngưỡng 3 GB tối thiểu / 4 GB khuyến nghị giữ nguyên; DeviceCheck đo trên máy |
| Lỗi dịch của Student v2. Trên bộ case rule v1 không mắc: chép nguyên câu không dấu ("toi can kiem tra loi API"), mất `npm install` trong câu có code. Mới thử trên v2: từ ngắn ("chào" ra "The greeting is welcome."), từ IT trong câu ngắn tiếng Anh ("crashes" ra "đổ chuông", "container" ra "thùng", "bug" ra "con bọ"). Bổ sung 2026-12-12 (`evidence/phase04/mt_core9_short_sentences/`): câu mở đầu bằng "Xin chào" ("Xin chào bạn" ra "Please greet me."; 12/14 câu thử chưa đúng) và câu hỏi tiếng Việt ngắn nói qua micro, không có dấu "?" ("Bạn khỏe không" ra "You are not sick?"); mô hình gốc của Core cũng sai các câu này. Câu tiếng Anh bị bộ nhận dạng kết thúc bằng dấu phẩy có thể bị dịch tiếp ("I cannot connect to the network," thêm vế "nhưng tôi vẫn có thể kết nối mạng"). v1 cũng sai: "React" ra "phản ứng"; câu "Deploy CI/CD lên staging…" (v2: "staging" thành "upstage"; v1: "Delloy") | Không vá (chính sách v1). R07/R08/R12 vẫn báo; hướng dẫn trong app ghi ví dụ và mẹo thêm ngữ cảnh; chuyển danh sách cho Core |
| Kém v1 trên IT Validation của Phase 03 (chrF++ −8,1 EN→VI, −5,2 VI→EN; 15 252 câu mỗi chiều). Tập này cùng nguồn với dữ liệu train của v1 nên nghiêng về v1 (§10) | Không đổi được ở app (model do Core chọn). Báo cho người làm Core; khi demo nên thử cả câu IT thường gặp. Muốn so công bằng cần chấm v1 trên validation/test của Core 9 |
| Bảng chữ của tokenizer v2 chỉ có 234 ký tự (ASCII, chữ cái tiếng Việt, `– ’ “ ”`; v1: 557). Ký tự khác thành `<unk>` và mất khỏi bản dịch, có khi đổi nghĩa: "120µs" ra "120s", "500.000₫" ra "500.000 bảng", "25°C ± 2" ra "25C2", "3×4" ra "34" (chạy graph đã đóng gói). `…`, `™`, `²` chỉ bị chuẩn hoá thành `...`, `TM`, `2` | Bổ sung R08: câu có ký hiệu tiền tệ, toán, đơn vị hay chữ cái không đọc được thì có ghi chú và mục `R08_unreadable_symbols` trong nhật ký (0,31 % câu Phase 03 Validation); không vá. R12 nêu ký hiệu khi literal bị mất vì nó. Hướng dẫn trong app có giới hạn và mẹo viết bằng chữ. Báo cho người làm Core (chuẩn hoá ký tự khi tạo dữ liệu hoặc thêm ký tự vào vocab) |
| Glossary chưa hoàn chỉnh (50/240 batch, nghĩa chưa duyệt hết) | Thẻ ghi rõ "bản tạm"; chỉ hiển thị |
| Chưa đo được trên validation/test của Core 9 (dữ liệu bị ignore, không có trong repo) | Cần file JSONL từ người làm Core; `t5_ref.py eval` chạy được ngay trên file đó |

## 10. Kiểm chứng

- Graph: `t5_ref.py verify` fp32 = HF 80/80 (id greedy), lệch log-prob lớn nhất 5,3·10⁻⁵; `compare` 400 câu
  (`evidence/phase04/mt_core9_variants/summary.json`). Build lại `q44_b16c` cho đúng sha256 đã đo.
- Kotlin: `T5TokenizerParityTest` (encode 15 278/15 278, decode 15 654/15 654 so với HF fast tokenizer),
  `T5VariantParityTest` (Kotlin + ORT desktop = `t5_ref` từng id: `q44_b16c` của gói 400/400 câu, 6 biến thể khác
  2 400/2 400), `T5GoldenTest`, `GreedyDecodeTest`,
  `T5SegmentationTest`, `T5TranslatorTest`, `T5ModelFilesTest`, `MtPackageV3Test`, `GlossaryParityTest` (27 619 câu,
  0 khác Core), `TermsCardTest`, `TurnRunnerTest` (R10), `AppSmokeTest`.
- Gói và APK: `package_mt.py --source core9` → `APP_MT_PACKAGE=PASS`; `check_apk.py` → `APP_APK_CHECK=PASS` (gói v3
  7 file, `mt/model.onnx` stored, quyền chỉ `RECORD_AUDIO`).
- Chất lượng trên toàn bộ Phase 03 Validation (32 498 câu, graph đã đóng gói, đầu ra theo cap của app;
  `evidence/phase04/mt_core9_q44_b16c/`, `run.json`, `quality.exported` của gói), chrF++ (v1 = Student v1 `q4r` của
  app trên cùng câu, `evidence/phase04/mt_export_q4r/`):

  | Tập (câu mỗi chiều) | v2 EN→VI | v1 EN→VI | v2 VI→EN | v1 VI→EN |
  |---|---|---|---|---|
  | General Validation (997) | 55,07 | 52,38 | 56,76 | 46,10 |
  | IT Validation (15 252) | 58,29 | 66,42 | 56,08 | 61,31 |

  v2 hơn v1 ở General (+2,7 / +10,7) nhưng kém ở IT Validation (−8,1 / −5,2). IT Validation lấy cùng nguồn với dữ liệu
  train của v1 (Phase 02/03), còn v2 train trên dữ liệu mới của Core 9, nên tập này nghiêng về v1; nó không nói v2 dịch
  câu IT kém hơn nói chung, nhưng cũng không chứng minh v2 tốt hơn trên loại câu đó. Trên validation/test của Core 9
  (Core tự chấm bằng HF, 4 000 câu mỗi chiều) v2 đạt 57,02 / 57,17 và 56,54 / 57,16; v1 chưa chấm được trên hai tập này.
  Theo cap của app có 17 câu chưa kết thúc (EN→VI 4, VI→EN 13, đều ở IT Validation); so với giải mã của Core (391
  token, không cap) chrF++ lệch tối đa 0,07.
- Hiệu chỉnh rule trên chính output đó (`TextRulesCalibrationTest -Pvtt.rulesData=core9`,
  `evidence/phase04/mt_rules_v1_core9/calibration.json`): đạt ngân sách báo thừa như v1. Trên cùng 32 498 câu, R12
  chặn 115 câu mất literal (v1: 145), R08 báo 169 câu mất thuật ngữ (v1: 272). Ghi chú ký hiệu không đọc được (bổ sung
  R08) bật ở 102 câu (0,31 %; đo bằng tokenizer HF của Core với cùng bộ lọc).
- Bộ case rule v1 (tier 1–3, `tools/mt/run_rule_tiers_t5.py`, `evidence/phase04/mt_rules_v1_core9/tiers_summary.json`):
  40 case có chữ. Graph đóng gói (giải mã của Core, 391 token) trùng bản fp32 chưa nén 35/40; 5 case khác là
  "Javascript" (fp32: "JavascriptName"), "Data connection pool" (fp32: "database connection pool"), "bạn khỏe không?"
  (fp32: "bạn khỏe chứ?"), câu lặp 500 ký tự `r02-500` (cả hai bản đều chạm 391 token, lặp câu khác nhau) và chuỗi
  "a.a.a…" `r09-ids` (khác số lần lặp). Cap của app (tier 2, chưa có rule giao diện) chỉ đổi `r02-500` và `r02-501`:
  133 id nguồn nên dừng ở 286 token, đánh dấu chưa kết thúc, phần đã dịch là phần đầu của bản không cap (bản fp32 cũng
  chưa kết thúc ở 391 token); trên app, `r02-501` bị R02 chặn vì quá 500 ký tự. APK trên emulator (tier 3) cho đúng
  từng chữ như đường app trong Python ở 19/19 case dịch một đoạn.
- Emulator Pixel_10a (Android 17, x86_64, 4 nhân, 4 GB RAM, chế độ máy bay; chỉ kiểm chức năng và ước lượng):
  - Mở app 1,5 s; nạp MT 2,9 s (STT VI 1,6 s, STT EN 0,8 s, TTS VI 0,9 s, TTS EN 1,3 s).
  - "Kiểm tra máy này", 2 luồng: EN→VI trung bình 445 ms (tối đa 563), 25,1 ms/bước, golden 20/20; VI→EN 505 ms
    (tối đa 891), 29,8 ms/bước, 20/20. 4 luồng không nhanh hơn (EN→VI 579 ms, VI→EN 499 ms) nên giữ 2 luồng.
  - RAM: 885 MB PSS ở Hội thoại khi đủ 4 mô hình giọng nói và mô hình dịch, 996 MB sau "Kiểm tra máy này"; kết luận
    "ĐẠT cấu hình khuyến nghị".
  - Hội thoại gõ "Where is the meeting room? My laptop cannot connect to the Wi-Fi." → "Phòng họp ở đâu? Máy tính
    xách tay không kết nối được với Wi-Fi." (MT 871 ms); thẻ thuật ngữ hiện 3 mục ở câu có "status page", "account
    status", "backup"; R10 hiện đúng với câu 500 ký tự (MT 10,8 s).
  - Bộ case rule v1 trên APK: 41/41 quyết định đúng chính sách. So với Student v1 trên cùng bộ case
    (`evidence/phase04/mt_rules_v1/tier3_apk_emulator.jsonl`): tốt hơn ở r05-khong ("none" → "No."), r06-mixed-ok
    ("production" không còn thành "framework"), r07-not-for-jargon (giữ thứ tự "API timeout 504"), r08-user-report
    ("Vocabulary" → "JavaScript"), r11-repeat, r11-repeat-vi ("carbon silicon" → "carbon dioxide"), r12-status-path
    ("504 bugs" → "504 errors") và r12-url (giữ địa chỉ web; v1 bị R12 chặn); kém hơn ở r12-code (mất `npm install` →
    R12 chặn) và r07-no-diacritics (chép nguyên câu); cả hai cùng sai r08-react ("phản ứng") và r08-sentence (v2:
    "staging" thành "upstage"), R08 báo ở cả hai. r02-500 và r09-ids chạm giới hạn (R10).
  - Tốc độ so với Student v1 trên bộ case đó (`evidence/phase04/mt_rules_v1_core9/speed_vs_v1.json`; hai lần chạy
    tier 3 mỗi bản, cùng emulator): 21 case dịch một đoạn, v2 145–671 ms (trung vị 299 và 315 ms), v1 92–866 ms
    (trung vị 359 ms, lần chạy `20261022T163440Z`) và 29–385 ms (trung vị 174 ms, `20261024T040046Z`). Trung vị tỉ lệ
    v2/v1 theo từng case: 0,92–0,97 so với lần chạy đầu của v1, 2,07–2,23 so với lần sau. Hai case chạm giới hạn:
    `r02-500` 10,0–10,4 s (v1: 3,2–5,7 s), `r09-ids` 15,5–18,7 s (v1: 0,8–2,4 s); v1 giải mã beam search và dừng sớm
    hơn, v2 greedy chạy tới cap R10. Emulator dao động mạnh giữa các lần chạy nên chỉ kết luận được: câu thường của
    bộ case từ ngang bằng đến chậm hơn khoảng 2 lần, 20 câu mẫu chậm hơn 1,8–2,8 lần; cần đo trên điện thoại thật.
- Chạy lại 2026-12-12 trên commit `d931af3` (cây làm việc sạch): test JVM 212, 0 lỗi, 7 bỏ qua (vẫn 7 test Marian); test tool
  Python 92, 1 bỏ qua; build lại hai APK release, `check_apk.py --record` → `APP_APK_CHECK=PASS`, ghi
  `evidence/builds/app-arm64-v8a-release_edf8e2d4137b.json` (521 021 025 byte) và `app-x86_64-release_72a009e54c12.json`
  (531 125 578 byte). Cài APK x86_64 đó lên một máy ảo mới (Android 17, 4 nhân, 4 GB RAM, chế độ máy bay):
  - Cài đặt ghi Git `d931af33de0d`; "Kiểm tra máy này" 2 luồng: 395 ms EN→VI, 384 ms VI→EN, golden 20/20 cả hai chiều,
    RAM 992 MB.
  - 13 câu thử (gồm các câu định dùng khi demo) ra đúng từng chữ như `t5_ref.py` trên PC; câu thứ 14
    (``Run `npm install` before starting the server``) bị R12 từ chối vì bản dịch mất `npm install`
    (`evidence/phase04/mt_core9_short_sentences/typed_in_app.json`). R03, R06, R08 hiện đúng.
  - 8 ảnh thử của DR-10: chữ đọc được như cũ, 8/8 ảnh vẽ được bản dịch (`evidence/phase04/ocr_overlay_v1_core9/`). Hai ảnh
    dịch sai: `vi_notice` ("chữ hoa" thành "flower") và `vi_dialog` (OCR đọc "kết nôi", ra "connect the console").

## 11. Nguồn

1. Core 9: `jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json`, `candidate/manifest.json`,
   `validation/report.json`, `test/report.json`; `docs/phase03/TIEP_NHAN_APP_PRODUCT.md`, `docs/trinh_bay/PHASE03.md`.
2. `evidence/phase04/mt_core9_variants/` (README, `summary.json`, `verify_fp32.json`, `sensitivity.json`,
   `bench_a4.json`, `bench_a0.json`, `ram.json`).
3. `evidence/phase04/mt_core9_short_sentences/` (README): câu ngắn và câu kiểu nói, 2026-12-12.
4. DR-07 §12–14, §16; ONNX Runtime 1.30 `matmul_nbits.cc`, `qnbitgemm_kernel_neon.cpp` (kernel 4-bit/8-bit trên ARM64).
5. VietAI/envit5-translation, revision `840bc88104d5a4277af740eaedb024df8c3093e7` (model card `license: openrail`).
