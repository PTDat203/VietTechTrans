# glossary_runtime_v1: gạch chân thuật ngữ IT chạy trên emulator (DR-12)

Chạy ngày 2026-12-28. Đây là trace runtime đầu tiên của tính năng: app thật, gói thuật ngữ thật trong APK. Core yêu cầu
loại trace này (phase02 `GLOSSARY.md` dòng 72: request → B → phiên bản/hash gói → khoá mục/vị trí → translation/definitions
→ thông tin hiển thị).

## Điều kiện

| | Giá trị |
|---|---|
| Máy ảo | AVD thử `vtt_test` (dữ liệu trên ổ D:, `AppProduct/.cache/avd_test`), ảnh `android-37.2` `google_apis_playstore_ps16k` x86_64, RAM 3 GB, khởi động từ đầu (không nạp snapshot), chế độ máy bay |
| APK | `app-x86_64-release.apk` build 2026-12-20, 531 166 174 B, SHA-256 `54ecca77c880b452a06bd3056017517771d40a03cf73deb834be7beac6c739eb`, `check_apk.py` PASS |
| Phiên bản trong app | Cài đặt → Giới thiệu: Git `53fca2fc4c84 (có thay đổi chưa commit)`. Code của app trùng commit `110298b`: sau bản build chỉ có tài liệu đổi |
| Gói thuật ngữ | Cài đặt: "Bộ thuật ngữ Core 9 v50/r02 (bản tạm): 3105 mục." (qua kiểm SHA-256 với manifest) |
| Bật trace | `adb shell setprop log.tag.VttGlossary DEBUG`, rồi `adb logcat -s VttGlossary:D` |

## Kết quả

| Bước | Thấy gì | Tệp |
|---|---|---|
| Gửi "Please restart the router." từ app khác (`PROCESS_TEXT`), chọn Đổi sang English | "Vui lòng khởi động lại bộ định tuyến."; "bộ định tuyến" gạch chân (cả khi xuống dòng); thẻ liệt kê "bộ định tuyến → router" | `dich_nhanh_router_note.png` |
| Chạm "bộ định tuyến" | Chú thích phía trên từ: "bộ định tuyến → router", "Thiết bị định tuyến lưu lượng mạng.", "A device that directs network traffic.", dòng nguồn "(bản tạm)", nút Đóng | `dich_nhanh_router_note.png`, trace `dich#1` |
| Đóng, bấm Dịch lại cùng câu, chạm lại | Chú thích vẫn mở (lỗi đã sửa ở lần kiểm tra mâu thuẫn thứ hai) | `dich_nhanh_retranslate_note.png`, trace `dich#2` |
| Gửi "Nền tảng này hỗ trợ Android và iOS.", Đổi sang Tiếng Việt | "The platform supports Android and iOS."; "platform" **không** gạch chân; thẻ liệt kê "platform → sân ga" dưới "Không gạch chân vì có thể không hợp ngữ cảnh" kèm lý do nghĩa giao thông (`NON_IT_SENSE`) | `dich_nhanh_platform_listed.png` |
| Chia sẻ ảnh `en_dialog.png` vào app, Đổi sang English | Bản dịch hai dòng; "kết nối mạng" ở dòng hai gạch chân; thẻ "kết nối mạng → internet connection"; ảnh dịch không đổi | `dich_nhanh_en_dialog_image.png` |
| Cài đặt | Mục "Chú thích thuật ngữ IT", công tắc bật, trạng thái gói; Giới thiệu ghi Git và gói dịch `vtt-core9-a10-q44_b16c` | `settings_terms.png`, `settings_about.png` |

`trace_20261228.txt`: bốn dòng `VttGlossary` của hai lần tra `dich#1`, `dich#2` và hai chú thích đã mở. Mỗi cặp
`lookup`/`shown` cùng mã request, có phiên bản và hash gói, vị trí khớp `23-36`, mục, translation và hai definitions.

## Chưa có trong lần chạy này

- Dòng trace của hai lần tra sau (câu "platform" và ảnh): máy ảo bị đóng trước khi đọc logcat.
- Màn Hội thoại (gạch chân trong bong bóng, chạm chỗ khác để phóng to), tắt công tắc, bộ thuật ngữ hỏng.
- Điện thoại thật.
