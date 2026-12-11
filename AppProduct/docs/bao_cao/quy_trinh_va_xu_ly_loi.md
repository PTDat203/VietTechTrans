# Quy trình sử dụng và xử lý lỗi của VietTechTrans

Bảng dùng cho báo cáo đồ án. Mục 1 là các trường hợp sử dụng (người dùng làm gì, app phản hồi thế
nào); mục 2 là các trường hợp có thể lỗi, app xử lý ra sao và người dùng cần làm gì. Giới hạn đầu vào
ở mục 3 (cũng có trong Hướng dẫn sử dụng của app: `app/src/main/assets/manual/huong_dan_vi.md`).

Bước dịch dùng Student v2 (Core 9th A10/10) từ 2026-12-11 (DR-11, `docs/decisions/DR-11_student_v2_core9.md`): một
mô hình T5 cho cả hai chiều, chọn chiều bằng tiền tố `"en: "`/`"vi: "` đặt trước câu, giải mã greedy, bỏ tiền tố
`vi:`/`en:` ở đầu bản dịch; bản dịch dài tối đa 2 × số token câu gốc + 20 và không quá 391 token (R10). Ví dụ bản
dịch trong các bảng là đầu ra của Student v2 (gói `vtt-core9-a10-q44_b16c`).

## 1. Trường hợp sử dụng

| Mã | Trường hợp | Các bước của người dùng | Kết quả mong đợi |
|---|---|---|---|
| UC-01 | Mở app lần đầu | Mở app | Màn Hội thoại; dòng "Đang chuẩn bị mô hình…" trong lúc nạp (5–20 s), vẫn gõ được |
| UC-02 | Người Việt nói | Chạm **Tiếng Việt**, nói, ngừng 1,5 s (hoặc chạm lại) | Câu tiếng Việt và bản dịch tiếng Anh hiện trong bong bóng trái; app đọc bản dịch bằng giọng Anh |
| UC-03 | Người Anh nói | Chạm **English**, nói | Bong bóng phải; app đọc bản dịch bằng giọng Việt |
| UC-04 | Gõ thay vì nói | Chạm ⌨, gõ, chọn **Gửi tiếng Việt** hoặc **Send English** | Câu đi qua các rule R01–R07 rồi được dịch như UC-02/03, nhưng **không tự đọc** (bấm 🔊 để nghe); dòng thời gian chỉ có "MT … ms" (R13) |
| UC-05 | Chen lời | Người kia chạm nút của họ khi người này đang nói | Lượt đang nói được dịch nhưng không đọc (nhãn "chưa phát"); micro chuyển sang người vừa chạm |
| UC-06 | Ngắt lúc app đang đọc | Chạm một nút micro khi app đang đọc | App ngừng đọc (nhãn "bị ngắt"), mở micro cho người chạm |
| UC-07 | Nghe lại | Bấm 🔊 trên một câu | App đọc lại bản dịch |
| UC-08 | Sửa câu nghe nhầm | Bấm ✎ trên câu, sửa chữ, bấm **Dịch lại** | Câu được thay và dịch lại theo cùng rule như câu gõ (không tự đọc); nhãn "đã sửa"; lịch sử lưu bản đã sửa |
| UC-09 | Bắt đầu cuộc mới | Bấm ＋ | Màn trống; cuộc cũ vẫn trong danh sách ☰ |
| UC-10 | Mở cuộc cũ | Bấm ☰, chọn một cuộc | Các câu cũ hiện lại; nói tiếp được |
| UC-11 | Đổi tên / xoá cuộc | ☰ → ⋮ → Đổi tên hoặc Xoá (có xác nhận) | Danh sách cập nhật; cuộc đang mở bị xoá thì app chuyển sang cuộc mới |
| UC-12 | Dịch một chiều | ☰ → Dịch nhanh; chọn chiều (⇄), gõ hoặc nói, bấm **Dịch** | Bản dịch hiện trong thẻ màu kèm ghi chú rule, bên dưới là thẻ thuật ngữ nếu có (UC-24); câu nói được đọc ngay, câu gõ chỉ đọc khi bấm 🔊; không lưu lịch sử |
| UC-16 | Kiểm tra rule dịch | ☰ → Cài đặt → Bộ case rule dịch (v1) → Chạy bộ case | Chạy 41 câu cố định của policy qua đúng luồng app, báo bao nhiêu case đúng quyết định, lưu JSONL để đối chiếu (tầng 3 của §8) |
| UC-13 | Kiểm tra máy | ☰ → Cài đặt → Kiểm tra máy này | Báo thông số máy, thời gian nạp và dịch, RAM, kết luận đạt/không đạt; sao chép được |
| UC-14 | Xoá toàn bộ lịch sử | Cài đặt → Lịch sử trò chuyện → Xoá toàn bộ lịch sử → Xoá | Danh sách trống; cuộc đang mở được đóng |
| UC-15 | Đọc hướng dẫn | ☰ → Hướng dẫn, hoặc nút ? trên Dịch nhanh / Cài đặt | Hướng dẫn mở (đúng mục của màn khi bấm ?), không cần mạng |
| UC-17 | Dịch chữ trong ảnh | ☰ → Dịch nhanh → **Chụp ảnh** hoặc **Chọn ảnh** (hoặc nhấn giữ biểu tượng app → Dịch ảnh) | App đọc chữ trong ảnh (dưới 1 s với ảnh màn hình trên emulator), hiện ảnh nhỏ, số dòng và chữ trong ô để so; dịch như chữ gõ, mỗi dòng một câu; không tự đọc |
| UC-18 | Dịch chữ từ app khác | Bôi đen chữ → **Dịch (VietTechTrans)**, hoặc Chia sẻ chữ/ảnh → **Dịch bằng VietTechTrans** | Màn Dịch mở với chữ đó (ảnh thì đọc chữ trước) và dịch; chữ có vẻ là ngôn ngữ kia thì hỏi như R06 |
| UC-19 | Cho người đối diện xem bản dịch | Chạm vào bản dịch (Hội thoại) hoặc nút Phóng to (Dịch nhanh); **Xoay cho người đối diện** | Bản dịch hiện toàn màn hình, chữ lớn, xoay 180° được |
| UC-20 | Lưu hoặc gửi kết quả | Nút Sao chép / Chia sẻ dưới bản dịch; ☰ → ⋮ → **Chia sẻ** một cuộc | Chữ vào bộ nhớ tạm hoặc gửi sang app khác (Zalo, email…); cả cuộc gửi dạng chữ: từng câu gốc và bản dịch |
| UC-21 | Biết lượt ai, đang ở bước nào | Nhìn thanh hướng dẫn trên hai nút micro; thẻ luật trong cuộc mới, nút ⓘ | Bước Nghe › Dịch › Đọc đang chạy được tô sáng; hai dòng tiếng Việt và tiếng Anh cho biết ai nói, ai chờ; nút người cần trả lời ghi "Đến lượt bạn / Your turn" |
| UC-22 | Đổi tốc độ đọc | ☰ → Cài đặt → Giọng đọc → Chậm / Bình thường / Nhanh | Các lần đọc sau dùng tốc độ mới (0,8 / 1,0 / 1,2) |
| UC-23 | Xem bản dịch trên ảnh | Sau UC-17, xem thẻ **Bản dịch trên ảnh**; chọn Ảnh gốc / Ảnh dịch, chạm để xem toàn màn hình, nút chia sẻ | Ảnh có bản dịch vẽ đúng chỗ chữ gốc (cùng màu, nghiêng theo ảnh); phóng to bằng hai ngón; gửi ảnh dịch sang app khác |
| UC-24 | Xem thuật ngữ trong bản dịch | Sau UC-12, xem thẻ **Thuật ngữ trong bản dịch** dưới bản dịch | Chỉ ở Dịch nhanh (không có ở Hội thoại), khi bản dịch của mô hình có thuật ngữ của bộ thuật ngữ Core 9 v50/r02 (tra theo ngôn ngữ đích): tối đa 6 dòng "thuật ngữ → thuật ngữ ở ngôn ngữ kia" kèm định nghĩa tiếng Việt (ví dụ "bản sao lưu → backup"), còn nữa thì ghi "Còn N thuật ngữ khác trong bản dịch."; ghi chú bản tạm (E-33). Chỉ để tham khảo: không sửa bản dịch, không đưa vào đầu vào dịch |

## 2. Trường hợp lỗi và cách xử lý

| Mã | Tình huống | Nguyên nhân | App xử lý | Người dùng làm gì |
|---|---|---|---|---|
| E-01 | Chưa có quyền micro | Từ chối quyền khi app hỏi | Báo "Cần quyền micro để nói. Bạn vẫn gõ được."; không mở micro | Cấp quyền trong Cài đặt điện thoại, hoặc gõ chữ |
| E-02 | Không nghe thấy giọng | Chưa nói trong 6 s, nói quá nhỏ, micro bị che | Dừng nghe, báo "Không nghe thấy giọng nói"; không tạo câu | Chạm lại và nói rõ hơn |
| E-03 | STT nghe nhầm | Ồn, nói nhanh, giọng vùng miền, trộn Anh–Việt, bấm nhầm nút ngôn ngữ | Hiện câu nghe được để người dùng thấy; nút ✎ cho sửa | Bấm ✎, sửa chữ, **Dịch lại** (màn Dịch nhanh: sửa trong ô rồi bấm Dịch) |
| E-04 | Chỉ có tiếng ậm ừ, từ đệm | Nói "ờ", "ừm"… | Lọc từ đệm; nếu không còn nội dung: màn Hội thoại báo "Không nghe thấy giọng nói", màn Dịch nhanh báo "Không nhận ra nội dung"; không tạo câu | Nói lại |
| E-05 | Nói quá dài | Một lượt quá 60 s | Tự dừng ở giây 60 và xử lý phần đã nghe | Tách thành nhiều lượt |
| E-06 | Câu quá dài cho mô hình dịch (R09) | Trên 500 `source_ids` (gặp được dù dưới 500 ký tự, ví dụ chuỗi "a.a.a…") | Tự tách theo câu, rồi theo dấu cách, không tách trong URL/email/code; chuỗi không có chỗ tách thì cắt theo ký tự; dịch từng phần rồi ghép; không bỏ chữ | Không cần làm gì |
| E-07 | Dịch chậm | Máy yếu, máy nóng, câu dài (gần 500 ký tự có thể mất trên 10 s). Trên emulator câu thường của Student v2 mất 145–671 ms, từ ngang bằng đến chậm hơn Student v1 khoảng 2 lần tuỳ lần đo; câu 500 ký tự chạm giới hạn độ dài mất 10–19 s; chưa đo trên điện thoại thật | Sau 10 s báo "Mô hình dịch chưa phản hồi…", vẫn chờ kết quả; màn Dịch nhanh có thêm nút Huỷ | Đợi thêm hoặc bấm Huỷ (Dịch nhanh) rồi tách câu ngắn hơn; nếu treo thì đóng và mở lại app |
| E-08 | Dịch lỗi | Lỗi trong thư viện dịch | Câu mang nhãn "dịch lỗi", báo lỗi, app không văng | Bấm ✎ rồi **Dịch lại** |
| E-09 | Bản cài thiếu gói dịch | APK dựng khi chưa chạy `package_mt.py` | Banner "Chưa có mô hình dịch…"; chỉ hiện câu gốc, không tạo bản dịch giả | Cài lại APK đầy đủ |
| E-10 | Không đọc được bản dịch | Lỗi giọng đọc, âm lượng 0, tai nghe Bluetooth | Báo "Không đọc được…"; bản dịch vẫn hiện | Tăng âm lượng phương tiện, kiểm tra tai nghe, bấm 🔊 |
| E-11 | Hai người nói cùng lúc | Một micro không tách được hai giọng | Chỉ một người nói một lúc; chạm nút người kia thì cắt lượt (UC-05) | Nói lần lượt |
| E-12 | Micro đang bị app khác dùng | Cuộc gọi, ghi âm của app khác | Báo "Không mở được micro (đang bị ứng dụng khác dùng?)"; không văng app | Tắt app kia rồi chạm lại |
| E-13 | Máy thiếu RAM | Máy dưới 3 GB, nhiều app mở | Khi hệ thống báo thiếu RAM, app giải phóng mô hình và nạp lại khi cần; ghi lý do thoát vào Chẩn đoán | Đóng app khác; xem Cài đặt → Chẩn đoán → Lần thoát trước |
| E-14 | App bị đóng khi đang dịch | Hệ thống đóng app, hết pin | Mở lại: câu chưa dịch xong hiện nhãn "dịch lỗi" (lịch sử đã lưu chữ) | Bấm ✎ rồi **Dịch lại** |
| E-15 | Sửa câu khi app đang bận | App đang nghe hoặc đang dịch câu khác | Nút ✎ mờ; nếu vẫn gửi thì báo "Đợi lượt đang nói hoặc đang dịch xong rồi sửa" | Đợi xong rồi sửa |
| E-16 | Cuộc trò chuyện đầy | Đã có 500 câu | Báo "Cuộc trò chuyện đã đủ 500 câu…"; không mở micro, không nhận câu gõ | Bấm ＋ tạo cuộc mới |
| E-17 | File lịch sử hỏng | Tắt máy đột ngột khi đang ghi (hiếm) | Ghi file tạm rồi đổi tên nên file cũ không hỏng; file hỏng (nếu có) bị bỏ qua, các cuộc khác vẫn mở được | Không cần làm gì |
| E-18 | Bộ nhớ máy đầy | Không còn chỗ ghi lịch sử | Báo "Lỗi: …" khi lưu; cuộc đang mở vẫn dùng được trong phiên | Giải phóng bộ nhớ |
| E-19 | Bấm nhầm nút ngôn ngữ | Nói tiếng Anh vào nút Tiếng Việt | Nhận dạng sai ngôn ngữ (app không tự đoán ngôn ngữ) | Bấm ✎ sửa câu, hoặc nói lại bằng đúng nút |
| E-20 | Xoay màn hình, chuyển app | — | Cuộc trò chuyện giữ nguyên; app vào nền thì dừng đọc và giải phóng mô hình | Mở lại app, đợi nạp mô hình |
| E-21 | Gõ tiếng Việt không dấu (R07) | Bàn phím chưa bật tiếng Việt ("chao ban", "toi can kiem tra loi API"). Mô hình thường chép nguyên câu không dấu: "toi can kiem tra loi API" → "Toi can kiem tra loi API"; có dấu thì ra "I need to check the API error" | Vẫn dịch, ghi dưới câu "Câu tiếng Việt không dấu có thể dịch sai. Hãy thêm dấu nếu có thể." Không báo chỉ vì thiếu dấu: "database connection pool", "CPU", URL, email, code, "API timeout 504" không bị báo. Không tự thêm dấu | Bật bàn phím tiếng Việt, bấm ✎ gõ lại có dấu |
| E-22 | Câu rất ngắn dịch lệch nghĩa, mô hình lặp từ (R05, R11) | Câu chỉ vài từ, thiếu ngữ cảnh: "chào" → "The greeting is welcome.", "Xin chào bạn" → "Please greet me." (cả câu "Chào bạn, bạn khỏe không?" → "Hello, how are you?"); câu lạ hoặc chuỗi ký hiệu có thể làm mô hình lặp từ | Hiện đúng bản dịch của mô hình, không sửa (policy §9). Từ giao tiếp ngắn (chào, không, cảm ơn…) dịch không kèm ghi chú; một từ khác đứng riêng kèm "Nội dung rất ngắn; kết quả có thể thiếu ngữ cảnh" (R05). Cụm 1–3 từ lặp ≥ 4 lần liên tiếp được gộp thành 1, ghi "Đã gộp cụm từ lặp trong bản dịch" (R11); lặp tới giới hạn độ dài thì xem E-32 | Nói hoặc gõ cả câu thay vì một từ |
| E-32 | Bản dịch có thể chưa hết (R10) | Bản dịch dài tới giới hạn (2 × số token câu gốc + 20, tối đa 391) mà mô hình chưa sinh `</s>`, thường do lặp từ, chuỗi ký hiệu hoặc mã dài. Trên emulator, hai case của bộ case rule chạm giới hạn: `r02-500` (một câu lặp lại đủ 500 ký tự) và `r09-ids` ("a.a.a…"), MT 10,0–10,4 s và 15,5–18,7 s qua hai lần chạy | Hiện đúng phần đã dịch: không cắt, không viết tiếp, không thêm `</s>` (cụm lặp vẫn được gộp theo R11 như E-22, khi đó có cả hai ghi chú); ghi dưới bản dịch "⚠ Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài trước khi kết thúc câu." (Hội thoại và Dịch nhanh); ghi mục `R10_unfinished_output` vào Nhật ký rule dịch (bản dịch thô, `source_ids`, số đoạn, thông tin gói). Câu nhiều dòng hoặc nhiều đoạn R09: một đoạn bị dừng là cả bản dịch mang ghi chú. Bản dịch bị dừng mà mất URL, email, code thì R12 vẫn từ chối (E-27), nhật ký ghi cả hai | Kiểm tra phần cuối bản dịch; bấm ✎ (Dịch nhanh: sửa trong ô), tách thành câu ngắn hơn rồi dịch lại |
| E-23 | Tên công nghệ hoặc từ IT bị dịch thành từ khác (R03, R08) | Tên trùng từ tiếng Anh thường ("Our company is hiring React developers" → "Công ty đang thuê các nhà phát triển phản ứng"); từ IT trong câu tiếng Anh ngắn bị dịch theo nghĩa thường ("crashes" → "đổ chuông", "container" → "thùng", "bug" → "con bọ"), thêm ngữ cảnh thì đúng | Gõ riêng một tên: giữ nguyên, không gọi mô hình, nhãn "Thuật ngữ/ký hiệu được giữ nguyên" (R03). Trong câu: dịch cả câu, hiện đúng bản dịch của mô hình, ghi "Cần kiểm tra thuật ngữ: …" (ví dụ trên: React) và lưu vào Nhật ký rule dịch (R08); từ IT tiếng Anh như "container", "crash" được phép dịch sang tiếng Việt nên R08 không báo. App không thay hay vá bản dịch (policy §9) | Tự kiểm tra bản dịch; viết thêm ngữ cảnh ("The app crashes when I open the camera, can you fix this bug?" → "Ứng dụng bị lỗi khi tôi mở camera, bạn sửa lỗi này nhé?"); lỗi được ghi làm evidence gửi Core |
| E-34 | Ký hiệu mô hình dịch không đọc được (R08, bổ sung 2026-12-11) | Tokenizer Student v2 chỉ có ASCII, chữ cái tiếng Việt và `– ’ “ ”`; ký tự khác thành `<unk>` và mất khỏi bản dịch: "120µs" → "120s", "500.000₫" → "500.000 bảng", "25°C ± 2" → "25C2" | Vẫn hiện bản dịch của mô hình; nếu ký hiệu làm đổi nghĩa (tiền tệ, dấu toán, đơn vị ° ′ ″ ‰ ℃, chữ cái như ü ç) hoặc là số mũ sau chữ số mà mô hình đọc sai (đọc thành chữ số, chữ cái bình thường: "2³²" → "232", "10⁹" → "109", "2ˣ" → "2x", "(n+1)²" → "(n+1)2") thì ghi "Câu có ký hiệu mô hình dịch không đọc được hoặc đọc sai…" và ghi `R08_unreadable_symbols` vào Nhật ký rule dịch; số mũ sau chữ cái hay sau công thức trong ngoặc ("50m²", "CO₂", "Ca(OH)₂") và đuôi số thứ tự ("2ⁿᵈ") giữ nghĩa nên không báo; gạch ngang dài, ngoặc kép cong, emoji (cả khung keycap của 2️⃣, ZWJ: chữ số hay chữ cái bên trong vẫn được đọc; cả emoji vừa là dấu toán như ◾, ↔️) thì không báo; nằm trong code hay URL thì vẫn nêu ở R12 (E-27) | Kiểm tra số liệu; viết bằng chữ (độ C, micro giây, đồng) rồi Dịch lại |
| E-33 | Thẻ thuật ngữ có nghĩa không hợp ngữ cảnh | Bộ thuật ngữ Core 9 v50/r02 còn là bản tạm (`complete=false`, nghĩa chưa duyệt hết); app chỉ so chữ trên bản dịch, không xét ngữ cảnh | Thẻ ghi "Danh sách thuật ngữ Core 9 v50/r02 là bản tạm, nghĩa có thể không hợp ngữ cảnh."; thẻ chỉ hiển thị, không sửa bản dịch, không đưa vào đầu vào dịch; thiếu bộ thuật ngữ hoặc tra lỗi thì không hiện thẻ, bản dịch vẫn hiện | Coi thẻ là tham khảo, tự kiểm tra bản dịch |
| E-24 | Ô nhập rỗng hoặc quá 500 ký tự (R02) | Bấm gửi khi chưa gõ; dán đoạn dài | Rỗng: không gọi mô hình, báo "Hãy nhập nội dung cần dịch."; quá 500 ký tự hiển thị: khoá nút gửi, báo "Nội dung tối đa 500 ký tự.", giữ nguyên chữ | Rút gọn hoặc tách câu |
| E-25 | Chỉ gõ một từ kỹ thuật nhiều nghĩa (R04) | "timeout", "production", "database connection pool" | Giữ nguyên, không gọi mô hình, nhắc "Từ kỹ thuật ngắn có thể có nhiều nghĩa. Hãy nhập cả câu nếu cần dịch theo ngữ cảnh." (trong câu tiếng Anh ngắn, mô hình dịch "production" thành "khâu sản xuất") | Nhập cả câu |
| E-26 | Gõ nhầm ngôn ngữ (R06) | Bấm **Gửi tiếng Việt** với "Hello, how are you?" | Chưa gửi; hỏi **Đổi sang English** / **Vẫn dịch** (Dịch nhanh: đổi chiều hoặc vẫn dịch). Không tự đổi chiều. "Vẫn dịch" được ghi cờ language_mismatch_overridden vào Nhật ký rule dịch | Chọn đúng ngôn ngữ |
| E-27 | Bản dịch không hợp lệ (R12) | Mô hình trả về rỗng, hoặc làm mất URL, email, code, mã HTTP, đường dẫn tuyệt đối có trong câu ("Run `npm install` before starting the server" → bản dịch mất `npm install`). Câu có ký hiệu điều khiển của tokenizer (`</s>`, `<pad>`, `<unk>`, `<extra_id_N>`) luôn rơi vào trường hợp này: tokenizer đọc chúng thành id điều khiển nên bản dịch không giữ được. Literal có ký tự tokenizer không đọc được (`` `x ≥ 0` ``, địa chỉ web có `ü`, E-34) hoặc đọc thành ký tự khác (`` `fetch(…)` ``: `…` thành `...`) cũng vậy. Dấu câu, ký hiệu hay emoji dính sát cuối địa chỉ web, đường dẫn (`…/docs👍`, `«…/a»`, cả emoji mới hơn bản Android của máy) không tính vào địa chỉ nên không gây lỗi này; ký hiệu ngay sau `=` (`--sep=•`, `--sep='•'`, `--icon=❤️`) là giá trị nên vẫn tính. URL có scheme, `www.` hay đường dẫn, đường dẫn ổ đĩa, flag có giá trị gõ riêng mà mẫu nhận dạng chạy qua emoji hay dấu dính sát ở cuối (`https://vnexpress.net/thời-sự👍`, `--output=báo-cáo.pdf👍`) thì được giữ nguyên như đã gõ (R03), không qua mô hình; `vnexpress.net👍`, `/api/users👍`, `--force👍` vẫn đi qua mô hình. Địa chỉ IPv4 trước dấu chấm cuối câu (`Máy chủ ở 192.168.1.10.`, `192.168.1.1:8080.`) vẫn được giữ kiểm. Địa chỉ web, email, đường dẫn và code phải đứng nguyên: bản dịch dính thêm chữ hay số vào đầu hay cuối (`192.168.1.10` → `192.168.1.100`, `:80` → `:8080`, `--port=80` → `--port=8080`, `example.com` → `example.com.vn`) cũng bị từ chối; mã HTTP chỉ khi thêm chữ số (`504` → `5040`); code chỉ bỏ dấu cách giữa nó và từ kề bên trong câu gốc thì vẫn được; bản dịch giữ nguyên tên miền như `dantri.com.vn` hay tên tệp như `docker-compose.dev.yml` thì không bị từ chối. Địa chỉ đứng liền câu sau không có dấu cách (`example.com.Sau đó`) vẫn được kiểm và bản dịch tách câu không bị từ chối; với từ khác (`example.com.Click`, `example.com.sau`) cả cụm có thể bị coi là code hay URL (bản dịch dịch từ đó bị từ chối), là tên tệp (`example.com.so`) hoặc không là literal nào (địa chỉ không được kiểm), nên thêm dấu cách sau dấu chấm. Số tiền như `1.000.000.000/tháng` không bị coi là địa chỉ; `k:/` trong chat, `--hết--`, `--het--`, gạch đôi quanh lời văn (`--anh trai tôi--`) không bị coi là literal | Không tạo bản dịch thành công; câu mang nhãn "không dịch được", báo "Không thể tạo bản dịch hợp lệ. Hãy thử lại hoặc nhập câu rõ hơn."; với ký hiệu điều khiển hoặc ký tự mô hình không đọc hay không viết lại được thì báo tên ký hiệu (ký tự không hiện ra thì ghi dạng U+200D) và bảo bỏ hoặc viết khác (log có `control_tokens` hoặc `unreadable`); ở Hội thoại lý do hiện cả trên bong bóng câu và vẫn còn khi mở lại cuộc từ lịch sử; giữ câu gốc; ghi lỗi và thông tin gói vào Nhật ký rule dịch | Bấm ✎, viết rõ hơn (tách phần code/URL ra, bỏ hoặc viết khác ký hiệu điều khiển) rồi Dịch lại |
| E-28 | Ảnh không có chữ đọc được | Ảnh mờ, tối, chụp xa hoặc nghiêng nhiều | Báo "Không tìm thấy chữ trong ảnh. Hãy chụp gần, đủ sáng và giữ máy thẳng."; không dịch | Chụp lại |
| E-29 | Chữ trong ảnh bị đọc sai | Sai dấu thanh ở ảnh mờ hoặc chữ nhỏ ("kết nối" → "kết nôi"), mô hình dịch theo chữ sai | Chữ đọc được luôn hiện trong ô kèm dòng nhắc so với ảnh; không tự sửa (R01). Riêng dấu ngã đọc thành hai chấm ("Häy") được đổi lại trong khối tiếng Việt | Sửa chữ trong ô cho giống ảnh rồi bấm Dịch |
| E-30 | Ảnh nhiều chữ | Chụp cả trang, hơn 500 ký tự | Chữ vào ô nhưng chưa dịch; báo "Ảnh có N ký tự chữ, quá giới hạn 500…" (R02) | Xoá bớt phần không cần, hoặc chụp gần một đoạn |
| E-31 | Máy không có app máy ảnh | Máy ảo, máy bị tắt app máy ảnh | Báo "Máy không có ứng dụng máy ảnh. Hãy dùng Chọn ảnh." | Dùng Chọn ảnh |

## 3. Giới hạn đầu vào

| Nội dung | Giới hạn | Khi vượt |
|---|---|---|
| Ngôn ngữ | Tiếng Việt ↔ tiếng Anh | Không dịch ngôn ngữ khác |
| Chữ gõ mỗi câu (Hội thoại, Dịch nhanh, Sửa) | 500 ký tự hiển thị sau chuẩn hoá (tính cả dấu cách, emoji; R02) | Khoá nút gửi, giữ nguyên chữ |
| Chữ đọc từ một ảnh | 500 ký tự (R02); chữ cái Latin: tiếng Việt, tiếng Anh | Chữ vào ô, chưa dịch |
| Thời gian nói mỗi lượt | 60 giây | Tự dừng nghe |
| Im lặng kết thúc lượt nói | 1,5 giây | Tự dừng nghe |
| Chờ người bắt đầu nói | 6 giây | Dừng, báo không nghe thấy giọng |
| Độ dài một lần dịch | 500 `source_ids` (R09; tính cả tiền tố `"en: "`/`"vi: "` và `</s>`, dưới mức 605 Core đã đánh giá trên test) | Tự tách theo câu, rồi theo dấu cách, không tách trong URL/email/code; không cắt chữ |
| Độ dài bản dịch | 2 × số token câu gốc + 20, tối đa 391 (R10; 391 = `max_new_tokens` của Core) | Dừng tại đó, giữ nguyên phần đã dịch, ghi "⚠ Bản dịch có thể chưa hết…" (E-32) |
| Câu trong một cuộc trò chuyện | 500 | Báo đầy, tạo cuộc mới |
| Số cuộc trò chuyện lưu | Không giới hạn (khoảng 1 KB mỗi câu) | Phụ thuộc bộ nhớ |
| Tên cuộc trò chuyện | 60 ký tự | Ô nhập không nhận thêm |
| Người nói cùng lúc | 1 | Chạm nút người khác thì cắt lượt |

Nguồn trong code: `ListenConfig` (60 s, 1,5 s, 6 s), `TextRules.MAX_CHARS` (500, R02) và `TextRules.MAX_SOURCE_IDS`
(500, R09), `ConversationStore.MAX_MESSAGES` (500) và
`TITLE_MAX_CHARS` (60), `assets/mt/manifest.json` `input_length_policy.max_input_tokens` (605) và
`generation.max_new_tokens` (391), `GreedyParams.maxNewTokensFor` (2 × token + 20, tối đa 391),
`OutputCleanup.collapseRepeats` (lặp ≥ 4 lần).
