# 9th core

**Bộ trình bày 09/12/2026:** [18 notebook đủ ba phase](notebooks/ban_doc_20261209/README.md) · [sơ đồ A4 đồng bộ](docs/trinh_bay/dong_bo_09_20261209/README.md) · [18/18 Run All đạt](artifacts/notebooks/review-three-phases-20261209-001/README.md).

9th core nghiên cứu dịch hai chiều Anh–Việt: chuẩn bị dữ liệu, huấn luyện teacher EnViT5 bằng LoRA, rồi tạo model A10/10 bằng cách giảm số block và kế thừa trọng số. Glossary là bộ thuật ngữ tra riêng trên bản dịch, không tham gia huấn luyện hoặc sửa câu dịch.

**Bắt đầu tại [hướng dẫn trình bày và tra cứu](docs/TRINH_BAY_DU_AN.md).** Trang này nối mục tiêu → đầu vào → xử lý → kết quả → bằng chứng. [Sơ đồ A4 hiện hành](docs/trinh_bay/README.md) gồm tổng quan và từng phase; [notebook](notebooks/README.md) dùng để xem bảng chi tiết.

## Hiện trạng

Mốc đối chiếu: 08/12/2026.

| Phần | Kết quả hiện có | Đọc chi tiết |
|---|---|---|
| Phase 1: dataset | 71.791 cặp train, 4.000 validation, 4.000 test; đã bàn giao | [Luồng và bằng chứng](docs/trinh_bay/PHASE01.md) |
| Phase 1: glossary | v50/r02, 3.105 mục, 50/240 batch; còn tạm, chưa duyệt nghĩa toàn bộ | [Quy trình glossary](docs/phase01/current/GLOSSARY.md) |
| Phase 2 | Teacher merged ORIGINAL đã khóa, test và bàn giao; metric tổng thấp hơn model gốc | [Kết quả và manifest](docs/phase02/current/COMPLETION.md) |
| Phase 3 | A10/10 đã tạo, kiểm, đánh giá và bàn giao local; có hạn chế chất lượng | [Kết quả và manifest](docs/phase03/current/COMPLETION.md) |
| Tích hợp ứng dụng | Chưa có xác nhận App Product tiếp nhận; UI/API/Phase 4 chưa triển khai | [Tiếp nhận](docs/trinh_bay/BAN_GIAO.md) |

ORIGINAL là teacher EnViT5 đã fine-tune bằng LoRA, sau đó gộp adapter vào trọng số nền và xuất snapshot đầy đủ. Nạp đúng snapshot không cần adapter rời. Merge A của Phase 2 là nhánh thử cách gộp; A10/10 của Phase 3 là model giảm block và chép trọng số từ merged ORIGINAL. Hai tên A chỉ hai việc khác nhau.

## Dataset

Train bắt đầu từ 72.000 cặp raw, tức dữ liệu chưa làm sạch, thuộc ba nhóm `general`, `it_communication`, `it_technical`. Python loại 209 cặp trùng train, còn 71.791 cặp clean. [Manifest raw](data/datasets/dataset_ver_1/manifest.json), [báo cáo xử lý](data/train/processed/official/manual-v1/report.json), [manifest ba tập](exports/phase01/manual-v1/manifest.json).

Validation dùng để đánh giá và lựa chọn trong quá trình phát triển; test dùng để đánh giá sau khi khóa. Hai tập này lấy từ dữ liệu thật đã duyệt nguồn/quyền và được khóa trước khi sinh train, mỗi tập 4.000 cặp. Giữ nguyên một membership cho cả hai hướng dịch, không chia lại ở cuối. [Lock hiện hành](data/holdout/80k-v4/final-v2/lock.json), [16 nguồn đã góp dữ liệu](data/README.md#dataset-thực-sự-góp-vào-8000-cặp-thật).

AI được dùng để sinh raw train và hỗ trợ xây glossary theo batch. Xem [nguồn dữ liệu và phạm vi hỗ trợ](docs/AI_VA_NGUON_GOC.md).

Glossary v50/r02 được tra trên câu B sau dịch. Matcher Python đã có và đã tra 60 câu B ở Phase 3; khớp thuật ngữ không chứng minh nghĩa đúng ngữ cảnh. [Binding hiện hành](configs/phase01/active_glossary.json), [package r02](data/glossary/dataset_ver_1/corrections/r02/package.json), [kết quả sửa v50](artifacts/phase01/glossary/fix-v50-r01/RESOLUTIONS.md).

## Tài liệu và kiểm thử

- [Tra cứu khi trình bày](docs/TRINH_BAY_DU_AN.md): thuật ngữ, câu hỏi và nơi tìm chi tiết.
- [Phase 1](docs/phase01/INDEX.md), [Phase 2](docs/phase02/README.md), [Phase 3](docs/phase03/README.md): mục lục hiện hành.
- [Cấu trúc và API](docs/STRUCTURE.md), [cấu hình Phase 1](configs/phase01/README.md), [kiểm thử](tests/README.md).
- [Gói Phase 1 theo mốc](exports/phase01/session-20261206-v2/README.md): refs/hash local, không phải gói tự chứa. Các file đã pin giữ nguyên; phần diễn giải mới nằm ngoài hồ sơ cũ.

Từ root project, dùng interpreter đã pin và runner CPU có guard CUDA, không chấp nhận skip hoặc suite rỗng:

```powershell
& 'C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe' -B scripts/checks/run_cpu_tests.py --phase all
```

Lệnh này kiểm fixture CPU/offline, không thay kết quả model thật. Hướng dẫn CMD của Phase 2/3 là quy trình đã dùng, không yêu cầu chạy lại các mốc đã hoàn tất.

9th core được phép công bố GitHub như Student v1 tại đường dẫn hiện tại; quyền này không có nghĩa đã commit/push. [Quy tắc GitHub](docs/GITHUB.md) và [22 file runtime đã chọn](docs/phase03/GIT_RUNTIME.md) nêu phạm vi, LFS và trạng thái chưa công bố. Dữ liệu sinh, jobs, model/checkpoint, cache và output khác vẫn được ignore theo quy tắc.
