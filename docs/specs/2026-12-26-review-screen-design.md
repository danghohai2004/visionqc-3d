# Màn hình xem nhanh cho người kiểm tra — Thiết kế

Ngày: 2026-12-26 · Trạng thái: đã làm; trượt mức thời gian ở mục 6, xem [kết quả](../thu-nghiem/anh-mau-va-nguoi-xem.md)

## 1. Vì sao làm

Mỗi 1.000 con ốc siết cáp tốt có khoảng 50–70 con phải nhờ người xem. Với 100.000 con là 5.000–7.000 con, tức 7–10 giờ nếu mỗi con mất 5 giây
(5 giây là giả định, chưa đo). Hạ thêm số con bị giữ thì lỗi thật lọt nhiều hơn, nên cách còn lại là giúp người xem nhanh hơn.

Xem thử 20 chỗ nghi ngờ phóng to cạnh nhau thì 4 con tốt bị giữ nhầm nhìn ra ngay: trong vòng khoanh không có vết hỏng nào.

## 2. Làm gì, không làm gì

| Làm | Không làm |
|---|---|
| Một script đọc log CSV và ảnh màu, ghi ra **một file HTML** mở bằng trình duyệt, không cần mạng hay máy chủ | Chạy trực tiếp cùng dây chuyền |
| Mỗi màn hình 20 chỗ nghi ngờ, phóng to, có vòng khoanh | Sửa chương trình C++, mạng hay ngưỡng |
| Bấm vào con hỏng, con không bấm là tốt; lưu câu trả lời ra CSV | Tự dạy lại mạng từ câu trả lời |
| Đo thời gian và số lần sai khi người thật bấm | Tài khoản, phân quyền, cơ sở dữ liệu |

## 3. Người xem thấy gì

    ┌──────────────────────────────────────────────────┐
    │ Tap every defective part            screen 2 / 6 │
    ├─────────┬─────────┬─────────┬─────────┬──────────┤
    │  ( )    │  (o)    │  ( )    │  ( )    │  ( )     │
    │         │ DEFECT  │         │         │          │
    ├─────────┼─────────┼─────────┼─────────┼──────────┤
    │   ...   │   ...   │   ...   │   ...   │   ...    │
    ├─────────┴─────────┴─────────┴─────────┴──────────┤
    │ [ Back ]                    1 marked    [ Next ] │
    └──────────────────────────────────────────────────┘

- Bấm một ô thì ô đó viền đỏ, có chữ `DEFECT`; bấm lần nữa thì bỏ.
- `Back` để sửa màn trước. Màn cuối có nút lưu câu trả lời.
- Màn hình hẹp như điện thoại thì xếp ít cột hơn, vẫn 20 ô một màn.
- Chữ trên màn hình bằng tiếng Anh, giống `OK`, `REVIEW`, `NG` của chương trình.

## 4. Các cách đã cân nhắc

| Cách | Được | Mất | |
|---|---|---|---|
| **File HTML đứng riêng** | Mở ở đâu cũng được, dễ thử, dễ cho người khác xem | Không cập nhật liên tục; hợp với mỗi lần tối đa khoảng 1.000 con | chọn |
| Máy chủ web cập nhật liên tục | Gần với trạm thật hơn | Nhiều việc hơn, mà chưa có dây chuyền để nối vào | để sau |
| Cửa sổ trong chương trình C++ | Một chương trình duy nhất | Trạm phải có thư viện giao diện, khó thử trên điện thoại | bỏ |

Hai cách khác để bớt việc cho người cũng đã cân nhắc và chưa chọn: bỏ khoảng "hơi lệch hình dạng" ở `cable_gland` (giữ khoảng 2 thay vì 3 trên 91
mẫu tốt, nhưng mất lớp dự phòng cho lỗi mà bộ ảnh không có), và cho mạng tự loại hàng (khoảng 1% hàng tốt bị loại oan).

## 5. Quy tắc

- Chỉ con `REVIEW` được đưa lên. `NG` và `UNMEASURABLE` không cần người nhìn ở đây; trang chỉ ghi có bao nhiêu con.
- **Không bao giờ âm thầm bỏ một con:** thiếu ảnh màu hoặc log sai định dạng thì script dừng và báo lỗi.
- Một con có nhiều chỗ nghi ngờ thì mỗi chỗ một ô, xếp cạnh nhau; hai chỗ nằm chung một ô ảnh thì gộp. Chỉ cần một ô bị bấm là con đó hỏng.
- Con `REVIEW` mà log không có vị trí nào thì ô đó hiện cả con.
- Câu trả lời lưu: file, số thứ tự sản phẩm trong khung, `good` hoặc `defect`, thời gian của màn hình đó.

## 6. Thử thế nào cho giống thật

Ngoài dây chuyền, phần lớn con bị giữ là hàng tốt. Người xem dễ quen tay và bỏ qua con hỏng. Vì vậy phép thử phải có **khoảng 90% hàng tốt**, không phải
toàn lỗi:

- 120 con: 108 con tốt mà các mạng chấm chưa từng học, mỗi con lấy chỗ đáng ngờ nhất; và 12 lỗi thật vốn ra `REVIEW`, bốc ngẫu nhiên.
  Loại ra 20 con mà người thử đã xem đáp án.
- **Lượt 1:** 30 con, xem từng con một. Lượt này thay cho giả định 5 giây.
- **Lượt 2:** 90 con, 20 con một màn hình.
- Trước khi bấm có vài ví dụ con tốt và con hỏng, lấy từ 20 con đã xem.

| Mức đạt, chốt trước khi thử | |
|---|---|
| Thời gian mỗi con ở lượt 2 | không quá một nửa lượt 1 |
| Lỗi bị bỏ qua ở lượt 2 | 0 trên 9 |

Kết quả ra sao cũng ghi vào README. **Giới hạn biết trước:** chỉ một người thử, chỉ 9 lỗi ở lượt 2, và lượt 2 làm sau nên có lợi vì đã quen tay. Phần lớn
con tốt trong phép thử có điểm dưới ngưỡng, nên có thể dễ nhìn hơn con bị giữ thật. Vậy phép thử này cho biết màn hình có đáng dùng không, chưa cho
biết tỉ lệ sai ngoài nhà máy.

## 7. Phần để người làm quyết định

Kích thước ô ảnh, độ sáng khi hiển thị, cách đặt tên hàm. Dùng thư viện đã có, không cài thêm gì.
