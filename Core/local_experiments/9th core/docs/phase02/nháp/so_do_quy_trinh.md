# Phase 2 - Thích nghi teacher và bàn giao

Sơ đồ từ trên xuống dưới; bản PDF đi kèm là một trang A4 dọc, khung cách mép giấy 15 mm. Mốc đối chiếu tài liệu và bằng chứng đã công bố: 04/12/2026. `[ĐÃ]`: có bằng chứng thật; `[ĐÃ: PROBE]`: chỉ kiểm khả thi phạm vi nhỏ; `[CHƯA]`: chưa chạy mốc thật theo STATUS hiện hành. Không suy kết quả full train từ synthetic hoặc probe. Không theo dõi run GPU đang sống trong lượt vẽ sơ đồ.

```mermaid
%%{init: {"theme":"base","fontFamily":"Arial","themeVariables":{"fontSize":"14px","lineColor":"#54636d","edgeLabelBackground":"#fff"},"flowchart":{"htmlLabels":false,"curve":"linear","nodeSpacing":16,"rankSpacing":9,"padding":3,"wrappingWidth":500,"diagramPadding":2}}}%%
flowchart TD
  A["[ĐÃ] Đọc manifest / kiểm binding"] --> B["[ĐÃ] Pin base / tokenizer / môi trường / config"]
  B --> C["[ĐÃ] Audit token"]
  C --> D["[ĐÃ: PROBE] GPU preflight / save-reload"]
  D -->|Đạt| E["[ĐÃ] Baseline: 8.000 output / 3 cap-hit"]
  E --> F["[CHƯA] Train một LoRA chung hai hướng"]
  F --> G["[CHƯA] Validation / review / chọn checkpoint"]
  G --> H["[CHƯA] Merge adapter vào đúng base"]
  H --> I{{"[CHƯA] Nạp lại; validation khớp chính xác?"}}
  I -->|Có| J["[CHƯA] Khóa artifact / config"]
  J --> K["[CHƯA] Test model gốc và teacher đã khóa"]
  K --> L["[CHƯA] Bàn giao Phase 3"]
  F -.->|Pause| P["[CODE / PROBE]<br/>Full checkpoint<br/>→ paused"]
  P -.->|Resume| F
  D -->|Lỗi| X["DỪNG LỖI<br/>Giữ bằng chứng"]
  I -->|Không| X
  classDef done fill:#edf4f7,stroke:#405b6b,color:#172731,stroke-width:1.3px;
  classDef probe fill:#edf5ed,stroke:#4c654d,color:#233624,stroke-width:1.3px;
  classDef waiting fill:#fff,stroke:#626b73,color:#222,stroke-width:1.2px,stroke-dasharray:5 3;
  classDef stop fill:#fbefed,stroke:#81514a,color:#43241f,stroke-width:1.5px;
  class A,B,C,E done;
  class D,P probe;
  class F,G,H,I,J,K,L waiting;
  class X stop;
```

## Điều kiện chuyển bước

- **Vai trò dữ liệu:** Chỉ train cập nhật tham số LoRA; base đóng băng. Validation đánh giá / chọn checkpoint, không cập nhật trọng số.
- **Cùng protocol:** Baseline, checkpoint và kiểm merge: cùng membership, tokenizer, decoding, metric; báo riêng hai hướng và ba group.
- **Output chạm cap:** Giữ output nguyên bản, gắn cap_hit / eos_found / generated_tokens và tính đủ vào chrF++ / BLEU (record_and_score); không bỏ mẫu hay sửa output.
- **Dừng lỗi / resume:** Dữ liệu, OOM, non-finite, binding hoặc I/O lỗi: dừng. Train pause ở ranh giới update; resume đầy đủ optimizer, scheduler, scaler, RNG, sampler và cursor. Crash dùng checkpoint hoàn tất gần nhất.
- **Merge / test:** Train LoRA chưa phải merge. Chỉ freeze khi nạp lại và so validation khớp chính xác; khác thì dừng. Sau freeze mới mở test cho gốc và merged, không chọn lại bằng test.
- **Glossary:** Tài nguyên tra cứu riêng sau bản dịch B; không nối vào train, decoding hoặc sửa bản dịch.

- Nếu chưa có checkpoint được review/chọn phù hợp thì dừng trước merge; không mặc định latest là tốt nhất, không tự thêm epoch hoặc nới tiêu chí.
- Save-reload/pause-resume đã kiểm ở probe GPU 16 mẫu/2 update và process riêng; chưa thay thế full epoch. Pause/resume trong sơ đồ thuộc runner train (gồm validation trong runner), không là cơ chế tiếp nối merge/test đang chạy dở.
- Lưu full checkpoint gồm adapter, optimizer, scheduler, scaler, RNG, sampler/cursor và cấu hình/binding. Bản merged phục vụ inference không thay checkpoint phục hồi train.
- Lỗi generation dừng dưới cap mà chưa EOS vẫn phải dừng. Output chạm cap có cờ không được nhận là bản dịch hoàn tất. Cùng protocol cho baseline/checkpoint/merged và hai model khi test.
- Teacher bàn giao Phase 3 phải chính là merged artifact đã nạp lại/kiểm/khóa và dùng khi test, kèm tokenizer/provenance/config/evidence; không merge một bản khác sau test.

## Cấu hình và trạng thái hiện hành

EnViT5 pretrained `VietAI/envit5-translation`, một LoRA chung EN→VI/VI→EN: q/v, r4, alpha8, dropout0; FP16, micro-batch1/accumulation8, AdamW LR2e-4, linear/warmup0, seed42, một epoch; gradient checkpointing bật. Chỉ LoRA được cập nhật, base đóng băng. Không dùng recipe r8/alpha16/hai epoch của mốc lịch sử.

Profile CMD đã pin revision/tokenizer `840bc88104d5a4277af740eaedb024df8c3093e7`, source327/target55 không truncate, greedy1/do_sample=false/use_cache=false/max_new_tokens391; SacreBLEU2.6.0, chrF++ beta2/word_order2 và BLEU tokenize=none/lowercase=false/effective_order=false. Main `teacher.json` còn null ở các giá trị runtime và execution=false; không nhầm main template với profile thực thi đã pin qua manual-run.json.

Baseline CMD `r4-teacher-cmd-20261204-001`: exit0, đủ 4.000 validation × 2 hướng = 8.000 output, 3 cap-hit vẫn được chấm. Chưa train chính/merge/freeze/test/handoff thật theo STATUS hiện hành. Code cho các mốc còn lại đã có và đã kiểm synthetic/CPU; không gắn nhãn “chưa triển khai” cho các handler đã có, cũng không gọi chúng đã chạy EnViT5 thật.

Dataset chỉ tham chiếu phiên Phase 1 đã xuất: 71.791 train, 4.000 validation, 4.000 test; cùng membership hai hướng. Reader train/audit/preflight không tự mở nội dung test. Test chỉ mở sau xác minh freeze thật và không dùng chọn lại checkpoint/cấu hình.

## Căn cứ local và giới hạn đối chiếu

- [Rule Phase 2](current/WORKFLOW.md)
- [Triển khai backend / completion](current/IMPLEMENTATION.md)
- [Trạng thái Phase 2](current/STATUS.md)
- [Config chính (execution tắt)](../../configs/phase02/teacher.json)
- [Binding profile CMD hiện hành](../../configs/phase02/manual-run.json)
- [Profile đánh giá đã pin](../../artifacts/phase02/r4-cap-policy-20261204-001/teacher-evaluation.json)
- [Audit token](../../artifacts/phase02/r4-check-20261204-001/token-audit.json)
- [Preflight gắn profile hiện hành](../../artifacts/phase02/r4-cap-policy-20261204-001/gpu-preflight.json)
- [Đối chiếu pause/resume qua process riêng](../../artifacts/phase02/r4-remaining-20261204-001/compare.json)
- [Đối soát baseline CMD hoàn tất](../../artifacts/phase02/baseline-cmd-review-20261204-001/verification.json)

Profile CMD byte SHA256: `d850a432d034a64f6e2eaa8ea0a2bdc31419254986fed7d94f45a5f905ba5c41`.

Các mô tả cũ “baseline chưa hoàn tất” hoặc “merge còn NOT_IMPLEMENTED” trong phần lịch sử không là trạng thái hiện hành: STATUS/IMPLEMENTATION mới và bằng chứng baseline CMD có ưu tiên cho sơ đồ. Không mở mutable run state/report, không dùng sự tồn tại writer.lock để suy thành train hoàn tất, không khởi chạy/điều khiển GPU. Sơ đồ là mốc tài liệu đã đối chiếu, không là màn theo dõi tiến trình trực tiếp.

## Bản in

PDF đi kèm dùng A4 dọc 210 × 297 mm, khung cách mép 15 mm; font Arial được nhúng. Chữ chú giải tối thiểu 10,1 pt, chữ sơ đồ 10,5 pt. In ở 100% / Actual size, không dùng Fit to page. Mermaid được parse và render bằng thư viện local; bố cục trang in được kiểm riêng.
