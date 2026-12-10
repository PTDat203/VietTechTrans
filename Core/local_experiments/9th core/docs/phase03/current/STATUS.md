# Trạng thái Phase3 — hoàn tất thực thi và bàn giao local

Rà soát chung08/12 sau lượt sửa riêng: đã phân biệt kiểm binding mã lịch sử với kiểm byte archive. Recheck không còn trả cờ preserved vô điều kiện; source cũ được kiểm hash riêng theo inventory trong [reconciliation chung](../../../artifacts/reconciliation-phase01-03-20261208-001/). Bộ kiểm Phase1–3 có guard chặn CUDA init và không sửa các assertion để nhận PASS. Giữ nguyên mọi output, model/config và manifest đã khóa.

Lượt kiểm chung cuối:615tests đạt910,583giây,0failure/error/skip,0CUDA init attempts, CUDA chưa khởi tạo. Kiểm hồ sơ thật xác nhận đủ8.000validation/8.000test, teacher/dataset/glossary và các view khớp;66pin mã lịch sử có byte khớp khi kiểm archive riêng. [Verification chung](../../../artifacts/reconciliation-phase01-03-20261208-001/verification.json) giữ kết quả mới, không thay log/bằng chứng của các mốc dưới đây.

**Hoàn tất08/12/2026:** chủ dự án đã tự CMD handoff exit0. [Manifest Phase4](../../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json) có SHA256 `88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2` khớp console. Kiểm CPU/file tại thời điểm bàn giao xác nhận chuỗi teacher ORIGINAL → snapshot A → freeze → test → quyết định → glossary/manifest;5pin trực tiếp và66file nguồn khi đó khớp, quyết định/hạn chế chép nguyên. Source sau sửa guard được phân biệt ở mục rà soát bên dưới. Không nạp model/GPU/inference/test lại hoặc sửa bằng chứng.

**Các mốc0–7 đã hoàn tất trong nhánh chính**, với A10/10 và glossary tạm do chủ dự án chấp nhận cùng giới hạn. [COMPLETION](COMPLETION.md) ghi nguồn bàn giao, kết quả, vai trò review và hạn chế; [verification](../../../artifacts/phase03/handoff-cmd-review-20261208-001/verification.json). Bàn giao local `portable=false`, chưa là gói app độc lập, chưa triển khai Phase4.13cap-hit test/7validation, metric giảm và vấn đề nghĩa glossary vẫn giữ; không tự kích hoạt B/C/D/phục hồi/KD.

Hướng dẫn tiếp nhận hiện hành: [App Product](../TIEP_NHAN_APP_PRODUCT.md). Chưa có xác nhận App Product đã nhận9th. Đã mở ngoại lệ22file runtime/report đúng run theo [GIT_RUNTIME](../GIT_RUNTIME.md), có LFS attributes cho weights; chưa stage/commit/push/upload. Các đường ngoài danh sách vẫn ignore. Root README/PIPELINE/STRUCTURE và các đoạn hiện hành đã đồng bộ, bản trước sửa/điểm doc drift được ghi tại [bằng chứng](../../../artifacts/phase03/app-product-docs-20261208-001/README.md), không repin lịch sử hoặc đổi model/package.

## Sửa rà soát sau bàn giao08/12/2026

Đã bổ sung kiểm predictions theo nguồn đã pin và tính lại metric/cap-EOS, thống kê benchmark; notebook từ chối report khác config/kind/binding; hướng dẫn kiểm riêng Phase3 có PYTHONPATH/CPU/offline và chặn skip. Đã sửa câu trạng thái cũ ở CANDIDATE_A và ngoại lệ Git22file ở trên. [IMPLEMENTATION](IMPLEMENTATION.md#kiểm-và-giới-hạn) ghi cách kiểm chỉ đọc handoff lịch sử bằng external pin. Source mới khác source thực thi cũ; không sửa freeze/report/handoff để làm hash khớp, không cấp quyền resume. Hồ sơ trước sửa và kiểm mới ở [reconciliation](../../../artifacts/phase03/reconciliation-20261208-001/).

Kiểm cuối: **62tests CPU đạt482,490giây, không skip**, gồm6test hồi quy mới; [log](../../../artifacts/phase03/reconciliation-20261208-001/phase03-tests.log). [Kiểm hồ sơ thật](../../../artifacts/phase03/reconciliation-20261208-001/real-readback.json) tính lại đủ8.000output validation/8.000test và benchmark, sáu view hợp lệ; không nạp model hoặc khởi tạo CUDA.37.551file trong vùng bảo vệ giữ hash trước/sau, không repin artifact cũ. [Verification](../../../artifacts/phase03/reconciliation-20261208-001/verification.json) ghi phạm vi và kết quả.

## Lịch sử chuẩn bị trước handoff


Trạng thái mới08/12/2026: chủ dự án đã tự CMD handoff-prepare exit0. Draft khớp SHA console và pin đúng test report `0b18b80c8e0a2e9650bc8e85159b0fd4178b5d9786e205a5c342c93a91c24f72`. Đã tạo [handoff-decision.json](../../../jobs/phase03/a10-10-20261207-001/handoff-decision.json) riêng theo ủy quyền chọn A/chấp nhận glossary tạm và hoàn tất bàn giao, ghi metric giảm,13cap-hit test/7validation, lỗi review/glossary và giới hạn benchmark/local portability. Không sửa draft hoặc bằng chứng đã pin. [Hồ sơ và kiểm](../../../artifacts/phase03/handoff-decision-preparation-20261208-001/README.md).

**Chưa chạy handoff, chưa có manifest Phase4.** Mốc tiếp theo do chủ dự án tự CMD chỉ là `handoff --decision-ref handoff-decision.json --execute` CPU/file. Đoạn kiểm test bên dưới giữ mốc trước handoff-prepare; không đọc nó như trạng thái cần chạy prepare lần nữa.

## Kiểm test trước khi chuẩn bị bàn giao


Cập nhật08/12/2026: chủ dự án báo test exit0; kiểm CPU/file xác nhận `test/completed`, đủ4.000cặp/8.000output,4.000mỗi hướng, không trùng/thiếu ID. Tái dựng membership/thứ tự/source/reference từ predictions khớp freeze; tính lại chrF++/BLEU và cap/EOS khớp report, comparison khớp teacher/delta/history. Không nạp model, GPU/inference hoặc chạy test lại.

A có13cap-hit/thiếuEOS (3EN→VI,10VI→EN, tất cả IT technical); teacher có1cap-hit. Giữ đủ mẫu trong metric theo record_and_score. Test A chrF++ EN→VI56,5432 (teacher58,3333), VI→EN57,1583 (teacher60,9107); đây là báo cáo A cố định, không dùng chọn lại cấu trúc/mapping/glossary hoặc đặt ngưỡng. Các hạn chế validation/glossary đã chấp nhận vẫn giữ.

[Bằng chứng kiểm test](../../../artifacts/phase03/test-cmd-review-20261208-001/README.md), [verification/hash](../../../artifacts/phase03/test-cmd-review-20261208-001/verification.json). Report test SHA256 `0b18b80c8e0a2e9650bc8e85159b0fd4178b5d9786e205a5c342c93a91c24f72`. **Chưa handoff-prepare/handoff.** Mốc kế tiếp chỉ là chủ dự án tự CMD `handoff-prepare --execute` (CPU/file); hồ sơ sau test và manifest bàn giao là các bước tiếp theo, không tự thực hiện nối chuỗi.

## Mốc07/12/2026 trước test


Chỉ định07/12/2026: chủ dự án chọn A10/10 hiện tại làm kết quả cuối nhánh chính, chấp nhận glossary tạm v50/r02 (50/240batch, chưa duyệt nghĩa đầy đủ, không phân nghĩa ngữ cảnh và có entry không phù hợp câu). Giữ teacher ORIGINAL, snapshot/mapping/F16-F32/tokenizer/alias và toàn output. Không đặt ngưỡng, không kết luận A tốt nhất trong A/B/C/D. [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md) giữ B/C/D và phục hồi từng A/B/C/D chưa kích hoạt.

Đã hoàn thiện [hồ sơ60mẫu](../../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md) và [review-decision.json](../../../jobs/phase03/a10-10-20261207-001/review-decision.json):40acceptable/20problem. Phân loại do trợ lý đối chiếu theo ủy quyền, không phải chủ dự án tự chấm từng câu/đánh giá người độc lập. Mẫu problem và7cap-hit validation vẫn là lỗi, chấp nhận tổng thể không biến chúng thành đạt. Role/nguồn tại [decision-provenance.json](../../../artifacts/phase03/final-selection-20261207-001/decision-provenance.json).

**Freeze CPU/file đã exit0**, công bố [release/freeze.json](../../../jobs/phase03/a10-10-20261207-001/release/freeze.json), SHA256 `d62ade83f382377698cdc99b6ef49f2f0eb55bc5f16fb4afbedc486477e32698`; [console](../../../artifacts/phase03/final-selection-20261207-001/freeze-cmd.log). Bước này kiểm file/hash/report/decision bằng runner hiện có, không nạp model, không GPU/inference hoặc mở test. **Chưa test A hoặc handoff-prepare/handoff**. Tiếp theo chủ dự án tự CMD test A đã khóa; giữ pause/resume và lịch sử test đã mở ở Phase2, không tune/chọn lại bằng test.

Đã đồng bộ WORKFLOW/STAGES/README và mục lục nghiên cứu bổ sung ba phase; không đổi tên các tài liệu chi tiết/historical đã tham chiếu. README Phase1 đã pin trong manifest cũ được giữ nguyên, có INDEX mới; manifest cũ không repin. [Bằng chứng đối chiếu](../../../artifacts/phase03/final-selection-20261207-001/verification.json). Không sửa code/config, teacher/data/checkpoint/bằng chứng Phase2, package glossary hoặc Git.

## Lịch sử chuẩn bị quyết định trước chỉ định chọn A


Mốc07/12/2026: chủ dự án đã tự CMD hoàn tất ready, create-a, verify-a, validation, benchmark-teacher, benchmark-a, lookup và review-prepare. Artifact run `jobs/phase03/a10-10-20261207-001/` đã công bố; status hiện `review-prepare/completed`. Chưa freeze/test hoặc bàn giao A, chưa ghi quyết định chấp nhận hay rating thay chủ dự án.

[Bản review bổ sung002](../../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md) giữ nguyên60ID và bảng số liệu của [bản001](../../../artifacts/phase03/review-presentation-20261207-001/REVIEW.md), bổ sung nhận xét lỗi hỏi/ý nghĩa/literal/markup và glossary. Khớp span/B bất biến khác với nghĩa entry phù hợp câu; không giữ nhận định “matcher chỉ trả nghĩa IT”. Các lỗi chung teacher/A được ghi riêng, không quy tất cả cho thu nhỏ hoặc lỗi copy weights.

Validation đủ8.000output: A có7cap-hit/thiếuEOS, cả60mẫu review không chạm cap. [Chẩn đoán riêng7output](../../../artifacts/phase03/review-presentation-20261207-002/CAP_HITS.md) đọc từ output đã lưu, không đổi membership, metric hoặc output. Cả7A lặp đến391token; teacher tương ứng đều cóEOS/không chạm cap nhưng một số đã có lỗi nghĩa/markup. A nhỏ hơn và có latency thấp hơn trên benchmark60mẫu×3lượt; chrF++/BLEU validation giảm, nhất là VI→EN và IT communication. Kiểm kế thừa đạt không xác nhận chất lượng đủ dùng.

[Nguồn/hash](../../../artifacts/phase03/review-presentation-20261207-002/sources.json) và [kiểm đối chiếu](../../../artifacts/phase03/review-presentation-20261207-002/verification.json). Lượt bổ sung chỉ đọc artifact và soạn nhận xét; không nạp model, chạy GPU/inference/benchmark mới, mở test, sửa model/glossary/config/pin hoặc quyết định của chủ dự án. Không đặt ngưỡng chất lượng/tài nguyên. Các mốc bên dưới giữ làm lịch sử, không mô tả trạng thái hiện tại.

## Lịch sử sửa lỗi khởi tạo generation config

Mốc thực thi do **chủ dự án tự CMD**: ready exit0; create-a24/24 exit0 công bố A thật; verify-a24/24 exit0. Validation đã gọi trên GPU nhưng dừng AttributeError GenerationConfig thiếu _original_object_hash, head cursor0/chưa output committed, chưa metric chất lượng. Chưa kết luận chất lượng/tài nguyên hoặc tự chọn A làm bản cuối.

Đã sửa loader theo API local chuẩn, thêm regression chuẩn bị config không forward/generate và đường chuyển source hash có audit riêng, giữ nguyên snapshot/report/session cũ. [Phân tích và ràng buộc](GENERATION_CONFIG_FIX.md). Codex không nạp model thật/GPU; chỉ kiểm CPU giả và chuẩn bị audit metadata, chưa đăng ký hoặc resume job thật.

Kết quả mới nhất: **56tests Phase3 đạt379,960giây, không skip**, gồm4kiểm mới. Regression tái hiện lỗi trước sửa; sau sửa gọi nhánh chuẩn bị config thực của thư viện trên CPU giả, không forward/generate. [Bằng chứng](../../../artifacts/phase03/generation-config-fix-20261207-001/README.md), [log56tests](../../../artifacts/phase03/generation-config-fix-20261207-001/unittest-final-001.log), [verification](../../../artifacts/phase03/generation-config-fix-20261207-001/verification.json).

145file run Phase3 thật và92file Phase2 giữ hash. Audit mới đã kiểm đọc-only trên metadata thật; chưa đăng ký/resume job thật. [Lệnh tiếp tục validation](GENERATION_CONFIG_FIX.md) có pin audit, không tạo lại model hoặc repin report/session cũ. Các mốc52tests/40tests dưới đây giữ làm lịch sử, không nhận chúng đã kiểm nhánh GenerationConfig này.

## Lịch sử trước lỗi validation

### Checkpoint và pause/resume trước lỗi validation

Cập nhật07/12/2026 theo chỉ định bổ sung: đã triển khai lưu tiến trình bền vững và CLI pause/resume cho sáu stage dài. Giữ A10/10/mapping/F16-F32/alias, reference/protocol/gate freeze-test và khung chấp nhận; không ngưỡng hoặc train/KD/phục hồi.

[PAUSE_RESUME](PAUSE_RESUME.md) · [CMD từng bước](RUN_FROM_CMD.md) · [STAGES](STAGES.md) · [Ước lượng thời gian](TIME_ESTIMATES.md).

| Phần | Hành vi hiện tại |
|---|---|
| create-a / verify-a CPU |24nhóm block/tensor ngoài block; từng tensor vẫn kiểm mapping/shape/dtype/bytes; giữ checkpoint hợp lệ khi dừng |
| validation / test GPU tương lai | Output từng câu commit bền trước progress; resume kiểm prefix/thứ tự/cursor rồi chỉ sinh phần chưa lưu; test vẫn qua freeze trước reader |
| benchmark GPU tương lai | Commit từng phép đo; resume kiểm hardware/protocol, warmup lại, tách phiên; loại pause/load/warmup/checkpoint khỏi latency |
| Pause | Chỉ báo paused/exit3 khi head và receipt đã đọc/kiểm; pause command exit0 chỉ là yêu cầu |
| Crash | Head hoàn tất gần nhất, không hứa giữ tính toán chưa commit; không tự nhận orphan hoặc gỡ stale writer |
| Publication | Đủ units mới dựng output; publication được hash/kiểm trước rename, resume dùng lại đúng bytes thay vì ghi đè |
| Kiểm | CPU fixture, scripted output/clock và mock CUDA; có tiếp tục qua process Python mới. Toàn52tests đạt262,430giây, không skip;40kiểm cũ +12kiểm bổ sung |

Kết quả cuối: **52tests đạt262,430giây, không skip**, exit0; kiểm cả12process-stage pause/resume ở sáu stage bằng fixture, output/metric giả khớp liên tục.20file Python parse được,6notebook chưa thực thi/outputs rỗng. [Báo cáo](../../../artifacts/phase03/pause-resume-cpu-20261207-001/README.md), [log](../../../artifacts/phase03/pause-resume-cpu-20261207-001/unittest-final-001.log), [verification](../../../artifacts/phase03/pause-resume-cpu-20261207-001/verification.json).

Đối chiếu98file Phase2:89giữ hash;9file docs/helper đổi trong workspace chung, trùng scope/snapshot SHA trước sửa của đợt reconciliation khác và đều đổi trước suite cuối. Giữ nguyên chúng, không sửa/khôi phục trong task Phase3; [delta](../../../artifacts/phase03/pause-resume-cpu-20261207-001/concurrent-phase02-changes.json). Config/release/checkpoint metadata và timing source không đổi. Ready CMD mới exit0,30file handoff/snapshot khớp pin, không model/corpus. Run thật Phase3 chưa tồn tại.

Ba lỗi tích hợp đã phát hiện và sửa: tên pending dài vượt Windows path; fsync cần handle có quyền ghi trên Windows (chỉ mở r+b file mới tự tạo); tên đối số CLI --stage từng trùng positional command, nay đích điều khiển tách riêng. Giữ log lỗi và lần kiểm sau sửa, không thay log thành PASS.

Timing thật phù hợp đã tìm được: validation epoch Phase2/base+LoRA8.000output khoảng81,56phút. Dải conditional từ progress cũ được ghi rõ tại TIME_ESTIMATES, không nhận là tốc độ A hoặc test source605; các mốc không đủ căn cứ ghi chưa ước tính đáng tin cậy. Không dùng thời gian tests CPU giả làm số đo model thật.

Chưa nạp/chuyển teacher thật, tạo A thật, GPU/inference/benchmark/train/test corpus. Không đổi dữ liệu/teacher/checkpoint/config/pin/bằng chứng Phase2 hoặc Git. Notebook vẫn chỉ đọc/outputs rỗng. Bằng chứng40tests dưới đây thuộc trước bổ sung này, không chứng minh pause/resume.

## Mốc chuẩn bị trước pause/resume

### Chuẩn bị đường chính thức trước bổ sung

Cập nhật07/12/2026 theo yêu cầu mới: đã nhận handoff Phase2 ORIGINAL schema3/source-v2 và chuẩn bị consumer/loader/CLI/runner/config/notebook cho A10/10. Mapping/dtype/alias và khung mục tiêu/chấp nhận giữ nguyên. Không đặt ngưỡng chất lượng/tài nguyên.

[Bảng mốc](STAGES.md) · [Từng lệnh CMD](RUN_FROM_CMD.md) · [Triển khai và giới hạn](IMPLEMENTATION.md).

| Phần | Trạng thái hiện tại |
|---|---|
| Nguồn thật | Consumer mới ready đã exit0 trên metadata/hash, không load tensor/corpus; log ở artifacts/phase03/official-preparation-20261207-001/ |
| Create/verify/snapshot | Đã chuẩn bị, kiểm T5 nhỏ mixed dtype CPU và tokenizer giả; chưa nạp/chuyển teacher thật |
| Validation/test runner | Scripted output/dataset giả kiểm protocol/reference/metric/cap/coverage và gate freeze; chưa inference hoặc mở test corpus thật |
| Resource runner | Đồng hồ/generator giả và mock CUDA kiểm orchestration; chưa số đo thời gian/RAM/VRAM thật |
| Glossary | Matcher đã kiểm Unicode/span/cụm dài/ranh giới/B bất biến trên fixture; chưa UI/duyệt nghĩa package thật |
| Review/freeze/handoff | Luồng quyết định/binding/template/local handoff kiểm giả; chưa chủ dự án chọn A thật sau đánh giá |
| Notebook | Sáu view chỉ đọc, outputs rỗng; kiểm helper trên fixture và cú pháp cell, chưa kernel nguồn thật |

Kết quả cuối: **40tests đạt34,063giây, không skip**, exit0; gồm22kiểm cũ và18kiểm mới. Ready chạy qua wrapper CMD exit0, kiểm30file trong chuỗi handoff/snapshot bằng metadata/hash; không nạp teacher/corpus. **98file Phase2 bảo vệ trước/sau giữ nguyên SHA256**;16file Python parse được,6notebook chưa thực thi có cell parse được/outputs rỗng, không thiếu target local đã kiểm. Run thật jobs/phase03/a10-10-20261207-001 chưa được tạo.

[Báo cáo chuẩn bị](../../../artifacts/phase03/official-preparation-20261207-001/README.md), [log40tests](../../../artifacts/phase03/official-preparation-20261207-001/unittest-005-final.log), [ready CMD](../../../artifacts/phase03/official-preparation-20261207-001/ready-cmd-final.log), [đối chiếu](../../../artifacts/phase03/official-preparation-20261207-001/verification.json). Bằng chứng19/21/22tests trước giữ riêng; không nhận40tests là số đo/chất lượng model thật.

Ba điểm đã phát hiện/sửa: config JSON chuyển khóa số id2label thành chuỗi nên phép so object thô từ chối config tương đương (đổi sang canonical JSON); consumer đòi policy top-level trong merge comparison dù producer schema1 không ghi trường đó (đọc đúng policy qua handoff/decision/freeze). Reader snapshot còn được siết scope và reparse của manifest trước JSON; regression tái hiện2trường hợp lọt guard trước sửa, sau sửa toàn40tests đạt. Không sửa producer hoặc nới integrity/external hash.

Không thực thi model thật, GPU/inference/benchmark/train/test corpus hoặc Git. Không sửa artifact/dữ liệu/config/bằng chứng Phase2. Mọi bước thật do chủ dự án tự CMD; CPU fake pass không thay kết quả chất lượng/tài nguyên.

## Lịch sử trước lượt chuẩn bị07/12

Các dòng dưới là mốc trước khi mở loader/runner/config/notebook; mô tả chưa có các thành phần đó là lịch sử, không phải trạng thái code hiện tại. Giữ bằng chứng cũ riêng.

### Mốc kiểm kỹ thuật CPU fixture trước đây

Nguồn xác nhận 07/12/2026: **Phase 2 đã hoàn tất và bàn giao teacher merged ORIGINAL**, handoff-v2 schema3/source-v2 exit0. Đã kiểm manifest và refs/hash bằng CPU/file; [TEACHER_INPUT](TEACHER_INPUT.md) và [tổng kết Phase2](../../phase02/current/COMPLETION.md). Test đủ8.000output mỗi model/tổng16.000, nguồn605/không truncate-skip/cap sinh391. Đây là cập nhật nguồn bàn giao, **chưa thực nghiệm Phase3 hoặc xác minh chất lượng student**; giữ nguyên lý thuyết/mapping A10/10 và phạm vi CPU fixture.

Cập nhật06/12/2026. **Đã hoàn thiện lý thuyết chuyển A, xử lý mâu thuẫn phạm vi, triển khai code và kiểm kỹ thuật bằng model giả CPU.** Không đặt ngưỡng chất lượng/tài nguyên. Chưa nạp teacher thật hoặc tạo model nhỏ từ teacher thật; chưa chạy GPU/train/inference/benchmark/test corpus.

## Quyết định và phạm vi

| Phần | Trạng thái |
|---|---|
| Ứng viên đầu | A10encoder/10decoder; mapping cả hai phía `[0,1,2,4,5,6,7,9,10,11]`, bỏ lớp nguồn3/8 |
| Nguồn teacher được chọn | EnViT5 sau train run r4-teacher-cmd-20261204-001; không đổi checkpoint/selection |
| Teacher thật đủ điều kiện | Original đã chọn; teacher freeze2 + test source-v2 freeze3, test8.000output mỗi model và handoff schema3 đã xác minh. Đây là nguồn hợp lệ, chưa phải thực nghiệm student |
| Dtype/chia sẻ weights | Giữ F16/F32 từng tensor; shared embedding hai phía; lm_head riêng; relative bias block0 đúng stack |
| Code | Đã có transfer.py và synthetic_snapshot.py; không CLI/loader teacher thật hoặc runner/notebook thực nghiệm |
| Kiểm CPU | Mới nhất:22tests đạt17,511giây, không skip; kết quả chỉ áp dụng model/dữ liệu giả |
| Chất lượng/tài nguyên thật | Chưa đánh giá, không đặt ngưỡng/cờ đạt giả |
| B/C/D, precision khác, phục hồi/KD | Không được tự mở; không dùng nhãn dịch teacher |
| Glossary | Package riêng tra trên câu B, không vào model/train/input hoặc sửa B; matcher/UI chưa triển khai |

## Lý thuyết và các mâu thuẫn đã xử lý

[TECHNICAL_PLAN](TECHNICAL_PLAN.md) xác định đầy đủ bảng chuyển key, shape/dtype/bytes, alias, phạm vi I/O, lưu-nạp và cách kết luận. [CANDIDATE_A](CANDIDATE_A.md) giữ mapping đã chốt và số liệu cấu trúc dự kiến; chưa nhận số liệu đó là benchmark.

- Gate ngưỡng trước đây: đã bỏ yêu cầu phải chốt ngưỡng chất lượng/tài nguyên trước code hoặc kiểm CPU. Chủ dự án chỉ định không đặt ngưỡng; kiểm kỹ thuật vẫn có điều kiện đúng/sai về tensor/artifact.
- Gate teacher: chỉ giữ cho thực nghiệm thật. Fixture T5 ngẫu nhiên nhỏ CPU độc lập, không cần handoff thật và không được giả làm teacher.
- Nhánh bàn giao: chủ dự án chọn original `release/teacher-merged`, handoff chính thức `release/test-source-v2/phase03-handoff.json` (schema3/source-v2); merge-a là phụ. Kiểm model_ref/pin thật sau bàn giao, không tự lấy nhánh A. Merge A Phase2 khác ứng viên A10/10 Phase3.
- Dtype config và weights: không cast toàn model theo config float16; source/target/lưu-nạp được kiểm dtype từng tensor. Alias cùng shape không đồng nghĩa cùng storage.

Mapping A10/10 và recipe/selection không đổi. Chủ dự án đã thay policy exact Phase2 bằng [báo cáo chênh lệch](../../phase02/current/MERGE_COMPARISON.md); giữ log/JSON cũ; gate đã vận hành và bàn giao hoàn tất. Nguồn teacher/handoff đã xác minh tại [TEACHER_INPUT](TEACHER_INPUT.md).

## Kiểm tiếp runtime attention và layer norm

Đã tiếp nhận các sửa đổi ở mốc21tests và giữ nguyên chúng. Kiểm tiếp phát hiện20trường hợp có thể đổi head/d_kv/inner_dim/d_model, bucket/max_distance, attention dropout hoặc epsilon layer norm ở nguồn/đích mà weights/config gốc không đổi và verifier chưa từ chối.

Đã bổ sung đối chiếu các trường trên với config gốc của model; vẫn giữ kiểm schema/mapping/key nguồn và role/bias/index. Regression trước sửa1test/20failures; sau sửa toàn22tests đạt17,511giây, không skip. [Báo cáo](../../../artifacts/phase03/runtime-fields-cpu-20261206-001/README.md), [log cuối](../../../artifacts/phase03/runtime-fields-cpu-20261206-001/after-fix-final.log), [đối chiếu](../../../artifacts/phase03/runtime-fields-cpu-20261206-001/verification.json).

37file Phase2 được ghi nhận trước/sau giữ nguyên hash;5file Python parse được và fixture phase03 đã dọn. Chỉ kiểm CPU fixture, không inference/GPU hoặc teacher thật. Các mốc19/21tests bên dưới giữ nguyên bằng chứng. Không đặt ngưỡng hoặc đổi quyết định cấu trúc.

## Rà soát bổ sung ngày06/12/2026

Đã sửa hai lỗi được tái hiện bằng CPU fixture trước sửa:

- Reader chưa đối chiếu schema/mapping/key nguồn trong copy_verification với snapshot; có thể nhận báo cáo mâu thuẫn dù technical_verified=true. Nay kiểm đủ schema/index nguyên/mapping A và bảng key nguồn theo cùng quy tắc của bộ chuyển.
- Verifier chỉ kiểm state dict/config nên không phát hiện role, cờ relative-attention bias hoặc layer_idx runtime bị đổi. Nay kiểm role stack/block, vị trí bias và index nguyên self/cross-attention ở cả nguồn/đích.

Hai regression tests mới có14trường hợp thất bại đúng trên code cũ. Sau sửa và bổ sung trường hợp bool giả index/schema, toàn21tests đạt14,719giây, không skip. [Báo cáo rà soát](../../../artifacts/phase03/review-cpu-20261206-001/README.md), [log cuối](../../../artifacts/phase03/review-cpu-20261206-001/after-fix-final.log), [đối chiếu](../../../artifacts/phase03/review-cpu-20261206-001/verification.json).37file Phase2 trong danh sách bảo vệ giữ nguyên hash,5file Python parse được, target link local hợp lệ và fixture phase03 đã dọn.

Đã sửa OPTIONS để mọi quyết định đổi cấu trúc thuộc chủ dự án; làm rõ hash/inventory tự chứa không xác thực nguồn gốc teacher. Không đặt ngưỡng chất lượng/tài nguyên, không nạp teacher thật, không GPU/inference/benchmark/test corpus. Bằng chứng19tests ở mốc ban đầu bên dưới giữ nguyên.

## Bằng chứng kiểm kỹ thuật ban đầu

[Báo cáo](../../../artifacts/phase03/technical-cpu-20261206-001/README.md), [log cuối](../../../artifacts/phase03/technical-cpu-20261206-001/unittest-003.log), [đối chiếu](../../../artifacts/phase03/technical-cpu-20261206-001/verification.json).

Nhóm19tests kiểm mapping A/identity control; sai index/key/shape/dtype/giá trị/signed-zero; non-finite, non-CPU và LoRA; alias sai/nguồn-đích dùng chung storage; lưu-nạp mixed dtype độc lập; file thiếu/hỏng, sai mapping, pin file được cập nhật nhưng tensor vẫn sai; path/reparse/writer/overwrite và ghi partial không công bố snapshot. Không gọi forward/generate; kiểm roundtrip xác nhận CUDA chưa khởi tạo.

Lượt001 có một lỗi ở fixture alias: thay weight qua cùng nn.Embedding không thực sự phá alias. Đã sửa fixture tách module encoder, không nới validator; lượt002 đạt16tests. Sau bổ sung kiểm reader/tensor repin/source depth, lượt003 đạt19tests. Giữ các log thật, không sửa thành kết quả thành công của lần đầu.

75file Phase2/code/config/bằng chứng trong danh sách bảo vệ giữ nguyên hash;7path ghi nhận chưa tồn tại vẫn chưa tồn tại.5file Python mới parse được, các target liên kết local đã đối chiếu. Fixture phase03 được dọn sau kiểm; không dùng dữ liệu thật hoặc chạy lại suite Phase1/Phase2.

## Phần còn chưa mở

Không có quyền nạp/chuyển teacher thật, GPU, train, inference, benchmark hoặc test corpus chỉ từ kết quả CPU này. Khi mở thực nghiệm thật vẫn phải xác minh handoff đúng nhánh/config/tokenizer/hash; code kiểm fixture không thay bộ kiểm bàn giao. Báo chất lượng/tài nguyên thật để chủ dự án xem xét khi được cho phép, không tự đặt ngưỡng hoặc nhận model dùng được.

Máy đích vẫn là GIGABYTE G5 MD đã kiểm kê trong [OPTIONS](OPTIONS.md#máy-sử-dụng-đã-được-xác-định). CPU/GPU/protocol sử dụng thật và việc đóng gói ứng dụng/lookup được xử lý khi mở đúng phạm vi, không chặn chuỗi kỹ thuật đã hoàn tất ở đây.

[WORKFLOW](WORKFLOW.md) · [IMPLEMENTATION](IMPLEMENTATION.md) · [PREPARATION](PREPARATION.md)
