# Trạng thái Phase 2 — HOÀN TẤT

Sửa phạm vi view08/12 sau audit004: cả view test và handoff đối chiếu từng ID/pair/group/hướng/thứ tự với audit source-v2 đã pin, chặn ID trùng và tính lại metric từ prediction/reference đã lưu. Reference so với corpus đã khóa được ghi rõ là chưa đối chiếu trong view (check chờ), không báo mọi check đều đạt; notebook không mở corpus test và không thay gate kiểm đầy đủ của producer handoff. Legacy không có audit nguồn cũng ghi membership chưa đối chiếu. [Hồ sơ sửa và kiểm mới](../../../artifacts/reconciliation-view-scope-20261208-001/) giữ snapshot, hồi quy và kiểm file thật riêng; không thay dữ liệu/model/config/notebook hoặc repin hồ sơ cũ.

Kiểm lượt sửa phạm vi view:166tests Phase2 CPU đạt300,969giây,0failure/error/skip,0CUDA init attempts;3test có mục tiêu đạt20,551giây. Hai view trên hồ sơ thật kiểm đúng ID/thứ tự và metric đã lưu, đồng thời giữ mục reference/corpus ở trạng thái chờ đúng phạm vi; không mở corpus test hoặc nạp model. [Log166tests](../../../artifacts/reconciliation-view-scope-20261208-001/phase02-tests.log), [đối chiếu view thật](../../../artifacts/reconciliation-view-scope-20261208-001/real-readback.json). Kết quả164/615tests bên dưới giữ theo revision trước.

Bổ sung sửa08/12 sau lượt rà soát lại: view test và handoff nay dùng chung kiểm nội dung test summary và hai report con (đủ baseline/merged, count, schema/run, freeze/protocol, ref/hash, membership và model/config binding). Handoff không còn chỉ kiểm hash summary rồi báo đạt. Kiểm bằng metadata/predictions đã lưu, không mở corpus test từ notebook hoặc nạp model. [Mục lục lệnh](../../../scripts/README.md) đã bỏ câu teacher thật chưa triển khai và dẫn về sổ CMD/trạng thái đã hoàn tất. [Hồ sơ sửa hai điểm](../../../artifacts/reconciliation-handoff-view-20261208-001/) giữ snapshot trước sửa và kết quả kiểm mới riêng; không repin hồ sơ cũ.

Kiểm trước lượt sửa phạm vi view nêu trên:164tests Phase2 CPU đạt246,375giây,0failure/error/skip,0CUDA init attempts và CUDA chưa khởi tạo. Hai view trên hồ sơ thật và recheck bàn giao Phase3 bằng external SHA256 đều đạt; byte66file source lịch sử được kiểm riêng. [Log kiểm mới](../../../artifacts/reconciliation-handoff-view-20261208-001/phase02-tests-final.log) và [đối chiếu chỉ đọc](../../../artifacts/reconciliation-handoff-view-20261208-001/real-readback.json). Không lặp Phase1/Phase3 suite trong lượt sửa này; kết quả615tests bên dưới thuộc revision trước.

Sửa rà soát chung08/12: CPU optimizer đã có scope giữ toàn bộ tensor/state ở CPU, không gọi kiểm accelerator của Torch2.14; đường CUDA giữ nguyên. View handoff kiểm contract/schema/run/model/config/method/policy/flags và ref đúng trước khi báo đạt, không mở corpus test hoặc chạy model. [Hồ sơ sửa và kiểm chung](../../../artifacts/reconciliation-phase01-03-20261208-001/) giữ bản trước sửa; source thay đổi không repin teacher/config/manifest/bằng chứng cũ. Phase3 đã hoàn tất bàn giao local, các cờ của handoff Phase2 giữ mốc nguồn.

Kiểm chung trước lượt bổ sung view handoff nêu trên:615tests Phase1–3 đạt910,583giây,0failure/error/skip,0CUDA init attempts, CUDA chưa khởi tạo. Gồm389tests Phase1,164Phase2 và62Phase3, không bỏ8assertion từng lỗi ở lượt audit. [Verification](../../../artifacts/reconciliation-phase01-03-20261208-001/verification.json) ghi log mới và bảo toàn dữ liệu/model/evidence; không sửa log610tests/8fail cũ.

Xác nhận07/12/2026: người dùng đã chạy **test-v2 và handoff-v2, exit0**. Đã đối chiếu console handoff với manifest thực tế, refs/hash, model/tokenizer và hai report test bằng CPU/file. **Phase2 hoàn tất về thực thi và bàn giao teacher merged original.** Không chạy lại action/model/GPU/test hoặc tạo lại manifest/evidence trong lượt cập nhật doc.

Manifest chính thức: [release/test-source-v2/phase03-handoff.json](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json), schema3/test_protocol=source-v2. [Tổng kết, hashes và hướng dẫn nhận nguồn](COMPLETION.md).

| Mốc | Kết quả thực tế |
|---|---|
| 1. Baseline validation | Đủ8.000output trước train, giữ report/metric/flags |
| 2. Chuẩn bị | Pin model/tokenizer/dataset/config, audit/preflight và vận hành đã sử dụng |
| 3. Train | Một epoch/17.948update; validation cuối epoch8.000output |
| 4. Review/select | Review60mẫu,43acceptable/17problem; selection đã chọn theo chủ dự án |
| 5. Merge/đối chiếu | Chọn original,35/8.000output khác trước merge; báo chênh lệch, không đạt/trượt theo exact |
| 6A. Freeze | Teacher freeze2 và test source-v2 freeze3 đã công bố hợp lệ |
| 6B. Test cuối | Pretrained8.000 + teacher8.000 =16.000output, cùng4.000cặp/source-v2; summary đủ hai model |
| 7. Handoff | Handoff-v2 schema3 exit0, refs/hash đúng original và test source-v2 |

Test tổng teacher thấp hơn base ở cả hai hướng: EN→VI ΔchrF++−3,34/ΔBLEU−4,58; VI→EN−2,19/−2,38điểm. Cap-hit/without-EOS gốc2/2, teacher1/1; vẫn tính đủ theo record_and_score. [Bảng đầy đủ và giới hạn](COMPLETION.md#kết-quả-test-phải-được-giữ-đúng). Giữ teacher đã chọn; không suy hoàn tất quy trình là cải thiện chất lượng hoặc dùng test chọn lại/tune/train.

Source test605/không truncate-skip, cap sinh391; train327/target55/recipe và original weights giữ nguyên. `selection_after_test=false` đúng quy trình; `student_quality_verified=false` ghi phạm vi tại thời điểm bàn giao nguồn, không phải trạng thái Phase3 hiện tại. Merge A, không merge và teacher v2.1 vẫn là phương án phụ/chưa kích hoạt.

**Phase3 đã tạo/kiểm/đánh giá và hoàn tất bàn giao local A10/10 ngày08/12/2026.** [Tổng kết Phase3](../../phase03/current/COMPLETION.md) ghi kết quả và giới hạn; chưa có xác nhận App Product tiếp nhận hoặc triển khai Phase4. Tiếp tục đọc [TEACHER_INPUT](../../phase03/current/TEACHER_INPUT.md) → [CANDIDATE_A](../../phase03/current/CANDIDATE_A.md) → [TECHNICAL_PLAN](../../phase03/current/TECHNICAL_PLAN.md)/[STATUS](../../phase03/current/STATUS.md). Giữ A10/10/mapping đã chốt và glossary tra riêng trên B; không sinh nhãn dịch teacher cho train student.

Giả thuyết train AI sinh khác holdout thực tế **chưa xác định được nguyên nhân hoặc mức đóng góp**. [Dữ kiện, giới hạn và hướng kiểm tra dự phòng](COMPLETION.md#giả-thuyết-về-chênh-lệch-nguồn-dữ-liệu--chưa-xác-định-nguyên-nhân). Chưa chạy thêm thống kê/thực nghiệm, không thay teacher hoặc kích hoạt v2.1.

## Rà soát và sửa trước Phase3 — 07/12/2026

Viewer notebook05 nay chặn summary thiếu một model, count/schema/run sai và report sai binding. Ready của run training_completed trả next_action=null sau đối chiếu counters; không tự chạy resume hoặc Phase3. Hướng dẫn glossary chuyển qua active binding/reader r02, không đọc package base lịch sử thay source hiện hành. Tài liệu trạng thái/schema, A10/10 và độ dài test đã được đồng bộ; notebook/PDF/output cũ giữ bytes. Kiểm Phase2 dùng Python đã pin và yêu cầu không skip; xem [hướng dẫn](../../../tests/README.md) và [bằng chứng mới](../../../artifacts/phase02/reconciliation-20261207-001/verification.json). Các manifest/report cũ không repin; lượt này chỉ sửa code hiển thị/kiểm, test hồi quy và tài liệu, không chạy GPU/train/inference hoặc Phase3.

## Lịch sử trước khi hoàn tất

Các ghi chép bên dưới phản ánh thời điểm chuẩn bị/sửa lỗi; các câu chưa test/handoff không thay trạng thái hoàn tất ở đầu trang. Report/log/freeze/manifest cũ giữ nguyên bytes, kể cả lỗi legacy và accepted=false theo tiêu chí exact lúc chạy.

## Mốc07/12 trước khi chạy xong source-v2 — lịch sử sửa lỗi độ dài

Prepare-release và teacher freeze2 **đã được người dùng chạy thành công**, freeze SHA2560554e5213c20b02e6faa8f61ff5a1bf53110754b3857e6d05ef27794a584c7d4. Test-baseline legacy dừng ở mẫu real9-debian-installation-guide-20250803-deb13u1-vi-s01-54/en_to_vi. Đã đo tokenizer CPU:388token, không rỗng, vượt source327 lấy từ train. Vị trí mẫu5855; log cuối5850không là checkpoint. Pending cũ rỗng, chưa có report test hoàn chỉnh/teacher test/handoff.

Audit CPU toàn8.000input: min4/max605,7mẫu vượt327, không cắt/bỏ mẫu; prefix/EOS/token IDs giữ nguyên. Chỉ audit độ dài/coverage, không chấm chất lượng hoặc dùng test chỉnh model/train. Đã chuẩn bị policy source-v2 source605áp dụng cùng pretrained/original; train source327/target55 và cap sinh391không đổi. [Chính sách và bằng chứng](TEST_SOURCE_POLICY.md).

Code/CLI có prepare-test-v2(CPU audit + test freeze3 riêng), test-v2(GPU do người dùng gọi), handoff-v2(CPU/file). Teacher freeze2/snapshot/config/recipe/dataset/failure/pending cũ giữ nguyên. Report/summary/handoff mới dùng đường riêng và binding policy; report legacy không được reuse sai phiên. Chưa chạy ba action-v2ở run thật và chưa kiểm GPU605. Baseline cần chạy lại từ đầu, không resume từ5850. [CMD hiện hành](AFTER_STAGE5.md).

15tests có mục tiêu CPU đạt43,265giây; **toàn153tests Phase2 đạt208,419giây, không skip**. [Log](../../../artifacts/phase02/test-source-policy-20261207-001/phase02-tests-v3.log), [báo cáo/bảo vệ](../../../artifacts/phase02/test-source-policy-20261207-001/README.md). Các mốc06/12dưới đây là lịch sử trước khi người dùng freeze và mở test lần này.

Cập nhật06/12/2026 theo quyết định mới nhất. **Chọn teacher merged original để dùng tiếp; train, review/select, xuất snapshot và đối chiếu trước/sau merge trên validation đã hoàn tất.** Đối chiếu báo mức khác nhau, không gán đạt/trượt theo output/metric giống hệt. [Quyết định hiện hành và pin snapshot](MERGE_COMPARISON.md).

Run `r4-teacher-cmd-20261204-001`: một epoch/17.948update, validation đủ8.000output. Giữ [selection](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/selection.json), checkpoint được chọn và review60mẫu(43acceptable/17problem). Metric sau train giảm so pretrained ở cả hai hướng, không nhận model tốt hơn base.

| Nhánh merge | Output khác trước merge | Tỷ lệ | Cap-hit | Vai trò |
|---|---:|---:|---:|---|
| Original | 35/8.000 | 0,4375% | 0 | Được chủ dự án chọn dùng tiếp |
| A | 38/8.000 | 0,4750% | 0 | Phương án nghiên cứu phụ, đã có lượt thật |

Original và A đều có report thật; không còn mô tả A chỉ mới kiểm CPU. Các JSON/log `accepted=false`/`MERGE_MISMATCH` giữ nguyên theo tiêu chí exact cũ, không sửa thành true hoặc gọi đã khớp. [Đối chiếu số liệu chỉ đọc](../../../artifacts/phase02/merge-comparison-policy-20261206-001/observed-comparison.json).

**Đã chuẩn bị code/schema/gate mới, nhưng chưa chạy prepare-release/freeze/test/handoff cho run thật.** Bước CPU prepare-release kiểm quyết định original và report đã có, tạo báo chênh lệch mới. Freeze schema2/reader/handoff kiểm cùng quyết định/report thật, không dùng accepted=true legacy làm điều kiện chất lượng. Không chạy lại merge/validation để thay nhãn; không tự mở tập test bằng cách sửa accepted/hash. [Các việc còn lại](REMAINING_STAGES.md), [mốc6–7](AFTER_STAGE5.md).

[Merge A và base + LoRA không merge](../supplementary/README.md) được tách thành nghiên cứu phụ. Teacher v2.1 vẫn dự phòng chưa kích hoạt. Lượt đồng bộ code này bổ sung config quyết định riêng, không đổi profile/config train/recipe/data/checkpoint/weights/report cũ hoặc chạy GPU. Quyết định mới tại configs/phase02/merged-release.json gắn original bằng hash.

Kiểm code freeze cuối: **138tests Phase2 CPU đạt199,576giây, không skip**, gồm16kiểm policy mới. [Log toàn bộ](../../../artifacts/phase02/freeze-comparison-preparation-20261206-001/phase02-tests-v4.log), [báo cáo và giới hạn](../../../artifacts/phase02/freeze-comparison-preparation-20261206-001/README.md). 42kiểm có mục tiêu trước đó đạt85,231giây. Fixture T5/PEFT nhỏ và dữ liệu giả, không nạp EnViT5 hoặc mở corpus test thật; code/schema sẵn cho người dùng chạy từng mốc, không nhận các mốc thật đã hoàn tất.

Bằng chứng kiểm code A trước đây:122tests CPU đạt124,702giây, không skip; [log](../../../artifacts/phase02/merge-a-preparation-20261206-001/phase02-tests-final.log). Đó là evidence kiểm A trước đây. Lượt đồng bộ freeze có kiểm riêng tại [báo cáo mới](../../../artifacts/phase02/freeze-comparison-preparation-20261206-001/README.md); không dùng log cũ thay kết quả code mới. View/notebook nay hiển thị chênh lệch, ghi accepted cũ là lịch sử.

## Các mốc kiểm trước đây
Mốc hiển thị06/12/2026: ảnh console do chủ dự án gửi cho thấy đủ17948update và đang validation. Đã bổ sung hiển thị `validation=completed/total` cho tiến trình mở sau sửa; viewer `scripts/phase02/watch_validation.cmd` chỉ đọc status, dùng được trong CMD thứ hai với tiến trình cũ. Không can thiệp/nạp lại writer, không mở GPU job hoặc thay recipe/checkpoint. Chưa xác nhận validation hoàn tất từ ảnh; các mốc lỗi phía dưới là lịch sử trước tiến độ này.

Cập nhật05/12/2026. **Baseline hoàn tất; train thật do chủ dự án chạy đã dừng non-finite gradient ở lần thử update4745, sau4744update thành công. Latest tốt4700; chưa hoàn tất epoch/validation, chưa merge/test thật.** Đã sửa nhánh AMP overflow/replay và kiểm synthetic CPU theo yêu cầu; chưa chạy lại GPU. Không tự khởi chạy/theo dõi GPU qua Codex. [Báo cáo sửa overflow](../../../artifacts/phase02/overflow-recovery-20261205-001/README.md).

Kiểm source cuối cho nhánh overflow: **110tests Phase2 đạt114,023giây, không skip**, gồm12kiểm overflow mới bằng GradScaler CPU thật; [log](../../../artifacts/phase02/overflow-recovery-20261205-001/phase02-tests-v2.log). Giữ497file run thật/config/pin không đổi; [bằng chứng](../../../artifacts/phase02/overflow-recovery-20261205-001/verification.json). Chỉ synthetic CPU; chưa khẳng định overflow EnViT5 FP16/CUDA thật đã phục hồi.

Đã mở rộng [sổ thao tác CMD](RUN_FROM_CMD.md) cho từng mốc 2–7: điều kiện vào, lệnh riêng, artifact cần thấy, điều kiện chuyển bước và cách xử lý dừng/lỗi. Có hướng dẫn hai cửa sổ để pause, đợi checkpoint và `paused` trước resume, review JSON từng mẫu, cùng gate merge/freeze/test. Lượt bổ sung này chỉ đọc code và sửa tài liệu; không chạy lại suite, CMD ready hoặc action model. Bằng chứng kiểm chuẩn bị bên dưới giữ nguyên theo thời điểm đã ghi.

Đã đính chính phạm vi pause/resume: lần train đầu chưa có run.json thì lệnh pause có thể lỗi và chưa ghi nhận yêu cầu; chỉ gửi sau khi runner hiện tiến trình. Pause/resume chỉ điều khiển mốc 3 (gồm validation trong runner), không điều khiển merge/kiểm merge/test độc lập. Nếu train đã hoàn tất hợp lệ sát lúc gửi pause thì sang review, không resume để đợi paused. Chỉ kiểm tĩnh hướng dẫn, không đổi code/recipe/pin hoặc chạy action model.

## Trạng thái các hạng mục đã ghi tại mốc trước

| Hạng mục | Đã có | Giới hạn / phần tiếp theo |
|---|---|---|
| Dataset | 71.791 train, 4.000 validation, 4.000 test; manifest/handoff đã pin | Không thay membership hoặc clean lại |
| Base/tokenizer local | Snapshot pretrained gốc đã xác minh, dùng offline | Không phải trọng số teacher đã thích nghi |
| Audit/probe GPU | Token audit, 16 mẫu/2 update, pause/resume qua process riêng; mẫu validation dài | Không thay full epoch, chất lượng, throughput/dung lượng toàn run |
| Baseline | CMD exit 0, 8.000 output/3 cap-hit, metric/hash/membership tính lại khớp | Các lượt v1/v2 dở trước đó giữ riêng |
| Train/pause/resume | Hoàn tất một epoch/17.948 update và 8.000 output validation;0cap-hit | Checkpoint resume giữ riêng với model merged |
| Review/select | Review đủ 60 mẫu, selection đã công bố; chủ dự án chọn EnViT5 sau train | Giữ các lỗi và mức giảm metric; không nhận là tốt hơn base |
| Merge/đối chiếu | Original35/8.000output khác; A38/8.000, cả hai0cap-hit | Chọn original; báo chênh lệch, không đạt/trượt theo exact; A là phụ |
| Freeze/test/handoff | Teacher freeze2 đã xong; test baseline legacy dở do source388>327; source-v2 đã chuẩn bị | Chưa action-v2/test hoàn chỉnh/handoff, chưa GPU605 |
| Doc/notebook | Hướng dẫn CMD từng bước, sáu notebook chỉ đọc theo kiểu Phase 1 | Notebook chờ artifact của các bước chưa chạy |
| Glossary | Package riêng, schema/translation/batch/version đã có | Còn review nghĩa; lookup/UI thuộc phase 3–4, không phải điều kiện train |

Căn cứ hiện hành:

- [Bàn giao dataset](../../../artifacts/phase02/dataset_ver_1/handoff.json).
- [Audit và probe đầu](../../../artifacts/phase02/r4-check-20261204-001/README.md), [probe resume process riêng](../../../artifacts/phase02/r4-remaining-20261204-001/README.md).
- [Baseline CMD đã đối soát](../../../artifacts/phase02/baseline-cmd-review-20261204-001/README.md).
- [Báo cáo chuẩn bị các mốc còn lại](../../../artifacts/phase02/remaining-preparation-20261204-001/README.md).

Recipe đã chốt: EnViT5 pretrained đóng băng + một LoRA chung hai hướng, r4/alpha8/dropout0 q/v, FP16/batch1/accum8, LR2e-4, một epoch, gradient checkpointing. Glossary chỉ tra trên câu B sau dịch. Phase 3 thu nhỏ cùng họ T5 và kế thừa trọng số, không học nhãn dịch teacher sinh.

**Đối chiếu merge hiện hành:** báo số/tỷ lệ output khác và chênh lệch metric/cờ sinh, không gán đạt/trượt theo exact. Integrity/hash/binding/coverage vẫn bắt buộc. Các mốc lịch sử phía trên giữ tiêu chí tại thời điểm chạy; [MERGE_COMPARISON](MERGE_COMPARISON.md) là quyết định mới.

[Các mốc còn lại](REMAINING_STAGES.md) · [CMD](RUN_FROM_CMD.md) · [Notebook](../../../notebooks/phase02/README.md).
