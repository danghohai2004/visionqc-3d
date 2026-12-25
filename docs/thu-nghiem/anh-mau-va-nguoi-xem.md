# Thử nghiệm: ảnh màu và kết luận "cần người xem"

Câu hỏi: một mạng nhỏ nhìn ảnh màu cùng bản đồ sai lệch có bắt được lỗi mà phép đo hình dạng bỏ
sót không, và có đủ nhanh để chạy ở trạm không. Bản ghi giữ lại điều kiện đặt ra trước khi đo và
mọi kết quả, dù tốt hay xấu. Cách làm nằm trong
[thiết kế](../specs/2026-12-25-human-review-colour-design.md).

## 1. Mạng có chạy được trong C++ không, và mất bao lâu

Đo ngày 2026-12-25 bằng mạng **chưa huấn luyện**: tốc độ không phụ thuộc vào việc đã học hay chưa.
PyTorch 2.16.0 xuất ra ONNX (opset 11), chương trình C++ đọc bằng OpenCV 4.6. Đầu vào là một mẫu
tốt `train` của mỗi sản phẩm (`010`), ảnh 400×400.

**Điều kiện đặt trước:** xác suất lệch so với PyTorch ≤ 0,001 ở mọi pixel, và thêm ≤ 0,3 giây trên
một nhân. Chậm hơn thì giảm số kênh đầu từ 16 xuống 12 rồi 8, lấy số lớn nhất đạt.

**Khớp với PyTorch: đạt.** Lệch nhiều nhất 0,00001 ở cả ba cỡ mạng và cả hai sản phẩm.

**Tốc độ**, Ryzen 7 5800H, trung vị của 20 lần chạy sau một lần bỏ đi:

| Số kênh đầu | Tham số | Riêng mạng, một luồng | Riêng mạng, 8 luồng | Cả phần thêm, một nhân |
|---|---|---|---|---|
| 16 | 1,94 triệu | 0,293–0,301 s | 0,060 s | 0,300–0,305 s |
| **12** | 1,09 triệu | 0,184–0,186 s | 0,038 s | **0,188–0,190 s** |
| 8 | 0,49 triệu | 0,106 s | 0,022 s | chưa đo |

"Cả phần thêm" gồm đọc ảnh màu, chuẩn bị đầu vào, chạy mạng và làm mượt; đo năm lượt trên
`cable_gland`, ghim vào một nhân bằng `taskset`. Khoảng số là từ lượt nhanh nhất tới lượt chậm nhất.

**Chọn 12 kênh.** Lần đo đầu của mạng 16 kênh là 0,294 giây, nhìn như đạt. Đo lặp lại và tính đủ
phần thêm thì nó nằm ngay trên mức cho phép, nên không chọn. Mạng 12 kênh còn dư khoảng một phần ba.

Chưa biết: mạng nhỏ hơn có kém chính xác hơn không. Cổng ở mục 3 sẽ trả lời.

## 2. Dạy mạng trên `cable_gland`

Chỉ dùng mẫu tốt và lỗi giả. Dữ liệu: 103 mẫu để học, 68 mẫu để chỉnh, 23 mẫu cho cổng; 5 mẫu bị
bỏ vì có vật lạ trong ảnh. Mọi lựa chọn dưới đây dựa trên nhóm học và nhóm chỉnh. Nhóm của cổng
không được đọc tới.

**Những điều đã đổi so với kế hoạch, và vì sao:**

| Lúc đầu | Đổi thành | Vì sao |
|---|---|---|
| Mỗi ảnh tối đa một lỗi | Tới bốn vết màu, có thể kèm một lỗi hình dạng | Lỗi quá thưa: mạng học cách luôn trả lời "tốt" và gần như không thấy vết đổi màu nào |
| Dùng mọi lỗi lõm, mất điểm giả | Bỏ lỗi làm bản đồ lệch tăng dưới 0,2 mm | 47% lỗi `dent`, 70% `hollow` và 35% `lost` không hiện rõ trên bản đồ. Dạy những lỗi này là dạy mạng báo nhầm |
| Học trên cả ảnh | Cắt ô 256×256 quanh vật | Phần còn lại là khay đen; học nhanh gần gấp ba, tính cả việc chuẩn bị ảnh song song |
| Tốc độ học cố định, dừng ở mốc tốt nhất | Tốc độ giảm dần về 0, so ba độ dài | Kết quả dao động mạnh giữa các mốc |

**Đã thử nhưng không giữ:** phạt kiểu focal (54% sau 1.500 bước, so với 59%), trọng số lấy trung bình
theo thời gian, khoá số liệu chuẩn hoá ở nửa sau (57% so với 62%). Một nhóm so sánh khác bị bỏ hẳn vì
chấm điểm khi mạng còn ở chế độ học; hàm chấm điểm giờ từ chối trường hợp đó.

**Số bước học**, hạt giống 0, đo trên 68 mẫu chỉnh với 10% mẫu tốt không ra `OK`:

| Lỗi giả (kiểu đã học) | 4.000 bước | 8.000 | **16.000** | Chỉ đo hình dạng |
|---|---|---|---|---|
| Vết đổi màu Ø 2 mm | 22% | 54% | 65% | 9% |
| Vết đổi màu Ø 3 mm | 41% | 74% | 91% | 9% |
| Vết đổi màu Ø 5 mm | 72% | 94% | 99% | 9% |
| Vết đổi màu Ø 8 mm | 90% | 99% | 100% | 9% |
| Mảnh lạ Ø 2 mm | 22% | 68% | 82% | 9% |
| Mảnh lạ Ø 3 mm | 38% | 88% | 96% | 9% |
| Mảnh lạ Ø 5 mm | 82% | 99% | 100% | 9% |
| Mảnh lạ Ø 8 mm | 93% | 100% | 100% | 9% |
| `dent` | 63% | 71% | 76% | 68% |
| `hollow` | 28% | 38% | 37% | 26% |
| `lost` | 57% | 60% | 66% | 57% |
| **Trung bình** | 55% | 77% | **83%** | |

Chọn 16.000 bước, là số lớn nhất đã thử; học lâu hơn nữa có thể còn khá hơn. "Chỉ đo hình dạng" không
thấy vết màu nào: 9% là phần mẫu tốt vốn đã bị giữ lại. Lỗi hình dạng có độ sâu ngẫu nhiên từ 0,3 mm,
nên nhiều lỗi quá nông để bắt.

## 3. Cổng kiểm tra trên `cable_gland` (chốt trước khi huấn luyện)

Lỗi giả dùng ở cổng là những kiểu mạng **chưa được học**. Mỗi loại đặt vào 8 vị trí trên từng mẫu
trong 23 mẫu `validation`, tức 184 lần: vết sần Ø 3 và Ø 7 mm, vết xước dài 5 và 10 mm, lồi, cụt.
Ngưỡng lấy từ nhóm chỉnh ngưỡng, sao cho 10% mẫu tốt ở nhóm đó không ra `OK`.

**Đi tiếp khi đạt cả ba, với hạt giống 0:**

1. Vết sần và vết xước, từng cỡ: ít nhất 90% không ra `OK` (166/184).
2. Lồi và cụt, từng loại: không kém bản chỉ đo hình dạng quá 2 điểm phần trăm (kém tối đa 3/184).
3. Không quá 5/23 mẫu tốt bị giữ lại.

Chạy tối đa hai lần, ghi lại cả hai. Không đạt thì không đưa mạng vào chương trình C++.

Kết quả: chưa chạy.
