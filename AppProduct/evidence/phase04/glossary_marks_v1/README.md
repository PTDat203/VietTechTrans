# glossary_marks_v1: đánh dấu thuật ngữ IT trên bản dịch Validation (DR-12)

Sinh ngày 2026-12-20 (chạy lại cùng ngày sau khi thêm `NON_IT_SENSE`) bằng lệnh sau, chạy trong `AppProduct`:

```bat
..\.venv\Scripts\python.exe -I tools\mt\glossary_marks_stats.py
```

Công tắc gạch chân trong app được thử lại trên Validation: cùng bộ thuật ngữ, cùng matcher, cùng chính sách hiển thị.

- **Bản dịch:** `app_prediction` trong `evidence/phase04/mt_core9_q44_b16c`.
  - Đây là Student v2 `q44_b16c` chạy theo chính sách của app, cả hai chiều: 32 498 dòng.
  - Dữ liệu là Phase 03 Validation của Core chính: General Validation 997 câu và Selection Validation 15 252 câu mỗi chiều.
  - Không phải validation của Core 9: tập đó không có trong repo (DR-11 §10).
  - **Không có dữ liệu test.**
- **Văn bản được tra:** bản dịch hiển thị, tức là `collapse_repeats(app_prediction)` (R11). Mỗi dòng được tra riêng,
  bằng ngôn ngữ đích.
- **Matcher:** `core9.phase03.lookup` của Core.
  - Công cụ dùng một bộ tìm nhanh tương đương.
  - Bộ tìm này được so với hàm của Core trên 2 006 dòng: 2 000 dòng theo hạt giống cố định, cộng mọi dòng nhiều dòng hoặc
    bị R11 đổi. Kết quả: không lệch dòng nào.
  - Core chỉ được đọc, không ghi bytecode vào Core.
- **Bộ thuật ngữ:** `app/src/main/assets/mt/glossary.json` (Core 9 v50/r02, SHA-256 `5e08fe3f…f472`). Công cụ kiểm hash
  với manifest trước khi chạy.
- **Chính sách hiển thị:** `TermDisplay.doubtOf` ([TermMarks.kt](../../../app/src/main/kotlin/vn/viettechtrans/app/mt/glossary/TermMarks.kt)).
  Ba loại khớp chỉ được liệt kê (ở thẻ Dịch nhanh; Hội thoại không hiện), không gạch chân:
  - mục Core nêu là có thể không phù hợp (`CORE_CAVEAT`);
  - từ tiếng Anh mà bộ thuật ngữ giải nghĩa theo nghĩa giao thông (`NON_IT_SENSE`: platform, transfer; chủ dự án chốt
    ngày 2026-12-20);
  - mục tiếng Việt một từ viết thường (`SYLLABLE`, 11 mục, gồm cả email và micro).

## Tệp

| Tệp | Nội dung |
|---|---|
| `stats.json` | Số dòng có khớp và có gạch chân; lượt gạch chân; khớp không gạch chân theo lý do; mục gặp nhiều nhất. Chia theo chiều và tập; kèm SHA-256 đầu vào, kết quả so với matcher Core, cỡ từng tầng của mẫu review |
| `review_sample.tsv` | 100 dòng chọn với hạt giống cố định, phân tầng mỗi chiều: 30 dòng có gạch chân, 10 dòng chỉ có khớp không gạch chân, 10 dòng không khớp. Mỗi dòng ghi mọi khớp của matcher kèm vị trí và trạng thái (`marked` hay `listed:lý do`) |

## Kết quả

| | Bản dịch | Có khớp | Có gạch chân | Lượt gạch chân | Khớp không gạch chân (Core / nghĩa giao thông / từ viết thường) |
|---|---|---|---|---|---|
| EN→VI | 16 249 | 1 926 | 1 212 | 1 295 | 861 (275 / 0 / 586) |
| VI→EN | 16 249 | 1 704 | 1 563 | 1 720 | 160 (49 / 111 / 0) |
| Tổng | 32 498 | 3 630 | 2 775 | 3 015 | 1 021 (324 / 111 / 586) |

Lần chạy trước (chưa có `NON_IT_SENSE`) ra VI→EN 1 664 bản dịch có gạch chân và 1 831 lượt. Chỉ chiều VI→EN đổi vì
platform và transfer là mục tiếng Anh. Mẫu review chiều VI→EN được chọn lại theo các tầng mới.

R11 đổi 7 bản dịch. Chỉ 1 bản trong đó có khớp, và tập mục giống hệt khi tra trên B (output của model trước R11).

**Đọc số liệu:** đây là số lần app sẽ gạch chân, không phải độ chính xác.

- Đây là cận trên: công cụ không áp R03/R04 (app giữ nguyên chữ gõ, không gọi mô hình) và R12 (app từ chối bản dịch).
- Khớp chuỗi không chứng minh đúng nghĩa. Ví dụ: "platform" → "sân ga" từng được gạch chân 75 lần, "transfer" →
  "chuyển tuyến" 36 lần (nay chỉ được liệt kê); "image" → "image" (gói tệp chạy phần mềm) vẫn được gạch chân 203 lần.
- Precision và recall cần người review.

## Cách review `review_sample.tsv`

Với mỗi dòng, đọc `translation_shown` và cột `matches`. Cột này ghi mọi khớp của matcher: vị trí, chữ, bản dịch trong bộ
thuật ngữ, và trạng thái (`marked` hoặc `listed:lý do`). Sau đó điền:

- `span_ok`: số khớp đúng là thuật ngữ của bộ thuật ngữ tại vị trí đó (tìm đúng).
- `span_extra`: số khớp thừa: chữ đó không phải thuật ngữ ấy trong câu, ví dụ "mục" trong "thư mục". Ghi tên ở `note`.
- `missed`: thuật ngữ có trong bộ thuật ngữ, có mặt trong câu, nhưng matcher không tìm ra. Ghi chữ và vị trí ở `note`.
- `meaning_ok`: trong các khớp đúng, số khớp mà bản dịch và định nghĩa của mục hợp nghĩa câu. Đây là review nội dung mục,
  tách riêng theo Core.

Tính precision và recall của matcher từ `span_ok`, `span_extra`, `missed`, có trọng số theo cỡ tầng trong `stats.json`
(`review_sample.strata`). So `marked`/`listed` với `meaning_ok` để xem chính sách hiển thị bỏ đúng hay bỏ nhầm.

Tiêu chí lấy từ phase02 `GLOSSARY.md` của Core: "đếm tìm đúng/tìm thiếu/tìm thừa", và review chất lượng mục làm riêng.
Không gọi tỷ lệ này là độ chính xác dịch.
