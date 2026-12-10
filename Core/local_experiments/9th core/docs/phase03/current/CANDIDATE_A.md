# Ứng viên đầu tiên A — 10 encoder / 10 decoder

Ngày06/12 chọn A làm ứng viên đầu; ngày07/12/2026 chủ dự án **chọn A10/10 hiện tại làm kết quả cuối nhánh chính**, theo mapping bên dưới, chấp nhận glossary tạm và các hạn chế validation/lookup. Snapshot/kiểm kế thừa/validation/benchmark đã có, freeze/test/handoff local đã hoàn tất08/12; chưa triển khai Phase4 hoặc có xác nhận App Product tiếp nhận. [Hướng dẫn bên nhận](../TIEP_NHAN_APP_PRODUCT.md). B/C/D và phục hồi từng cấu trúc chỉ thuộc [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md), chưa kích hoạt.

## Mục tiêu, đầu vào và đầu ra

A10/10 của Phase3 là model giảm số block và chép trọng số từ teacher merged ORIGINAL. Teacher ORIGINAL Phase2 là EnViT5 đã fine-tune bằng LoRA rồi merge adapter vào trọng số model nền, xuất thành snapshot weights đầy đủ; nạp đúng snapshot này không cần adapter LoRA riêng. Tên ORIGINAL chỉ nhánh merge ban đầu đã được chọn. Merge A của Phase2 là nhánh thử cách merge trong phương án phụ.

Mục tiêu là giảm số block từ12/12 xuống10/10, kế thừa nguyên các tensor tương ứng và đánh giá mức đánh đổi chất lượng/tài nguyên trên chính máy train teacher. Không thay tokenizer, kích thước bên trong block hoặc precision từng tensor để cộng thêm lợi ích không thuộc phép giảm lớp.

Đầu vào đã dùng là **merged ORIGINAL được chủ dự án chọn**, với handoff Phase2 schema3/source-v2 và tokenizer/config/provenance đã pin. [TEACHER_INPUT](TEACHER_INPUT.md) ghi nguồn/hash; đối chiếu merge đủ8.000output/35output khác theo chính sách báo chênh lệch. A thật đã được tạo từ nguồn này và kiểm kế thừa. Không thay nguồn, mapping hoặc pin khi cập nhật tài liệu.

Đầu ra thật đã có tại run `a10-10-20261207-001`: snapshot A/tokenizer/config, mapping và báo cáo copy/lưu-nạp, validation, benchmark, lookup/review, freeze, test và handoff local. [COMPLETION](COMPLETION.md) ghi kết quả và giới hạn đã chấp nhận. Snapshot fixture chỉ dùng kiểm kỹ thuật CPU, tách riêng khỏi model thật.

## Mapping đã chốt

Index bắt đầu từ0. Cùng một danh sách nguồn áp dụng độc lập cho encoder và decoder: `[0,1,2,4,5,6,7,9,10,11]`. Bỏ lớp nguồn3 và8 ở mỗi phía; không đảo thứ tự hoặc lặp block.

| Block đích | Block encoder nguồn | Block decoder nguồn |
|---:|---:|---:|
| 0 | 0 | 0 |
| 1 | 1 | 1 |
| 2 | 2 | 2 |
| 3 | 4 | 4 |
| 4 | 5 | 5 |
| 5 | 6 | 6 |
| 6 | 7 | 7 |
| 7 | 9 | 9 |
| 8 | 10 | 10 |
| 9 | 11 | 11 |

Quy tắc tên tensor là `encoder.block.j.* ← encoder.block.k.*` và `decoder.block.j.* ← decoder.block.k.*` theo từng hàng. Runtime index của block đích là j, còn k là nguồn trong hồ sơ mapping. Mọi thành phần ngoài block vẫn lấy đúng nguồn tương ứng. Đặc biệt, layer norm cuối mỗi stack không bị bỏ khi block nguồn11 đổi thành block đích9.

Giữ lớp0 cho phép chuyển bảng relative attention bias tương ứng của từng stack; giữ lớp11 là một phần mapping đã chọn, không phải kết quả đo độ quan trọng. Sau khi bỏ lớp3/8, các lớp giữ lại nhận đầu vào qua một chuỗi xử lý khác teacher. Copy đúng tensor không chứng minh biểu diễn hay câu dịch vẫn giống teacher.

## Phần cấu trúc và weights phải giữ

| Thành phần | Yêu cầu đối với A |
|---|---|
| Số lớp | Config đích có `num_layers=10`, `num_decoder_layers=10`; không sửa config teacher |
| Kích thước | d_model768, d_ff2048,12head,d_kv64; giữ shape tensor |
| Tokenizer/vocabulary | Giữ đúng tokenizer đã bàn giao và vocab50048; pad0/eos1/decoder_start0 |
| Feed-forward | gated-gelu/gelu_new; giữ cấu trúc wi_0/wi_1/wo, activation, dropout và layer norm theo teacher |
| Embedding | Một shared embedding `[50048,768]` dùng chung encoder/decoder |
| lm_head | Tensor riêng `[50048,768]`; giữ `tie_word_embeddings=false` |
| Relative attention bias | Chép hai bảng `[32,12]` từ block0 đúng stack; giữ32bucket/max_distance128 |
| Dtype | Mỗi tensor đích giữ dtype tensor nguồn;20ma trận wo F32 còn lại, các tensor F16 tương ứng vẫn F16 |

Chép nguyên self-attention/feed-forward/layer norm ở từng encoder block; decoder block còn phải có đủ cross-attention. Không gộp các tensor có cùng shape, không cắt ma trận hoặc thêm tensor ngẫu nhiên để bù thiếu. Kiểm shape/dtype trước copy để tránh broadcast/cast ngầm; kiểm lại alias và dtype sau lưu/nạp độc lập. Căn cứ header và mã T5/PyTorch đã đọc nằm tại [PREPARATION](PREPARATION.md#quy-tắc-chép-trọng-số).

## Số liệu cấu trúc dự kiến

Theo snapshot đang quan sát và phép tính trong [PREPARATION](PREPARATION.md#ước-tính-payload-weights-khi-giữ-dtype-nguồn):

- Tổng weights dự kiến242.065.152phần tử, giảm33.037.824phần tử, khoảng12,01% so teacher.
- Giữ20tensor wo F32, tổng31.457.280phần tử F32; phần F16 còn210.607.872phần tử.
- Payload weights tính toán547.044.864byte, khoảng521,70MiB; chưa gồm header/metadata/tokenizer.

Các con số trên là phép tính payload trước thực thi; file safetensors thật có547.073.016byte do thêm header/metadata. Số đếm thật và benchmark ở [COMPLETION](COMPLETION.md). Không nhận giảm12,01% tham số là giảm12,01% thời gian hay bộ nhớ chạy.

## Các mốc và điều kiện chuyển tiếp

| Mốc | Đầu ra / trạng thái hiện hành | Điều kiện chuyển tiếp |
|---|---|---|
| Chốt thiết kế | A10/10 và mapping trên đã được chủ dự án chọn | A đã được tạo/kiểm và chọn trên bằng chứng thật; giữ mapping |
| Chuẩn bị fixture | T512/12 kích thước nhỏ CPU, weights giả mixed dtype | Không cần handoff thật; không đặt ngưỡng chất lượng/tài nguyên |
| Code và kiểm kế thừa | Model A giả độc lập, báo cáo mapping/key/shape/dtype/bytes/alias/lưu-nạp | Đạt hợp đồng kỹ thuật, không suy ra chất lượng/tài nguyên đạt |
| Đánh giá validation | Metric từng hướng/group, cap-hit/thiếu EOS, review lỗi và số đo tài nguyên | Chỉ sau quyền thực nghiệm thật/handoff; báo dữ kiện, không tự đặt ngưỡng hoặc dùng test sửa A |
| Quyết định sử dụng | Đã chọn A và glossary tạm có hạn chế; freeze/test/handoff local hoàn tất | Giữ model và hạn chế đã khóa; chưa có xác nhận App Product tiếp nhận hoặc triển khai Phase4 |

Mốc chuẩn bị07/12 trước các lệnh CMD thật: phạm vi chỉ chuẩn bị đường chính thức và kiểm CPU fixture theo [TECHNICAL_PLAN](TECHNICAL_PLAN.md), không forward/generate thật. Đã có consumer/loader/CLI và [lệnh CMD từng mốc](RUN_FROM_CMD.md); chưa nạp/chuyển teacher hoặc chạy validation/benchmark/test thật trong lượt chuẩn bị. Các thao tác thật do chủ dự án tự gọi sau gate handoff đúng nhánh.

## Khung đánh giá và phần còn chờ

Theo chỉ định mới, không đặt ngưỡng chất lượng/tài nguyên; xem phạm vi [WORKFLOW mục1.1–1.4](WORKFLOW.md#11-phạm-vi-hiện-hành-và-cách-kết-luận): kiểm kỹ thuật, chất lượng/tài nguyên và khả năng bàn giao là các kết luận riêng. Đánh giá A dùng reference thật; không cần output/metric giống teacher và không dùng bản dịch teacher làm nhãn train. Cùng tokenizer/preprocessing/prefix/decoding/metric với teacher khi so tác động bỏ block; protocol hiện có là greedy/max_new_tokens391/use_cache=false/record_and_score.

Máy đích đã xác định là GIGABYTE G5 MD dùng train teacher. Đã chuẩn bị runner GPU cuda:0 để đo cùng điều kiện teacher; đã có phép đo thật trên GPU, chưa có benchmark CPU hoặc kết luận hiệu năng sản phẩm trên máy khác. Phương pháp benchmark công khai tại [STAGES](STAGES.md), không phải ngưỡng chấp nhận. Chủ dự án yêu cầu không đặt ngưỡng chất lượng/tài nguyên; đây không phải gate cho kiểm fixture. Chủ dự án đã chấp nhận A trên bằng chứng thực tế với giới hạn; không biến quyết định thành một ngưỡng định lượng mới. Không nhận model chạy được trên GPU4GiB chỉ từ bảng payload.

Glossary tiếp tục là package riêng: câu nguồn → model A10/10 → câu B → tra term trên B, trả translation/hai định nghĩa và giữ nguyên B. Chức năng này kiểm độc lập với chất lượng dịch, không kế thừa qua weights hoặc dùng để sửa B.

Nếu kiểm kỹ thuật sai thì chưa được diễn giải kết quả như tác động giảm lớp. Chất lượng/tài nguyên chưa được đo thì báo chưa đo; sau này báo bằng chứng thật để chủ dự án xem xét, không tự tạo ngưỡng đạt/trượt. Không tự thêm train phục hồi, nhãn dịch teacher, đổi precision, cấu trúc hoặc mapping để cứu ứng viên.
