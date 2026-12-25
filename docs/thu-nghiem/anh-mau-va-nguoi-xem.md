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

Chưa biết: mạng nhỏ hơn có kém chính xác hơn không. Cổng ở mục 2 sẽ trả lời.

## 2. Cổng kiểm tra trên `cable_gland` (chốt trước khi huấn luyện)

Lỗi giả dùng ở cổng là những kiểu mạng **chưa được học**. Mỗi loại đặt vào 8 vị trí trên từng mẫu
trong 23 mẫu `validation`, tức 184 lần: vết sần Ø 3 và Ø 7 mm, vết xước dài 5 và 10 mm, lồi, cụt.
Ngưỡng lấy từ nhóm chỉnh ngưỡng, sao cho 10% mẫu tốt ở nhóm đó không ra `OK`.

**Đi tiếp khi đạt cả ba, với hạt giống 0:**

1. Vết sần và vết xước, từng cỡ: ít nhất 90% không ra `OK` (166/184).
2. Lồi và cụt, từng loại: không kém bản chỉ đo hình dạng quá 2 điểm phần trăm (kém tối đa 3/184).
3. Không quá 5/23 mẫu tốt bị giữ lại.

Chạy tối đa hai lần, ghi lại cả hai. Không đạt thì không đưa mạng vào chương trình C++.

Kết quả: chưa chạy.
