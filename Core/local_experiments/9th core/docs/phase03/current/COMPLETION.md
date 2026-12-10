# Hoàn tất Phase 3 và bàn giao local

Ngày xác nhận: **08/12/2026**. Chủ dự án đã tự CMD hoàn tất các mốc của run `a10-10-20261207-001`, gồm test, handoff-prepare và handoff exit0. Kiểm CPU/file xác nhận manifest và chuỗi liên kết hợp lệ. **Nhánh chính Phase 3 đã hoàn tất thực thi và bàn giao local cho Phase 4**, với A10/10 và glossary tạm được chủ dự án chấp nhận cùng các hạn chế; không có nghĩa mọi câu dịch đúng hoặc glossary đã hoàn tất.

Rà soát sau bàn giao08/12 đã sửa guard/view và hướng dẫn kiểm, giữ source trước sửa riêng. Source hiện hành khác pin thực thi cũ; dùng [recheck chỉ đọc với external handoff pin](IMPLEMENTATION.md#kiểm-và-giới-hạn) để đối chiếu lại kết quả đã lưu. Không repin freeze/report/manifest hoặc suy việc sửa guard là một lần thực nghiệm mới. [Hồ sơ sửa](../../../artifacts/phase03/reconciliation-20261208-001/).

[Hướng dẫn tiếp nhận cho App Product](../TIEP_NHAN_APP_PRODUCT.md) cung cấp bộ file cần nhận, môi trường/hợp đồng runtime và checklist. Chưa có xác nhận App Product đã nhận9th; không suy việc Student v1 đã được nhận hoặc quyền đưa9th lên Git thành trạng thái chuyển giao thực tế.

Recheck hiện hành chỉ xác nhận binding code trong freeze (`historical_code_binding_verified`), không tự xác nhận bytes archive (`historical_source_bytes_verified=false`). Snapshot mã cũ và kiểm hash riêng giữ tại [hồ sơ sửa chung08/12](../../../artifacts/reconciliation-phase01-03-20261208-001/). Không sửa các kết luận/log cũ theo tên cờ mới.

## Nguồn bàn giao chính thức

[Manifest Phase4](../../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json)

- Byte SHA256: `88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2`.
- Schema1, kind `phase04-student-handoff`, run `a10-10-20261207-001`, synthetic=false.
- Model: `jobs/phase03/a10-10-20261207-001/candidate/`, cấu trúc10encoder/10decoder.
- Mapping encoder/decoder: `[0,1,2,4,5,6,7,9,10,11]` từ teacher12/12. Giữ tokenizer, dtypeF16/F32 từng tensor, shared embedding và lm_head riêng.
- Teacher là merged ORIGINAL theo [handoff Phase2 schema3/source-v2](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/test-source-v2/phase03-handoff.json); không dùng adapter chưa merge, probe hoặc merge A Phase2 thay thế.
- `quality_evaluated=true`, `quality_accepted_by_owner=true` ghi đánh giá đã thực hiện và quyết định sử dụng của chủ dự án; không phải phép chứng minh chất lượng tốt hơn teacher hoặc A tốt nhất A/B/C/D.
- `portable=false`: bàn giao tham chiếu local, phải giữ cây project, model/tokenizer/bằng chứng và môi trường. Chưa là app/UI hoặc gói phân phối độc lập; Phase4 chưa được triển khai trong lượt xác nhận này.

Trong manifest, model_ref và binding.source_handoff.ref tính từ project root; các pin freeze/test/test_comparison/decision/glossary tính từ run Phase3. Inventory bên trong candidate/manifest.json trỏ tới file trong candidate. Không di chuyển chỉ một manifest rồi coi đã chuyển đủ model hoặc thay ref/hash để che mất liên kết.

## Các mốc đã hoàn tất

| Mốc | Bằng chứng/đầu ra |
|---|---|
| 0. Thiết kế | A10/10, mapping/dtype/alias; chọn A làm kết quả cuối nhánh chính |
| 1. Nhận teacher | ready và consumer xác minh handoff ORIGINAL/schema3/source-v2 |
| 2. Tạo/kiểm A | create-a/verify-a24/24 exit0; snapshot và báo cáo kiểm kế thừa |
| 3. Validation | 8.000output; metric từng hướng/group,7cap-hit/thiếuEOS |
| 4. Tài nguyên và lookup | Teacher/A mỗi bên60mẫu×3lượt; lookup60B, package/matches đã pin |
| 5. Review và khóa | Quyết định có lý do,60rating/note theo ủy quyền, freeze exit0 |
| 6. Test A đã khóa | 4.000cặp/8.000output,13cap-hit/thiếuEOS; kiểm hash/membership và tính lại metric khớp |
| 7. Quyết định sau test và bàn giao | handoff-prepare, hồ sơ sau test có hạn chế, handoff exit0; manifest đã xác minh |

Các mốc dài có code checkpoint/pause/resume đã kiểm CPU giả; việc stage thật hoàn tất không tự chứng minh từng stage thật đã thử pause/resume. Lỗi GenerationConfig/cursor0 và audit chuyển loader giữ làm lịch sử, không phải trạng thái hiện hành.

## Đánh đổi và hạn chế phải giữ khi dùng tiếp

A có242.065.152tham số duy nhất; weights547.073.016byte, khoảng521,73MiB. Teacher có275.102.976tham số; weights625.737.120byte, khoảng596,75MiB. Benchmark đã chạy trên cùng60ID×3lượt, median latency teacher0,341giây/A0,305giây, P95 teacher1,615giây/A1,352giây. Đây là phép đo trên máy/protocol cụ thể, chưa có benchmark CPU/UI/thiết bị khác. Không suy giảm tham số thành cùng tỷ lệ giảm RAM/VRAM/latency; output length khác, RSS lấy mẫu và load A có kiểm inventory phải được ghi rõ. [Review và bảng tài nguyên](../../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md).

Chất lượng validation/test giảm so teacher; báo riêng hai hướng/ba group, không đặt ngưỡng hoặc lấy trung bình che giảm. Test tổng từng hướng:

| Hướng | Teacher chrF++ | A chrF++ | Teacher BLEU | A BLEU |
|---|---:|---:|---:|---:|
| EN→VI | 58,3333 | 56,5432 | 33,9149 | 32,1521 |
| VI→EN | 60,9107 | 57,1583 | 29,3785 | 25,2338 |

A có13cap-hit/thiếuEOS trên test (3EN→VI/10VI→EN, tất cả IT technical), teacher có1cap-hit. Validation A có7output lặp đến391token/khôngEOS. Tất cả vẫn được tính metric theo record_and_score, không bỏ mẫu hoặc sửa output/thêmEOS. [Kiểm test](../../../artifacts/phase03/test-cmd-review-20261208-001/README.md), [chẩn đoán7validation](../../../artifacts/phase03/review-presentation-20261207-002/CAP_HITS.md).

Review60validation có40acceptable/20problem do trợ lý đối chiếu theo ủy quyền, không phải chủ dự án tự chấm từng câu hoặc đánh giá người độc lập. Giữ lỗi đổi ý/câu hỏi/literal/placeholder/markup và lỗi có sẵn ở teacher; không suy lỗi dịch chứng minh copy weights sai hoặc gọi mọi mẫu acceptable vì model được chọn. [Hồ sơ lựa chọn](../../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md).

Glossary v50/r02 chỉ50/240batch, chưa duyệt nghĩa toàn bộ. Khớp span đúng không bảo đảm nghĩa entry phù hợp câu: tệp→attachment, resolution nghĩa ảnh trong name resolution, bản ghi→recording; vé/ticket trả định nghĩa đi lại/vào cửa nên không nhận mọi kết quả là nghĩa IT. Matcher không phân nghĩa ngữ cảnh. Luồng A→model→B→tra term trên B, không sửa B/input/train. Chấp nhận package tạm không tuyên bố Phase1 đã hoàn tất glossary hoặc tự cấp phép sửa package.

Test đã mở ở Phase2; A được chọn/freeze trước test Phase3. Không dùng test này để chọn lại A/B/C/D, phục hồi, đổi decoding hoặc sửa glossary rồi gọi lần đánh giá lại là test độc lập. [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md) giữ B/C/D và phục hồi từng cấu trúc chưa kích hoạt; không KD hoặc nhãn dịch teacher.

## Những file phải giữ cùng nguồn bàn giao

Giữ candidate đầy đủ, [freeze](../../../jobs/phase03/a10-10-20261207-001/release/freeze.json) và mọi pin trong evidence; [test/report](../../../jobs/phase03/a10-10-20261207-001/test/report.json), predictions/comparison; [quyết định bàn giao](../../../jobs/phase03/a10-10-20261207-001/handoff/decision.json); lookup/package/matches/report; handoff nguồn Phase2 cùng các file nó tham chiếu; code/config/tokenizer/protocol đã pin. Không sửa các flag phạm vi tại thời điểm tạo snapshot/freeze để phản ánh kết quả xuất hiện sau đó; report/test/handoff riêng là bằng chứng của các bước sau.

[Kiểm bàn giao](../../../artifacts/phase03/handoff-cmd-review-20261208-001/README.md), [verification/hash](../../../artifacts/phase03/handoff-cmd-review-20261208-001/verification.json) xác nhận 5pin trực tiếp của manifest, chuỗi nguồn/snapshot/freeze/test, bản quyết định chép nguyên bytes và hạn chế giữ nguyên. Không chạy lại model hoặc inference trong lượt kiểm.

Cập nhật tài liệu tiếp nhận08/12/2026 đã đồng bộ trạng thái trong mục lục tổng thể, bảo tồn bản trước sửa và ghi dependency/doc drift cũ tại [bằng chứng tài liệu](../../../artifacts/phase03/app-product-docs-20261208-001/README.md). Không sửa/repin manifest lịch sử hoặc model/glossary/evidence đã khóa. Trạng thái hiện hành của Phase3 ở tài liệu này và [STATUS](STATUS.md); các đoạn lịch sử có ngày không là quyền chạy lại. Lượt tài liệu chưa Git publication. [Bảng mốc](STAGES.md) · [SOP CMD đã thực hiện](RUN_FROM_CMD.md).
