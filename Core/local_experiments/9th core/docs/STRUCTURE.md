# Cấu trúc dự án theo phase

**Trình bày hiện hành 09/12:** [18 notebook bộ 09](../notebooks/ban_doc_20261209/README.md) · [18/18 Run All đạt](../artifacts/notebooks/review-three-phases-20261209-001/README.md) · [sơ đồ A4 đồng bộ](trinh_bay/README.md). Các bảng nguồn/bản 08 dưới đây là tra cứu theo mốc, không phải danh sách notebook của bộ 09.

**Ghi nhận theo mốc 08/12/2026:** khi đó dùng [bộ notebook bản đọc](../notebooks/ban_doc_20261208/README.md). Notebook lịch sử `notebooks/phase01/lam_sach.ipynb` đã được xóa khỏi thư mục làm việc theo yêu cầu; [ghi nhận vị trí lưu](trinh_bay/LICH_SU_NOTEBOOK.md) giải thích các đường dẫn cũ trong bảng lịch sử bên dưới.

Mỗi loại tài nguyên tách theo phase: docs, src, configs, scripts, notebooks và tests. Tên file không cần lặp tên phase khi folder đã xác định phạm vi. Tên hàm Python giữ API hiện có; tên chức năng trình bày và chú thích dùng tiếng Việt ngắn, đúng việc làm.

| Phần | Phase 1 — chuẩn bị dữ liệu | Phase 2 — teacher |
|---|---|---|
| Lý thuyết/quy trình | [WORKFLOW](phase01/current/WORKFLOW.md) | [WORKFLOW](phase02/current/WORKFLOW.md) |
| Thiết kế kỹ thuật | [IMPLEMENTATION](phase01/current/IMPLEMENTATION.md) | [IMPLEMENTATION](phase02/current/IMPLEMENTATION.md) |
| Trạng thái/bằng chứng | [STATUS](phase01/current/STATUS.md) | [STATUS](phase02/current/STATUS.md) |
| Code | src/core9/phase01/ | src/core9/phase02/ |
| Cấu hình | configs/phase01/ | configs/phase02/ |
| Lệnh thực thi | scripts/phase01/ | scripts/phase02/ |
| Notebook | [Sáu notebook 01–06](../notebooks/phase01/README.md) | [Sáu view 01–06](../notebooks/phase02/README.md) và [07: tổng hợp kết quả](../notebooks/phase02/07_tong_hop_ket_qua.ipynb) |
| Kiểm thử | tests/phase01/ | tests/phase02/ |

Phase3 có [lý thuyết và đường chuẩn bị chính thức](phase03/README.md): src/core9/phase03/, tests/phase03/, configs/phase03/, scripts/phase03/ và sáu notebook chỉ đọc notebooks/phase03/. Consumer schema3 đã kiểm nguồn; A thật đã tạo/kiểm/validation/benchmark/lookup, được chọn/freeze/test/handoff local; [COMPLETION](phase03/current/COMPLETION.md) là trạng thái hiện hành. [Các mốc](phase03/current/STAGES.md) và [lệnh CMD](phase03/current/RUN_FROM_CMD.md). [Hướng dẫn tiếp nhận App Product](phase03/TIEP_NHAN_APP_PRODUCT.md) là điểm vào cho bên nhận, không thay xác nhận đã nhận đủ file. Phase4 thuộc bên nhận và chưa triển khai trong [PIPELINE](PIPELINE.md). Trạng thái thực nghiệm Phase2 xem [STATUS Phase2](phase02/current/STATUS.md).

Mục lục hiện hành chung: [Phase1 INDEX](phase01/INDEX.md), [Phase2](phase02/README.md), [Phase3](phase03/README.md). Tên “Phương án nghiên cứu bổ sung” thống nhất cho [Phase1](phase01/PHUONG_AN_NGHIEN_CUU_BO_SUNG.md), [Phase2](phase02/PHUONG_AN_NGHIEN_CUU_BO_SUNG.md), [Phase3](phase03/PHUONG_AN_NGHIEN_CUU_BO_SUNG.md). Phase1 README đã pin giữ nguyên, INDEX mới không thay gói/manifest cũ.

[Phương án nghiên cứu bổ sung Phase2](phase02/PHUONG_AN_NGHIEN_CUU_BO_SUNG.md) tách merge A, base + LoRA không merge và teacher v2.1 khỏi phương án chính. [Đối chiếu merge hiện hành](phase02/current/MERGE_COMPARISON.md) chọn merged original và báo chênh lệch trên validation, không gán đạt/trượt theo exact. Không di chuyển snapshot hoặc evidence đã pin để sắp xếp tài liệu.

[Gói Phase1 phiên hiện tại](../exports/phase01/session-20261206-v2/README.md) là index/manifest tham chiếu local; dữ liệu/code vẫn tại các nhánh phase vốn có. Snapshot và proof notebook06 ở `artifacts/phase01/session-20261204-v1/`, bản06 hiện hành ở đúng đường cũ. Không di chuyển source/data hoặc tạo bản sao corpus để đóng gói.

## Tên chức năng Phase 1

| Chức năng | File/module | Hàm chính | Notebook |
|---|---|---|---|
| Kiểm cơ học, NFC, URL/email | [text_checks.py](../src/core9/phase01/text_checks.py) | `validate_text`, `normalize_text`, `is_bare_url_or_email_pair` | 03 |
| Kiểm contract batch | [processing.py](../src/core9/phase01/processing.py) | `parse_response` | 02–03 |
| Lưu raw / chia bản nháp | [generated_raw.py](../src/core9/phase01/generated_raw.py) | `save_generated_raw`, `save_generated_pairs` | 02 |
| Đóng gói / đọc manifest raw | [raw_manifest.py](../src/core9/phase01/raw_manifest.py) | `package_raw`, `manifest_inputs` | 02 |
| Làm sạch / tạm dừng / trạng thái | [official_files.py](../src/core9/phase01/official_files.py) | `process_official`, `request_pause`, `official_status` | 03 |
| Chốt train | [official_files.py](../src/core9/phase01/official_files.py) | `finalize_official` | 04 |
| Xuất / xem ba split | [official_files.py](../src/core9/phase01/official_files.py) | `export_official`, `read_export_summary` | 05 |
| Chia batch/template glossary | [glossary_batches.py](../src/core9/phase01/glossary_batches.py) | `prepare_clean_batches` | 06 |
| Nhập một batch / dải glossary | [glossary_package.py](../src/core9/phase01/glossary_package.py) | `update_glossary_package`, `update_glossary_range` | 06 (xem) |
| Công bố bản sửa có phạm vi | [glossary_revision.py](../src/core9/phase01/glossary_revision.py) | `publish_revision` | 06 (xem) |
| Đọc glossary hiện hành | [glossary_reader.py](../src/core9/phase01/glossary_reader.py) | `read_glossary` | 06 |
| Xem holdout | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_holdout` | 01 |
| Xem raw | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_raw` | 02 |
| Xem audit | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_audit` | 03 |
| Xem train đã chốt | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_train_da_chot` | 04 |
| Xem split đã xuất | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_split` | 05 |
| Xem batch/gói glossary | [notebook_views.py](../src/core9/phase01/notebook_views.py) | `kiem_batch_glossary`, `kiem_glossary_hien_hanh` | 06 |

Bảng trên trỏ API thực; notebook01–06 chỉ đọc/đối soát, không gọi các writer. Các lệnh dataset.py/raw.py/glossary_*.py nằm trong scripts/phase01/. Tên/khóa kỹ thuật giữ tương thích; finalized-train schema2 tách counts thực tế với planned_counts. Help CLI, docstring và notebook giải thích tiếng Việt. Chỉ thực thi thao tác người dùng chọn, không tự nối process→finalize→export.

## Dữ liệu, thực nghiệm và lịch sử

Dữ liệu đã pin giữ nguyên đường dẫn và bytes; không di chuyển hoặc tạo bản sao chỉ để đổi cấu trúc thư mục. Các nhánh sau thuộc Phase 1:

| Nhánh hiện có | Nội dung/trạng thái |
|---|---|
| data/datasets/dataset_ver_1/ | Manifest/README cố định của1.907file/72.000raw; clean lưu riêng |
| data/train/raw/official/ | Raw gốc theo ba group, không đổi payload |
| data/train/processed/ | official/manual-v1/state.json giữ71.791accepted; report.json và logs kiểm/replay; state đã có finalized, clean report cũ giữ nguyên |
| data/train/finalized/ | manual-v1.json schema2:71.791accepted và counts thực tế |
| data/holdout/80k-v4/final-v2/ | Lock/projection/eligibility hiện hành,4.000validation+4.000test |
| data/sources/ | Nguồn thật, quyền/credit và bằng chứng |
| data/glossary/ | dataset_ver_1/ có240batch/template từ47.978clean IT; đã nhập50batch. Gói hiện hành corrections/r02/package.json có3.105mục, complete=false; basev50 giữ lịch sử |
| data/_thu_nghiem_co_the_xoa/ | Dữ liệu trial/thử cũ, không nhập counts chính thức |
| jobs/phase01/train-run/ | Run zero_progress lịch sử, không reset |
| artifacts/phase01/ | Artifact/bằng chứng Phase 1 |
| exports/phase01/ | manual-v1/ có train71791/validation4000/test4000, audit và manifest đã đọc lại |
| tests/.synthetic_runs/ | Vùng fixture dùng chung cho kiểm từng phase, tách dữ liệu thật |

Các đường processing/finalized/export trên đã tồn tại và được đọc lại. Sáu notebook hiện hành chỉ đọc/đối soát artifact theo từng mốc; không process/finalize/export. Năm actions=false, dispatch=false; glossary v50/r02 đã nhập50/240batch, chưa duyệt nghĩa toàn bộ. Lượt/notebook này không chạy Phase2.

## Tra đường dẫn trước tổ chức lại

Bảng này chỉ dẫn vị trí code/notebook/test mới. Các ref, hash, manifest, package README và bằng chứng dữ liệu lịch sử giữ nguyên; khi gặp đường cũ trong đó, tra bảng thay vì sửa bytes. Không còn dùng tên lệnh cũ để chạy. Vị trí raw/holdout/glossary/run không thay đổi.

| Đường cũ | Đường hiện hành |
|---|---|
| scripts/check_source_review.py | scripts/phase01/sources/check_source_review.py |
| scripts/collect_debian_guide.py | scripts/phase01/sources/collect_debian_guide.py |
| scripts/collect_gnome_po.py | scripts/phase01/sources/collect_gnome_po.py |
| scripts/collect_gnu_po.py | scripts/phase01/sources/collect_gnu_po.py |
| scripts/collect_rights_headers.py | scripts/phase01/sources/collect_rights_headers.py |
| scripts/expand_public_holdout.py | scripts/phase01/sources/expand_public_holdout.py |
| scripts/import_git_communication.py | scripts/phase01/sources/import_git_communication.py |
| scripts/import_remaining_accepted.py | scripts/phase01/sources/import_remaining_accepted.py |
| scripts/phase02.py | scripts/phase02/teacher.py |
| scripts/prepare_glossary_batches.py | scripts/phase01/glossary_prepare.py |
| scripts/process_official.py (tên trong README raw lịch sử) | scripts/phase01/dataset.py — [hướng dẫn hiện hành](phase01/current/DATASET_COMMANDS.md) |
| scripts/process_public_review.py | scripts/phase01/sources/process_public_review.py |
| scripts/process_raw_trial.py | scripts/phase01/trial.py |
| scripts/run_glossary.py | scripts/phase01/legacy_glossary.py |
| scripts/run_train.py | scripts/phase01/legacy_generation.py |
| scripts/save_generated_raw.py | scripts/phase01/raw.py |
| scripts/update_glossary_package.py | scripts/phase01/glossary_update.py |
| tests/phase02_worker.py | tests/phase02/worker.py |
| tests/synthetic_cleaning_demo.py | tests/phase01/demo_cleaning.py |
| tests/synthetic_glossary_demo.py | tests/phase01/demo_glossary.py |
| tests/synthetic_official_demo.py | tests/phase01/demo_dataset.py |
| tests/test_accepted_source.py | tests/phase01/test_accepted_source.py |
| tests/test_generated_raw.py | tests/phase01/test_generated_raw.py |
| tests/test_glossary.py | tests/phase01/test_glossary.py |
| tests/test_glossary_batches.py | tests/phase01/test_glossary_batches.py |
| tests/test_glossary_files.py | tests/phase01/test_glossary_files.py |
| tests/test_glossary_package.py | tests/phase01/test_glossary_package.py |
| tests/test_gnu_source.py | tests/phase01/test_gnu_source.py |
| tests/test_holdout_expansion.py | tests/phase01/test_holdout_expansion.py |
| tests/test_holdout_reader.py | tests/phase01/test_holdout_reader.py |
| tests/test_official_files.py | tests/phase01/test_official_files.py |
| tests/test_phase01.py | tests/phase01/test_pipeline.py |
| tests/test_phase02_runner.py | tests/phase02/test_runner.py |
| tests/test_phase02_scaffold.py | tests/phase02/test_scaffold.py |
| tests/test_public_source.py | tests/phase01/test_public_source.py |
| tests/test_raw_files.py | tests/phase01/test_raw_files.py |
| tests/test_raw_manifest.py | tests/phase01/test_raw_manifest.py |
| tests/test_real_supplement.py | tests/phase01/test_real_supplement.py |
| tests/test_remaining_accepted.py | tests/phase01/test_remaining_accepted.py |
| tests/test_rights_headers.py | tests/phase01/test_rights_headers.py |
| tests/test_source_po.py | tests/phase01/test_source_po.py |
| tests/test_source_review.py | tests/phase01/test_source_review.py |
| tests/test_train_runtime.py | tests/phase01/test_train_runtime.py |
| notebooks/phase01_python_lam_sach.ipynb | notebooks/phase01/lam_sach.ipynb |
| docs/phase02/current/TRAINING_OPERATIONS.md | docs/phase02/current/OPERATIONS.md |
| docs/phase02/current/GLOSSARY_INTEGRATION.md | docs/phase02/current/GLOSSARY.md |

## Notebook nguồn và bộ 08 theo mốc

Nguồn gồm sáu notebook 01–06 ở `notebooks/phase01/`, bảy ở `notebooks/phase02/` (sáu view và notebook tổng hợp 07) và sáu view ở `notebooks/phase03/`: tổng 19 nguồn. Thêm 18 [bản đọc ngày 08/12](../notebooks/ban_doc_20261208/README.md), phạm vi Run All là 37 bản sao thực thi; [hồ sơ 08–09/12](../artifacts/notebooks/runall-20261208-001/README.md) xác nhận đều đạt và dẫn output mới. Notebook tổng hợp 07 đọc report/predictions đã lưu, không phải view thứ bảy của `notebook_views.py`. Các notebook chỉ đọc/kiểm, không gọi writer/pipeline; [chú giải](trinh_bay/NOTEBOOK.md) phân biệt nguồn/bản đọc/bản thực thi. `lam_sach.ipynb` đã xóa khỏi thư mục làm việc; dùng [bản lưu lịch sử](trinh_bay/LICH_SU_NOTEBOOK.md), không phục hồi hoặc sửa manifest cũ để làm đường dẫn khớp.

## Sơ đồ Phase 1 theo mốc trước bộ 09

- Trình bày khái quát: [Mermaid v4](phase01/nháp/so_do_quy_trinh_khai_quat_v4.md) · [PDF v4](phase01/nháp/so_do_quy_trinh_khai_quat_v4.pdf).
- Chi tiết10bước: [Mermaid](phase01/nháp/so_do_quy_trinh.md) · [PDF](phase01/nháp/so_do_quy_trinh.pdf).
- Các bản khái quát không hậu tố, v2 và v3 là lịch sử, giữ nguyên file. Sơ đồ mô tả phương pháp; số thực và tiến độ đọc STATUS/GLOSSARY.
