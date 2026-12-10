# Căn cứ kỹ thuật và các phương án Phase 3

Căn cứ cấu trúc lập06/12/2026 từ config/manifest/header teacher, không phải benchmark. Cập nhật07/12: A10/10 thật đã được tạo/kiểm/validation/benchmark và chủ dự án chọn làm kết quả cuối nhánh chính, freeze/test/handoff local hoàn tất08/12; chưa triển khai Phase4. Các phép tính B/C/D vẫn chỉ tham khảo, thuộc [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md).

## Cấu trúc đã kiểm từ teacher merged

Nguồn hiện tại: [config merged](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/config.json) và [manifest merged](../../../jobs/phase02/r4-teacher-cmd-20261204-001/release/teacher-merged/artifact.json). Định danh checkpoint, hash, tokenizer và giới hạn bàn giao tại [TEACHER_INPUT](TEACHER_INPUT.md). Chủ dự án đã chọn merged original và đã đối chiếu merge theo [báo cáo chênh lệch](../../phase02/current/MERGE_COMPARISON.md); teacher freeze2, test source-v2 và handoff schema3 đã được xác minh. Phase3 đã dùng nguồn này tạo/kiểm A; không cần chạy lại Phase2.

| Thành phần | Giá trị quan sát |
|---|---|
| Model / kiến trúc | VietAI/envit5-translation / T5ForConditionalGeneration |
| Revision | 840bc88104d5a4277af740eaedb024df8c3093e7 |
| Encoder / decoder | 12 / 12 block |
| d_model / d_ff | 768 / 2048 |
| Heads / d_kv | 12 / 64 |
| Vocabulary | 50.048 token trong config |
| Feed-forward | gated-gelu |
| tie_word_embeddings | false: lm_head riêng với embedding |
| Special IDs | pad0 / eos1 / decoder_start0 |
| dtype config / weights thực tế | float16 / 258 tensor F16 và 24 tensor F32 |
| Phần tử weights theo header | 275.102.976, lưu trong 282 tensor |
| model.safetensors thực tế | 625.737.120 byte, khoảng 596,75 MiB |

Không giảm vocabulary, đổi tokenizer, d_model, d_ff hoặc head trong phương án khởi đầu. Chỉ giảm block để giữ shape của các tensor cần chép. Số lớp đích10/10 và mapping nguồn `[0,1,2,4,5,6,7,9,10,11]` cho cả hai phía đã chốt; chi tiết tại [CANDIDATE_A](CANDIDATE_A.md).

## Các mức giảm lớp để cân nhắc

| Encoder/decoder | Ý nghĩa | Ước tính tham số theo config/code | Giảm so 12/12 |
|---|---|---:|---:|
| 12/12 | Teacher, đã đối chiếu header weights | 275,10 triệu | — |
| 10/10 | Bỏ ít block hơn | 242,07 triệu | 12,01% |
| 8/8 | Giảm 1/3 số block mỗi phía | 209,03 triệu | 24,02% |
| 12/6 | Giữ encoder, giảm decoder | 218,47 triệu | 20,59% |
| 6/6 | Giảm 1/2 số block mỗi phía | 175,99 triệu | 36,03% |

Hàng teacher đã đối chiếu header; bảng trên giữ phép tính cấu trúc. A hiện đã có model/benchmark thật:242.065.152tham số duy nhất, weights547.073.016byte (521,73MiB), xem [review002](../../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md). B/C/D chưa có model hoặc benchmark. Embedding/lm_head giữ nguyên nên tỷ lệ giảm tham số nhỏ hơn tỷ lệ giảm block. Dtype nguồn có cả F16/F32, không lấy số tham số × 2 byte làm dung lượng file thực. Handoff chính thức đã có; khi được cho phép nạp model vẫn phải kiểm lại snapshot, dtype và alias.

**A10/10 đã được chọn làm kết quả cuối nhánh chính** trên bằng chứng thực tế, giữ các hạn chế chất lượng/glossary; không đặt ngưỡng hoặc khẳng định tốt nhất. Các mức8/8,12/6,6/6 trong [OPTIONS](OPTIONS.md) giữ để tham khảo; không tự chuyển sang chúng theo kết quả A hoặc chạy cả bảng thành ma trận.

Mapping bắt đầu từ0. Phân biệt quyết định hiện hành với ví dụ tham khảo:

- **A đã chốt:**10block mới `0..9` ← lớp nguồn `[0,1,2,4,5,6,7,9,10,11]`, áp dụng riêng encoder và decoder.
- Tham khảo8block: `0..7` ← `[0,2,3,5,6,8,9,11]`.
- Tham khảo6block: `0..5` ← `[0,2,4,7,9,11]`.

Giữ thứ tự, không lặp lớp nguồn, ghi mapping riêng cho hai phía. Mapping A đã chốt không phải kết quả đo lớp quan trọng. Thay mapping hoặc chọn phương án khác cần quyết định riêng, không tự sửa trong lúc triển khai. Bảng so sánh nằm ở [OPTIONS](OPTIONS.md#ví-dụ-mapping-lớp).

## Quy tắc chép trọng số

1. Kiểm teacher và config đích. Chỉ sửa số block theo phương án được chốt; giữ các trường khác có ảnh hưởng phép tính, activation, token IDs và alias weights.
2. Chép embedding chung, final layer norm hai phía và lm_head từ teacher. Giữ lm_head riêng khi cờ tie=false; không buộc chung chỉ để tiết kiệm tham số.
3. Với mỗi block đích j, chép toàn bộ tensor từ block nguồn đã ghi, gồm self-attention, feed-forward, layer norm và cross-attention của decoder. Đổi index trong key theo mapping đích, không đổi shape hoặc cắt từng tensor tùy ý.
4. T5 local đặt relative attention bias ở self-attention của block0, mỗi stack một bảng. Phương án khởi đầu giữ block nguồn0 làm block đích0 để chuyển đúng bảng này; không tự thêm/xóa bias hoặc để bảng khởi tạo ngẫu nhiên. [T5Stack local](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:893>).
5. Kiểm đủ key đích và alias đúng; mọi tensor có nguồn xác định, shape/dtype/giá trị đúng tại cùng precision. Giữ dtype F32 của ma trận wo trong các block được chép, không mặc định ép tất cả sang F16. Việc gọi copy không tự chứng minh dtype đúng: [Tensor.copy_ local](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/torch/_tensor_docs.py:1149>) cho phép tensor nguồn khác dtype/shape broadcast được. Vì vậy phải kiểm shape bằng nhau và chuẩn bị tensor đích đúng dtype trước copy, rồi kiểm lại; không dùng broadcast hoặc cast ngầm. Không dùng strict=False để bỏ qua tensor thiếu. Nếu serialize không lưu các alias trùng storage thành file riêng thì vẫn phải kiểm chúng được khôi phục đúng khi nạp.
6. Kiểm trọng số hữu hạn, lưu thành snapshot mới, nạp lại độc lập và kiểm lại config/tensor/tokenizer. Không ghi đè teacher hoặc adapter/checkpoint Phase 2.

Hợp đồng trên được triển khai trong [transfer.py](../../../src/core9/phase03/transfer.py) và [synthetic_snapshot.py](../../../src/core9/phase03/synthetic_snapshot.py), giữ đường kiểm bằng T5 nhỏ CPU và I/O SyntheticWorkspace. Ngày07/12 bổ sung consumer schema3, loader/snapshot chính thức và CLI theo [IMPLEMENTATION](IMPLEMENTATION.md); chúng đã được chủ dự án dùng tạo/kiểm A thật. Phạm vi CPU giả và kết quả vận hành thật được phân biệt tại STATUS; không sửa các bằng chứng chuẩn bị cũ. Không cần ngưỡng chất lượng/tài nguyên hoặc handoff thật để kiểm fixture; đường thật bắt buộc xác minh handoff. Phạm vi tại [TECHNICAL_PLAN](TECHNICAL_PLAN.md), kết quả theo [STATUS](STATUS.md).

Header hiện có hai tensor `shared.weight`/`lm_head.weight`, cùng shape `[50048,768]` và F16 nhưng ở các offset khác nhau. Theo [T5ForConditionalGeneration local](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:1553>), encoder/decoder nhận cùng shared embedding; lm_head được tạo riêng khi tie=false. Đích phải giữ một embedding chung cho hai phía và lm_head độc lập. Cùng shape hoặc cùng giá trị không thay kiểm quan hệ chia sẻ storage trong model nạp lại; header không đủ xác nhận runtime alias.

Ma trận attention q/k/v/o có shape `[768,768]`; feed-forward có hai ma trận wi `[2048,768]` và wo `[768,2048]`; layer norm có shape `[768]`. Giữ các kích thước hiện tại cho phép copy block cùng phía mà không cắt tensor. Riêng bias `[32,12]` nằm ở block0 mỗi stack. Giữ layer norm cuối mỗi phía riêng biệt; không bỏ chúng theo block cuối hoặc tự gộp encoder/decoder weights.

T5 local khai báo `_keep_in_fp32_modules=["wo"]` và forward FFN chuyển activation về dtype của wo khi cần: [T5PreTrainedModel](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:783>), [T5DenseGatedActDense](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:301>). Đây là căn cứ mã nguồn liên quan dtype hỗn hợp, không thay việc kiểm tensor nguồn/đích thực tế. Loader hoặc lệnh đổi dtype toàn model có thể làm sai thiết kế kế thừa; cần xác minh lại dtype từng tensor cả khi nạp trong bộ nhớ và sau lưu/nạp độc lập.

## Ước tính payload weights khi giữ dtype nguồn

Chỉ tính phần byte chứa các phần tử weights: `payload = 2×N_F16 + 4×N_F32`, không gồm header/metadata, tokenizer hoặc bộ nhớ chạy. Chọn tensor theo mapping đề xuất trong header, không nạp tensor values hoặc tạo model. Đây là phép tính cấu trúc/dtype, không phải số đo file model nhỏ.

| Cấu trúc | Phần tử weights | Số tensor F32 wo giữ lại | Payload weights tính từ header, MiB |
|---|---:|---:|---:|
| Teacher12/12 | 275.102.976 | 24 | 596,72 |
| A10/10 | 242.065.152 | 20 | 521,70 |
| B8/8 | 209.027.328 | 16 | 446,69 |
| C12/6 | 218.466.048 | 18 | 470,69 |
| D6/6 | 175.989.504 | 12 | 371,67 |

File teacher thật là596,75MiB do còn header và8byte độ dài header; không dùng hàng payload teacher thay số byte file thật. File các model đích chưa tồn tại. Tỷ lệ giảm payload không đồng nhất với tỷ lệ giảm tham số vì tỷ trọng F16/F32; không suy peak RAM/VRAM hoặc độ trễ từ bảng này. Nguồn snapshot/hash và cách đọc header tại [TEACHER_INPUT](TEACHER_INPUT.md).

## Cách tính bảng tham số

Với cấu trúc gated-gelu đã quan sát, đặt d=d_model, a=num_heads×d_kv, f=d_ff, V=vocab_size, b=relative_attention_num_buckets và h=num_heads. Mã local dùng Linear không bias trong attention/feed-forward, T5LayerNorm chỉ có weight:

- Mỗi block encoder: `E = 4da + 3df + 2d`.
- Mỗi block decoder: `D = 8da + 3df + 3d`.
- Phần giữ cố định khi lm_head riêng: `F = 2Vd + 2bh + 2d`.
- Tổng ước tính: `N = F + L_encoder×E + L_decoder×D`.

Chỉ đếm embedding dùng chung một lần; lm_head riêng được đếm thêm một lần. Công thức giả định đúng cấu trúc trên, không attention/FFN bias hoặc module mới. Khi triển khai phải đối soát bằng số tham số duy nhất trong model thật, không lấy công thức thay kiểm tensor.

Căn cứ mã nguồn local Transformers **4.57.6** trong môi trường Phase 2:

- [T5DenseGatedActDense](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:301>): ba ma trận feed-forward không bias.
- [T5Attention](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:352>): q/k/v/o, head và relative bias.
- [T5Block](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:657>): cấu trúc encoder/decoder.
- [T5ForConditionalGeneration](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:1543>): shared embedding, encoder/decoder và lm_head.

Các liên kết mã nguồn là đường local theo môi trường hiện tại. Nếu môi trường thay đổi thì đối chiếu lại version/source, không mặc định đường hoặc hành vi thư viện còn giống.
