# Thông số máy tối thiểu cho VietTechTrans

Bảng dùng cho báo cáo đồ án. App chạy toàn bộ trên điện thoại (không có quyền Internet), nên cấu hình
máy quyết định app có chạy được và nhanh hay chậm. Số đo ghi nguồn; số đo trên điện thoại thật lấy từ
**Cài đặt → Kiểm tra máy này** (mục 4).

## 1. Bảng thông số

| Hạng mục | Tối thiểu | Khuyến nghị | Căn cứ |
|---|---|---|---|
| Hệ điều hành | Android 8.0 (API 26) | Android 10 trở lên | `minSdk = 26` trong `app/build.gradle.kts` |
| Kiến trúc CPU | ARM 64-bit (arm64-v8a) | ARMv8.2 trở lên (có lệnh dotprod: Cortex-A55/A75 trở lên) | APK chỉ có thư viện arm64-v8a (máy thật) và x86_64 (máy ảo); không hỗ trợ máy 32-bit. Không có dotprod (Cortex-A53/A73) vẫn chạy được vì mô hình dịch chỉ dùng kernel 4-bit, nhưng chậm hơn (ước lượng ở mục 3) |
| Số nhân CPU | 4 nhân | 8 nhân (có nhân hiệu năng cao) | Mô hình dịch 2 luồng, nhận dạng 2 luồng, giọng đọc 2–4 luồng (bằng nửa số nhân) |
| RAM | 3 GB | 4 GB trở lên | App dùng khoảng 885 MB (PSS) khi nạp đủ mô hình ở màn Hội thoại, 996 MB trong kết quả Kiểm tra máy này (Student v2, đo trên máy ảo ngày 2026-12-11, mục 3; Student v1: 797 MB); Android và các app khác cần phần còn lại. Ngưỡng giữ nguyên khi đổi sang Student v2 (DR-11) |
| Bộ nhớ trống khi cài | Khoảng 1,1 GB | — | Cài từ file APK cần chỗ cho cả file APK arm64 (khoảng 521 MB từ 2026-12-11 với Student v2, trước đó 309 MB; thành phần ở bảng mục 2) lẫn bản cài. Sau khi cài, app chiếm khoảng dung lượng APK + mã biên dịch, dữ liệu espeak, lịch sử; mô hình dịch được đọc thẳng từ APK nên không có bản chép thứ hai (DR-11); file APK xoá được |
| Bộ nhớ trống khi dùng | 500 MB | — | Dưới mức này "Kiểm tra máy này" kết luận "Bộ nhớ trong còn ít" (`MIN_FREE_BYTES` trong `DeviceCheck.kt`). Đủ cho lịch sử và cho bản chép dự phòng 360 MB của mô hình dịch (chỉ khi máy không đọc thẳng được mô hình từ APK, DR-11). Cài bản cập nhật bằng APK mới cần chỗ như khi cài (khoảng 1,1 GB) |
| Bộ nhớ cho lịch sử | Không đáng kể | — | Chỉ lưu chữ, khoảng 1 KB mỗi câu; tối đa 500 câu mỗi cuộc trò chuyện (khoảng 0,5 MB) |
| Micro | Có | Micro thường của điện thoại | Ghi 16 kHz, 1 kênh |
| Loa hoặc tai nghe | Có | — | Đọc bản dịch |
| Màn hình | Rộng từ 360 dp (khoảng 5 inch) | Từ 6 inch | Giao diện kiểm tra ở 360 dp và màn rộng |
| Mạng | Không cần | — | Manifest xoá quyền INTERNET; kiểm bằng `aapt2 dump permissions` |
| Quyền | Micro | — | Xin khi bấm nút nói lần đầu; từ chối thì vẫn gõ chữ được |

Dưới 3 GB RAM: app vẫn cài được nhưng hệ thống có thể đóng app ở màn Hội thoại (nạp mô hình của cả hai chiều).
Khi đó dùng màn **Dịch nhanh** (chỉ nạp 3 mô hình của một chiều) và đóng các app khác.

## 2. Thành phần chiếm dung lượng và RAM

| Thành phần | Dung lượng trong APK | Ghi chú |
|---|---|---|
| Mô hình dịch hai chiều (Student v2 = Core 9th A10/10, T5; `q44_b16c`: lớp Linear và lớp đầu ra 4+4 bit) | 360,0 MB | Từ 2026-12-11 (DR-11), thay 2 mô hình MarianMT 82,5 MB của Student v1. Một mô hình cho cả Anh→Việt và Việt→Anh; lưu không nén trong APK và ánh xạ thẳng từ APK, không chép ra bộ nhớ trong (các mô hình khác vẫn nén). Chỉ dùng kernel 4-bit nên chạy được trên chip không có dotprod. Cùng gói MT v3 (362,4 MB): tokenizer, câu mẫu, `glossary.json` (thuật ngữ Core 9 v50/r02, 3 105 mục, chỉ để hiển thị) |
| Nhận dạng tiếng Việt (Zipformer 30M int8) | 26 MB | File gốc 34 MB |
| Nhận dạng tiếng Anh (Moonshine tiny) | 29 MB | File gốc 44 MB |
| Giọng đọc tiếng Việt (Piper, trọng số int8) | 16 MB | File gốc 18 MB. Từ 2026-10-07 chỉ nén trọng số, nhanh hơn bản int8 cũ (DR-04) |
| Giọng đọc tiếng Anh (Piper, trọng số int8) | 16 MB | File gốc 19 MB |
| ONNX Runtime + sherpa-onnx (thư viện native arm64) | khoảng 57 MB | ONNX Runtime 33 MB, sherpa-onnx 24 MB |
| Đọc chữ trong ảnh (ML Kit Text Recognition, thư viện native arm64 + mô hình Latin) | 12,3 MB | Thư viện 11,1 MB, mô hình 1,5 MB (1,3 MB khi nén); chỉ nạp khi đọc ảnh và giải phóng ngay sau đó (DR-10) |
| Phát hiện giọng nói, font, giao diện | vài MB | |

Mô hình được nạp theo màn: Hội thoại nạp 2 nhận dạng, 2 giọng đọc và mô hình dịch (một mô hình cho
cả hai chiều); Dịch nhanh nạp 3.
Khi app vào nền hoặc máy báo thiếu RAM, app giải phóng toàn bộ mô hình.

## 3. Số đo hiện có

Đợt đo 2026-10-07, khi app còn dịch bằng Student v1 (MarianMT, 2 mô hình; DR-07). Các dòng nạp MT, dịch và RAM
là của Student v1, giữ để so sánh với đợt 2026-12-11 bên dưới.

Đo bằng **Cài đặt → Kiểm tra máy này** trên bản release (APK x86_64), chế độ máy bay,
ngày 2026-10-07. Môi trường: máy ảo Pixel_10a, Android 17 (API 37), x86_64, 4 nhân,
RAM 4,1 GB, chạy trên laptop i5-12500H.

| Đo | Kết quả |
|---|---|
| Nạp mô hình | STT_VI 1,2 s · STT_EN 0,5 s · TTS_VI 1,3 s · TTS_EN 1,6 s · MT Anh→Việt 0,6 s · MT Việt→Anh 0,6 s |
| Dịch Anh→Việt (20 câu mẫu, 2 luồng) | Trung bình 157 ms, chậm nhất 243 ms, 10,5 ms/bước; giống bản mẫu PC 20/20 |
| Dịch Việt→Anh (20 câu mẫu, 2 luồng) | Trung bình 215 ms, chậm nhất 339 ms, 16,7 ms/bước; giống bản mẫu PC 20/20 |
| Đọc tiếng Việt | 194–238 ms cho 2,0 s âm thanh (RTF 0,10–0,12); bản int8 cũ: RTF 0,20 |
| Đọc tiếng Anh | 177–193 ms cho 2,5–2,8 s âm thanh (RTF 0,06–0,08); bản int8 cũ: RTF 0,22 |
| Nhận dạng (đọc → nghe lại) | VI 50 ms (RTF 0,02), EN 62 ms (RTF 0,02); nhận đúng cả hai câu |
| RAM app khi đủ 6 mô hình | 797 MB (PSS) với dịch 4-bit + đầu ra 4+4 bit; dịch 4-bit thường 666 MB; 8-bit 657–722 MB |
| Mở app (`am start -W`, khởi động lạnh) | 0,6–2,1 s |
| Kết luận của app | ĐẠT cấu hình khuyến nghị (từ 4 GB RAM) |
| Đọc chữ trong ảnh (2026-11-26, 8 ảnh thử, `evidence/phase04/ocr_mlkit_v1`) | 0,7–0,9 s ảnh chụp màn hình, 1,5–2,1 s ảnh chụp kiểu điện thoại; CER tiếng Việt 0,7 %, tiếng Anh 0 % |

Đợt đo 2026-12-11 với Student v2 (mô hình dịch hiện tại, DR-11): cùng máy ảo, bản release APK x86_64, chế độ máy
bay; đo bằng **Cài đặt → Kiểm tra máy này** và dùng thử app.

| Đo | Kết quả |
|---|---|
| Nạp mô hình | STT_VI 1,6 s · STT_EN 0,8 s · TTS_VI 0,9 s · TTS_EN 1,3 s · MT (chung 2 chiều) 2,9 s |
| Dịch Anh→Việt (20 câu mẫu, 2 luồng) | Trung bình 445 ms, chậm nhất 563 ms, 25,1 ms/bước; giống bản mẫu PC 20/20 |
| Dịch Việt→Anh (20 câu mẫu, 2 luồng) | Trung bình 505 ms, chậm nhất 891 ms, 29,8 ms/bước; giống bản mẫu PC 20/20 |
| Cùng 20 câu mẫu, 4 luồng | Anh→Việt trung bình 579 ms, chậm nhất 873 ms, 33,4 ms/bước; Việt→Anh trung bình 499 ms, chậm nhất 825 ms, 30,3 ms/bước. Không nhanh hơn nên app giữ 2 luồng |
| So với Student v1 trên 20 câu mẫu, 2 luồng (đợt 2026-10-07) | Chậm hơn 2,8 lần ở Anh→Việt (445 so với 157 ms) và 2,3 lần ở Việt→Anh (505 so với 215 ms) |
| Câu thường (bộ case rule v1 trên APK, 21 case, trừ 2 câu 500 ký tự) | 145–671 ms, trung vị khoảng 300 ms (hai lần chạy). Student v1 trên cùng máy ảo: 92–866 ms và 29–385 ms ở hai lần chạy; tính theo từng case, Student v2 từ ngang bằng đến chậm hơn khoảng 2 lần |
| Câu 500 ký tự (2 câu trong bộ case) | Chạm giới hạn độ dài R10: 10,0–10,4 s và 15,5–18,7 s (Student v1: 3,2–5,7 s và 0,8–2,4 s); sau 10 s app hiện "Mô hình dịch chưa phản hồi…" |
| Đọc → nghe lại | Đọc tiếng Việt RTF 0,16, tiếng Anh RTF 0,08; nhận dạng đúng cả hai câu |
| RAM app | 885 MB (PSS, native heap 812 MB) ở màn Hội thoại khi đủ mô hình; 996 MB ở cuối bài Kiểm tra máy này (đo sau khi đã dịch 80 câu và đọc → nghe lại; phiên dịch 4 luồng đã đóng trước đó); Student v1: 797 MB |
| Mở app (khởi động lạnh) | 1,5 s |
| Kết luận của app | ĐẠT cấu hình khuyến nghị (từ 4 GB RAM) |

Đo lại ngày 2026-12-12 bằng **Kiểm tra máy này** trên APK x86_64 build từ commit `d931af3`
(`evidence/builds/app-x86_64-release_72a009e54c12.json`), chế độ máy bay, trên một máy ảo mới cùng cấu hình (Android 17,
x86_64, 4 nhân, RAM 4,1 GB): 2 luồng Anh→Việt trung bình 395 ms (chậm nhất 550, 21,9 ms/bước), Việt→Anh 384 ms
(chậm nhất 511, 22,3 ms/bước); 4 luồng 441 ms và 434 ms; cả bốn lượt giống bản mẫu PC 20/20; nạp STT_VI 1,6 s, STT_EN
0,6 s, TTS_VI 0,7 s, TTS_EN 1,1 s, MT 1,7 s; RAM app 992 MB; đọc → nghe lại đúng cả hai câu (tiếng Việt và tiếng Anh: RTF
đọc 0,11 và 0,07, RTF nhận dạng 0,02 và 0,02); cùng kết luận. So với Student v1 thì chậm hơn 2,5 và 1,8 lần. Hai
đợt đo lệch nhau 11 % và 24 % do máy ảo dao động.

Số khác (PC, ngoài app):

| Đo | Kết quả | Nguồn |
|---|---|---|
| Một bước giải mã (greedy) của mô hình dịch `q44_b16c` | 14,4 ms | PC i5-12500H, 2 luồng, có kernel int8 (`evidence/phase04/mt_core9_variants/`) |
| Chất lượng sau lượng tử hoá `q44_b16c`, so với HF fp32 | 99,1 % bước giải mã (teacher-forced) trùng token của HF ở mỗi chiều; chrF++ chênh +0,03 (Anh→Việt) / −0,18 (Việt→Anh) trên 400 câu Phase 03 Validation (200 câu mỗi chiều), khoảng tin cậy 95 % chứa 0 | `evidence/phase04/mt_core9_variants/` |
| Một bước giải mã khi CPU không có kernel int8 (như điện thoại không có dotprod) | `q44_b16c` 68 ms; bản 8-bit `q8_b32` 292 ms | PC i5-12500H, 2 luồng (`evidence/phase04/mt_core9_variants/`, DR-11 §4) |
| Nhận dạng tiếng Anh (Moonshine tiny) trên 48 câu ngắn do hai giọng máy Windows đọc, năm mức tiếng nền | Đúng mọi từ 879/960 lượt (92 %); tỉ lệ lỗi từ (WER) 2,8–6,9 % tuỳ tiếng nền. Giọng máy, không phải giọng người; tiếng Việt chưa đo | `evidence/phase04/mt_core9_short_sentences/` mục 8 |

Máy ảo chạy trên CPU laptop nên chỉ dùng để kiểm tra chức năng. Điện thoại thật thường
chậm hơn 2–5 lần tuỳ CPU; cần ghi số đo thật vào mục 4 trước khi chốt báo cáo.

Student v2 chưa có số đo trên điện thoại thật (2026-12-11): cần chạy **Kiểm tra máy này** trên máy thật (mục 4).
Ước lượng cho máy ARM không có dotprod: PC không dùng kernel int8 mất 68 ms/bước với `q44_b16c`, điện thoại chậm hơn
PC 2–5 lần, nên khoảng 136–340 ms/bước, tức khoảng 2–5 s mỗi câu mẫu (trung bình khoảng 14 bước, cộng một lần chạy
encoder). Nếu máy thật quá chậm hoặc thiếu RAM, lùi về `q44_b32c` (302,7 MB) rồi
`q4re8_b16c` (230,9 MB): đóng gói lại, ghi `run.json` của biến thể rồi build lại APK, không sửa code (DR-11 §7).

## 4. Đo trên điện thoại thật

1. Cài `app-arm64-v8a-release.apk` lên điện thoại.
2. Mở **☰ → Cài đặt → Kiểm tra máy này → Bắt đầu kiểm tra** (1–2 phút, không cần mạng).
3. Bấm **Sao chép kết quả** và dán vào bảng dưới (làm trước khi rời màn Cài đặt: app không giữ kết quả sau đó).

App tự kết luận theo bảng mục 1: dưới 3 GB RAM là "DƯỚI cấu hình tối thiểu"; 3–4 GB là "ĐẠT tối
thiểu"; từ 4 GB là "ĐẠT cấu hình khuyến nghị" (so theo GB thập phân, có trừ hao phần RAM hệ thống giữ).

| Điện thoại | Android | RAM | Nạp mô hình | Dịch trung bình Anh→Việt / Việt→Anh | Khớp bản mẫu | RAM app | Kết luận |
|---|---|---|---|---|---|---|---|
| (điền sau khi đo) | | | | | | | |
