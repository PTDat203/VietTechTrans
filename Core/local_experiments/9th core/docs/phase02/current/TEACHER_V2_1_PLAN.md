# Kế hoạch teacher v2.1

Ngày lập: 06/12/2026. **Phương án dự phòng, chỉ triển khai khi có nhu cầu và đã chốt phạm vi/ngân sách.** Việc lưu kế hoạch này không mở thêm lượt sinh dữ liệu, train, ma trận thông số hoặc test.

Cập nhật07/12: [Phase 2 đã hoàn tất](COMPLETION.md), teacher merged original và handoff-v2 schema3 source-v2 giữ nguyên. Tên v2.1 chỉ nhận diện phương án nghiên cứu dự phòng; chưa đại diện cho một model đã tạo hoặc chọn. Giữ nguyên phiên dữ liệu, config, run, checkpoint và bằng chứng hiện có.

## 1. Mục tiêu và nguyên tắc đối chứng

Kiểm tra liệu bổ sung các dạng dữ liệu IT còn thiếu có giúp teacher dịch tốt hơn với recipe hiện hành hay không. Chỉ khi cần mới mở rộng sang một ma trận thông số nhỏ.

Thứ tự: **chốt data mới → train một lượt với recipe hiện tại → đánh giá validation → nếu chưa đáp ứng mục tiêu thì thử thêm vài cấu hình có lý do**. Không đồng thời thay data, learning rate, rank và số epoch rồi chỉ nhìn điểm cuối.

Lượt train với data mới và recipe hiện hành chính là ô đối chứng đầu tiên của ma trận. Nếu sau này mở ma trận, dùng lại kết quả hợp lệ của lượt đó, không train lặp cùng cấu hình để tạo thêm một ô giống hệt. Nếu kết quả đã đáp ứng mục tiêu thì có thể dừng tìm thông số.

### Giả thuyết cần kiểm trước nếu kích hoạt kế hoạch

[Phase 1](../../phase01/current/WORKFLOW.md) quy định train AI sinh, validation/test là holdout dữ liệu thực tế khóa trước sinh train. Validation trước/sau train giữ cùng membership và điểm giảm đã xuất hiện trước merge. Có thể có chênh lệch về dạng câu, văn phong, độ dài, thuật ngữ, thông báo/UI, placeholder/code hoặc độ đa dạng, khiến model thích nghi với train nhưng chuyển sang dữ liệu thực tế chưa tốt. **Chưa xác định nguyên nhân; chưa có thực nghiệm kiểm soát hoặc lượng hóa đóng góp.** Không kết luận AI sinh mặc nhiên kém hoặc là nguyên nhân chính/duy nhất; chưa tách nguồn dữ liệu khỏi lượng/coverage, LR/recipe, rank và adapter chung. Không lấy khác biệt điểm giữa các bộ đánh giá của các dự án làm chứng cứ nhân quả.

Chỉ khi chủ dự án yêu cầu mới đối chiếu thống kê/coverage train với validation và thiết kế thử nghiệm riêng, thay một yếu tố có lý do, giữ điều kiện đánh giá rõ ràng. Các loại cần bổ sung ở bước1 là đề xuất, không phải thiếu hụt đã được đo. Nếu audit chưa ủng hộ hướng bổ sung thì xem lại phạm vi trước khi tạo dữ liệu; không mặc định tăng số cặp sẽ cải thiện.

Giữ nguyên validation/test. Không lấy câu, IDs, reference hoặc mẫu lỗi cụ thể của hai tập làm nguồn sinh hay đưa vào train. Test hiện tại đã mở và chỉ dùng báo cáo teacher đã khóa; không dùng để tune/chọn lại teacher. Nếu kích hoạt nghiên cứu tương lai, phải ghi kế hoạch đánh giá riêng minh bạch về lịch sử đã mở test, không mô tả lại như một test hoàn toàn chưa từng xem. Chưa chạy thêm thống kê, sinh dữ liệu, train hoặc thực nghiệm kiểm giả thuyết này.

## 2. Bước 1 — Bổ sung và chốt phiên dataset mới

Ưu tiên các dạng đã được đề xuất trong trao đổi Phase 2: thông báo IT ngắn, tiêu đề, tài liệu và câu có placeholder. Dùng đặc điểm thống kê để định hướng độ dài/cấu trúc và nội dung cần phủ; không lấy câu, bản dịch hoặc mẫu lỗi cụ thể trong validation/test làm nguồn sinh train.

Khi triển khai:

1. Xác định phạm vi dữ liệu cần bổ sung và mục tiêu chất lượng trước khi tạo batch. Các mức số lượng trong bảng thời gian chỉ là kịch bản lập lịch, không phải quota đã duyệt.
2. Giữ nguyên train cũ, validation/test và toàn bộ bằng chứng. Tạo phiên dữ liệu bổ sung riêng, có nguồn, group và thông tin tiếp nhận; không ghi đè file cũ.
3. Thực hiện quy trình kiểm/làm sạch hiện hành, đối soát trùng với train cũ và holdout. Ghi số vào, số giữ/loại và số clean thực tế; raw không đồng nghĩa clean. Không tự thêm bộ lọc ngữ nghĩa hoặc sửa câu để cứu dữ liệu trong cleaner.
4. Chốt train mới gồm train cũ và phần bổ sung hợp lệ, có manifest/hash/counts/provenance riêng. Giữ nguyên membership và bytes của validation/test.
5. Audit token lại hai hướng. Nếu câu mới vượt chính sách độ dài hiện tại thì dừng để chốt cách xử lý, không tự truncate, bỏ câu dài hoặc giả là mọi điều kiện chạy vẫn giữ nguyên.

Với placeholder, kiểm cách giữ ký hiệu/biến khi review chất lượng nguồn và bản dịch; không âm thầm viết lại dữ liệu đã pin. Glossary vẫn là package tra cứu trên câu B sau dịch, không đưa vào train teacher.

Đầu ra cần có: phiên dataset mới có thể đối soát, số cặp clean thực tế, audit độ dài và hồ sơ khác biệt so phiên cũ. Chưa thực hiện bước này trong phạm vi lưu kế hoạch.

## 3. Bước 2 — Train đối chứng và đánh giá lại cùng validation

Khởi tạo từ cùng EnViT5 pretrained và tokenizer đã pin, gắn một adapter LoRA mới cho hai hướng. Train trên **toàn bộ tập cũ cộng phần bổ sung**. Không resume checkpoint đã học trên data cũ để thay cho lượt đối chứng này, vì như vậy lịch sử học và số lượt thấy dữ liệu cũng thay đổi.

Recipe tham chiếu từ [profile Phase 2 hiện tại](../../../artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json):

| Thành phần | Giữ ở lượt đối chứng |
|---|---|
| Model | VietAI/envit5-translation pretrained, cùng revision/tokenizer |
| LoRA | Một adapter chung EN→VI/VI→EN; q/v, r4, alpha8, dropout0, bias none |
| Learning rate / epoch | 2e-4 / một epoch |
| Optimizer / scheduler | AdamW / linear, warmup0; các tham số còn lại giữ theo profile |
| Precision / batch | FP16, micro-batch1, accumulation8 |
| Bộ nhớ / seed | Gradient checkpointing bật; seed và data seed 42 |
| Validation | Cùng membership, tokenizer, prefix, decoding và cấu hình metric |

Số optimizer update được tính lại từ số cặp clean mới và accumulation; một epoch dài hơn là hệ quả của tập train lớn hơn. Ghi số bước và thời gian thực tế, không tiếp tục dùng con số 17.948 của tập cũ như một giới hạn cố định.

Tạo run/config/profile có pin mới. Không dùng lại run-id cũ hoặc sửa hash checkpoint để vượt kiểm. Base local có thể tái sử dụng sau xác minh, không cần mặc định tải lại model. Baseline cũ là mốc tham chiếu khi điều kiện inference còn tương đương; runner hiện kiểm binding đầy đủ nên có thể cần công bố/chạy baseline cho phiên mới. Không chỉ sửa metadata của báo cáo cũ để làm nó hợp lệ.

Trước lượt dài, kiểm pin, đĩa, audit và điều kiện preflight cho data/config mới. Dùng cơ chế progress, dừng lỗi và full-state pause/resume đã có; không suy proof cũ tự đủ cho mọi dạng/độ dài dữ liệu mới.

Sau train, so sánh **base, candidate của lượt hiện tại và candidate data mới** trên cùng validation. Báo chrF++/BLEU riêng từng hướng và từng group, cap-hit/thiếu EOS, cùng review mẫu dịch. Giữ output thật và policy đánh giá; không bỏ mẫu xấu hoặc thay decoding cho một bên để làm điểm đẹp hơn.

Trước khi chọn, cần ghi mục tiêu cải thiện IT, mức giảm ở General/hướng còn lại có thể chấp nhận và cách review. Hiện chưa chốt ngưỡng số. Loss train giảm hoặc điểm tổng tăng không tự đủ để nhận teacher mới.

## 4. Chỉ khi cần mới mở ma trận thông số nhỏ

Nếu lượt đối chứng chưa đáp ứng mục tiêu, giữ dataset mới cố định và chọn một vài cấu hình có lý do, chẳng hạn khảo sát learning rate trước. Chưa chốt các giá trị LR thay thế hoặc số ô phải chạy.

| Ô thực nghiệm | Dữ liệu | Thông số | Vai trò |
|---|---|---|---|
| Ô đối chứng đã chạy ở bước 2 | Dataset mới đã khóa | Recipe hiện hành | Mốc so sánh, không chạy lặp lại |
| Ô bổ sung nếu cần | Cùng dataset mới | Thay một yếu tố đã chọn, giữ các yếu tố khác | Kiểm tác động của thay đổi đó |

Mỗi ô có run/config/hash riêng, cùng membership validation và protocol đánh giá. Không mở mặc định một ma trận lớn hoặc tiếp tục thử chỉ vì còn cấu hình có thể thay. Số ô được chốt theo câu hỏi nghiên cứu và thời gian còn lại.

Kết quả test không dùng để chọn LR, số epoch hoặc quyết định sửa data. Việc mở ma trận chưa nằm trong dự toán hai bước ở mục thời gian bên dưới; mỗi ô train mới cần thêm ngân sách riêng.

## 5. Sau khi đã chọn được teacher

Chọn bằng validation và review trước. Sau đó mới merge adapter đã chọn vào base, lưu/nạp lại model độc lập, đối chiếu validation, khóa artifact/config/hash rồi đánh giá test cuối. Theo [quyết định Phase2 mới ngày06/12](MERGE_COMPARISON.md), báo số/tỷ lệ output khác, cờ sinh và chênh lệch metric; không gán đạt/trượt theo exact hoặc đặt tolerance thay thế. Giữ kiểm integrity/coverage/binding và test chỉ sau freeze hợp lệ. Run hiện tại đã hoàn tất teacher freeze2, test source-v2 freeze3, test và handoff schema3; đó là bằng chứng của teacher hiện tại, không phải đã thực hiện kế hoạch v2.1. Kế hoạch này vẫn dự phòng chưa kích hoạt.

Báo cáo test gắn đúng phiên model đã khóa, không dùng test để quay lại chọn cấu hình. Giữ nguyên phiên teacher cũ nếu đã có; teacher mới được nhận phải có manifest bàn giao riêng cho Phase 3, không ghi đè nguồn weights mà các thực nghiệm khác đang tham chiếu.

## 6. Ước tính thời gian cho bước 1 và bước 2

Căn cứ lượt hiện tại: 71.791 cặp train, một epoch gồm 143.582 mẫu hai hướng. Log ghi khoảng **15 giờ train và 1 giờ 22 phút validation**, tổng khoảng **16 giờ 20 phút máy hoạt động**. Các mốc `validation_started`, `validation_completed` và `training_completed` nằm trong [log của lượt hiện tại](../../../jobs/phase02/r4-teacher-cmd-20261204-001/events/7268807fabe04a06976b70c82a60a0b0.jsonl). Đây là thời gian active đã ghi, không phải toàn bộ thời gian lịch có tắt máy/chờ.

Ước tính giữ cùng máy/recipe và độ dài câu gần tương đương. Thời gian train được ngoại suy theo số cặp; validation giữ nguyên 4.000 cặp/8.000 output.

| Số cặp clean bổ sung | Bước 1: tạo, clean, kiểm và chốt data | Train + validation lại | Tổng có dự phòng |
|---:|---:|---:|---:|
| 2.000 | 2–5 giờ | Khoảng 17 giờ | **22–29 giờ** |
| 5.000 | 4–9 giờ | Khoảng 17,5 giờ | **25–34 giờ** |
| 10.000 | 8–16 giờ | Khoảng 18,5 giờ | **30–42 giờ** |

Phần dữ liệu là **ước lượng công việc**, giả sử một batch 50 cặp mất khoảng 2–4 phút gửi/nhận và kiểm, cộng thời gian làm sạch/chốt phiên. Đây chưa phải tốc độ đo của đợt bổ sung. Nhiều cặp bị loại, cần review thêm hoặc cần sửa công cụ quản lý phiên thì thời gian tăng.

Cột tổng dự phòng cho cấu hình/pin phiên mới, audit/preflight, baseline nếu binding mới yêu cầu chạy lại và review kết quả. **Chưa tính merge/test, thử thêm cấu hình hoặc sửa lỗi phát sinh lớn.** Thời gian của người làm và thời gian máy có thể bố trí chồng lấp một phần; bảng không phải cam kết tiến độ.

Với kịch bản bổ sung 2.000–5.000 cặp clean, có thể lập lịch khoảng **2–3 ngày** nếu bố trí được một lượt máy chạy dài. Chỉ chạy ban đêm, pause hoặc có lỗi thì thời gian lịch dài hơn. Dữ liệu dài hơn đáng kể cũng làm ngoại suy theo số cặp kém chính xác.

## 7. Những việc cần chốt khi muốn kích hoạt kế hoạch

- Nhu cầu cải thiện cụ thể; cho phép kiểm thống kê/coverage train–validation để kiểm giả thuyết nguồn dữ liệu và xác định dạng cần bổ sung. Chưa có căn cứ coi thiếu data là nguyên nhân đã xác nhận.
- Phạm vi/số lượng dự kiến, nguồn tạo/kiểm và ngân sách; không mặc định chọn một dòng trong bảng.
- Phiên dataset/run mới, audit độ dài và cách bảo toàn validation/test cùng dữ liệu cũ.
- Điều kiện chất lượng/review, kế hoạch đánh giá tương lai minh bạch vì test hiện tại đã mở, cùng số ô đối chứng tối đa nếu cần.
- Lịch chạy CMD, người theo dõi, chỗ lưu checkpoint và dung lượng trống.

Nếu chưa có nhu cầu hoặc chưa đủ thời gian thì giữ kế hoạch ở trạng thái dự phòng. Không tự tạo dữ liệu hoặc bắt đầu train chỉ vì tài liệu đã được lưu.

## Căn cứ và tài liệu liên quan

- Quy trình ba bước: câu trả lời mới nhất của [chat chính “9th core - phase 2”](thread://01a2323d-1605-79a1-9689-539c8d5aebaa?hostId=local), được đối chiếu khi lập kế hoạch ngày 06/12/2026.
- [Quy trình Phase 2](WORKFLOW.md), [thông số hiện hành](PREPARATION.md), [vận hành CMD](RUN_FROM_CMD.md) và [trạng thái](STATUS.md).
- [Quy trình dữ liệu Phase 1](../../phase01/current/WORKFLOW.md): làm sạch, chốt và bảo toàn split.

Nội dung này lưu phương án để cân nhắc về sau; không thay recipe, ngân sách hoặc trạng thái thực nghiệm hiện hành.
