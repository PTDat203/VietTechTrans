# Glossary thuật ngữ IT

Tiến trình hiện tại: Đã chuẩn bị 240 batch; đã hoàn thành và nhập 50/240 batch, còn 190 batch. Gói hiện hành v50/r02 có 3.105 mục, chưa duyệt nghĩa toàn bộ. Tiến trình glossary được báo riêng với dataset đã bàn giao; glossary không là điều kiện mở train teacher ở Phase 2.

**AI hỗ trợ việc tìm và định nghĩa các thuật ngữ IT.**

Glossary là package riêng đi kèm dự án, cập nhật theo version để phục vụ tra cứu trên câu đã dịch. Chức năng đã chốt: model dịch câu A thành câu B; hệ thống tìm thuật ngữ IT trong câu B, lấy bản dịch tương ứng và cụm giải nghĩa từ package để chuẩn bị cho người dùng tra cứu. Glossary không tham gia train teacher, không ràng buộc quá trình sinh hoặc sửa lại câu B.

## Sử dụng trên câu đã dịch

Luồng chức năng đã chốt: Phase3 đã có matcher Python trên B và lookup60mẫu validation; phần giao diện/tích hợp thuộc Phase4, chưa triển khai:

1. Model nhận câu A và hoàn thành bản dịch B.
2. Bộ tra cứu chọn các entry có language trùng ngôn ngữ của B, tìm term trong B.
3. Với mỗi cụm khớp, lấy translation, definition_en và definition_vi của chính entry đó; chuẩn bị thông tin và vị trí để đánh dấu/tra cứu trên B.
4. Giao diện hiển thị thông tin khi người dùng chọn hoặc rê chuột vào thuật ngữ. Giữ nguyên nội dung bản dịch B; nếu không có mục khớp thì hiển thị B bình thường.

Ví dụ minh họa theo template bên dưới:

| Câu A | Câu B | Entry được tra trên B | Translation chuẩn bị sẵn |
|---|---|---|---|
| Close the window. | Đóng cửa sổ. | language=vi, term=cửa sổ | window |
| Đóng cửa sổ. | Close the window. | language=en, term=window | cửa sổ |

Translation là bản dịch thuật ngữ trong package, không phải bản dịch mới của toàn câu. Definition là cụm giải nghĩa IT ngắn để hỗ trợ tra cứu. Groups ghi nguồn hai nhóm IT đã tạo mục, không tự phân loại câu B hoặc xác nhận nghĩa trong mọi câu. Mỗi entry tự đủ thông tin, không cần liên kết với entry ngôn ngữ còn lại.

Định hướng tìm khớp đơn giản: ưu tiên cụm dài trước để tránh đánh dấu chồng nhau, xét ranh giới từ/cụm, chuẩn hóa Unicode/hoa-thường/khoảng trắng khi so khớp và giữ ký hiệu kỹ thuật. Không xây hệ thống phân biệt nhiều nghĩa ở bước này. Matcher Python đã triển khai ở Phase3 theo các quy tắc này; UI/API vẫn chưa triển khai. Kết quả khớp không chứng nhận nghĩa đúng trong ngữ cảnh.

| Phase | Vai trò glossary đã chốt |
|---|---|
| 2 | Nghiên cứu/train teacher bằng dataset clean; glossary ở package riêng, không đưa vào train hoặc đầu vào sinh bản dịch. |
| 3 | Thu nhỏ teacher và kế thừa trọng số theo PIPELINE; thử chức năng tìm/tra thuật ngữ trên câu B sau khi dịch. |
| 4 | Đóng gói package cùng bộ tìm khớp và giao diện tra cứu; cập nhật glossary riêng mà không cần đổi trọng số model. |

Đánh giá chất lượng dịch của model và khả năng tìm/tra thuật ngữ là hai việc riêng. Glossary này giúp nhận biết thuật ngữ trong kết quả; không tự sửa lỗi dịch hoặc chứng minh model dịch thuật ngữ đúng. Không dùng constrained decoding, reranking, placeholder hoặc hậu xử lý thay từ để thực hiện chức năng đã chốt. Chi tiết triển khai model xem [PIPELINE](../../PIPELINE.md); contract package/bộ tra cứu và cách chứng minh file được dùng tại [GLOSSARY](../../phase02/current/GLOSSARY.md).

## Nguồn tạo glossary

Nguồn là dataset clean train đã hoàn tất từ Python, chỉ lấy hai group `it_communication` và `it_technical`. Không dùng General, raw, trial, cặp loại hoặc validation/test. Python chia nguyên các cặp clean thành batch; không gom n-gram, lọc tần suất hoặc giới hạn danh sách ứng viên trước AI.

## Quy trình

1. Python nhận đúng file clean train đã pin, lọc hai group IT và xuất batch kèm template.
2. Người dùng gửi thủ công file batch lên Codex, dùng GPT-6 Luna/Light (cấu hình kỳ vọng `gpt-6-luna/low`, chưa tự xác minh runtime).
3. Codex nhận và đọc toàn bộ file batch, tìm thuật ngữ EN/VI rồi tạo file glossary theo template. Mỗi ngôn ngữ + thuật ngữ chỉ một mục trong batch; giữ nguyên dạng viết trong dữ liệu, điền bản dịch vào translation của chính entry, không liên kết các entry hoặc tách sense.
4. File glossary có version khớp số thứ tự batch: batch000001 → version1 → `glossary-v000001.json`. Giữ bản batch/template gốc; file trả về lưu trong inbox của phiên.

`definition_en` và `definition_vi` là cụm giải nghĩa IT ngắn cùng một khái niệm; mỗi ngôn ngữ tối đa8 từ/64 ký tự, một dòng. Không viết câu diễn giải dài hoặc ví dụ. Câu clean chỉ được đọc để tìm thuật ngữ, không làm nghiên cứu ngữ cảnh hoặc chú giải lại dataset.

`translation` bắt buộc là thuật ngữ tương đương ở ngôn ngữ còn lại: language=en → bản dịch tiếng Việt; language=vi → bản dịch tiếng Anh. Đây là bản dịch để tra cứu, không phải cụm giải nghĩa. Dùng cặp clean làm căn cứ; giữ một thuật ngữ/cụm thuật ngữ không rỗng trên một dòng, không khoảng trắng đầu/cuối. Thuật ngữ dùng chung như HTTP hoặc C++ có thể giữ nguyên. Mỗi entry tự chứa bản dịch, không cần ID hoặc bảng liên kết với entry khác.

## Template glossary theo batch

Ví dụ minh họa file `glossary-v000001.json`:

```json
{
  "schema_version": 2,
  "batch_id": "clean-batch-000001",
  "version": 1,
  "entries": [
    {
      "language": "en",
      "term": "window",
      "translation": "cửa sổ",
      "groups": ["it_technical"],
      "definition_en": "software interface window",
      "definition_vi": "cửa sổ giao diện phần mềm"
    },
    {
      "language": "vi",
      "term": "cửa sổ",
      "translation": "window",
      "groups": ["it_technical"],
      "definition_en": "software interface window",
      "definition_vi": "cửa sổ giao diện phần mềm"
    }
  ]
}
```

Mỗi entry có đúng sáu trường: language, term, translation, groups, definition_en và definition_vi. `schema_version=2` đánh dấu cấu trúc có translation cho input/template/response/manifest/package/delta; schema của config và finalized-train được kiểm riêng, không suy từ version glossary. `version` vẫn là số thứ tự batch, không phải phiên bản cấu trúc hoặc số lần sửa file. Template trống có entries=[] và cùng batch_id/version; các trường của một entry được nêu ngay trong file batch. File AI có thể chứa thuật ngữ đã xuất hiện ở batch trước. Python kiểm file rồi chỉ thêm mục mới vào package.json; phiên bản gói bằng số batch hợp lệ đã nhập theo thứ tự, không bằng số file mới chuẩn bị.

Python kiểm translation là chuỗi hợp lệ, không rỗng, một dòng và không khoảng trắng đầu/cuối; thiếu hoặc sai kiểu bị từ chối toàn batch. Không áp giới hạn8từ/64ký tự của definition cho translation. Kiểm cơ học không xác nhận bản dịch đúng nghĩa hoặc đúng ngôn ngữ; chất lượng bản dịch cần được đánh giá riêng. Translation không bắt buộc trùng nguyên văn vế đối diện của clean batch. Package cung cấp dữ liệu tra cứu, chưa tự nối vào model dịch.

## Gói glossary và nâng phiên bản

`package.json` là bản tích lũy đi kèm dataset/model, mỗi thuật ngữ xuất hiện một lần. Version bằng số clean batch đã được nhận và kiểm hợp lệ theo thứ tự: nhập batch1 → gói v1, nhập batch2 → gói v2. Không tăng version chỉ vì tạo file batch, và không bỏ số batch. Cờ complete chỉ cho biết đã nhập hết các batch trong manifest, không chứng minh AI đọc đủ hay trích đúng mọi thuật ngữ.

Python chống trùng theo **ngôn ngữ + thuật ngữ** sau chuẩn hóa Unicode NFC, hoa/thường và khoảng trắng. Cache/cache/CACHE cùng ngôn ngữ là một mục. Không bỏ dấu, ký hiệu kỹ thuật hoặc tự gộp đồng nghĩa; C++ và C# vẫn khác nhau, mục EN và VI độc lập.

- Mục mới: thêm vào cuối gói. Mục đã có: giữ nguyên nội dung/translation/định nghĩa/group của lần nhận đầu, không ghi đè hoặc thêm lại. Translation không tham gia khóa chống trùng.
- Trùng trong cùng response cũng giữ mục đầu tiên theo thứ tự entries; trùng xuyên batch giữ mục ở batch nhận trước. File Luna gốc không bị sửa. Gộp trùng không xác nhận nghĩa đúng hoặc tự sửa định nghĩa sai.
- File `versions/glossary-v000002.json` chỉ chứa các mục mới của batch2; file AI gốc giữ nguyên ở responses để đối chiếu.
- Batch hợp lệ chỉ có mục trùng vẫn tăng version, số mục không tăng. File hợp lệ rỗng cũng chỉ ghi nhận batch đã nhập, không suy có thuật ngữ mới.
- Gửi lại cùng file/same bytes: không tăng version hoặc cộng lại. File cùng batch nhưng bytes khác, sai template/nguồn hoặc thiếu batch trước thì dừng.

Ví dụ minh họa: batch1 có A,B → gói v1=[A,B]; batch2 có B,C → delta v2=[C], gói v2=[A,B,C]. Các file phiên bản cũ bất biến. Gói bám một manifest clean đã pin trong cùng phiên; không tự nhập phiên hoặc nguồn clean khác vào gói hiện có.

## Cấu hình kỹ thuật

[glossary-batches.json](../../../configs/phase01/glossary-batches.json) dùng cho luồng mới: mặc định200 cặp/batch, cho phép thử tối đa500 cặp; trần131072byte UTF-8 cho toàn file giao AI. Nếu câu dài, Python tự chia ít cặp hơn; không cắt câu. Đây là lựa chọn khởi đầu để giảm số lần gửi thủ công, không phải giới hạn context đã xác minh hoặc benchmark chất lượng model. Số file thực tế được tính từ các cặp IT đã chốt và giới hạn byte của phiên.

Số cặp chỉ là một giới hạn; cần thử độ đầy đủ thuật ngữ/đầu ra ở các độ dài khác nhau trước khi chốt quy mô chạy. [Hướng dẫn đánh giá độ chính xác và context của OpenAI](https://developers.openai.com/api/docs/guides/optimizing-llm-accuracy). Không quy đổi byte thành token hoặc mặc định AI đọc đủ vì file vừa giới hạn.

## Đầu vào finalized-train cho đường file

Nhận file `finalized-accepted-train` dưới data/train/finalized do producer Python tạo, cùng payload SHA256 đã pin. Reader kiểm checksum/counts thực tế/unique/quyền; Finalized-train schema2 tách planned_counts/counts; schema1 cũ vẫn đọc và đối soát metadata đã khai báo. Sau đó chỉ đóng gói hai group IT thực có. Không đọc lại raw/holdout hoặc sửa dataset. [Producer và cấu trúc đầu vào](IMPLEMENTATION.md#xử-lý-file-official-và-bàn-giao).

## Giao nhận bằng file

Dùng [glossary_prepare.py](../../../scripts/phase01/glossary_prepare.py) và hướng dẫn tại [folder glossary](../../../data/glossary/README.md). Mỗi phiên có batches/, templates/ và manifest.json; inbox/ dành cho file người dùng nhận lại. Cần execute và action glossary, bốn action khác/dispatch đóng; việc chuẩn bị file không gọi model/API/UI hoặc cấp ngân sách gọi AI.

Đã có code và240batch/template từ47.978clean IT. Đã nhập50response đầu vào [package tạm v50](../../../data/glossary/dataset_ver_1/package.json):4.355mục nhận,3.109mục duy nhất,1.246lượt trùng được bỏ qua; complete=false. Năm ghi nhận kiểm mẫu đã được xử lý riêng ở [v50/r02](../../../data/glossary/dataset_ver_1/corrections/r02/package.json), còn3.105mục; [kết quả từng ghi nhận](../../../artifacts/phase01/glossary/fix-v50-r01/RESOLUTIONS.md). Không coi kiểm Python hoặc lượt sửa có phạm vi này là duyệt chất lượng toàn bộ. File Luna gốc/batch/template/package v50 giữ nguyên.

## Sửa lỗi có phạm vi

Rule giữ-first vẫn áp dụng cho nhập batch bình thường. Khi được yêu cầu sửa lỗi đã ghi nhận, bản sửa nằm riêng trong corrections/rNN, bind base package/request/response bằng hash, không sửa inbox/responses/versions hoặc tăng version batch. Mục đúng giữ nguyên; không lấy bản lặp xuất hiện sau để ghi đè hoặc thêm sense. Nội dung sửa do Luna/Low viết; Python kiểm schema, nguồn/group, translation, giới hạn định nghĩa, khóa trùng và các mục ngoài phạm vi không đổi.

Artifact sửa có kind=glossary-corrected-package, version vẫn bằng base và revision riêng. Không giả lại lịch sử nhập batch hoặc repin base. Các lỗi response/local dừng trước công bố; phục hồi I/O bằng cùng bytes. Ngoại lệ sửa response phải được cho phép rõ, lưu nguyên bản lỗi và kiểm đúng trường được giao.

## Reader và cập nhật sau bản sửa

[active_glossary.json](../../../configs/phase01/active_glossary.json) chỉ định phiên, ref và hai hash payload/bytes của r02, cùng đích cập nhật riêng. `read_glossary` kiểm manifest/settings/train, base/history, correction/request/response và nguồn mục từ; không chỉ tin kind/counts. Reader không mở action, tạo output hoặc gọi model; khi writer chạy thì dừng đọc.

Khi được giao batch tiếp theo, luồng nhập dùng r02 làm nội dung khởi đầu. Hai định nghĩa sửa được giữ như mục đã có; bốn khóa bị loại được chặn theo cùng language+term chuẩn hóa, không tự hồi sinh vì xuất hiện trong response mới. Mục khác giữ-first; chỉ thêm thuật ngữ mới. Kiểm toàn response trước khi gộp, không cứu riêng mục sai contract dù khóa đã bị chặn. Delta ghi riêng số `duplicates` và số `excluded` do quyết định loại trước đó.

Output tiếp theo ở `data/glossary/dataset_ver_1/updates/r02/`: responses/versions/package.json; hiện chưa tạo vì chưa nhập batch51. Package kế thừa có kind=glossary-package-with-revision, pin bản sửa và giữ nguyên prefix history từ base; version chỉ tăng khi nhập batch hợp lệ, không tăng do nối reader. Cùng batch/bytes replay không cộng; lỗi local phục hồi đúng input, không ghi đè delta khác bytes hoặc bỏ batch đang dở. Thiếu binding trong phiên đã có corrections thì dừng, không quay về ghi base cũ.

Reader/cập nhật file thuộc Phase1; matcher Python nằm ở Phase3 và đã có kết quả lookup. Chưa có UI/API; glossary không được đưa vào train hoặc quá trình sinh bản dịch. README/proof ở r02 ghi mốc công bố trước khi nối, giữ nguyên bytes; trạng thái hiện hành xem [STATUS](STATUS.md).

Input/output/manifest/package schema1 thiếu translation bị từ chối, không tự nâng hoặc ghi lại phiên cũ. `glossary.py`, `legacy_glossary.py`, config glossary.json giữ làm lịch sử, không dùng để nhập clean batch mới. Matcher trên B đã có ở Phase3, UI/API chưa có; schema2 và rule nâng version không đổi.
