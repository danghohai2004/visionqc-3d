# Giai đoạn 4: vì sao máy bỏ sót lỗi trên ốc siết cáp

Máy bắt được 50 trên 85 lỗi của ốc siết cáp, trước đó là 43, và vẫn không loại nhầm cái nào
trong 21 cái tốt. Đổi lại, trên tắc kê máy sót 3 trên 104 lỗi và loại nhầm 1 trên 26 cái tốt,
trước đó là 0 và 0.

![Kết quả mới trên ốc siết cáp](../images/cable_gland.jpg)

*Ảnh phỏng theo MVTec 3D-AD, CC BY-NC-SA 4.0. Hàng dưới: càng sáng là càng lệch so với
hàng tốt. Lỗ nhỏ và chỗ ren mòn trong ảnh này vẫn bị sót.*

## Chuyện gì đã xảy ra

Máy hỏi hai câu: có chỗ nào **thừa** không, và có chỗ nào **thiếu** không.

Ốc cao nên tự che một phần của nó, giống như nhìn một cái ghế từ trên xuống thì không thấy
chân ghế. Mẫu tốt chụp ở góc khác có thể thấy phần đó. Máy cũ so hai cái rồi kết luận "thiếu
chân ghế". Vì vậy ốc tốt cũng bị điểm xấu, ngưỡng phải nâng lên, và lỗi nông lọt qua.

**Cách sửa:** nếu máy đo thấy một bề mặt nằm *cao hơn* chỗ đang tìm, thì chỗ đó bị che, không
phải thiếu. Còn chỗ cảm biến không trả về gì thì vẫn tính là thiếu, vì lỗ thủng thật cũng có
thể trông như vậy.

## Câu hỏi hay gặp

**Vì sao tắc kê kém đi?**
Hai trong ba lỗi mới bị sót là vết bẩn nhô lên. Vết bẩn che bề mặt bên dưới, và máy cũ đếm
phần bị che đó là "thiếu", nên vô tình có thêm một dấu hiệu. Máy mới bỏ dấu hiệu đó.

**Sao không giữ cách cũ cho tắc kê?**
Quy tắc nhận hay bỏ đã viết trước, và quyết định dùng chung đã commit trước khi chấm bài thi.
Nếu xem điểm thi rồi mới chọn cách có lợi cho từng sản phẩm thì điểm thi không còn ý nghĩa.
Trên lỗi giả, tắc kê tăng từ 79% lên 90%, nên lúc quyết định không có lý do để tách riêng.

**Có giả thuyết nào sai không?**
Có hai. Tôi nghĩ nhiễu đến từ cách đo khoảng cách tới điểm gần nhất; đổi sang đo tới mặt phẳng
thì gần như không khác. Tôi cũng định bỏ qua mọi chỗ trống; thử với lỗi giả "mất điểm" thì máy
gần như mù với lỗ thủng, nên phải giữ lại phần đó.

**Con số có đáng tin không?**
Phép thử lúc viết kế hoạch cho mức tăng 20 điểm, đo lại trên mẫu chưa dùng chỉ còn gần 12.
Chọn cách tốt nhất trong nhiều cách trên ít mẫu thì luôn bị lạc quan như vậy. Ngoài ra bài thi
của ốc siết cáp đã chấm hai lần, nên lần sau kém khách quan hơn lần đầu.

**Vì sao vẫn sót ren mòn và lỗ thủng nhỏ?**
Chúng quá nông so với chênh lệch giữa các ốc tốt. Mắt người thấy rõ trên ảnh màu, nên tôi đã thử
ảnh màu.

**Thử ảnh màu ra sao?**
Cho máy xem 47 ốc tốt, rồi tìm chỗ nào trên ốc mới trông không giống ốc nào đã xem. Trên vết giả,
máy bắt được 75% vết sẫm nhưng chỉ 58% vết xước, trong khi mức đặt trước là 60% cho cả hai. Ghép
với phần 3D thì mỗi bên phải nới ngưỡng để không loại nhầm nhiều hơn, nên phần 3D bắt lỗi kém đi
khoảng 5 điểm. Vì vậy chưa đưa vào.

**Vì sao chưa đạt?**
Một phần vì chữ và logo dập nổi trên ốc tốt cũng bị coi là lạ: 47 ốc chưa đủ để máy thấy chữ đó ở
mọi góc. Cho máy xem nhiều ốc tốt hơn có thể giúp, nhưng chưa thử.
