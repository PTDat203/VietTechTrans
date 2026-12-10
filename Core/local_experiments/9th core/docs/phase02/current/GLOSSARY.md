# Glossary trong phase 2–4

Hiện trạng ngày08/12/2026: matcher Python đã triển khai ở Phase3 và có lookup trên60câu B validation, giữ nguyên B. UI/API/tích hợp App Product và Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. Glossary v50/r02 vẫn là gói tạm, chưa duyệt nghĩa toàn bộ. [Triển khai matcher/lookup](../../phase03/current/IMPLEMENTATION.md) và [tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi bằng chứng hiện hành; trace hiển thị trong ứng dụng vẫn thuộc phần chưa triển khai.

**Mốc lịch sử ngày04/12/2026, trước khi triển khai matcher Phase3:**

Ngày cập nhật: 04/12/2026. Chức năng theo [GLOSSARY phase 1](../../phase01/current/GLOSSARY.md) và [PIPELINE](../../PIPELINE.md). Đây là thiết kế tích hợp; bộ tìm khớp/giao diện chưa triển khai.

## Chức năng đã chốt

Model dịch câu A thành câu B. Sau khi dịch xong, hệ thống tìm thuật ngữ IT trong B, lấy `translation`, `definition_en` và `definition_vi` từ package để chuẩn bị đánh dấu/tra cứu khi người dùng chọn hoặc rê chuột vào thuật ngữ.

```text
A → model + tokenizer → B nguyên bản
                         ↓
              bộ tìm thuật ngữ theo ngôn ngữ B
                         ↑
                  glossary/package.json
                         ↓
       B + vị trí khớp + translation + definitions → giao diện
```

Ví dụ: B=`Đóng cửa sổ.` → entry VI `cửa sổ` → translation=`window`; B=`Close the window.` → entry EN `window` → translation=`cửa sổ`.

Glossary không tham gia train teacher, không nối vào input dịch, không dùng constrained decoding/reranking/placeholder và không thay từ trong B. Chức năng tra cứu không tự sửa lỗi dịch. “Core sử dụng glossary” ở đây là hệ thống gọi bộ tra cứu sau model; không có nghĩa trọng số model đã học package hoặc model tự mở file JSON.

## Đầu ra phase 1 và contract package

Nguồn duy nhất là clean train đã finalized/pin của `it_communication` và `it_technical`; không lấy General, raw, trial hoặc validation/test. Python chia nguyên cặp theo batch, người dùng gửi thủ công lên Codex để AI tìm thuật ngữ và điền output theo template. Không cần `frequency`, ngưỡng tần suất hoặc pipeline nghiên cứu nhiều nghĩa.

Schema hiện hành là 2. Mỗi entry có đúng sáu trường:

| Trường | Vai trò khi tra cứu |
|---|---|
| `language` | Chọn mục EN hoặc VI theo ngôn ngữ của B |
| `term` | Cụm cần tìm trong B |
| `translation` | Thuật ngữ ở ngôn ngữ còn lại; không phải bản dịch toàn câu |
| `groups` | Nguồn nhóm IT của mục; không phải bộ phân loại nghĩa của B |
| `definition_en` | Cụm giải nghĩa IT tiếng Anh |
| `definition_vi` | Cụm giải nghĩa IT tiếng Việt |

Mỗi definition tối đa 8 từ/64 ký tự, một dòng. Translation là chuỗi hợp lệ, không rỗng, một dòng; không áp trần 8 từ/64 ký tự. Entry EN/VI độc lập, không bổ sung ID liên kết hoặc sense. Khóa chống trùng là `language + term` chuẩn hóa NFC/hoa-thường/khoảng trắng; giữ ký hiệu kỹ thuật.

Đọc qua [active_glossary.json](../../../configs/phase01/active_glossary.json) và API `read_glossary(project_root, session_ref="data/glossary/dataset_ver_1")` của [reader Phase1](../../../src/core9/phase01/glossary_reader.py), kiểm binding/hash trước khi dùng. Nguồn hiện hành là `corrections/r02/package.json`, v50/r02 có3.105mục; `data/glossary/dataset_ver_1/package.json` có3.109mục là bản gốc lịch sử, không dùng thay r02. Reader giữ hai định nghĩa sửa và bốn khóa đã loại; các cập nhật sau đọc theo nhánh `updates/r02/` khi được nhập hợp lệ. Không ghép các delta trong `versions/` thành nhiều package. Version bằng số batch hợp lệ đã nhập tuần tự; chỉ thêm mục mới, giữ nguyên mục cũ. Replay cùng bytes không tăng version. `complete` xác nhận nhập hết batch trong manifest, không xác nhận thuật ngữ đầy đủ/đúng nghĩa. Chi tiết giao nhận và lưu phiên tại [folder glossary](../../../data/glossary/README.md).

Phase 1 có code chuẩn bị/kiểm/nhập/cập nhật package và đã có gói tạm; còn review nghĩa, chưa coi glossary hoàn tất. Hoàn tất glossary là đầu ra phase 1 riêng. Phase 2 không cần đợi glossary để cập nhật trọng số teacher, vì train không đọc gói; không được vì vậy báo phase 1 đã hoàn tất hoặc báo chức năng tra cứu đã sẵn sàng.

## Phân vai và bàn giao

| Phase | Công việc | Bằng chứng cần có |
|---|---|---|
| 2 | Train/evaluate teacher bằng dataset clean; ghi contract glossary cho bước kế tiếp | Bảng chất lượng dịch trước/sau train độc lập với tra cứu; ref/schema/version/hash package khi package thật sẵn sàng |
| 3 | Thu nhỏ teacher và kế thừa trọng số; thử bộ tìm/tra thuật ngữ trên B của model nhỏ | Output khớp/vị trí/thông tin trả về, kiểm B giữ nguyên; báo chất lượng dịch riêng |
| 4 | Đóng gói model nhỏ, tokenizer, package và bộ tìm/hiển thị | Kiểm package thực sự được nạp và truy vấn trong ứng dụng; chọn/rê chuột hiện đúng thông tin |

Không chuyển việc học bản dịch teacher sang phase 3 để thực hiện glossary. Cùng contract tra cứu được dùng với mọi phiên bản model; package cập nhật độc lập với trọng số. Việc sửa lại mục cũ không thuộc cơ chế nhập chỉ thêm mới hiện hành; phải có quy trình phiên sửa riêng nếu phát sinh, không âm thầm ghi đè package đã pin.

## Bộ tìm đơn giản cho phase 3

Nhận B và ngôn ngữ đích từ yêu cầu dịch; không cần suy đoán ngôn ngữ bằng model khác. Kiểm schema/hash/version package, lập chỉ mục theo language, tìm term theo ranh giới cụm, ưu tiên cụm dài để tránh đánh dấu chồng nhau. Chuẩn hóa Unicode/hoa-thường/khoảng trắng khi so khớp nhưng giữ ký hiệu như C++/C# và ánh xạ vị trí về B nguyên bản.

Không dùng substring tùy tiện: term `RAM` không được bắt trong `program`. Trường hợp cụm có dấu câu/ký hiệu cần kiểm riêng; regex ranh giới từ chung chưa đủ chứng minh đúng cho mọi thuật ngữ. Không thêm fuzzy match, phân biệt sense hoặc yêu cầu ngữ cảnh phức tạp trong phạm vi đầu tiên.

Kết quả trả về tối thiểu gồm ngôn ngữ đích, vị trí bắt đầu/kết thúc theo quy ước offset đã ghi, đoạn chữ gốc trong B, khóa `language + term`, translation và hai definitions của entry. Metadata giữ version/hash package đã dùng. Đây là contract output của bộ tra cứu, không thêm trường vào schema entry phase 1.

Không có mục khớp là kết quả bình thường: giữ B và danh sách rỗng. Nếu chế độ tra cứu đã bật mà package thiếu/hỏng/sai hash, báo rõ tra cứu không khả dụng; không trả danh sách rỗng rồi giả là đã tra thành công. Dịch có thể hiển thị B kèm trạng thái này, vì lỗi tra cứu không được sửa B.

Các từ như `window` có thể có nghĩa ngoài IT. Package hiện không chứa cơ chế phân biệt nghĩa; tìm thấy chuỗi chỉ xác nhận chuỗi khớp, không chứng minh nghĩa IT trong câu. Giao diện cần gọi là thông tin IT từ glossary, không khẳng định đó là nghĩa duy nhất của câu. Giới hạn này được báo khi đánh giá, không mở thêm nghiên cứu ngữ cảnh.

## Làm sao biết hệ thống đã dùng file

Không chỉ kiểm file tồn tại hoặc log “loaded”. Cần một trace truy vấn chứng minh đường đi: request → B → package version/hash → khóa mục/vị trí khớp → translation/definitions trả về → thông tin hiển thị. Có thể kiểm bằng fixture độc lập trước; bằng chứng này chưa tồn tại cho runtime 9th.

Kiểm ít nhất: B tiếng Việt/tiếng Anh; cụm nhiều từ; Unicode/hoa-thường/khoảng trắng; ký hiệu C++/C#; cụm chồng nhau; không khớp; package lỗi; output giữ nguyên B; thông tin hiển thị đúng entry. Trong môi trường kiểm, đổi package fixture phải đổi kết quả tra cứu dự kiến mà không đổi B. Khi bật/tắt tra cứu trên cùng B, chỉ annotation/thông tin khác nhau.

Đánh giá tra cứu trên mẫu có vị trí thuật ngữ được người review đánh dấu: đếm tìm đúng/tìm thiếu/tìm thừa và kiểm translation/definition được trả đúng mục. Đúng mục vẫn chưa chứng minh nội dung AI tạo đúng nghĩa; cần review chất lượng mục riêng. Không gọi tỷ lệ tìm được term là độ chính xác dịch.

Model được chấm chrF++/BLEU và review thuật ngữ trên B nguyên bản. Bật/tắt glossary không phải ablation cải thiện chất lượng dịch trong thiết kế này, vì gói không được tác động B. Chọn cách khớp/hiển thị bằng validation trước test cuối; không cập nhật package từ test hoặc dùng test để chỉnh bộ tìm.
