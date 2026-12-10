# Lý thuyết chuyển weights A và kiểm kỹ thuật CPU

Trạng thái08/12/2026: test/handoff local A đã hoàn tất, không phải app/Phase4 đã triển khai; [COMPLETION](COMPLETION.md), [hướng dẫn App Product](../TIEP_NHAN_APP_PRODUCT.md). Phạm vi kiểm CPU giả bên dưới là hợp đồng/bằng chứng kỹ thuật riêng, không phủ nhận kết quả thật.

Mốc07/12/2026 trước test: A thật đã được chủ dự án tự tạo/kiểm/validation/benchmark/lookup, chọn làm kết quả cuối nhánh chính và freeze CPU/file; chưa test/handoff. Phạm vi fixture bên dưới vẫn chỉ nói về kiểm CPU giả; không phủ nhận kết quả thật tại [STATUS](STATUS.md). Chỉ định06/12 trước đó: hoàn thiện lý thuyết → rà mâu thuẫn → viết code → kiểm kỹ thuật bằng model/dữ liệu giả. **Không đặt ngưỡng chất lượng/tài nguyên và không dùng việc thiếu ngưỡng để chặn chuỗi này.** A10/10 và mapping trong [CANDIDATE_A](CANDIDATE_A.md) giữ nguyên.

## Hai phạm vi đầu vào

- Kiểm kỹ thuật: T5 được khởi tạo ngẫu nhiên hoàn toàn trên CPU,12/12 block nhưng kích thước rất nhỏ; weights F16/F32 giả. Không dùng pretrained, tokenizer/corpus thật, checkpoint probe hoặc nội dung test. Không cần handoff teacher cho fixture này.
- Thực nghiệm thật: vẫn cần handoff Phase2 hợp lệ và quyền thực thi riêng. Đã được giao chuẩn bị consumer schema3/loader/CLI/runner/notebook, nhưng Codex chưa thực thi model thật. Kernel vẫn nhận model CPU trong bộ nhớ; I/O fixture cũ vẫn chỉ nhận SyntheticWorkspace. Đường chính thức mới và lệnh do chủ dự án tự chạy tại [STAGES](STAGES.md), [RUN_FROM_CMD](RUN_FROM_CMD.md).

Không nhầm **merge A của Phase2** với **ứng viên A10/10 của Phase3**. Chủ dự án đã chọn merged original (`release/teacher-merged/`), còn merge A là nghiên cứu phụ. [Chính sách Phase2](../../phase02/current/MERGE_COMPARISON.md) báo35/8.000output khác, không đạt/trượt theo exact. Handoff schema3/source-v2 đã công bố và được kiểm metadata/hash; thực nghiệm thật phải đi theo handoff original hợp lệ, không tự dùng nhánh A hoặc sửa pin. Phạm vi code/kiểm CPU giả hiện tại không thay đổi.

## Bảng chuyển đầy đủ trước khi chép

Tạo config đích bằng bản sao config nguồn, chỉ đổi số lớp thành10/10. Dùng mapping đã chốt cho từng stack; các key ngoài block giữ đúng nguồn tương ứng. Mỗi key đích phải có đúng một key nguồn; mỗi tensor nguồn được giữ phải có mặt trong bảng. Không chấp nhận thiếu/thừa key, shape lệch, dtype ngoài F16/F32, tensor không hữu hạn hoặc model không nằm toàn bộ trên CPU.

Kiểm quan hệ chia sẻ trước và sau copy: shared.weight, encoder.embed_tokens.weight, decoder.embed_tokens.weight phải là cùng embedding; lm_head riêng khi tie=false; không phát sinh chia sẻ ngoài thiết kế. Tạo model đích độc lập, không dùng lại module/Parameter của nguồn. Chuẩn bị dtype từng Parameter đích theo nguồn trước copy, không cast nguồn và không dùng broadcast. Xác minh lại nguồn/đích theo mapping bằng shape, dtype và bytes tensor; không so output dịch.

Giữ block0 ở mỗi stack để chuyển đúng relative attention bias; không rescale bias theo số lớp. Block đích dùng index mới0–9, mapping lưu riêng index nguồn. Ngoài state dict, kiểm role encoder/decoder, cờ/cấu trúc relative bias và layer_idx nguyên của self/cross-attention: đổi các thuộc tính này không nhất thiết làm thay shape hoặc bytes weights. Nguồn mã T5 và Tensor.copy_ tại [PREPARATION](PREPARATION.md#quy-tắc-chép-trọng-số).

Kiểm thêm thuộc tính attention dùng trực tiếp khi tính toán: d_model, số head, d_kv, inner_dim, bucket/max_distance và dropout phải khớp config gốc của model, không chỉ config con của stack. Epsilon của các layer norm và norm cuối stack cũng phải khớp. Các thuộc tính này có thể bị đổi mà state dict/config gốc không đổi; vì vậy config và weights đúng chưa đủ kết luận runtime đúng trong phạm vi đã nêu. Căn cứ T5 local: [attention và reshape](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:348>), [layer norm dùng epsilon](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:239>). Đây là kiểm hợp đồng T5 local, không phải chứng minh mọi tùy biến forward tùy ý đều được phát hiện.

## Lưu và nạp lại fixture

I/O giới hạn dưới `tests/.synthetic_runs/<phiên>/` qua SyntheticWorkspace; từ chối path thoát scope, reparse/symlink, writer khác và đích đã tồn tại. Không đọc/gọi writer Phase2 hoặc tự tạo handoff.

Snapshot giả gồm config JSON, weights safetensors CPU và manifest hash/size với kind riêng, synthetic=true. Chỉ lưu một bản shared embedding; khi nạp phải khôi phục đúng ba tên alias, giữ lm_head riêng và dtype từng tensor. Đọc lại manifest/file/hash trước giải mã weights; thiếu file, sai hash/key/shape/dtype hoặc file chưa công bố manifest đều dừng. Không dùng từ nạp thành công để suy ra chất lượng dịch hoặc tokenizer thật đã kiểm.

Báo cáo copy lồng trong manifest phải có đúng schema/phạm vi/mapping A; bảng key nguồn phải khớp từng key tensor được nạp, không chỉ các cờ technical_verified. Reader kiểm nhất quán snapshot/inventory và báo cáo tự chứa; nó không xác thực nguồn gốc weights nếu toàn bộ dữ liệu/hash/inventory cùng được tạo lại. Chứng minh copy so nguồn cần verify_transfer với model nguồn, còn teacher thật vẫn cần chuỗi handoff được xác minh độc lập.

## Các phép kiểm cần có

| Nhóm | Điều phải chứng minh |
|---|---|
| Mapping |12/12→10/10 đúng từng key nguồn; identity mapping là control kỹ thuật; từ chối index lặp/đảo/ngoài phạm vi/mất block0 |
| Tensor | Shape/dtype/bytes đúng; lỗi ở cuối bảng bị phát hiện trước copy; nguồn không bị sửa hoặc dùng chung storage với đích |
| Cấu trúc | Config chỉ đổi số lớp; runtime role/index/head/d_kv/bias/dropout/norm epsilon khớp; embedding chung, lm_head riêng; không nhận LoRA chưa merge |
| Lưu/nạp | Snapshot giả độc lập giữ mixed dtype và alias; file bị sửa/thiếu, schema/mapping/báo cáo mâu thuẫn bị từ chối; không nhận là xác thực nguồn gốc |
| Biên I/O | Chỉ fixture scope; không ghi đè snapshot cũ; I/O lỗi không công bố manifest hoàn tất |
| Giới hạn thực thi | Không gọi forward/generate/train, không mở CUDA hoặc đọc model/dataset thật |

## Cách kết luận

Kiểm kỹ thuật có điều kiện đạt/trượt cụ thể ở trên. Đã có validation và số đo tài nguyên thật; giữ metric giảm, lỗi review và7cap-hit trong hạn chế chấp nhận. Không đặt ngưỡng hoặc tạo cờ đạt giả; không tự suy từ số lớp/tham số, tự chọn model bàn giao hoặc đổi sang B/C/D. Glossary vẫn tra riêng trên B.

## Vận hành dài bổ sung07/12

[PAUSE_RESUME](PAUSE_RESUME.md) bổ sung commit/head/receipt và ranh giới theo block/câu/phép đo; giữ hợp đồng tensor/chất lượng ở trên. Resume bind source/model/tokenizer/config/code/runtime/protocol/membership/order, không tự reset cursor. Crash chỉ giữ checkpoint head hoàn tất; benchmark tách phiên và không tính thời gian pause vào latency. Không dùng chức năng này để mở model thật trong lượt chuẩn bị.
