# term_notes_v1: chú thích thuật ngữ trong câu gốc, từ mượn và phần giải thích của app (DR-13)

Chạy ngày 2026-12-28 trên AVD thử `vtt_test` (Android `android-37.2` x86_64, chế độ máy bay), APK release
`app-x86_64-release.apk` 531 179 153 B, SHA-256 `1ff2acde2f317202bf9ec0852f15bae53d7fcc8d865522ca536ed739cbac500a`,
`check_apk.py` PASS. APK build từ commit `110298b` cộng thay đổi DR-13 chưa commit.

| Bước | Kết quả | Tệp |
|---|---|---|
| Dịch nhanh, "The token has expired. Please log in to the server again." | "token", "server" gạch chân ở câu gốc, "máy chủ" ở bản dịch; chạm "token" mở chú thích có đoạn chi tiết. Model dịch "token" thành "Thẻ bài", nên chỉ câu gốc cho chú thích của từ này | `dich_nhanh_token_note.png` |
| Dịch nhanh, "Token API đã hết hạn, hãy khởi động lại server và kiểm tra cơ sở dữ liệu." | Đủ bốn thuật ngữ ở cả câu gốc và bản dịch | `dich_nhanh_vi_en.png` |
| Gõ riêng "token" (R04 giữ nguyên chữ) | Câu gốc vẫn có chú thích | `dich_nhanh_only_token.png` |
| "Bạn ai cũng là sinh viên khoa học máy tính." | Không gạch chân gì (không nhầm "AI", "học máy") | — |
| Hội thoại, câu tiếng Anh gõ phím, mở lại từ lịch sử | Chạm "server" ở câu gốc và "token" ở bản dịch đều mở chú thích; chạm chỗ khác vẫn phóng to | `hoi_thoai_source_note.png` |
| Màn ngang, cỡ chữ 1,5× | Chú thích cuộn được tới nút Đóng | `note_landscape_font150.png` |
| Cài đặt → tắt rồi bật công tắc | Mất rồi có lại gạch chân ở cả câu gốc và bản dịch | `settings_off_on.png` |

`trace_20261228.txt`: trace `VttGlossary` của các bước cuối (bộ đệm log đã xoá giữa các bước, nên không có đủ mọi bước).

Chưa thử: nói bằng micro, điện thoại thật.
