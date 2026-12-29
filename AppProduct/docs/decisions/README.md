# Báo cáo quyết định (DR)

Mỗi lựa chọn công nghệ đưa vào code có một báo cáo mini (sketch2: "khi chọn và
áp dụng vào code phải có báo cáo mini"). Viết theo
[DR-00_template.md](DR-00_template.md). Một mốc chỉ xong khi DR của mốc đó đã viết.

| DR | Chủ đề | Mốc viết | Trạng thái |
|---|---|---|---|
| DR-01 | Nền tảng app | M0 | [đã chốt](DR-01_nen_tang_app.md), một phần thay bởi DR-09 |
| DR-02 | Runtime giọng nói | M2 | chưa viết |
| DR-03 | STT (VI + EN + VAD) | M4 | chưa viết |
| DR-04 | TTS: Piper VITS, chỉ nén trọng số | 2026-10-07 | [đã chốt](DR-04_tts.md) |
| DR-05 | Hội thoại & chen lời | M6 | [đã chốt](DR-05_hoi_thoai_chen_loi.md), một phần thay bởi DR-09 |
| DR-06 | Lịch sử | 2026-10-07 | [đã chốt](DR-06_lich_su.md) |
| DR-07 | Engine dịch & gói MT | Phase 04 | [đã chốt](DR-07_engine_dich_goi_mt.md), model và gói thay bởi DR-11 |
| DR-08 | Đo đạc & evidence | M8 | chưa viết |
| DR-09 | Thu gọn app (một bản offline, bỏ chức năng phụ) | 2026-10-07 | [đã chốt](DR-09_thu_gon_app.md) |
| DR-10 | Dịch ảnh: ML Kit Text Recognition, mô hình đóng gói trong APK | 2026-11-26 | [đã chốt](DR-10_dich_anh_ocr.md) |
| DR-11 | Student v2 (Core 9th A10/10): engine T5, gói MT v3 `q44` khối 16, model không nén trong APK | 2026-12-11 | [đã chốt](DR-11_student_v2_core9.md), hiển thị glossary bổ sung bởi DR-12 |
| DR-12 | Đánh dấu thuật ngữ IT trong bản dịch (glossary Core 9) và chú thích khi chạm | 2026-12-20 | [đã chốt](DR-12_danh_dau_thuat_ngu.md), bổ sung bởi DR-13 |
| DR-13 | Chú thích thuật ngữ trong câu gốc, từ mượn và phần giải thích của app | 2026-12-28 | [đã chốt](DR-13_thuat_ngu_cau_goc_tu_muon.md) |

Quy ước:

- Tên file `DR-NN_<chu_de>.md` (không dấu), ví dụ `DR-01_nen_tang_app.md`.
- DR đã chốt không sửa nội dung quyết định. Khi đổi lựa chọn, viết DR mới và
  ghi "thay thế bởi DR-xx" ở DR cũ.
