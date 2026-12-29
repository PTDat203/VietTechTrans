# voice_pipeline_v1: chạy cả luồng nghe → dịch → đọc bằng 20 câu ghi âm

Chạy ngày 2026-12-28 trên AVD thử `vtt_test` (Android 17, `android-37.2` x86_64, 4 nhân, 4 GB RAM, chế độ máy bay),
APK release `app-x86_64-release.apk` 531 179 153 B, SHA-256
`4500b49026066eefaef6691ebc6700ec48bfcfcc0cf098370a990f28a8b24a2d` (commit `110298b` cộng thay đổi DR-13 chưa commit).

## Cách chạy

- 10 câu tiếng Việt và 10 câu tiếng Anh nói xen kẽ trong một cuộc ở màn Hội thoại. Mỗi câu: chạm nút ngôn ngữ, phát file
  `clips/<mã>.wav` vào micro của emulator (gRPC `injectAudio`), chờ app nghe, dịch và đọc xong.
- Câu tiếng Việt do giọng Piper `vais1000` (chính giọng của app) đọc, câu tiếng Anh do giọng Windows David và Zira đọc.
- App nghe được gì, dịch ra gì và số ms lấy từ bong bóng câu trên màn hình.

## Kết quả (`results.csv`, `summary.json`)

| | Tiếng Việt | Tiếng Anh | Cả hai |
|---|---|---|---|
| Nghe đúng hết câu (không tính dấu câu, chữ hoa) | 7/10 | 10/10 | 17/20 |

| Thời gian (ms), 20 câu | Trung bình | Trung vị | Nhỏ nhất | Lớn nhất |
|---|---|---|---|---|
| Dịch | 303,6 | 299 | 220 | 419 |
| Tổng: từ lúc hết lượt nghe đến lúc có tiếng đọc | 409,6 | 416,5 | 298 | 562 |

- "Tổng" không gồm 1,5 s im lặng để app biết người nói đã xong. Cột STT chỉ là phần nhận dạng còn lại sau khi hết lượt,
  vì các đoạn trước đã được nhận dạng trong lúc nghe.
- Ba câu nghe sai: "Chào bạn, bạn khỏe không?" → "Chào bạn bạn khỏe không tốt"; "Tôi cần sao lưu dữ liệu." → "Tôi cần giao lưu
  dữ liệu" (`nghe_nham_giao_luu.png`); "Tôi quên mật khẩu." → "Tôi quỳnh mật khẩu". Bản dịch của ba câu này sai theo.

`kiem_tra_may.png`: kết quả Cài đặt → Kiểm tra máy này trên cùng APK và cùng AVD.

## Giới hạn

- Giọng máy, không có tiếng ồn, không phải người nói thật. Giọng tiếng Việt cùng nguồn với TTS của app.
- Số đo trên emulator, không dùng để kết luận cho điện thoại thật.
- Câu `vi03` được nói hai lần (lần đầu bị dừng giữa chừng do lỗi script); bảng lấy lần thứ hai.
