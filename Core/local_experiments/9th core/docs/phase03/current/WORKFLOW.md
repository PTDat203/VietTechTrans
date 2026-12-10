# Lý thuyết và quy trình Phase 3

Teacher là model nguồn merged ORIGINAL; student là A10/10 giảm block và chép trọng số. Checkpoint là trạng thái đã lưu để tiếp tục/đối chiếu, không phải chứng nhận chất lượng. [Tra thuật ngữ](../../trinh_bay/THUAT_NGU.md).

Trạng thái08/12/2026: **Phase3 đã hoàn tất thực thi và bàn giao local cho Phase4**. Tạo/kiểm A, validation/benchmark/lookup/review/freeze/test và handoff đã hoàn tất; [manifest](../../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json) và chuỗi pin đã xác minh. [COMPLETION](COMPLETION.md) ghi nguồn và giới hạn, [STATUS](STATUS.md) giữ lịch sử; chưa triển khai Phase4/app hoặc gói portable. Không dùng test để chọn lại A/B/C/D, phục hồi hoặc sửa glossary. Phần07/12 bên dưới ghi mốc lựa chọn/freeze trước test.


Mốc07/12/2026 trước test: chủ dự án chọn **A10/10 hiện tại làm kết quả cuối nhánh chính**, chấp nhận glossary tạm có hạn chế. Run `a10-10-20261207-001` đã có snapshot/kiểm kế thừa, validation8.000output, hai benchmark, lookup60mẫu và hồ sơ quyết định. Freeze CPU/file đã exit0, [release/freeze.json](../../../jobs/phase03/a10-10-20261207-001/release/freeze.json); **chưa test hoặc handoff A**. Không nhận A tốt nhất trong A/B/C/D.

[Hồ sơ quyết định](../../../artifacts/phase03/final-selection-20261207-001/REVIEW_DECISION.md), [review002](../../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md), [7cap-hit](../../../artifacts/phase03/review-presentation-20261207-002/CAP_HITS.md), [bảng mốc](STAGES.md), [STATUS](STATUS.md). Teacher là merged ORIGINAL đã bàn giao hợp lệ schema3/source-v2; [TEACHER_INPUT](TEACHER_INPUT.md). Lỗi GenerationConfig/cursor0 là lịch sử đã xử lý theo [audit](GENERATION_CONFIG_FIX.md), không phải trạng thái validation hiện hành; các log/report cũ giữ nguyên. [Lệnh CMD](RUN_FROM_CMD.md) phân biệt bước CPU/file và GPU do chủ dự án tự chạy.

Bên nhận nghiên cứu đọc [Hướng dẫn tiếp nhận App Product](../TIEP_NHAN_APP_PRODUCT.md): bàn giao local đã hoàn tất nhưng chưa xác nhận App Product nhận9th; Phase4/integration thuộc bên nhận, chưa thực hiện ở đây.

## 1. Mục tiêu

Tạo một model dịch EN→VI/VI→EN nhỏ hơn từ teacher merged của Phase 2, bằng cách giảm một phần cấu trúc và kế thừa trọng số tương ứng. Đo mức giảm tham số, dung lượng, tài nguyên và chất lượng theo hai hướng/ba group để quyết định có phù hợp sử dụng tiếp hay không.

Glossary hoạt động bên ngoài model: sau khi dịch A→B, tìm thuật ngữ trong B và lấy translation/định nghĩa để tra cứu. Khả năng tìm được từ glossary và chất lượng dịch là hai kết quả cần kiểm riêng.

Không lấy bản dịch teacher sinh làm nhãn train student. Việc tạo cấu trúc nhỏ và chép weights ban đầu không phải một lượt train. Nếu chất lượng giảm và cần huấn luyện phục hồi thì phải nghiên cứu/chốt phương pháp, dữ liệu, ngân sách và vận hành riêng trước khi triển khai; hiện chưa tự thêm bước đó.

### 1.1. Phạm vi hiện hành và cách kết luận

Nhánh hiện hành hoàn tất A đã chọn: hồ sơ quyết định → freeze → test A đã khóa → hồ sơ sau test và handoff. Có thể chuẩn bị tài liệu, kiểm CPU/file và ghi quyết định theo ủy quyền; model thật/GPU vẫn do chủ dự án tự CMD. B/C/D và huấn luyện phục hồi từng A/B/C/D thuộc [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md), chưa kích hoạt. **Không đặt ngưỡng chất lượng hoặc tài nguyên; không coi thiếu ngưỡng là điều kiện chặn chuỗi công việc này.** Chi tiết tại [TECHNICAL_PLAN](TECHNICAL_PLAN.md).

- **Kiểm kỹ thuật đạt:** mapping/key/shape/dtype/bytes, chia sẻ weights và lưu-nạp đúng theo hợp đồng. Kết quả này chỉ áp dụng phạm vi đã kiểm.
- **Chất lượng/tài nguyên thực tế:** đã có validation/benchmark. A nhỏ hơn và latency thấp hơn trên60mẫu×3lượt, nhưng chrF++/BLEU giảm cả hai hướng, rõ hơn VI→EN/IT communication. Giữ lỗi đổi ý/câu hỏi/literal/markup và7output lặp tới391token/khôngEOS trong hạn chế chấp nhận. Quyết định tổng thể không biến mọi problem thành acceptable.
- **Bàn giao Phase4:** là quyết định riêng sau khi có đủ bằng chứng thật, không tự suy từ copy đúng hoặc chọn cấu trúc A.

### 1.2. Vai trò tài nguyên

Máy đích là máy train teacher đã mô tả trong [OPTIONS](OPTIONS.md#máy-sử-dụng-đã-được-xác-định). Các yếu tố cần báo khi có phép đo được cho phép gồm dung lượng weights, RAM/VRAM và thời gian chờ; không giả định chúng giảm cùng tỷ lệ. Runner đã chuẩn bị đường GPU cuda:0 cho người dùng tự gọi, batch1 cùng protocol teacher; đã đo thật trên GPU; chưa benchmark CPU inference hoặc kết luận hiệu năng trên máy khác/UI. Phương pháp đo tại [STAGES](STAGES.md) và [IMPLEMENTATION](IMPLEMENTATION.md). Không đặt trần RAM/VRAM, mức tăng tốc hoặc mục tiêu số làm gate cho code/kiểm fixture.

### 1.3. Báo cáo chất lượng khi có thực nghiệm được cho phép

Giữ chrF++ chính, BLEU bổ sung, metric riêng từng hướng/ba group và tổng từng hướng; chấm với reference thật rồi báo chênh lệch so teacher hợp lệ. Không lấy trung bình che group/hướng giảm, không dùng output teacher làm nhãn train hoặc độ giống teacher làm chất lượng dịch. Căn cứ báo cáo metric ở [validation Phase2](../../../src/core9/phase02/validation.py:61).

Review lỗi nội dung/thuật ngữ/literal và cap-hit/thiếu EOS được báo riêng. `record_and_score` không chứng minh output chạm cap đạt chất lượng. Không đặt ngưỡng chrF++/BLEU, số lỗi hoặc cap-hit trong thiết kế hiện hành. Không dùng test để thay mapping, chỉnh glossary hoặc chọn lại cấu trúc.

### 1.4. Điều kiện kỹ thuật và giới hạn

| Công việc | Điều kiện vào | Kết luận được phép |
|---|---|---|
| Lý thuyết/code/kiểm CPU giả | Mapping A đã chốt; fixture độc lập, I/O dưới tests/.synthetic_runs; không cần handoff thật | Tính đúng kỹ thuật của bộ chuyển và lưu-nạp trên fixture |
| Chuyển teacher thật | Handoff Phase2 hợp lệ đúng nhánh, xác minh toàn binding và quyền thực nghiệm riêng | Đã tạo/kiểm A qua CMD; CPU giả không thay gate này |
| Đánh giá dịch/tài nguyên thật | Model/protocol và quyền thực thi phù hợp | Validation/benchmark đã có; test chỉ sau freeze; không giả kết quả hoặc tự đặt ngưỡng |
| Lựa chọn/bàn giao | Bằng chứng thật và quyết định của chủ dự án | A đã được chọn và freeze; chưa bàn giao trước khi có test/hồ sơ sau test; không đổi B/C/D/phục hồi |

## 2. Đầu vào và điều kiện bắt đầu

Với thực nghiệm thật, chỉ sử dụng teacher trong handoff Phase2 hợp lệ. Chủ dự án đã chọn **merged original**, handoff đã xác minh `release/test-source-v2/phase03-handoff.json` (schema3/source-v2) dẫn tới `release/teacher-merged/` của run r4-teacher-cmd-20261204-001. Merge A là phương án phụ, không tự lấy handoff A thay original. Manifest phải dẫn tới model/tokenizer, freeze, selection, báo cáo chênh lệch merge, test và config thật; không chỉ chép một file manifest rồi bỏ các artifact được tham chiếu. Phase2 đã hoàn tất teacher freeze2, test source-v2 freeze3, test và handoff; [quyết định hiện hành](../../phase02/current/MERGE_COMPARISON.md).

Trước khi tạo model nhỏ phải kiểm lại hash/file/binding và cấu hình của teacher thực sự được bàn giao. Không dùng base pretrained, adapter chưa merge, checkpoint probe hoặc snapshot dở làm nguồn thay thế. Bản merged chỉ dùng làm nguồn weights/inference; full checkpoint resume Phase 2 vẫn giữ riêng.

Tokenizer, prefix hai hướng và dữ liệu Phase 1 được kế thừa theo pin. Giữ membership/bytes, không clean hoặc split lại. Validation dùng phát triển và chọn model nhỏ. Test không dùng chọn số lớp, ánh xạ, decoding hoặc matcher glossary.

Chủ dự án đã chọn teacher sau train và đã có snapshot merged. Cấu trúc, header weights và các file/hash được ghi tại [TEACHER_INPUT](TEACHER_INPUT.md); snapshot có cả F16/F32 dù config ghi float16. Có thể dùng thông tin này để tiếp tục thiết kế ngay, nguồn handoff Phase2 hiện đã hợp lệ; trước thực nghiệm teacher thật vẫn cần quyền riêng và kiểm lại pin.

Đối chiếu merge original đã đủ8.000output, có35output khác(0,4375%). Chủ dự án chọn original và đổi cách báo cáo thành mức chênh lệch, không đạt/trượt theo exact. JSON/log accepted=false cũ giữ nguyên. Phase2 đã hoàn tất freeze/test/handoff. Phase3 đã nhận đúng nguồn để tạo A; nguồn bàn giao không tự cấp quyền mở thêm model/GPU. Nguồn/hash tại [TEACHER_INPUT](TEACHER_INPUT.md).

## 3. Phương pháp và ứng viên đầu đã chốt

**Chủ dự án chốt A10/10:** giảm từ12/12 xuống10encoder/10decoder, giữ nguyên kích thước bên trong block. Cả hai phía dùng mapping nguồn `[0,1,2,4,5,6,7,9,10,11]` vào block đích0–9; bỏ lớp nguồn3/8. [CANDIDATE_A](CANDIDATE_A.md) ghi bảng từng lớp, phần phải giữ, đầu vào/đầu ra và các điều kiện chuyển tiếp. A từ ứng viên đầu đã được chọn làm kết quả cuối nhánh chính theo quyết định07/12; giữ snapshot hiện có, không dùng test chọn lại.

Một block encoder có self-attention và mạng feed-forward; block decoder có thêm attention tới encoder. Khi giữ nguyên d_model, d_ff, số head và d_kv, các block cùng phía có hình dạng tensor tương thích để chép. Cấu trúc cụ thể được kiểm từ [mã T5 local](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:657>).

Mỗi model đích có bảng ánh xạ rõ: block mới số j lấy block teacher số k nào. Chép nguyên trọng số của block đã chọn, giữ thứ tự lớp. Các thành phần ngoài block như embedding, final layer norm và lm_head cũng phải có nguồn tương ứng. Không chép một phần rồi để tensor thiếu khởi tạo ngẫu nhiên mà vẫn gọi là đã kế thừa đầy đủ.

Giữ nguyên tokenizer/vocabulary và quan hệ chia sẻ trọng số của teacher. Với cấu hình local hiện tại, encoder/decoder dùng embedding chung, nhưng lm_head không được buộc dùng chung với embedding vì `tie_word_embeddings=false`. Không đổi cờ này chỉ để làm model nhỏ hơn. Chi tiết ánh xạ, relative attention bias và phương án lớp nằm ở [PREPARATION](PREPARATION.md).

## 4. Các mốc thực thi

| Mốc | Việc thực hiện | Điều kiện chuyển tiếp |
|---|---|---|
| 1. Chuẩn bị kỹ thuật | Lý thuyết A, fixture CPU và phạm vi I/O độc lập | Không cần teacher thật hoặc ngưỡng chất lượng/tài nguyên |
| 2. Code và kiểm CPU giả | Chuyển weights, kiểm mapping/dtype/alias và lưu-nạp fixture | Đạt hợp đồng kỹ thuật; không gọi forward/generate, không kết luận chất lượng |
| 3. Chuyển teacher thật (đã tạo/kiểm A) | Handoff đúng nhánh hợp lệ và quyền riêng trước tạo model | Không thiếu artifact/binding; không coi CPU pass thay handoff |
| 4. Đánh giá validation | Chấm model nhỏ và đối chiếu teacher bằng cùng protocol; đo tài nguyên | Đủ hai hướng/ba group, có metric/cap-hit, review lỗi và số đo thật |
| 5. Thử sử dụng + glossary | Dịch A→B rồi tra package trên B, giữ nguyên B | Tra đúng entry/translation/định nghĩa, span đúng; kiểm chức năng tách khỏi chất lượng dịch |
| 6. Chọn và khóa | Xem bằng chứng chất lượng/tài nguyên/lookup, không tự đặt ngưỡng, khóa model/config/package/matcher | Chủ dự án quyết định trên bằng chứng thật; không tự chấp nhận |
| 7. Test cuối và bàn giao | Chấm model đã khóa trên test, xuất manifest bằng chứng cho Phase 4 | Đủ kết quả; test không làm thay đổi lựa chọn; mọi ref/hash còn kiểm được |

Đã chuẩn bị CLI cho các mốc này; [RUN_FROM_CMD](RUN_FROM_CMD.md) tách từng lệnh CPU/GPU, artifact/exit code/gate. Bước dài và mọi nạp/chuyển model thật do người dùng tự gọi. Các stage dài đã bổ sung checkpoint và [pause/resume](PAUSE_RESUME.md): block/nhóm tensor khi create/verify, từng câu validation/test, từng phép benchmark. Pause phải lưu/kiểm trước báo paused; crash phục hồi prefix head hoàn tất gần nhất, không hứa giữ phần chưa commit. Resume không đổi binding/protocol/cursor hoặc bỏ/tính trùng; không xóa chứng cứ hoặc tự gỡ stale lock. Benchmark tách phiên và loại thời gian pause/load/warmup/checkpoint khỏi latency. Không có train phục hồi/KD; lệnh pause/resume Phase2 không điều khiển Phase3.

## 5. Phân biệt kiểm kế thừa với kiểm chất lượng

**Kiểm kỹ thuật:** mọi tensor được giữ lại phải đúng nguồn đã ghi trong mapping, shape/dtype phù hợp, giá trị chép đúng tại cùng precision; quan hệ chia sẻ weights và special token IDs đúng. Lưu/nạp lại không được làm mất hoặc tự thay trọng số. Đây là điều kiện về tính đúng của thao tác chuyển model.

**Kiểm chất lượng:** bỏ block làm thay đổi đường xử lý nên câu dịch có thể khác teacher. Không yêu cầu output/metric model nhỏ giống hệt teacher; kiểm tensor đúng mapping khác với chất lượng dịch. Phase2 cũng đã bỏ kết luận đạt/trượt theo exact và báo chênh lệch riêng. Thiết kế hiện hành không đặt ngưỡng chất lượng/tài nguyên. Kiểm kỹ thuật không cần ngưỡng đó; kết quả thực tế được báo riêng cùng quyết định và hạn chế chấp nhận.

Trên validation, báo chrF++/BLEU theo từng hướng và từng group, chênh lệch so teacher, cap-hit/thiếu EOS và lỗi review. Ưu tiên xem kỹ IT communication/technical, vẫn báo General và mọi ô giảm. Số mẫu đúng membership, raw output và policy prefix phải giữ để đối soát. Không tự lấy điểm trung bình che hướng/group giảm.

Để so tác động giảm lớp, dùng cùng tokenizer/preprocessing/decoding/metric với teacher; protocol đang dùng ở Phase 2 là greedy, max_new_tokens=391, use_cache=false, record_and_score. Không tự tăng cap, bỏ output xấu hoặc đổi cache cho một bên rồi quy kết chênh lệch cho kiến trúc. Nếu sau này benchmark cấu hình triển khai khác thì ghi thành lượt riêng, có cả chất lượng và tốc độ tương ứng.

Đo số tham số duy nhất, dung lượng weights ở cùng dtype, RAM/VRAM peak và độ trễ/tokens mỗi giây trên cùng thiết bị/độ dài câu. Tách thời gian nạp model, dịch và lookup glossary. Không suy tốc độ hoặc VRAM từ tỷ lệ số lớp/tham số; ghi warmup, số lần đo và điều kiện máy. OOM/không hữu hạn hoặc artifact sai thì dừng, không tự fallback để tạo kết quả hoàn tất.

## 6. Glossary khi thử sử dụng thực tế

Luồng tối thiểu: `A → model nhỏ → B → matcher(B, ngôn ngữ đích, package) → danh sách thuật ngữ để tra`.

Nhận ngôn ngữ đích từ yêu cầu dịch. Tìm `term` thuộc language đó trong B, lấy `translation`, `definition_en`, `definition_vi`; entry hai ngôn ngữ không cần liên kết ID. Ưu tiên cụm dài, ranh giới cụm phù hợp và giữ ký hiệu như C++/C#. Nếu chuẩn hóa Unicode/hoa-thường/khoảng trắng khi khớp thì phải ánh xạ span về chính câu B gốc.

Không đưa glossary vào input/model hoặc sửa B. Không tự phân nghĩa sâu hay thêm bộ phân loại ngữ cảnh. Một cụm trùng glossary không tự chứng minh câu đang dùng nghĩa IT; thông tin trả về là translation/hai định nghĩa đã lưu trong package, không bảo đảm nghĩa IT hoặc phù hợp câu. Mẫu vé/ticket trả nghĩa đi lại/vào cửa; resolution trong name resolution trả nghĩa ảnh số, tệp trả attachment và bản ghi trả recording có thể không phù hợp. Group trong entry mô tả nguồn IT, không dùng làm kết luận nghĩa của câu B.

Ví dụ minh họa, chưa phải output model: A=`Close the window.`, B=`Đóng cửa sổ.`. Tra entry VI `cửa sổ`, trả translation=`window` cùng hai định nghĩa ngắn; B vẫn là `Đóng cửa sổ.`. Việc tra được từ này không tự sửa hoặc chứng minh bản dịch đúng ngữ cảnh.

Kiểm riêng: đúng ngôn ngữ/entry, đủ cụm, ranh giới/ký hiệu, span không lệch, không ghi đè B, thông tin đúng với package đã pin và version cập nhật không lặp mục. Chủ dự án chấp nhận dùng tạm package v50/r02 (50/240batch), chưa duyệt nghĩa toàn bộ và không phân nghĩa ngữ cảnh. Không gọi package hoàn tất hoặc sửa bằng nội dung test. Contract dùng lại từ [GLOSSARY Phase 2](../../phase02/current/GLOSSARY.md).

## 7. Khóa, test và đầu ra Phase 4

Sau khi lựa chọn xong trên validation, khóa model nhỏ/tokenizer/config, mapping nguồn weights, protocol đánh giá, package glossary và phiên bản matcher được sử dụng. Sau đó mới đánh giá test cuối cho model nhỏ. Khi handoff Phase 2 hợp lệ, teacher phải có kết quả test của chính phiên bản được khóa; chỉ so sánh khi membership/protocol khớp, không dùng điểm test đó để chọn cấu trúc nhỏ. Handoff/test teacher cuối source-v2 đã được xác nhận, xem [STATUS Phase 2](../../phase02/current/STATUS.md).

Tập test giữ nguyên từ Phase 1. Phase 2 phải chấm tập này trước khi bàn giao teacher cho Phase 3; vì vậy, khi đánh giá model nhỏ, không mô tả nó là tập hoàn toàn mới chưa từng đánh giá. Việc chọn cấu trúc/matcher ở Phase 3 vẫn dựa trên validation, không đọc lỗi test để điều chỉnh rồi chấm lại như một lần test độc lập.

Gói bàn giao dự kiến gồm model nhỏ đầy đủ/tokenizer; teacher handoff ref/hash; config và mapping từng block/tensor; báo cáo kiểm kế thừa/lưu-nạp; validation/review và quyết định chọn; benchmark/test; package/matcher glossary và kiểm lookup. Các thành phần liên kết bằng ref/hash, không chỉ bằng tên model.

A đã được chọn và freeze; chỉ công bố bàn giao sau test và hồ sơ quyết định sau test hợp lệ. Exit0 không xác nhận mọi câu dịch đúng; giữ các lỗi validation/lookup đã biết trong giới hạn bàn giao. Bước phục hồi hoặc cách giảm khác là quyết định nghiên cứu tiếp, không tự mở job hoặc dùng nhãn dịch teacher.
