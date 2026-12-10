# Phương pháp Phase 1

## Từ dataset đầu vào đến ba split

Raw là cặp nguyên bản chưa làm sạch; clean là cặp được giữ sau quy trình Python. Manifest là bảng kê file kèm mã kiểm tra nội dung (hash); split là tập train, validation hoặc test. Membership là danh sách mẫu thuộc từng tập: phải giữ đúng các mẫu, không chỉ giữ số lượng. [Tra thuật ngữ](../../trinh_bay/THUAT_NGU.md).

1. **Kiểm holdout đã khóa:** dùng đúng active lock gồm4.000validation và4.000test, giữ quyền/credit và membership; test không development. Không chọn lại các cặp này từ raw.
2. **Nhận dataset raw:** đọc manifest hoặc danh sách file được chỉ định, kiểm ref/target/count/hash; giữ nguyên raw. dataset ver1 hiện có72.000raw, chưa phải số clean.
3. **Làm sạch dữ liệu:** chạy10bước ở phần dưới cho từng batch, không sửa câu/dịch lại hoặc gán group lại.
4. **Thống kê sau làm sạch:** số raw vào, số giữ, số loại theo nguyên nhân và số clean lũy kế từng group. Lỗi contract và lỗi local được báo riêng, không giả thành cặp bị cleaner loại.
5. **Chốt tập train:** kiểm pending/stop/integrity, ghi phiên finalized từ accepted-clean thực tế. Số lượng được ghi theo accepted-clean thực tế.
6. **Xuất ba split:** train lấy toàn clean của phiên đã chốt; validation/test lấy nguyên holdout đã khóa. Kiểm counts thực tế, không trùng và quyền/credit, ghi ba file cùng manifest/hash. Không random chia lại pool.

Lệnh ở scripts/phase01/dataset.py: process=làm sạch, status=xem số lượng/trạng thái, finalize=chốt tập train, export=xuất split. Mỗi lần chọn một thao tác. Notebook dùng cùng API và mặc định tắt đường dữ liệu thật. Glossary lấy finalized clean train trong nhánh riêng, không quyết định membership hoặc sửa split. [Tên chức năng/vị trí file](../../STRUCTURE.md).

## Dataset

Sử dụng AI để sinh dữ liệu raw theo group.

Dataset gồm train, validation và test. Số lượng từng tập và group được ghi nhận từ dữ liệu thực tế. Một cặp EN–VI tính một lần, dùng cùng membership cho hai hướng dịch.

Train gồm ba group. Nguồn sinh tự kiểm nghĩa và group trong cùng lượt; số trả về có thể ít hơn yêu cầu. Không bổ sung một lượt tuyển nghĩa hoặc gán group lại toàn bộ. Báo số lượng thực tế sau làm sạch.

Validation/test chọn từ dữ liệu thật đã duyệt nghĩa/group/quyền và đủ điều kiện sử dụng. Giữ snapshot/binding và cơ sở duyệt thực tế, không nhận là duyệt người khi không có. Lock600/900 cũ chỉ còn là lịch sử; [lock hiện hành](../../../data/holdout/80k-v4/final-v2/lock.json) đã đủ4000validation/4000test, được kiểm đọc lại checksum/counts/quyền/credit/disjoint. Phải kiểm eligible trước chọn; không suy đủ từ tổng records hoặc kiểm cơ học. Giữ quyền/credit/locator/context/development; test không development. Không đưa nội dung,IDs hoặc ví dụ holdout vào nguồn sinh.

Lock/projection/bằng chứng cũ giữ nguyên bytes. Chọn lock mới từ toàn pool eligible trong phiên riêng bằng seed20261129/eligible-only-v1; không giữ chỗ split cũ, không bỏ cặp đủ điều kiện. Chỉ xác nhận khóa sau khi đối chiếu counts, quyền/credit và hai split không trùng. Chọn, khóa holdout trước sinh train; split là phân bổ số lượng và membership, không trộn dữ liệu để chia ngẫu nhiên lại ở cuối.

Nguồn thật bổ sung được duyệt theo target độc lập: target sai contract giữ nguyên unprocessed, không retry/rebatch hoặc cứu riêng quyết định; có thể tiếp target chưa giao khác. Nguồn vướng parser/mapping/quyền chỉ thử khắc phục tối đa một lần, vẫn không dùng được thì gác và giữ bằng chứng. Phần đạt giữ riêng, không lấy số ứng viên làm clean. Điều kiện zero-progress của cleaner train không gán cho target duyệt còn pending.

## Ba group

| Group | Nội dung |
|---|---|
| general | ngôn ngữ đời thường |
| it_communication | Trao đổi, yêu cầu, phản hồi hoặc thông báo liên quan IT, đủ ngữ cảnh giao tiếp. Chỉ có keyword kỹ thuật chưa đủ. |
| it_technical | Giải thích hoặc hướng dẫn kỹ thuật IT đủ nghĩa; không code/command trơ, nhãn UI rời hoặc fragment phải đoán ngữ cảnh. |

Phần General sinh tiếp ưu tiên bối cảnh Việt Nam, đặc biệt Hà Nội và các địa danh, với chủ đề đời sống đa dạng.

## Tiếp nhận raw

Mỗi batch thuộc một group. Lưu nguyên response và đối chiếu cấu trúc, nhãn, số thực nhận với target được chỉ định; không sửa câu hoặc đệm số lượng. Một batch/file UTF-8 tại data/train/raw/{trial|official}/<group>/<batch_id>.json; lưu và đọc lại đầy đủ trước batch tiếp. File đã có phải khớp nội dung, khác thì dừng. Không đọc lẫn trial và official. Raw được phép trùng nội dung trong/xuyên batch; không loại hoặc viết lại câu ở bộ ghi nguồn vì duplicate. Python cleaner ở bước6–7 mới đối soát exact/holdout/train. File/batch ID đã có khác payload vẫn không được ghi đè.

Raw thủ công đã có được tiếp nhận với nguồn, target và hash local tại intake.json nếu dùng API tiếp nhận, hoặc manifest raw khi đóng gói file đã lưu; không nhận là job sinh được Python pin trước. Raw giữ nguyên, không thêm metadata vào payload. Processing là thao tác riêng; trial ghi kết quả riêng và không cộng vào counts train chính thức. Đường official pin từng file/entry đã chọn, không pin hash toàn intake để chặn các file được chỉ định sau đó. Có thể giao manifest cố định thay danh sách file; kiểm toàn bộ ref/target/count/hash trước ghi processing, không tự thêm file phát sinh. File đã xử lý đổi bytes hoặc binding thì dừng, replay cùng file không cộng lại. Lưu raw qua temp + atomic publish, không để đích dở khi lỗi ghi.

## Python kiểm tra và làm sạch dữ liệu

1. **Tiếp nhận raw:** xác định target từ request/job hoặc hồ sơ tiếp nhận raw thủ công, kiểm binding local; không chọn target theo response hoặc giả lịch sử pin.
2. **Kiểm tra cấu trúc và nhãn group:** batch_id, trường/kiểu dữ liệu, group và số xuất; sai contract thì bỏ toàn batch.
3. **Audit trước làm sạch:** ghi số thực nhận, group và tín hiệu bất thường. Tín hiệu có thể chồng nhau, không là rule loại mới.
4. **Loại lỗi cơ học rõ ràng:** rỗng, control không hợp lệ, ký tự thay thế hoặc literal không xử lý an toàn.
5. **Chuẩn hóa và bảo toàn nội dung kỹ thuật:** NFC ngoài literal; giữ code/command/path/placeholder.
6. **Loại cặp trùng holdout:** so cả EN và VI sau chuẩn hóa; không loại chỉ vì trùng một phía hoặc substring.
7. **Loại cặp trùng train:** trong batch và với accepted-train các batch trước; một cặp tính một lần.
8. **Loại cặp chỉ chứa địa chỉ URL/email:** chỉ khi cả hai vế là địa chỉ trơ khớp mẫu quy định. Không loại câu có nội dung kèm địa chỉ.
9. **Ghi clean và cập nhật số lượng:** accepted, status, counts và audit commit atomic; replay không cộng lại.
10. **Audit sau làm sạch và đối soát số lượng:** số vào, số loại theo nguyên nhân, số giữ và clean lũy kế theo group.

Mỗi cặp loại có một nguyên nhân chính theo thứ tự bước 4 → 6 → 7 → 8. Không loại chỉ vì câu ngắn, VI không dấu, EN=VI, chứa thuật ngữ/code hoặc khác độ dài. Kiểm cơ học không chứng minh chất lượng nghĩa.

## Thống kê và điều kiện dừng

Sau mỗi đợt, ghi số vào, số giữ/loại và số clean lũy kế từng group. Chỉ xử lý file/danh sách đã được chỉ định; không quét hoặc tự chuyển file. Không lấy requested hoặc raw thay số clean. Batch hợp lệ không giữ thêm cặp nào thì dừng; batch lỗi dừng, không retry/fallback. Lỗi quyền/I/O/checkpoint/binding giữ pending và nguyên dữ liệu cần đối chiếu. Giới hạn file/byte chỉ kiểm soát tài nguyên xử lý.

Giữ raw đầu vào, accepted-train và metadata cần thiết; không tạo thêm kho cặp loại. Dọn bản tạm không được làm mất đầu vào hoặc bằng chứng.

## Hoàn thành

Khi chốt/xuất, yêu cầu dữ liệu không rỗng, không pending/stop và kiểm integrity đạt. Finalize đối chiếu raw/clean/counts/audit rồi ghi finalized accepted-train theo số thực tế. Export ghi train/validation/test riêng cùng manifest/hash; validation/test giữ nguyên membership đã khóa. Không trộn pool để chia ngẫu nhiên lại. [Đường file và lệnh](IMPLEMENTATION.md#xử-lý-file-official-và-bàn-giao).

**Nguồn và tạo batch.** AI hỗ trợ tìm và định nghĩa thuật ngữ IT. Python nhận finalized clean train đã pin, chỉ lấy `it_communication`/`it_technical` và chia nguyên cặp thành batch; không dùng General/raw/trial/holdout. Không gom từ, lọc tần suất hoặc giới hạn danh sách ứng viên trước AI. Người dùng gửi batch thủ công lên Codex để đọc câu clean và tạo file glossary theo template; version khớp số thứ tự batch.

**Cấu trúc mục từ.** Mỗi `language + term` có một mục trong batch, không tách nhiều nghĩa. Mỗi mục có `translation` sang ngôn ngữ còn lại (en→vi, vi→en) và hai cụm giải nghĩa EN/VI, mỗi ngôn ngữ tối đa 8 từ/64 ký tự. Các mục không liên kết với nhau. Clean batch/package dùng schema2; translation bắt buộc không rỗng, một dòng và không có khoảng trắng đầu/cuối. Không tự chuyển đổi phiên cũ.

**Nhập và nâng phiên bản.** Mỗi batch hợp lệ kế tiếp tăng một version; chỉ thêm `language + term` mới sau chuẩn hóa, giữ mục cũ. Replay không tăng version; file lỗi không commit.

**Tra cứu sau dịch.** Glossary là package riêng, không đưa vào train teacher. Sau khi model dịch A→B, bộ tra cứu tìm term trong B theo ngôn ngữ đầu ra và lấy translation/hai định nghĩa để đánh dấu hoặc tra cứu; không ép hoặc sửa B.

**Hiện trạng và vai trò từng phase.** Phase 2 tập trung train teacher; Phase 3 đã có matcher Python và lookup trên 60 câu B validation; Phase 4 dự kiến đóng gói package cùng bộ tìm/hiển thị. UI/API/tích hợp Phase 4 chưa triển khai. Gói hiện hành v50/r02 đã nhập 50/240 batch, chưa duyệt nghĩa toàn bộ; khớp span không chứng nhận nghĩa đúng hoặc glossary hoàn tất. Chi tiết tại [GLOSSARY](GLOSSARY.md).

Dataset hoàn tất bàn giao cho Phase 2 khi đã chốt/xuất và kiểm đủ ba split cùng manifest/hash. Glossary là nhánh riêng từ clean train đã chốt, có thể tiếp tục trong khi Phase 2 nghiên cứu/train teacher; không yêu cầu nhập đủ glossary để mở train. Báo riêng hai trạng thái: dataset đã bàn giao; glossary v50/r02 mới50/240batch, còn190batch và chưa duyệt nghĩa toàn bộ. Không gọi toàn bộ Phase 1 đã hoàn tất chỉ vì dataset đã xuất. Điều kiện vận hành/model của Phase 2 vẫn theo tài liệu Phase 2.

Tên script trong README raw đã pin là lịch sử; dùng [hướng dẫn lệnh hiện hành](DATASET_COMMANDS.md). Không chạy lại process/finalize/export để sửa tài liệu hoặc đóng gói phiên.

Bổ sung credit cho membership đã khóa chỉ thay evidence/binding cần thiết trong phiên riêng; giữ nguyên mọi record và split, không chọn lại. Chỉ cập nhật active sau đọc lại checksum/counts/quyền/credit và so sánh membership.
