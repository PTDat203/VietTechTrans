# Triển khai Phase 1

## Thành phần

| File/module | Trách nhiệm |
|---|---|
| contracts.py, configuration.py | Kiểu dữ liệu, kiểm config và giới hạn. |
| accepted_source.py, holdout_reader.py, holdout.py | Map accepted nguồn, kiểm quyền/binding, chọn và khóa holdout. |
| generation.py, train_runtime.py | Request, checkpoint, giao nhận batch và ngân sách hữu hạn. |
| text_checks.py, audit.py, processing.py | Kiểm cơ học/literal/NFC/exact, audit, commit/count và export. |
| official_files.py, scripts/phase01/dataset.py | Xử lý file official theo danh sách chỉ định, scope append theo file, finalize/producer và export riêng từng split; không dùng runtime sinh cũ. |
| raw_files.py, scripts/phase01/trial.py | Lưu raw không ghi đè; đọc thư mục trial, dùng cùng clean_pairs, ghi checkpoint/clean/audit riêng. |
| storage.py | JSON chuẩn hóa, checksum, một writer và ghi atomic. |
| glossary_batches.py, scripts/phase01/glossary_prepare.py | Luồng hiện hành: nhận clean đã pin, lọc hai group IT, chia batch nguyên câu và tạo template/version/manifest để gửi thủ công lên Codex. Không gom ứng viên hoặc gọi AI; bộ cập nhật gói kiểm/gộp output riêng. |
| glossary.py, glossary_files.py, scripts/phase01/legacy_glossary.py | Luồng gom ứng viên schema3 cũ, giữ riêng cho lịch sử/hồi quy. read_finalized_train được dùng chung để kiểm đầu vào clean; không dùng receive/process cũ cho clean batch mới. |
| glossary_package.py, scripts/phase01/glossary_update.py | Nhận output clean batch đúng thứ tự; kiểm schema/version/nguồn/định nghĩa, khóa language+term chuẩn hóa, chỉ thêm mục mới; raw/delta bất biến và package.json commit atomic cuối. |
| scripts/phase01/sources/import_git_communication.py | Nhập riêng nguồn Git đã chỉ định, không đổi nhãn. |
| scripts/phase01/sources/import_remaining_accepted.py | Nhập accepted real ManyThings/SUMO đúng hai group; credit từng cặp hoặc full source notices, không chọn holdout. |
| source_po.py, scripts/phase01/sources/collect_gnome_po.py, scripts/phase01/sources/collect_debian_guide.py, scripts/phase01/sources/collect_gnu_po.py | Thu thập PO đúng snapshot/release, giữ original/pin/credit, thống kê ứng viên chưa duyệt; không gán group hoặc accepted. |
| source_po.validate_review_response, scripts/phase01/sources/check_source_review.py | Kiểm quyết định theo đúng source/range/request local; pending không tính reviewed, quality_accepted chưa là accepted đủ quyền/eligible. |
| scripts/phase01/sources/collect_rights_headers.py | Giữ metadata credit/license/title GNOME; với ứng dụng chỉ đối chiếu đúng locator/EN literal/header tại commit đã pin, không suy chất lượng/eligible hoặc đoán mapping mơ hồ. |
| public_source.py, scripts/phase01/sources/process_public_review.py | Map quyết định hợp lệ và quyền từng unit thành real tại9th, giữ locator/credit/binding riêng; tái dùng cleaner nguồn, không chọn holdout. |
| scripts/phase01/sources/expand_public_holdout.py | Hợp nhất mỗi nguồn một clean/audit đã pin từ local, dùng expand_holdout hiện có, chọn mới từ toàn pool eligible; thiếu chỉ ghi report, đủ mới ghi projection/lock và kiểm đọc lại. |
| scripts/phase01/legacy_generation.py | Các thao tác prepare/sent/receive/process/status/pause; receive chỉ ghi nhận raw, process gọi riêng. |

## Contract dữ liệu raw

Request gồm batch_id, group, requested_pairs và rubric chung. Response chỉ có batch_id và pairs; mỗi pair chỉ en, vi, group. Group phải khớp request; số pair từ 0 đến requested_pairs.

Python pin target trước khi đọc response, giữ hash request/rubric và binding local trong job. Response.batch_id chỉ để đối chiếu; không gửi hash trong payload hoặc từng pair. Response sai contract bỏ toàn batch, không cứu riêng pair hoặc sửa JSON.

Với raw thủ công đã có, caller chỉ định target và nguồn tiếp nhận rõ ràng. save_raw_response ghi nguyên bytes UTF-8, đọc lại và đối chiếu; intake.json giữ target/hash/counts/nguồn, generation_job_ref=null. Đây là binding lúc tiếp nhận, không là bằng chứng pin trước sinh. API này hỗ trợ hai scope trial/official riêng. Dataset ver1 đã được xử lý bằng manifest/file official; raw thủ công không được giả là job pin trước sinh.

## Nguồn holdout

Dataset dùng số lượng thực tế theo [WORKFLOW](WORKFLOW.md). Lock600/900 đã ngừng hiệu lực hiện hành và chỉ còn là lịch sử. active_holdout.json hiện ready, trỏ lock mới đủ4000/4000 tại80k-v4/final-v2. Khi kiểm nguồn, thống kê eligible unique theo group và split; không dùng tổng projection thay số đủ điều kiện. Giữ nguyên file/binding cũ, tạo phiên mở rộng riêng; đường dẫn và kết quả thực tại [STATUS](STATUS.md).

Checkpoint Core8 v4/accepted v3 được kiểm project, payload hash, source/inventory và rights block. coverage_stratum map sang group; pair_id kiểm theo actual EN/VI. Chỉ accepted real, đúng mục đích/quyền split; development không test. Không hợp nhất alias để mở quyền.

Pin gốc revision 666 giữ nguyên. Git bổ sung qua refs/checksum clean/scope/credit riêng; đối chiếu lại nội dung, nhãn, locator, development và rights theo checkpoint gốc. Lock giữ evidence của các cặp đã chọn, gồm full credit/license cần thiết; sau lock sử dụng membership local, không phụ thuộc đọc lại nguồn.

Projection có thể giữ supplement_bindings cho nguồn công khai được duyệt tại9th: mỗi source có project_ref/snapshot_sha256/review_sha256/rights_sha256 riêng. Đây không là thay pin checkpoint8th hoặc giả lịch sử accepted8th. Sampler kiểm project từng source theo binding khai báo; quyền/credit/binding nguồn mới phải được giữ trong evidence các cặp được chọn. Projection/lock thật cùng report/inputs đã có tại80k-v4/final-v2; các source binding và full selected evidence được đọc lại hợp lệ.

Nguồn công khai có candidates gốc bất biến; quyết định theo index phải khớp source/range/request đã pin. quality_accepted chưa là accepted đủ quyền; missing/pending hoặc response sai contract không được cộng reviewed/accepted. Quyền thiếu là pending, lỗi file/checksum/binding dừng. Chỉ nguồn mới dùng normalize=True của cleaner để NFC ngoài literal; accepted8th mặc định vẫn phải bất biến. Reader chỉ đối chiếu9703cặp và bằng chứng local đã giữ tại9th, không mở lại checkpoint8th. Nếu Git đã nằm trong projection cha, giữ full COPYING/README/credit/binding cũ khi clean nhập trước chỉ chứa đúng copyright_header tương ứng; record/quyền/locator khác thì dừng.

Khi xử lý nguồn công khai kế tiếp, truyền --reference-clean cho đúng clean/audit của nguồn trước đã duyệt. Không tự quét thư mục processed, không đọc hai phiên của một source hoặc tự dùng source hiện tại làm reference. Checksum/project/snapshot phải khớp; references tham gia cùng kiểm exact hai vế, không hợp nhất quyền/development.

Projection và lock là hai output bất biến, atomic từng file. Chỉ lock hợp lệ mới xác nhận membership hoàn thành. Dữ liệu thật của 8th chỉ đọc; không import core8 hoặc copy corpus/jobs/cache.

holdout.expansion và prepare_holdout_expansion giữ để đọc lịch sử/mô phỏng kế thừa, không cấp lock hiện hành. Đường hiện hành dùng expand_public_holdout.py với expand_holdout(..., parent=None): giữ pin cha chỉ làm bằng chứng, không giữ membership/split cũ. Chọn mới theo quota4000/4000 và seed20261129 từ toàn pool eligible.

configs/phase01/active_holdout.json là binding hiện hành: schema_version/status/membership_ref/membership_sha256. Pending giữ hai ref/hash null; ready chỉ được ghi sau khi lock được đọc lại và kiểm checksum. Train/process trial từ chối trước I/O khi active pending; run/trial cũ chỉ đọc bằng binding lịch sử, không reset hoặc chạy tiếp. Cấu hình declared ready chưa thay cho kiểm file thật.

Nguồn công khai đã duyệt có đường local riêng trong expand_public_holdout.py: inputs giữ pin lock cha/base local và danh sách source_id/clean_ref/clean_sha256/audit_sha256. Reader kiểm scope phiên, provenance, binding và exact; không đọc lại8th hoặc gộp quyền của alias. Cần execute và action holdout như reader hiện có; không tự mở action. Output chỉ dưới80k-v4, bất biến và đọc lại checksum/counts; đủ mọi quota mới cập nhật active binding. Các phiên cũ giữ nguyên; khi thiếu không ghi projection/lock.

Quyền bổ sung dùng response được caller chỉ rõ: Coreutils với rights-supplement-response.json, EDS với eds-additional-rights-response.json; mặc định không tự chọn quyết định mới theo response. Coreutils kiểm notice bổ sung lại từ chính member của archive đã pin, giữ header cũ. EDS chỉ623index có exact parent proof và policy đã pin, đối chiếu lại archive/header/literal; ngoài scope vẫn pending. Đường evidence lấy từ request local, không từ mô tả tham chiếu trong response; raw phản hồi giữ nguyên, audit ghi ref/hash và phần mô tả phụ không dùng cho binding. Không sửa dữ liệu hoặc tự cấp quyền cả PO.

Accepted bổ sung dùng clean_accepted_records chung cho cơ học/exact/URL-email, không normalize lại text để cứu. Trước map, nguồn ManyThings lấy attribution ở đúng các ordinal cần dùng, kiểm actual normalized pair và hash snapshot; các dòng khác chỉ tham gia hash, không parse/copy corpus. SUMO đọc credit header và giữ full LICENSE/README theo hashes metadata. Payload gốc accepted và metadata nhập giữ riêng; sampler đối chiếu lại records/scope/credit với checkpoint đã pin. Credit từng pair được giữ cùng full source notice khi cấp membership.

Danh mục dataset chính thức theo [data/README](../../../data/README.md#dataset-thực-sự-góp-vào-8000-cặp-thật); chỉ nguồn có cặp trong lock mới là nguồn của kết quả. Đường train hiện hành đọc active binding và membership/evidence local, không đọc lại8th. Các adapter/collector tạo nguồn là công cụ chuẩn bị/lịch sử, không phải bước phải chạy lại trước mỗi batch train.

## Xử lý và lưu trữ

Quy trình chuẩn theo 10 bước [WORKFLOW](WORKFLOW.md). Normalization hiện dùng core9-literal-nfc-v1; exact dựa trên cả EN và VI. Mẫu URL/email không mở rộng thành bộ xét nghĩa/ngữ cảnh.

Checkpoint v2 giữ targets/limits, holdout binding, jobs, accepted, counts và audit. Một pending batch/một writer; accepted/status/counts/audit ghi cùng checkpoint. Lỗi local giữ pending; batch terminal replay không đếm lại. Số chưa biết giữ null, không thay bằng requested_pairs hoặc PASS.

Reader lịch sử đọc target đã pin trong run; writer vẫn từ chối lấy run quota cũ cho policy mới. Replay trial cũng giữ quota/binding tại lần thử, không viết lại report cũ theo giá trị mới.

Giới hạn run cũ: tối đa 50 cặp/batch, 300 batch, 21600 giây hoạt động cộng dồn, request cùng rubric tối đa 16384 byte UTF-8. Run cũ là lịch sử; không reset ngân sách hoặc sửa checkpoint để vượt trần. Phạm vi/budget sinh mới cần được xác định trước chạy; lượt này chưa sinh train. Thời gian qua resume không được reset; thời gian tạm dừng kiểm tra không tính vào hoạt động.

## Xử lý thử từ thư mục

process_trial là đường kiểm thử đã dùng cho150cặp, được kiểm bằng fixture độc lập. Dữ liệu thử đã chuyển nguyên byte sang [folder riêng](../../../data/_thu_nghiem_co_the_xoa/README.md); không chạy lại bằng scope hoặc binding mới. Folder lưu trữ này không là input của process_trial hoặc pipeline official. Không đưa cặp thật vào SyntheticWorkspace.

result.json commit atomic clean/status/counts/audit theo batch; lỗi local giữ pending, không giả reject. Contract lỗi bỏ toàn batch rồi dừng; accepted_delta=0 dừng. clean.json/report.json đọc từ checkpoint, giữ result hash; lỗi ghi các bản này có thể phục hồi từ result.json. Chạy lại cùng binding không cộng trùng; thay input/scope thì dừng, không repin. Trial không phải export/freeze hoặc train chính thức.

Đọc lại báo cáo thử đã lưu tại [report.json](../../../data/_thu_nghiem_co_the_xoa/processed_trial/report.json). Metadata bên trong giữ nguyên đường dẫn và quota của lần thử; vị trí mới tra README dữ liệu thử. Không lấy report này làm tiến độ official.

## Luồng hiện hành và phần giữ lịch sử

Nguồn PO release GNU/GNOME có bước thu thập riêng: original và metadata pin được lưu trước parsing. Bộ đọc hỗ trợ context, multiline, fuzzy/plural/obsolete và previous text của obsolete entry; không sửa bản dịch để parse. Snapshot local thay bytes thì dừng, không tải đè để che sai binding. Chỉ tạo candidates group=null, acceptance_status=unreviewed và audit cơ học/exact với9703cặp nguồn đã xác minh. Không đưa chúng vào accepted_source/holdout.supplements hoặc giảm quota thiếu. Debian chỉ đọc PO vi/notice trong archive đã đối chiếu SHA256 với DSC, không extractall/build/install.

finalize_train/export_dataset và luồng glossary schema3 là legacy/synthetic, vẫn giữ guard và bằng chứng riêng. Luồng official đã xử lý/chốt/xuất dataset ver1 thật:71.791train+4.000validation+4.000test. Glossary clean batch schema2 đã chuẩn bị240batch và nhập50batch; reader hiện hành chọn v50/r02 qua active_glossary.json,3.105mục/complete=false. Kiểm cơ học và sửa có phạm vi không chứng minh nghĩa toàn bộ; luồng legacy chưa chạy thật không được dùng làm trạng thái cho luồng hiện hành.

## Bố trí file

- data/holdout/: projection, lock và scope nguồn gốc, chỉ làm lịch sử; active ref riêng ở configs/phase01/active_holdout.json.
- data/holdout/80k-v1/eligibility.json: báo scope ban đầu, giữ nguyên.
- data/holdout/80k-v2/{source-review,eligibility}.json: báo nhập/eligibility sau nguồn bổ sung; chưa có projection.json/lock.json vì thiếu quota.
- data/holdout/80k-v3/eligibility-gnome-0900.json: pool sau402GNOME clean, chưa chọn/khóa mới.
- data/sources/review-20261130-v2/: quyết định, metadata quyền, errors và processed/gnome-reviewed-0900/{clean,audit}.json; chưa bao gồm cặp chưa duyệt hoặc batch lỗi.
- data/sources/review-20261130-v3/: kế thừa verdict đã pin, tiếp target chưa xử lý; processed/gnome-complete và debian-through-0475 giữ clean/audit thật. Không giao lại range lỗi900–999.
- data/sources/review-20261130-v4/v5/v6/: request/metadata quyền riêng cho Wget/Coreutils/Tar; clean theo mốc thực tại STATUS. Notice bổ sung Coreutils giữ file riêng, không thay header cũ; chỉ dùng quyết định quyền mới khi được giao rõ.
- data/holdout/80k-v4/final-v2/{eligibility,projection,lock}.json và inputs-final-v2.json: phiên hiện hành4000/4000; interim chỉ là mốc lịch sử.
- data/sources/git-core-vi-s01/: accepted-original, clean, scope, credit, audit nhập nguồn.
- data/_thu_nghiem_co_the_xoa/raw_trial/:3response thử nguyên vẹn theo group và intake.json.
- data/train/raw/official/<group>/<batch_id>.json:1.907file/72.000raw đã được manifest dataset_ver_1 pin; không sửa bytes.
- data/_thu_nghiem_co_the_xoa/processed_trial/:result.json,clean.json,report.json thử nghiệm; ghi_file_thu/ giữ file thử ghi5cặp. Cả folder thử tách khỏi official, có thể xóa khi không cần.
- jobs/phase01/train-run/: checkpoint/response zero_progress lịch sử, không reset hoặc nhập vào scope official.
- tests/.synthetic_runs/: dữ liệu giả lập tạm, không chứa cặp thật.
- exports/phase01/manual-v1/: đã có train/validation/test/audit/manifest thật.

Cấu hình tại [configs/phase01](../../../configs/phase01/README.md); hiện trạng và bằng chứng kiểm tại [STATUS](STATUS.md).

## Cập nhật credit của membership đã khóa

local_base giữ full source credit ở attribution từng cặp nếu attribution riêng; không để notice chỉ ở evidence không được tham chiếu. Hash clean/scope/credit gốc vẫn phải khớp, supplement_bindings giữ refs/hash đã pin.

expand_public_holdout.py --preserve-membership --execute chỉ chạy khi mọi actions/dispatch đóng. Inputs local thêm preserved_membership_ref và preserved_membership_sha256. Runner kiểm toàn pool record/sourcepins/quota/seed/purpose không đổi, gọi refresh_holdout_evidence giữ nguyên mọi record/split và quyền, rồi ghi phiên mới/readback trước active ready. Không gọi sampler, không ghi đè phiên trước. Eligibility cũ được kế thừa với cờ membership_unchanged/sampling_performed rõ ràng.

Phiên hiện hành: data/holdout/80k-v4/final-v2/{projection,eligibility,lock}.json, inputs-final-v2.json. Phiên final và inputs-final.json trước đó là lịch sử nguyên bytes. Trial/run cũ không tự chạy lại theo binding mới.

## Đối chiếu code và notebook ngày30/11/2026

Các ghi nhận dưới đây thuộc mốc triển khai cũ; luồng schema3 và lam_sach.ipynb là lịch sử. Trạng thái hiện hành dùng sáu notebook và clean batch schema2 bên dưới, không thay quy trình10bước:

- raw_files.save_raw_response lưu trial/official bằng immutable_bytes/temp atomic; process_trial chỉ giữ trial riêng. official_files.process_official nhận từng file/danh sách chỉ định, không quét folder và không pin toàn intake.
- processing.finalize_train/_dataset vẫn từ chối legacy real_train để không mở lại run cũ. official_files.finalize_official/export_official đã có producer và writer split, đã kiểm fixture và xuất dataset ver1 thật, giữ records/evidence holdout.
- glossary.collect_candidates/prepare_glossary_batch/receive_glossary_response/process_glossary_response/export_glossary đã kiểm synthetic. Nhận raw tách process, request/hash/target local; batch lỗi không commit một phần, pending không tự retry, resume không viết lại complete. Đã có workspace/CLI giao nhận file, kiểm trên project giả; đã có producer finalize_official nối reader, đã có artifact finalized-train schema2; luồng glossary schema3 chưa chạy thật. Không coi file/config hoặc response fixture là bằng chứng Luna. Config/checkpoint/export schema3 bỏ sense và ngữ cảnh; giữ một mục/ngôn ngữ+term và metadata nguồn, chi tiết tại [GLOSSARY](GLOSSARY.md).
- Notebook lịch sử lam_sach.ipynb có11code cells:8cell minh họa/tùy chọn,3cell replay (mặc định tắt), report clean lịch sử và viewer export. Cell official tùy chọn (index17, id official-file-manual-run) mặc định CHAY_OFFICIAL=False chỉ in tham số/hướng dẫn, không I/O dữ liệu. Cell fixture index15 dùng phase01.demo_dataset; cell official nhận project/raw_refs/nguồn/trần target và một thao tác process/status/finalize/export, gọi trực tiếp cùng API khi chủ động bật. Không tự bật config hoặc nối thao tác. Hai ô cuối hiện đọc báo cáo clean lịch sử và gói export; replay clean trước finalize giữ trong snapshot lịch sử, ô replay hiện hành tắt. Đã finalize/export; ghi nhận notebook lịch sử này không mô tả gói glossary hiện hành.
- configuration còn buộc thiết lập model viết/kiểm code; train_runtime còn điều phối giao nhận phiên sinh. Đây là phần vận hành bên ngoài cần tách khỏi pipeline xử lý raw có sẵn, không là phương pháp dự án. Không xóa dấu nguồn trong PairRecord hoặc sửa lịch sử để che dữ liệu sinh.
- Adapter chuẩn bị nguồn còn tham chiếu đường dự án gốc; luồng train đọc lock local. Không thêm phụ thuộc dự án cũ vào code mới hoặc đổi wire fields/pin lịch sử chỉ để đổi tên.
- Các module/hàm chưa có giải thích tiếng Việt đồng đều. Các comment tại bước xử lý chính đã có, nhưng chưa thể coi toàn bộ code/notebook sẵn sàng trình bày Phase1 hoàn chỉnh.

Các action hiện đóng. Finalized-train đã có sau mốc xuất dataset; chưa chạy glossary. Contract raw/holdout, các action, run/budget và dữ liệu đã khóa giữ nguyên; thay đổi glossary và minh họa notebook chỉ được thực thi bằng synthetic.

## Xử lý file official và bàn giao

Cấu hình [processing-files.json](../../../configs/phase01/processing-files.json): scope `data/train/processed/official/manual-v1`, tối đa4000file trong toàn scope, mỗi file tối đa262144byte và target tối đa50cặp. Đây là cap xử lý raw, không phải số clean bắt buộc hoặc quyền/budget sinh. Số trong policy là kế hoạch ban đầu; counts bàn giao tính từ dữ liệu thực tế. Config/scope/active holdout pin sau khởi tạo, đổi thì dừng, không reset để vượt trần.

[dataset.py](../../../scripts/phase01/dataset.py) có `process`, `status`, `finalize`, `export`, nhận `--project-root` và `--execute`. Process nhận một hoặc nhiều `--file data/train/raw/official/<group>/<batch_id>.json`, `--received-from` và `--requested-pairs` (trần mặc định50, không phải số thực sinh). Target suy từ đường file caller chọn và tham số, không chọn theo response. API `input_spec` hỗ trợ target riêng trong danh sách `process_official(project_root, inputs, execute=True)`. Nếu đã lưu qua intake, target/nguồn/hash phải khớp entry tương ứng. Không bắt người dùng tạo job sinh hoặc fake lịch sử pin trước AI.

Hoặc chọn đúng một `--manifest data/datasets/dataset_ver_1/manifest.json`; không trộn với `--file`, nguồn/target riêng. API tương ứng: `process_official(project_root, manifest_ref="data/datasets/dataset_ver_1/manifest.json", execute=True)`. [raw_manifest.py](../../../src/core9/phase01/raw_manifest.py) kiểm checksum manifest, schema/project/stage, ref canonical đúng official/group/batch, unique ID, count1–50, hash bytes, thứ tự và tổng kiểm của toàn danh sách trước ghi processing. Không quét folder, không đọc trial hoặc nhập file mới tự động. Kiểm lại hash khi đọc từng batch sau preflight; thay bytes dừng pending, không repin. Replay manifest có thể đi qua file đã commit để phục hồi đúng file pending, không đếm lại. Report ghi ref/payload hash manifest đã chọn; checkpoint vẫn pin từng raw/intake entry như luồng file hiện có.

[dataset ver 1](../../../data/datasets/dataset_ver_1/README.md) chỉ là gói raw chưa xử lý: manifest schema1, kind=raw-dataset, stage=raw_unprocessed, entries gồm raw_ref/batch_id/group/received_pairs/raw_sha256; received_from giữ nguồn tiếp nhận thủ công, runtime_verified=false/generation_job_ref=null. Không chứa holdout, không ghép pairs thành batch lớn. Hàm `package_raw` nhận danh sách refs do caller chọn, giữ thứ tự group→filename, dùng writer raw chung và ghi manifest/README bất biến; không chạy cleaner hoặc sửa raw. Mỗi lần tiếp nhận chỉ dùng --file hoặc manifest được chỉ định, không ghi lại gói đã pin.

Processing/status chỉ cần action processing, không generation/UI/runtime/dispatch; finalize/export cần thêm action export. Holdout/glossary/generation đóng, dispatch đóng. Guard execute/action/active trước I/O dữ liệu. Config thật hiện5actionsfalse,dispatchfalse. Đường official đã chạy dataset ver1 thật và đã chốt/xuất; lượt đồng bộ tài liệu này không chạy lại dữ liệu.

State `manual-v1/state.json` giữ scope/targets/limits/active holdout, accepted, order, từng batch input/sha/binding/status/counts/audit, stop_reason/finalized. `report.json` là bản dẫn xuất; checkpoint mới là nguồn thật nếu ghi report lỗi. Không pin hash toàn intake: chỉ giữ pin entry đã dùng, file mới append không làm đổi batch cũ. Không tự quét/thêm file; mỗi lần user chọn file hoặc danh sách, chỉ danh sách đó được đọc. Bổ sung source input sau xử lý vẫn giữ accepted/counts/exact cũ. Một writer, commit accepted/status/counts/audit chung atomic; raw chỉ đọc.

Khi I/O/binding lỗi, batch giữ pending (hash có thể null nếu chưa đọc được input); không chuyển file khác, không fake rejection. Sau khi pin được raw thì bytes đổi dừng, kể cả replay terminal. Contract sai bỏ toàn batch và stop; count không đọc được giữ null, không dùng requested_pairs. Zero-progress hợp lệ stop; file chưa xử lý được báo riêng, không tính rejected. Không cắt raw hoặc chặn theo số kế hoạch. Replay không cộng lại, file limit tính cả pending/contract lỗi. Các điểm dừng không được reset bằng config mới.

Finalize từ chối rỗng/pending/stop/integrity lỗi; đọc lại raw đã pin, tái đối chiếu cùng cleaner và audit/accepted/counts theo thứ tự. Producer ghi `data/train/finalized/manual-v1.json` đúng finalized-accepted-train schema2 của [reader glossary](GLOSSARY.md#đầu-vào-finalized-train-cho-đường-file), chỉ accepted-train, không holdout/raw/job. Sau readback mới pin finalized trong checkpoint. Artifact thật đã có tại ref này: schema2,71.791accepted và counts thực tế đã đọc lại.

Export bất biến vào `exports/phase01/manual-v1/`: train.json, validation.json, test.json, audit.json và manifest.json commit cuối. Split giữ records/nguồn/context/development/permitted_uses/evidence/credit/bindings; validation/test giữ nguyên mọi record và evidence từ active lock. Một membership cho hai hướng, không random/split lại. Train evidence giữ nguồn tiếp nhận/raw hash/target, generation_job_ref=null/runtime_verified=false; không suy license/runtime đã xác minh từ dữ liệu thủ công. Counts thực tế/kế hoạch và các SHA nằm trong audit/manifest. Partial export có thể phục hồi cùng output/hash, khác nội dung thì dừng; chỉ có manifest hợp lệ và mọi hash/readback đạt mới coi bàn giao xong.

Đã có state.json/report.json thật ở scope manual-v1; finalized-train schema2 và các file export đã tạo, đọc lại hợp lệ. Run train-0001, budget/stop cũ, trial150 và lock/projection/pin/scope holdout hiện hành không đổi. Không gọi model/UI, không tự sinh hoặc tìm file bổ sung. Fixture/Notebook gọi cùng API, không nhân bản pipeline.

Ref API được chuẩn hóa canonical ngay khi nhận spec và dùng cùng giá trị để mở file, lookup intake, pin binding/replay. Alias backslash, ./ hoặc separator lặp không được làm bỏ qua intake entry đã có. Checkpoint đã pin ref không canonical bị dừng để đối chiếu, không tự sửa/repin lịch sử.

Cell official tùy chọn không thay cell fixture: mặc định status/CHAY_OFFICIAL=False, danh sách raw rỗng/nguồn trống là tham số chưa giao, không là dữ liệu hoặc kết quả thật. Khi bật vẫn chịu execute/action/binding của API; process xong không tự finalize/export. Nhánh True chỉ được kiểm với project fixture trong lượt này.


## Chuẩn bị glossary từ clean batch — 02/12/2026

Phương pháp hiện hành: AI hỗ trợ tìm và định nghĩa thuật ngữ IT. glossary_prepare.py nhận finalized clean train producer đã pin, qua read_finalized_train kiểm checksum/counts/quyền/unique; lọc hai group IT rồi chia nguyên cặp theo thứ tự nguồn. Không dùng _candidates hoặc nhận diện từ bằng regex trước AI. Câu đầu vào không bị sửa/cắt, General không vào batch.

Config glossary-batches.json độc lập với glossary.json cũ: mặc định200 cặp, thử tối đa500; toàn input<=131072byte UTF-8 gồm task, pairs, mẫu entry, response template và tên file đích. Cặp dài làm batch ít cặp hơn; một cặp không vừa thì dừng trước publish, không tự cắt hoặc bỏ cặp. Chuẩn bị file không phải lời gọi model và không mở budget/job cũ.

Input có schema_version/batch_id/version/task/pairs/entry_template/response_template/output_filename. Mỗi pair chỉ pair_id/en/vi/group. Response template có schema_version=2, batch_id, version và entries=[]; mỗi entry có language/term/translation/groups/definition_en/definition_vi. Translation là thuật ngữ tương ứng ở ngôn ngữ còn lại: en→vi hoặc vi→en; không liên kết các entry. Model kỳ vọng gpt-6-luna/low; metadata handoff=manual_codex_file_unverified/runtime_verified=false, không tự xác minh model qua file.

Ví dụ batch_id=clean-batch-000001, version=1: batches/clean-batch-000001.json, templates/glossary-v000001.template.json và expected output inbox/glossary-v000001.json. Không yêu cầu AI chép hash hoặc sửa template gốc. Người dùng gửi input thủ công lên Codex rồi lưu output đúng số batch; dùng glossary_update.py để kiểm/nhập gói chỉ thêm mới, không dùng legacy_glossary.py cũ để nhận output mới.

Code kiểm execute/action trước clean I/O, dùng action glossary và các action khác/dispatch đóng; nguồn chỉ dưới data/train/finalized, output chỉ trong data/glossary/<run_id>, không symlink/junction. Một writer; kiểm xung đột mọi file trước publish; ghi bất biến/readback và manifest cuối. Cùng nguồn/settings dùng lại bytes; đổi nội dung/hash/settings dừng, không đánh số lại hoặc chuyển/reset state.json cũ. Lỗi I/O trước manifest có thể phục hồi cùng đầu vào, giữ file đã công bố; manifest đã có mà thiếu file thì dừng để kiểm.

### Căn cứ chọn kích thước khởi đầu

200 cặp giảm số lượt gửi thủ công so với25/100; không phải giới hạn context đã xác minh của GPT-6 Luna/Light. Trần byte là giới hạn đóng gói, không tương đương trần token. Mức500 chỉ để thử trong phiên riêng, chưa được chứng minh giữ chất lượng trích thuật ngữ.

Mốc đo trước bổ sung translation: đã thử hàm đóng gói trên1000cặp giả mỗi profile, không gọi AI hoặc dùng corpus thật. Số byte/số batch trong bảng thuộc template trước đây; không phải phép đo lại schema2 hiện hành. Profile chỉ là độ dài chuỗi dựng để kiểm cắt batch, không là phân phối độ dài dataset:

| Profile giả | Trần cặp | Số batch | Cặp lớn nhất/batch | Byte lớn nhất/input |
|---|---:|---:|---:|---:|
| Ngắn | 200 | 5 | 200 | 68946 |
| Ngắn | 500 | 3 | 384 | 130918 |
| Trung bình | 200 hoặc500 | 8 | 136 | 130870 |
| Dài | 200 hoặc500 | 25 | 41 | 130662 |

Kết quả chỉ xác nhận giới hạn byte có hiệu lực và không mất/cắt câu. Cần thử đầu ra AI và độ đầy đủ thuật ngữ trước khi chốt mức chạy thật. Số batch được tính từ các cặp IT thực có và giới hạn byte của phiên. [Hướng dẫn kiểm ở nhiều kích thước context](https://developers.openai.com/api/docs/guides/optimizing-llm-accuracy).

Luồng schema3 cũ và các log kiểm trước đây bên trên là lịch sử triển khai, không là kết quả của clean batch mới. Không có clean batch/glossary thật được tạo trong lượt triển khai này.


## Gói glossary tăng phiên bản, chỉ thêm mới — 02/12/2026

**Phạm vi lịch sử:** phần này ghi việc triển khai package tại mốc02/12/2026. Câu “hiện chưa triển khai” về bộ tìm khớp bên dưới áp dụng cho mốc đó. Cập nhật08/12: matcher Python và lookup đã có ở Phase3; UI/API/tích hợp Phase4 chưa triển khai. Xem [trạng thái Phase3](../../phase03/current/COMPLETION.md). Nội dung package/schema và các bằng chứng của mốc02/12 giữ nguyên.

glossary_update.py nhận session/version/response-ref/execute. Giữ action glossary và các action khác/dispatch đóng; kiểm manifest/settings/source pin, batch/template hash và nội dung clean tương ứng. Chỉ nhận inbox/glossary-vNNNNNN.json theo batch kế tiếp của cùng manifest. Không tự quét file, sinh AI hoặc nhập phiên khác.

File AI có schema_version=2, batch_id, version, entries với6trường nghiệp vụ. Kiểm toàn bộ response: JSON không trùng field/NaN, version là int, ngôn ngữ en/vi, term có trong đúng vế clean, groups đúng nguồn chứa term, translation là chuỗi hợp lệ không rỗng/một dòng/không khoảng trắng đầu-cuối, hai cụm giải nghĩa không rỗng/<=8từ/64ký tự/một dòng. Translation không chịu trần độ dài definition; có thể giữ nguyên thuật ngữ dùng chung như C++/HTTP và không buộc khớp nguyên văn vế đối diện. Trần I/O response1MiB độc lập trần input128KiB; quá giới hạn dừng và giữ file nguồn. Kiểm cơ học không chứng minh bản dịch đúng nghĩa/ngôn ngữ, AI chọn đúng danh từ IT hoặc trích đủ từ.

Khóa chống trùng là (language, NFC(term).casefold() với khoảng trắng gộp), không gồm translation. Không thay mặt chữ/translation/định nghĩa/group của entry đầu tiên. Trùng trong một response hoặc với gói cũ đều bỏ qua khi thêm; raw vẫn lưu nguyên. EN/VI và ký hiệu như C++/C# không bị gộp. Không tự gộp viết tắt, biến thể số nhiều hay đồng nghĩa.

Mỗi lần commit có responses/glossary-vNNNNNN.json nguyên byte, versions/glossary-vNNNNNN.json là delta chỉ mục mới và metadata parent/input/response/manifest, cùng package.json hiện hành chứa entries tích lũy + history. Version là số batch hợp lệ đã nhập tuần tự, kể cả batch không có mục mới. Replay same bytes không tăng/cộng lại; bytes khác hoặc bỏ số thì dừng. Các clean pair ID đã nhập không được tái dùng dưới batch mới.

Một writer của cả phiên. Lưu raw, kiểm response, xuất delta bất biến/readback rồi atomic package.json có content hash cuối. Nếu commit lỗi, delta/raw có thể ở trạng thái chờ nhưng package vẫn ở version cũ; retry cùng bytes dựng lại cùng delta và commit đúng một lần. Không xóa file cũ để cứu lỗi. Khi load gói, kiểm hash raw/input/template/delta, parent chain, nguồn/pair IDs và khóa duy nhất; dựng lại entries từ delta và đối chiếu package.json để phát hiện sửa mục cũ. History/delta không chạy lại AI. Những file phiên bản chứa delta nên không nhân bản toàn bộ glossary qua mỗi version.

complete=true chỉ khi số batch đã nhập bằng batch_count của manifest; handoff vẫn manual_codex_file_unverified/runtime_verified=false. Chức năng đã chốt: gói là tài nguyên tra cứu riêng trên câu B sau khi model dịch A→B. Không đưa glossary vào train hoặc tác động sinh/sửa bản dịch. Bộ tìm khớp chọn entry theo ngôn ngữ B, trả translation và definition_en/vi để chuẩn bị đánh dấu/hiển thị; đây là phần dự kiến phase3–4, hiện chưa triển khai. Package/template/schema2 và code cập nhật hiện có không thay đổi trong lượt sửa tài liệu này. Các luồng legacy và pin cũ giữ nguyên.

Bổ sung translation ngày02/12/2026: input/template/response/manifest/package/delta của clean batch dùng schema2, còn version theo batch không đổi. Settings và finalized-train giữ schema riêng. Schema1 thiếu translation bị từ chối; không tự chuyển đổi hoặc sửa bytes/hash phiên cũ. Mỗi entry tự có bản dịch và hai định nghĩa, không thêm term_links/ID liên kết. Template minh họa hai hướng tại [GLOSSARY](GLOSSARY.md#template-glossary-theo-batch).

Finalized-train schema2 giữ schema_version/project/kind/synthetic/status/accepted, đối soát counts với accepted và giữ metadata tương thích schema. Reader đối soát counts với accepted, không dùng ngưỡng số lượng config; hỗ trợ schema1 cũ bằng kiểm targets đã khai báo, không sửa file cũ. Export manifest counts là số thực tế; complete nghĩa đủ các file/hash của phiên. API/audit cũ có thể giữ trường remaining/quota nội bộ để đọc checkpoint, không dùng làm ngưỡng official hoặc phần hiển thị. CLI/notebook dùng processing_summary, báo raw/clean/removed và contract-unprocessed/pending riêng.


## Dừng, tiếp tục và xem tiến độ

Đường file official dùng đơn vị batch/file. `process` và `resume` đều đọc đúng manifest hoặc danh sách được giao; batch committed chỉ kiểm lại binding, không làm sạch hoặc cộng số lần nữa. Batch pending sau lỗi/gián đoạn được chạy lại từ đầu với cùng raw/target/hash. Không bỏ qua batch pending, không xóa stop hoặc reset checkpoint.

```text
python -B scripts/phase01/dataset.py process --manifest data/datasets/dataset_ver_1/manifest.json --progress --execute
python -B scripts/phase01/dataset.py pause --execute
python -B scripts/phase01/dataset.py resume --manifest data/datasets/dataset_ver_1/manifest.json --progress --execute
```

`pause` chỉ ghi yêu cầu theo scope tại `<run_ref>/pause-request.json`, không đọc checkpoint live. Writer hoàn tất batch hiện tại, ghi checkpoint/report rồi đóng `.writer`; sự kiện `paused` có `writer_closed=true` mới là xác nhận đã dừng an toàn. Lỗi contract, zero-progress hoặc lỗi local vẫn giữ nguyên trạng thái lỗi/pending, không đổi thành pause. Resume kiểm scope rồi bỏ đúng yêu cầu pause; không tự bỏ điều kiện stop.

`--progress` phát JSON từng dòng ra stderr sau commit: batch cuối, vị trí trong order, tổng batch committed, số clean từng group và pending/stop. Stdout vẫn là JSON kết quả. Chỉ theo dõi stream khi writer đang chạy; không mở state/report bằng Python, trình soạn thảo hoặc notebook vì handle đọc có thể chặn atomic replace trên Windows. `status` và ô xem báo cáo từ chối đọc checkpoint khi còn writer. Không suy số clean từ kích thước file hoặc số yêu cầu.

Checkpoint là nguồn phục hồi; cache trùng chỉ nằm trong RAM, dựng lại một lần từ accepted khi resume và chỉ thêm cặp mới sau commit thành công. `.writer` mồ côi sau crash không được CLI tự xóa: phải xác minh đúng tiến trình đã chết và checkpoint/binding hợp lệ, giữ bằng chứng rồi mới gỡ marker. Không sửa state/raw để ép tiếp tục.

Phạm vi đã kiểm: process official có pause ở ranh giới batch, progress sau commit và phục hồi pending. Bộ ghi raw/manifest dùng publish bất biến và replay; finalize/export dùng readback/hash và phục hồi output cùng nội dung; glossary giao nhận theo file/batch, raw/delta bất biến và commit package cuối. Đây là các cơ chế riêng đã có kiểm synthetic, không phải một lệnh pause chung cho mọi tác vụ hoặc bằng chứng các bước chưa chạy đã hoàn tất.


### Phạm vi kiểm phục hồi Phase 1

| Flow | Đơn vị lưu / cách tiếp tục | Kiểm synthetic hiện có | Giới hạn |
|---|---|---|---|
| Lưu raw | Một file bất biến; partial publish giữ file đã công bố, gọi lại cùng input/ID để reuse | test_generated_raw: partial_local_io; test_official_files: raw_save_partial_write_flush_fsync | Không có pause giữa một lần ghi file |
| Manifest raw | Danh sách cố định, publish bất biến; cùng bytes dùng lại | test_raw_manifest: interrupted_publication, immutable_guard | Không tự thêm file mới |
| Clean official | Checkpoint sau batch; pause boundary, pending chạy lại đúng batch | test_official_files: pause_boundary, abrupt_owned_child, progress_does_not_claim_failed_commit | Không có cursor giữa từng pair; stale marker cần xác minh thủ công |
| Finalize / export | Finalized/split bất biến; manifest cuối, partial output phục hồi cùng bytes | test_official_files: finalize_producer, export_partial_io | Chưa chạy thật trong lần làm sạch này |
| Glossary prepare / update | Input/template/raw/delta bất biến; package commit cuối; replay không tăng phiên | test_glossary_batches: partial_publish; test_glossary_package: failed_atomic_commit | Chỉ fixture; chưa chạy glossary thật |

### Bằng chứng làm sạch trước finalize — 03/12/2026

Dataset ver1 đã process1.907file/72.000raw thành71.791accepted-clean; loại209cặp trùng train, các nguyên nhân khác0. [Report](../../../data/train/processed/official/manual-v1/report.json), [checkpoint](../../../data/train/processed/official/manual-v1/state.json), [đối soát sau CLI](../../../data/train/processed/official/manual-v1/process-verification.json) và [lần chạy notebook](../../../data/train/processed/official/manual-v1/notebook-execution.json) đã tồn tại. Đây là bằng chứng trước chốt/xuất; state hiện hành chỉ thêm finalized, accepted/batches/audit không đổi.

Notebook dùng kernel Python3 tại C:/Users/ADMIN/anaconda3/python.exe. Ở mốc trước finalize, tám ô synthetic/mặc địnhFalse chạy trong một kernel; hai ô official chạy trong kernel riêng với CORE9_REPLAY_VER1=1, cùng manifest/manual-v1. Bản notebook nguyên byte ở evidence-before-finalize/lam_sach.ipynb; notebook-execution.json cũ giữ nguyên ref/hash của lúc chạy. Source ghi rõ điều kiện, output lưu là lần chạy thực. Replay kiểm mọi input đã committed trước khi gọi API; checkpoint/report bytes và counts trước–sau giống hệt. Biến môi trường không bật khi mở notebook bình thường.

Để xem kết quả, mở notebook và chạy riêng mục **Xem kết quả clean thật — chỉ đọc** (`official-report-ver1`). Không cần bật processing, CHAY_OFFICIAL hoặc CORE9_REPLAY_VER1; không chạy lại process/finalize/export. Chỉ đọc sau khi writer đóng.


### Chốt train và xuất dataset ver1 — 03/12/2026

Đã chạy riêng dataset.py finalize rồi export với processing/export mở tối thiểu, đóng cả năm action/dispatch sau thao tác. Finalize mất132,304giây, export126,895giây; không tạo batch/count clean mới. Finalized-train schema2 có71791accepted; split train71791/validation4000/test4000, tổng79791. [Lần chạy CLI](../../../data/train/processed/official/manual-v1/export-execution.json) và [readback](../../../data/train/processed/official/manual-v1/export-verification.json) giữ refs/hash/counts.

State chỉ đổi finalized; accepted/batches/audit/order/scope giữ nguyên digest trước chốt. Report clean cũ không refresh. Bản notebook/report trước finalize giữ nguyên byte ở evidence-before-finalize/; notebook-execution.json cũ mô tả lần replay tại lúc đó, không phải hash state mới.

read_export_summary(root, manifest_ref) là API chỉ đọc manifest và bốn artifact trong cùng gói xuất, kiểm contract/hash/binding/counts; không đọc state, mở action hoặc gọi writer. Viewer không phải lần duyệt nghĩa/quyền mới; việc giữ records/evidence đã được đối chiếu với accepted và lock đã pin.

Notebook hiện hành đã chạy11ô trong kernel Python3 với CORE9_REPLAY_VER1 không bật;8ô minh họa dùng fixture,3ô cuối replay tắt/report clean lịch sử/viewer export. Hai viewer không thay state/report/finalized/artifact bytes; không có error output. [Lần chạy mới](../../../data/train/processed/official/manual-v1/export-notebook-execution.json). Sau finalize, ô replay từ chối xử lý; ô report chỉ nhận lịch sử khi khác riêng trường finalized, còn lại phải đúng hash cũ.


### Chuẩn bị batch/template glossary dataset ver1 — 03/12/2026

Đã dùng glossary_prepare.py hiện có, không sửa code/config/schema: finalized train manual-v1 payload083565dc8733c9fa6c81c46bb20d485571f55e39ac333d11c4310454977a32e9 → chỉ hai group IT23997/23981, tổng47978cặp. [Phiên](../../../data/glossary/dataset_ver_1/README.md) có manifest/batches/templates và bằng chứng preflight/readback; trạng thái prepared, chưa gọi Luna hoặc nhập response/package.

240batch/template:239batch200cặp, batch cuối178; input54238–87251byte, trần131072byte; template lớn nhất79byte. Manifest schema2 giữ train/settings pin, refs/checksums/STT/version. Mỗi pair chỉpair_id/en/vi/group, nguồn đầy đủ vẫn ở finalized-train đã pin và tra theo ID; readback xác nhận text/group/thứ tự/coverage giữ nguyên. Không General/raw/trial/holdout. Một batch có cả hai group ở ranh giới nguồn là hợp lệ, không gán group chung cho file.

Đã mở riêng actionglossary khi chạy CLI51,340giây, xong đóng đủ5actions/dispatch.1.970protectedfilehash giữ nguyên, gồm1907raw và finalized/exports/processingcheckpoint+proof/notebook. Không sửa code, không phát hiện lỗi cần targeted test hoặc chạy lại suite. Kiểm thực là đọc lại480file input/template và manifest, không dùng câu thật làm fixture. Notebook giữ nguyên byte/output; xem manifest/README trực tiếp, không thêm thao tác prepare/AI vào RunAll.


## Bản sửa glossary riêng

[glossary_revision.py](../../../src/core9/phase01/glossary_revision.py) dùng lại context/load_package/batch/entry và primitive atomic/immutable hiện có. `publish_revision(project_root, session_ref=..., revision_ref=.../corrections/rNN, execute=True)` cần action glossary; request/binding/response được chỉ định trong đúng folder. Checker chặn ngoài scope, đổi term/group, sai nguồn/hash và sửa đích đã công bố; chỉ ghi correction.json rồi package.json bất biến, giữ base/source gốc. Lỗi local có thể chạy lại cùng bytes; không tạo batch mới.

`validate_format_fix` kiểm ngoại lệ một lần chỉ hai definition_vi và request_id đổi; không tự viết/rút gọn nội dung. Bản [v50/r02](../../../data/glossary/dataset_ver_1/corrections/r02/package.json) liên kết đầy đủ basev50 và quyết định Luna.7tests ở [test_glossary_revision.py](../../../tests/phase01/test_glossary_revision.py) kiểm scope/nguồn/hash/definition/guards/replay/no-overwrite/local I/O/ngoại lệ. [Proof bản sửa](../../../artifacts/phase01/glossary/fix-v50-r01/verification.json). Schema gói cũ giữ tương thích; đường đọc/cập nhật có binding đã được nối bên dưới.

### Reader và nhánh cập nhật r02

[glossary_reader.py](../../../src/core9/phase01/glossary_reader.py) có `read_glossary(root, session_ref=..., binding_ref='configs/phase01/active_glossary.json')`, chỉ đọc. `read_revision` tái dựng artifact bằng cùng checker `_revision_data` của publisher, kiểm hai hash và đối chiếu base/correction/request/response/nguồn. `_read_context` tách đọc nguồn khỏi execute/action; không mở writer. Reader chặn writer đang chạy và không trả counts nếu package đổi giữa lần đọc.

`update_glossary_package`/`update_glossary_range` và CLI glossary_update.py nhận `binding_ref`/`--binding-ref`; mặc định dùng active_glossary.json khi có. Phiên có corrections nhưng không có binding hợp lệ bị chặn, không cập nhật base cũ. Context kế thừa r02 và history base đã kiểm; `_path` định tuyến output vào updates/r02 nhưng `.writer` vẫn chung phiên. `_select_new` chặn khóa remove trước, rồi dùng `_new_entries` giữ-first. `_load_package` tái đối soát raw/delta/receipt của tail với chính quyết định loại và nội dung sửa đã pin; không nhận lại khóa remove hoặc ghi đè entry cũ.

Binding mặc định chỉ được chọn khi session_ref trùng phiên caller. Ref giao tường minh vẫn phải đúng session; phiên legacy không liên quan không bị ép dùng nguồn r02. Đây là sửa guard chọn ref, không thêm cấu hình hoặc mô hình vận hành đa phiên.

History prefix và response/delta gốc không sửa. Tail có `excluded` riêng và hash binding revision; package/delta dùng kind riêng có hậu tố with-revision, vẫn schema2. Atomic/readback/replay/resume giữ các primitive hiện có; không thêm dispatcher hoặc semantic reviewer. [14tests mới](../../../tests/phase01/test_glossary_reader.py) cùng23package+7revision đạt44tests; không fullsuite/Phase2. [Proof reader](../../../artifacts/phase01/glossary/reader-r02-v1/readback.json) là kiểm thật chỉ đọc3.105mục, không gọi writer hoặc tạo nhánh cập nhật.

Lịch sử gộp trùng04/12/2026: đã nhập [package tạm v50](../../../data/glossary/dataset_ver_1/package.json); [báo cáo đọc lại](../../../artifacts/phase01/glossary/batch-050-v1/verification.json) và [vấn đề nghĩa](../../../artifacts/phase01/glossary/batch-050-v1/LOI_NGHIA.md) riêng. `update_glossary_range` nhận first_version/last_version rõ, dùng một context nguồn/một writer và cùng `_update` của API một batch; checkpoint atomic sau từng batch, không quét file hoặc nhập quá dải được giao. Lỗi giữ prefix, replay cùng bytes không đếm lại.23tests package đạt, gồm4ca mới cho dải/first-wins/replay/guard/contract/local commit recovery; không chạy lại suite toàn dự án. Notebook/proof cũ giữ nguyên, chưa chạy lại notebook để nhận gói tạm là đã duyệt nghĩa.

## Sáu notebook trình bày Phase 1 — 03/12/2026

[Mục lục](../../../notebooks/phase01/README.md) mở01→06; WORKFLOW vẫn là rule duy nhất. Mỗi file có bootstrap tìm root/import và chạy độc lập trong kernel mới, mặc định chỉ đọc artifact thật. Không có lệnh select/process/finalize/export/prepare/update thực thi trong các notebook mới. lam_sach.ipynb giữ nguyên byte/path làm lịch sử.

| Notebook | Helper chỉ đọc trong notebook_views.py | Nguồn kiểm |
|---|---|---|
| [01_khoa_validation_test.ipynb](../../../notebooks/phase01/01_khoa_validation_test.ipynb) | kiem_holdout | Active lock + eligibility + selected evidence |
| [02_tiep_nhan_raw.ipynb](../../../notebooks/phase01/02_tiep_nhan_raw.ipynb) | kiem_raw | Raw manifest + raw được liệt kê |
| [03_lam_sach_va_audit.ipynb](../../../notebooks/phase01/03_lam_sach_va_audit.ipynb) | kiem_audit | State/audit + manifest/raw; normalizer/audit_before |
| [04_chot_train.ipynb](../../../notebooks/phase01/04_chot_train.ipynb) | kiem_train_da_chot | State + finalized train + export-preflight |
| [05_xuat_va_kiem_split.ipynb](../../../notebooks/phase01/05_xuat_va_kiem_split.ipynb) | kiem_split | Export manifest +4artifact + accepted/lock |
| [06_glossary.ipynb](../../../notebooks/phase01/06_glossary.ipynb) | kiem_batch_glossary + kiem_glossary_hien_hanh | Prepared nguồn IT và reader hiện hành/base/correction/khóa loại/định nghĩa đổi |

Helper mới [notebook_views.py](../../../src/core9/phase01/notebook_views.py) không tạo framework hoặc bản cleaner khác. Nó tái dùng validate_holdout, manifest_inputs/parse_response, validator _load/validate_audit, audit_before, pair_key, read_finalized_train, read_export_summary và _batch. _state kiểm writer trước đọc checkpoint, dùng context chỉ có dữ liệu để gọi validator thuần; không gọi _context/exclusive_writer/_ready/clean_pairs hoặc ghi state/report. Ref/schema/hash lỗi làm dừng, không thay bằng số mẫu.

Notebook03 ghép toàn bộ accepted về raw ordinal từ0, kiểm text hoặc normalized text, đọc lại audit_before và audit_after; ví dụ trùng lấy từ raw trước/sau, không tạo kho loại riêng. Notebook06 hiện tách prepared khỏi gói r02 qua reader; không mở inbox hoặc tự nhập output. Bảng base→current, khóa loại và định nghĩa đổi đều lấy từ artifact được reader đối soát. Snapshot06cũ chỉ xem trạng thái chờ được giữ nguyên cùng proof lịch sử.

Test mới [test_notebook_views.py](../../../tests/phase01/test_notebook_views.py):7targetedtests trên project giả. Có RunAll6notebook với writer/pipeline/cleaner và Path.open ghi bị chặn, kiểm bytes/files không đổi; ca thiếu/hash/audit lỗi, writerlive, ordinal ngoài raw và inbox/package dở. Không dùng câu thật làm fixture. Đợt collect đầu có53tests do import classfixture; đã đổi import để collection chỉ còn7test mới cần thiết, không chạy lại toàn suite.

Đã thực thi thật từng notebook bằng kernel Python3/Anaconda mới, cwd notebooks/phase01; output và metadata lưu từ kernel. [Preflight](../../../artifacts/phase01/notebooks-six-v1/preflight.json), [lần chạy sáu file](../../../artifacts/phase01/notebooks-six-v1/execution-001.json), [chạy lại riêng03 sau guard ordinal](../../../artifacts/phase01/notebooks-six-v1/execution-002.json). Bản03lầnđầu giữ tại initial-03_lam_sach_va_audit.ipynb; ref/hash execution-001 là tại thời điểm lầnđầu, execution-002 mô tả03 hiện hành. Không sửa bằng chứng đầu để giả là lần chạy sau. Chỉ kiem_audit thêm guard ordinal; năm helper còn lại và các codecell khác không đổi so với lần chạy đầu.

Dữ liệu/config/proof trước lượt và lam_sach.ipynb được pin, kiểm lại sau từng kernel; không gọi pipeline thật hoặc Phase2. Inbox/temp/package ngoại vi có thể được nguồn bên ngoài cập nhật nên không dùng làm dữ liệu valid hoặc pin bất biến trong mốc trình bày.

## Gói Phase1 phiên hiện tại

[session-20261206-v2](../../../exports/phase01/session-20261206-v2/README.md) là index/manifest refs+hash sau rà soát mâu thuẫn. Không sao chép corpus, xử lý lại raw hoặc xuất lại dataset. Dataset đã bàn giao; glossary tiếp tục riêng và không là điều kiện mở train teacher. Tên lệnh mới ở [DATASET_COMMANDS](DATASET_COMMANDS.md); README raw đã pin giữ tên lịch sử, không sửa bytes.

Trước lượt sửa này, gói06/12-v1 lệch bốn dependency tài liệu: AGENTS.md, README.md, docs/PIPELINE.md và docs/STRUCTURE.md. Không sửa manifest/proof đó để nhận lại khớp. Phiên v2 ghi nhận chênh lệch, snapshot tài liệu trước sửa và pin hiện trạng mới. Khi dependency đổi tiếp, giữ phiên cũ và tạo phiên kế tiếp; kết luận hậu công bố nằm ngoài dependencies đã pin. Gói vẫn cần project/môi trường local, không portable.

[Preflight và snapshot13file](../../../artifacts/phase01/session-20261206-v2/preflight.json) lưu bytes trước sửa. Kiểm bảo toàn/link/CLI của lượt sửa ở [verification](../../../artifacts/phase01/session-20261206-v2/verification.json). Không sửa code/config, notebook, dữ liệu hoặc bằng chứng cũ; không chạy kernel/pipeline/GPU.

## Lịch sử đóng gói trước lượt sửa mâu thuẫn

Các đoạn dưới giữ mô tả theo mốc; “phiên hiện tại/lượt này” là thời điểm ghi cũ, không thay trạng thái v2 ở trên.

### Gói06/12-v1

[session-20261206-v1](../../../exports/phase01/session-20261206-v1/README.md) chỉ gồm index/manifest refs+hash; không copy raw/corpus, không split hoặc đóng gói lại dataset manual-v1. Manifest chụp dependencies local, notebook/docs/code/config và artifact/proof đúng mốc. Cần giữ project ở cùng môi trường và các file tham chiếu đúng bytes; sửa dependency sau này cần phiên gói mới, không sửa manifest cũ để che chênh lệch. Gói không là bản tự chứa chạy được ở máy khác.

Lịch sử04/12: Notebook06 được snapshot trước sửa; chỉ kernel06 chạy mới, bảy ô code/0error. [Proof](../../../artifacts/phase01/session-20261204-v1/notebook-execution.json) ghi source/output/hash thật; không repin execution001/002. 54tests fixture kiểm helper/reader/guards và ca session selector; không fullsuite/Phase2. Dataset theo số thực tế đã xuất, còn glossary partial/giới hạn nghĩa được ghi riêng, không dùng complete của dataset để gán complete cho glossary.

### Tra API và phiên tài liệu06/12-v1

[Bảng chức năng → module → hàm → notebook](../../STRUCTURE.md#tên-chức-năng-phase-1) là mục tra duy nhất. Ba docstring ở parse_response, kiem_train_da_chot và kiem_split được giải thích ngắn bằng tiếng Việt; tên API/JSON và logic không đổi. Lượt này chỉ parse/đối chiếu AST, links/anchors và hash; không chạy suite, kernel hoặc pipeline.

[Snapshot trước sửa](../../../artifacts/phase01/session-20261206-v1/history/snapshots.json) giữ14file hiện hành. [Preflight](../../../artifacts/phase01/session-20261206-v1/preflight.json) ghi rõ README/AGENTS đã khác pin gói04/12 từ trước; không giả có bytes gốc đã mất hoặc repin gói cũ. [Kiểm phiên mới](../../../artifacts/phase01/session-20261206-v1/verification.json). Kết luận kiểm sau đóng gói ghi riêng, không sửa dependencies đã pin chỉ để thêm PASS.
