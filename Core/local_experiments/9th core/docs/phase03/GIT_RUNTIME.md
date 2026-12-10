# Bộ runtime Phase3 được chuẩn bị cho Git

Ngày 08/12/2026. Theo yêu cầu sửa việc clone chưa có artifact, `.gitignore` đã có ngoại lệ cho **22file của đúng run a10-10-20261207-001**; [GIT_RUNTIME_FILES.json](GIT_RUNTIME_FILES.json) là danh sách ref/bytes/SHA256/mode. Đây là metadata lựa chọn mới, không thay/repin manifest Phase3 đã khóa.

Gồm 8 file candidate (7payload + manifest), bundle/report lookup, handoff/decision, freeze/review decision, verification, report/comparison validation-test, hai benchmark report và audit đăng ký sửa loader. Source/docs/config đã có quy tắc công bố riêng. Model/glossary không chép lại hoặc thay bytes; giữ nguyên layout mà manifest dùng.

Weights547.073.016byte được đánh dấu LFS trong `.gitattributes`; các file còn lại dùng Git thông thường. Máy hiện có git-lfs3.7.1 và filter clean/process đã cấu hình. Đây chưa phải bằng chứng model đã upload hoặc clone bên nhận đã tải được weights thật.

Không mở toàn jobs/data: train/test corpus, predictions JSONL, review source/reference60mẫu, teacher weights/chuỗi nguồn và checkpoint/cache/log vẫn ignore. Bộ này đủ thành phần runtime A/tokenizer/lookup để bên app chuẩn bị tích hợp, **không là toàn bộ closure hồ sơ để mọi CLI kiểm teacher/đánh giá chạy độc lập**. Cây hồ sơ đầy đủ giữ local/được chuyển riêng nếu cần theo [tiếp nhận App Product](TIEP_NHAN_APP_PRODUCT.md). `portable=false` của manifest cũ giữ nguyên, môi trường bên nhận chưa được kiểm ở đây.

## Kết quả kiểm chuẩn bị

22 đường được chọn không bị ignore; 7 đường đối chứng ngoài phạm vi vẫn bị ignore. Attributes của weights là filter/diff/merge=lfs, text=unset. Git ls-files của 22 đường hiện rỗng: **chưa stage/commit/push hoặc tải LFS objects**. Clone trạng thái Git hiện tại vẫn chưa có các file chưa công bố; sau một lần publication đầy đủ và kiểm LFS, clone mới có bộ runtime đã chọn.

## Quyền công bố và lần publication thực tế

Quyền công bố9th chính thức như Studentv1 đã có, không cần xin lại ngoại lệ local-only. “Chưa stage/commit/push” là trạng thái công việc, không phải lệnh cấm Git hoặc thu hồi quyền. Rà/sửa chuẩn bị Git trong lượt này không tự xác nhận thao tác xuất bản đã diễn ra. [Quy tắc hiện hành](../GITHUB.md).

Trước publication thực tế, kiểm nội dung/quyền phân phối/file lớn theo rule, chỉ stage đúng path đã chọn cùng source/docs/config trong scope được giao; không add toàn jobs/data, force-add hoặc bỏ guard. Không coi22file là đã được bên app nhận nếu chưa publication/tải file và đối soát hash.

Repository dùng core.hooksPath=Core/local_experiments/_git_protection/hooks; pre-push hiện gọi guard bảo vệ local, không phải hook pre-push mặc định của LFS. Giữ hook này nguyên bytes; không dùng git-lfs install --force để ghi đè. Lần publication phải xử lý upload/đối soát LFS qua luồng không bỏ guard (ví dụ bước LFS upload riêng được kiểm trong phạm vi lần xuất bản), rồi mới nhận push/clone là đủ weights. Chưa chạy bước upload trong lượt này.

10tham chiếu tài liệu lịch sử không chặn runtime hiện hành; [giải thích theo file/phiên](LICH_SU_PIN_TAI_LIEU.md). Không dùng export cũ để chứng minh bản tài liệu mới khớp pin cũ.

[Bằng chứng chuẩn bị](../../artifacts/phase03/git-runtime-preparation-20261208-001/README.md).
