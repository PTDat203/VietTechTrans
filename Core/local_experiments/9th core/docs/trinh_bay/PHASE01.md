# Phase 1: từ dữ liệu nguồn đến dataset và glossary

**Sơ đồ Phase 1 chính:** [PNG đầy đủ sáu mốc và 10 bước](../phase01/so_do_phase01.png) · [PDF một trang A4](../phase01/so_do_phase01.pdf). Các phiên bản Phase 1 cũ nằm trong `docs/phase01/nháp/`.

**Đối chiếu bộ 09/12:** [sáu notebook Phase 1](../../notebooks/ban_doc_20261209/phase01/README.md), [sơ đồ A4 đồng bộ](README.md). Bản 08 và các file theo mốc vẫn giữ nguyên.

[Tra thuật ngữ](THUAT_NGU.md) · [Notebook bản đọc](../../notebooks/ban_doc_20261209/README.md).

[Tra cứu chung](../TRINH_BAY_DU_AN.md) · [Ba sơ đồ A4 chính](README.md) · [Notebook 01–06](NOTEBOOK.md)

## Mục tiêu và đầu vào

Tạo dataset Anh–Việt hai hướng, giữ riêng tập phát triển và tập test. Xây glossary IT từ clean train ở nhánh độc lập, không chờ glossary hoàn tất mới bàn giao dataset.

Đầu vào gồm validation/test thật đã khóa 4.000 cặp mỗi tập và manifest 72.000 cặp raw train trong 1.907 file. Raw được sinh theo ba nhóm; validation/test được khóa trước đó, không đưa vào nguồn sinh. [Nguồn/quyền](../../data/README.md), [lock](../../data/holdout/80k-v4/final-v2/lock.json), [manifest raw](../../data/datasets/dataset_ver_1/manifest.json).

## Cách xử lý

Python xử lý đúng file/manifest được chỉ định, không sửa câu hoặc dịch lại. Quy trình giữ 10 bước:

1. Tiếp nhận raw và kiểm nguồn/target/binding.
2. Kiểm cấu trúc, nhãn nhóm và số lượng; sai cấu trúc bắt buộc thì dừng batch.
3. Ghi audit trước làm sạch, tức thống kê/tín hiệu để đối chiếu.
4. Loại lỗi cơ học rõ ràng như rỗng hoặc ký tự không hợp lệ.
5. Chuẩn hóa NFC ngoài literal; giữ code, lệnh, đường dẫn và placeholder.
6. Loại cặp trùng holdout sau chuẩn hóa cả EN và VI.
7. Loại cặp trùng train trong batch hoặc với phần đã nhận.
8. Loại cặp chỉ gồm URL/email trơ ở cả hai vế theo mẫu quy định.
9. Ghi clean và cập nhật số lượng nhất quán; đọc lại không cộng trùng.
10. Audit sau làm sạch và đối soát số vào/loại/giữ theo nhóm.

Sau đó chốt train khi không còn pending/stop và kiểm toàn vẹn đạt. Xuất train từ clean đã chốt, validation/test từ lock; không trộn nguồn dữ liệu để chia lại. [Quy tắc đầy đủ](../phase01/current/WORKFLOW.md), [mã và CLI](../phase01/current/IMPLEMENTATION.md), [lệnh dataset](../phase01/current/DATASET_COMMANDS.md).

## Kết quả và nơi kiểm

| Kết quả | Giá trị | Bằng chứng |
|---|---|---|
| Raw → clean | 72.000 → 71.791; loại 209 cặp trùng train | [Report xử lý](../../data/train/processed/official/manual-v1/report.json) |
| Dataset xuất | 71.791 train / 4.000 validation / 4.000 test | [Manifest xuất](../../exports/phase01/manual-v1/manifest.json) |
| Tính tách biệt | 79.791 ID/cặp chuẩn hóa duy nhất; không chồng lặp giữa các tập | [Đối chiếu chỉ đọc](../../artifacts/audit-phase01-03-20261208-005/actual-consistency.json) |
| Glossary đang dùng | v50/r02, 3.105 mục; 50/240 batch, complete=false | [Binding](../../configs/phase01/active_glossary.json), [package](../../data/glossary/dataset_ver_1/corrections/r02/package.json) |

Dataset đã bàn giao. Glossary còn 190 batch và chưa duyệt nghĩa toàn bộ; không gọi toàn bộ Phase 1 hoàn tất chỉ vì đã xuất dataset. Hai nhóm IT cung cấp 47.978 cặp clean để chuẩn bị 240 batch glossary. Python chia nguyên cặp, người dùng gửi batch để tìm/định nghĩa thuật ngữ, rồi nhập/kiểm gói theo thứ tự. [Chi tiết glossary](../phase01/current/GLOSSARY.md), [ghi nhận nguồn AI](../AI_VA_NGUON_GOC.md).

Glossary dùng sau dịch: model tạo B, matcher tìm thuật ngữ trên B để tra translation/định nghĩa, không sửa B. Matcher và lookup đã có ở Phase 3; UI/API/Phase 4 chưa triển khai. Khớp chữ không chứng minh nghĩa đúng ngữ cảnh.

## Khi cần giải thích sâu hơn

[STATUS](../phase01/current/STATUS.md) giữ mốc/bằng chứng; [STRUCTURE](../STRUCTURE.md) tra API; [gói phiên 06/12-v2](../../exports/phase01/session-20261206-v2/README.md) giữ refs/hash local. README và notebook đã pin vẫn giữ bytes; dùng trang này để đọc hiện trạng, không repin gói cũ hoặc chạy lại cleaner/export để sửa lời văn.
