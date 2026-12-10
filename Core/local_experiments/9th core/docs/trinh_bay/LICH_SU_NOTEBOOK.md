# Vị trí lưu notebook lịch sử

**Bộ trình bày hiện hành:** [folder 09 đủ ba phase](../../notebooks/ban_doc_20261209/README.md), [18/18 Run All trên bản sao riêng](../../artifacts/notebooks/review-three-phases-20261209-001/README.md). Các ghi nhận về bộ 08 và 37 bản sao bên dưới giữ đúng mốc, không thay thế hồ sơ bộ 09.

Ngày 08/12/2026, theo yêu cầu chủ dự án, `notebooks/phase01/lam_sach.ipynb` đã được xóa khỏi thư mục notebook. Không thay bằng một file khác cùng đường dẫn hoặc sửa manifest/tham chiếu bằng chứng cũ.

[18 notebook bản đọc](../../notebooks/ban_doc_20261208/README.md) được tạo ngày 08/12 bằng cách sao mã/output/metadata từ nguồn và viết lại phần giải thích; lần tạo này không chạy kernel. Ngày 08–09/12, 19 nguồn (gồm tổng hợp Phase 2 số 07) và 18 bản đọc đã Run All trên [37 bản sao thực thi mới](../../artifacts/notebooks/runall-20261208-001/README.md), không ghi đè bộ nguồn/bản đọc. [Chú giải hiện hành](NOTEBOOK.md) ghi riêng trạng thái output/counter nguồn và bốn thay đổi đã quan sát trước khi tiếp tục; không nhận mọi file gốc giữ nguyên bytes hoặc suy Run All chỉ từ counter.

## Bản lưu đối chiếu local

- Bản nguyên byte theo pin lịch sử: `artifacts/editorial-terms-20261208-001/pinned-history/notebooks/phase01/lam_sach.ipynb`; SHA256 `fcc348ef6bf8c11888fe11bbac3bfd32a42943b3121c105dbce8487c84e0cb21`.
- Bản ngay trước lúc xóa: `artifacts/editorial-terms-20261208-001/before/notebooks/phase01/lam_sach.ipynb`; SHA256 `483ef681f2d0277eb38c0d44b7e248488b8fac7b4fbfc551228e3db456ff7304`.

Các bản lưu nằm trong artifacts local, không mặc định có trong clone. Hai bản được ghi riêng vì file đã được ứng dụng lưu lại trước lúc xóa; không gọi chúng là cùng một phiên bytes.

README notebook Phase1 và một số nhật ký/manifest cũ vẫn nhắc đường dẫn trước khi xóa. Đó là tham chiếu lịch sử; dùng vị trí lưu trên để đối chiếu, không hiểu là file hiện còn trong thư mục notebook. Các hồ sơ cũ giữ nguyên bytes và không repin.

Ba manifest phiên Phase1 vẫn tham chiếu đường notebook cũ. Chúng giữ nguyên bytes/pin, không tự chuyển sang đường lưu mới; kiểm cả gói lịch sử theo đường cũ sẽ cần đối chiếu bản lưu nguyên byte, không được báo đã khớp chỉ vì file archive tồn tại.
