# Tra nhanh hồ sơ bàn giao

[Tra thuật ngữ](THUAT_NGU.md) · [Notebook bản đọc](../../notebooks/ban_doc_20261209/README.md).

Mốc đối chiếu: 08/12/2026. Trang này dẫn hồ sơ, không phát hành model mới hoặc thay manifest đã khóa.

| Nguồn | Manifest chính thức | Byte SHA256 |
|---|---|---|
| Teacher Phase 2 → Phase 3 | [phase03-handoff.json](../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json) | `aa2421ce5a285610b651a18c95a83cc31f7712f1291516b992459ed817afb2f0` |
| A10/10 Phase 3 → bước tích hợp | [phase04-handoff.json](../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json) | `88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2` |

Byte hash là mã kiểm tra toàn bộ bytes của file. `content_sha256` là mã kiểm tra phần dữ liệu bên trong theo quy tắc chuẩn hóa; không dùng hai giá trị thay nhau.

## Cần giữ những gì?

Teacher ORIGINAL có weights/tokenizer đầy đủ, không cần nạp adapter LoRA rời. Nhưng chép riêng thư mục model hoặc handoff không có nghĩa đã chép đủ hồ sơ nguồn và mọi file được tham chiếu. [COMPLETION Phase 2](../phase02/current/COMPLETION.md) giải thích ref tính từ run root và ref tính từ project root.

Đầu ra Phase 3 gồm candidate A10/10, glossary/bundle đã chọn, freeze, test/report/predictions/comparison, quyết định, handoff và chuỗi nguồn/config/protocol tương ứng. `portable=false` ghi gói còn phụ thuộc cây project/môi trường local. [Hướng dẫn App Product đầy đủ](../phase03/TIEP_NHAN_APP_PRODUCT.md) có danh sách nhận, runtime, hợp đồng dịch/lookup và checklist.

## Đã làm và còn thiếu

- Đã bàn giao local kết quả nghiên cứu A10/10, giữ hạn chế chất lượng và glossary tạm; [COMPLETION Phase 3](../phase03/current/COMPLETION.md).
- Chưa có xác nhận App Product tiếp nhận đủ 9th; UI/API/Phase 4 chưa triển khai.
- Đã có quyền GitHub và chuẩn bị danh sách 22 file runtime/LFS; chưa stage/commit/push/upload. [GIT_RUNTIME](../phase03/GIT_RUNTIME.md).
- Chưa có bản byte khớp của một số tài liệu thuộc manifest cũ trong phạm vi tìm đã ghi. [Giới hạn lịch sử](../phase03/LICH_SU_PIN_TAI_LIEU.md) không được hiểu thành model hiện hành mất file hoặc provenance đã khôi phục đủ.

Source hiện hành đã được sửa guard sau thực nghiệm. Dùng lệnh recheck CPU/file và external handoff pin theo [IMPLEMENTATION Phase 3](../phase03/current/IMPLEMENTATION.md#kiểm-và-giới-hạn); không repin freeze theo source mới hoặc resume run đã khóa để làm hồ sơ khớp.
