# Quy tắc công bố 9th core lên GitHub

Theo quyết định chủ dự án ngày06/12/2026, **9th core được phép công bố GitHub chính thức như Student v1**. Giữ nguyên workspace `Core/local_experiments/9th core/`, package core9-phase01 và namespace core9. Không cần xin lại ngoại lệ local-only hoặc giới hạn việc công bố ở `report git`.

Mã nguồn, cấu hình, tài liệu, notebook, test và metadata dự án được phép đưa lên Git trong một yêu cầu stage/commit/push/xuất bản. Yêu cầu chỉ sửa rule không tự là lệnh commit/push; khi chủ dự án yêu cầu xuất bản, thực hiện trong phạm vi đã giao mà không hỏi lại quyền cho9th.

Như cách quản lý Student v1 trong repository, các thư mục dữ liệu và kết quả sinh không tự được công bố. `.gitignore` giữ data/jobs/artifacts/exports/model/checkpoint và cache/log local mặc định, có ngoại lệ08/12/2026 cho22file runtime/báo cáo gọn của run A đã khóa theo [GIT_RUNTIME_FILES.json](phase03/GIT_RUNTIME_FILES.json). Không mở toàn jobs/data; weights A có attributes LFS, không đổi bytes. Trước một lần công bố artifact có phạm vi riêng, xem nội dung, kích thước và quyền phân phối; chỉ thay ignore cho các file đã chọn, không force-add cả thư mục. Quyền công bố project không thay quyền sử dụng/phân phối từng nguồn dữ liệu hoặc model, và không mở holdout test cho development.

Các core local khác, đường dẫn core đặt nhầm ngoài local_experiments và nhánh quản trị vẫn bị bảo vệ. Ngoại lệ báo cáo Markdown trực tiếp của các core khác giữ nguyên điều kiện chủ dự án yêu cầu riêng. Không chuyển nội dung core khác vào9th để vượt ranh giới này.

Khi xuất bản, kiểm `git status`, diff và danh sách file; stage bằng `git add -- <path cụ thể>`. Không dùng `git add .`, `git add -f`, `--no-verify` hoặc tắt/đổi hook để vượt rule. Pre-commit/pre-push cho phép đúng prefix của9th và tiếp tục chặn nội dung local khác, kể cả nội dung bị xóa trong commit về sau.

Đây là quy tắc quyền Git hiện hành, thay các câu local-only/không Git/publish cũ của9th. Dữ liệu, model, checkpoint và bằng chứng cũ giữ nguyên bytes; manifest của các phiên Phase1 là snapshot tại thời điểm đóng gói, không sửa hoặc repin để che thay đổi rule/tài liệu sau đó. Quyền Git không cấp quyền chạy pipeline, AI, GPU, sửa config thực nghiệm hoặc nâng trạng thái hoàn thành.


## Chuyển bộ nghiên cứu cho App Product

9th được công bố chính thức như Student v1, nhưng chưa có xác nhận App Product đã tiếp nhận9th. [Hướng dẫn tiếp nhận](phase03/TIEP_NHAN_APP_PRODUCT.md) phân biệt source/docs với bộ runtime và hồ sơ được chọn. Model A, bundle và manifest đã được chọn trong ngoại lệ22file và weights được đánh dấu LFS. Chúng chưa track/push, nên clone trạng thái Git hiện tại chưa mang đủ; [chuẩn bị runtime Git](phase03/GIT_RUNTIME.md) ghi điều kiện publication/LFS và phạm vi hồ sơ còn local. portable=false của manifest giữ nguyên dù sau này file được đưa lên Git.

Trong một yêu cầu xuất bản/chuyển artifact riêng, chọn rõ danh sách file và kiểm nội dung, kích thước, quyền phân phối. Có thể công bố file được chọn với cơ chế phù hợp file lớn (LFS nếu được thiết lập), hoặc source/docs qua Git và file thật qua release/kho artifact/kênh nội bộ được chọn kèm inventory/hash. Không mặc định LFS/release/remote hoặc kênh gửi đã tồn tại. Nếu chọn Git thì chỉnh ignore đúng file đã chọn theo rule, không force-add hoặc bỏ guard; không nhận một pointer LFS hay link local là đã giao weights. Giữ manifest cũ nguyên bytes và cung cấp bố trí bản sao riêng nếu cần, không repin để che thay đổi đường.

Lượt tài liệu trước chưa đổi ignore. Theo chỉ định tiếp08/12, đã sửa .gitignore/.gitattributes có phạm vi để chuẩn bị bộ runtime22file; chưa stage/commit/push, đóng gói/upload hoặc gửi artifact. Quyền công bố project đã có; đây là phân biệt giữa quyền đó với một thao tác xuất bản/chuyển giao thực tế.
