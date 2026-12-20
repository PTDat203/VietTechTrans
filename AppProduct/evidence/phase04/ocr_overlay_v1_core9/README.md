# Dịch trên ảnh chạy lại với Student v2 (DR-10 §12, DR-11)

Chạy ngày 2026-12-12 trên một máy ảo mới (sdk_gphone16k_x86_64, Android 17, 4 nhân, 4 GB RAM), Chế độ máy bay bật, với 8 ảnh
thử của [`../ocr_mlkit_v1`](../ocr_mlkit_v1/README.md). APK là bản release x86_64 build từ commit `d931af3`
(`../../builds/app-x86_64-release_72a009e54c12.json`, gói MT `vtt-core9-a10-q44_b16c`).

Cách làm như [`../ocr_overlay_v1`](../ocr_overlay_v1/README.md) (2026-11-26, Student v1), khác một điểm: ảnh vào app qua lối Chia
sẻ (`ACTION_SEND`) thay cho lối tắt Dịch ảnh. Lối **Chọn ảnh** → bộ chọn ảnh của Android được thử riêng với `vi_settings` và
`en_dialog`, ra cùng bản dịch. Với ảnh tiếng Anh, chọn "Đổi sang English" ở câu hỏi R06.

| File | Nội dung |
|---|---|
| `compare_vi.png`, `compare_en.png` | Mỗi hàng một ảnh thử: trái là ảnh gốc, phải là ảnh dịch app vẽ (cắt từ ảnh chụp màn "Xem ảnh dịch toàn màn hình") |
| `app_results.jsonl` | Chữ app đọc (`ocr`), có giống lần đo `ocr_mlkit_v1` không, số dòng, thời gian đọc, câu hỏi R06 (`asked_r06`), bản dịch của Student v2 (`translation`) và của Student v1 (`translation_v1`), app có vẽ ảnh dịch không |

## Kết quả

- Chữ đọc được và số dòng giống hệt `ocr_mlkit_v1` ở cả 8 ảnh.
- 8/8 ảnh có ảnh dịch, không ảnh nào bị lệch số dòng. Nhìn bằng mắt trên hai ảnh so sánh: bản dịch đặt đúng chỗ từng khối,
  không sót nét chữ gốc, ảnh chụp nghiêng thì chữ nghiêng theo.
- Bản dịch của cả 8 ảnh trùng từng chữ với `tools/mt/t5_ref.py` chạy trên PC bằng cùng `model.onnx`.
- 4 ảnh tiếng Anh và 2 ảnh tiếng Việt (`vi_settings`, `vi_photo`) dịch đúng nghĩa.
- **Hai ảnh dịch sai:**
  - `vi_notice`: "gồm chữ hoa, chữ thường và chữ số" thành "including flower, lowercase, and numerals" (Student v1 dịch
    đúng ý "uppercases"). Lỗi của mô hình.
  - `vi_dialog`: OCR đọc "kết nối" thành "kết nôi" nên ra "Could not connect the console to the server". Lỗi đọc chữ, như lần
    trước.

Thời gian đọc chữ trong `app_results.jsonl` (0,3–1,6 s) lấy ngay sau khi mở app, lúc các mô hình khác còn đang nạp; không dùng
để so tốc độ.
