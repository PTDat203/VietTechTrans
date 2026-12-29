# DR-13 — Chú thích thuật ngữ trong câu gốc, từ mượn và phần giải thích của app

**Trạng thái:** đã chốt · **Ngày:** 2026-12-28 · **Người viết:** Đạt (AppProduct) ·
**Bổ sung cho:** [DR-12](DR-12_danh_dau_thuat_ngu.md) (vẫn hiệu lực, trừ các điểm nêu ở §3)

## 1. Vấn đề

Yêu cầu (2026-12-28): chạm vào thuật ngữ trong **câu nói hoặc câu dịch**, ví dụ "token", để xem giải thích chi tiết hơn.
Với DR-12:

- Chỉ bản dịch được gạch chân; câu gốc thì không.
- "token", "API", "metadata", "container", "image", "runbook" chỉ có mục tiếng Anh trong gói Core, nên không được gạch
  chân trong câu tiếng Việt, dù tiếng Việt dùng nguyên các từ đó.
- Gói Core v50/r02 không có "server", "máy chủ", "database", "cơ sở dữ liệu" và nhiều từ phổ biến khác.
- Định nghĩa của Core giới hạn 8 từ, quá ngắn để giải thích.

## 2. Quyết định

1. **Câu gốc cũng được tra**, theo ngôn ngữ của người nói.
   - Hội thoại: gạch chân ngay trong câu gốc của bong bóng, kể cả khi đang dịch hoặc dịch lỗi.
   - Dịch nhanh: ô nhập không chứa liên kết được, nên thẻ kết quả nhắc lại câu gốc bằng chữ nhỏ khi câu có thuật ngữ. Gõ
     riêng một thuật ngữ ("token", rule R03/R04 giữ nguyên chữ) cũng xem được chú thích ở dòng này.
2. **Từ mượn:** trong câu tiếng Việt, app tra thêm các mục tiếng Anh của Core có `translation` trùng chính từ đó.
3. **Phần giải thích của app:** `assets/text/it_term_notes_v1.json`, 91 thuật ngữ. Mỗi mục có các dạng viết tiếng Anh
   (gồm số nhiều), các dạng tiếng Việt (gồm từ mượn), định nghĩa ngắn hai thứ tiếng và `detail_vi` 1–3 câu.
   - Thuật ngữ Core đã có: giữ mục của Core, thêm `detail_vi` ở dưới.
   - Thuật ngữ Core chưa có: dùng mục của app. Dòng nguồn ghi "Giải thích do app biên soạn, không thuộc bộ thuật ngữ Core".

Bản dịch, câu gốc, đầu vào mô hình và tệp glossary của Core không bị thay đổi.

## 3. Khác với DR-12 và hợp đồng Core

- Core chỉ yêu cầu tra trên bản dịch B theo ngôn ngữ của B. Ba phần trên là bổ sung của app, Core chưa xác nhận.
- **Chồng nhau:** cụm dài hơn thắng, bằng nhau thì Core thắng. Ví dụ "neural network" của app che "network" của Core;
  khớp bị che vẫn nằm trong kết quả và trace (`covered`) nhưng không gạch chân, không liệt kê.
- "email" giờ được gạch chân trong câu tiếng Việt (là từ mượn theo mục tiếng Anh của Core). "micro" vẫn không.

## 4. Tránh khớp nhầm

- `exact_case`: "AI", "LAN" (tiếng Việt) và "RAM" phải viết hoa đúng, vì "ai", "lan" là từ tiếng Việt. Cái giá: bộ nhận
  dạng giọng nói viết thường các từ này thì không được gạch chân.
- `not_in`: "học máy" trong "khoa học máy tính" không phải machine learning. Lỗi này tìm thấy khi quét bản dịch Validation
  của Student v2 (`mt_core9_q44_b16c`).
- Các từ tiếng Anh nhiều nghĩa ("cloud", "driver", "prompt", "framework") chỉ được tra trong câu tiếng Việt hoặc ở dạng cụm
  ("cloud computing").
- Từ nhiều nghĩa vẫn còn: "image" (mục của Core) thường chỉ hình ảnh; phần giải thích nói rõ điều đó. "bug" cũng khớp "bed bugs".

## 5. Cài đặt

| File | Vai trò |
|---|---|
| `mt/glossary/AppTerms.kt` | `AppTerms` (đọc, kiểm tệp của app), `TermLookup` (gộp Core, từ mượn, app) |
| `mt/glossary/TermMarks.kt` | `TermMark.covered`, `TermMark.detail`; trace thêm `covered`, `app-note`, `detail_vi` |
| `ui/common/TermMarkedText.kt` | Chú thích có đoạn chi tiết, cuộn được; bỏ "→" khi hai bên cùng một từ |
| `ui/translate/`, `ui/conversation/` | Câu gốc: `TermView.sourceNotes`, `sourceMarksOf`; mã request `dich#N/nguon`, `turn#N/nguon` |

Tệp của app hỏng thì phần của Core vẫn chạy, Cài đặt báo "Không đọc được phần giải thích thêm của app". Gói Core không dùng
được thì không gạch chân gì, như DR-12 §7.4.

## 6. Kiểm chứng

- Test JVM, cả bộ (2026-12-28): 242 test, 0 lỗi, 7 bỏ qua. Thêm 9 test: `TermLookupTest` (6), `ConversationTermMarksTest`
  (+1), `TermMarkedTextTest` (+1), `TermsCardTest` (+1: TalkBack không đọc "token, dịch là token").
- APK release arm64-v8a và x86_64: `check_apk.py` PASS.
- Emulator: Dịch nhanh, Hội thoại, công tắc Cài đặt, màn ngang cỡ chữ 1,5× ([evidence](../../evidence/phase04/term_notes_v1/README.md)).
  Chưa thử nói bằng micro và điện thoại thật.

## 7. Rủi ro và việc còn lại

- Dịch nhanh chỉ tra câu gốc khi có kết quả: dịch lỗi hoặc bản dịch bị từ chối (R12) thì câu gốc không có chú thích, khác
  với Hội thoại. Chủ dự án chọn chưa sửa (2026-12-28).
- **Nội dung 91 mục do AI soạn, chưa có người duyệt.** Cần đọc lại trước khi báo cáo.
- Chưa đo tìm đúng/thừa/thiếu trên mẫu người review. `glossary_marks_v1` đo chính sách DR-12, không gồm phần bổ sung này.
- Core thêm mục mới thì mục đó tự được ưu tiên khi trùng từ với app.
