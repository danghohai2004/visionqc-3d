# Giai đoạn 3: thử trên sản phẩm thứ hai

Số liệu chính thức nằm trong README; con số ở đây là của lúc xong giai đoạn 3. Tài liệu này giải thích lý do.

## Tóm tắt

Hai giai đoạn trước chỉ làm với một sản phẩm: con tắc kê nhựa. Câu hỏi của giai đoạn này
là: đem máy sang sản phẩm khác thì còn dùng được không? Câu trả lời thật là **một nửa**.
Với ốc siết cáp, máy tìm được mọi sản phẩm bị cong và phần lớn sản phẩm bị khuyết, nhưng
sót hầu hết lỗ thủng nhỏ và ren mòn: 43 trên 85 lỗi. Nó không loại nhầm sản phẩm tốt nào
trong 21 cái.

![Hai lỗi bên phải bị sót](../images/cable_gland.jpg)

*Ảnh phỏng theo MVTec 3D-AD, CC BY-NC-SA 4.0. Hàng dưới: càng sáng là càng lệch so với
hàng tốt.*

## Chuyện gì đã xảy ra

**Lần chạy đầu, không sửa gì: máy không đo được sản phẩm tốt nào.** Tắc kê nằm thấp trên
khay, còn ốc siết cáp cao gần 40 mm. Ba điều máy đang ngầm tin đều sai:

1. *"Mặt khay là mặt phẳng khớp nhất với mọi điểm."* Vật cao kéo mặt phẳng đó lệch lên,
   như một người nặng ngồi lệch làm nghiêng cái cân. Cách sửa: tìm mặt khay chỉ từ nửa số
   điểm gần mặt phẳng nhất.
2. *"Mảng trống lớn nghĩa là cảm biến bị che."* Khay màu tối nên mất điểm lấm tấm khắp
   nơi, các đốm chạm nhau và bị đếm thành một mảng. Cách sửa: bỏ qua đốm hẹp hơn 3 pixel.
3. *"Sản phẩm là một khối liền, và khay phẳng tới 2 mm."* Vật cao tự che khuất một phần
   của nó, nên nhìn từ trên bị tách rời; còn khay thì gợn cao hơn. Cách sửa: ba con số này
   đặt riêng cho từng sản phẩm.

## Câu hỏi thường gặp

**Vì sao công bố kết quả 43/85, trông có xấu không?**
Vì đó là kết quả. Con số tuyệt đối của tắc kê (104/104) một mình thì khó tin và cũng không
nói lên máy dùng được tới đâu. Có cả hai mới biết: máy hợp với lỗi làm đổi hình dạng rõ, và
không hợp với hư hại nông.

**Vì sao sót lỗ thủng và ren mòn?**
Bản thân các ốc tốt đã khác nhau khoảng 0,4 mm, nên máy phải đặt ngưỡng 0,54 mm để không
loại nhầm. Lỗ thủng và ren mòn chỉ lệch khoảng 0,3 mm, nằm dưới ngưỡng.

**Sao không hạ ngưỡng xuống?**
Đã xem: giữ lại 90% hàng tốt thay vì 95% thì vẫn sót 40 trên 85. Vấn đề không nằm ở ngưỡng.

**Vậy làm sao bắt được chúng?**
Mắt người thấy rõ trên ảnh màu, nên hướng hợp lý là dùng thêm ảnh màu. Một hướng khác là đặt
ngưỡng riêng cho từng vùng: ở ảnh "thread" phía trên, chỗ ren mòn có sáng lên một chút trong
vùng vốn rất tối. Lúc đó cả hai mới là ý tưởng; ảnh màu đã được thử ở [giai đoạn 4](giai-doan-4.md).

**Có chỉnh máy cho khớp với bài thi không?**
Không. Tôi tìm nguyên nhân và chọn con số chỉ trên ảnh `train` và `validation`, commit vào
git, rồi mới chấm bài thi. Sau khi thấy điểm thì không chỉnh nữa. Lịch sử git cho thấy thứ
tự đó.

**Có giả thuyết nào sai không?**
Có. Vài sản phẩm tốt bị điểm rất cao, tôi nghĩ máy xoay sai hướng vì vật gần tròn. Tôi thử 4
rồi 8 góc xuất phát thay vì 2: điểm không giảm. Nhìn ảnh mới thấy máy gom nhầm chỗ khay gợn
vào sản phẩm. Nếu sửa theo giả thuyết đầu thì máy chậm đi nhiều mà không tốt hơn.

**Sửa cho sản phẩm mới có làm hỏng sản phẩm cũ không?**
Không. Tắc kê vẫn cùng kết luận ở mọi mẫu. Hai bản Python và C++ cũng vẫn khớp nhau trên cả
711 mẫu.

**CI là gì, để làm gì?**
Mỗi lần đẩy code lên GitHub, một máy sạch sẽ tự build và chạy toàn bộ test, hỏng thì báo đỏ.
Tôi đã chạy đúng các bước đó trong một Ubuntu mới tinh, và thử làm hỏng code để chắc là nó báo
đỏ. Sau khi đẩy dự án lên GitHub, nó đã chạy thật và đạt.
