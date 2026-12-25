# Đo nhanh hơn, và học từ lỗi thật — Thiết kế

Ngày: 2026-12-25 · Trạng thái: đã làm xong, đạt mọi mức ở mục 2

Tiếp nối [thiết kế ảnh màu và người xem](2026-12-25-human-review-colour-design.md). Mọi số đo dẫn ở đây nằm
trong [bản ghi thử nghiệm](../thu-nghiem/anh-mau-va-nguoi-xem.md).

## 1. Vì sao làm

- **Chậm:** 6 `cable_gland` trong một khung mất 4,8 giây trên laptop 8 nhân.
- **Sót nhiều:** `cable_gland` mới bắt được 50/85 lỗi thật. Trong 35 lỗi sót, 16 là lỗ thủng và 14 là hỏng
  ren. Mạng chỉ học từ lỗi giả đã trượt cổng hai lần, vì kết quả thay đổi theo từng lần huấn luyện.

`dowel` bắt được 101/104, nên chỉ cần phần tăng tốc.

## 2. Mức cần đạt (đề xuất)

| | Hiện tại | Cần đạt |
|---|---|---|
| 6 `cable_gland`, chỉ đo hình dạng | 4,8 giây | ≤ 2 giây |
| 6 `cable_gland`, có cả mạng | | ≤ 3 giây |
| 6 `dowel` | 1,4 giây | ≤ 1 giây |
| `cable_gland`: lỗi thật ra `OK` | 35/85 (một ngưỡng) | ≤ 11/87 |
| `cable_gland`: hàng tốt không ra `OK` | 0/21 (một ngưỡng) | ≤ 5/21 |

Thời gian đo trên laptop đang dùng, mọi nhân, không tính nạp mô hình. 87 gồm cả 2 mẫu lỗi máy từ chối đo;
chúng không ra `OK` nên không tính là sót.

Hai số cuối ở cột "Hiện tại" là của bản chỉ có ngưỡng `NG`. Với mức "cần người xem" đã làm, bản chỉ đo hình
dạng ước tính còn sót khoảng 23/85. Đó mới là mốc để so với 11/87.

**Mục tiêu sót dưới 1% vẫn chưa đạt được với `cable_gland`.** Sót 11/87 là khoảng 13%. Ngay cả khi không
sót lỗi nào trong 87 mẫu thì cũng chỉ kết luận được là tỉ lệ sót dưới khoảng 3,5%.

## 3. Phạm vi

| Làm | Không làm |
|---|---|
| Bảng tra điểm gần nhất; gom cụm chạy nhiều nhân | Card đồ họa ở trạm kiểm tra |
| Dạy mạng cho `cable_gland` bằng cả lỗi thật | Mạng cho `dowel` |
| Lấy lại ngưỡng của cả hai sản phẩm | Để mạng tự loại hàng: mạng chỉ được nhờ người xem |
| | Công bố phần nhiều sản phẩm trong một khung (`dowel` chưa qua cổng) |

## 4. Các cách đã cân nhắc

**Tốc độ**

| Cách | Được | Mất |
|---|---|---|
| **Bảng tra (chọn)** | 6 ốc: 5,2 → 2,3 giây ở bản nháp; không cần phần cứng mới | Điểm lệch tới 0,045 mm, phải lấy lại ngưỡng; thêm 0,16 GB bộ nhớ |
| Chạy trên card đồ họa | Có thể nhanh hơn nữa | Trạm phải có card; thêm một bộ code riêng để bảo trì |
| Bớt mẫu tham chiếu | Dễ làm | Đã đo trước đây: ít mẫu hơn thì điểm kém ổn định khi xoay sản phẩm |

**Độ chính xác**

| Cách | Được | Mất |
|---|---|---|
| **Học thêm từ lỗi thật (chọn)** | Mạng thấy đúng kiểu lỗ thủng và hỏng ren cần bắt; giống cách nhà máy làm khi đã gom được hàng hỏng | Không so ngang được với các bài báo chỉ dùng mẫu tốt; mỗi nửa chỉ có khoảng 43 lỗi |
| Lỗi giả giống thật hơn | Giữ được cách đánh giá cũ | Hai lần trượt cổng; người vẽ lỗi giả phải đoán lỗi thật |
| Bỏ `cable_gland` | Không tốn công | Không trả lời được câu hỏi sản phẩm khó thì làm sao |

## 5. Phần A — Đo nhanh hơn

**Bảng tra.** Lúc nạp mô hình, mỗi mẫu tham chiếu có một lưới ô 0,5 mm (mật độ mịn) và một lưới ô 1 mm (mật độ
thô), phủ hết vùng có thể ghép cặp. Mỗi ô nhớ chỉ số điểm gần tâm ô nhất. Các vòng khớp chỉ tra bảng. Sai lệch
cuối cùng, tức con số so với ngưỡng, vẫn tính bằng phép tìm chính xác.

Chọn ô 0,5 mm vì ô 0,25 mm cần 1,3 GB bộ nhớ và nạp mất 14 giây. File mô hình không lớn thêm vì bảng được dựng
lúc nạp; mỗi lần gọi chương trình chậm thêm khoảng 2 giây với `cable_gland`.

**Gom cụm.** Bước này mất 1,1 giây với 6 ốc và chỉ dùng một nhân. Cho chạy nhiều nhân, kết quả phải giống
hệt bản cũ.

**Điều kiện nhận (chốt trước khi đo).** Đo trên mẫu `train` không làm tham chiếu, so với bản hiện tại, mỗi
bản dùng ngưỡng lấy theo cùng một quy tắc:

1. Đạt mức thời gian ở mục 2.
2. Tỉ lệ lỗi giả không ra `OK`, trung bình mọi loại, giảm không quá 2 điểm phần trăm ở mỗi sản phẩm.
3. Tỉ lệ mẫu tốt không ra `OK` tăng không quá 2 điểm phần trăm.
4. Bốn sự cố đầu vào vẫn 100% `UNMEASURABLE`.

Đạt 2–4 mà trượt 1 thì vẫn nhận nếu nhanh hơn ít nhất 30%, và công bố đúng số đo được. Trượt 2, 3 hoặc 4 thì
giữ bản hiện tại. Bản Python phải làm theo cùng cách đo để còn đối chiếu được.

## 6. Phần B — Học từ lỗi thật

**Chia dữ liệu.** 87 ảnh lỗi thật của `cable_gland` được chia hai nửa theo từng loại lỗi. Mạng học nửa này thì
chấm nửa kia, rồi đổi vai. Nhờ vậy mỗi lỗi được chấm đúng một lần, bởi mạng chưa từng thấy nó.

- **Chia theo khối số thứ tự liền nhau, không chia xen kẽ.** Hai ảnh liền nhau có thể chụp cùng một con hỏng
  ở hai tư thế. Nếu chúng rơi vào hai nửa thì mạng chỉ cần nhớ mặt, và kết quả đẹp giả.
- Trước khi huấn luyện, xem toàn bộ ảnh lỗi để tìm con bị chụp nhiều lần. Có thì xếp hết vào một nửa.
- 21 ảnh tốt của `test` không bao giờ dùng để học hay lấy ngưỡng.

**Ảnh để học.** Giữ mạng, cỡ mạng, cách cắt ảnh và số bước (16.000) đã chọn trước. Một phần tư số ảnh không có
lỗi. Phần còn lại: một nửa lấy từ lỗi thật kèm vùng lỗi đã đánh dấu sẵn, một nửa là lỗi giả, giờ gồm cả vết sần
và vết xước, vì cổng không còn dùng chúng.

**Ba mạng, lấy trung bình.** Mỗi nửa huấn luyện ba mạng với hạt giống 0, 1, 2; xác suất của từng pixel là trung
bình của ba mạng. Lần trước một mạng nghi oan vài mẫu tốt với điểm gần tuyệt đối, còn hai mạng kia thì không.
Cách này cũng bỏ hẳn việc chọn hạt giống. Tốn thêm khoảng 0,1 giây mỗi sản phẩm với 8 luồng.

**Ngưỡng** lấy từ 91 mẫu tốt: 68 mẫu chỉnh cũ và 23 mẫu `validation` (đã được xem hai lần, nên không còn dùng
để kiểm tra được nữa). Quy tắc như cũ: 10% mẫu tốt không ra `OK`, chia chung cho hai loại điểm.

**Cổng, chạy một lần.** Đưa mạng vào chương trình khi đạt cả ba:

1. Không quá 11/87 lỗi thật ra `OK`, gộp cả hai nửa.
2. Không quá 5/21 mẫu tốt bị giữ lại, lấy trung bình của hai nửa. Nếu tỉ lệ thật là 10% thì khả năng trượt oan
   khoảng 1%.
3. Cong và cụt: mỗi loại sót không nhiều hơn bản chỉ đo hình dạng.

Báo cáo ghi kèm bản chỉ đo hình dạng trên cùng các ảnh, từng loại lỗi, cận trên 95%, và số bắt được chỉ tính
trên phần mạng thêm vào. Không đạt thì `cable_gland` dùng bản chỉ đo hình dạng, README ghi là chưa đủ để dùng ở
trạm. **Không chạy lần hai:** mọi ảnh lỗi đều đã dùng.
(Sau này đã chạy lần hai, vì mạng đầu hỏng khi ảnh có nhiễu; lý do và cả hai kết quả ở mục 11 của bản ghi thử nghiệm.)

**Mạng giao đi.** Nếu đạt, huấn luyện lại ba mạng với cả 87 lỗi. Con số công bố vẫn là của hai nửa, vì mạng
giao đi không còn lỗi nào chưa thấy để chấm.

## 7. Thứ tự

1. Phần A trước, vì đổi cách đo thì bản đồ sai lệch cho mạng học cũng đổi.
2. Lấy lại ngưỡng, tạo lại dữ liệu huấn luyện.
3. Phần B, rồi cổng. Sáu lần huấn luyện, mỗi lần khoảng 18 phút.
4. Đạt cổng thì đưa mạng vào C++ theo Task 10–11 của kế hoạch cũ.
5. Chạy `test` của `dowel` một lần, viết tài liệu, mở pull request vào `develop`.

## 8. Rủi ro và giới hạn

- **Có thể vẫn không đạt.** 43 lỗi cho mỗi nửa là ít, và hỏng ren rất khó thấy. Không có số nào đảm bảo trước.
- **Vài ảnh lỗi đã được xem** khi thiết kế các bản trước, và điểm hình dạng của `test` đã chấm hai lần. Vì vậy
  kết quả là bằng chứng yếu hơn một bộ ảnh hoàn toàn mới. README phải ghi rõ.
- **Chỉ bắt được kiểu lỗi đã gặp.** Kiểu lỗi mới vẫn phải dựa vào phép đo hình dạng và lỗi giả.
- **Đổi cách đánh giá:** các bài báo dùng bộ ảnh này chỉ học từ mẫu tốt. Kết quả có học lỗi thật để ở bảng riêng,
  không đặt cạnh số của họ.
- Trọng số mạng không đưa vào repo, vì giấy phép của bộ ảnh.

## 9. Để người làm tự quyết

Cách lưu bảng trong bộ nhớ, cách chia việc khi gom cụm, tên hàm và tham số, cách xếp ảnh lỗi vào lượt học.
