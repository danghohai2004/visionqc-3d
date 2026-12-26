# Giai đoạn 5: cho máy nhìn ảnh màu, và cho người xem ca khó

Trước giai đoạn này, máy để lọt 35 trên 87 lỗi của ốc siết cáp. Giờ còn 1 hoặc 2 trên 87, tùy ảnh rõ hay kém. Đổi lại, cứ
100 con tốt thì có khoảng 5 tới 7 con phải nhờ người nhìn lại.

![Kết quả mới trên ốc siết cáp](../images/cable_gland.jpg)

*Ảnh phỏng theo MVTec 3D-AD, CC BY-NC-SA 4.0. Vòng đỏ: hình dạng sai. Vòng vàng: bề mặt đáng ngờ.*

## Hai thay đổi

**1. Máy được phép nói "tôi không chắc".** Trước đây máy chỉ có hai câu trả lời: đạt hoặc loại. Ca nằm giữa
thì kiểu gì cũng có lúc sai. Giờ ca đó được chuyển cho người, kèm ảnh khoanh sẵn chỗ cần nhìn.

**2. Máy có thêm một đôi mắt.** Phép đo hình dạng giống như sờ bằng tay: cong, gãy thì thấy ngay, còn một lỗ nhỏ
hay chỗ ren sờn thì khó. Nhìn ảnh màu lại thấy liền. Vì vậy có thêm một mạng nhỏ nhìn ảnh màu cùng bản đồ
lệch. Mạng này chỉ được gọi người tới xem, không được tự loại hàng.

## Câu hỏi thường gặp

**Mạng học từ đâu?**
Từ hàng tốt, lỗi vẽ thêm bằng máy tính, và lỗi thật. Lúc đầu chỉ dùng lỗi vẽ thêm, và không đạt: học ba lần thì
ra ba kết quả khác nhau. Lần sau có thêm lỗi thật, và lấy trung bình của ba mạng, thì đạt.

**Cho máy học lỗi thật rồi chấm trên lỗi thật thì có gian lận không?**
Có, nếu chấm đúng những ảnh đã học. Nên ảnh lỗi được chia đôi: mạng học nửa này chỉ được chấm nửa kia. Ảnh nghi
là chụp cùng một con được xếp về cùng một nửa. Mức đạt luôn viết trước khi chấm.

**Vì sao phải chấm hai lần?**
Mạng đầu tiên sót 2 trên 87, nhưng chỉ cần ảnh hơi nhiễu là nó giữ lại mọi con tốt. Máy ảnh thật lúc nào cũng có nhiễu,
nên tôi cho mạng học thêm ảnh bị làm xấu đi: mờ, nhiễu, nén, ngả màu. Mạng mới sót 1 trên 87 và chịu được các ảnh
đó, chỉ còn hỏng khi máy ảnh có nhiều pixel chết. Chấm hai lần trên cùng ảnh thì bằng chứng yếu hơn một lần, nên cả hai kết quả đều được ghi lại.

**Vậy con số 1/87 có chắc không?**
Chưa chắc lắm. Chỉ có 87 lỗi, nên tỉ lệ sót thật có thể tới 7%. Lỗi trong bộ ảnh cũng do người tạo ra và khá giống
nhau. Kiểu hư hại khác thì chưa thử.

**Con còn sót trông thế nào?**
Một vết cắt nông sát chân ren, màu gần giống nhựa xung quanh. Một vết cắt khác thì vừa đủ điểm để bị giữ lại, nhưng ảnh
kém đi một chút là lọt.

**Sao tắc kê không dùng mạng?**
Đo hình dạng đã bắt được 101 trên 104 lỗi, nên tôi để dành công cho ốc siết cáp. Mạng cho tắc kê chưa được thử.

**Có chậm đi không?**
Sáu con ốc trong một khung mất khoảng 1,3 tới 1,4 giây khi có ảnh màu, 0,9 giây khi không có. Bản có ảnh màu đầu tiên mất 2,5 giây.
Nhanh hơn nhờ hai việc. Một là chỉ cho mạng nhìn ô ảnh sát từng con, bỏ phần khay đen xung quanh. Hai là lúc xoay sản phẩm cho
trùng với mẫu thì chỉ dùng một phần tư số điểm; lúc đo vẫn dùng đủ điểm. Các bản đầu tiên thì riêng phần đo hình dạng đã mất
6 giây. Phần lớn thời gian là đi tìm điểm gần nhất trên mẫu, nên chương trình giờ tính sẵn một bảng tra thay vì tìm lại từng lần.

**Nhanh hơn thì có kém đi chỗ nào không?**
Có ảnh màu thì không: vẫn sót 1 trên 87. Chỉ đo hình dạng thì kém đi một chút: sót 32 thay vì 30, vì ngưỡng tính lại từ hàng tốt
cao hơn trước một chút. Sau khi giảm số hàng phải xem lại thì sót 34. Bản dùng cho ốc siết cáp luôn có ảnh màu.

**Sao không để người xem ít hơn nữa?**
Trước đây máy giữ lại khoảng 10% hàng tốt cho người xem. Giờ là 5%, mà số lỗi thật bị sót trên bộ ảnh không tăng. Giảm tiếp xuống 2%
thì ốc siết cáp sót 4 thay vì 1, tắc kê sót 6 thay vì 3. Mức 3% trông vẫn ổn, nhưng nằm sát chỗ sót tăng vọt nên tôi không chọn. Có một chỗ
yếu cần nói: tôi so các mức trên chính bộ ảnh thi, nên hàng mới có thể cho kết quả kém hơn một chút.

**Người xem lại có mất nhiều thời gian không?**
Tôi làm một trang phóng to và khoanh sẵn chỗ nghi ngờ, người xem chỉ bấm vào con hỏng. Thử một lần trên 120 con thì mỗi con mất khoảng 1,2 giây,
không bỏ qua lỗi nào trong 12 lỗi. Tôi tưởng xếp 20 con một màn sẽ nhanh gấp đôi so với xem từng con, nhưng không phải: 1,16 so với 1,25 giây.
Sáu con tốt bị bấm là hỏng, bốn con trong đó có đốm nhỏ hoặc mép xơ thật. Vậy trước khi giao cho người xem, phải thống nhất thế nào vẫn là tốt.

**Vết lõm nhỏ thì sao?**
Đây là điểm yếu nhất. Bộ ảnh thi không có vết lõm nào, nên tôi phải giả lập: sáu con một khung, ảnh hơi kém, vết trơn ở vị trí ngẫu
nhiên. Vết sâu 1 mm thì bắt được 5 tới 7 trên 10 tùy kiểu đèn, chỉ đo hình dạng thì 2 trên 10. Vết sâu 0,5 mm chỉ còn 1 tới 4 trên 10. Lần thử đầu, với ảnh
sạch và vết rõ hơn, ra tới 9 trên 10; con số đó quá đẹp nên tôi làm lại cho giống sản xuất hơn.

Tôi thử dạy thêm cho mạng về vết lõm, nhưng chỉ bắt thêm được 4 trên 100 nên không dùng. Lý do: vết nông gần như không hiện trên ảnh,
mà không thấy thì học bao nhiêu cũng vậy. Ở nhà máy, nên thử đổi đèn trước, ví dụ chiếu xiên thấp để vết lõm đổ bóng.

**Có chuyện gì bất ngờ không?**
Khi ghép thử sáu con vào một khung, mạng giữ lại gần hết hàng tốt. Lỗi nằm ở công cụ ghép ảnh: nó làm mép vật
bị răng cưa, và mạng tưởng đó là hư hại. Lúc đó tôi chỉ sửa công cụ, chưa thử các kiểu ảnh xấu khác. Đáng ra phải thử
ngay: sau này mới biết nhiễu và ảnh nén cũng làm mạng hỏng. Bài học: thấy một kiểu ảnh lạ làm mạng sai thì thử luôn cả họ.

**Ngưỡng 0,31 hay 0,35 mm mà kết quả khác nhiều vậy?**
Đúng. Chỉ đo hình dạng thì có mười lỗi nằm gọn giữa hai mức đó, nên lúc sót 24, lúc sót 34. Đây là dấu hiệu cho thấy
riêng phép đo hình dạng không đủ cho sản phẩm này.
