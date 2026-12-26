# Thử nghiệm: cần mấy góc chụp

Câu hỏi: một máy quét nhìn từ một phía thấy bao nhiêu phần của sản phẩm, và muốn không bỏ lỡ lỗi ở mặt khuất thì cần 2 hay 3 góc chụp. Kết quả tóm tắt nằm trong [kết quả chi tiết](../results.vi.md#một-góc-chụp-bỏ-lỡ-những-gì).

Các script chỉ dùng cho lần thử này nên không nằm trong repo.

## 1. Cách đo, chốt trước khi xem kết quả

1. Góc của một chỗ là góc quanh trục dài, tính từ hướng camera: 0° là ngay trước camera, 90° là sát mép nhìn thấy.
2. "Thấy": ô 1 mm × 5° trên mặt ngoài có ít nhất một điểm đo.
3. "Đủ rõ để bắt lỗi" không tự chọn mà hỏi chính chương trình C++ với ngưỡng đang dùng. Một vết khuyết giả rộng 5 mm, sâu 2 mm được đặt ở từng dải góc, trên mẫu tốt vốn ra `OK`. Góc dùng được là dải xa nhất mà tỉ lệ bắt còn ít nhất 90% so với dải 0–30°, và mọi dải trước nó cũng vậy.
4. Đạt khi ít nhất 95% mặt ngoài nằm trong góc dùng được, kể cả khi một lần xoay lệch 15°.
5. Đối chiếu với góc của các lỗi thật trong bộ `test`.
6. Hai đầu sản phẩm báo riêng, vì xoay quanh trục không làm lộ đầu bị khuất.

Mục 3 có lý do: nếu tự chọn mức "đủ rõ" thì gần như đã chọn luôn số góc. Với một ống trụ, mức 60° cho đáp án 3 góc, mức 45° cho đáp án 4 góc.

**Bổ sung sau khi chạy thử 8 mẫu, trước khi chạy đủ:** thêm vết rộng 3 mm, và nếu hai cỡ cho hai đáp án thì lấy đáp án khắt khe hơn; 48 mẫu mỗi dải; bỏ các điểm nằm phía quay lưng về camera, vì đó là nhiễu ở viền (tính vào thì `dowel` với hai góc được 98% thay vì 96%).

**Bổ sung sau khi thấy kết quả đo hình dạng:** đo lại `cable_gland` với cả mạng ảnh màu, vì đó mới là cấu hình giao đi; tính thêm tỉ lệ bắt trung bình quanh thân.

## 2. Làm thế nào

- **Trục của sản phẩm** là đường thẳng mà các pháp tuyến bề mặt cùng đi qua.
- **Vết khuyết** đẩy bề mặt vào trong theo pháp tuyến. Tia của từng pixel bị ảnh hưởng được bắn lại vào bề mặt mới, nên chỗ khuất vẫn khuất. Tia lọt ra ngoài mép thì chạm mặt khay. Ảnh màu được tô lại sáng tối theo hình dạng mới, không có bóng đổ.
- **Mẫu:** hàng tốt không làm mẫu tham chiếu. Với ảnh màu thì chỉ dùng mẫu mạng chưa học.
- **Kiểm tra phép đo** bằng một ống trụ lý tưởng: góc thấy xa nhất đo được 87,4°, lý thuyết 88,7°; trục lệch 0,06°.

## 3. Một góc thấy bao nhiêu mặt ngoài

| | 1 góc | 2 góc | 3 góc | 4 góc |
|---|---|---|---|---|
| `dowel`, 96 ảnh | 48% | 96% | 100% | 100% |
| `cable_gland`, 75 ảnh | 42% | 84% | 98% | 99% |

## 4. Vết khuyết ở từng góc

Tỉ lệ không ra `OK`, 48 mẫu mỗi ô (47 mẫu ở dải 80–90° của `cable_gland` có ảnh màu):

| Vết khuyết | 0–30° | 30–40° | 40–50° | 50–60° | 60–70° | 70–80° | 80–90° |
|---|---|---|---|---|---|---|---|
| `cable_gland`, 3 mm | 100% | 85% | 85% | 73% | 29% | 0% | 0% |
| `cable_gland`, 5 mm | 100% | 94% | 100% | 92% | 75% | 33% | 4% |
| `dowel`, 3 mm | 100% | 100% | 100% | 100% | 85% | 85% | 60% |
| `dowel`, 5 mm | 100% | 100% | 100% | 100% | 100% | 100% | 85% |
| `cable_gland`, 3 mm, chỉ hình dạng | 85% | 83% | 65% | 58% | 27% | 4% | 2% |
| `cable_gland`, 5 mm, chỉ hình dạng | 96% | 92% | 83% | 92% | 79% | 38% | 8% |

Hai hàng đầu có ảnh màu. Hai hàng cuối dùng nhóm mẫu khác, nên chỉ so được gần đúng.

| | Góc dùng được | Số góc chụp để đạt |
|---|---|---|
| `dowel`, 3 mm | 60° | 3 |
| `dowel`, 5 mm | 80° | 3 |
| `cable_gland` có ảnh màu, 3 mm | 30° | 6 |
| `cable_gland` có ảnh màu, 5 mm | 60° | 3 |

## 5. Trung bình quanh thân

Vết khuyết nằm ở chỗ bất kỳ, chỉ tính góc chụp gần nhất nên hơi thận trọng:

| Vết khuyết | 1 góc | 2 góc | 3 góc | 4 góc |
|---|---|---|---|---|
| `cable_gland`, 3 mm | 32% | 64% | **91%** | 95% |
| `cable_gland`, 5 mm | 39% | 78% | **98%** | 99% |
| `dowel`, 3 mm | 46% | 92% | **100%** | 100% |
| `dowel`, 5 mm | 49% | 98% | **100%** | 100% |

**Kết luận:** dùng 3 góc. Theo luật đặt trước, 3 góc **chưa đạt** với vết 3 mm trên `cable_gland`. Vẫn chọn 3 vì góc thứ tư chỉ thêm 4 điểm phần trăm, trong khi mỗi góc đều thêm hàng tốt phải xem lại.

## 6. Lỗi thật nằm ở đâu

Không kể lỗi cong, vì lỗi đó không nằm ở một chỗ:

| | 0–45° | 45–90° | Mặt trong, ở đầu, hoặc sát mép |
|---|---|---|---|
| `cable_gland`, 65 lỗi | 58 | 3 | 4 |
| `dowel`, 77 lỗi | 52 | 18 | 7 |

Số lỗi sót đã công bố của `cable_gland` vì vậy chủ yếu nói về mặt trước. `dowel` có nhiều lỗi ở bên hông hơn, và cả 18 lỗi đó đều bị bắt.

## 7. Hai đầu

Trong 72 ảnh `dowel` và 56 ảnh `cable_gland`, không ảnh nào thấy cả hai đầu ở góc dưới 75°. Không đầu nào được nhìn ở góc dưới 60° trong mọi ảnh `dowel` và 79% số ảnh `cable_gland`. Muốn kiểm tra hai đầu thì cần camera riêng.

## 8. Điều chưa biết

- Bộ dữ liệu không cho biết ảnh nào chụp cùng một con, nên phải giả định là các mặt giống nhau. Chưa kiểm tra được con thật nào từ nhiều phía.
- Vết khuyết là giả lập, và mạng đã học lỗi giả, nên số của `cable_gland` có thể hơi đẹp hơn thực tế.
- Vết xước, vết lõm nông và màu sai ở bên hông chưa được thử.
