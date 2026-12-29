# Hợp đồng gói MT v3 (Student v2 = Core 9th A10/10 trên Android)

**Trạng thái:** đã chốt 2026-12-11 (DR-11). Thay gói v2 (Student v1 MarianMT,
`mt_package_v2.md`). App vẫn đọc được gói v2 (code Marian giữ nguyên), nhưng gói build mặc định là v3.

Nguồn Core: `Core/local_experiments/9th core/` (commit `acd86f5`), run Phase 3 `jobs/phase03/a10-10-20261207-001/`,
hướng dẫn tiếp nhận `docs/phase03/TIEP_NHAN_APP_PRODUCT.md`. Không sửa gì trong `Core/`.

## 1. Khác v2

| Hạng mục | v2 (Student v1) | v3 (Student v2 = A10/10) |
|---|---|---|
| Model | MarianMT, mỗi chiều một model | T5 (EnViT5 merged LoRA rồi giảm còn 10/10 block), **một model cho cả hai chiều**, 242 065 152 tham số |
| Chọn chiều | Model riêng; EN→VI có `>>vie<<` | Tiền tố đầu vào `"en: "` (EN→VI) / `"vi: "` (VI→EN), có một dấu cách |
| Đầu ra | Không tiền tố | Bỏ đúng `vi:` / `en:` ở đầu rồi tối đa một dấu cách (`validation.remove_prefix` của Core) |
| Tokenizer | SentencePiece unigram + vocab.json | T5TokenizerFast: Precompiled (nmt_nfkc) + gộp ≥2 dấu cách → Metaspace (`▁`, prepend always, split) → **BPE** 100 319 merges, `fuse_unk`, thêm `</s>` |
| Giải mã | Beam 4/6 | **Greedy** (`num_beams=1`, `do_sample=false`), `max_new_tokens=391`, `decoder_start=0`, `eos=1`, `pad=0` |
| Kiến trúc tính | Post-LN, sinusoid, swish, LM head dùng chung embedding | T5 v1.1: RMSNorm trước mỗi khối, relative position bias (32 bucket, max 128, chỉ lớp 0, dùng chung các lớp), FFN gated-GELU (`gelu_new`), attention **không** chia √d, embedding **không** nhân √d, `lm_head` riêng (không tied, không nhân d^-0.5) |
| Kích thước | d_model 512, 6+6 lớp, 8 head | d_model 768, d_ff 2048, 10+10 lớp, 12 head × 64, vocab 50 048 |

## 2. Cấu trúc `app/src/main/assets/mt/` (sinh bằng `tools/mt/package_mt.py`, không commit)

```text
manifest.json
LICENSE_NOTES.md
model.onnx                 graph If(is_encoder) dùng chung cho hai chiều
tokenizer/vocab.txt        dòng i = token id i (50 048 dòng)
tokenizer/merges.txt       mỗi dòng "a b" theo thứ hạng merge của tokenizer.json
tokenizer/charsmap.bin     precompiled_charsmap (base64 trong tokenizer.json, đã giải mã)
golden.jsonl               câu viết tay hai chiều + id đầu ra mong đợi
glossary.json              bundle glossary Core (nguyên byte lookup/package.json)
```

Fixture cho test JVM (không commit): `.cache/mt/fixtures/t5_tokenizer.jsonl` và
`.cache/mt/fixtures/t5_tokenizer/{vocab.txt,merges.txt,charsmap.bin,meta.json}` (cùng hàm xuất với gói);
`.cache/mt/fixtures/{glossary.json,glossary_lookup.jsonl}` (`tools/mt/glossary_fixtures.py`, cho `GlossaryParityTest`).

Trong APK, `mt/model.onnx` được lưu không nén (`androidResources.noCompress += "mt/model.onnx"` trong
`app/build.gradle.kts`; các file khác vẫn nén). `T5Translator` mở nó bằng `AssetManager.openFd` và ánh xạ thẳng từ APK
(`MappedByteBuffer` → `T5Engine.Model.Buffer`) để tạo phiên ONNX Runtime, không chép ra bộ nhớ trong. Chỉ khi gặp bản
build nén file này (không `openFd` được) mới chép một lần ra `noBackupFilesDir/mt/model-<sha256>.onnx`
(`T5ModelFiles.extract`, kiểm kích thước và SHA-256 theo manifest trong lúc ghi); không ghi được thì đọc vào bộ nhớ
(`T5ModelFiles.readDirect`). `tools/check_apk.py` báo `APP_APK_CHECK=FAIL` nếu `mt/model.onnx` bị nén.

## 3. `manifest.json` (schema 3.0)

```json
{
  "schema_version": "3.0",
  "package_id": "vtt-core9-a10-q44_b16c",
  "package_version": "2.0.0",
  "created_at_utc": "2026-12-10T21:21:24+00:00",
  "model_role": "main_core",
  "architecture": "T5",
  "runtime": {"engine": "onnxruntime", "engine_version": "1.30.0", "execution_provider": "cpu",
              "abis": ["arm64-v8a", "x86_64"], "opset": 17, "graph": "tools/mt/build_t5_onnx.py"},
  "quantization": {"method": "matmul_nbits", "variant": "q44", "block": 16, "clip": true, "accuracy_level": 4,
                   "quantization": {"linear": [{"bits": 4, "block_size": 16}, {"bits": 4, "block_size": 16}],
                                    "lm_head": [{"bits": 4, "block_size": 16}, {"bits": 4, "block_size": 16}],
                                    "embedding_lookup": [{"bits": 8, "block_size": 64}]},
                   "note": "every Linear and the lm_head 4-bit + 4-bit residual (two 4-bit MatMulNBits summed: …"},
  "input_normalization": "phase01_nfc_whitespace_v1",
  "model": {"file": "model.onnx", "layers": 10, "heads": 12, "head_dim": 64, "d_model": 768, "vocab_size": 50048},
  "tokenizer": {"type": "t5_bpe_metaspace", "vocab": "tokenizer/vocab.txt", "merges": "tokenizer/merges.txt",
                "charsmap": "tokenizer/charsmap.bin", "vocab_size": 50048, "pad_id": 0, "eos_id": 1, "unk_id": 2,
                "fuse_unk": true,
                "special_tokens": [{"id": 0, "content": "<pad>"}, {"id": 1, "content": "</s>"}, {"id": 2, "content": "<unk>"},
                                   {"id": 50000, "content": "<extra_id_47>"}, "...", {"id": 50047, "content": "<extra_id_0>"}]},
  "generation": {"strategy": "greedy", "max_new_tokens": 391, "decoder_start_token_id": 0, "eos_token_id": 1, "pad_token_id": 0},
  "directions": {
    "en_to_vi": {"input_prefix": "en: ", "output_prefix": "vi:", "model": "model.onnx", "golden_file": "golden.jsonl"},
    "vi_to_en": {"input_prefix": "vi: ", "output_prefix": "en:", "model": "model.onnx", "golden_file": "golden.jsonl"}
  },
  "input_length_policy": {"max_input_tokens": 605, "on_exceed": "split_sentences"},
  "glossary": {"file": "glossary.json", "version": 50, "revision": "r02", "complete": false, "entries": 3105,
               "sha256": "5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472"},
  "source": {"core": "9th core", "commit": "acd86f5", "run_id": "a10-10-20261207-001", "candidate": "A-10-10",
             "handoff": {"path": "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json",
                         "sha256": "88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2"},
             "candidate_manifest_sha256": "7eb59ceda217f983474de8ca3ec04ffffb0cec048724673330294b552352df9c",
             "files": {"config.json": "f8bac1b9…", "generation_config.json": "34f49d50…", "model.safetensors": "c1b9fcda…",
                       "special_tokens_map.json": "5fba4efb…", "spiece.model": "3b4eda92…", "tokenizer.json": "a8e295fc…",
                       "tokenizer_config.json": "ef3eda10…"}},
  "quality": {"core_reports": {
                "validation": {"report": "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/validation/report.json",
                               "sha256": "2a8c52d1…", "rows": 8000, "source_max_tokens": 327,
                               "en_to_vi": {"chrF++": 57.01642519755437, "BLEU": 32.99175701690635, "count": 4000,
                                            "cap_hits": 3, "without_eos": 3,
                                            "groups": {"general": {"chrF++": 54.18446338666663, "BLEU": 30.50506707041353,
                                                                   "count": 1334},
                                                       "it_communication": {"...": "..."}, "it_technical": {"...": "..."}}},
                               "vi_to_en": {"...": "..."},
                               "signatures": {"chrF++": "nrefs:1|case:mixed|eff:yes|nc:6|nw:2|space:no|version:2.6.0",
                                              "BLEU": "nrefs:1|case:mixed|eff:no|tok:none|smooth:exp|version:2.6.0"}},
                "test": {"report": "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/test/report.json",
                         "sha256": "0b18b80c…", "rows": 8000, "source_max_tokens": 605, "...": "..."}},
              "exported": {"model_sha256": "24e95c3be436f5e1b2bfe8bd808f2ba13165ef694a27b73abc8ef1f7385016fa",
                           "summaries": [{"file": "AppProduct/evidence/phase04/mt_core9_q44_b16c/en_to_vi_general_validation.summary.json",
                                          "sha256": "3d963f3f…",
                                          "by_direction": {"en_to_vi": {"all": {"rows": 997, "chrF++": 55.072319437267566,
                                                                                "BLEU": 32.067888902169486},
                                                                        "cap": {"rows": 997, "over_app_cap": 0, "cap_hit_391": 0,
                                                                                "without_eos": 0, "app_unfinished": 0}}}},
                                         "..."]}},
  "files": [{"path": "LICENSE_NOTES.md", "bytes": 3801, "sha256": "976b1e71…"}, "...",
            {"path": "model.onnx", "bytes": 360004238, "sha256": "24e95c3be436f5e1b2bfe8bd808f2ba13165ef694a27b73abc8ef1f7385016fa"},
            "..."],
  "core_refs": [{"path": "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json",
                 "sha256": "88fe08…", "source": "working tree"}],
  "license_notes": "LICENSE_NOTES.md"
}
```

- `package_id` = `vtt-core9-a10-` + nhãn biến thể (`fp32` hoặc `<q8|q4|q4r|q4re8|q44>_b<16|32|64>[c][_a0]`, cách đặt
  tên của `evidence/phase04/mt_core9_variants`, §4).
- `quantization`: tham số build của graph (`variant`, `block`, `clip`, `accuracy_level`; `quantization.linear`, `lm_head`,
  `embedding_lookup` là chuỗi bảng `{bits, block_size}`, hai bảng = 4-bit + 4-bit phần dư) và `note`. `tools/check_apk.py`
  so các khoá này với `quantization` trong `evidence/phase04/mt_core9_<variant>/run.json` (`t5_ref.py record`).
- `directions.<chiều>.model` và `golden_file` lặp lại tên file chung để code đọc gói (TurnRunner, RuleCaseRunner) dùng
  chung một giao diện cho v2 và v3.
- `max_input_tokens` 605 = `source_max_tokens` trong báo cáo test của Core (nguồn dài nhất Core đã đánh giá); app vẫn chỉ
  đưa tối đa `TextRules.MAX_SOURCE_IDS` (500) id mỗi lần gọi (R09, §4).
- `glossary.sha256` vừa là hash bundle của Core vừa là hash của `glossary.json` trong `files[]`; `version`, `revision`,
  `complete`, `entries` lấy từ bundle.
- `source`: pin của Core (commit, run, candidate, hash handoff, hash `candidate/manifest.json`, sha256 của 7 file candidate).
- `quality.core_reports`: số Core tự chấm bằng HF trên validation/test của Core 9, chép từ `validation/report.json` và
  `test/report.json` kèm sha256 (chrF++, BLEU, `count`, `cap_hits`, `without_eos`, theo nhóm `general` /
  `it_communication` / `it_technical`, chữ ký sacrebleu); app không chấm lại được vì hai tập này không có trong repo.
  `quality.exported`: `null` khi đóng gói không có `--quality`; với `--quality <thư mục>` (gói hiện tại:
  `evidence/phase04/mt_core9_q44_b16c`) là các tóm tắt `t5_ref.py` của đúng graph trong gói (khớp sha256): 4 file Phase
  03 Validation, mỗi file `rows`, chrF++, BLEU và số câu chạm cap theo chiều.
- `files[]`: 7 file (mọi file trừ `manifest.json`, xếp theo `path`), tổng 362,4 MB.
- App giữ `quantization`, `source`, `quality` ở dạng JSON thô (`MtPackageManifestV3`), không dùng khi dịch.

## 4. Graph ONNX (`tools/mt/build_t5_onnx.py`)

Cùng giao diện vào/ra với graph Marian để engine Kotlin giữ cấu trúc; chỉ khác kích thước (L=10, H=12, Dh=64).

| Vào | Kiểu, shape | Encoder | Decoder |
|---|---|---|---|
| `input_ids` | int64 `[B, T]` | `[1, S]` nguồn (gồm tiền tố và `</s>`) | `[N, 1]` token cuối (greedy: N=1) |
| `is_encoder` | bool vô hướng | true | false |
| `past_k`, `past_v` | f32 `[L, P, H, T, Dh]` | rỗng (T=0) | cache self-attention bước trước (rỗng ở bước đầu) |
| `beam_idx` | int64 `[N]` | `[0]` | sắp lại cache theo trục 1 (greedy: `[0]`) |
| `cross_k_t`, `cross_v` | f32 `[L,1,H,Dh,S]`, `[L,1,H,S,Dh]` | rỗng | đầu ra encoder |

| Ra | Encoder | Decoder |
|---|---|---|
| `out_k`, `out_v` | `cross_k_t`, `cross_v` (K/V cross-attention của từng lớp decoder) | cache mới `[L, N, H, T+1, Dh]` |
| `logprobs` | `[1,1]` không dùng | `[N, V]` log-softmax của logits (không cấm token nào: greedy HF không có processor) |

Toán (khớp `transformers` 4.57.6 `T5ForConditionalGeneration`, fp32):
- `embed = shared[ids]` (không nhân hệ số). RMSNorm: `x * 1/sqrt(mean(x², -1) + 1e-6) * w`.
- Attention: `softmax(q·kᵀ + bias)·v` (không chia √Dh), q/k/v/o không bias. Encoder: bias hai chiều từ
  `encoder.block.0.layer.0.SelfAttention.relative_attention_bias` theo `relative_position = j − i`. Decoder self-attention:
  bias một chiều từ `decoder.block.0.layer.0...` với query ở vị trí `past_len`, key 0..past_len. Cross-attention không bias.
  Bucket ngoài ±128 là hằng nên có thể dùng bảng tra theo `clip(rel, −128, 128)` tính sẵn bằng
  `T5Attention._relative_position_bucket` của transformers.
- Encoder block: `x += o(attn(RMS(x)))`; `x += ffn(RMS(x))`; cuối `encoder.final_layer_norm`.
- Decoder block: self-attn (cache) → cross-attn → FFN, mỗi khối pre-RMSNorm + residual; cuối `decoder.final_layer_norm` →
  `lm_head` → log-softmax.
- FFN: `wo(gelu_new(wi_0 x) * wi_1 x)`, `gelu_new(x) = 0.5x(1 + tanh(√(2/π)(x + 0.044715x³)))`.

Biến thể (`--variant`): `fp32` (chứng minh khớp HF), `q8` (8-bit khối 32), `q4` (4-bit), `q4r` (Linear 4-bit; `lm_head` 4-bit +
4-bit phần dư; embedding tra hàng 4-bit + 4-bit phần dư), `q4re8` (như q4r nhưng bảng tra embedding 8-bit khối 64),
`q44` (mọi Linear và `lm_head` 4-bit + 4-bit phần dư, tức hai `MatMulNBits` 4-bit cộng lại; embedding tra bảng 8-bit khối
64 như `q4re8`). `--block` 16/32/64, `--clip`, `--accuracy-level` 0/4 (mặc định 4).

Gói mặc định (DR-11): **`q44_b16c`** = `--variant q44 --block 16 --clip`, `accuracy_level` 4 (360 004 238 B), gần HF fp32
nhất trong các bản chỉ dùng kernel 4-bit. Lùi khi RAM, dung lượng hoặc tốc độ trên máy thật không chấp nhận được:
`q44_b32c` (302,7 MB) rồi `q4re8_b16c` (230,9 MB); cùng kiến trúc graph và code app: đóng gói lại
(`python -I tools/mt/package_mt.py --source core9 --variant q44_b32c`), ghi evidence của graph đó
(`python -I tools/mt/t5_ref.py record --onnx app/src/main/assets/mt/model.onnx --summary
evidence/phase04/mt_core9_variants/summary.json --out evidence/phase04/mt_core9_q44_b32c/run.json`, đường dẫn
`check_apk.py` tìm theo `package_id`), rồi build lại APK và chạy `check_apk.py` (DR-11 §7).

Độ dài nguồn: manifest ghi 605 id nhưng `T5Engine.create` đặt `maxInputTokens = min(max_input_tokens,
TextRules.MAX_SOURCE_IDS)` = 500, nên mỗi lần chạy encoder S ≤ 500 id (gồm tiền tố và `</s>`). Chữ dài hơn được tách theo
R09 (`mt/Segmenter.kt`, dùng chung với Marian v2, qua `T5Engine.segmenter`): một đoạn vừa khi tiền tố + đoạn + `</s>` ≤ 500
id; tách sau `. ! ? … ; :` hoặc ở chỗ xuống dòng, gom nhiều câu vào một đoạn khi còn vừa; câu vẫn quá dài thì tách theo
dấu cách; không tách trong URL, email, code hay literal kỹ thuật (`TextRules.literals`); chỉ chuỗi không có chỗ tách nào
mà vẫn quá dài mới bị cắt theo ký tự (phương án cuối). Mỗi đoạn dịch riêng, có giới hạn R10 riêng (§6), rồi nối bằng một
dấu cách.

## 5. Tokenizer (Kotlin `mt/t5/T5Tokenizer.kt` = `T5TokenizerFast` của transformers 4.57.6 / tokenizers 0.22)

1. Tách token đặc biệt nguyên văn (không chuẩn hoá trước): `<pad>`, `</s>`, `<unk>`, `<extra_id_0>`…`<extra_id_47>`
   (`special_tokens` trong manifest).
2. Mỗi đoạn còn lại: Precompiled charsmap (nmt_nfkc, `tokenizer/charsmap.bin`) rồi thay mọi chuỗi ≥ 2 dấu cách bằng một.
3. Metaspace: dấu cách → `▁`; thêm `▁` đầu đoạn nếu chưa có (prepend `always`); tách thành từ, mỗi `▁` mở một từ mới.
4. BPE trên từng từ theo thứ hạng `merges.txt`; ký tự không có trong vocab → `<unk>`; `<unk>` liền nhau gộp một (`fuse_unk`).
5. Thêm `</s>` (id 1) ở cuối.

Giải mã: bỏ id đặc biệt (`skip_special_tokens=True`, gồm cả `<unk>`), nối token, `▁` → dấu cách, bỏ một dấu cách đầu
của token đầu tiên (decoder Metaspace), không cleanup. Sau đó `removeOutputPrefix(text, "vi"|"en")`.

## 6. Giải mã và chính sách app (R10 cho greedy)

- Greedy: mỗi bước argmax (hoà → id nhỏ hơn, như `torch.argmax`), dừng khi ra `</s>` hoặc đủ giới hạn.
- Giới hạn của app: `min(max_new_tokens, 2 × số id nguồn + 20)` (id nguồn gồm tiền tố và `</s>`), cùng công thức R10 của
  v2. Chạm giới hạn mà chưa có `</s>` → `TranslationResult.unfinished = true` → ghi chú R10 "bản dịch có thể chưa hết".
  Không thêm `</s>`, không sửa output (theo hướng dẫn tiếp nhận của Core: hiển thị trạng thái chưa kết thúc).
- R11 (gộp lặp) áp dụng sau khi bỏ tiền tố đầu ra.

## 7. Glossary (Kotlin `mt/glossary/Glossary.kt` = `core9.phase03.lookup.lookup`)

Tra trên **bản dịch hiển thị**, từng dòng riêng. Ngôn ngữ là ngôn ngữ đích, entries cùng `language`.

Bản dịch hiển thị được ghép như sau:

- Mỗi output B (đã bỏ tiền tố) qua R11.
- Các đoạn R09 của một dòng nối bằng dấu cách (§4).
- Các dòng nối bằng `\n`.

Đây là khác biệt so với "B gốc" của Core (TIEP_NHAN §5). Lý do: vị trí gạch chân phải trùng chữ người dùng thấy (DR-12
§7.1).

- **R11:** đo trên 32 498 bản dịch Validation, R11 đổi 7 bản. Chỉ 1 bản trong đó có khớp, và tập mục không đổi
  (`evidence/phase04/glossary_marks_v1/`).
- **R09:** chỉ xảy ra khi một dòng quá 500 id. Khi đó thuật ngữ có thể khớp vắt qua chỗ nối hai đoạn. Chưa đo.

Cách so khớp:

- Gộp theo cụm ký tự kết hợp, rồi NFC + casefold, gộp khoảng trắng.
- Ranh giới: ký tự trước và sau không phải chữ-số, `_`, `+`, `#`.
- Giữ cụm dài nhất, không chồng nhau, trả theo thứ tự đọc.
- Offset trong Kotlin là chỉ số UTF-16 trên bản dịch. Core dùng code point; `GlossaryParityTest` kiểm hai bên khớp nhau.

Chỉ hiển thị: không sửa bản dịch, không đưa vào input dịch. Bundle `complete=false` nên UI ghi rõ là bản tạm.

Từ DR-13, hai màn gọi `TermLookup.marks`: kết quả của Core như mục này, cộng từ mượn và phần giải thích của app
([DR-13](../decisions/DR-13_thuat_ngu_cau_goc_tu_muon.md)); câu gốc cũng được tra.

Hiển thị (DR-12):

- **Gạch chân:** mỗi khớp được đánh dấu (xem "Khớp không gạch chân" dưới đây) được gạch chân trong bản dịch ở Dịch
  nhanh và Hội thoại (`ui/common/TermMarkedText.kt`).
- **Chú thích khi chạm:** gồm thuật ngữ → `translation`, `definition_vi`, `definition_en` và dòng nguồn "Thông tin IT từ
  bộ thuật ngữ Core 9 …, có thể không phải nghĩa duy nhất trong câu".
- **Khớp không gạch chân** (`TermDisplay.doubtOf`):
  - Gồm ba loại:
    - mục Core nêu ở TIEP_NHAN §6;
    - hai mục tiếng Anh mà bộ thuật ngữ giải nghĩa theo nghĩa giao thông: platform → "sân ga", transfer → "chuyển tuyến"
      (`NON_IT_SENSE`, chủ dự án chốt ngày 2026-12-20; không có trong hồ sơ Core);
    - mục tiếng Việt chỉ gồm một từ viết thường (11 mục, ví dụ "mục" trong "thư mục"; gồm cả email và micro).
  - Các mục này vẫn có trong kết quả tra. Ở Dịch nhanh, thẻ dưới bản dịch liệt kê chúng kèm lý do. Hội thoại không có thẻ
    nên không hiện chúng.
- **Không khả dụng:**
  - `GlossaryLoader.loadFrom` đọc tệp manifest ghi ở `glossary.file`, chỉ trong thư mục gói.
  - Sau đó kiểm manifest, tệp, SHA-256, rồi version, revision, complete, entries. Sai ở đâu thì
    `GlossaryStatus.Unavailable(lý do)`.
  - Nơi báo: Dịch nhanh hiện "Không tra được thuật ngữ IT: …" dưới bản dịch, Hội thoại hiện câu đó ở đầu khung chat,
    Cài đặt hiện trạng thái. Không trả danh sách rỗng như thể đã tra.
- **Bật/tắt:** Cài đặt → "Chú thích thuật ngữ IT", mặc định bật.
  - Tắt: mất gạch chân, thẻ và dòng báo không khả dụng ở hai màn dịch; Cài đặt vẫn hiện trạng thái. Bản dịch không đổi.
- **Trace:** log tag `VttGlossary` mức DEBUG, có hai loại dòng cùng mã `request` (`dich#N` hoặc `turn#N`):
  - Dòng `lookup` ghi version/hash, B, vị trí, mục, translation và nhãn của chính sách hiển thị (`marked`/`listed:…`,
    không phụ thuộc công tắc).
  - Dòng `shown` ghi chú thích được mở: hash, vị trí, mục, translation và hai definitions.

B là một output của model, nên không có ký tự xuống dòng (vocab không có token nào chứa `\n`). Mỗi dòng của câu nguồn
được dịch riêng (`MtStep` nối các dòng bằng `\n`), nên `Glossary.marks` tra từng dòng.

- Không có thuật ngữ khớp qua chỗ xuống dòng.
- Thẻ (`termsFound(marks, max)`): các mục xếp theo thứ tự dòng rồi thứ tự đọc, mỗi mục một lần.
- Giới hạn 6 mục và số "còn N" chỉ tính trên mục được gạch chân. Mục không gạch chân được liệt kê hết.

## 8. API dùng chung giữa các phần

Python (`tools/mt/`):
- `build_t5_onnx.build(candidate: Path, variant: str, block: int = 16, clip: bool = True, accuracy_level: int = 4) -> onnx.ModelProto`;
  `VARIANTS` = `fp32`, `q8`, `q4`, `q4r`, `q4re8`, `q44`.
- `t5_ref`: `DIRECTIONS`, `PREFIX`, `OUTPUT_LANG`, `START_ID` / `EOS_ID` / `PAD_ID` (0 / 1 / 0), `MAX_NEW_TOKENS` (391),
  `remove_prefix(text, lang)`, `load_tokenizer(candidate)`, `load_hf(candidate)`, `class OnnxT5(path, threads=0)`
  (`encode`, `step`), `class HfT5(candidate, use_cache=False, threads=0)` (`greedy`, `log_probs`),
  `greedy(model, src_ids, start_id=0, eos_id=1, max_new_tokens=391) -> GreedyResult(ids, eos_found, cap_hit, steps,
  ms_encoder, ms_decoder)` (`model` là `OnnxT5` hoặc `HfT5`), `app_max_new_tokens(src_len, max_new_tokens=391)`,
  `translate(model, tok, direction, text, app_policy=True, max_new_tokens=391) -> dict` (`direction`, `source`,
  `input_ids`, `output_ids`, `raw_prediction`, `prediction`, `eos_found`, `cap_hit`, `unfinished`, `max_new_tokens`,
  `steps`, `ms`).
- `t5_tokenizer_fixtures`: `export_tokenizer_files(tokenizer_json: Path, out_dir: Path, *, meta_file: bool = True) -> dict`,
  `fixture_rows(tok, texts) -> list[dict]`, `decode_rows(tok, id_lists) -> list[dict]`.

Kotlin (`vn.viettechtrans.app.mt`):
- `t5.T5Tokenizer` (`load(vocab, merges, charsmap, specialTokens, padId, eosId, unkId, fuseUnk)`, `encode(text): IntArray`
  gồm `</s>`, `decode(ids): String`, `unreadable(text): Unreadable(all, content, rewritten)`: `all` là mọi cụm ký tự encode
  thành `<unk>`, `content` bỏ những cụm chỉ mất dấu đổi cách vẽ như biến thể emoji, khung keycap, ZWJ, `rewritten` là cụm
  đọc được nhưng thành ký tự khác, như `…` thành `...`, `²` thành `2`, `▁` hay khoảng trắng độ rộng 0 thành dấu cách, nên
  không viết lại đúng được), `t5.removeOutputPrefix(text, language)`.
- `t5.T5Engine` (`create(manifest, model, read, threads = 2, protectedRanges)`, `translate(text, inputPrefix,
  outputLanguage, checkCancelled): Result`, `generate(src, checkCancelled): Generated`; nguồn model
  `T5Engine.Model.File` / `T5Engine.Model.Buffer`), `t5.T5Translator : Translator` (một `T5Engine`, tức một phiên ONNX
  Runtime, cho cả hai chiều), `t5.T5ModelFiles` (`extract`, `readDirect`, `deleteCopies`).
- `t5.GreedyParams` (`of(generation)`, `maxNewTokensFor(srcLen)` = `t5_ref.app_max_new_tokens`),
  `t5.greedyDecode(startId, eosId, maxNewTokens, step, checkCancelled): GreedyOutput(ids, eosFound, capHit, steps)`
  (= `t5_ref.greedy`).
- `Segmenter(fits, protectedRanges).segment(text)` (R09, dùng chung v2/v3).
- `MtPackage` (giao diện chung v2/v3: `packageId`, `packageVersion`, `files`, `directions[id].model/goldenFile`;
  `MtPackage.schemaMajor(json)`), `MtPackageManifestV3` (`parse(text)`), `MtPackageV3Validator` (`validate(m, exists)`);
  `CoreMtProvider.open(context, protectedRanges)` (major 3 → `T5Translator`, 2 → `MarianTranslator`);
  `CoreMt.Available.manifest: MtPackage`.
- `TranslationResult.unfinished`, `TranslationResult.unreadable`, `unreadableContent` và `rewritten` (= `all`, `content`
  và `rewritten` của `T5Tokenizer.unreadable` trên câu nguồn; R12 dùng `unreadable` và `rewritten` qua
  `TurnRunner.unwritableInLost`, R08 dùng `unreadableContent`; Marian để rỗng).
- `glossary.Glossary`:
  - `parse(text)` với JSON của bundle;
  - `lookup(text, Lang): List<GlossaryMatch>`.
- Hàm mở rộng cho DR-12, §7:
  - `marks(text, Lang): List<TermMark>`: tra từng dòng, offset trên cả bản dịch, `TermMark.doubt` theo
    `TermDisplay.doubtOf`;
  - `termsFound(marks, max): TermsFound?`: thẻ, gồm mục gạch chân (tối đa `max`, "còn N") và `doubtful`.
- `termsFound(texts: List<String>, Lang, max)` và `termsFound(text, Lang, max)` vẫn còn, cho test, nhưng app không gọi.
- `glossary.GlossaryLoader`:
  - `loadFrom(manifest, read)`: đọc tệp manifest ghi;
  - `load(manifest, bytes)`.

  Cả hai trả `GlossaryStatus`: `Ready(glossary, sha256)` hoặc `Unavailable(reason)`.
- `glossary.GlossaryTrace`: `lookup(...)`, `shown(...)`, tag `VttGlossary`.

## 9. Kiểm chứng

| Kiểm tra | Công cụ | Kết quả (2026-12-11) |
|---|---|---|
| Graph fp32 = HF (greedy ids, log-prob teacher-forced) | `t5_ref.py verify` | 80/80 câu cùng id greedy (40 mỗi chiều), lệch log-prob lớn nhất 5,3·10⁻⁵; trên mẫu `compare` 400/400 câu trùng nguyên văn |
| Biến thể lượng tử hoá so với HF fp32 (bước trùng HF teacher-forced, chrF++, khớp nguyên văn, ms/bước, kích thước) | `t5_ref.py compare --teacher-forced` | `q44_b16c`: 360,0 MB, bước trùng HF 99,1 % / 99,1 %, chrF++ chênh +0,03 / −0,18 (mẫu 400 câu, khoảng tin cậy 95 % chứa 0); mọi biến thể: DR-11 §4 |
| Tokenizer Kotlin = HF fast | `T5TokenizerParityTest` | encode 15 278/15 278, decode 15 654/15 654 |
| Kotlin + ORT desktop = `t5_ref` từng id (mẫu `compare`, cap R10) | `T5VariantParityTest` | `q44_b16c` của gói: 400/400 câu (`VTT_T5_PARITY=full VTT_T5_PARITY_VARIANTS=q44_b16c`, 2026-12-11); 6 biến thể khác (`VTT_T5_PARITY=full`, trước khi có `q44`): 2 400/2 400 câu |
| Kotlin + ORT desktop = golden từng id | `T5GoldenTest` | 40/40 câu golden (20 mỗi chiều) |
| Glossary Kotlin = `core9.phase03.lookup.lookup` của Core | `GlossaryParityTest` (fixture `tools/mt/glossary_fixtures.py`) | 27 619 câu, 0 khác |
| Gói hợp lệ, đúng nguồn Core (hash handoff, `candidate/manifest.json`, glossary) và đúng graph đã đo | `MtPackageV3Test`, `tools/mt/package_mt.py --source core9` | `APP_MT_PACKAGE=PASS` |
| APK mang đúng gói, `mt/model.onnx` không nén | `tools/check_apk.py` | `APP_APK_CHECK=PASS` cả arm64-v8a và x86_64 (gói v3 7 file, quyền chỉ `RECORD_AUDIO`) |
| Golden trên Android | "Kiểm tra máy này" (`DeviceCheck`) | Emulator Pixel_10a (x86_64, chỉ kiểm chức năng, không phải máy thật), 2 luồng: golden 20/20 EN→VI, 20/20 VI→EN. Máy ARM thật: chưa đo |
| Toàn bộ Phase 03 Validation với graph đã đóng gói | `t5_ref.py eval` + `summarize`, rồi `package_mt.py --quality` | 32 498 câu (`evidence/phase04/mt_core9_q44_b16c/`), chrF++ theo cap của app: General Validation 55,07 EN→VI / 56,76 VI→EN, IT Validation 58,29 / 56,08; 17 câu chưa kết thúc. Student v1 `q4r` trên cùng câu: 52,38 / 46,10 và 66,42 / 61,31 (DR-11 §10) |
