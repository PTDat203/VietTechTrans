# Định hướng phase 2–4

**Đối chiếu bản trình bày 09/12:** [notebook ba phase](../notebooks/ban_doc_20261209/README.md) · [sơ đồ A4](trinh_bay/README.md). Phương pháp và kết quả bên dưới giữ nguyên; lượt 18 notebook mới tách riêng với lượt 37 bản sao trước đó.

Trạng thái08/12/2026: **Phase2 và Phase3 đã hoàn tất thực thi/bàn giao local**. Teacher ORIGINAL giữ làm nguồn, A10/10 đã chọn/freeze/test và có [manifest Phase4](phase03/current/COMPLETION.md). [Hướng dẫn tiếp nhận App Product](phase03/TIEP_NHAN_APP_PRODUCT.md) phân biệt artifact cần nhận với source/docs Git; chưa có xác nhận App Product đã nhận9th hoặc triển khai Phase4. [Tổng kết Phase2](phase02/current/COMPLETION.md).

Vị trí lý thuyết, code và thực nghiệm từng phase tại [STRUCTURE](STRUCTURE.md). Tên chức năng trong tài liệu, notebook và help CLI dùng cùng nghĩa; đường dữ liệu đã pin không đổi khi tổ chức lại code.

## Mục tiêu glossary

Glossary là package riêng để tra thuật ngữ trên câu đã dịch. Model dịch A thành B; hệ thống tìm term trong B theo ngôn ngữ đầu ra, lấy translation và hai cụm giải nghĩa để chuẩn bị đánh dấu/tra cứu. Ví dụ B tiếng Việt chứa cửa sổ → entry VI trả translation=window; B tiếng Anh chứa window → entry EN trả translation=cửa sổ. Không đưa glossary vào train, đầu vào sinh bản dịch hoặc cơ chế sửa câu B.

AI hỗ trợ việc tìm và định nghĩa các thuật ngữ IT từ clean train của hai group IT, qua batch gửi thủ công. Mỗi entry độc lập có language/term/translation/groups/definition_en/definition_vi; không liên kết giữa entry hoặc tách sense. Schema2 và version theo batch, chỉ thêm mới/chống trùng, giữ định nghĩa EN/VI tối đa8 từ/64 ký tự. Xem [GLOSSARY](phase01/current/GLOSSARY.md).

## Phase 2 — nghiên cứu teacher

Thiết kế phase2 cập nhật ngày 02/12/2026 tại [bộ tài liệu phase2](phase02/README.md). Chọn model gốc `VietAI/envit5-translation`, một teacher cho hai hướng EN↔VI; không khởi tạo từ checkpoint Student v1 đã thích nghi. Train từ clean dataset đã bàn giao ở phase1; số cặp và số mẫu có hướng được tính từ manifest thực tế. Giữ cùng membership cho hai hướng, không chia lại validation/test.

Phương án đã chốt trên RTX3050Ti 4GB: base pretrained đóng băng, chỉ cập nhật một adapter LoRA chung hai hướng; q/v r4/alpha8/dropout0, bật gradient checkpointing (use_reentrant=false), FP16, batch1/accumulation8, AdamW LR2e-4, linear/warmup0, seed42,1epoch. Base vẫn tham gia tính toán; train chung không phải merge. Run thật đã hoàn tất, không nhận cấu hình này là tối ưu; config mặc định vẫn execution=false. Chi tiết và căn cứ Student v1 tại [WORKFLOW phase2](phase02/current/WORKFLOW.md).

Glossary là tài nguyên tra cứu riêng sau câu B, không đưa vào train teacher hoặc thay đổi định dạng đầu vào dịch để dạy model đọc glossary. Phase2 không triển khai cách ép hoặc sửa B bằng package; contract chuyển tiếp tại [GLOSSARY](phase02/current/GLOSSARY.md).

So sánh EnViT5 gốc với checkpoint sau train bằng validation, chrF++ chính/SacreBLEU bổ sung, theo từng hướng và ba group; review lỗi và chọn một adapter chung. Nạp đúng base/adapter → merge thành teacher đầy đủ → lưu/nạp lại cùng tokenizer → đối chiếu output/metric validation → khóa teacher merged/config/hash → chấm test baseline và teacher merged → bàn giao phase3. Không dùng test chọn epoch, sửa merge hoặc chỉnh cách tra glossary. Merge không train thêm, tự tăng chất lượng hoặc giảm kiến trúc. Theo dõi chất lượng IT lẫn General, thời gian và tài nguyên; không nhập dữ liệu/kết quả Student v1 làm kết quả 9th. Đo chất lượng dịch độc lập với khả năng tra cứu glossary; việc đánh dấu được một từ trong B không chứng minh model đã dịch đúng từ đó.

Runner bắt buộc theo dõi trực tiếp, dừng khi phát hiện lỗi và pause/resume bằng checkpoint đầy đủ tại ranh giới optimizer update. Mất điện/kill chỉ phục hồi tới checkpoint hoàn tất gần nhất; không hứa giữ toàn bộ bước chưa lưu. Xem [OPERATIONS](phase02/current/OPERATIONS.md).

Phase2 đã hoàn tất train/validation/review/select và đối chiếu merge trên8.000output. Chủ dự án chọn **merged original**, khác35output(0,4375%),0cap-hit; đối chiếu báo mức chênh lệch, không gán đạt/trượt theo exact. [Quyết định hiện hành](phase02/current/MERGE_COMPARISON.md). Merge A(38output khác) và không merge là [phương án phụ](phase02/supplementary/README.md). Teacher freeze2/test source-v2 freeze3, test đầy đủ8.000output mỗi model và handoff-v2 schema3 đã hoàn tất. Lỗi độ dài legacy giữ lịch sử; source test605/no truncate và cap sinh391 không đổi. Giữ nguyên report cũ, kiểm hash/binding/coverage và đóng corpus test cho đến freeze hợp lệ. [STATUS](phase02/current/STATUS.md), [CMD](phase02/current/RUN_FROM_CMD.md).

## Phase 3 — thu nhỏ và kế thừa trọng số

Chủ dự án đã chọn [A10/10 làm kết quả cuối nhánh chính Phase3](phase03/current/CANDIDATE_A.md), mapping cả encoder/decoder lấy lớp nguồn `[0,1,2,4,5,6,7,9,10,11]`; giữ shape và dtype từng tensor khi kế thừa. [Phase3](phase03/README.md) đã có nguồn handoff ORIGINAL hợp lệ và chuẩn bị consumer/loader/CLI/runner/notebook; [từng mốc và CMD](phase03/current/RUN_FROM_CMD.md) do chủ dự án tự gọi. A thật đã tạo/kiểm/validation/benchmark/lookup và khóa/test/bàn giao local; không đặt ngưỡng. Sáu view nguồn và sáu bản đọc Phase 3 đã Run All trên 12 bản sao mới ngày 08–09/12, chỉ CPU/file và đọc metadata/report thật; [hồ sơ mới](../artifacts/notebooks/runall-20261208-001/README.md). Kết quả thực nghiệm model vẫn đến từ CMD và artifact đã kiểm, không phải từ lần Run All này.

Nhận đúng teacher merged đã kiểm validation/khóa và chấm test ở phase2; giữ checkpoint phục hồi train riêng. Tạo model nhỏ trong cùng họ T5 encoder–decoder bằng giảm cấu trúc phù hợp và kế thừa các trọng số tương ứng đã chứa điều chỉnh LoRA; số layer có thể khác, tensor được chép phải tương thích. Không sinh bản dịch teacher để tạo nhãn huấn luyện student theo sequence-level distillation; không tự áp lại pipeline Student v1 hoặc chọn một kiến trúc student khác để học bản dịch.

Ứng viên A bỏ lớp nguồn3/8 ở mỗi stack, giữ nguyên các kích thước bên trong block; B/C/D chỉ tham khảo. Giữ nguyên trọng số của phần còn lại không bảo đảm giữ nguyên chất lượng sau khi bỏ cấu trúc. Phải đánh giá lại dịch/thuật ngữ/General và tài nguyên. Nếu cần bước huấn luyện phục hồi, phải nghiên cứu và chốt riêng; không mặc định không cần phục hồi hoặc tự mở một job học lại.

Phase3 đã triển khai bộ tìm/tra thuật ngữ Python trên B sau khi model nhỏ dịch xong và công bố lookup trên60B validation. Bộ này dùng package ngoài model, không phụ thuộc việc kế thừa kiến thức glossary qua trọng số. Kiểm riêng khả năng khớp cụm, vị trí đánh dấu, bản dịch/định nghĩa trả về và việc giữ nguyên B; không cần nghiên cứu phân biệt nhiều nghĩa. Chốt cách tìm/hiển thị bằng validation trước test cuối. Matcher đã có code/kiểm chức năng, B giữ nguyên; phần UI/API/tích hợp app chưa triển khai. Khớp span không xác nhận nghĩa entry phù hợp ngữ cảnh hoặc glossary đã hoàn tất.

## Phase 4 — định hướng bàn giao

Đầu vào nghiên cứu đã có là model A đã đánh giá ở Phase3, tokenizer, bundle glossary tạm và matcher Python trên B; chưa có bộ hiển thị/UI. App Product sở hữu tích hợp/đóng gói/vận hành ở Phase4, chưa xác nhận tiếp nhận9th trong hồ sơ hiện tại. Package cập nhật version riêng mà không cần đổi trọng số model; vẫn kiểm tra nội dung/schema và chức năng tra cứu sau cập nhật. Không dùng glossary để ép hoặc sửa bản dịch trong phạm vi đã chốt.

Định dạng triển khai, lượng tử hóa và benchmark thiết bị chưa được chốt cho 9th. Cần kiểm tra riêng chất lượng dịch sau thay đổi model và khả năng tìm/hiển thị glossary; không dùng kết quả phase4 của Student v1 làm bằng chứng cho 9th.
