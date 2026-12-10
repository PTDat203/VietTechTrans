# Các phương án thu nhỏ teacher ở Phase 3

Hiện trạng ngày08/12/2026: A10/10 đã hoàn tất test và bàn giao local cho Phase4; [COMPLETION](COMPLETION.md) ghi manifest, kết quả và giới hạn. UI/API/Phase4 chưa triển khai; chưa có xác nhận App Product đã tiếp nhận9th. B/C/D và các hướng phục hồi vẫn là phương án chưa kích hoạt. Trạng thái07/12 và các bảng phân tích06/12 bên dưới được giữ làm lịch sử, không thay quyết định chọn A/mapping hoặc yêu cầu chạy lại.

**Mốc lịch sử ngày07/12/2026, sau freeze và trước test/handoff:**

Cập nhật trạng thái07/12/2026: A đã được chọn làm kết quả cuối nhánh chính và freeze, chưa test/handoff. [Bằng chứng/quyết định](STATUS.md), [Phương án nghiên cứu bổ sung](../PHUONG_AN_NGHIEN_CUU_BO_SUNG.md) cho B/C/D và phục hồi.

Các bảng/câu hỏi bên dưới là phân tích trước lựa chọn, không thay số đo thật hoặc quyết định hiện hành. Mốc phân tích06/12/2026: **Chủ dự án đã chốt A10/10 làm ứng viên đầu tiên**, với mapping nguồn `[0,1,2,4,5,6,7,9,10,11]` cho cả encoder/decoder. [CANDIDATE_A](CANDIDATE_A.md) ghi đặc tả lý thuyết. Nguồn teacher tại [TEACHER_INPUT](TEACHER_INPUT.md); được viết code/kiểm CPU bằng model giả; chưa tạo model từ teacher thật hoặc chạy thực nghiệm thật. B/C/D giữ để tham khảo, không tự triển khai bảng thành ma trận hoặc đổi ứng viên.

## So sánh phương án giảm block

Giữ cùng họ T5, kích thước tensor bên trong block, tokenizer/vocabulary và đầu ra hai hướng. Teacher hiện có12 encoder/12 decoder và 275.102.976 phần tử weights theo header safetensors.

| Phương án | Encoder/decoder | Tham số ước tính | Giảm so teacher | Mục đích cân nhắc | Điều cần kiểm |
|---|---:|---:|---:|---|---|
| A: Giảm nhẹ | 10/10 | 242,07 triệu | 12,01% | Bỏ ít lớp hơn, phù hợp khi muốn thử mức thay đổi nhẹ | Lợi ích tài nguyên có thể nhỏ; chất lượng vẫn có thể giảm |
| B: Giảm đều | 8/8 | 209,03 triệu | 24,02% | Giảm cả encoder và decoder ở mức trung gian | Không có bằng chứng tốt hơn các mapping/mức giảm khác |
| C: Giảm decoder | 12/6 | 218,47 triệu | 20,59% | Giữ toàn encoder, thử giảm phần tính toán của decoder khi sinh câu | Phải đo độ trễ thực tế và lỗi sinh; không suy chắc nhanh hơn từ số lớp |
| D: Giảm mạnh hơn | 6/6 | 175,99 triệu | 36,03% | Cân nhắc khi cần mức giảm tham số sâu hơn | Bỏ nhiều lớp hơn; không bảo đảm giữ chất lượng |

Các số của model đích là phép tính cấu trúc, chưa phải model đã tạo hoặc benchmark. Công thức ở [PREPARATION](PREPARATION.md#cách-tính-bảng-tham-số). Không suy dung lượng, RAM/VRAM hoặc tốc độ từ tỷ lệ giảm tham số; weights nguồn có dtype F16/F32 hỗn hợp.

### Giữ và bỏ những gì

**A — 10/10:** mỗi phía giữ10/12 block; theo mapping bên dưới bỏ lớp nguồn3 và8 ở cả encoder/decoder. Embedding, lm_head và kích thước bên trong block giữ nguyên. Đây là mức thay đổi ít nhất trong bốn phương án theo số block bị bỏ. Có thể cân nhắc khi ưu tiên bảo vệ chất lượng và mức giảm khoảng12% tham số đã đáp ứng mục tiêu; không phải bằng chứng rằng A ít lỗi nhất, hoặc chất lượng giảm tương ứng12%.

**B — 8/8:** mỗi phía bỏ4/12 block, cụ thể1,4,7,10. Giảm cả phần xử lý câu nguồn và phần sinh câu đích. Có mức giảm weights lớn hơn A/C theo phép tính cấu trúc; đổi lại cả hai stack đều thay đổi đường xử lý. Việc lớp được rải theo chiều sâu không chứng minh giữ đủ kiến thức hoặc các lớp bị bỏ là dư thừa.

**C — 12/6:** giữ toàn encoder, decoder giữ các lớp0,2,4,7,9,11. Phần encoder giữ cấu trúc/trọng số, nhưng decoder đã khác nên toàn model vẫn có thể dịch kém. Encoder giữ nguyên không bảo đảm decoder nhỏ đọc tốt biểu diễn encoder hoặc sinh đúng thuật ngữ. Phương án này nhắm phần decoder được gọi lặp khi sinh chuỗi; đó là lý do nghiên cứu độ trễ, chưa phải kết luận nhanh hơn B/D.

**D — 6/6:** cả hai phía giữ các lớp0,2,4,7,9,11, bỏ một nửa block mỗi stack. Cho mức giảm tham số và payload weights lớn nhất trong bảng nếu giữ đúng dtype. Đồng thời bỏ nhiều phép biến đổi nhất; không đủ căn cứ nhận chất lượng còn dùng được hoặc mặc định huấn luyện phục hồi sẽ giải quyết được.

Các nhận định về chất lượng ở đây là đánh giá rủi ro theo mức thay đổi cấu trúc, chưa phải xếp hạng chất lượng A/B/C/D.

## Phân biệt tham số, dung lượng, bộ nhớ và độ trễ

- **Số tham số:** đếm phần tử weights duy nhất, không đếm shared embedding nhiều lần. Không giảm cùng tỷ lệ số block vì embedding/lm_head vẫn giữ nguyên.
- **Dung lượng lưu:** phụ thuộc số phần tử và dtype từng tensor, cộng header/metadata và các file đi kèm nếu tính toàn gói. Bảng [payload weights](PREPARATION.md#ước-tính-payload-weights-khi-giữ-dtype-nguồn) chỉ là phép tính từ header, chưa có file model nhỏ.
- **RAM/VRAM khi chạy:** gồm weights đang nạp và bộ nhớ cho phép tính/runtime; còn phụ thuộc thiết bị, loader, độ dài câu, batch và cách sinh. Bảng payload không dự báo peak RAM/VRAM. Chưa được suy D/B/C/A là thứ tự peak bộ nhớ thực tế.
- **Độ trễ:** gồm các phần nạp model, xử lý câu nguồn, sinh chuỗi đích và lookup; phải tách khi báo cáo. Số token model thực sự sinh và cap-hit ảnh hưởng cách diễn giải thời gian. Không dùng câu dịch ngắn do mất nội dung làm bằng chứng cải thiện sử dụng.

Mã generation local tính và giữ `encoder_outputs` trước vòng sinh, rồi gọi model theo các bước sinh tiếp theo: [chuẩn bị encoder](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/generation/utils.py:824>), [vòng sinh](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/generation/utils.py:2781>). Đây là căn cứ cho giả thuyết giảm decoder có thể có lợi về thời gian chờ. C vẫn giữ toàn encoder; B giảm encoder nhưng giữ8 decoder, D giảm cả hai còn6/6. Chưa có phép đo để xếp hạng độ trễ của chúng; chi phí lm_head/tokenization/runtime cũng không bị loại cùng block.

Protocol so ảnh hưởng giảm cấu trúc giữ `use_cache=false` của teacher. Không gộp bật cache, đổi dtype hoặc đổi thiết bị cho một bên rồi quy toàn bộ chênh lệch cho giảm lớp. Chủ dự án đã xác định dùng chính máy train teacher; thông tin máy và lựa chọn CPU/GPU được phân biệt ở phần dưới. Điều kiện sử dụng cuối, kể cả cache, chỉ nghiên cứu riêng khi được chốt.

## Máy sử dụng đã được xác định

Ngày06/12/2026, chủ dự án chỉ định tiếp tục dùng chính máy train teacher Phase2. Các thông tin dưới đây được đọc trực tiếp từ Windows Registry, Python `platform`/`psutil` và một truy vấn thông tin `nvidia-smi`; không nạp model, đo hiệu năng hoặc theo dõi tiến trình GPU.

| Thành phần | Dữ kiện đọc từ máy | Ý nghĩa và giới hạn |
|---|---|---|
| Máy | GIGABYTE G5 MD | Máy đích đã xác định theo chỉ định chủ dự án |
| CPU | Intel Core i5-11400H @2,70GHz;6nhân/12luồng | Có thể cân nhắc đường CPU riêng; chưa có tốc độ dịch Phase3 trên CPU |
| RAM hệ thống nhận | 34.128.322.560byte, khoảng31,78GiB | Là tổng RAM hệ điều hành nhận, không phải RAM trống hay ngân sách riêng cho ứng dụng |
| GPU / VRAM | NVIDIA GeForce RTX3050Ti Laptop GPU /4096MiB=4GiB | Là tổng VRAM vật lý được driver báo, không khẳng định cả4GiB đều trống |
| Driver NVIDIA | 610.47 | Trùng thông tin GPU/driver trong bằng chứng Phase2; không thay pin môi trường thực nghiệm |
| Hệ điều hành | Windows11 x64; build26300.9974 | Thông tin hệ điều hành, không phải bằng chứng hiệu năng |
| Volume C: chứa workspace | Khoảng475,93GiB tổng;103,40GiB trống lúc đọc | Dung lượng volume, chưa xác minh loại/tốc độ đĩa; phần trống thay đổi theo thời điểm |

Nguồn Registry: `HKLM/HARDWARE/DESCRIPTION/System/BIOS` (SystemManufacturer/SystemProductName), `HKLM/HARDWARE/DESCRIPTION/System/CentralProcessor/0` (ProcessorNameString), `HKLM/SOFTWARE/Microsoft/Windows NT/CurrentVersion` (CurrentBuildNumber/UBR). OS/nhân/luồng/RAM lấy qua `platform.win32_ver`, `psutil.cpu_count`, `psutil.virtual_memory`; đĩa qua `psutil.disk_usage('C:/')`. Không kết luận edition Windows. GPU được đọc bằng `nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader`; đối chiếu [gpu-inventory Phase2](../../../artifacts/phase02/r4-check-20261204-001/gpu-inventory.csv).

Chưa đo khả năng chạy vừa, tốc độ, nhiệt độ, công suất hoặc peak bộ nhớ. Máy đã xác định không đồng nghĩa đã chốt CPU hay GPU làm đường sử dụng chính.

## Bảng quyết định mục tiêu tài nguyên trên máy này

Các đánh giá ở đây là đề xuất để quyết định, không phải kết quả benchmark hay ngưỡng được duyệt. Cấu hình máy không đủ để khẳng định chỉ số nào đang là nút thắt.

| Yếu tố | Đánh giá theo dữ kiện hiện có | Đề xuất để cân nhắc | Còn phải chốt |
|---|---|---|---|
| Đường sử dụng | Máy có GPU NVIDIA4GiB và CPU6nhân/12luồng | GPU/CUDA làm đường chính để xét trước, CPU chỉ là đường khác nếu có nhu cầu | Có chọn GPU làm đường chính không; CPU có cần được nghiệm thu riêng không |
| VRAM |4GiB tổng; chưa đo peak model nhỏ | Điều kiện phải chạy vừa trong phạm vi sử dụng, không chỉ nhìn file weights | Ngân sách VRAM cho ứng dụng và điều kiện batch/độ dài; không nhận4GiB tổng là4GiB khả dụng |
| Thời gian chờ dịch | Chưa có độ trễ A/B/C/D trên máy | Cân nhắc làm lợi ích tài nguyên chính, với chất lượng và khả năng chạy vừa là ràng buộc | Mức giảm thời gian có ý nghĩa; nhóm câu và cách tổng hợp phép đo |
| RAM | Tổng hệ thống nhận31,78GiB, không bảo đảm ứng dụng được dùng hết | Báo peak RAM cùng VRAM; không nhận RAM có thể thay VRAM để bảo đảm tốc độ | Có cần trần RAM riêng; phạm vi ứng dụng chạy đồng thời |
| Dung lượng weights | Có bảng payload tính từ header, chưa có file model nhỏ | Chỉ số bổ sung để giải thích mức thu nhỏ, chưa dùng thay điều kiện tốc độ/bộ nhớ | Có yêu cầu kích thước gói phân phối riêng hay không |
| Dtype và protocol | Nguồn F16/F32; so cấu trúc giữ protocol teacher | Giữ dtype từng tensor và cùng cách chạy khi so tác động bỏ block | Mọi thay đổi precision/cache phải được quyết định riêng |

Tổ hợp đề xuất là **chất lượng và khả năng chạy vừa làm điều kiện, độ trễ làm mục tiêu lợi ích chính**, RAM/dung lượng báo bổ sung. Đây chưa là lựa chọn được phê duyệt. Không đặt số ms, tỷ lệ tăng tốc hoặc trần peak bộ nhớ làm gate; đây chỉ là các góc xem xét dữ kiện khi có phép đo được cho phép.

## Bảng báo cáo chất lượng, không đặt ngưỡng

Chủ dự án yêu cầu không đặt ngưỡng chất lượng/tài nguyên. Bảng này xác định nội dung sẽ báo khi có thực nghiệm được cho phép, không chặn lý thuyết, code hoặc kiểm CPU fixture.

| Yếu tố | Cách báo cáo | Giới hạn kết luận |
|---|---|---|
| Mốc so | Teacher merged từ handoff hợp lệ đúng nhánh, cùng reference | Original đã chọn; handoff schema3/source-v2 đã xác minh với test/freeze/model/tokenizer. Fixture không cần teacher này; thực nghiệm student thật chưa mở |
| chrF++/BLEU | Theo từng hướng/group và tổng hướng, giữ signature | Không đặt ngưỡng hoặc tạo điểm tổng che ô giảm |
| IT/General | Báo đầy đủ cả ba group, review kỹ thuật ngữ/literal | Không tự bỏ General hoặc một hướng |
| Lỗi nội dung | Review mất/thêm ý, phủ định, số liệu, literal và diễn đạt | Không chuyển số lỗi thành ngưỡng đạt/trượt tự đặt |
| Cap-hit/EOS | Giữ đủ output và thống kê theo cùng policy | Record_and_score không chứng minh chất lượng đạt |
| Glossary | Kiểm riêng thông tin/span và B giữ nguyên | Không dùng lookup bù lỗi dịch |

Kiểm kỹ thuật có hợp đồng rõ về mapping/key/shape/dtype/bytes/alias/lưu-nạp; kết quả chất lượng/tài nguyên thực tế được xem riêng, không suy từ kiểm CPU. Handoff vẫn bắt buộc cho thực nghiệm thật, không bắt buộc cho model/dữ liệu giả.

## Bảng quyết định cấu trúc và mapping

Mapping nguồn đã liệt kê ở phần sau; cột lớp bỏ dưới đây chỉ là phần bù của các danh sách đó, không là lớp được đo là kém quan trọng. Mọi phương án giữ block0/11, shared embedding, lm_head riêng, layer norm cuối và dtype từng tensor.

| Phương án | Lớp nguồn bỏ theo mapping đề xuất | Payload weights tính toán | Phù hợp để cân nhắc khi | Điều chưa biết trên máy này |
|---|---|---:|---|---|
| A10/10 | Encoder/decoder cùng bỏ3,8 |521,70MiB | Ưu tiên ít thay đổi; mức giảm12,01% tham số đã đủ mục tiêu | Có giảm độ trễ/peak bộ nhớ đủ ý nghĩa không; chất lượng còn đạt không |
| B8/8 | Encoder/decoder cùng bỏ1,4,7,10 |446,69MiB | Muốn mức giảm weights trung gian và giảm cả hai phía | Không có căn cứ nhận là cân bằng tốt nhất hay chạy vừa/nhanh hơn mức nào |
| C12/6 | Encoder không bỏ; decoder bỏ1,3,5,6,8,10 |470,69MiB | Chọn nghiên cứu phần sinh lặp của decoder để giảm thời gian chờ | Không chứng minh nhanh nhất; giữ encoder không bảo đảm chất lượng sinh |
| D6/6 | Encoder/decoder cùng bỏ1,3,5,6,8,10 |371,67MiB | Có yêu cầu giảm weights sâu hơn và chấp nhận nghiên cứu rủi ro cấu trúc lớn hơn | Chưa biết chất lượng và peak bộ nhớ; không tự thêm huấn luyện phục hồi |

Payload là số byte weights theo dtype nguồn, chưa gồm header/tokenizer, không phải RAM/VRAM hay file model nhỏ. Không gán điểm1–5 cho chất lượng, khả năng vừa bộ nhớ hoặc tốc độ khi chưa có phép đo. Việc máy có4GiB VRAM không đủ chọn D hoặc loại A.

Ứng viên đầu hiện đã chốt là A10/10. Các nhận định về C hoặc mục tiêu độ trễ chỉ là căn cứ so sánh; không tự thay quyết định A. Không đặt ngưỡng chất lượng/tài nguyên; protocol đo thật chỉ hoàn thiện khi mở phạm vi thực nghiệm riêng. Không mở thêm ma trận A/B/C/D.

## So sánh theo ưu tiên và quyết định ứng viên đầu

| Ưu tiên | Phương án đáng cân nhắc | Giới hạn của nhận định |
|---|---|---|
| Hạn chế thay đổi để bảo vệ chất lượng | A10/10, nếu mức giảm tài nguyên dự kiến có ý nghĩa | Ít block bị bỏ nhất, chưa chứng minh giữ chất lượng tốt nhất |
| Giảm phần weights phải lưu/nạp | D giảm nhiều nhất; B giảm nhiều hơn C/A theo phép tính | Chưa phải xếp hạng peak RAM/VRAM; D không tự được chọn nếu chất lượng không đạt |
| Mức giảm weights trung gian, giảm cả hai phía | B8/8 | Không nhận là cân bằng tốt nhất khi chưa có mục tiêu/metric thực tế |
| Giảm thời gian chờ, tập trung phần sinh | C12/6 là giả thuyết có căn cứ cấu trúc để cân nhắc | Không bảo đảm nhanh nhất, đủ bộ nhớ hoặc giữ chất lượng; phải so trong cùng điều kiện |

**A10/10 đã được chủ dự án chọn làm ứng viên đầu tiên.** Đây là điểm xuất phát ít block bị bỏ hơn trong bốn phương án, không phải bằng chứng chất lượng tốt nhất hoặc đã đạt mục tiêu. Teacher được chọn vốn còn lỗi review và tổng metric giảm so base; việc A gần teacher cũng không tự chứng minh dùng được. Không coi quyết định cấu trúc là chấp nhận một ngưỡng giảm chất lượng hoặc lợi ích tài nguyên cụ thể.

Nếu chưa có phép đo thật thì ghi chưa đánh giá chất lượng/tài nguyên; sau này báo dữ kiện để chủ dự án quyết định, không tự tạo ngưỡng đạt/trượt. Mọi đổi cấu trúc/mapping hoặc bước phục hồi cần quyết định mới. Không lên lịch chạy nối tiếp A→B→C→D. Handoff hợp lệ đã có; thực nghiệm thật vẫn cần quyền riêng và consumer kiểm lại nguồn; code/kiểm CPU fixture đã được cho phép, không cần ngưỡng.

## Ví dụ mapping lớp

Index bắt đầu từ0. Hàng A là mapping đã chốt; B/C/D là ví dụ tham khảo chưa chọn. Cách lấy lớp theo chiều sâu không phải kết quả xác định lớp quan trọng.

| Phương án | Lớp encoder nguồn → các block encoder mới | Lớp decoder nguồn → các block decoder mới |
|---|---|---|
| A: 10/10 — đã chốt | `[0,1,2,4,5,6,7,9,10,11]` | `[0,1,2,4,5,6,7,9,10,11]` |
| B: 8/8 | `[0,2,3,5,6,8,9,11]` | `[0,2,3,5,6,8,9,11]` |
| C: 12/6 | `[0,1,2,3,4,5,6,7,8,9,10,11]` | `[0,2,4,7,9,11]` |
| D: 6/6 | `[0,2,4,7,9,11]` | `[0,2,4,7,9,11]` |

Mỗi danh sách đi theo thứ tự block đích 0,1,2,... Giữ lớp nguồn 0 làm lớp đích 0 để chuyển relative attention bias; giữ cuối stack và các thành phần ngoài block theo quy tắc kế thừa. Tạo model đích có config đúng rồi chép theo mapping; không chỉ đổi con số trong config hoặc để tensor thiếu khởi tạo ngẫu nhiên.

Giữ shared embedding, lm_head riêng, final layer norm, special IDs và dtype từng tensor. Trong các block được chọn, ma trận wo F32 phải được kế thừa đúng; không trộn giảm lớp với đổi precision không được chốt.

### Tính đúng và giới hạn của mapping

Các danh sách trên đủ số phần tử, tăng dần, không lặp, trong0–11 và giữ0/11. Đó là tính hợp lệ về chỉ số, không xác nhận chất lượng. Shape có thể giống nhau giữa nhiều lớp nên chép nhầm lớp vẫn có thể qua kiểm shape; cần đối chiếu đúng key nguồn/đích và giá trị từng tensor sau này.

Giữ block0 làm block0 ở từng stack cho phép chép hai bảng self-attention relative bias `[32,12]` tương ứng encoder/decoder. Bias mô tả khoảng cách vị trí token, không phải khoảng cách giữa các lớp; không đổi bucket/max_distance hoặc co bảng bias theo số lớp bị bỏ. Nguồn: [relative position và compute_bias](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:401>), [T5Stack](<C:/Users/ADMIN/anaconda3/envs/envi-it-mt-phase6-gpu/Lib/site-packages/transformers/models/t5/modeling_t5.py:885>).

Trong mỗi block đích, copy cả attention/feed-forward/layer norm; decoder phải có cả cross-attention. Block mới mang index liên tục của cấu trúc đích, còn mapping giữ thông tin lớp nguồn. Không nối module nguồn mà bỏ qua index/config/runtime của model đích. Quy tắc dtype, alias và lưu-nạp chi tiết tại [PREPARATION](PREPARATION.md#quy-tắc-chép-trọng-số).

## Trình tự đề xuất trước khi tạo A (giữ để giải thích thiết kế)

1. Hoàn thiện lý thuyết A và xử lý mâu thuẫn theo [TECHNICAL_PLAN](TECHNICAL_PLAN.md); không đặt ngưỡng chất lượng/tài nguyên.
2. Cấu trúc/mapping ứng viên đầu đã chốt là A10/10. Triển khai bộ chuyển/lưu-nạp và kiểm CPU fixture theo [TECHNICAL_PLAN](TECHNICAL_PLAN.md); chưa tạo model từ teacher thật; B/C/D không phải các lượt chạy được chọn.
3. Thiết kế công cụ và kiểm copy/lưu-nạp trên T5 nhỏ trước: đúng mapping/key/shape/dtype/alias, không tensor thiếu; thử mapping đầy đủ để phân biệt lỗi chuyển weights với tác động bỏ lớp.
4. Sau handoff Phase 2 hợp lệ mới tạo ứng viên từ teacher thật, đo và đánh giá cùng validation/protocol. Xem cả sai số so teacher lẫn lỗi đối chiếu nguồn/reference; glossary tra riêng trên B.
5. Khi được phép đánh giá thật, báo đầy đủ kết quả để chủ dự án quyết định sử dụng A hay nghiên cứu tiếp. Không tự đặt ngưỡng đạt/trượt, chuyển B/C/D hoặc thêm huấn luyện phục hồi; mọi đổi cấu trúc/mapping cần quyết định riêng, không dùng test để chọn lại.

Giảm hidden size/head/vocabulary hoặc lượng tử hóa chưa thuộc lượt thử khởi đầu này. Những thay đổi đó cần phương pháp chuyển tensor hoặc đánh giá precision riêng; không tự gộp vào một ứng viên rồi coi kết quả chỉ đến từ giảm lớp.

## Các câu hỏi tại mốc phân tích trước lựa chọn

- Máy đích đã xác định là máy train teacher; có chọn GPU/CUDA làm đường chính và độ trễ làm mục tiêu lợi ích chính không?
- Không đặt ngưỡng giảm chất lượng; khi có phép đo thật sẽ báo riêng từng hướng/group.
- Ứng viên đầu đã chốt A10/10 và mapping trên; còn hoàn thiện điều kiện đánh giá, không chọn lại mặc định từ bảng.
- A giữ dtype từng tensor nguồn; nghiên cứu precision khác chỉ khi có quyết định riêng.
- Nếu không đạt thì dừng báo cáo hay chốt thêm một phương án/bước phục hồi?

[Khung mục tiêu và chất lượng](WORKFLOW.md#11-phạm-vi-hiện-hành-và-cách-kết-luận) · [Nguồn teacher](TEACHER_INPUT.md) · [Trạng thái đề xuất](STATUS.md).
