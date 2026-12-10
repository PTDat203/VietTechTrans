# Hướng dẫn tiếp nhận cho App Product

Ngày 08/12/2026. Tài liệu cho người nhận nghiên cứu 9th core, đọc độc lập với lịch sử chat. **Phase3 đã hoàn tất thực thi và bàn giao local; chưa có bằng chứng App Product đã tiếp nhận 9th.** Việc Student v1 đã được bên app nhận không xác nhận trạng thái của 9th.

9th cung cấp A10/10 đã khóa, tokenizer, bundle glossary, mã loader/matcher và hồ sơ kết quả. App Product phụ trách Phase4: môi trường bên nhận, tích hợp, UI/API, đóng gói, vận hành và deployment. Những việc đó chưa được thực hiện trong gói nghiên cứu này. [Tổng kết Phase3](current/COMPLETION.md) là nguồn kết quả; hướng dẫn này không tạo model hoặc giao thức mới.

## 1. Điểm bắt đầu: xác minh manifest và phạm vi refs

Teacher merged ORIGINAL Phase2 là EnViT5 đã fine-tune bằng LoRA, rồi merge adapter vào trọng số model nền và xuất snapshot weights đầy đủ. ORIGINAL là nhánh merge ban đầu đã được chọn; nạp đúng snapshot ORIGINAL không cần nạp riêng adapter LoRA. Model A10/10 bàn giao cho app được tạo ở Phase3 bằng cách giảm số block và chép trọng số từ teacher này. Merge A của Phase2 là nhánh thử cách merge, được lưu riêng trong phương án phụ.

Project root tác giả: `C:/DoAn/Core/local_experiments/9th core`. Run Phase3: `jobs/phase03/a10-10-20261207-001/`.

Manifest chính thức: [handoff/phase04-handoff.json](../../jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json), byte SHA256 ngoài file:

```text
88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2
```

Kiểm byte hash này trước khi tin các pin trong manifest; `content_sha256` là hash canonical payload, không phải byte hash cả file. Giữ bản manifest nguyên bytes và `portable=false`; quyền đưa lên Git không tự biến nó thành gói portable. Bản sao trên kênh artifact phải khớp hash gốc.

| Ref | Gốc phân giải |
|---|---|
| `model_ref` và `binding.source_handoff.ref` | Project root |
| `binding.candidate.ref`, `freeze.ref`, `test.ref`, `test_comparison.ref`, `decision.ref`, `glossary.ref` | Run Phase3 |
| `files` trong `candidate/manifest.json` | Thư mục candidate |
| `code_files` trong freeze và config/path cấp project | Project root |
| Các ref của teacher handoff Phase2 | Theo [TEACHER_INPUT](current/TEACHER_INPUT.md), gồm gốc project và gốc run Phase2; không áp mặc định một gốc cho toàn cây |

Nhận riêng manifest có các đường local là chưa nhận đủ. Giữ cấu trúc tương đối khi chuyển trọn cây; launcher/root trên máy nhận được cấu hình ở Phase4, không sửa manifest cũ để làm nó khớp một đường mới.

## 2. Bộ runtime cần nhận và hồ sơ nên giữ riêng

### Thành phần runtime để bên app xây đường tích hợp

- `candidate/` gồm đúng **7 file được pin** trong bảng dưới và `candidate/manifest.json` SHA256 `7eb59ceda217f983474de8ca3ec04ffffb0cec048724673330294b552352df9c`. Không chỉ nhận model.safetensors.
- Bundle đã khóa `lookup/package.json`, SHA256 `5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472`. Đây là bundle schema1/kind phase03-glossary-bundle chứa entries và binding của package v50/r02, không phải tùy ý thay bằng package Phase1 “mới nhất”.
- Mã nguồn `src/core9/` đúng phiên freeze và `pyproject.toml`, cùng hướng dẫn/môi trường bên dưới. Nhận cả cây nguồn đã pin tránh thiếu import giữa phase; freeze pin66file Python. Các điểm chính là [model_io.py](../../src/core9/phase03/model_io.py), [transfer.py](../../src/core9/phase03/transfer.py), [lookup.py](../../src/core9/phase03/lookup.py), [tokenization.py](../../src/core9/phase02/tokenization.py), [validation.py](../../src/core9/phase02/validation.py), [data.py](../../src/core9/phase02/data.py) và các module storage/workspace được import.
- Manifest chính thức với external hash và hồ sơ quyết định/giới hạn để nhận diện phiên, kể cả khi runtime không đọc các report trong mỗi lần dịch.

| File trong candidate/ | Byte | SHA256 |
|---|---:|---|
| `config.json` | 1,733 | `f8bac1b92a8cfb505b59c5f37bb3568e25cdaefd2443dcb71035b7336dc2ca5f` |
| `generation_config.json` | 149 | `34f49d5043dafc40ac0f60a26f3ba19690bd2f2f4ea4957bdafa51d05feee63e` |
| `model.safetensors` | 547,073,016 | `c1b9fcda2796a827bbf1e44c2f4eea24976e018ffc93eb2e40c6bce55c8bd8ef` |
| `special_tokens_map.json` | 1,164 | `5fba4efb01c8bf3599a86cbf4ad1164688baed1ce88a1fc691a93ecbbc150b4a` |
| `spiece.model` | 1,102,207 | `3b4eda923bbac1726e8fda66254a8783ecc705be5577149ee8c98074efdb5de5` |
| `tokenizer.json` | 6,407,863 | `a8e295fc68ea5e19e71dd40c0a235388a9003412b0501f9a068845d4d0e5d7e6` |
| `tokenizer_config.json` | 7,152 | `ef3eda1059e41f3a40edf148131e4b2d0620e683cf6a36c915d8889856a42322` |


Đây là danh sách thành phần để chuẩn bị tích hợp, **chưa phải một gói runtime độc lập đã chạy trên máy nhận**. Hiện chưa có CLI dịch ad-hoc, server hoặc UI cho App Product. Không đưa lệnh train/test vào đường phục vụ người dùng để thay cho API dịch.

### Hồ sơ provenance/evaluation giữ cùng bàn giao, ngoài đường xử lý từng câu

Giữ manifest chính thức; `handoff/decision.json`; `release/freeze.json` và toàn bộ pin trong evidence; verification report; validation/test report, predictions và comparison; hai benchmark report; review/samples và quyết định; lookup/report, matches và bundle. Giữ teacher ORIGINAL handoff Phase2/schema3/source-v2 cùng các file nó tham chiếu, config và source code được pin. [COMPLETION](current/COMPLETION.md#những-file-phải-giữ-cùng-nguồn-bàn-giao) giải thích cây này.

Teacher weights, raw/clean train, checkpoint optimizer và corpus đánh giá không phải đầu vào bắt buộc cho một lần dịch bằng A. Tuy nhiên consumer/CLI kiểm provenance hiện có phụ thuộc cây hồ sơ và teacher nguồn để kiểm hash; không nhận bộ runtime tối giản rồi tuyên bố toàn bộ gate chính thức vẫn chạy độc lập. `load_candidate(workspace,handoff)` đi qua provenance đã xác minh; `load_local_cpu(folder)` giải mã snapshot nhưng yêu cầu caller đã xác lập nguồn trước đó. Thiết kế cách receiver kiểm bundle ít phụ thuộc hơn thuộc Phase4; chưa có consumer mới trong lượt tài liệu này.

Sau sửa guard08/12/2026, source hiện hành khác source thực thi đã pin trong freeze. Kiểm lại hồ sơ hoàn tất bằng [recheck chỉ đọc](current/IMPLEMENTATION.md#kiểm-và-giới-hạn), cần external SHA256 của manifest Phase4 và đủ cây bằng chứng. Nó kiểm binding mã lịch sử trong metadata freeze và tính lại số liệu bằng validator mới; không xác minh bytes các file source archive; không repin hồ sơ cũ hoặc cấp quyền chạy/resume bằng mã khác. Bản source trước sửa được giữ trong [hồ sơ reconciliation](../../artifacts/phase03/reconciliation-20261208-001/before/). Model/tokenizer/bundle và quyết định bàn giao không đổi.

Sau lượt sửa chung, source Phase2 trước sửa cũng được giữ tại [snapshot chung](../../artifacts/reconciliation-phase01-03-20261208-001/before/src/). Inventory mã lịch sử trong hồ sơ chung ghi ref/hash thực tế của đủ66file, ghép snapshot trước sửa với các file chưa đổi. Recheck trả `historical_code_binding_verified` và `historical_source_bytes_verified=false`; không dùng nó thay phép kiểm byte archive riêng.

## 3. Loader và môi trường đã được kiểm

A có236tensor weights lưu duy nhất:216F16/20F32,242.065.152phần tử; embedding dùng chung chỉ lưu một lần. Các tensor F32 là wo feed-forward. Config ghi dtype float16 không có nghĩa mọi tensor là F16. `tie_word_embeddings=false`: shared.weight/encoder.embed_tokens.weight/decoder.embed_tokens.weight là alias, lm_head riêng.

Loader hiện có nạp safetensors trên CPU, phục hồi alias, gán chính xác state theo dtype từng tensor và đọc GenerationConfig bằng API local chuẩn. Không thay bằng `.half()`, `.to(dtype=...)` hoặc lệnh from_pretrained ép cả model sangF16 rồi coi là cùng bản đã đánh giá. [model_io.py](../../src/core9/phase03/model_io.py), [transfer.py](../../src/core9/phase03/transfer.py). Việc chuyển model sang thiết bị trong runner không truyền dtype; giữ mixed precision. [runner.py](../../src/core9/phase03/runner.py). Không tự đặt lại lm_head thành tied hoặc thay tokenizer/generation config.

Môi trường thực nghiệm lấy từ [checkpoints/test/session.json](../../jobs/phase03/a10-10-20261207-001/checkpoints/test/session.json), identity.runtime:

| Thành phần | Phiên bản đã ghi |
|---|---|
| Python | 3.11.15, Anaconda/Windows AMD64 |
| torch | 2.14.0+cu130 |
| transformers | 4.57.6 |
| safetensors | 0.8.0 |
| tokenizers | 0.22.1 |
| sacrebleu | 2.6.0, dùng chấm metric |

Session ghi6torch threads, TF32 matmul=false/cudnn=true, CUDA_VISIBLE_DEVICES=0. Benchmark/test đã dùng RTX3050Ti Laptop4GiB trên máy tác giả; chưa kiểm receiver/device/CPU inference khác. Danh sách phiên bản là môi trường thực nghiệm ghi nhận, không phải lockfile đầy đủ mọi dependency. `pyproject.toml` hiện dependencies=[] nên `pip install` project không tự dựng đủ stack ML. Không cài môi trường hoặc chạy model trên máy nhận trong lượt này.

Wrapper [run_phase3.cmd](../../scripts/phase03/run_phase3.cmd) trỏ tuyệt đối `C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/python.exe`, tự đặt PYTHONPATH và offline. Đường này không mặc định tồn tại ở App Product; bên nhận chuẩn bị launcher/môi trường của mình ở Phase4. Các command Phase3 là runner nghiên cứu, không tự trở thành API app. Sáu view nguồn và sáu bản đọc Phase3 đã Run All trên 12 bản sao mới ngày 08–09/12, đọc metadata/report thật bằng CPU, không nạp model hoặc chạy benchmark. [Hồ sơ và output](../../artifacts/notebooks/runall-20261208-001/README.md) ghi source/hash/kernel; [chú giải notebook](../trinh_bay/NOTEBOOK.md) phân biệt chúng với output/counter theo mốc của file nguồn. Không suy mọi notebook gốc đã Run All đúng phiên từ counter.

## 4. Hợp đồng dịch EN→VI và VI→EN đã đánh giá

| Hướng | Chuỗi source gửi tokenizer | Ngôn ngữ B / prefix đầu ra loại nếu có |
|---|---|---|
| EN→VI | `en: ` + câu tiếng Anh | vi / `vi:` |
| VI→EN | `vi: ` + câu tiếng Việt | en / `en:` |

Prefix gồm mã ngôn ngữ, dấu hai chấm và **một dấu cách**; không tự thêm prompt chỉ dẫn khác. [data.py](../../src/core9/phase02/data.py) tạo view hai hướng. Tokenizer local với `add_special_tokens=True`, `truncation=False`, right padding; lấy input_ids/attention_mask. Không tự cắt/bỏ câu dài. IDs: pad=0, eos=1, decoder_start=0; giữ config/tokenizer đã pin. [tokenization.py](../../src/core9/phase02/tokenization.py).

Protocol đánh giá hiện hành: batch1, greedy `num_beams=1`, `do_sample=false`, `use_cache=false`, `max_new_tokens=391`; validation source_limit327, test source_limit605, tính trên input sau prefix/special tokens. Input vượt giới hạn tương ứng thì dừng lỗi, không truncate/skip. Đây là phạm vi đã đánh giá, không khẳng định mọi input đến605token đều có chất lượng hoặc chạy được ở mọi thiết bị. Mục tiêu latency, context limit, batching/cache/precision cho app tương lai phải đánh giá riêng; không gán lại kết quả protocol cũ cho cấu hình mới. [evaluation.py](../../src/core9/phase03/evaluation.py), [test/report.json](../../jobs/phase03/a10-10-20261207-001/test/report.json).

Sinh bằng inference_mode; `tokenizer.decode(..., skip_special_tokens=True)`. `remove_prefix(raw, language)` chỉ bỏ đúng `en:`/`vi:` nếu ở đầu chuỗi, rồi bỏ tối đa một dấu cách kế tiếp; không strip toàn câu hoặc replace mọi prefix giữa câu. B là prediction sau bước này và phải giữ nguyên khi lookup. [validation.py](../../src/core9/phase02/validation.py).

`generated_tokens=len(ids)-1`, trừ decoder start. Chạm391token được ghi cap_hit, kể cả EOS nằm ở token cuối; eos_found kiểm ids sau decoder start. ThiếuEOS trước cap là lỗi; cap-hit trong evaluation được record_and_score, không tự thêmEOS hoặc bỏ mẫu. Ở UI sau này cần hiển thị trạng thái output chưa kết thúc nếu thiếuEOS, không khẳng định dịch hoàn tất chỉ vì process exit0; cách UI xử lý thuộc App Product. Không đổi output đã khóa để xử lý lỗi.

## 5. Hợp đồng tra glossary trên B

Gọi matcher với B gốc, ngôn ngữ đầu ra `vi`/`en` và entries của bundle đã khóa. Entry gồm language/term/translation/definition_en/definition_vi/groups; group là nguồn tạo entry, không phải nhãn ngữ cảnh của B. Kết quả gồm text B, language và matches với start/end cùng entry. Ưu tiên cụm dài, kiểm ranh giới, NFC/casefold/khoảng trắng khi tìm và ánh xạ lại về B gốc. Không phân nghĩa ngữ cảnh, stemming/fuzzy hoặc sửa B. [lookup.py](../../src/core9/phase03/lookup.py).

**Offsets hiện tại là chỉ số Python str, start gồm/end không gồm trên B gốc**, theo Unicode code point, không phải byte UTF8 hay grapheme hiển thị. Chỉ số này không mặc định trùng UTF16 code unit của JavaScript, nhất là khi trước term có ký tự ngoài BMP. Bên app phải giữ cùng B và chuyển chỉ số đúng nếu cần; chưa có bộ chuyển offsets hoặc tích hợp JavaScript trong gói này.

Bundle có3.105entry, version50/r02, complete=false; lookupreport meaning_review_complete=false. runtime_verified=false trong bundle vẫn giữ phạm vi lúc đóng bundle, không sửa thành true vì bàn giao. Package chưa đủ batch và có nghĩa không phù hợp câu; tra đúng span không chứng nhận nghĩa đúng. Không lấy glossary vào train/input dịch/constrained decoding/reranking hoặc dùng thay từ trong B.

## 6. Kết quả và hạn chế đã được chấp nhận

A được chủ dự án chọn trên validation/benchmark/review, không có thực nghiệm chứng minh tốt nhất A/B/C/D. chrF++/BLEU giảm so teacher, rõ hơn VI→EN. Test: chrF++ EN→VI56,5432 so58,3333; VI→EN57,1583 so60,9107.7cap-hit/thiếuEOS validation,13test (3EN→VI/10VI→EN). Có lỗi đổi ý/câu hỏi/literal/placeholder/markup, gồm cả lỗi đã có ở teacher. Review60mẫu40acceptable/20problem được trợ lý đối chiếu theo ủy quyền, không là đánh giá người độc lập.

Glossary tệp→attachment, resolution nghĩa ảnh trong name resolution, bản ghi→recording có thể không phù hợp; vé/ticket có định nghĩa đi lại/vào cửa. Chủ dự án chấp nhận dùng tạm, không gọi package hoàn tất hoặc mọi entry có nghĩa IT. [Review002](../../artifacts/phase03/review-presentation-20261207-002/REVIEW.md), [cap-hit validation](../../artifacts/phase03/review-presentation-20261207-002/CAP_HITS.md), [kiểm test](../../artifacts/phase03/test-cmd-review-20261208-001/README.md), [quyết định bàn giao](../../jobs/phase03/a10-10-20261207-001/handoff/decision.json).

Benchmark60mẫu×3lượt cho A nhỏ hơn và latency thấp hơn trên máy/protocol đã đo; không bảo đảm tốc độ UI/thiết bị khác. Không đặt ngưỡng chất lượng/tài nguyên, không suy copy weights đúng chứng minh mọi câu đúng. Test đã mở ở Phase2 và không dùng tune/chọn lại; nhánh B/C/D/phục hồi/KD chưa kích hoạt.

## 7. Nhận qua Git hoặc kênh artifact

9th được chủ dự án cho phép công bố chính thức như Student v1; không cần xin lại ngoại lệ local-only. Tuy nhiên [docs/GITHUB.md](../GITHUB.md) và [.gitignore](../../.gitignore) hiện vẫn ignore data/jobs/artifacts/exports/models/checkpoints. Lượt rà ban đầu08/12 thấy các file này bị ignore. Sau yêu cầu sửa, đã có ngoại lệ22file đúng run và attributes LFS cho weights theo [GIT_RUNTIME](GIT_RUNTIME.md)/[inventory](GIT_RUNTIME_FILES.json); kiểm hiện tại chúng không còn bị ignore nhưng vẫn chưa track/push. **Clone Git hiện tại chưa mang file chưa được công bố; sau publication và tải đủ LFS mới có runtime được chọn, không tự có toàn bộ hồ sơ nguồn còn local.**

Trong một lần xuất bản được yêu cầu riêng, chọn rõ danh sách runtime và provenance cần chuyển, kiểm nội dung/kích thước/quyền phân phối của model/dataset/notice. Có thể đưa file artifact đã chọn lên Git với cơ chế phù hợp file lớn (ví dụ LFS nếu được thiết lập), hoặc dùng release/kho artifact/kênh nội bộ được chọn kèm source/docs qua Git. Không mặc định LFS/release/remote đã có hoặc người nhận đã tải actual blob; pointer LFS không phải weights. Giữ relative layout/hash hoặc cung cấp sơ đồ vị trí bản sao mới riêng mà không sửa manifest gốc. Việc chọn phương thức vận chuyển không thay quyền phân phối từng nguồn.

Nếu công bố qua Git phải chỉnh ignore đúng file đã chọn và dùng exact paths theo GITHUB.md, không force-add cả jobs/data hoặc bypass hook. Khi dùng kênh artifact riêng, giao kèm inventory bytes/SHA256, manifest nguyên bytes và external hash qua đầu mối tin cậy. Chỉ gọi đủ runtime/hồ sơ khi file thật đã có và hashes kiểm được. Lượt sửa chuẩn bị Git đã thay ignore/attributes chỉ cho22file; chưa stage/commit/push, tạo gói phân phối, upload hoặc gửi file. Giữ custom hook bảo vệ, không ghi đè để cài hook LFS; [GIT_RUNTIME](GIT_RUNTIME.md) nêu bước publication/LFS cần kiểm riêng.

## 8. Checklist tiếp nhận

1. Ghi rõ phiên9th/run/A10/10, người giao/người nhận, kênh và phạm vi nhận; chưa có xác nhận tiếp nhận của App Product trong hồ sơ hiện tại.
2. Kiểm byte hash manifest so với hash ngoài file ở mục1; phân giải đúng từng gốc ref. Nhận đủ file thật, không chỉ link/path local hoặc LFS pointer.
3. Đối soát7file candidate với inventory, manifest candidate, bundle glossary, decision/freeze/test cùng các pin; kiểm đúng nguồn/code/config. Không tự repin file thiếu/hash sai.
4. Xác nhận source imports và môi trường/dependencies bên nhận đủ; ghi khác biệt với môi trường đã đánh giá và thay đường Conda tác giả trong launcher riêng. Danh sách runtime tối thiểu không tự chứng minh full CLI provenance chạy được khi thiếu teacher/hồ sơ nguồn.
5. Đọc và chấp nhận phạm vi/giới hạn sử dụng trước tích hợp; giữ cap/EOS, B bất biến và quy ước offsets. Không lấy test để sửa model/glossary.
6. Kiểm chạy, khả năng sử dụng, chất lượng sau tích hợp và benchmark môi trường bên nhận thuộc Phase4. Chưa có kết quả đó ở đây; ghi nhận riêng, không gắn nhãn như đã kiểm từ Phase3.
7. Chỉ sau đối soát và xác nhận của bên nhận mới ghi “App Product đã tiếp nhận9th”. Phase3 completed/local-handoff, quyền công bố và việc Student v1 đã được nhận không thay xác nhận này.

Về10tham chiếu tài liệu cũ: xem [danh sách và mức ảnh hưởng](LICH_SU_PIN_TAI_LIEU.md). Chúng không chặn runtime hiện hành nhưng không cho phép gọi các export tài liệu Phase1 cũ đã được khôi phục đủ byte.

Không cần đọc toàn lịch sử để bắt đầu: dùng tài liệu này → COMPLETION → manifest/decision/inventory → source liên quan; các report chi tiết giữ để đối soát khi cần.
