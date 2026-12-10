# Các tham chiếu tài liệu lịch sử chưa có bản byte khớp pin

Ngày rà08/12/2026. Có **10tham chiếu trong3manifest Phase1, thuộc4đường file**, không phải mất10file của bản9th hiện hành. AGENTS.md, README.md, docs/PIPELINE.md và docs/STRUCTURE.md hiện vẫn có; nội dung đã được cập nhật qua các mốc nên không có byte hash của phiên cũ. Hai manifest dùng cùng pin PIPELINE nên10tham chiếu tương ứng9hash phiên cũ khác nhau.

| Manifest Phase1 | Các ref chưa tìm được bản byte khớp |
|---|---|
| session-20261204-v1 | AGENTS.md; README.md; docs/PIPELINE.md |
| session-20261206-v1 | AGENTS.md; README.md; docs/PIPELINE.md; docs/STRUCTURE.md |
| session-20261206-v2 | AGENTS.md; README.md; docs/STRUCTURE.md |

## Chi tiết pin

| Manifest | Ref | SHA256 cũ |
|---|---|---|
| `exports/phase01/session-20261204-v1/manifest.json` | `AGENTS.md` | `0e0de2b5f1783af2874f37238444da2d0ba6bce74e07b89ba317104fc4cda226` |
| `exports/phase01/session-20261204-v1/manifest.json` | `README.md` | `9a98e1a5a2ea29ffcb76cbfd4069cf9680a074540d69fa0f2fcc76ddae791521` |
| `exports/phase01/session-20261204-v1/manifest.json` | `docs/PIPELINE.md` | `885b13ff2ee8590ffff12d96b217c6c864b396502d45eadaa5850280ad4480e2` |
| `exports/phase01/session-20261206-v1/manifest.json` | `AGENTS.md` | `400c1fa85199f39e22dc88152fa382291dd622a7df6b1cf3beb06b966ae6dbf4` |
| `exports/phase01/session-20261206-v1/manifest.json` | `README.md` | `618f5acb4f27cd2cc92499b3b0f45e5794690b4007db1014fee510c6576395c2` |
| `exports/phase01/session-20261206-v1/manifest.json` | `docs/PIPELINE.md` | `885b13ff2ee8590ffff12d96b217c6c864b396502d45eadaa5850280ad4480e2` |
| `exports/phase01/session-20261206-v1/manifest.json` | `docs/STRUCTURE.md` | `e8dd94a032a2980ac8004ac8ed2897aa901eabdda766762b8bdbbba4fea6f7bc` |
| `exports/phase01/session-20261206-v2/manifest.json` | `AGENTS.md` | `05be6d681057079b807359c69b1d3071277f93d8faba79cb099abbcdb812e656` |
| `exports/phase01/session-20261206-v2/manifest.json` | `README.md` | `67df7c8f3a8e3070c9777762c83d37762b974b27fd58faa575a23ce1e2c89273` |
| `exports/phase01/session-20261206-v2/manifest.json` | `docs/STRUCTURE.md` | `65e4425fbb2e2558b1cc0f72eb9254f7ecccacad21a8a1492a5bb229a98900f5` |

Hai ref tìm được bản đúng và đã lưu riêng là STRUCTURE của04-v1 và PIPELINE của06-v2. [Bảng kiểm nguồn](../../artifacts/phase03/app-product-docs-20261208-001/document-dependencies.json) ghi phạm vi tìm, các bản sao trước sửa và nơi giữ bản đúng. “Chưa tìm được” chỉ áp dụng phạm vi tìm đã ghi, không khẳng định mọi bản cũ đã mất ở mọi nơi.

## Ảnh hưởng

- **Lịch sử Phase1:** nếu kiểm nguyên gói tài liệu của các phiên cũ theo các manifest này, những ref nêu trên chưa thể cho kết quả hash đạt. Không tuyên bố khôi phục đầy đủ hoặc repin manifest cũ bằng tài liệu mới.
- **Model/bàn giao Phase3:** các ref này không phải pin model, tokenizer, glossary hoặc freeze/test/handoff hiện hành. Manifest Phase4 vẫn SHA256 88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2; chuỗi bàn giao đã được kiểm riêng. Không thay chúng vì thiếu bản tài liệu lịch sử.
- **Git/App Product:** không chặn đưa tài liệu hiện hành và runtime A đúng phiên lên Git hoặc bên app nhận để tích hợp. Khi chuyển phiên hiện hành, dùng [COMPLETION](current/COMPLETION.md), [hướng dẫn tiếp nhận](TIEP_NHAN_APP_PRODUCT.md) và [danh sách runtime Git](GIT_RUNTIME_FILES.json). Không mô tả lần chuyển này như đã phục hồi nguyên byte toàn bộ export Phase1 cũ hoặc đã nhận đủ hồ sơ provenance nếu chưa chuyển đủ.

Bản trước sửa của tài liệu hiện hành được giữ riêng; manifest, model/glossary và bằng chứng đã khóa không bị sửa để làm hash cũ có vẻ khớp.
