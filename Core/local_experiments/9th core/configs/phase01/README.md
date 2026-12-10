# Cấu hình Phase 1

[active_glossary.json](active_glossary.json) chọn r02 bằng session/ref/payload SHA256/byte SHA256 và `update_ref` riêng. Reader kiểm source/base/correction đầy đủ; config không tự chứng minh dữ liệu đúng hoặc mở quyền chạy. Hiện nguồn là3.105mục v50/r02, đích cập nhật `data/glossary/dataset_ver_1/updates/r02/` chưa tồn tại. CLI/API nhập dùng binding này, không ghi basev50/correction đã pin; thiếu binding trong phiên có corrections thì dừng. [Rule/reader](../../docs/phase01/current/GLOSSARY.md#reader-và-cập-nhật-sau-bản-sửa).

| File | Nội dung |
|---|---|
| project.toml | Project, đường local, actions và thiết lập nguồn sinh. |
| holdout.json | Pin nguồn, seed và refs lịch sử; không cấp lock hiện hành. |
| active_holdout.json | Trạng thái pending/ready và ref/hash lock hiện hành. |
| policy.json | Metadata policy kế thừa; không là điều kiện số lượng của dữ liệu hiện hành. |
| generation.json | Contract, kích thước request/batch và giới hạn vận hành. |
| processing-files.json | Scope/path và cap4000file/256KiB cho đường official chỉ định thủ công, tách budget sinh cũ. |
| glossary-batches.json | Luồng hiện hành: clean hai group IT → batch thủ công; mặc định200 cặp, trần131072byte, thử tối đa500 cặp, giải nghĩa8từ/64ký tự. Kỳ vọng gpt-6-luna/low, không tự gọi hoặc xác minh model. |
| glossary.json | Config schema3 của luồng gom ứng viên cũ; giữ lịch sử/kiểm hồi quy, không dùng cho clean batch mới. |

## Binding và giới hạn vận hành

- Seed 20261129, eligible-only-v1. Lock600/900 giữ nguyên làm lịch sử, đã bỏ hiệu lực hiện hành. Active hiện ready ở data/holdout/80k-v4/final-v2/lock.json đủ4000/4000; đã chọn mới từ toàn pool eligible, không giữ chỗ split cũ.
- Batch tối đa 50 cặp; request cùng rubric tối đa 16384 byte UTF-8. Run cũ có trần 300 batch/21600 giây hoạt động cộng dồn. Không reset run hoặc coi giới hạn lịch sử là quyền chạy mới.
- technical_retry_budget=0; năm actions=false, dispatch_enabled=false.

Glossary dùng glossary-batches.json: Python chia clean IT thành batch để giao thủ công, mặc định200 cặp và toàn input<=128KiB, không cắt câu hoặc lọc ứng viên. Cho phép thử tới500 cặp trong phiên riêng; đây là lựa chọn khởi đầu, chưa benchmark AI. Mỗi file output có version khớp STT batch. Cap50cặp/16KiB ở phần nguồn sinh raw và budget450batch của luồng glossary cũ không phải cấu hình đóng gói mới; chuẩn bị file không mở AI/job hoặc reset ngân sách cũ. Xem [GLOSSARY](../../docs/phase01/current/GLOSSARY.md#cấu-hình-kỹ-thuật).

null là chưa xác định, không phải số0. Checkpoint/pin cũ giữ nguyên bytes. Đọc [STATUS](../../docs/phase01/current/STATUS.md) để biết dữ liệu thực có; sửa tài liệu không mở action hoặc cấp budget sinh.

## Dataset và binding

Thiết lập nguồn sinh lưu tại project.toml; metadata không tự chứng minh một lần sinh đã chạy. Đường file glossary dùng cùng project action glossary; chỉ đường gọi này cho phép action đó, không tự sửa config hoặc bật bốn action khác/dispatch. Execute cùng train ref/hash/session phải giao rõ; project thật vẫn đóng. Contract finalized-train và lệnh tại [GLOSSARY](../../docs/phase01/current/GLOSSARY.md#giao-nhận-bằng-file).

Contract raw theo [IMPLEMENTATION](../../docs/phase01/current/IMPLEMENTATION.md).

Checkpoint nguồn artifacts/phase01/registry/state.json tại 8th core đã pin revision 666. MASSIVE/SAP dùng data/holdout/use-scope.json; Git có scope/clean/credit riêng dưới data/sources/git-core-vi-s01 và checksum trong holdout.supplements. Không repin hoặc mở rộng quyền theo alias.

Quyền/credit giữ riêng từng nguồn: MASSIVE CC BY 4.0, SAP nghiên cứu phi thương mại CC BY-NC 4.0, Git GPLv2 và credit/header/full license. Không suy một giấy phép chung cho dataset hoặc model.

Ref hợp lệ hoặc đủ trường config không chứng minh đầu vào đủ số lượng hay pipeline hoàn thành. check-config/status chỉ đọc config; không chọn mẫu hoặc sinh dữ liệu. Kết quả thực tế tại [STATUS](../../docs/phase01/current/STATUS.md).

holdout.expansion là thông tin lịch sử của80k-v2: source-review.json và eligibility.json ghi quota_feasible=false, phiên đó không có projection/lock. locked_membership_ref trong holdout.json chỉ là ref lịch sử. active_holdout.json quyết định lock hiện hành; hiện ready trỏ80k-v4/final-v2/lock.json với payload SHA6576e1005dae1283bb7cf9cdb296ea38325eaee54e3ea519ca54991a22f1e692. Nếu pending thì ref/hash null và train bị chặn. Không ghi đè phiên cũ hoặc80k-v1.

supplements có refs/checksums riêng cho Git và ba nguồn accepted mới. Git giữ field group đơn; ManyThings/SUMO dùng groups gồm communication/technical. Các scope chỉ cấp validation/test cho mục đích đã xác minh, credit riêng; không đổi pin checkpoint hoặc scope MASSIVE/SAP ban đầu.

CLI/status tách active binding khỏi historical_expansion; thông số phiên80k-v2 là lịch sử. Cấu hình ready không tự chứng minh checksum dữ liệu; lần khóa thật được kiểm đọc lại riêng tại STATUS.

Sửa credit dùng inputs-final-v2.json có preserved_membership_ref/hash của phiên8000trước; --preserve-membership không mở actions hoặc chọn lại. final-v2 chỉ đổi evidence credit, record/split giữ nguyên.

Sau khi khóa, đường sinh/xử lý train đọc active binding và lock local của9th; source_project/checkpoint của8th chỉ giữ vai trò provenance/lịch sử. Không mở lại reader nguồn8th trong đường train.

Đường file official: processing action độc lập với generation/dispatch; finalize/export thêm export action, các action khác đóng. Script không tự sửa config/action. Settings/path ở processing-files.json pin vào checkpoint, không đổi để reset scope/budget. Dataset ver1 đã finalized/export71791train/4000validation/4000test; settings không đổi để tạo scope mới. Counts theo dữ liệu thực tế; xem [API/lệnh/path](../../docs/phase01/current/IMPLEMENTATION.md#xử-lý-file-official-và-bàn-giao).

Caller có thể chọn manifest raw cố định bằng --manifest thay --file; manifest không là config quyền thực thi. [dataset ver 1](../../data/datasets/dataset_ver_1/README.md) giữ nguyên danh sách raw đã lưu; kết quả clean nằm ở report/state manual-v1, không sửa manifest để thay raw bằng clean. Không đổi processing-files.json, quota, action hoặc dispatch khi đóng gói; API vẫn kiểm execute/action trước đọc manifest/raw để xử lý.
