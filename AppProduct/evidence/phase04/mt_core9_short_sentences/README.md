# Student v2 với câu ngắn và câu kiểu nói

Đo ngày 2026-12-12 trên PC bằng đúng mô hình trong APK (`app/src/main/assets/mt/model.onnx`, SHA-256 `24e95c3be436…`) và
đúng cách giải mã của app (`t5_ref.translate`, có giới hạn độ dài R10). Không dùng micro, không chạy trên điện thoại; mục 8
dùng giọng máy, mục 9 gõ trong app trên máy ảo. Mục đích: chọn câu để demo và liệt kê lỗi cho người làm Core.

Bộ nhận dạng tiếng Việt của app trả về chữ thường, không có dấu câu; app chỉ viết hoa chữ đầu. "Câu kiểu nói" dưới đây
là câu viết ở đúng dạng đó.

## Kết quả

1. **Câu mở đầu bằng "Xin chào" thường sai ở chiều Việt→Anh:** 12/14 câu thử chưa đúng (8 câu sai nghĩa, 4 câu gượng).
   Bản dịch hay bắt đầu bằng "Please", như thể "xin" là lời yêu cầu.

   | Câu tiếng Việt | Student v2 dịch |
   |---|---|
   | Xin chào | Please welcome. |
   | Xin chào bạn | Please greet me. |
   | Xin chào các bạn | Thank you. |
   | Xin chào mọi người | Please say hello to everyone. |
   | Xin chào các thầy cô | Please greet the teachers. |
   | Xin chào bạn khỏe không | Please say hello to me. |
   | Xin chào tôi là Đạt | Please say hello to me. |

   Hai câu đúng đều là câu gõ có dấu: "Xin chào!" → "Hello!", "Xin chào, bạn khỏe không?" → "Hello, how are you?".
   Câu thay thế dùng được khi nói: "Chào bạn bạn khỏe không" → "Hey, how are you?", "Chào mọi người" → "Hello everyone.".

2. **Một số câu hỏi ngắn kiểu nói bị dịch thành câu kể hoặc sai trật tự từ** vì thiếu dấu "?": "Bạn khỏe không" →
   "You are not sick?", "Dạo này bạn khỏe không" → "You are feeling well these days.", "Nhà vệ sinh ở đâu" → "The toilet
   is where?". Thêm "?" thì cả ba câu đều đúng.

3. **Lỗi có sẵn trong mô hình của Core, không phải do app nén.** 68 câu chạy thêm bằng graph fp32 (khớp mô hình Hugging
   Face của Core, `../mt_core9_variants/`): 62 câu ra giống hệt bản trong app. 16 câu chưa đúng trong số đó cũng chưa đúng
   ở fp32 (12 câu giống từng chữ, 4 câu sai kiểu khác).

4. **Mất dấu câu và chữ hoa làm bản dịch Việt→Anh kém đi khoảng 6–7 điểm chrF++.** 600 câu Phase 03 Validation (300 General,
   300 IT) dịch ở dạng viết và ở dạng kiểu nói:

   | Nhóm | Số câu | Dạng viết | Kiểu nói | Kiểu nói + dấu cuối câu | Tác dụng của dấu cuối (khoảng tin cậy 95 %) |
   |---|---|---|---|---|---|
   | General Validation | 300 | 54,94 | 49,07 | 48,82 | −0,25 [−0,78; 0,26] |
   | IT Validation | 300 | 61,61 | 54,22 | 53,91 | −0,31 [−1,19; 0,49] |
   | Câu hỏi, thêm "?" | 41 | 57,41 | 43,54 | 47,01 | **+3,47 [0,15; 7,53]** |
   | Câu kể, thêm "." | 559 | 57,32 | 51,25 | 50,81 | −0,44 [−0,89; 0,02] |
   | Câu kể tối đa 8 từ, thêm "." | 36 | 51,03 | 48,41 | 42,37 | **−6,04 [−11,32; −1,86]** |

5. **Không nên thêm dấu chấm cho mọi câu nói.** Dấu "?" giúp câu hỏi, dấu "." không giúp câu kể và làm câu ngắn kém đi.
   Nếu sau này muốn sửa ở app thì chỉ nên thử thêm "?" cho câu hỏi. Hiện chưa sửa gì: cách này đổi câu nguồn trước khi
   dịch, nhóm cần quyết định, và mới có 41 câu hỏi để đo. Cách gỡ tận gốc là Core thêm câu chào và câu không dấu câu
   vào dữ liệu huấn luyện.

6. Tên riêng viết thường bị dịch nghĩa: "Tên tôi là đạt" → "My name is reached."; gõ "Tôi tên là Đạt" thì đúng.

7. Chiều Anh→Việt: 46/48 câu đúng. Chưa đúng: "The application crashed." → "Ứng dụng bị rơi." và "The server is down."
   → "Máy chủ bị hỏng." (hiểu được, nhưng máy chủ ngừng chạy chứ chưa chắc hỏng).

8. **Nói tiếng Anh, thử bằng giọng máy: nghe đúng mọi từ ở 879/960 lượt (92 %), tỉ lệ lỗi từ (WER) 2,8–6,9 %.** 48 câu
   Anh→Việt được hai giọng có sẵn của Windows (David, Zira) đọc ở hai tốc độ, trộn năm mức tiếng nền, rồi qua bộ nhận dạng
   tiếng Anh của app (Moonshine tiny), bước dọn văn bản và Student v2. 33 lượt nữa chỉ lệch cách viết ("log into",
   "Good-bye", "Good-by", "to-day").

   | Tiếng nền (SNR) | Số lượt | Nghe đúng mọi từ | WER | Bản dịch giống hệt khi gõ câu | Câu nghe được kết thúc bằng dấu phẩy |
   |---|---|---|---|---|---|
   | Không có | 192 | 178 | 3,1 % | 154 | 33 |
   | 40 dB | 192 | 174 | 3,9 % | 145 | 36 |
   | 30 dB | 192 | 178 | 3,8 % | 163 | 12 |
   | 20 dB | 192 | 181 | 2,8 % | 177 | 1 |
   | 10 dB | 192 | 168 | 6,9 % | 165 | 1 |

   - Câu chỉ một từ dễ hỏng nhất: "Hi." đúng 12/20 lượt, "Goodbye." 13/20 (tính cả "Good-bye", "Good-by"); các lượt còn
     lại bị nghe sai hoặc lặp từ. "The application crashed." đúng 10/20 ("crushed", "crash"), "Is this app free?" 12/20.
   - Khi ít tiếng nền, bộ nhận dạng hay kết thúc câu kể bằng dấu phẩy, và Student v2 có thể dịch tiếp như câu còn dở:
     "I cannot connect to the network," → "Tôi không kết nối được mạng, nhưng tôi vẫn có thể kết nối mạng." (7/20 lượt),
     "Hi," → "Chào, tôi là người đầu tiên nhận được lời mời." (5/20). Phần lớn câu khác chỉ thừa dấu phẩy ở cuối bản dịch.
     Cùng câu đó có dấu chấm thì dịch đúng, nên app có thể đổi dấu phẩy cuối câu nói tiếng Anh thành dấu chấm; hiện chưa làm.
   - 21 câu đúng cả lời lẫn bản dịch ở 20/20 lượt, trong đó có "The server is not responding.", "Hello, how are you?",
     "Nice to meet you.", "Can you help me?", "See you tomorrow.".

9. **Gõ trong app trên máy ảo** (APK x86_64 build từ commit `d931af3`, 2026-12-12): 14 câu, 13 câu ra đúng từng chữ như
   `t5_ref.py` trên PC; câu có `npm install` bị R12 từ chối vì bản dịch mất `npm install`.

## Cách đo

- `sentences.jsonl`: 121 câu chọn tay (73 Việt→Anh, 48 Anh→Việt): câu chào, câu giao tiếp, câu IT thông dụng. Chiều
  Việt→Anh phần lớn viết kiểu nói. `verdict` là nhận xét của người đo khi đọc bản dịch: `ok` (đúng), `awkward` (hiểu được
  nhưng sai từ, sai thì hoặc sai trật tự), `wrong` (sai nghĩa). Việt→Anh: 49 / 11 / 13; Anh→Việt: 46 / 1 / 1. Bộ câu cố ý
  có nhiều câu chào nên tỉ lệ này **không phải** chất lượng chung của mô hình.
- `final_mark.json`, `validation_rows`: 600 câu Việt→Anh lấy cách đều trong Phase 03 Validation, 4–40 từ, kết thúc bằng
  `.`, `?` hoặc `!`, không có chữ số hay địa chỉ web; đã bỏ phần lớn câu có ký hiệu code (còn sót vài câu có `%s`, `~a`
  hoặc ký tự HTML như `&amp;`). Mỗi câu chuyển thành chữ thường, bỏ dấu câu, viết hoa chữ đầu, rồi dịch hai lần: để nguyên và thêm dấu cuối (`?` nếu câu gốc là câu hỏi, còn lại `.`). "Dạng viết" là bản dịch
  câu gốc đã có trong `../mt_core9_q44_b16c/`.
- `english_speech.json`: bộ nhận dạng chạy bằng ONNX Runtime trên PC với đúng file mô hình của app; vòng giải mã viết lại
  theo mã nguồn sherpa-onnx 1.13.8 (greedy, cùng giới hạn số token), **không phải** thư viện sherpa-onnx trong app. Thêm
  0,4 s trước và 0,2 s sau lời nói như app; tiếng nền là tiếng ồn hồng tạo bằng máy; bước dọn văn bản viết lại theo
  `SttPostProcessor`. WER tính sau khi bỏ hoa thường và dấu câu.
- Điểm chrF++ (sacrebleu, `word_order` 2) tính sau khi bỏ dấu cuối câu ở cả bản dịch và câu tham chiếu, để chỉ so nội
  dung. Khoảng tin cậy: bootstrap cặp 1 000 lần.

## Giới hạn

- Kiểu nói ở mục 1–6 là mô phỏng từ chữ, chưa có lỗi nghe nhầm của micro; kết quả thật khi nói có thể kém hơn.
- Mục 8 dùng giọng máy chuẩn Mỹ, không có micro thật và không có giọng người Việt nói tiếng Anh, nên không thay được phép đo
  trên giọng người. Tiếng Việt chưa thử được theo cách này vì máy không có giọng đọc tiếng Việt.
- Một người đọc và gắn nhãn, chưa có người thứ hai kiểm lại.
- Tập 41 câu hỏi nhỏ, cận dưới khoảng tin cậy chỉ 0,15, nên "?" có ích mới là dấu hiệu tốt, chưa phải kết luận chắc.

## File

| File | Nội dung |
|---|---|
| `sentences.jsonl` | 121 câu: `direction`, `source`, `app` (bản dịch của mô hình trong APK), `core_fp32` (bản dịch của graph fp32; `null` nếu chưa chạy), `verdict` |
| `final_mark.json` | Bảng ở mục 4 (`groups`, thêm nhóm câu kể 9–15 từ và trên 15 từ), 27 lượt thử trên 26 câu ngắn, có và không có dấu cuối (`short_sentences`; "Xin chào" thử cả "." và "!"), 600 câu Validation (`validation_rows`, `key` là khoá dòng trong `../mt_core9_q44_b16c/`) |
| `english_speech.json` | Mục 8: bảng tổng hợp (`table`) và 960 lượt (`rows[].runs`: giọng, tốc độ, SNR, câu nghe được, bản dịch, số lỗi từ) |
| `typed_in_app.json` | Mục 9: 14 câu gõ trong app, bản dịch và ghi chú app hiện (`app_translation` là `null` khi R12 từ chối) |

## Chạy lại một câu (từ `AppProduct/`, venv của repo)

```python
import sys; sys.path.insert(0, "tools/mt")
from pathlib import Path
import t5_ref as t
tok, model = t.load_tokenizer(), t.OnnxT5(Path("app/src/main/assets/mt/model.onnx"), 2)
print(t.translate(model, tok, "vi_to_en", "Xin chào", app_policy=True)["prediction"])
```
