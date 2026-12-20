# Student v2 (Core 9th A10/10) trên ONNX Runtime: so sánh các biến thể lượng tử hoá

Đo ngày 2026-12-10/11 trên PC i5-12500H (x86_64, có kernel int8 AVX-VNNI), ONNX Runtime 1.30.0 CPU, Python 3.14,
torch 2.14 (cpu), transformers 4.57.6, sacrebleu 2.6.0. Graph: `tools/mt/build_t5_onnx.py`; đo: `tools/mt/t5_ref.py`.
Các file `.onnx` nằm ở `AppProduct/.cache/mt/core9/` (thư mục `.cache/` trong `.gitignore`, không commit); thư mục này
chỉ giữ kết quả. Hợp đồng gói: `docs/contracts/mt_package_v3.md`.

## Kết luận

1. **Graph fp32 khớp Hugging Face fp32.** `verify`: 80/80 câu (40 EN→VI + 40 VI→EN) cho cùng id greedy với
   `generate()` (giải mã của Core 9: greedy, `use_cache=false`, `max_new_tokens=391`); trên cả mẫu so sánh 400/400 câu
   trùng nguyên văn. Lệch log-prob teacher-forced lớn nhất 5,3·10⁻⁵ trên toàn vocab, 1,9·10⁻⁶ ở token được chọn
   (`verify_fp32.json`). Bảng bucket vị trí tương đối cắt ở ±128 được kiểm bằng chính hàm của transformers: không đổi
   bucket nào đến ±8 192.
2. **Khuyến nghị gói mặc định: `q44` khối 16 + clip** (`build_t5_onnx.py --variant q44 --block 16 --clip`,
   `accuracy_level` 4; 360,0 MB). Cách chọn theo yêu cầu "chất lượng trước (gần HF fp32 nhất), rồi dung lượng, rồi
   tốc độ", trong các bản chạy được trên mọi máy app hỗ trợ:
   - Loại `q8`: `MatMulNBits` 8-bit không có kernel nhanh trên ARM thiếu dotprod/i8mm (DR-07 §13). Đo trên PC khi tắt
     kernel int8 (như các máy đó): 292 ms/bước, 8,1 s/câu, gấp 6,5 lần `q4re8`. Loại `fp32`: chỉ để chứng minh khớp HF
     (968 MB, 943 MB RAM).
   - Trong các bản chỉ dùng kernel 4-bit, `q44` khối 16 gần HF nhất, gần hơn cả `q8`: 99,1 % / 99,1 % bước trùng
     token của HF khi teacher-forced, 79,5 % / 80,0 % câu trùng nguyên văn, chrF++ chênh +0,03 / −0,18 (khoảng tin
     cậy 95 % đều chứa 0). `q4re8` khối 16 chỉ đạt 97,2 % / 96,9 %, 50,0 % / 48,5 % câu trùng, và VI→EN thấp hơn HF
     0,74 chrF++ (khoảng tin cậy [−1,42; −0,04], không chứa 0).
   - Cái giá so với `q4re8` khối 16: +129 MB file, +226 MB RAM mỗi phiên, chậm hơn 1,55 lần mỗi bước khi có kernel
     int8 (14,4 so với 9,3 ms) và 1,5 lần khi không có (68 so với 45 ms trên PC; điện thoại chậm hơn PC 2–5 lần).
     **Cần đo trên máy thật** ("Kiểm tra máy này") với máy 3 GB RAM. Đo trên AVD Pixel_10a (x86_64, 4 GB RAM, chưa
     phải máy thật; cập nhật 2026-12-11): app 885 MB PSS ở màn Hội thoại khi đủ 4 mô hình giọng nói + 1 mô
     hình dịch, 996 MB ở cuối bài "Kiểm tra máy này" (sau khi đã dịch 80 câu và đọc → nghe lại; phiên
     4 luồng đã đóng trước khi đo); Student v1 khi đủ 4 + 2 mô hình: 797 MB
     (2026-10-07). APK arm64 bản release 2026-12-11: 521 MB (Student v1: 309 MB), vì `mt/model.onnx` lưu không nén
     trong APK để ánh xạ thẳng vào bộ nhớ, không chép ra bộ nhớ trong (DR-11).
   - Nếu RAM, dung lượng APK hoặc tốc độ trên máy yếu không chấp nhận được, lùi theo thứ tự: **`q44` khối 32**
     (302,7 MB, 426 MB RAM, 11,4 ms/bước; chất lượng ngang `q8`: 98,9 % / 98,7 %) rồi **`q4re8` khối 16** (230,9 MB,
     357 MB RAM, 9,3 ms/bước). Cả hai cùng graph và cùng giao diện, chỉ đóng gói lại với nhãn khác
     (`package_mt.py --source core9 --variant q44_b32c`) và ghi `run.json` của biến thể đó (`t5_ref.py record --out
     evidence/phase04/mt_core9_q44_b32c/run.json`, đường dẫn `check_apk.py` tìm theo `package_id`).
   - `q44` là biến thể thêm ngoài danh sách của hợp đồng (§4 liệt kê fp32/q8/q4/q4r/q4re8; cập nhật 2026-12-11: §4 nay
     có cả `q44`): mọi Linear và `lm_head` là cặp 4-bit + 4-bit phần dư (hai `MatMulNBits` 4-bit cộng lại), embedding
     tra bảng 8-bit khối 64 như `q4re8`.
3. **Vì sao 4-bit thường mất chất lượng:** phần mất trải đều trên mọi nhóm Linear, không có nhóm nào gánh chính
   (`sensitivity.json`, mục "Độ nhạy" dưới). Vì vậy chỉ có cách đưa mọi Linear lên 4+4 (`q44`) mới gần fp32; giữ một
   nhóm ở fp32 chỉ gỡ được tối đa khoảng 15 % phần mất. `accuracy_level` 0 (không lượng tử hoá activation) gần như không
   giúp (`q4r_b16c_a0`: 52,5 % / 48,5 % câu trùng so với 51,0 % / 47,0 %) nhưng chậm khoảng 4–5 lần trên PC (bench:
   44,6 so với 9,3 ms/bước ở `q4re8`).
4. Gói bàn giao phải là file có SHA-256 như đã đo. Build là tất định: `q44` khối 16 build lại cho đúng
   `24e95c3be436f5e1b2bfe8bd808f2ba13165ef694a27b73abc8ef1f7385016fa` (`run_q44_b16c.json`); `q4re8` khối 16 build lại
   (sau khi bỏ hash script khỏi `doc_string`) cho đúng `6dee57d4…` hai lần liên tiếp và cho kết quả giống hệt bản đã đo.
   Các file build trước lần sửa đó (`fp32`, `q8_b32`, `q4_b16c`, `q4r_b16c`, `q4r_b32c`, `q4r_b16c_a0`) chỉ khác ở
   `doc_string`; với `fp32` (bản đã `verify`) và `q4re8` đã kiểm: hash của graph (bỏ `doc_string`) trùng với bản build lại.

## Bảng kết quả

Mẫu: 100 câu General Validation (FLORES-200 dev) + 100 câu IT Validation của Phase 03 mỗi chiều, cùng cặp câu cho mọi
hệ thống (`sample.json`). chrF++ theo chính sách của app (cap R10 = min(391, 2 × id nguồn + 20)), ghi hai cách tính:
Core 9 / Core Phase 03. "Câu trùng HF": bản dịch (sau khi bỏ tiền tố) giống hệt HF fp32. "Bước trùng HF": teacher-forced
theo đầu ra HF fp32, tỉ lệ bước mà argmax của biến thể là token của HF (5 248 / 5 022 bước). ms/bước, ms/câu: bench xen
kẽ 40 câu × 3 vòng, 2 luồng, kernel int8 (`accuracy_level` 4); trong ngoặc: ms/bước khi không có kernel int8
(`accuracy_level` 0, như điện thoại ARM thiếu dotprod/i8mm; 10 câu × 2 vòng). RAM: bộ nhớ thường trú của một phiên ONNX
Runtime sau khi nạp và dịch một câu (`ram.json`).

| Hệ thống | MB | chrF++ EN→VI (Core 9 / Phase 03) | chrF++ VI→EN (Core 9 / Phase 03) | Câu trùng HF EN→VI / VI→EN | Bước trùng HF EN→VI / VI→EN | ms/bước (không int8) | ms/câu | RAM MB |
|---|---|---|---|---|---|---|---|---|
| HF fp32 (PyTorch, tham chiếu) | — | 53,81 / 53,81 | 56,43 / 56,43 | — | — | — | — | — |
| `fp32` | 968,4 | 53,81 / 53,81 | 56,43 / 56,43 | 100,0 % / 100,0 % | 100,0 % / 100,0 % | 16,32 (—) | 523 | 943 |
| **`q44_b16c` (khuyến nghị)** | 360,0 | 53,83 / 53,83 | 56,24 / 56,24 | 79,5 % / 80,0 % | 99,1 % / 99,1 % | 14,38 (68) | 534 | 583 |
| `q44_b32c` | 302,7 | 53,58 / 53,58 | 56,13 / 56,13 | 74,5 % / 72,5 % | 98,9 % / 98,7 % | 11,39 (54) | 419 | 426 |
| `q8_b32` | 280,2 | 53,59 / 53,59 | 56,11 / 56,11 | 74,5 % / 70,0 % | 98,9 % / 98,6 % | 7,38 (292) | 257 | 343 |
| `q4re8_b16c` | 230,9 | 53,79 / 53,79 | 55,69 / 55,69 | 50,0 % / 48,5 % | 97,2 % / 96,9 % | 9,26 (45) | 330 | 357 |
| `q4r_b16c` | 251,9 | 53,59 / 53,59 | 55,75 / 55,75 | 51,0 % / 47,0 % | 97,2 % / 96,8 % | 9,64 (—) | 342 | 377 |
| `q4r_b32c` | 205,9 | 53,19 / 53,19 | 56,00 / 56,00 | 55,0 % / 39,5 % | 97,4 % / 96,1 % | 7,14 (—) | 251 | 278 |
| `q4_b16c` | 190,6 | 52,62 / 52,62 | 55,02 / 55,02 | 29,5 % / 25,0 % | 94,2 % / 93,5 % | 8,37 (—) | 304 | 301 |
| Student v1 PyTorch (beam) | — | 55,53 / 55,53 | 51,20 / 51,20 | — | — | — | — | — |
| Student v1 app q4r | — | 56,05 / 56,05 | 51,42 / 51,42 | — | — | — | — | — |

Tên: `<variant>_b<khối>[c]`, `c` = có tìm ngưỡng cắt từng khối (`--clip`). `q4r_b16c_a0` (q4r khối 16,
`accuracy_level` 0) có trong `summary.json`, không đưa vào bảng.

## Cách đo

- **Mẫu** (`t5_ref.sample_rows`): với mỗi tập của Phase 03, lấy các `row_id` có ở cả hai chiều trong file dự đoán
  `evidence/phase04/mt_export_q4r/<chiều>_<tập>.predictions.jsonl` (để có sẵn đầu ra Student v1), xếp theo
  sha256(`core9-variants-v1:<tập>:<row_id>`), lấy 100 câu đầu. `sample_rows.jsonl` giữ nguồn, tham chiếu và hai đầu ra
  Student v1 (`phase03_prediction` = PyTorch beam, `prediction` = app q4r).
- **HF fp32:** nạp như `core9.phase03.model_io.load_local_cpu` (config + safetensors, `shared.weight` làm alias cho
  `encoder/decoder.embed_tokens`, `GenerationConfig` của thư mục), rồi `float()` trên CPU; `generate()` với đúng
  `protocol.decoding` của Core 9 (`do_sample=false`, `num_beams=1`, `max_new_tokens=391`, `use_cache=false`).
- **ONNX:** `t5_ref.greedy` (argmax mỗi bước, hoà lấy id nhỏ hơn như `torch.argmax`), phiên như app (2 luồng intra-op,
  1 luồng inter-op, `ORT_ENABLE_ALL`, không spin). Mỗi câu chạy một lần đến 391 token; đầu ra theo cap của app là phần
  đầu của nó (greedy không phụ thuộc cap), nên bảng có cả hai (trên mẫu này hai cách trùng nhau, xem mục Cap).
- **Metric:** (a) Core 9: `CHRF(beta=2, word_order=2)`, `BLEU(tokenize='none', lowercase=False, effective_order=False)`
  đọc từ `protocol.metric_config` của `jobs/phase03/a10-10-20261207-001/test/report.json`; (b) `core_mt.metrics.score_predictions`
  của Core Phase 03 (số của Student v1). Hai cách cho cùng số đến mọi chữ số vì cùng cấu hình sacrebleu 2.6.0. BLEU và
  số theo từng tập (General / IT) có trong `summary.json`.
- **Khoảng tin cậy chrF++** (`chrf_delta_vs_hf` trong `summary.json`): bootstrap cặp 1 000 lần trên 200 câu mỗi chiều.
  Chỉ `q4` thấp hơn HF rõ ràng ở cả hai chiều (−1,19 [−2,27; −0,17] và −1,40 [−2,48; −0,27]); `q4re8` VI→EN
  −0,74 [−1,42; −0,04]; các bản còn lại nằm trong nhiễu. Vì 200 câu nhiễu nhiều, xếp hạng dựa chủ yếu vào "bước trùng HF"
  (khoảng 10 000 bước, mỗi bước tính độc lập với các bước trước).
- **Thời gian** (`bench_a4.json`, `bench_a0.json`): mỗi vòng các mô hình lần lượt dịch cùng các câu, thứ tự xoay vòng,
  lấy trung vị; nạp mô hình và câu khởi động không tính. Hai lần bench cách nhau 40 phút lệch nhau tối đa 8 % (`q4`),
  các bản khác dưới 5 %; bảng lấy lần sau (có đủ 8 mô hình).
- **RAM** (`ram.json`): mỗi mô hình một tiến trình mới (`psutil`), hiệu bộ nhớ thường trú sau và trước khi nạp. ONNX
  Runtime giữ cả initializer lẫn bản đóng gói sẵn của `MatMulNBits`, nên các bản 4-bit chiếm 1,35–1,6 lần file
  (`q8` 1,2 lần, `fp32` 1,0 lần).

## Độ nhạy theo nhóm lớp (`sensitivity.json`)

Lượng tử hoá giả lập chỉ trọng số trong mô hình HF fp32 (4-bit khối 16 + clip như `q4r`, `lm_head` và embedding 4+4),
teacher-forced theo đầu ra HF; tỉ lệ bước trùng HF EN→VI / VI→EN:

- Mọi Linear 4-bit: 97,33 % / 96,89 % (khớp `q4r_b16c_a0` của ONNX đến 4 chữ số, xác nhận graph lượng tử hoá đúng).
- Linear giữ fp32, chỉ `lm_head` + embedding 4+4: 99,62 % / 99,60 %; mọi Linear 4+4: 99,64 % / 99,56 %. Phần dư 4-bit
  gỡ gần hết sai số; phần còn lại ở `q44` ONNX (99,1 %) chủ yếu do lượng tử hoá activation int8 (`accuracy_level` 4).
- Giữ riêng một nhóm ở fp32 (hay 4+4), phần còn lại 4-bit: self-attention encoder 97,48 / 97,09; FFN encoder
  97,68 / 97,19; self-attention decoder 97,50 / 97,17; cross-attention 97,31 / 97,31; FFN decoder 97,66 / 97,31;
  riêng `wo` của mọi FFN 4+4: 97,64 / 97,27. Không nhóm nào gỡ quá 20 % phần mất.

## Cap và EOS

Trên mẫu, HF fp32 và mọi biến thể trừ `q4` không có câu nào dài quá cap của app, chạm 391 hay thiếu EOS (đầu ra HF dài
nhất 171 token; tỉ lệ lớn nhất giữa độ dài đầu ra và cap là 0,55). `q4` có 1 câu VI→EN
(`selection_validation/fa1c2e1b…`) lặp "CASCASCAS…" đến 391 token không EOS trong khi HF dịch bình thường; cap của app
dừng nó ở 68 token và đánh dấu chưa kết thúc. Core 9 ghi 7/8 000 câu validation (5 IT technical, 2 IT
communication) và 13/8 000 câu test (đều IT technical) chạm cap, nên 400 câu không đủ để đo tỉ lệ này.

## Giới hạn

- **Dữ liệu cũ:** đây là Validation của Phase 03 (Student v1), không phải validation/test 4 000 cặp của Core 9 (không có
  trên máy này). IT Validation cùng phân phối với dữ liệu train của Student v1, nên Student v1 cao hơn hẳn ở tập IT
  (EN→VI 67,1 / 67,5 so với 57,7 của HF fp32; VI→EN 62,9 / 63,5 so với 56,2); ở General (FLORES) Student v2 cao hơn
  (EN→VI 51,8 so với 49,7 / 50,3; VI→EN 56,5 so với 45,7 / 45,7). Chưa kiểm trùng lặp giữa các câu này với dữ liệu train
  của Core 9. Số này để so các biến thể với HF, không thay số của Core (test Core 9: EN→VI 56,54, VI→EN 57,16 chrF++).
- HF fp32 chạy CPU fp32 theo yêu cầu; Core đánh giá trên GPU với trọng số F16/F32 như lưu, nên vài câu có thể khác.
- Thời gian và RAM đo trên PC x86 dùng chung với các tiến trình khác, không phải điện thoại. Trên ARM thiếu dotprod,
  `MatMulNBits` 4-bit chạy đường fp32 (cột "không int8"): đầu ra có thể khác PC vài câu (chất lượng ngang hoặc hơn, xem
  `q4r_b16c_a0`), nên golden sinh trên PC có thể lệch trên các máy đó.
- `q44` chưa chạy trên Android; RAM và tốc độ trên máy thật phải đo trước khi chốt (DR-11). Cập nhật 2026-12-11: đã
  chạy trên AVD x86_64 (Kết luận 2, DR-11 §10), máy thật chưa đo.

## File

| File | Nội dung |
|---|---|
| `verify_fp32.json` | `t5_ref.py verify`: id greedy và log-prob teacher-forced, graph fp32 so với HF fp32 |
| `sample.json`, `sample_rows.jsonl` | cách chọn mẫu, hash file nguồn, `row_id`, nguồn/tham chiếu/đầu ra Student v1 |
| `<hệ thống>.predictions.jsonl`, `.meta.json` | đầu ra từng câu (id, văn bản, EOS, cap, thời gian) và file mô hình (bytes, SHA-256, tham số build) |
| `<hệ thống>.teacher_forced.json` | log-prob token HF và số bước trùng theo từng câu (9 file ở đây là dạng đầu, chỉ có `reference` và `rows`; file mới ghi thêm SHA-256 của graph, của `hf_fp32.predictions.jsonl` và của mẫu). `<hệ thống>.teacher_forced.stale.json`, nếu có, là file dạng đầu hoặc file không đọc được đã cũ do `compare` đổi tên, không được dùng |
| `summary.json` | mọi metric theo chiều/tập, khoảng tin cậy, cap, thời gian của lượt dịch, Student v1 |
| `bench_a4.json`, `bench_a0.json`, `ram.json` | thời gian xen kẽ (có / không kernel int8) và RAM mỗi phiên |
| `sensitivity.json` | độ nhạy theo nhóm Linear |
| `run_q44_b16c.json` | `t5_ref.py record` cho bản khuyến nghị: SHA-256 mô hình, 7 file candidate khớp `candidate/manifest.json`, hash handoff khớp `88fe083b…` |

## Chạy lại (từ `AppProduct/`, venv của repo)

```bash
PY=../.venv/Scripts/python.exe; C=.cache/mt/core9; E=evidence/phase04/mt_core9_variants
$PY -I tools/mt/build_t5_onnx.py --variant fp32 --out $C/fp32.onnx
$PY -I tools/mt/build_t5_onnx.py --variant q44 --block 16 --clip --out $C/q44_b16c.onnx   # tương tự cho các bản khác
$PY -I tools/mt/t5_ref.py verify --onnx $C/fp32.onnx --out $E/verify_fp32.json
$PY -I tools/mt/t5_ref.py compare --out $E --hf --teacher-forced --onnx fp32=$C/fp32.onnx --onnx q44_b16c=$C/q44_b16c.onnx
$PY -I tools/mt/t5_ref.py bench --out $E/bench_a4.json --onnx q44_b16c=$C/q44_b16c.onnx --onnx q4re8_b16c=$C/q4re8_b16c.onnx
$PY -I tools/mt/t5_ref.py ram --out $E/ram.json --onnx q44_b16c=$C/q44_b16c.onnx
$PY -I tools/mt/t5_ref.py sensitivity --dir $E --out $E/sensitivity.json
$PY -I tools/mt/t5_ref.py record --onnx $C/q44_b16c.onnx --summary $E/summary.json --summary $E/verify_fp32.json \
    --summary $E/bench_a4.json --summary $E/bench_a0.json --summary $E/ram.json --out $E/run_q44_b16c.json
```

`compare` chỉ dùng lại dự đoán đã lưu khi chạy lại sẽ cho ra đúng nó: với graph, `<tên>.meta.json` phải ghi đúng SHA-256
của file `--onnx` hiện tại; với HF fp32, `hf_fp32.meta.json` phải cùng `use_cache` và cùng candidate (SHA-256 của
`candidate/manifest.json` và kích thước từng file nó liệt kê, ghi từ 2026-12-11; meta cũ chưa có trường này, như ở đây, vẫn
được dùng lại). Nếu khác thì in lý do và dịch lại; `--redo` dịch lại tất cả (kèm `--teacher-forced` thì tính lại và ghi đè cả
`<tên>.teacher_forced.json`). Mỗi `NAME` của `--onnx` chỉ dùng một lần và không được là `hf_fp32`; sai thì `compare` dừng
trước khi làm gì. `NAME` được so không phân biệt hoa thường, như Windows so tên file (`X` trùng `x`, `HF_FP32` cũng là
`hf_fp32`), và phải dùng được làm đầu tên file Windows: không chứa `<`, `>`, `:`, `"`, `/`, `\`, `|`, `?`, `*` hay ký tự
điều khiển, không là tên thiết bị như `NUL`, `CON`, `COM1`. `bench` và `ram` kiểm `--onnx` theo cùng quy tắc (không có tên
dành riêng `hf_fp32`), cũng trước khi làm gì. `--teacher-forced` cần dự đoán HF fp32 của đúng mẫu này: chưa có thì dừng ngay và nhắc thêm `--hf`.
`<tên>.teacher_forced.json` chỉ được gắn vào `summary.json` khi phủ đúng các dòng của mẫu và khớp mọi danh tính file ghi lại
(graph, dự đoán HF fp32, mẫu). File dạng đầu (như 9 file ở đây) được giữ khi dịch lại cùng graph hoặc khi HF dịch lại ra cùng
`output_ids`; khi graph đổi hoặc `output_ids` của HF đổi, file được đổi tên thành `<tên>.teacher_forced.stale.json` (không
xoá; ghi đè bản `.stale.json` cũ; in một dòng nêu lý do; không công cụ nào đọc tên này). Một `<tên>.teacher_forced.json`
không đọc được (ghi dở vì lần chạy bị ngắt, lưu lại có BOM UTF-8 hay dạng UTF-16, không phải object JSON) không bao giờ
được gắn: `summary.json` bỏ nó ra và in một dòng nêu lý do, `--teacher-forced` tính lại; khi graph hay `output_ids` của HF
đổi thì nó cũng được đổi tên thành `.stale.json` (lý do `unreadable: …`), `compare` không dừng và không mất lượt dịch vừa
xong. Mọi file JSON được ghi qua `<tên>.running` rồi mới thay, nên lần chạy bị ngắt không để lại file ghi dở.

`eval` dịch cả một file JSONL (định dạng Phase 03 với `--direction`, hoặc cặp Core 9 `{pair_id, group, en, vi}` cho cả hai
chiều; `--shard i/n`). `summarize` (theo `.predictions.meta.json` của từng file) chỉ gộp khi mỗi dòng xuất hiện một lần, số
dòng khớp meta, mọi file cùng một graph và, với mỗi file vào, là đủ các shard `0..n-1` của cùng một `n`, chạy cùng
`--direction` và `--limit`; tóm tắt ghi `model_sha256` của graph khi mọi file có meta.

`record` nhúng nguyên văn JSON của `verify`, `bench`, `ram`, `sensitivity`; tóm tắt của `eval`/`summarize` phải là của đúng
mô hình được ghi (`model_sha256`, hoặc với tóm tắt cũ: `sha256` trong `.predictions.meta.json` của mọi file nó liệt kê),
cùng quy tắc và cùng hàm với `package_mt.py --quality`; từ `summary.json` của `compare` chỉ giữ hệ thống của mô hình đó,
HF fp32 và Student v1.
