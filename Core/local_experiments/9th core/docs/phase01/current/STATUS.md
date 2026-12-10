# Trạng thái Phase 1 — cập nhật08/12/2026

Rà soát chung08/12: đã sửa lời mô tả matcher ở WORKFLOW/GLOSSARY. Matcher Python và lookup60B đã có ở Phase3; UI/API/Phase4 chưa triển khai. Dataset và glossary v50/r02 giữ nguyên, không chạy lại cleaner/export hoặc nhập batch mới. Source/docs trước sửa và log kiểm mới giữ riêng ở [reconciliation chung](../../../artifacts/reconciliation-phase01-03-20261208-001/). Gói06/12-v2 là snapshot tham chiếu theo mốc; không repin manifest cũ theo tài liệu hiện hành.

Kiểm cuối chung:615tests đạt910,583giây, không skip/error/failure,0CUDA init attempts và CUDA chưa khởi tạo. Dataset79.791cặp và bàn giao hai phase sau được kiểm lại bằng CPU/file. [Kết quả và bảo toàn](../../../artifacts/reconciliation-phase01-03-20261208-001/verification.json) tách lượt kiểm mới khỏi bằng chứng đã khóa.

## Phiên tài liệu hiện hành

Dataset ver1 đã bàn giao:71.791train+4.000validation+4.000test=79.791cặp, cùng membership hai hướng. Đây là đầu vào dataset cho Phase2; không chia lại hoặc chạy lại cleaner/export. Glossary qua active_glossary.json là v50/r02,3.105mục(1.687EN/1.418VI),50/240batch, còn190batch, complete=false và chưa duyệt nghĩa toàn bộ. Glossary tiếp tục riêng, không là điều kiện mở train teacher; không gọi toàn bộ Phase1 hoàn tất khi glossary còn dở.

[Gói06/12-v2](../../../exports/phase01/session-20261206-v2/README.md) pin hiện trạng sau sửa mâu thuẫn; gói04/12 và06/12-v1 giữ làm lịch sử. Trước lượt sửa này, gói06/12-v1 có4dependency tài liệu khác pin: AGENTS.md, README.md, docs/PIPELINE.md, docs/STRUCTURE.md. Đây không là phát hiện dữ liệu/code Phase1 đổi; không repin manifest hoặc sửa proof cũ. [Preflight/snapshot13file](../../../artifacts/phase01/session-20261206-v2/preflight.json) ghi trạng thái trước sửa.

[WORKFLOW](WORKFLOW.md) phân biệt dataset bàn giao với glossary đang tiếp tục. [DATASET_COMMANDS](DATASET_COMMANDS.md) chỉ rõ entry point scripts/phase01/dataset.py thay tên lịch sử process_official.py trong README raw; README raw và bằng chứng nguồn giữ nguyên. [Bảng API](../../STRUCTURE.md#tên-chức-năng-phase-1), [notebook/sơ đồ](../README.md#chọn-sơ-đồ-để-trình-bày) giữ nội dung thực thi cũ.

Lượt này chỉ sửa tài liệu/mục lục và tạo phiên tham chiếu mới. Không chạy kernel, pipeline, AI hoặc GPU; không nhập batch51, không sửa code/config hoặc trạng thái Phase2. Năm actions=false, dispatch=false. [Kiểm lại trước đóng gói](../../../artifacts/phase01/session-20261206-v2/verification.json) và [đọc lại sau đóng gói](../../../artifacts/phase01/session-20261206-v2/package-readback.json) ghi kết quả thực của lượt này; không nhận là kiểm nghĩa toàn bộ hay hoàn tất glossary.

## Lịch sử các mốc trước

Các mục dưới đây giữ nội dung theo thời điểm ghi nhận; câu “chưa chạy/chưa có” trong mốc cũ không thay trạng thái hiện hành ở trên. Bằng chứng và dữ liệu lịch sử không bị sửa hoặc chạy lại.

### Phiên tài liệu06/12-v1 — lịch sử

Dataset ver1 đã chốt/xuất71.791train+4.000validation+4.000test=79.791cặp, cùng membership hai hướng. Glossary hiện hành lấy qua active_glossary.json: v50/r02 có3.105mục(1.687EN/1.418VI), đã nhập50/240batch, còn190batch, complete=false; chưa duyệt nghĩa toàn bộ. Basev50 và mọi response/phiên sửa cũ giữ lịch sử, không nhận là source hiện hành.

[Gói06/12](../../../exports/phase01/session-20261206-v1/README.md) là index/manifest tham chiếu local, cần project và môi trường hiện có. [Bảng tra API](../../STRUCTURE.md#tên-chức-năng-phase-1), [mục lục sáu notebook và sơ đồ](../README.md#chọn-sơ-đồ-để-trình-bày). Sơ đồ khái quát dùngv4; bản chi tiết giữ đủ10bước. Các PDF và toàn notebook/output giữ nguyên, không chạy/vẽ lại trong lượt này.

Đã snapshot14file trước sửa tại [mapping/hash](../../../artifacts/phase01/session-20261206-v1/history/snapshots.json). Gói04/12 không đổi: chỉ AGENTS.md và README.md đã khác pin từ trước lượt này; đây là drift tài liệu, không phải dữ liệu/code bị đổi. Snapshot mới giữ bytes hiện có trước sửa, không giả là bytes04/12. [Preflight](../../../artifacts/phase01/session-20261206-v1/preflight.json), [kiểm parse/AST/link và bảo toàn](../../../artifacts/phase01/session-20261206-v1/verification.json).

Chỉ đồng bộ docs/mục lục và ba docstring; không đổi logic/API/schema/config/model. Không chạy suite/kernel/pipeline, không nhập hoặc sinh batch51. Năm actions=false, dispatch=false; không writer hoặc updates/r02. Lượt/notebook này không chạy Phase2. Gói cần kiểm độc lập; kết luận sau đóng gói ghi riêng, không sửa manifest/dependencies để thêm PASS.

### Gói phiên hiện tại và notebook06

[Phiên Phase1 hiện tại](../../../exports/phase01/session-20261204-v1/README.md) là manifest/index tham chiếu local: dataset đã xuất71.791train+4.000validation+4.000test và glossary v50/r02 đang có3.105mục,50/240batch,complete=false. Không coi gói phiên là hoàn tất190batch còn lại hoặc duyệt nghĩa toàn bộ.

Notebook06 mới đã chạy thật7ô code trong kernel Python3/Anaconda mới,63,972giây,0error. Bảng prepared/source hiện hành/EN–VI/khóa loại/định nghĩa sửa/ref-hash lấy từ helper và reader, không điền tay. [Execution](../../../artifacts/phase01/session-20261204-v1/notebook-execution.json), [snapshot06trước sửa và metadata/proof gốc](../../../artifacts/phase01/session-20261204-v1/history/notebook-before.json). Notebook01–05 và lam_sach không đổi hoặc chạy lại kernel thật.

54tests liên quan đạt, gồm fixture notebook hiện hành và ca binding mặc định chỉ chọn đúng session. P2 chọn nhầm binding của phiên khác đã sửa nhỏ trong cùng `_update_context`, không mở kiến trúc đa phiên hoặc vận hành thêm glossary. [Log](../../../artifacts/phase01/session-20261204-v1/tests.txt).2.700pin bảo vệ trước lượt giữ nguyên, gồm snapshot byte gốc06; current06 là thay đổi được giao. Năm actions=false/dispatch=false, không.writer/updates51. Lượt đóng gói không gọi model hoặc chạy/đọc mutable Phase2. Gói chỉ dùng cùng project và môi trường local, không là bản tự chứa mang máy khác. Đang chờ kiểm độc lập gói phiên hiện tại.

### Mốc reader và cập nhật glossary sau r02

Đã nối [binding hiện hành](../../../configs/phase01/active_glossary.json) với reader và luồng cập nhật. Reader đọc bản v50/r02 đã kiểm:3.105mục/4khóa bị chặn, version50/complete=false. Nhánh cập nhật sau này giữ hai định nghĩa sửa, chặn bốn khóa remove và giữ-first các mục khác; output sẽ ở `data/glossary/dataset_ver_1/updates/r02/`, hiện chưa tạo. Không nhập hoặc sinh batch51 thật.

44tests liên quan đạt tại mốc này (14reader/update,23package,7revision); đã kiểm thêm reader thật chỉ đọc, với writer/commit/mkdir bị chặn, không mở inbox/Phase2. [Log](../../../artifacts/phase01/glossary/reader-r02-v1/tests-002.txt), [đọc lại](../../../artifacts/phase01/glossary/reader-r02-v1/readback.json).2.696pin dữ liệu/bản sửa/proof cũ nguyên. Kiểm độc lập đã đối chiếu r02/cơ học, đồng thời nêu P2 chọn binding khác session; ca này được sửa và kiểm ở lượt đóng gói trên, không thay artifact nguồn.

### Bản sửa glossary v50/r02

Đã xử lý đúng5ghi nhận và10mục EN/VI liên quan bằng nguồn Luna/Low: sửa2định nghĩa Việt về yêu cầu cấp quyền, loại4mục ngoài IT (hai cặp EN/VI), giữ4mục còn đúng theo ngữ cảnh. [Bản sửa riêng](../../../data/glossary/dataset_ver_1/corrections/r02/package.json) có3.105mục (1.687EN/1.418VI), vẫn version50/complete=false; không là batch51 hoặc duyệt nghĩa toàn bộ glossary.3.099mục ngoài phạm vi sửa giữ nguyên, tổng3.103mục còn lại không đổi nội dung.

File Luna gốc, responses/versions, package v50 và bằng chứng cũ bất biến. Phản hồi r01 lỗi hai định nghĩa9từ đã giữ nguyên; chủ dự án cho ngoại lệ một lần, Luna rút gọn đúng hai trường sang r02 (8từ/35ký tự), Python xác nhận mọi quyết định/trường khác không đổi.7tests synthetic cho publisher/guards/nguồn/replay/I/O và ngoại lệ định dạng đạt; đã kiểm đọc lại toàn3.105entry và các pin. [Kết quả từng finding](../../../artifacts/phase01/glossary/fix-v50-r01/RESOLUTIONS.md), [verification](../../../artifacts/phase01/glossary/fix-v50-r01/verification.json). Writer/action glossary đã đóng, dispatch=false. Đang chờ kiểm độc lập bản sửa; chưa nhập batch51. Lượt sửa glossary không chạy Phase2.

### Mốc gộp trùng v50 — lịch sử

Đã nhập50/240batch:4.355mục →3.109mục duy nhất (1.689EN,1.420VI), bỏ qua1.246lượt trùng, gồm2lượt nội bộ. Giữ nguyên mọi trường của mục xuất hiện trước theo thứ tự batch/entries;100file Luna gốc/final+draft không đổi byte. [Package v50](../../../data/glossary/dataset_ver_1/package.json) có complete=false, không là glossary đã duyệt chất lượng. Chưa nhập batch51. Lượt đóng gói glossary không chạy Phase2.

[Đọc lại/counts/hash](../../../artifacts/phase01/glossary/batch-050-v1/verification.json), [lịch sử gộp trùng](../../../artifacts/phase01/glossary/batch-050-v1/duplicates.json), [vấn đề nghĩa đã ghi nhận qua kiểm mẫu](../../../artifacts/phase01/glossary/batch-050-v1/LOI_NGHIA.md).5ghi nhận gồm định nghĩa lệch, mục ngoài IT và trùng có diễn giải khác; chưa tự sửa term/translation/definition hoặc duyệt nghĩa toàn bộ.23tests package đạt; nguồn/raw/holdout/train/export/prepared pins giữ nguyên,5actions/dispatch đóng, writer đã đóng. Đang chờ kiểm độc lập mốc gói tạm.

### Mốc sáu notebook03/12 — lịch sử đã kiểm độc lập

[Mục lục6file](../../../notebooks/phase01/README.md). Các notebook mới chỉ đọc artifact thật, không chạy lại select/clean/finalize/export/prepare/update hoặc AI/Phase2. Notebook lịch sử lam_sach.ipynb giữ nguyên byte/path SHAfcc348ef6bf8c11888fe11bbac3bfd32a42943b3121c105dbce8487c84e0cb21.

| Notebook | Ô code | Giây kernel | Error output |
|---|---:|---:|---:|
| 01_khoa_validation_test.ipynb | 5 | 5.025 | 0 |
| 02_tiep_nhan_raw.ipynb | 5 | 3.781 | 0 |
| 03_lam_sach_va_audit.ipynb | 7 | 52.695 | 0 |
| 04_chot_train.ipynb | 4 | 49.958 | 0 |
| 05_xuat_va_kiem_split.ipynb | 5 | 32.771 | 0 |
| 06_glossary.ipynb | 5 | 23.614 | 0 |

Mỗi file chạy trong kernel mới Python3/C:/Users/ADMIN/anaconda3/python.exe; tự tìm root khi cwd là notebooks/phase01. Tổng lần đầu6notebook168,654giây; notebook03 chạy lại riêng52,695giây sau bổ sung guard không bỏ sót accepted có ordinal hỏng. Bản03trước sửa được giữ riêng, không đổi record thực thi cũ. Cảnh báo zmq/Windows selector không làm kernel lỗi; output thực không lấy từ notebook cũ hoặc điền số tay.

Đối soát hiển thị từ artifact: holdout4000/4000, raw1907file/72000cặp, clean71791/loại209exactduplicate, finalized và ba split79791cặp, glossary47978IT/240batchtemplate. Số nguồn đếm từ lock, mẫu raw và ví dụ trùng đọc đúng ref/ordinal. Không bịa ví dụ nguyên nhân0 hoặc nhận kiểm cơ học là duyệt nghĩa/group/gần trùng. Inbox/package glossary mặc định giữ chờ, không đọc nội dung đang có thể ghi hoặc falsecomplete.

7targetedtests mới OK3,212giây: sáu notebook chạy trên fixture với write/pipeline/cleaner bị chặn, filebytes không đổi; guard writerlive/hash/missing/audit/ordinal và mutableglossaryoutput. Không chạy fullsuite hoặc8th. [Execution001](../../../artifacts/phase01/notebooks-six-v1/execution-001.json), [execution002](../../../artifacts/phase01/notebooks-six-v1/execution-002.json), [pin bảo vệ](../../../artifacts/phase01/notebooks-six-v1/preflight.json).

2.464file trước lượt giữ nguyên hash sau từng kernel, gồm raw/manifest/holdout/rights-credit/finalized/export/state/proof/config/batchtemplate và notebook cũ. Chỉ thêm helper read-only/test,6notebook và cập nhật docs/index; không di chuyển hoặc repin dữ liệu. Hiện5actions=false/dispatchfalse, khôngwriterprocessing; lượt trình bày notebook này không chạy Phase2. Kiểm độc lập chỉ đọc đã hoàn tất, không phát hiện finding chặn trong code/viewer,31ô code/output,artifact bindings và tài liệu đã đối chiếu. Đã tự kiểm6notebook,proof001/002/snapshot03,helper/tests và2.464pin bảo vệ. Không chạy notebook/tests/pipeline/model hoặc ghi dữ liệu trong lần kiểm độc lập; không duyệt nghĩa/group/gần trùng hoặc xác nhận toàn Phase1/Phase2 hoàn tất.

### Glossary: batch/template đã đạt kiểm độc lập

[Phiên dataset_ver_1](../../../data/glossary/dataset_ver_1/README.md) · [manifest](../../../data/glossary/dataset_ver_1/manifest.json) · [batches](../../../data/glossary/dataset_ver_1/batches/) · [templates](../../../data/glossary/dataset_ver_1/templates/).

Đầu vào finalized-train schema2 manual-v1 payload SHA083565dc8733c9fa6c81c46bb20d485571f55e39ac333d11c4310454977a32e9. Chỉ chọn23997it_communication +23981it_technical =47978clean IT; không General/raw/trial/holdout.240batch và240template:239batch200cặp, batch cuối178. Input lớn nhất87251byte, nhỏ nhất54238byte, giữ cap131072byte/config200cặp; không cắt câu hoặc đổi cấu hình để ép số batch.

Manifest payload/byte SHA `75cc2a98d40e40c1daf26da1542b1192ae1144333c0d7daccb86ce6e1b98acb2`; settings payload SHA `27cf673be4773628b7846741b194a1a50e20098caaffe719adac26342c9d7022`. [Preflight](../../../data/glossary/dataset_ver_1/preflight.json), [CLI51,340giây](../../../data/glossary/dataset_ver_1/preparation-execution.json), [readback](../../../data/glossary/dataset_ver_1/verification.json) đã tồn tại.

Đã đọc lại480file và manifest: schema2/header/STT/version/ref/checksum đúng; mỗi ID thuộc nguồn IT đúng một lần, đủ47978, text/group/thứ tự giữ nguyên. Batch cópair_id/en/vi/group; fullsource/provenance vẫn ở train đã pin, binding tra theoID. Một batch có cả2group ở ranh giới nguồn, không coi group của toànfile là nhãn mục từ. Template entries=[] là chỗ nhận output, không có entry/translation/definition giả.

Statusprepared, handoffmanual_codex_file_unverified/runtime_verifiedfalse. Chưa gọi Luna/API/UI/modeldata, chưa tạo inbox/responses/versions/package hoặc tăng version gói. Lượt chuẩn bị này không chạy Phase2. Chuẩn bị file không cấp ngân sách AI và không chứng minh đã có glossary hoàn chỉnh.

Đã kiểm1.970protectedbytehash nguyên vẹn:1907raw,holdout,finalized-train,exports,processingcheckpoint+proof,cấu hình vànotebook. Notebook11ô/output/metadata giữ nguyên byte `fcc348ef6bf8c11888fe11bbac3bfd32a42943b3121c105dbce8487c84e0cb21`; không chạy lại notebook hoặc thêm thao tác prepare/model vào RunAll. Không sửa code/config, không có lỗi cần test mới hoặc rerun suite; kiểm thực là contract/binding/coverage/filebytes. Hiện5actionsfalse/dispatchfalse vàwriterđãđóng. Kiểm độc lập chỉ đọc đã hoàn tất, không phát hiện finding chặn trong phạm vi schema/hash/binding, coverage ID/text/group/thứ tự, caps, immutable reuse và tài liệu. Đã tự đối chiếu480file batch/template,47.978cặp IT,1.970hash bảo vệ và notebook; không chạy prepare/update/notebook/suite hoặc model. Đây chỉ là mốc chuẩn bị file, không phải glossary hoàn chỉnh hoặc runtime AI đã xác minh.

### Hiện hành: đã chốt train và xuất ba split dataset ver 1

Đã chốt/xuất theo số clean thực tế; lượt chốt/xuất này không chạy glossary hoặc Phase2. Kiểm độc lập chỉ đọc đã hoàn tất, không còn finding chặn trong phạm vi cơ học, binding, finalized/export, counts và notebook chỉ đọc. Đã đối chiếu raw/pins, state chỉ đổi finalized, records/evidence/credit và hash/counts các split, snapshot clean lịch sử và output notebook; không chạy lại pipeline/notebook/suite, không duyệt nghĩa, group hoặc gần trùng. Kết luận này áp dụng mốc chốt/xuất, không xác nhận toàn Phase1 hay mọi flow đã chạy thật.

| Group | Train | Validation | Test |
|---|---:|---:|---:|
| general | 23813 | 1334 | 1333 |
| it_communication | 23997 | 1333 | 1334 |
| it_technical | 23981 | 1333 | 1333 |
| Tổng | 71791 | 4000 | 4000 |

Tổng79.791cặp, cùng membership cho hai hướng. Train bằng nguyên accepted71791; V/T bằng nguyên active lock4000/4000 và toàn evidence, không sampler/split lại. Đọc lại xác nhận79.791IDs/cặp chuẩn hóa duy nhất, overlap0, test development0; giữ permitted_uses/context/locator/credit/provenance. Không duyệt lại nghĩa, bản dịch, group hoặc gần trùng.

- [Manifest xuất](../../../exports/phase01/manual-v1/manifest.json): payload SHA `23597c38cfb3eb3db172a0ef97fcdc05f57302aa04cb945dd849eb277b2c020c`, byte SHA `12574114ce3e7653062230fe7953fb8f6a2739b3e6fb78628749811ae415bbee`; complete sau bốn artifact đã publish/readback.
- [Train](../../../exports/phase01/manual-v1/train.json), [validation](../../../exports/phase01/manual-v1/validation.json), [test](../../../exports/phase01/manual-v1/test.json), [audit](../../../exports/phase01/manual-v1/audit.json).
- [Finalized-train schema2](../../../data/train/finalized/manual-v1.json): payload SHA `083565dc8733c9fa6c81c46bb20d485571f55e39ac333d11c4310454977a32e9`; counts thực tế khớp accepted, đã kiểm reader contract, không chạy glossary.
- [Đối soát file xuất](../../../data/train/processed/official/manual-v1/export-verification.json) giữ toàn payload/byte hashes và kiểm records/evidence/rights/development/disjoint. [Lần chạy CLI](../../../data/train/processed/official/manual-v1/export-execution.json): finalize132,304giây, export126,895giây; tổng259,200giây, không tạo batch/count clean mới.
- [State hiện hành](../../../data/train/processed/official/manual-v1/state.json): payload SHA `60e7f6a4b4c2afa9a4349321c06f6375be1a1c93b40c6ee06a4e1ac5518e3d4c`, byte SHA `1df7ae594ab594a5572ed24f5ff9746b546db4909f196c489d70d7fde11e975d`. Chỉ trường finalized thay đổi; accepted/batches/audit/order/scope giữ hash trước chốt.

[Preflight](../../../data/train/processed/official/manual-v1/export-preflight.json) và readback xác nhận1.907raw pins/manifest, active holdout/evidence, run/budget/trial và12artifact/config bảo vệ giữ nguyên. Report clean không refresh; byte SHA vẫnf57a8c3416bed5032647028221fe3ff2b4c54eea653345d08c93f627354e17cd.

[Notebook theo mốc cũ: vị trí lưu](../../trinh_bay/LICH_SU_NOTEBOOK.md) đã thực thi11ô bằng C:/Users/ADMIN/anaconda3/python.exe,7,722giây,0error output; replay tắt, mọi actions đóng. Viewer **Xem ba split đã xuất — chỉ đọc** kiểm manifest/hash/counts qua read_export_summary; không đọc state hoặc gọi writer. [Lần thực thi](../../../data/train/processed/official/manual-v1/export-notebook-execution.json) xác nhận state/report/finalized/four artifact/manifest bytes trước–sau giống hệt.

Bằng chứng clean replay trước finalize giữ nguyên tại [notebook lịch sử](../../../data/train/processed/official/manual-v1/evidence-before-finalize/lam_sach.ipynb), [report lịch sử](../../../data/train/processed/official/manual-v1/evidence-before-finalize/report.json) và notebook-execution.json cũ. Ref/hash trong record cũ phản ánh đường dẫn lúc chạy; bản notebook nguyên byte73fdfc... hiện ở folder lịch sử. Không sửa output cũ để nhận hash finalized mới. Ô report hiện hành chỉ nhận lịch sử khi checkpoint khác riêng finalized; thay accepted/batches/audit/scope vẫn bị chặn. Ô replay từ chối run đã finalized.

Kiểm cần thiết:3fixture producer/readback/partial export OK0,843giây;4fixture reader/viewer/hash/path/count/history OK1,954giây;1guard finalized-replay OK0,202giây; nhóm49official/NotebookTests OK11,470giây. Không chạy toàn suite/8th. Không gọi AI/web/Git/install, không sửa core khác.

Hiện5actions=false/dispatch=false, khôngwriter/pausemarker. Dataset đã chốt/xuất; file batch/template glossary đã chuẩn bị ở mốc phía trên, chưa Luna/response/package hoặc huấn luyện.

### Lịch sử làm sạch và kiểm trước chốt

Các hash state/notebook trong phần dưới là số ghi nhận trước finalize. Checkpoint hiện hành đã thêm finalized; snapshot notebook/report giữ ở evidence-before-finalize/, không được hiểu hash cũ là hash của file hiện hành. Artifact/bằng chứng cũ không bị viết lại.

### Mốc làm sạch trước finalize

Đã xử lý thật toàn bộ1.907file trong manifest, giữ nguyên raw và holdout. Notebook đã thực thi trên cùng run/manual-v1: replay không đổi checkpoint/report/counts, rồi đọc bảng kết quả thật. Đây là mốc làm sạch, chưa chốt train, xuất split, chạy glossary hoặc huấn luyện.

| Group | Raw vào | Giữ | Trùng train | Cơ học | Trùng holdout | URL/email trơ |
|---|---:|---:|---:|---:|---:|---:|
| general | 24000 | 23813 | 187 | 0 | 0 | 0 |
| it_communication | 24000 | 23997 | 3 | 0 | 0 | 0 |
| it_technical | 24000 | 23981 | 19 | 0 | 0 | 0 |
| Tổng | 72000 | 71791 | 209 | 0 | 0 | 0 |

1.907batch committed; contract-unprocessed=0, pending=0, file chưa xử lý=0, stop=null, finalized=null. Loại cặp trùng theo Python không phải lần duyệt lại nghĩa/group. Nguồn raw tiếp nhận thủ công có runtime_verified=false; metadata/config không tự chứng minh runtime sinh.

- [Checkpoint chứa accepted/audit/binding](../../../data/train/processed/official/manual-v1/state.json): SHA256 bytes `9fefea162e59bfc74899bea745081ed1d340a9c2f49abca4ce08d25dea7a34a0`; payload `e13aa903025f9b884bb656c98d98a4f9df44392fc3259ecf89cfd973c8e598c4`.
- [Report](../../../data/train/processed/official/manual-v1/report.json): SHA256 bytes `f57a8c3416bed5032647028221fe3ff2b4c54eea653345d08c93f627354e17cd`.
- [Đối soát sau CLI](../../../data/train/processed/official/manual-v1/process-verification.json): toàn bộ1.907raw pins và12artifact/config bảo vệ không đổi; prefix43981 và62407accepted cùng các job đã commit giữ hash.
- [Notebook lịch sử: vị trí lưu](../../trinh_bay/LICH_SU_NOTEBOOK.md), [lần thực thi thật](../../../data/train/processed/official/manual-v1/notebook-execution.json):8ô synthetic/mặc định an toàn3,998giây;2ô replay/report official76,444giây; tổng80,526giây, kernel C:/Users/ADMIN/anaconda3/python.exe. State/report SHA trước–sau giống hệt; output thực đã lưu. Mặc định không bật replay hoặc process.
- [Manifest raw](../../../data/datasets/dataset_ver_1/manifest.json) bytes SHA `d946f7beb34d55efeb011486bf29fb5fe42121f322fe5853a138af400aec3902` không đổi. Active holdout final-v2/payload SHA `6576e1005dae1283bb7cf9cdb296ea38325eaee54e3ea519ca54991a22f1e692`,8000membership/evidence không đổi. Run zero_progress/budget cũ và trial giữ nguyên.

Đã khắc phục nút chậm dựng tập trùng lặp bằng cache RAM trong một lượt gọi, chỉ cập nhật sau commit thành công, resume dựng từ checkpoint; không đổi cleaner/normalization/audit/schema. Lỗi atomic replace Win5 được tái hiện khi reader giữ handle trên fixture; đóng reader thì replace được. Theo dõi live dùng stream do writer phát, không mở state/report.

Đã bổ sung CLI pause/resume/--progress, kiểm pause thật sau batch1621 rồi resume cùng manifest từ vị trí tiếp theo, không cộng lại. [Checkpoint pause](../../../data/train/processed/official/manual-v1/pause-001-checkpoint.json) và các log cli-resume-003/004 giữ bằng chứng. Lần CLI đầu mất handle nên không có tổng thời gian đầy đủ; các attempt sau lưu riêng, không cộng thành phép đo toàn pipeline. Resume004 thành công mất1340,460giây; notebook không được tính là lần clean mới. Bằng chứng gián đoạn/Win5 cũ được giữ, không sửa thành pair rejection.

Kiểm synthetic liên quan:57tests official+manifest OK10,135giây;3kiểm guard replay OK0,697giây;3kiểm phục hồi raw pack/glossary prepare/update OK0,428giây sau khi cờ thật đóng. Hai fixture glossary từng bị guard chặn khi kế thừa processing=true từ project đang chạy; đã kiểm lại khi đóng, không đổi rule/guard hoặc dữ liệu để qua kiểm. Không chạy lại toàn suite/8th; các log hồi quy trước bên dưới là lịch sử.

Hiện năm actions=false, dispatch=false, không `.writer` hoặc pause marker. Finalized-train/export/glossary thật chưa tạo.

Kiểm độc lập chỉ đọc đã hoàn tất: không phát hiện finding chặn trong phạm vi cơ học, binding, counts/audit, phục hồi và notebook. Đã đối chiếu1.907raw với manifest,71.791accepted duy nhất/đúng raw ordinal, các prefix đã commit, holdout không trùng train và hash notebook/replay.209lượt trùng dư đều xuyên file; tập cặp raw nguyên văn duy nhất bằng tập accepted. Không chạy lại cleaner/notebook/suite, không duyệt lại nghĩa, chất lượng bản dịch, group hoặc gần trùng. Kết luận này chỉ áp dụng mốc làm sạch, không xác nhận mọi flow đã chạy thật hoặc toàn Phase1 hoàn tất.

Kiểm cuối:2tests NotebookTests OK0,827giây;4file Python thay đổi và10codecell parse được, không có error output;170liên kết local hợp lệ.12hash bảo vệ giữ nguyên; progress resume004 có đúng286commit liên tiếp từ1622đến1907, không đọc checkpoint live.

### Nhật ký các mốc trước lần làm sạch thật

Các mục dưới ghi trạng thái tại từng mốc cũ; những câu “chưa chạy thật/clean0” không phải hiện trạng hiện hành. Không sửa artifact/hash/bằng chứng lịch sử theo kết quả mới.

### Cấu trúc và quy tắc số lượng hiện hành — 02/12/2026

Rà tài liệu hiện hành: đã bỏ chỉ tiêu tổng số cặp, bảng/tỷ lệ phân bổ và các phép ngoại suy mẫu/batch/update/thời gian từ số lượng chưa có. Chỉ giữ số liệu raw/holdout và kết quả kiểm đã ghi nhận. Đã kiểm26Markdown và255liên kết local;98file code/config/artifact giữ nguyên hash,8codecell cùng output/metadata notebook không đổi. Lượt này chỉ sửa prose/Markdown, không chạy lại suite hoặc pipeline dữ liệu.

Đã tách scripts/tests/notebooks theo phase và rút ngắn tên lệnh/notebook; docs Phase2 dùng OPERATIONS.md/GLOSSARY.md. [Cấu trúc và bảng chuyển46đường dẫn](../../STRUCTURE.md), [quy trình nhận dataset đến split](WORKFLOW.md#từ-dataset-đầu-vào-đến-ba-split). Code/config vốn đã tách phase, raw/manifest/holdout/run/trial giữ nguyên vị trí và bytes.

Số lượng được ghi theo dữ liệu thực tế. Official nhận các file được chỉ định, báo số raw/giữ/loại và clean lũy kế; không đưa quyết định bổ sung dữ liệu vào quy trình. Chốt theo số thực tế khi dữ liệu không rỗng, không pending/stop và integrity đạt. Finalized-train mới schema2 kiểm counts thực tế; reader hỗ trợ schema1 cũ và kiểm counts thực tế, không ép bằng kế hoạch. Export giữ nguyên holdout8000 và counts train thực tế của phiên. Các mốc kiểm cũ không thay thế kiểm bản hiện hành.

Kiểm sau thay đổi:27tests official OK6.426giây, FULL377tests OK76.443giây. Có assertions xử lý→append→finalize→reader glossary→export theo counts thực tế, số vào/giữ/loại, pending/contract không đếm được giữ None. Đã chạy8codecell synthetic và cập nhật output thực;4cell đổi output do bỏ hiển thị còn thiếu/đủquota và đổi tên bước10 thành đối soát số lượng. Đường official trong notebook vẫnFalse. Không dùng hash source/output notebook cũ làm bằng chứng cho bản này.

Chưa chạy cleaner/glossary/model/dữ liệu thật; accepted-clean official vẫn0. Năm actions=false, dispatch=false; holdout final-v2/raw/run/budget/trial giữ nguyên. Các kết quả kiểm độc lập ở mốc cũ không thay cho kiểm bản tổ chức lại này.


**Đã bổ sung notice ManyThings và khóa phiên hiện hành final-v2:4000validation/4000test.** [Active binding](../../../configs/phase01/active_holdout.json) ready, trỏ [lock mới](../../../data/holdout/80k-v4/final-v2/lock.json). Đã đọc lại checksum/quota/quyền/credit/disjoint; 8000record và split giữ nguyên hoàn toàn. Kiểm độc lập chỉ đọc đã đạt mốc holdout final-v2; không còn finding trong phạm vi đối chiếu.

| Group | Validation | Test | Pool eligible unique | Thiếu |
|---|---:|---:|---:|---:|
| general | 1334 | 1333 | 7317 | 0 |
| it_communication | 1333 | 1334 | 2696 | 0 |
| it_technical | 1333 | 1333 | 3059 | 0 |
| Tổng membership | 4000 | 4000 | 13072 | 0 |

Một cặp tính một lần, cùng membership cho hai hướng. Đã kiểm8000pair IDs và8000cặp chuẩn hóa duy nhất, không trùng trong/xuyên split; test development=0. Seed20261129/eligible-only-v1 thuộc lần chọn trước. Phiên final-v2 chỉ cập nhật evidence credit, không gọi sampler; 8000record/split giữ nguyên từ final. Lock600/900 chỉ là lịch sử, bytes/binding không đổi.

Kỹ thuật hiện hành: đã bổ sung đường raw official chỉ định thủ công, finalize producer và export từng split; kiểm trên project giả và đã đạt kiểm độc lập cuối về code/contract/guard/notebook/tài liệu. Accepted-clean train vẫn0/holdout8000, chưa có finalized/export/glossary thật; actions/dispatch đóng.

Glossary hiện theo luồng clean batch: AI hỗ trợ việc tìm và định nghĩa các thuật ngữ IT. Python nhận finalized clean train đã pin, lọc hai group IT rồi chia nguyên cặp; không gom ứng viên trước AI. Người dùng gửi file thủ công lên Codex (kỳ vọng gpt-6-luna/low) để đọc và tạo glossary theo template; batch000001/version1 khớp glossary-v000001.json. Config mới glossary-batches.json mặc định200 cặp, thử tối đa500, toàn input<=131072byte; số thực giảm nếu câu dài. Entry có translation bắt buộc sang ngôn ngữ còn lại (en→vi, vi→en), không liên kết các entry; giữ cụm giải nghĩa EN/VI tối đa8 từ/64 ký tự, không sense. Input/template/response/manifest/package/delta dùng schema2; version theo batch không đổi. Chức năng đã chốt: package riêng để tra thuật ngữ trên câu B sau khi model dịch A→B; không đưa glossary vào train teacher hoặc sinh/sửa bản dịch. Phase3 vẫn thu nhỏ teacher/kế thừa trọng số và thử tra cứu sau dịch; xem [PIPELINE](../../PIPELINE.md).

Chốt chức năng tra cứu sau dịch ngày02/12/2026: tìm term trong B bằng entry cùng ngôn ngữ, lấy translation và hai definition để chuẩn bị đánh dấu/hiển thị. Phase2 tập trung train teacher; phase3 thử bộ tra cứu, phase4 đóng gói package và giao diện. Bộ tìm khớp/giao diện chưa triển khai; khả năng tra cứu không chứng minh model dịch đúng thuật ngữ. Lượt này chỉ cập nhật tài liệu, không đổi code/schema/config, không chạy dữ liệu/AI hoặc kiểm thử code; các kết quả314tests dưới đây thuộc mốc triển khai translation trước đó.

Bổ sung translation ngày02/12/2026: mỗi entry EN/VI có bản dịch thuật ngữ sang ngôn ngữ còn lại, không thêm liên kết giữa các entry. Template/task và kiểm nhận output đã dùng schema2; translation bắt buộc là chuỗi hợp lệ không rỗng/một dòng/không khoảng trắng đầu-cuối, giữ nguyên trong raw/delta/package và khi replay. Khóa chống trùng vẫn language+term; bản dịch cũ không bị ghi đè bởi batch sau. Schema1 không được tự chuyển đổi. Bốn tests mới kiểm hai hướng, thuật ngữ giữ nguyên, trường thiếu/sai kiểu/nhiều dòng, không commit một phần và schema cũ; mở rộng kiểm chống sửa/ghi đè translation. Nhóm glossary72tests đạt24.754giây; toàn314tests đạt57.124giây. Kiểm JSON ví dụ và liên kết tài liệu đạt. Chưa chạy dữ liệu thật/gọi AI hoặc xác nhận chất lượng nghĩa; actions/dispatch vẫn đóng.

Mốc gói trước bổ sung translation ngày02/12/2026: đã bổ sung glossary_package.py và scripts/phase01/glossary_update.py: nhận output từng clean batch theo thứ tự, package.json tích lũy và versions/ chỉ chứa mục mới. Khóa chống trùng gồm language và term chuẩn hóa NFC/casefold/khoảng trắng; giữ nguyên mục/định nghĩa cũ, không tự gộp đồng nghĩa. Version bằng số batch hợp lệ đã nhập, kể cả batch không thêm mục; replay cùng bytes không tăng version. Kiểm nguồn/template/định nghĩa trước commit, lưu response/delta bất biến rồi ghi atomic package.json cuối; kiểm lại lịch sử và phục hồi lỗi I/O với cùng bytes. Thêm15tests trên project giả; nhóm glossary68tests đạt16.482giây, toàn310tests đạt61.956giây. Chưa chạy clean batch/glossary thật hoặc gọi AI; actions/dispatch vẫn đóng. Receive/process cũ không áp dụng cho luồng mới.

Mốc đóng gói trước cập nhật gói ngày02/12/2026: đã triển khai glossary_prepare.py/glossary_batches.py và dùng chung reader finalized-train. Có batch/template/manifest, version/tên output, guard action/execute/path/hash/quota, publish bất biến/readback, replay và phục hồi partial publish. Kiểm glossary53tests đạt14.417giây; hồi quy toàn295tests đạt36.058giây. 11tests mới trên project giả, giữ nguyên toàn câu/ký hiệu kỹ thuật/cả hai group IT; có lỗi byte/path/hash/quota/config, legacy state và CLI. Profile đóng gói1000cặp giả ở200/500 chỉ đo file/byte, chưa đo AI đọc đủ hoặc chất lượng glossary. Chỉ cập nhật markdown giới thiệu notebook để ghi rõ fixture legacy; code cells/output giữ nguyên. Tại mốc này chưa có phần nhận/kiểm/gộp output mới; phần đó đã được bổ sung ở mốc trên.

Mốc luồng cũ ngày01/12/2026 — `definition_en` và `definition_vi` là cụm giải nghĩa ngắn như nhãn nghĩa: mỗi ngôn ngữ tối đa8 từ/64 ký tự, một dòng, không câu diễn giải dài hoặc ví dụ. Prompt, config và Python kiểm cả EN/VI; response quá dài/nhiều từ/xuống dòng bị từ chối nguyên batch, không tự cắt. Kiểm cập nhật giới hạn:42tests glossary đạt14.219giây; hồi quy toàn284tests đạt35.735giây. Có kiểm ngưỡng hợp lệ, lỗi riêng từng ngôn ngữ và không commit một phần. Ví dụ window với hai cụm giải nghĩa ngắn đã kiểm giới hạn, không phải mục glossary thật đã sinh.

Mốc tối giản glossary trước rút ngắn định nghĩa ngày01/12/2026:41tests glossary đạt14.345giây; hồi quy toàn283tests đạt35.783giây. Kiểm contract không sense/ngữ cảnh, mỗi ngôn ngữ+term một entry, group/tần suất/refs đúng hai nguồn IT, từ chối payload/schema cũ mà không ghi lại checkpoint, pending/replay/batch lỗi và export bất biến. Notebook chỉ đổi phần giới thiệu glossary, output cell synthetic đã chạy lại và khớp output đã lưu; các cell khác giữ nguyên. Chưa chạy glossary/model thật hoặc mở actions/dispatch.

Mốc trước tối giản — kiểm cập nhật phạm vi glossary ngày01/12/2026:40tests glossary đạt12.852giây; hồi quy toàn282tests đạt35.067giây. Có kiểm General-only không tạo ứng viên, tần suất chỉ tính IT, cả hai group IT được dùng, config mở General/thiếu group/legacy bị chặn và ref General bị từ chối. Notebook chỉ cập nhật giới thiệu glossary và output thực của cell synthetic tương ứng; các cell khác giữ nguyên. Fixtures được dọn; chưa chạy glossary thật, không mở actions/dispatch hoặc huấn luyện model.

Raw hiện hành đã đóng gói tại [dataset ver 1](../../../data/datasets/dataset_ver_1/README.md): [manifest](../../../data/datasets/dataset_ver_1/manifest.json) gồm1.907file/72.000cặp,24.000/group. General607file, it_communication551file, it_technical749file. Đã tự đọc lại toàn danh sách để kiểm UTF-8/contract/count/hash bytes; ba digest group khớp báo cáo kiểm trước. Chưa NFC, so holdout hoặc chạy clean; accepted-clean official vẫn0. Exact raw71.791unique/209trùng dư là kết quả kiểm trước, không tính thành clean.

Manifest dataset ver 1: payload SHA256 `b850360ee24dc61b78327a5ff7eff1b94bbe43d4e6819086ff15429db6d52265`; SHA256 toàn bytes file `d946f7beb34d55efeb011486bf29fb5fe42121f322fe5853a138af400aec3902`. Manifest/README mới là artifact đã tồn tại, không có clean train/finalized/export thật từ gói này. Official CLI/API/notebook đã nhận manifest cụ thể; kiểm cả danh sách trước ghi processing, giữ target và pin từng raw/intake, không tự quét/gọi AI hoặc nối finalize/export.

Kiểm ngày02/12/2026:14tests manifest mới; nhóm manifest+official+notebook40tests OK7.746giây; FULL371tests OK81.442giây sau sửa hiển thị tham số notebook mặc định. Tất cả processing dùng fixture/project giả; raw thật chỉ đọc để đóng gói/đối chiếu bytes. Notebook vẫn mặc định tắt, các output đã lưu giữ nguyên. Đã đạt kiểm độc lập chỉ đọc trong phạm vi đóng gói/nhận manifest; không còn finding chặn, không phải duyệt lại nghĩa hoặc chứng minh đủ clean. Chưa chạy cleaner/NFC/A/exact-holdout trên72.000raw. Năm actions=false/dispatch=false, holdout/run/budget/trial lịch sử giữ nguyên.

### Artifact và binding

- [Lock](../../../data/holdout/80k-v4/final-v2/lock.json): payload SHA6576e1005dae1283bb7cf9cdb296ea38325eaee54e3ea519ca54991a22f1e692.
- [Projection](../../../data/holdout/80k-v4/final-v2/projection.json):13072eligible unique, SHAac17d320df656b17516e9c45c2fe77b334e0f4402137e899a7ec6f9a006f0c9c.
- [Eligibility](../../../data/holdout/80k-v4/final-v2/eligibility.json): SHA0b418714e726d500f52229c4c988fde3203ba5866558b0c928b648822200d481; mọi group/split feasible, thiếu shared=0.
- [Inputs](../../../data/holdout/80k-v4/inputs-final-v2.json): SHAf5c284e725cc08ff4c01381e80060fd51e48dacb7c5f5cd7698467fc1b2b5447, pin từng clean/audit; một phiên mỗi source, không cộng prefix.
- Pin accepted nguồn revision666 giữ nguyên SHAadf4eafdf059779da4afe3c6b608962deec74b74f03bc3787c64c45535ca5014. Lock lịch sử SHA245a7a7ba2aabf497e385477c4d0dd0d4f85efa325ab4b2515839a5e0a432190, không cấp readiness hiện hành.

Các SHA trên là payload hash local, không phải hash bao gồm trường content_sha256. Report selection_mode=preserved_membership_credit_update, sampling_performed=false, membership_unchanged=true; preserved_membership_ref/hash pin đúng phiên8000trước. Eligibility pool được kế thừa sau khi đối chiếu toàn13072record và sourcepins không đổi. Năm actions=false, dispatch=false trong toàn lượt sửa credit; --preserve-membership chỉ dùng --execute và pin membership trước, không mở action.

### Bổ sung notice, giữ nguyên dữ liệu

local_base nay kiểm pin clean/scope/credit trước khi merge, rồi gắn source_credit đầy đủ và supplement_bindings vào attribution từng pair đã có. Không đổi ref, EN/VI/group/ID/source/context/development/permitted_uses. refresh_holdout_evidence đối chiếu record với projection và giữ nguyên bằng chứng quyền; không chọn mẫu hoặc làm sạch lại.

Đã kiểm 45ManyThings selected: nguyên `_about.txt`1441ký tự, documents/checksum và binding đúng credit.json đã pin; attribution cũ được giữ nguyên trong evidence bổ sung. 46cặp ManyThings trong pool đều giữ notice. Canonical8000record theo từng split và toàn13072record projection trước/sau giống hệt.

Phiên [final cũ](../../../data/holdout/80k-v4/final/lock.json), projection/eligibility cùng thư mục và [inputs-final cũ](../../../data/holdout/80k-v4/inputs-final.json) giữ nguyên byte-hash. Lock cũ payload SHA1a8da7b59585f7d5cdba3fc2713b399fc355a489f36aaa042a4048bf08cae7ee chỉ là lịch sử của finding thiếu notice. Chưa chạy dữ liệu hoặc nguồn mới.

### Dataset chính thức

Lock 8.000 cặp lấy từ đúng 16 nguồn có đóng góp. [Danh mục dataset và số cặp từng nguồn](../../../data/README.md#dataset-thực-sự-góp-vào-8000-cặp-thật) được đếm trực tiếp từ validation/test; đây là danh sách chính thức duy nhất. Nguồn tải dự phòng hoặc bị gác không được liệt kê như dataset của kết quả.

[Raw không dùng đã dọn](../../../data/NGUON_DA_TAI_KHONG_DUNG.md):54.573file,3.172.467.903byte (khoảng2,95GiB) ở3rd/5th và5nguồn dự phòng của9th. Chỉ xóa raw; giữ metadata/báo cáo, code/model/processed, Student v1 và các nguồn raw có đóng góp. Lock, scope và evidence hiện hành không đổi.

### Kết quả nguồn công khai theo mốc

| Nguồn | Reviewed | Quality accept/reject | Quality-pass pending quyền | Eligible | C/T | Unprocessed |
|---|---:|---:|---:|---:|---:|---:|
| GNOME | 2128 | 1215/913 | 96 | 1119 | 63/1056 | 100 |
| Debian0–849 | 850 | 316/534 | 0 | 316 | 6/310 | 443 |
| Wget591 | 591 | 493/98 | 0 | 493 | 259/234 | 0 |
| EDS1117 | 1083 | 582/501 | 320 | 262 | 220/42 | 34 |
| Coreutils0–1074 | 541 | 276/265 | 0 | 276 | 276/0 | 1225 |
| Tar563 | 219 | 92/127 | 3 | 89 | 89/0 | 344 |
| GLib883 | 748 | 544/204 | 3 | 541 | 541/0 | 135 |
| Make0–24 | 12 | 10/2 | 0 | 10 | 10/0 | 375 |
| Gettext0–399 | 170 | 117/53 | 24 | 91 | 91/0 | 615 |
| Bash0–249 | 228 | 175/53 | 1 | 172 | 172/0 | 225 |

Tổng theo đúng các mốc:6570reviewed=3820quality_accept+2750quality_reject. Trong quality_accept có447pending quyền,4duplicate_reference sau kiểm,3369eligible. Unprocessed3496gồm target lỗi/pending ngoài ưu tiên/tail chưa giao; không tính rejected hoặc clean. Các nguồn dự phòng chưa duyệt không nằm trong bảng/lock.

Clean/audit thật được pin trong inputs-final: [v3 GNOME/Debian/EDS](../../../data/sources/review-20261130-v3/processed/), [Wget](../../../data/sources/review-20261130-v4/processed/wget-complete/), [Coreutils](../../../data/sources/review-20261130-v5/processed/coreutils-reviewed-1075/), [Tar](../../../data/sources/review-20261130-v6/processed/tar-complete/), [GLib](../../../data/sources/review-20261130-v13/processed/glib-reviewed-0883/), [Make](../../../data/sources/review-20261130-v10/processed/make-reviewed-0025/), [Gettext](../../../data/sources/review-20261130-v14/processed/gettext-reviewed-0400/), [Bash](../../../data/sources/review-20261130-v9/processed/bash-reviewed-0250/).

Reader tái dùng cơ học/literal/NFC/exact/URL-email, đối soát với9703cặp cũ và các nguồn trước. Gettext/Bash mỗi nguồn loại2duplicate_reference; các mốc khác không loại thêm qua cleaner. Debian có1cặp NFC ngoài literal, original giữ nguyên. Cơ học không tự chứng minh nghĩa; chỉ quyết định chất lượng hợp lệ và đủ quyền mới map vào eligible.

#### Pending và lỗi được loại khỏi lock

- [GNOME900–999](../../../data/sources/review-20261130-v2/errors/gnome-0900.json) trả25/100decisions, [GLib150–174](../../../data/sources/review-20261130-v13/errors/glib-0150.json) trả decisions=null: cả100và25cặp giữ unprocessed, không retry/rebatch/sửa response hoặc cứu verdict.
- GNOME thiếu bằng chứng unit; EDS ngoài623index có exact proof/policy; helper LGPL của Tar/Gettext ngoài scope GPL3; các unit GLib/Bash chưa đủ grant đều pending. Không dùng package license để tự cấp mọi unit.
- Make request v8 thiếu index phát hiện trước giao nguồn: [note](../../../data/sources/review-20261130-v8/request-preparation-error.json) giữ nguyên, sửa một lần thành v10. GLib dùng đúng LICENSES/README.md/glib.doap và locator tương đối po/; không đoán basename hoặc thay text.

Giữ original/candidates của nguồn có đóng góp, requests/responses/error và các mốc cũ bất biến. Ngoại lệ dọn raw nguồn không dùng ngày30/11 ghi ở danh sách riêng, không sửa hash lịch sử. GNU/GNOME release có HTTPS/SHA256, chưa verify chữ ký phát hành. Scope chỉ đánh giá nội bộ; full licenses, translator và parent-unit notices được giữ đúng snapshot.

### Kiểm chứng và phần chưa làm

Kiểm độc lập đã xác nhận checksum4artifact mới,8000record/split và13072projectionrecord không đổi; chỉ45evidenceattribution ManyThings thay đổi đúng notice/binding. Các evidence khác giữ nguyên. Full_about1441ký tự/hash và45selected/46pool đều khớp. Không chạy lại suite ghi state hoặc duyệt lại nghĩa/group trong kiểm này.

Hồi quy209tests:OK trước chạy sửa metadata thật; thêm2assertions synthetic theo đường local_base→merge_public→lock, giữ_about/attribution/pins/membership và chặn gọi sampler. CLI/status tách binding hiện hành/lịch sử. CLI chỉ đọc metadata, không tự xác nhận lock từ config; expansion cũ được ghi rõ historical_expansion. Fixtures viết tay cô lập, không dùng các cặp thật hoặc suite8th. Code kiểm active pending/ready, chọn mới parent=None, quota/disjoint/development/credit, source/path/binding/immutable/replay và lỗi local không giả rejection. Source processor không gán group bằng keyword, không thêm dependency/framework.

Đã đọc lại thật toàn lock8000cặp bằng validator và assertions độc lập cho counts/exact/IDs/rights/development/active binding/guards.79file preflight và639file review lịch sử không đổi byte-hash. Không sửa8th, original/pins/scopes, run/budget hoặc150trial.

Train chính thức0clean, chưa sinh thêm. Run train-0001 giữ0/zero_progress,clock paused1686,18giây,1/300batch; không reset. Run cũ giữ giới hạn300batch/21600giây lịch sử. [Trial raw](../../../data/_thu_nghiem_co_the_xoa/raw_trial/)150và [trial clean/report](../../../data/_thu_nghiem_co_the_xoa/processed_trial/)150giữ riêng, không cộng train hoặc đổi binding lịch sử. [Notebook lịch sử: vị trí lưu](../../trinh_bay/LICH_SU_NOTEBOOK.md) chỉ chạy synthetic; Markdown dẫn kết quả thật, chưa chạy dữ liệu thật qua code cell.

Chưa xuất/khóa dataset cuối, glossary hoặc huấn luyện. Đường dẫn/lock trên chỉ xác nhận mốc holdout.


### Vị trí dữ liệu thử và raw sắp sinh

Đã gom8file dữ liệu thử vào [data/_thu_nghiem_co_the_xoa](../../../data/_thu_nghiem_co_the_xoa/README.md):3raw batch+intake(150cặp),3file result/clean/report và1file thử ghi5cặp. Tất cả giữ nguyên byte/hash; metadata vẫn ghi đường dẫn lịch sử, có bảng tra vị trí mới. Folder này có thể xóa khi chủ dự án yêu cầu và không làm input official.

Đã chuẩn bị ba folder [general](../../../data/train/raw/official/general/), [it_communication](../../../data/train/raw/official/it_communication/) và [it_technical](../../../data/train/raw/official/it_technical/); hiện0raw official. Intake official chỉ tạo khi nhận batch đầu tiên bằng hàm lưu sẵn có. Không sinh data, chạy làm sạch hoặc đổi active holdout/run/budget/actions.

### Độc lập với dự án nguồn từ mốc này

Bước xử lý train tiếp theo dùng active binding cùng lock/evidence local của9th. Không cần mở lại corpus/checkpoint hoặc tiếp tục pipeline nguồn. Project_ref, locator và pin lịch sử giữ nguyên để truy nguồn; chúng không tự tạo thao tác I/O tới dự án nguồn. Sáu folder raw có đóng góp vẫn giữ; quyền dọn chỉ áp dụng raw không dùng.

### Rà phạm vi hoàn thiện ngày30/11/2026

Raw official đã có nơi lưu và hàm tiếp nhận, chưa có dữ liệu. Đã có official_files xử lý file chỉ định thủ công và finalize/export riêng, kiểm trên project giả; process_trial và legacy real_train giữ nguyên guard lịch sử. exports/phase01/ mới có README, chưa có export từng split hoặc freeze thật.

glossary.py đã thay contract cũ bằng luồng ứng viên → nhận diện → mục từ riêng → định nghĩa EN/VI → export, kiểm bằng synthetic. Chưa có output glossary chính thức, finalized train thật hoặc runtime Luna/Low được dùng; API thật vẫn chặn trước I/O. Không dùng holdout làm nguồn glossary.

Notebook nay có8code cells: cell fixture official files/finalize/export/reader và cell optional official mặc địnhFalse dùng cùng API;6cell trước giữ nguyên source/output,5cell cũ/metadata/output vẫn nguyên. Chưa chạy official end-to-end. Comment/docstring tiếng Việt chưa đồng đều. Config/code còn thiết lập model viết/kiểm code và runtime giao nhận phiên sinh; cần tách phần vận hành này khỏi phương pháp xử lý raw. Không thể kết luận toàn bộ Phase1 đã hoàn chỉnh từ209kiểm synthetic trước đó.

Ở mốc dọn raw trước khi bổ sung kỹ thuật glossary, chỉ dọn raw được phép và cập nhật Markdown/Markdown notebook; code/config/actions, run/budget, dữ liệu thử và membership/evidence giữ nguyên. Kết quả bổ sung glossary ghi riêng bên dưới.

Kiểm sau dọn:24target đã vắng; active/inputs/lock/projection/eligibility giữ nguyên byte-hash. Validator và đếm trong bộ nhớ xác nhận4000/4000 đúng quota,8000IDs/cặp chuẩn hóa duy nhất, test không development. Sáu folder raw có đóng góp giữ nguyên vị trí, ba folder raw official vẫn trống. Parse44file Python và5code cells,105link local tồn tại; code cells/outputs/metadata notebook giữ nguyên hash451483663af5383d4752d8d82c6dd6d72e86ede523a43515ca3fd164a0b94275. Đây là kiểm chỉ đọc sau dọn, không phải hồi quy lại209tests hoặc chạy clean thật.

### Rule glossary đã chốt ngày 30/11/2026

Đã thống nhất [glossary IT đủ dùng cho đồ án](GLOSSARY.md): chỉ danh từ/cụm danh từ mang nghĩa IT từ finalized accepted-train, mục từ EN/VI độc lập. Gom ứng viên/refs/tần suất, trích xuất theo ngữ cảnh, lưu danh sách mục từ/file mẫu riêng, bổ sung định nghĩa EN/VI ngắn rồi Python kiểm/lưu/xuất. sau khi trích xuất được glossary thì sẽ được AI hỗ trợ về định nghĩa. Group không quyết định nghĩa; không ghép EN–VI hoặc tìm định nghĩa có sẵn trong train. Gộp theo ngôn ngữ + mục từ + nghĩa, lưu tiến độ và tái dùng mục đã hoàn tất với binding không đổi; có thể bỏ sót nghĩa hiếm, không cam kết bao phủ toàn bộ train.

Đã chọn [config glossary riêng](../../../configs/phase01/glossary.json), contract schema2 và vị trí local theo [GLOSSARY](GLOSSARY.md#cấu-hình-kỹ-thuật). Ngân sách450batch hai bước, request32768/response131072byte; không dùng/reset ngân sách train. Không có giới hạn thời gian/token được giả định từ số batch.

Đã chạy hồi quy **221tests:OK,29.362giây**, gồm18tests mới trong test_glossary.py và thay6tests contract glossary cũ. Assertions kiểm source/ref đúng vế, không lộ holdout trong request, hai nghĩa/hai ngôn ngữ độc lập, raw trước process, pending khi thiếu định nghĩa/ngữ cảnh, batch lỗi không commit một phần, I/O/binding/replay/resume/batch/byte limits và export bất biến. Notebook thực thi helper synthetic, xuất2mục fixture EN/VI; runtime_verified=false. Không dùng cặp thật làm fixture hoặc gọi model. Kiểm synthetic không chứng minh nghĩa/định nghĩa đúng.

Chỉ có [README glossary](../../../data/glossary/README.md) ở data, chưa có checkpoint/response/export thật. API hiện có thêm workspace/script giao nhận file với guard execute/action/finalized-train pin; chưa có finalized train thật hoặc lần chạy official. Giao nhận thủ công luôn runtime_verified=false. Năm actions=false, dispatch=false; holdout, raw/trial, run/budget lịch sử giữ nguyên. Chưa sinh train hoặc chạy glossary thật; đã đạt kiểm độc lập chỉ đọc mốc kỹ thuật synthetic sau sửa biên token, không còn finding chặn trong phạm vi đã đối chiếu.

Kiểm tĩnh sau đồng bộ:46file Python parse được,117link/anchor local hợp lệ;50file code/config/checkpoint/lock ngoài2file code/test được phép sửa giữ nguyên hash. Năm code cells cũ/output/metadata notebook giữ nguyên; cell thứ6 là minh họa glossary synthetic đã kiểm trong hồi quy. tests/.synthetic_runs đã dọn hết.

Đã sửa lỗi biên token ở bộ gom: không lấy HTTP từ HTTP2, IPv từ IPv6 hoặc FA từ2FA; token chữ–số nằm ngoài phạm vi hỗ trợ hiện tại, không nới validator nguồn. Regression dùng config mặc định đi qua collect_candidates → glossary_report → prepare_glossary_batch và kiểm mọi candidate khớp ranh giới trong contexts. Nhóm18tests glossary đạt7.052giây; hồi quy221tests ở trên là sau sửa này.50file bảo vệ đã đối chiếu vẫn giữ nguyên hash; chưa chạy dữ liệu thật.

Kiểm độc lập đã đọc code/config/18tests/helper/notebook, đối chiếu bộ gom→validator trong bộ nhớ và các hash holdout/notebook; không chạy lại suite hoặc pipeline ghi state. Kết quả221tests là hồi quy của lần triển khai, không phải một lượt chạy mới của kiểm độc lập. Mốc kiểm đó chỉ áp dụng API/synthetic trước khi thêm đường file, không chứng minh chất lượng nghĩa hoặc một lần chạy official.

### Giao nhận glossary bằng file và template

Đã thêm glossary_files.py và scripts/phase01/legacy_glossary.py, tái dùng API glossary hiện có: init → xuất request/template → lưu response vào inbox → receive raw nguyên byte → process riêng → status/resume → export. Workspace chỉ đọc train file đã pin và ghi đúng phiên data/glossary/<run_id>/; một writer, guard path/symlink/hash/settings/action. Script không điều khiển UI/chat hoặc gọi model, không tự bật action hay reset run/budget.

Reader nhận document finalized-accepted-train schema1 dưới data/train/finalized, status=finalized, synthetic=false, project đúng, accepted là PairRecord AI có quyền train, clean/unique/counts khớp records. Kiểm cả content hash và payload pin caller giao. Không nhận raw/trial/checkpoint đang dở hoặc artifact trộn holdout. Producer finalize_official nay đã có và nối reader trên project giả; chưa có artifact finalized-train thật, không tạo file giả ở data thật để vượt guard. Contract và lệnh tại [GLOSSARY](GLOSSARY.md#đầu-vào-finalized-train-cho-đường-file).

Batch define xuất templates/<batch_id>.json riêng với batch_id/entry_id pin và definition_en/definition_vi=null. Request giữ ngữ cảnh; bản sao điền định nghĩa lưu inbox riêng. Mẫu gốc bất biến và được đối chiếu trước receive; thiếu định nghĩa giữ pending, đổi ID/số mục/tên trường lỗi toàn batch. Danh sách mục từ gốc ở entries trong checkpoint, không coi template là glossary hoàn tất. Nguồn giao nhận ghi manual_file_unverified/runtime_verified=false, không lấy config/lời tự khai/file có sẵn làm bằng chứng runtime.

Kiểm thực ở mốc giao nhận/template trước sửa phục hồi I/O: **237tests:OK,25.433giây**, gồm18tests glossary lõi và16tests đường file. Nhóm glossary/template riêng34tests đạt11.358giây trước chỉnh tích hợp config inspection cuối; hồi quy237ở trên chạy sau chỉnh đó. Assertions kiểm đường file/CLI trên project giả cô lập, raw byte/readback, template điền response và sai ID/thừa/thiếu/trường, pending, guard trước I/O, input/hash/quota/normalization/rights, scope, lỗi local atomic, một writer, replay/resume và batch/byte limits. Fixture protocol chính thức chỉ nằm dưới tests/.synthetic_runs, không là dữ liệu official. Không gọi model hoặc dùng câu thật làm fixture.

Parse49file Python,121link/anchor local hợp lệ;48file bảo vệ ngoài4file code/test đã thay từ baseline giữ nguyên hash. Năm code cells cũ và output/metadata notebook giữ nguyên; cell glossary minh họa qua API synthetic, output thêm nguồn handoff fixture trung thực. Folder tạm synthetic đã dọn. Config thật vẫn năm actions=false, dispatch=false; data/glossary chỉ có README. Holdout/run/budget/trial lịch sử giữ nguyên. Chưa chạy glossary thật hoặc sinh train; bản giao nhận file/template đã đạt kiểm độc lập chỉ đọc sau sửa phục hồi I/O.

#### Sửa phục hồi I/O request/template/raw

Đã thay ghi trực tiếp đích bằng storage.immutable_bytes: ghi temp đầy đủ, flush/fsync/readback rồi hard-link publish atomic không ghi đè; dọn temp, giữ nguồn input. Request/template/raw dùng chung primitive trong writer. Đích đã hoàn tất khác bytes vẫn dừng. Lỗi write/flush/fsync không để final file dở, giữ pending và phục hồi cùng job/input, không thêm batch hoặc gọi lại model. Filesystem không hỗ trợ hard link dừng I/O, không fallback.

Kết quả sau sửa: **240tests:OK,28.391giây**; nhóm19tests đường file OK8.019giây. Ba regressions mới tiêm lỗi sau partial write thật, flush thật và fsync thật cho cả requests/templates/responses. Assertions kiểm final target chưa tồn tại, temp được dọn, request/template/input gốc còn nguyên, pending/stop_reason/counts đúng và phục hồi cùng target.47file bảo vệ ngoài5file source/test baseline đã được phép sửa giữ nguyên hash. Chưa glossary/model/dữ liệu thật; finding phục hồi I/O đã được kiểm độc lập xác nhận khép, không còn finding chặn trong phạm vi đường file/template đã rà.

Kiểm độc lập đã đối chiếu reader/guard/contract/template/manual metadata, primitive và assertions phục hồi I/O; parse code/6code cells, giữ hash5cell cũ cùng active/holdout và xác nhận guard thật đóng mà không đọc train hoặc tạo session. Kết quả240tests ở trên là log hồi quy triển khai đã được đọc, không phải suite chạy lại từ kiểm độc lập. Mốc đạt là kỹ thuật giao nhận file/template; producer finalized-train đã được bổ sung ở mốc file official sau đó; chưa chạy glossary/train thật hoặc mở bước dữ liệu.

### Official file pipeline, producer và bàn giao

Đã thêm official_files.py + scripts/phase01/dataset.py, không phụ thuộc run/runtime sinh cũ. Config processing-files.json chọn scope data/train/processed/official/manual-v1, tối đa4000file,262144byte/file và50cặp/batch; cap không là budget sinh. Python chỉ đọc file/danh sách được chỉ định; không gọi AI/UI/quét/chuyển file tự động.

Checkpoint accepted/counts/audit/status ghi atomic; input/source/target/hash pin theo từng file/entry, không hash toàn intake. Append file mới giữ binding/clean cũ; replay không cộng, bytes đổi dừng. Thiếu file/I/O/binding giữ pending, không giả rejection; contract lỗi cả batch hoặc validzero-progress dừng, phần file chưa xử lý báo riêng. Rawsave đã tái dùng immutable_bytes, có tiêm lỗi partial write/flush/fsync và phục hồi cùng raw/intake.

Finalize đọc lại raw và đối soát cùng cleaner→accepted/counts/audit, chỉ ghi khi không pending/stop và integrity đạt. Producer data/train/finalized/manual-v1.json đúng contract reader glossary. Export train/validation/test riêng, full record/evidence/credit/binding, counts/audit và manifest cuối; V/T giữ nguyên active membership, không split lại. Partial export có thể phục hồi cùng bytes/hash. Chỉ có code được kiểm, chưa có artifact thật. API legacy real_train vẫn chặn để không mở lại run cũ.

Kiểm thực:20tests mới official_file đạt3.115giây, hồi quy toàn260tests đạt31.046giây. Sau bổ sung readback audit export cuối, chạy lại20tests đường official:OK3.191giây. Bao phủ file1→thiếu→file2/append intake→exact trong/xuyên batch/holdout→replay/resume→finalize producer→glossary reader→export/credit bất biến, lỗi input/path/action/hash/pending/zero/contract/overquota/budget/I/O; fixture viết tay dưới tests/.synthetic_runs. Notebook cell7 gọi cùng API qua phase01.demo_dataset, output thực quota2/group,6train/3validation/3test fixture; không dùng fixture làm dữ liệu thật hoặc tự nhận runtime.

Parse53Python,136link/anchor local hợp lệ;45file baseline ngoài7source/test đã được phép sửa giữ nguyên hash, gồm config thật/active/lock/checkpoint lịch sử. Năm code cells cũ/output/metadata notebook còn nguyên, sáu cell trước không đổi source/output, thêm cell7 official-file. Thư mục synthetic đã dọn. Năm actionsfalse/dispatchfalse; không có run/file finalized/export official thật, không glossary/model/train thật, không8th/Student/Git/web/install. Bản kỹ thuật đã đạt kiểm độc lập cuối trong phạm vi đã rà; không đồng nghĩa đã chạy dữ liệu thật hoặc dataset hoàn tất.

#### Sửa binding intake theo alias path

Đã canonical hóa API spec ngay khi nhận, dùng cùng ref canonical cho mở raw/lookup intake/pin binding/replay; không mutate input caller. _raw cũng dùng ref canonical, checkpoint đã pin alias không canonical dừng để đối chiếu, không tự sửa hoặc repin. Không còn bỏ qua entry intake đã có do backslash/./separator lặp.

Kết quả sau sửa:22tests official OK4.279giây, FULL262tests OK33.513giây. Hai regressions mới kiểm ref chuẩn và3alias: metadata đúng pin cùng intake entry, replay một job/không đổi checkpoint; source/target/hash sai đều dừng local/pending như ref chuẩn, không accepted hoặc fake AI rejection.45file bảo vệ theo baseline vẫn nguyên hash,5actionsfalse/dispatchfalse; chưa model/dữ liệu thật. Finding alias đã được kiểm độc lập xác nhận khép; phần notebook tùy chọn cũng đã được đối chiếu và xác nhận đạt.

#### Notebook optional official có tham số file

Đã thêm Markdown index16 và code index17 (cell code thứ8, id official-file-manual-run). Cell fixture index15 giữ riêng. Cell optional nhận THU_MUC_OFFICIAL, RAW_REFS_OFFICIAL, NGUON_TIEP_NHAN, GIOI_HAN_TARGET và một THAO_TAC_OFFICIAL (process/status/finalize/export). Mặc định CHAY_OFFICIAL=False chỉ in hướng dẫn/tham số, ket_qua_official=None; không gọi data API/I/O, không đổi action hoặc tạo file. Khi người dùng chủ động bật, cell gọi trực tiếp đúng một API hiện có, không thuật toán/wrapper mới hoặc tự nối thao tác.

Hai regressions mới tại tests/phase01/test_official_files.py:339/354 kiểm False với Path.open/mkdir/dataAPI bị chặn, và True chỉ trên project fixture/danh sách input cụ thể. Assertions chặn tự-finalize/export sau process, tự-export sau finalize hoặc re-finalize khi export; status không đổi checkpoint. Không chạy True trên ROOT thật. Bảy cell code/output trước giữ nguyên, năm cell gốc vẫn đúng baseline; output cell mới là lần thực thi False thật.

Kết quả24tests official OK5.014giây; FULL264tests OK35.063giây. Notebook/8code cells parse được, fixture đã dọn,5actionsfalse/dispatchfalse. Code binding/finalize/export giữ nguyên bản đã rà; chưa model/dữ liệu thật; kiểm độc lập cuối đã đạt cả notebook tùy chọn, không còn finding chặn trong phạm vi đã rà.

Kiểm độc lập cuối đã đọc code/contract/guards/tests/helper/docs, kiểm riêng alias intake trong bộ nhớ và thực thi chỉ nhánh notebook False với mock Path.open/mkdir/bốn API. Đã đối chiếu53Python/8code cells,136link local, hash5cell/output gốc cùng5artifact active/holdout và guard trước data I/O. Kết quả24official/264full là log kiểm triển khai đã được đọc, không phải suite chạy lại bởi kiểm độc lập. Không xác nhận chất lượng nghĩa hoặc tốc độ trên corpus thật từ fixture.

Điểm dừng ở mốc kiểm kỹ thuật ngày30/11/2026, trước giai đoạn raw72k: đủ mốc để chuẩn bị raw ở bước được giao sau này; chưa sinh/nhận raw thật, chưa xử lý train/glossary thật hoặc tạo finalized/export thật. Các folder raw official vẫn trống, các đường run/finalized/export cấu hình chưa tồn tại. Năm actions=false, dispatch=false; holdout final-v2, run/budget/trial lịch sử giữ nguyên. Không tự mở bước dữ liệu.

### Helper ghi draft raw72k — 01/12/2026

Đã thêm generated_raw.py/scripts/phase01/raw.py cho stdin UTF8, target caller và count1..requested<=50, cap256KiB/file/tổng4000file task. Quyết định hiện hành cho phép RAW trùng nội dung; helper không loại/chặn duplicatepair, không đọc payload raw khác/lập duplicateindex, không cleaner/NFC/literal/A/nghĩa/holdout/corpus/trial/accepted. Chỉ đếm metadata tênfile task trong3folder, dùng chung writer/temp atomic immutable/readback. Không intake/hash/envelope/job/checkpoint hoặc gọi model.

FileID/đích khác payload vẫn dừng, samepayload reuse giữbytes. Raw đầu ra nguyên bản, duplicate/trật tự/text đều giữ; sốraw không là clean. Schema/group/ID/UTF8/count/byte và I/O lỗi có mã riêng. Các giới hạn/guard hiện có giữ nguyên, không sửa raw0044 hoặc các raw đã lưu.

9tests helper mới:49hợplệ giữ49, duplicates trong/xuyênfile vẫngiữ, không đọc nội dungrawkhác, fileIDconflict, malformed/schema/group/count/UTF8, closedaction/cap/sharedwriter và phục hồi partialwrite/flush/fsync. FULL273tests OK34.771giây. Fixtures giả, không đọc/sửa raw thật hoặc gọi model;5actionsfalse/dispatchfalse. Helper đã đạt kiểm độc lập chỉ đọc trong phạm vi schema/count/duplicate policy/path/immutable/writer/assertions đã rà; không còn finding chặn. Kiểm độc lập đọc code và9test methods, không chạy lại suite; kết quả273tests ở trên là log hồi quy triển khai. Chưa tự chạy helper trên draft thật hoặc mở pipeline official; mốc đạt không xác nhận chất lượng nghĩa hoặc accepted-clean.

### Đóng gói draft list trước công bố raw

Helper có thêm mode explicit --pack-pairs, stdinJSONarray chưa thành batch, caller giao firstID/group/trần<=50/remaining. Chia nguyên thứ tự thành file<=trần, IDs kế tiếp xác định; schema FILE không đổi. Defaultonebatch vẫn từchối51, không tự cứu response/job bịpipeline từchối. Không bỏ/normalize/lọctrùng hoặc tựtínhquota từrawkhác.

Kiểm hết list/bytecap/remaining/IDoverflow/conflict/filecap trước ghi, một writer chung. PartialI/O giữ file đã công bố, report từngfile saved/reused/io_unconfirmed/not_attempted vàcount chưa xác nhận=None. Phục hồi cùng draft/IDs/remaining ban đầu, reusekhôngoverwrite; new_pairs là delta filetạo mới trong lần gọi, saved_pairs gồmreuse, không cộng lại theo từngfileID. Không manifest/job/checkpoint/registry mới.

Kết quả sau xử lý JSONnonfinite:15tests helper OK1.161giây, FULL279tests OK37.064giây. Assertions51→50+1 nguyênUnicode/nháy/backslash/duplicates, strict51 vẫn lỗi, badtail/remaining/overflow/conflict/cap trướcpublish, partialI/O+sameinputrecall giữ file hợp lệ và chỉ tạo phần còn thiếu; NaN/Infinitystdin báo JSON_INVALID/exit2 trướcwrite, không traceback. Guard/config/actions/dispatch không đổi; không đọc/sửa raw thật, không model/clean/holdout/run/budget/corekhác. Bản code đã đạt kiểm độc lập chỉ đọc trong phạm vi đóng gói: không còn finding chặn. Kiểm độc lập đọc helper/CLI/assertions và xử lý JSONnonfinite, không chạy lại suite;15helper/279full là log hồi quy triển khai. Không mở thêm scope code hoặc chạy helper/pipeline thật trong lượt xác nhận này.

### Làm rõ General và mô tả raw hiện hành — 01/12/2026

Mô tả General theo WORKFLOW: ngôn ngữ đời thường. Cặp vẫn cần tự đủ nghĩa/ngữ cảnh. IT communication/technical, quota/model/seed/limits không đổi; không tuyển nghĩa hoặc gán nhãn lại raw/holdout đã có.

Trạng thái raw hiện hành đọc tại [dataset ver 1](../../../data/datasets/dataset_ver_1/README.md); raw không đồng nghĩa clean. Helper raw72k không tạo intake; intake chỉ thuộc API save_raw_response nếu được dùng. Accepted-clean official vẫn0, chưa mở làm sạch.

Lượt này chỉ sửa prose/rule hiện hành. Không sửa generation.RUBRIC: chuỗi runtime cũ được so trực tiếp với rubric đã pin ở load_run, cần giữ nguyên để không phá binding lịch sử. Nguồn sinh thủ công theo WORKFLOW cập nhật. Không đổi code/config/state/dữ liệu hoặc chạy suite/pipeline/model/web.

Phần General sinh tiếp ưu tiên bối cảnh Việt Nam, đặc biệt Hà Nội và các địa danh, với chủ đề đời sống đa dạng. Đây là định hướng sinh tiếp, không xác nhận tỷ lệ của dữ liệu đã có; quota và file cũ giữ nguyên.
