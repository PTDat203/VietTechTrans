# DR-12 — Đánh dấu thuật ngữ IT trong bản dịch và chú thích khi chạm

**Trạng thái:** đã chốt · **Ngày:** 2026-12-20 ·
**Người viết:** Đạt (AppProduct) · **Liên quan:** DR-11 (Student v2, glossary Core 9 v50/r02),
[mt_package_v3.md §7](../contracts/mt_package_v3.md), [mt_app_rule_policy_v1.md](../contracts/mt_app_rule_policy_v1.md),
evidence `evidence/phase04/glossary_marks_v1/`

## 1. Bối cảnh & ràng buộc

Yêu cầu (2026-12-20): sau khi dịch xong, dùng glossary để bắt cụm/từ IT trong bản dịch, UI đánh dấu chúng, và người dùng
mở được bản dịch của thuật ngữ ngay trên UI dưới dạng chú thích.

Trước DR này app chỉ có thẻ "Thuật ngữ trong bản dịch" (tối đa 6 mục) ở màn Dịch nhanh. Hội thoại không có gì. Thiếu hoặc
hỏng bộ thuật ngữ thì thẻ không hiện mà không báo gì. Hồ sơ Core yêu cầu khác ở cả ba điểm.

Ràng buộc có nguồn:

- **Core, thiết kế glossary** (phase01 `GLOSSARY.md`, mục "Sử dụng trên câu đã dịch", bước 2–4, dòng 14–16): tìm term trong B theo ngôn ngữ của B. Lấy
  `translation`, `definition_en`, `definition_vi` của chính entry đó. Giao diện hiện thông tin khi người dùng *chọn hoặc rê
  chuột* vào thuật ngữ. Giữ nguyên B.
- **Core, bộ tìm và kiểm** (phase02 `GLOSSARY.md`, "Bộ tìm đơn giản", "Làm sao biết hệ thống đã dùng file"):
  - Kiểm schema, hash và version của gói trước khi tra.
  - Gói thiếu, hỏng hay sai hash thì *báo rõ tra cứu không khả dụng*, không trả danh sách rỗng như thể đã tra.
  - Giao diện gọi đây là *thông tin IT từ glossary*, không khẳng định đó là nghĩa duy nhất trong câu.
  - Có trace truy vấn: request → B → version/hash gói → khoá mục/vị trí → translation/definitions → thông tin hiển thị.
  - Bật/tắt tra cứu trên cùng một B thì chỉ annotation khác đi.
  - Đánh giá trên mẫu có người review (tìm đúng / thiếu / thừa).
  - Chọn cách khớp và cách hiển thị bằng validation, không dùng test.
- **Core, hợp đồng bàn giao** (`TIEP_NHAN_APP_PRODUCT.md` §5, §6):
  - Gọi matcher với B gốc, ngôn ngữ đầu ra và bundle đã khoá.
  - Offset là chỉ số code point trên B.
  - Không đưa glossary vào train, input dịch, constrained decoding hay reranking, không thay từ trong B.
  - Các mục có thể không phù hợp: tệp→attachment, resolution (nghĩa ảnh), bản ghi→recording, vé/ticket (nghĩa đi lại).
- **App:** chính sách rule v1 không bao giờ sửa bản dịch hay thuật ngữ. Chạy offline, không thêm thư viện, app nhẹ.
  Android là màn hình cảm ứng, không có rê chuột: "chọn" nghĩa là *chạm*.

## 2. Định nghĩa

- **B:** một output của model, đã bỏ tiền tố đầu ra `vi:`/`en:`.
- **Bản dịch hiển thị:** mỗi dòng của câu nguồn được dịch riêng. Dòng quá 500 id bị R09 tách thành nhiều đoạn, mỗi đoạn là
  một B. Mỗi B qua R11 (gộp lặp), các đoạn của một dòng nối bằng dấu cách, các dòng nối bằng `\n`.
- **Bundle glossary:** `assets/mt/glossary.json`, Core 9 v50/r02, 3 105 mục, `complete=false`. Mỗi mục gồm `language`,
  `term`, `translation`, `definition_en`, `definition_vi`, `groups`.
- **Khớp (match):** một đoạn `[start, end)` của bản dịch mà matcher của Core trả cho một mục cùng ngôn ngữ.
- **Đánh dấu (mark):** khớp được gạch chân trên nền nhạt trong bản dịch. Chạm vào thì mở chú thích.
- **Chú thích (note):** khung nổi cạnh thuật ngữ. Gồm thuật ngữ như viết trong bản dịch → `translation`, hai định nghĩa,
  dòng nguồn ("Thông tin IT từ bộ thuật ngữ Core 9 v50/r02 (bản tạm)…") và nút Đóng.
- **Khớp không đánh dấu (doubtful):** khớp vẫn nằm trong kết quả tra nhưng không gạch chân (§7.3). Ở Dịch nhanh, thẻ thuật
  ngữ liệt kê nó kèm lý do. Hội thoại không có thẻ nên không hiện.
- **Trace:** dòng log tag `VttGlossary`, một dòng cho mỗi lần tra và một dòng cho mỗi chú thích được mở, nối với nhau bằng
  mã request.

## 3. Quy trình hoạt động

```mermaid
flowchart TD
  subgraph IO["Dispatchers.IO, một lần mỗi tiến trình"]
    M["assets/mt/manifest.json<br/>khối glossary"] --> L["GlossaryLoader.loadFrom"]
    G["assets/mt/glossary.json"] --> L
    L -->|"SHA-256, version, revision,<br/>complete, entries khớp"| R["GlossaryStatus.Ready"]
    L -->|"thiếu / hỏng / sai hash / lệch manifest"| U["GlossaryStatus.Unavailable(lý do)"]
  end
  T["Dịch xong: bản dịch hiển thị<br/>(B sau R11)"] --> S["Glossary.marks: tách theo \\n,<br/>lookup từng dòng, ngôn ngữ đích"]
  R --> S
  S --> D["TermDisplay.doubtOf<br/>đánh dấu / không đánh dấu (lý do)"]
  D --> TX["TermMarkedText: gạch chân,<br/>LinkAnnotation.Clickable"]
  D --> C["TermsCard: mục đánh dấu +<br/>'Không gạch chân vì có thể không hợp ngữ cảnh'"]
  TX -->|"chạm"| N["Popup TermNote: chú thích"]
  U --> X["Dịch nhanh: 'Không tra được thuật ngữ IT: lý do.'<br/>Hội thoại: cùng câu ở đầu khung chat<br/>Cài đặt: trạng thái bộ thuật ngữ"]
  S -.-> TR["log VttGlossary: lookup …"]
  N -.-> TR2["log VttGlossary: shown …"]
```

Luồng chạy:

- **Nạp bộ thuật ngữ:** chạy trên `Dispatchers.IO`, đúng một lần (`AppContainer.glossaryStatus()`).
- **Tra:** chạy trên `Dispatchers.Default`.
  - Dịch nhanh: `TranslateViewModel.termsIn` sau mỗi kết quả.
  - Hội thoại: `ConversationViewModel.termNotes` tra mỗi tin dịch một lần, lưu cache theo lượt và nội dung.
- **Vẽ và mở chú thích:** chạy trên luồng UI.
- **Bản dịch không bị đổi:** sao chép, chia sẻ, đọc TTS và lịch sử vẫn dùng chuỗi gốc.

## 4. Ứng viên

| Ứng viên | Cách làm | Cần thêm | Offline, nhẹ | Theo hợp đồng Core |
|---|---|---|---|---|
| A. Tra từ điển trên bản dịch (matcher Core) | Khớp nguyên văn sau NFC/casefold, ranh giới cụm, cụm dài nhất trước | Không (đã có `Glossary.kt` = `lookup.py`, kiểm parity) | có | có (§5 TIEP_NHAN) |
| B. Mô hình nhận dạng thuật ngữ (NER) trên B | Model gán nhãn token | Model, dữ liệu gán nhãn, runtime | không (thêm model) | không (Core: không thêm phân nghĩa/ngữ cảnh phức tạp) |
| C. Chiếu thuật ngữ từ câu nguồn sang B (alignment) | Tìm term ở câu nguồn rồi gióng sang B qua attention/alignment | Graph xuất attention hoặc model gióng | không | không (tra trên B, không trên A) |
| D. Ép thuật ngữ khi giải mã / thay từ trong B | Constrained decoding, thay chuỗi | — | — | **cấm** (§5 TIEP_NHAN, rule policy v1) |
| E. Đánh dấu trên câu nguồn | Tra glossary trên câu người dùng nhập | Không | có | không phải hợp đồng (Core tra trên B); có thể bổ sung sau |

Cách hiển thị, xét riêng:

1. Chỉ có thẻ dưới bản dịch (trạng thái cũ).
2. Gạch chân trong bản dịch và mở chú thích khi chạm, giữ thẻ.
3. Chú thích khi nhấn giữ.

Phương án 3 đụng với thao tác chọn chữ để sao chép (`SelectionContainer`), nên không dùng.

## 5. Tiêu chí

1. Không sửa B, không tác động việc dịch (Core §5, rule policy v1).
2. Tra trên bản dịch theo ngôn ngữ đích, dùng đúng bundle đã khoá và đúng matcher của Core.
3. Hiện thông tin khi người dùng chọn thuật ngữ. Gọi đó là thông tin IT từ glossary.
4. Báo rõ khi tra cứu không khả dụng.
5. Có trace từ B tới thông tin hiển thị. Bật/tắt chỉ đổi annotation.
6. Có đủ các test Core liệt kê. Đánh giá trên validation, không dùng test.
7. Offline, không thêm thư viện, không làm chậm UI.
8. Không phá thao tác cũ: chọn chữ để sao chép ở Dịch nhanh, chạm bong bóng để mở toàn màn hình ở Hội thoại, TalkBack.

## 6. Ứng viên được chọn

A (matcher của Core, bản Kotlin `mt/glossary/Glossary.kt`) cùng cách hiển thị 2:

- gạch chân bằng `LinkAnnotation.Clickable` của Compose;
- chú thích bằng `Popup`;
- giữ thẻ thuật ngữ, có thêm danh sách khớp không đánh dấu;
- công tắc trong Cài đặt.

Chỉ dùng Compose UI (BOM 2026.09.00) đã có trong app, không thêm thư viện.

## 7. Lý do chọn & thiết kế tích hợp

A là ứng viên duy nhất vừa offline, vừa không thêm model, vừa đúng hợp đồng Core (tiêu chí 1, 2, 7). Cách hiển thị 2 đáp
ứng "hiện thông tin khi chọn" (tiêu chí 3) trên màn cảm ứng. Thẻ được giữ cho người dùng TalkBack và cho các khớp không
gạch chân.

### 7.1 Tra trên văn bản nào

App tra trên **bản dịch hiển thị**, từng dòng riêng. Như vậy vị trí gạch chân khớp đúng chữ người dùng thấy.

Có hai khác biệt so với "B gốc" của Core. Cả hai đều được ghi lại và đều hiếm:

- **R11** chỉ gộp vòng lặp giải mã (một cụm 1–3 từ lặp từ 4 lần).
  - Đo trên 32 498 bản dịch Validation của Student v2: R11 đổi 7 bản dịch.
  - Trong 7 bản đó chỉ 1 bản có khớp, và tập mục giống hệt khi tra trên B (§10).
  - Như vậy phép đo chủ yếu cho thấy R11 hiếm. Nó chưa kiểm được nhiều trường hợp có thuật ngữ nằm trong vòng lặp.
- **R09** chỉ tách khi một dòng quá 500 id. Ô nhập giới hạn 500 ký tự (R02) nên rất ít khi xảy ra.
  - Khi đó một dòng gồm nhiều B nối bằng dấu cách, và app vẫn tra cả dòng.
  - Một thuật ngữ có thể khớp vắt qua chỗ nối hai đoạn. Chưa đo tần suất: evidence Validation không đi qua R09.

Offset trong Kotlin là chỉ số UTF-16 trên bản dịch. `GlossaryParityTest` kiểm span, term và thứ tự trùng `lookup.py`
(code point) trên fixture của Core. Không có thuật ngữ nào khớp qua chỗ xuống dòng, vì mỗi dòng được tra riêng.

### 7.2 Đánh dấu và chú thích

`ui/common/TermMarkedText.kt`:

- **Gạch chân:** mỗi khớp được đánh dấu là một liên kết, gạch chân trên nền nhạt. Nền đậm hơn khi đang nhấn.
- **Chạm vào thuật ngữ:** mở `TermNote` trong `Popup`. Khung nằm dưới thuật ngữ, hoặc phía trên nếu thiếu chỗ, căn giữa và
  không tràn ra ngoài cửa sổ.
- **Không ảnh hưởng thao tác khác:** chạm vào thuật ngữ không kích hoạt thao tác chạm của bong bóng. Chạm chỗ khác vẫn mở
  toàn màn hình như cũ (`TermMarkedTextTest`).
- **Nội dung chú thích:**
  - thuật ngữ như viết trong bản dịch → `translation`;
  - `definition_vi`, rồi `definition_en`;
  - dòng nguồn: "Thông tin IT từ bộ thuật ngữ Core 9 v50/r02 (bản tạm), có thể không phải nghĩa duy nhất trong câu. Bản
    dịch không bị sửa.";
  - nút Đóng.
- **TalkBack:** chú thích có một câu đọc gộp (`glossary_item`).
- **Đóng chú thích:** khi bản dịch hoặc kết quả tra thay đổi. Link được dựng lại cùng lúc, nên sau một lần tra mới trên
  cùng bản dịch (bấm Dịch lại cùng câu) chạm vào thuật ngữ vẫn mở chú thích.

### 7.3 Chính sách hiển thị: khớp nào được gạch chân

Kết quả tra của Core không bị lọc hay sửa. `TermDisplay.doubtOf` (`mt/glossary/TermMarks.kt`) chỉ quyết định khớp nào được
gạch chân:

- **`CORE_CAVEAT`:** mục Core nêu là có thể không phù hợp (§6 TIEP_NHAN): (vi, tệp), (en, resolution), (vi, bản ghi),
  (vi, vé), (en, ticket). Gạch chân sẽ trông như app xác nhận nghĩa Core đã nói là đáng ngờ.
- **`NON_IT_SENSE`:** từ tiếng Anh hay gặp trong câu IT nhưng bộ thuật ngữ giải nghĩa theo nghĩa giao thông:
  - (en, platform) → "sân ga", định nghĩa "Khu vực hành khách lên tàu";
  - (en, transfer) → "chuyển tuyến", định nghĩa "Đổi sang một tuyến giao thông khác".

  Gạch chân thì chú thích sẽ gán nghĩa đó cho "the platform supports Android" hay "file transfer". Chủ dự án chốt hai mục
  này ngày 2026-12-20, sau khi đếm trên Validation (§9: đây là hai mục nghĩa đi lại được gạch chân nhiều nhất). Danh sách
  không có trong hồ sơ Core, là quyết định của app; các mục nghĩa đi lại khác vẫn được gạch chân. `GlossaryAssetTest` khoá
  hai mục, cả bản dịch lẫn định nghĩa: gói sau đổi sang nghĩa IT thì test hỏng và quy tắc phải xem lại.
- **`SYLLABLE`:** mục tiếng Việt chỉ gồm một từ viết thường (sau NFC). Quy tắc dựa trên chữ viết, không phân biệt âm tiết
  tiếng Việt với từ mượn.
  - Lý do: tiếng Việt viết mỗi âm tiết thành một từ, và matcher coi dấu cách là ranh giới. Nên "mục" khớp trong "thư mục",
    "lịch" khớp trong "du lịch", "mã" khớp trong "mã hoá".
  - Bundle v50/r02 có 13 mục tiếng Việt viết thường một từ. Bỏ tệp và vé (đã thuộc `CORE_CAVEAT`) còn 11 mục: dấu, email,
    ga, ghim, ghế, lịch, micro, mã, mục, phường, quận (`GlossaryAssetTest` khoá danh sách).
  - Cái giá: hai từ mượn email và micro không bị khớp nhầm kiểu âm tiết nhưng cũng không được gạch chân. Trên Validation
    có 34 khớp như vậy (28 email, 6 micro). Lý do hiện cho người dùng nói đúng quy tắc: "Không gạch chân từ đơn viết thường
    vì dễ khớp nhầm, như "mục" trong "thư mục"."
  - GPS, Wi-Fi, check-in không phải từ viết thường nên vẫn được gạch chân.

Ở Dịch nhanh, các khớp này hiện ở thẻ dưới tiêu đề "Không gạch chân vì có thể không hợp ngữ cảnh", mỗi mục kèm lý do. Hội
thoại không có thẻ, nên ở đó chúng không hiện.

Đây là chỗ lệch so với luồng của Core (phase01 `GLOSSARY.md`, "Sử dụng trên câu đã dịch", bước 3–4): mỗi cụm khớp được
chuẩn bị để đánh dấu/tra cứu, và giao diện hiện thông tin khi người dùng chọn thuật ngữ. Với khớp không gạch chân:

- Dịch nhanh chỉ liệt kê trong thẻ: thuật ngữ → `translation`, `definition_vi`, lý do. Không chạm được, không có
  `definition_en`.
- Hội thoại không hiện và không chọn được. Khớp chỉ còn trong trace.

Core chưa xác nhận chỗ lệch này (§9).

Các từ tiếng Anh nhiều nghĩa khác (image, case) vẫn được gạch chân: định nghĩa trong chú thích cho thấy nghĩa mà mục mang,
và dòng nguồn nói rõ có thể không phải nghĩa duy nhất. Những mục này, cùng platform và transfer, cần báo lại cho Core (chưa gửi; danh sách ở
`Documents/KiemTra_BanGiao_Core_va_App_2026-12-20.md`, tệp cục bộ không có trong git).

### 7.4 Không khả dụng

`mt/glossary/GlossaryStatus.kt`, `GlossaryLoader.loadFrom(manifest, read)` đọc tệp mà manifest ghi ở `glossary.file`.
Tên tệp phải nằm ngay trong thư mục gói, không có `/`, `\` hay `.` ở đầu. Sau đó kiểm theo thứ tự:

1. có gói dịch;
2. đọc được manifest;
3. manifest có khối `glossary`;
4. có tệp;
5. SHA-256 trùng manifest;
6. tệp đọc được;
7. `version`, `revision`, `complete`, `entries` trùng manifest.

Sai ở bước nào thì trả `Unavailable(lý do)`, lý do viết bằng tiếng Việt:

- Dịch nhanh hiện "Không tra được thuật ngữ IT: ‹lý do›." dưới bản dịch. Bản dịch vẫn hiện bình thường.
- Hội thoại hiện cùng câu đó ở đầu khung chat (`ConversationTermNotes.unavailable`). Bong bóng vẫn hiện bản dịch.
- Cài đặt hiện trạng thái của bộ thuật ngữ.
- Log ghi `Log.w(VttGlossary, "glossary unavailable: …")`.

Không có khớp nào thì không hiện gì. Theo Core, đây là kết quả bình thường.

### 7.5 Bật/tắt

Cài đặt có thẻ "Chú thích thuật ngữ IT" (`AppPrefs.termNotes`, mặc định bật):

- **Tắt:** cùng bản dịch đó, không gạch chân, không có thẻ thuật ngữ, không có dòng báo không khả dụng ở Dịch nhanh và Hội
  thoại. Cài đặt vẫn hiện trạng thái. Bản dịch, TTS và lịch sử không đổi.
- **Bật lại:** dùng ngay kết quả tra đã có. App vẫn tra khi tắt.
- **Trace khi tắt:** dòng `lookup` vẫn được ghi. Nhãn `marked`/`listed` là theo chính sách hiển thị, không theo công tắc.
  Khi tắt thì không mở được chú thích nào, nên không có dòng `shown`.

### 7.6 Trace

Tag `VttGlossary`, mức DEBUG. Bật bằng `adb shell setprop log.tag.VttGlossary DEBUG`. Có hai loại dòng:

```text
lookup request=dich#3 glossary=v50/r02 sha256=5e08fe3fefe6 lang=vi B="…" matches=[14-27 vi:"bộ định tuyến" -> "router" marked; 38-41 vi:"mục" -> "category" listed:SYLLABLE]
shown request=dich#3 glossary=v50/r02 sha256=5e08fe3fefe6 span=14-27 B[span]="bộ định tuyến" entry=vi:"bộ định tuyến" translation="router" definition_vi="…" definition_en="…"
```

Ý nghĩa các trường:

- `request`: `dich#N` là kết quả thứ N của màn Dịch nhanh, `turn#N` là lượt N của Hội thoại.
- `B`: bản dịch hiển thị (§7.1).
- Dòng `shown` lặp lại request và hash, rồi ghi mọi thứ chú thích hiện.

Hai dòng cho chuỗi Core yêu cầu: request → B → version/hash gói → khoá mục/vị trí → translation/definitions → thông tin được
mở.

Đã kiểm và chưa kiểm:

- Định dạng được khoá bằng `TermMarksTest`, trên glossary tự dựng.
- `GlossaryAssetTest` kiểm gói thật trong APK được nạp (Ready, đúng hash).
- Trace runtime (2026-12-28, `evidence/phase04/glossary_runtime_v1/`): APK release trên emulator, hai lần tra `dich#1`,
  `dich#2` và hai chú thích đã mở, đủ chuỗi Core yêu cầu (phase02 `GLOSSARY.md` dòng 72). Chưa có trace từ Hội thoại hay
  điện thoại thật.

### 7.7 Hội thoại

- **Chỉ tra bản dịch của model:** tin trạng thái OK và NOT_PLAYED. Không tra tin đang dịch, tin lỗi, tin giữ nguyên chữ
  hay thuật ngữ ngữ cảnh.
- **Ngôn ngữ tra:** ngôn ngữ của người nghe.
- **Cache:** kết quả lưu theo lượt, kèm chính bản dịch đã tra. Một tin chỉ được tra lại khi nội dung đổi (`termMarksOf`).
- **Không dùng mark của bản dịch khác:** `notesFor` chỉ trả mark khi bản dịch của bong bóng trùng bản đã tra. Ví dụ: lượt
  vừa dịch lại, hay hội thoại mở lại dùng lại số lượt. Trong lúc chờ tra lại, bong bóng không có gạch chân
  (`ConversationTermMarksTest`).

### 7.8 File

| File | Vai trò |
|---|---|
| `mt/glossary/GlossaryStatus.kt` | `GlossaryStatus` (Ready/Unavailable), `GlossaryLoader` |
| `mt/glossary/TermMarks.kt` | `Doubt`, `TermMark`, `TermDisplay`, `Glossary.marks`, `Glossary.termsFound(marks)`, `GlossaryTrace` |
| `mt/glossary/Glossary.kt` | `TermsFound.doubtful`, `DoubtfulTerm`, `termsOf` |
| `ui/common/TermMarkedText.kt` | bản dịch có gạch chân, `Popup` chú thích, `TermNote` |
| `ui/translate/TranslateViewModel.kt`, `TranslateScreen.kt`, `TermsCard.kt` | Dịch nhanh: `TermView`, gạch chân, thẻ, báo không khả dụng |
| `ui/conversation/ConversationViewModel.kt`, `ChatLayout.kt`, `ConversationParts.kt`, `ConversationScreen.kt` | Hội thoại: `ConversationTermNotes`, gạch chân trong bong bóng |
| `ui/settings/SettingsScreen.kt`, `AppPrefs.kt`, `AppContainer.kt` | công tắc, trạng thái, nạp một lần |
| `tools/mt/glossary_marks_stats.py` | đo trên Validation, mẫu review |

### 7.9 Đối chiếu tiêu chí Phase 4 của Core

| Tiêu chí Core (phase02 `GLOSSARY.md`) | Cách app đáp ứng | Kiểm bằng |
|---|---|---|
| Kiểm schema/hash/version trước khi tra | `GlossaryLoader`: SHA-256 + version/revision/complete/entries theo manifest; `Glossary.parse` kiểm schema/kind | `GlossaryLoaderTest`, `GlossaryAssetTest` |
| Gói lỗi → báo tra cứu không khả dụng | `Unavailable(lý do)` hiện ở Dịch nhanh, Hội thoại và Cài đặt | Logic: `GlossaryLoaderTest`. Phần hiện trên màn hình chưa có test riêng |
| B tiếng Việt / tiếng Anh, cụm nhiều từ, Unicode/hoa-thường/khoảng trắng, C++/C#, chồng nhau, không khớp | Kotlin = `lookup.py`, kiểm parity với output của Core | `GlossaryParityTest`, `GlossaryUnicodeTest`, `GlossaryTest`, `TermMarksTest` |
| Output giữ nguyên B | Chỉ thêm annotation khi vẽ, chuỗi không đổi | `TermMarkedTextTest` (văn bản hiện nguyên vẹn) |
| Hiện đúng entry | Chú thích lấy `TermMark.entry` của chính khớp | `TermMarkedTextTest`, `TermsCardTest` |
| Hiện khi chọn/rê chuột | Chạm vào chữ gạch chân; chỉ với khớp được gạch chân (§7.3: khớp không gạch chân chỉ liệt kê ở thẻ Dịch nhanh, Hội thoại không hiện) | `TermMarkedTextTest` |
| Gọi là thông tin IT từ glossary, không phải nghĩa duy nhất | Dòng nguồn trong chú thích, ghi chú trong thẻ | `TermMarkedTextTest` |
| Đổi package fixture → đổi kết quả tra, giữ B | Bộ thuật ngữ là tham số của `marks` | `TermMarksTest.anotherPackageChangesTheMarksNotTheTranslation` |
| Trace request → … → hiển thị | Log `VttGlossary` `lookup` + `shown`, cùng mã request | `TermMarksTest` (định dạng); trace runtime trên emulator ở `evidence/phase04/glossary_runtime_v1/` (chỉ Dịch nhanh) |
| Bật/tắt chỉ đổi annotation | Công tắc Cài đặt; tắt thì mất gạch chân, thẻ và dòng báo, bản dịch giữ nguyên | `TermMarkedTextTest` (không có glossary → chữ thường, chạm vẫn tới bong bóng). Phần nối công tắc vào hai màn chưa có test riêng |
| Đánh giá tìm đúng/thiếu/thừa trên mẫu người review, dùng validation | `review_sample.tsv`: 100 dòng Validation phân tầng, cột riêng cho khớp đúng/thừa/thiếu và cho nghĩa hợp câu; **chưa có người review** | `evidence/phase04/glossary_marks_v1/` |

## 8. Ưu điểm

- **Đúng hợp đồng Core:** không sửa bản dịch, không đụng model hay gói dịch. Gói glossary mới chỉ cần thay tệp và
  manifest.
- **Thấy được ngay:**
  - thuật ngữ được gạch chân ngay trong câu;
  - một lần chạm là thấy bản dịch và định nghĩa;
  - có ở cả Dịch nhanh lẫn Hội thoại.
- **Không còn im lặng khi lỗi:** Dịch nhanh, Hội thoại và Cài đặt đều báo khi bộ thuật ngữ không dùng được, nếu công tắc
  đang bật.
- **Nhẹ:** không thêm thư viện hay model. Nạp một lần, tra ngoài luồng UI.

## 9. Nhược điểm & rủi ro

- **Khớp chuỗi không phải khớp nghĩa:**
  - Trước khi thêm `NON_IT_SENSE`, trên Validation (§10) en "platform" → "sân ga" được gạch chân 75 lần và en "transfer"
    → "chuyển tuyến" 36 lần. Hai mục cùng loại với vé/ticket mà Core đã nêu (định nghĩa đi lại) nhưng không có trong danh
    sách của Core. Chủ dự án xác nhận ngày 2026-12-20, nên giờ chúng chỉ được liệt kê, không gạch chân (§7.3).
  - Từ nhiều nghĩa khác vẫn được gạch chân: en "image" → "image" ("Gói tệp dùng để chạy phần mềm") 203 lần, en "case" →
    "hồ sơ" 57 lần.
  - Bundle có cả một mảng đi lại (khoảng 200 mục có định nghĩa về tàu, xe buýt, ga, vé, đặt phòng). Ngoài platform và
    transfer, không mục nào lọt vào 25 mục được gạch chân nhiều nhất. Một số mục ngắn có thể gặp trong câu IT nhưng chưa
    thêm: en station → "ga", en ramp → "dốc", en pickup time → "giờ đón", en validator → "máy xác thực", en fare card →
    "thẻ vé". Thêm mục nào cần chủ dự án hoặc người review xác nhận.
  - Cách giảm: dòng nguồn trong chú thích; báo các mục này cho Core.
  - Cách phát hiện: cột `meaning_ok` trong mẫu review.
- **Ranh giới âm tiết tiếng Việt:**
  - Chính sách `SYLLABLE` chỉ bỏ gạch chân với mục một từ viết thường. Nó bỏ luôn hai từ mượn email và micro (§7.3).
  - Mục nhiều âm tiết vẫn có thể khớp bên trong một từ ghép dài hơn.
  - Cách phát hiện: cột `span_extra`, trace.
- **Nhãn "bản tạm" dựa vào `complete`:**
  - Theo Core, `complete` chỉ cho biết đã nhập hết batch, không cho biết nghĩa đã được duyệt.
  - Gói v50/r02 có `complete=false` nên nhãn đúng. Nhưng một gói sau này có `complete=true` mà nghĩa chưa duyệt sẽ mất chữ
    "(bản tạm)".
  - Cách giảm: khi Core thêm trường duyệt nghĩa vào bundle hoặc manifest thì gắn nhãn theo trường đó. Dòng nguồn trong chú
    thích vẫn luôn ghi "có thể không phải nghĩa duy nhất trong câu".
- **Độ phủ thấp:**
  - Bundle tạm (`complete=false`), một nhóm `it_communication`, chưa duyệt hết nghĩa.
  - Nhiều thuật ngữ IT không có trong gói, nên không được gạch chân.
  - Cách phát hiện: cột `missed`.
- **Tra trên bản dịch:**
  - Model dịch sai thuật ngữ thì không có gì để gạch chân.
  - Model dùng đúng chữ của một mục nhưng với nghĩa khác thì vẫn bị gạch chân.
  - Ngoài phạm vi: Core cấm dùng glossary để sửa B.
- **Lệch nhẹ so với "B gốc"** (§7.1):
  - R11: trên Validation có 7 bản dịch bị R11 đổi, chỉ 1 bản có khớp, và tập mục không đổi.
  - R09: một dòng có thể gồm nhiều B. Chưa đo.
- **Chưa có precision/recall:** cần người review điền `review_sample.tsv`. Không gọi tỷ lệ tìm được là độ chính xác dịch.
- **Khớp không gạch chân không chọn được** (§7.3):
  - Ở Dịch nhanh chúng chỉ nằm trong thẻ, ở Hội thoại thì không hiện. Đây là chỗ lệch so với bước 3–4 của Core.
  - Cách giảm: thẻ Dịch nhanh ghi lý do; trace vẫn ghi mọi khớp (`listed:…`).
  - Cần Core xác nhận, hoặc thêm cách xem các khớp này trong Hội thoại.
- **Khung nổi trên màn nhỏ:**
  - Khung rộng tối đa 340 dp và được giữ trong cửa sổ.
  - Khung tự đặt lên trên khi phía dưới thiếu chỗ.
  - Chưa thử trên máy thật.

## 10. Kiểm chứng

- **Test JVM** (`gradlew.bat :app:testDebugUnitTest`, 2026-12-20, chạy lại cả bộ sau hai lần kiểm tra mâu thuẫn và sau khi thêm `NON_IT_SENSE`): 233 test, 0 lỗi, 7 bỏ qua (trước DR này: 212). Thêm
  21 test:
  - `TermMarksTest` (7, gồm đổi package fixture);
  - `GlossaryLoaderTest` (3, gồm đọc đúng tệp manifest ghi);
  - `ConversationTermMarksTest` (4, gồm không dùng mark của bản dịch khác);
  - `TermMarkedTextTest` (5; Robolectric, đồ hoạ native để chữ được đo thật và cú chạm rơi đúng ký tự; gồm chạm thuật ngữ
    trong `SelectionContainer` như ở Dịch nhanh, bản dịch mới hay lần tra mới đóng chú thích đang mở, chạm lại sau lần
    tra mới trên cùng bản dịch vẫn mở chú thích);
  - `TermsCardTest` (+1);
  - `GlossaryAssetTest` (+1: gói trong APK khớp manifest, đủ các mục Core nêu, platform và transfer còn đúng nghĩa giao
    thông, đúng 11 mục tiếng Việt một từ viết thường).

  Các test glossary sẵn có vẫn qua: `GlossaryParityTest` (3, trùng `lookup.py`), `GlossaryUnicodeTest` (5),
  `GlossaryTest` (12).
- **Evidence** `evidence/phase04/glossary_marks_v1/`, sinh bằng `tools/mt/glossary_marks_stats.py`.
  - Dữ liệu là bản dịch app Student v2 trên Phase 03 Validation của Core chính: General Validation 997 câu và Selection
    Validation 15 252 câu, cả hai chiều. Đây là cùng tập với `mt_core9_q44_b16c`.
  - Không phải validation của Core 9: tập đó không có trong repo (DR-11 §10). Không dùng test.
  - Số liệu là cận trên của số lần app gạch chân: công cụ không áp R03/R04 (giữ nguyên chữ gõ) và R12 (từ chối bản dịch)
    của app.

  | | Bản dịch | Có khớp | Có gạch chân | Lượt gạch chân | Khớp không gạch chân (Core / nghĩa giao thông / âm tiết) |
  |---|---|---|---|---|---|
  | EN→VI | 16 249 | 1 926 | 1 212 | 1 295 | 861 (275 / 0 / 586) |
  | VI→EN | 16 249 | 1 704 | 1 563 | 1 720 | 160 (49 / 111 / 0) |
  | Tổng | 32 498 | 3 630 (11,2 %) | 2 775 (8,5 %) | 3 015 | 1 021 (324 / 111 / 586) |

  - Khớp không gạch chân nhiều nhất: tệp→attachment 223, mục→category 181, mã→locker code 149, lịch→calendar 121,
    platform→sân ga 75, dấu→diacritic 71, transfer→chuyển tuyến 36.
  - So với trước khi thêm `NON_IT_SENSE`: chỉ chiều VI→EN đổi (hai mục là tiếng Anh). Gạch chân bớt 111 lượt (1 831 →
    1 720), bản dịch có gạch chân bớt 101 (1 664 → 1 563).
  - Bộ tìm nhanh của công cụ được so với `lookup.py` của Core trên 2 006 dòng: không lệch dòng nào.
  - Precision/recall chưa đo. `review_sample.tsv` có 100 dòng, hạt giống cố định, phân tầng mỗi chiều:
    - 30 dòng có gạch chân;
    - 10 dòng chỉ có khớp không gạch chân;
    - 10 dòng không khớp.

    Mỗi dòng ghi mọi khớp của matcher kèm vị trí. Người review điền:
    - `span_ok`, `span_extra`, `missed`: matcher tìm đúng, thừa, thiếu;
    - `meaning_ok`: nghĩa của mục hợp câu. Cột này tách riêng vì Core tách review nghĩa của mục ra khỏi việc tìm.

    Cỡ mỗi tầng trong toàn bộ dữ liệu ghi ở `stats.json` để tính có trọng số.
- **APK:** build release 2026-12-20 (arm64-v8a 521 061 621 B, x86_64 531 166 174 B) có tính năng này; `check_apk.py`
  PASS cả hai.
- **Emulator** (2026-12-28, `evidence/phase04/glossary_runtime_v1/`): APK x86_64 trên AVD thử, Git `53fca2fc4c84`
  (code trùng commit `110298b`). Dịch nhanh: gạch chân "bộ định tuyến", chú thích mở và đóng, dịch lại cùng câu vẫn mở
  được chú thích; "platform" chỉ liệt kê với lý do `NON_IT_SENSE`; ảnh `en_dialog.png` gạch chân "kết nối mạng" ở dòng
  hai. Trace `VttGlossary` của hai lần tra.
- **Chưa thử:** Hội thoại trên emulator, tắt công tắc, bộ thuật ngữ hỏng trên máy; điện thoại thật.

## 11. Nguồn

1. Core, `local_experiments/9th core/docs/phase01/current/GLOSSARY.md`: mục "Sử dụng trên câu đã dịch", bước 2–4 (dòng
   14–16).
2. Core, `local_experiments/9th core/docs/phase02/current/GLOSSARY.md`: "Bộ tìm đơn giản cho phase 3", "Làm sao biết hệ
   thống đã dùng file", bảng phase (dòng 4).
3. Core, `local_experiments/9th core/docs/phase03/TIEP_NHAN_APP_PRODUCT.md` §5, §6.
4. Core, `local_experiments/9th core/src/core9/phase03/lookup.py`.
5. [mt_package_v3.md §7](../contracts/mt_package_v3.md), [mt_app_rule_policy_v1.md](../contracts/mt_app_rule_policy_v1.md),
   [DR-11](DR-11_student_v2_core9.md).
6. Compose UI 1.12 (BOM 2026.09.00): `LinkAnnotation.Clickable`, `TextLinkStyles`, `Popup`, `PopupPositionProvider`.
