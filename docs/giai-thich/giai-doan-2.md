# Giai đoạn 2: giải thích để tự trình bày được

Số liệu chính thức nằm trong README; con số ở đây là của lúc xong giai đoạn 2. Tài liệu này giải thích lý do.

## Tóm tắt trong 30 giây

Giai đoạn 1 chứng minh cách đo hoạt động, bằng Python. Giai đoạn 2 biến nó thành một
chương trình chạy độc lập, viết bằng C++: đưa file 3D vào, nhận về OK, NG hoặc "không
đo được" kèm vị trí lỗi. Máy kiểm hàng không cần cài Python hay Open3D. Tôi đối chiếu
hai bản trên 404 sản phẩm: cùng kết luận, điểm lệch tối đa 0,0001 mm.

## Mỗi bên làm gì

- **C++**: đo và kết luận. Đây là phần chạy ở nhà máy.
- **Python**: chọn ngưỡng, tạo lỗi giả, tính tỉ lệ sót. Đây là phần chạy trong phòng
  thí nghiệm, và nó gọi chính chương trình C++ để đo. Nhờ vậy số liệu công bố là số
  liệu của đúng chương trình sẽ đem dùng.

## Câu hỏi hay gặp

**Vì sao viết lại bằng C++, có phải vì Python chậm?**
Lý do chính là triển khai: một file chạy cùng vài thư viện hệ thống dễ đặt lên máy
trong xưởng hơn cả môi trường Python. Về tốc độ, trên một nhân nó nhanh hơn 1,6 lần
(0,87 so với 1,43 giây), trên mọi nhân nhanh hơn 3,5 lần (0,21 so với 0,73 giây). Trên
một nhân không chênh nhiều vì phần nặng của bản Python vốn là C++ bên trong Open3D.

**Làm sao biết bản C++ đúng?**
Test riêng từng phần, rồi chạy cả hai bản trên cùng dữ liệu và so từng mẫu. Tiêu chí
đặt ra trước khi viết code: cùng kết luận ở mọi mẫu cách ngưỡng hơn 0,05 mm.

**Có lúc nào hai bản không khớp không?**
Có, lần đối chiếu đầu tiên trượt: hai mẫu khác kết luận, một mẫu lệch 0,43 mm. Tôi so
từng bước trung gian và thấy trục dài của sản phẩm bị lật ngược. Thư viện toán của
Python tự chọn chiều cho trục, và tôi đã đoán sai quy tắc đó từ 8 mẫu. Kiểm tra trên
cả 452 mẫu thì tìm ra quy tắc đúng; tôi viết test tái hiện rồi mới sửa.

**Chỉ lật trục mà điểm đổi tới 0,43 mm, vậy phép đo có đáng tin không?**
Đó là một điểm yếu có thật của bản dùng 7 mẫu. Trục lật làm lưới giảm điểm dịch đi, nên
máy chọn 7 mẫu tham chiếu khác. Với `cut/018`, điểm đổi từ 0,85 xuống 0,46 mm, tức là
từ bắt được thành bỏ sót.

Tôi đo lại bằng cách xoay 80 sản phẩm tốt đúng 180°. Với 7 mẫu, điểm đổi tối đa 0,17 mm;
với 20 mẫu còn 0,06 mm, nên tôi chuyển sang 20. Ngưỡng cũng thấp đi theo, nên những sản
phẩm nằm sát ngưỡng vẫn có thể đổi kết luận: 4 trên 80 sản phẩm, không ít hơn bản cũ (3
trên 80). Nói cách khác, máy bắt lỗi nhỏ tốt hơn, còn vùng "sát ngưỡng" thì vẫn còn đó.

**Vì sao ban đầu C++ lại chậm hơn Python?**
Bản đầu tìm điểm gần nhất qua thư viện PCL, hỏi từng điểm một. Mỗi lần hỏi có chi phí
khởi động, mà mỗi sản phẩm cần hàng triệu lần hỏi. Tôi chuyển sang gọi thẳng FLANN, thư viện
nằm bên trong PCL, và hỏi cả loạt: nhanh hơn 3–7 lần ở bước này.

**Chương trình xử lý thế nào khi có sự cố?**
Nguyên tắc: không chắc thì không báo OK.
- File hỏng hoặc sai kiểu: báo lỗi, mã 3, vẫn ghi vào log.
- Chưa có ngưỡng, hoặc ngưỡng là chữ, số âm, NaN: từ chối chạy. NaN nguy hiểm nhất,
  vì mọi phép so sánh với NaN đều sai, nên hàng lỗi nào cũng sẽ thành OK.
- File mô hình bị cắt cụt: từ chối.
- Ảnh mẫu tốt bị thủng hoặc có vật lạ: không nhận làm mẫu tham chiếu.

**Kết quả có ổn định không?**
Có. Cùng một file luôn cho cùng con số, dù chạy 1 hay 8 luồng; có test kiểm tra.
