# Nhật ký thử nghiệm

[Về README](../README.vi.md) · [Kết quả chi tiết](results.vi.md)

Mức đạt được viết **trước** khi đo. Trượt thì ghi là trượt, không dời mức. Số ở đây là của lúc thử, nên có chỗ khác số đang dùng.

## Tóm tắt

| Thử gì | Mức đặt trước | Kết quả | |
|---|---|---|---|
| Đem sang sản phẩm thứ hai, giữ nguyên tham số | công bố dù ra sao | không đo được con tốt nào; sửa xong bắt 43/85 lỗi | sửa |
| Bỏ qua phần tự che khuất | lỗi giả bắt thêm ≥ 10 điểm % | thêm 11,6 điểm; bắt 50/85 lỗi | nhận |
| PatchCore (anomalib) trên ảnh màu | bắt ≥ 60% vết giả, cả hai loại | vết xước 58% | **bỏ** |
| Chạy mạng ngay trong C++ | lệch ≤ 0,001; thêm ≤ 0,3 giây một nhân | lệch 0,00001; 0,19 giây | nhận |
| Mạng chỉ học lỗi giả | ba điều kiện, tối đa hai lượt | trượt cả hai lượt vì sót vết xước | **bỏ** |
| Mạng học thêm lỗi thật | sót ≤ 11/87 | sót 2/87 | nhận |
| Dạy mạng quen ảnh kém | 12 kiểu ảnh: giữ oan ≤ 18/91 | nhiều nhất 11/91; sót 1/87 | nhận |
| Nhiều con một khung | điểm lệch ≤ 0,02 mm ở mốc 95% | `cable_gland` 0,015; `dowel` 0,027 | `dowel` **trượt** |
| Bảng tra điểm gần nhất | sáu `cable_gland` ≤ 2,0 giây | 4,53 xuống 1,67 giây | nhận |
| Cắt ảnh sát từng con | nhanh hơn ≥ 0,35 giây | nhanh hơn 0,43–0,63 giây | nhận |
| Khớp hình bằng 1/4 số điểm | ≤ 1,6 giây, có ảnh màu | 1,34 giây | nhận |
| Cho mạng nhìn vài lần rồi lấy trung bình | ít con đổi kết luận hơn | không giảm | **bỏ** |
| Dạy mạng về vết lõm | vết 0,5 mm bắt thêm ≥ 15 điểm % | thêm 4 điểm | **bỏ** |
| Bớt hàng phải xem lại, 10% xuống 5% | sót ≤ 2/87 và ≤ 3/104 | 1/87 và 3/104 | nhận |
| Trang xem 20 con một màn | nhanh gấp đôi xem từng con | 1,16 so với 1,25 giây mỗi con | **trượt** |
| Cần mấy góc chụp | ≥ 95% mặt ngoài đủ rõ | ba góc, trừ vết 3 mm trên `cable_gland` | đã đo |
| Phép chiếu 3D chính xác hơn | sáu điều kiện | trượt hai | **bỏ** |
| Vá điểm ảnh chết | giữ oan ≤ 6/91 | 38 xuống 3 | nhận |
| Biên dịch cho AVX2 | nhanh hơn ≥ 10% | 2,2% | không bật |

## Bài học chính

- **Vật cao tự che một phần của nó.** Máy từng tưởng phần bị che là thiếu, nên hàng tốt cũng bị điểm cao và lỗi nông lọt qua. So chiều cao tại đúng pixel thì phân biệt được.
- **Lỗi giả không đủ để dạy mạng.** Học lại là ra ngưỡng khác, từ 0,04 tới 0,73. Một hạt giống đạt cả hai lượt, nhưng chọn nó sau khi xem kết quả thì phép thử không còn ý nghĩa.
- **Mạng phải học cả ảnh kém.** Mạng đầu chỉ sót 2/87, nhưng ảnh hơi nhiễu là giữ oan cả 91/91 con tốt. Học thêm ảnh kém thì còn 9/91.
- **Kết quả quá đẹp thì phải nghi.** Lần đo vết lõm đầu tiên ra 88%, vì ảnh sạch và 152 lần thử thật ra chỉ có 19 vị trí. Đo lại giống sản xuất hơn thì còn 71% với vết 1 mm và 29% với vết 0,5 mm.
- **Không thấy thì học bao nhiêu cũng vậy.** Vết lõm nông gần như không hiện trên ảnh. Nên thử đổi đèn trước khi dạy thêm.
- **Chính xác hơn chưa chắc tốt hơn.** Phép chiếu mới lệch ít hơn hẳn, nhưng làm `dowel` sót thêm một lỗi và `cable_gland` trượt phép thử nhiều con một khung.
- **Đo tốc độ phải tính đủ và lặp lại.** Mạng 16 kênh lúc đầu đo 0,294 giây, nhìn như đạt mức 0,3. Tính đủ phần đọc ảnh thì lên 0,300–0,305, nên chọn mạng 12 kênh.

## Điều chưa chứng minh được

- **Sót thật dưới 1%.** Với 87 và 104 lỗi, tỉ lệ thật có thể tới khoảng 7%.
- **Bộ `test` đã được chấm nhiều lần**, và mức xem lại 5% được chọn sau khi so trên chính nó. Kết quả có thể hơi đẹp hơn thực tế.
- **Mạng giao đi không có số của riêng nó**, vì nó đã học mọi ảnh lỗi.
- **Chưa thử với** kiểu lỗi mới, máy quét, đèn và băng chuyền thật.

Bản đầy đủ với mọi bảng số còn trong lịch sử git:

```bash
git show 7f9ddd5:docs/thu-nghiem/anh-mau-va-nguoi-xem.md
```
