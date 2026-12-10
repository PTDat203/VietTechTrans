# Tra thuật ngữ bằng tiếng Việt

Mốc nội dung: 08/12/2026. Dùng bảng này khi đọc tài liệu, notebook hoặc bảng kết quả. Tên trong dấu `code` là tên cần giữ để tra file/mã; phần giải thích bên cạnh là cách nói dễ hiểu.

**Ví dụ đang gặp:** “membership được giữ cố định trước train” nghĩa là **danh sách mẫu thuộc validation/test được giữ nguyên trong suốt quá trình huấn luyện và đánh giá**. Hai phiên cùng có 4.000 mẫu vẫn có thể chứa các mẫu khác nhau; giữ số lượng không thay việc giữ đúng danh sách.

[Bản đọc mới của 18 notebook](../../notebooks/ban_doc_20261209/README.md) · [Chú giải notebook gốc](NOTEBOOK.md) · [Tra cứu dự án](../TRINH_BAY_DU_AN.md)

## Dữ liệu và danh sách mẫu

| Từ gặp trong dự án | Cách hiểu và cách nói |
|---|---|
| membership | Danh sách mẫu thuộc từng tập dữ liệu; gồm đúng mẫu nào, không chỉ có bao nhiêu mẫu. |
| split | Tập dữ liệu có vai trò riêng: train, validation hoặc test. “Xuất split” là xuất từng tập; không mặc định chia ngẫu nhiên lại. |
| train | Tập huấn luyện dùng để cập nhật trọng số. “Train model” là huấn luyện model, khác với chốt/xuất tập train. |
| validation | Tập đánh giá khi phát triển, dùng so sánh và lựa chọn theo quy trình đã công bố. |
| test | Tập đánh giá sau khi khóa lựa chọn; không dùng kết quả để chọn lại hoặc tinh chỉnh rồi gọi là test độc lập mới. |
| holdout | Phần dữ liệu để riêng, ở dự án là validation/test đã chọn và khóa trước khi sinh train. |
| raw / clean | Cặp dữ liệu nguyên bản chưa làm sạch / cặp được giữ sau xử lý Python. |
| pair / sample / output | Cặp EN–VI / mẫu theo một hướng dịch / bản dịch đầu ra. Một cặp dùng cho hai hướng nên số bản dịch có thể gấp đôi số cặp. |
| group | Nhóm dữ liệu. Giữ tên khóa `general`, `it_communication`, `it_technical` khi đối chiếu file; diễn giải là đời thường, giao tiếp IT và kỹ thuật IT. |
| unique | Không trùng trong phạm vi được kiểm. Cần nói rõ kiểm ID hay cặp nội dung đã chuẩn hóa. |
| disjoint | Các tập không có mẫu/cặp chồng lặp theo tiêu chí đã công bố. Chỉ kiểm số lượng không chứng minh các tập không trùng. |
| normalize / NFC | Chuẩn hóa cách biểu diễn chữ. Với quy trình hiện có, giữ nguyên phần code/lệnh/đường dẫn đặc biệt; không có nghĩa dịch lại hoặc sửa nghĩa câu. |
| literal / placeholder | Đoạn cần giữ đúng ký tự, như lệnh, đường dẫn, ký hiệu hoặc chỗ giữ chỗ trong câu. |
| target / scope | Đích hoặc yêu cầu đã giao / phạm vi được phép xử lý. Trong dòng kỹ thuật, giữ nguyên key nếu đó là tên trường. |

## Bảng kê, nguồn và kiểm tra nội dung

| Từ gặp trong dự án | Cách hiểu và giới hạn |
|---|---|
| manifest | Bảng kê file cùng thông tin để kiểm lại, thường có đường dẫn, số lượng, kích thước hoặc mã kiểm tra nội dung. |
| ref / locator | Đường dẫn/tham chiếu tới file / vị trí để tìm lại mẫu. Ref tính từ project root và ref tính từ run root phải đọc theo đúng gốc. |
| hash / SHA256 | Mã kiểm tra nội dung theo thuật toán ghi trong hồ sơ. Đổi nội dung thường làm mã khác; mã này không tự chứng minh nguồn đáng tin hoặc chất lượng tốt. |
| byte hash / `content_sha256` | Mã kiểm cả bytes của file / mã kiểm phần dữ liệu bên trong theo quy tắc chuẩn hóa của dự án. Hai giá trị có thể khác và không dùng thay nhau. |
| checksum | Tên chung cho giá trị kiểm toàn vẹn theo thuật toán cụ thể. Không mặc định mọi checksum là SHA256 hoặc đồng nhất với mọi loại hash; xem đúng trường và thuật toán trong hồ sơ. |
| pin / pinned | Chốt phiên nguồn, đường tham chiếu hoặc mã kiểm tra để đối chiếu về sau. Không phải cờ xác nhận chất lượng đạt. |
| binding | Liên kết được kiểm giữa các thành phần, như dữ liệu–cấu hình–model–báo cáo, qua danh tính/đường dẫn/mã kiểm tra. |
| provenance | Hồ sơ nguồn gốc: đầu vào từ đâu, đã qua những bước nào và có bằng chứng gì để đối chiếu. |
| evidence / artifact | Bằng chứng / file kết quả đã lưu. Tên file hoặc một cờ đạt riêng lẻ không thay việc kiểm nội dung và phạm vi của nó. |
| schema / contract | Cấu trúc dữ liệu / các yêu cầu bắt buộc về trường, kiểu, giá trị và quan hệ giữa chúng. |
| integrity | Tính toàn vẹn và nhất quán theo các kiểm đã nêu; không có nghĩa mọi bản dịch hoặc định nghĩa đều đúng. |
| audit | Đối soát và ghi thống kê/bằng chứng để kiểm lại, chẳng hạn số vào–giữ–loại trước/sau làm sạch. |
| credit / attribution / eligibility | Ghi công/nguồn đóng góp / điều kiện đủ để sử dụng hoặc đưa mẫu vào tập đã chọn. |

## Mốc chạy, lưu trạng thái và bàn giao

| Từ gặp trong dự án | Cách hiểu và giới hạn |
|---|---|
| preflight | Kiểm tra điều kiện trước khi chạy. Kiểm CPU hoặc dữ liệu giả không tự thay kiểm model/GPU thật. |
| baseline | Mốc gốc để so sánh, ở Phase 2 là model pretrained trước khi fine-tune. |
| checkpoint | Trạng thái đã lưu để đối chiếu hoặc tiếp tục. Phase 1 lưu tiến độ xử lý dữ liệu; Phase 2 cần đủ adapter/optimizer/scheduler/scaler/RNG và tiến độ; Phase 3 có trạng thái từng bước. |
| snapshot | Bản model hoặc trạng thái được lưu tại một mốc. Model đầy đủ weights không tự có toàn bộ hồ sơ nguồn hoặc môi trường đi kèm. |
| freeze | Khóa model/cấu hình/bằng chứng trước test theo quy trình. Không phải chứng nhận chất lượng tốt. |
| handoff | Bàn giao; file handoff là hồ sơ liên kết tới các thành phần cần giữ cùng nhau. Chép riêng file này chưa tạo gói tự chứa. |
| replay | Xử lý lại đúng đầu vào/phần đã xác định. Với nhập dữ liệu không cộng trùng; với AMP overflow là phát lại nhóm tích lũy theo policy. Không có nghĩa tùy ý sinh lại câu hoặc sửa dữ liệu. |
| pause / resume | Yêu cầu tạm dừng / tiếp tục từ trạng thái đã lưu và kiểm hợp lệ. Phần tính toán chưa lưu hoàn tất có thể phải làm lại. Không phải action nào cũng hỗ trợ tiếp tục từng câu. |
| commit / atomic | Ghi nhận thay đổi hoàn tất / công bố nhất quán tại một thời điểm theo cơ chế của writer. Trong xử lý dữ liệu, “commit” không mặc định là Git commit. |
| writer / pending / head | Tiến trình đang ghi / phần đang chờ hoàn tất / mốc trỏ tới phần đã ghi xong. Không tự nhận file dở là kết quả hoàn tất. |
| guard / gate | Điều kiện kiểm dùng để chặn thao tác khi chưa hợp lệ, ví dụ sai mã kiểm tra hoặc cố khởi tạo CUDA trong kiểm CPU. |
| fixture / synthetic | Dữ liệu hoặc model giả dành cho kiểm thử; kết quả không thay số đo trên dữ liệu/model thật. |
| view / reader / producer | Phần hiển thị báo cáo / phần đọc và kiểm file / phần tạo kết quả. Phạm vi kiểm của view không mặc định bằng phạm vi kiểm của producer. |
| runtime / kernel / process | Môi trường thực thi / phiên Python của notebook / tiến trình đang chạy. Bảng trạng thái đã lưu không tự chứng minh tiến trình còn sống. |
| portable=false | Gói còn phụ thuộc file/môi trường local; chưa phải gói tự chứa mang sang máy khác là dùng được. |

## Huấn luyện, bản dịch và tra thuật ngữ

| Từ gặp trong dự án | Cách hiểu và giới hạn |
|---|---|
| teacher / student | Model nguồn để kế thừa / model giảm block A10/10. Thiết kế này không mặc định có huấn luyện chưng cất từ bản dịch teacher. |
| pretrained / fine-tune | Model đã huấn luyện sẵn / huấn luyện thích nghi cho dữ liệu, nhiệm vụ đang nghiên cứu. |
| LoRA / adapter | Phương pháp học phần trọng số bổ sung nhỏ / phần trọng số bổ sung đó. Base được đóng băng khi train LoRA theo recipe hiện tại. |
| merge | Gộp adapter vào trọng số nền để lưu teacher đầy đủ. ORIGINAL đã fine-tune rồi merge; không có nghĩa là model gốc chưa học thêm. |
| Merge A / A10/10 | Nhánh thử cách merge ở Phase 2 / model giảm block ở Phase 3. Hai chữ A chỉ hai phương án khác nhau. |
| weights / tensor / dtype | Trọng số / mảng số của model / kiểu dữ liệu của mảng. Giữ đúng F16/F32 từng tensor không đồng nghĩa đổi toàn model về cùng một kiểu. |
| mapping / alias | Ánh xạ block hoặc tensor nguồn sang đích / các tên dùng chung một đối tượng trọng số. |
| batch / micro-batch | Nhóm mẫu được xử lý. Batch sinh raw, batch glossary và batch huấn luyện có quy mô/vai trò khác nhau; đọc đúng ngữ cảnh. Micro-batch là nhóm nhỏ trong bước tính huấn luyện. |
| update / accumulation / epoch | Lần cập nhật trọng số / tích lũy gradient qua nhiều nhóm nhỏ / một lượt đi qua danh sách mẫu huấn luyện. Không đồng nhất một update với một epoch. |
| loss / metric | Giá trị lỗi dùng khi huấn luyện / chỉ số đánh giá. Loss giảm không tự chứng minh bản dịch tốt hơn. |
| reference / prediction / decoding | Bản dịch tham chiếu / bản dịch model sinh / cách sinh bản dịch theo các tham số đã chốt. |
| cap-hit / EOS | Chạm trần số token được phép sinh / dấu kết thúc chuỗi. Chạm trần mà thiếu EOS chưa phải kết thúc bình thường; giữ và chấm theo đúng policy, không tự bỏ mẫu hoặc thêm EOS. |
| BLEU / chrF++ | Chỉ số so bản dịch với bản tham chiếu. Điểm khớp không chứng minh mọi câu đúng nghĩa. |
| benchmark / latency / P95 | Phép đo theo máy/quy trình cụ thể / thời gian chờ một lần xử lý / phân vị95%. Không thay bằng thời gian chạy toàn bộ dữ liệu hoặc tốc độ trên máy khác. |
| RSS / CUDA allocated/reserved | RAM tiến trình được lấy mẫu / bộ nhớ GPU do bộ cấp phát quản lý. Không đồng nhất với tổng RAM/VRAM của cả máy. |
| lookup / matcher / span | Tra cứu / bộ tìm thuật ngữ / đoạn ký tự khớp trên câu B. Khớp chữ không chứng minh nghĩa phù hợp ngữ cảnh. |
| offset | Chỉ số vị trí trong chuỗi. Bộ tra hiện tại dùng chỉ số Python str, gồm đầu/không gồm cuối; không mặc định bằng byte UTF-8 hoặc chỉ số UTF-16 của JavaScript. |
| version / revision | Phiên tăng theo batch glossary đã nhận hợp lệ / lần sửa riêng như r02. Không gọi r02 là batch51 hoặc coi complete=true là đã duyệt nghĩa toàn bộ. |

Trong tài liệu trình bày, ưu tiên cách nói ở cột bên phải. Với tên trường như `content_sha256`, `execution_count`, `schema_version`, đường file và lệnh, giữ nguyên tên để đối chiếu. [Bàn giao và phạm vi kiểm](BAN_GIAO.md), [mã và hợp đồng hiện có](../STRUCTURE.md).
