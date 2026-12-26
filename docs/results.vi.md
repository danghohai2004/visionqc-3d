# Kết quả chi tiết

[Về README](../README.vi.md) · [English](results.md)

Mọi thứ đã đo, kể cả những gì không đạt. Ghi chép lúc làm nằm trong [thu-nghiem](thu-nghiem/).

## Kết quả chính và cách đọc

Đo trên ảnh `test` của MVTec 3D-AD. Lỗi bị tính là sót khi ra `OK`, vì sau đó không ai nhìn lại nữa.

| Sản phẩm | Dùng | Lỗi bị sót | Hàng tốt phải xem lại | Hàng tốt bị loại |
|---|---|---|---|---|
| `dowel` (tắc kê) | Hình dạng | **3/104** | 1/26 | 0/26 |
| `cable_gland` (ốc siết cáp) | Hình dạng | 34/87 | 0/21 | 0/21 |
| `cable_gland` | Hình dạng và ảnh màu | **1/87**, có thể thành 2 khi ảnh hơi kém đi | 0–2/21 | 0/21 |

Đọc các số này cần dè dặt:

- **Ít mẫu.** Với độ tin cậy 95%, tỉ lệ sót thật dưới 7,3% (`dowel`) và dưới 7,1% (`cable_gland` có ảnh màu, tính là sót 2). Chưa chứng minh được là dưới 1%.
- **Kết quả có ảnh màu là chấm chéo.** Ảnh lỗi được chia đôi. Mạng học nửa này thì chấm nửa kia, theo mức đạt đã viết trước. Một nửa giữ lại 2 con tốt, nửa kia không giữ con nào.
- **Không so được với các bài báo về bộ dữ liệu này**, vì họ chỉ học từ hàng tốt.
- **Đây là lần chấm thứ hai trên cùng ảnh lỗi.** Mạng đầu tiên sót 2 và giữ lại 4 và 2 con tốt, nhưng hỏng khi ảnh có nhiễu (xem bên dưới), nên phải học lại và chấm lại. Hơn kém một lỗi trên 87 là may rủi, không phải tiến bộ. Chính các mạng đó được chấm thêm vài lần, để biết các bản chạy nhanh hơn có kém đi không và để chọn mức xem lại bên dưới.
- **Mạng giao đi không có số của riêng nó.** Nó đã học mọi ảnh lỗi, nên không còn ảnh nào để chấm.
- **Bộ ảnh `test` đã được chấm nhiều lần** trong lúc phát triển, nên không còn hoàn toàn khách quan. Có một thông số được chọn sau khi so kết quả trên đó: bao nhiêu hàng tốt được chuyển cho người. Vì vậy hàng mới có thể cho kết quả kém hơn một chút.
- **Bao nhiêu hàng tốt phải xem lại là một lựa chọn.** Ngưỡng giữ lại không quá 5% số hàng tốt dùng để đặt nó; trước đây là 10%. Trên bộ ảnh thi, hai mức sót số lỗi như nhau, nhưng ở mức 2% thì sót tăng lên 4/87 và 6/104. Ngưỡng dựa trên chưa tới 100 mẫu tốt mỗi sản phẩm. Bốc lại ngẫu nhiên nhóm mẫu đó 1.000 lần thì sót trung bình 1,5 trên 87 và 3,3 trên 104, và không quá 4 trong 95% số lần. Khoảng 7% số `cable_gland` không được bốc vào nhóm thì bị giữ lại.

## `cable_gland`: từ không đo được tới sót 1–2

![Sáu ốc siết cáp: một con đạt, con cong và con khuyết bị loại, lỗ nhỏ và ren mòn được chuyển cho người xem, một vết cắt nông bị sót](images/cable_gland.jpg)

*Hàng trên: ảnh cho người xem. Vòng đỏ: lệch hình dạng. Vòng vàng: mạng thấy hư hại trên bề mặt. Hàng dưới: bề mặt lệch bao nhiêu so với hàng tốt. Lỗ nhỏ và ren mòn gần như không hiện ở hàng dưới, nên sản phẩm này cần ảnh màu. Con cuối có vết cắt nông sát chân ren mà cả hai cách đều sót. Các mạng dùng cho ảnh này chưa từng thấy những con này. Ảnh phỏng theo [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

| Bước | Lỗi bị sót, trên 87 |
|---|---|
| Giữ nguyên tham số của `dowel` | Không đo được con tốt nào |
| Đặt giới hạn đầu vào riêng cho sản phẩm này | 42 |
| Bề mặt bị che khuất không còn bị tính là thiếu vật liệu | 35 |
| Ca gần ngưỡng được chuyển cho người thay vì cho qua | 30 |
| Thêm mạng nhỏ nhìn ảnh màu và bản đồ lệch | 2 |
| Cho mạng đó học thêm ảnh xấu | 1 |
| Khớp hình nhanh hơn, vẫn các mạng đó | 1 |
| Giảm một nửa số hàng tốt phải xem lại, vẫn các mạng đó | 1 |

Riêng phép đo hình dạng khó đi xa hơn nữa. Các con tốt vốn đã lệch nhau tới 0,3 mm, và phần lớn lỗ thủng, ren mòn lệch ít hơn mức đó. Trên ảnh màu thì nhìn thấy dễ dàng.

| Loại lỗi | Sót khi chỉ đo hình dạng | Sót khi có ảnh màu |
|---|---|---|
| Cong | 0/21 | 0/21 |
| Khuyết | 4/22 | 1/22 |
| Thủng | 16/22 | 0/22 |
| Hỏng ren | 14/22 | 0/22 |

Hai cột dùng ngưỡng hơi khác nhau (0,351 mm, và 0,373 hoặc 0,384 mm cộng với mạng). Khi lấy ngưỡng từ cùng một nhóm hàng tốt thì bản chỉ đo hình dạng sót 34, bản có mạng sót 1. Có tám lỗi nằm giữa 0,316 và 0,351 mm, nên kết quả đo hình dạng rất nhạy với ngưỡng.

**Khi ảnh màu kém đi.** Mạng đầu tiên giữ lại gần hết hàng tốt chỉ vì ảnh có chút nhiễu hoặc bị nén, nên khó dùng được với máy ảnh thật. Mạng được học lại, với một nửa số ảnh học bị làm xấu ngẫu nhiên. Số con tốt bị giữ lại, trên 91 con không dùng để học:

| Ảnh màu (làm xấu bằng phần mềm) | Mạng đầu tiên, mức 10% | Mạng hiện tại, mức 10% | Mạng hiện tại, mức 5% (đang dùng) |
|---|---|---|---|
| Ảnh gốc | 8 | 9 | 3 |
| Nhiễu, JPEG 90, làm nét, mép răng cưa | 91, 44, 33, 90 | 9, 9, 12, 9 | 3, 6, 4, 4 |
| Tám thay đổi nhẹ khác, như ánh sáng, độ mờ, độ phân giải | 6–12 | 7–10 | 3–6 |
| Nhiễu mạnh, JPEG 70 | 91, 74 | 7, 8 | 3, 4 |
| 0,2% điểm ảnh chết | 91 | 54 | **38** |

Điểm ảnh chết vẫn làm mạng hỏng, nên phải sửa trước khi đưa ảnh vào chương trình. Một vết cắt chỉ vừa đủ điểm để bị giữ lại trên ảnh gốc thì bị sót ở 13 trong 17 kiểu ảnh kém, và một con mòn ren bị sót ở 3 kiểu.

**Những cách đã thử và bỏ,** vì không đạt mức đặt trước: PatchCore (anomalib) trên ảnh màu; và một mạng chỉ học từ lỗi giả, trượt cả hai lượt vì kết quả thay đổi quá nhiều giữa các lần huấn luyện. Chi tiết trong [bản ghi thử nghiệm](thu-nghiem/anh-mau-va-nguoi-xem.md).

## `dowel`

![Năm tắc kê: một con đạt, ba con lỗi bị loại, một vết bẩn nhỏ được chuyển cho người xem](images/dowel.jpg)

Trong 104 lỗi, 95 bị loại, 6 chuyển cho người xem và 3 bị sót: một con cong và hai con dính vết bẩn nhỏ. Muốn bắt cả ba thì phải giữ lại 30% hàng tốt.

## Lỗi nhỏ đến đâu thì bắt được

Lỗi giả hình tròn đặt lên mẫu tốt `validation`, **chỉ đo hình dạng**. Tỉ lệ không ra `OK`, trong ngoặc là cận dưới 95%:

| `dowel` (34 mẫu) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Lõm 1 mm | 82% (≥ 68%) | 97% (≥ 87%) | 97% (≥ 87%) | 100% (≥ 92%) |
| Lồi 1 mm | 56% (≥ 40%) | 91% (≥ 79%) | 94% (≥ 83%) | 97% (≥ 87%) |
| Khuyết | 85% (≥ 72%) | 94% (≥ 83%) | 97% (≥ 87%) | 100% (≥ 92%) |

| `cable_gland` (23 mẫu) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Lõm 1 mm | 39% (≥ 22%) | 65% (≥ 46%) | 70% (≥ 50%) | 78% (≥ 60%) |
| Lồi 1 mm | 9% (≥ 2%) | 52% (≥ 34%) | 74% (≥ 55%) | 78% (≥ 60%) |
| Khuyết | 83% (≥ 65%) | 96% (≥ 81%) | 96% (≥ 81%) | 96% (≥ 81%) |

Khi chưa thêm lỗi, đã có 3/34 mẫu `dowel` và 2/23 mẫu `cable_gland` không ra `OK`, nên tới 9 điểm phần trăm trong các số trên không phải do thấy lỗi. Yếu nhất là chỗ phồng thoai thoải: chỏm cầu lồi cao 1 mm, Ø 4 mm chỉ bắt được 79% (`dowel`) và 17% (`cable_gland`). Tính trên cả 17 kiểu lỗi giả đặt lên mẫu vốn đạt, phép đo hình dạng bắt 87% với `dowel` và 60% với `cable_gland`. Trước khi khớp nhanh hơn và giảm mức xem lại thì là 90% và 64%.

**Vết lõm và cục lồi trơn, khi có ảnh màu.** Bộ ảnh thi không có vết lõm nào, nên số 1/87 ở trên không nói gì về loại lỗi này. Lỗi được giả lập trong điều kiện gần với dây chuyền hơn: sáu `cable_gland` một khung, ảnh hơi kém, vị trí ngẫu nhiên, 91 con tốt mạng chưa học. Độ sáng trong vết lõm được đổi theo ba kiểu sáng giả lập: khớp với ánh sáng của chính ảnh đó, đèn mờ hơn, và bề mặt bóng. Tỉ lệ không ra `OK`, gộp Ø 2 tới 6 mm:

| Sâu hoặc cao | Chỉ đo hình dạng | Hình dạng và ảnh màu, tùy kiểu sáng |
|---|---|---|
| 1 mm | 20% | **47–73%** |
| 0,5 mm | 2% | 10–39% |
| 0,3 mm | 1% | 0–9% |

Ảnh màu giúp nhiều, nhưng **phần lớn vết trơn nông hơn 1 mm vẫn lọt**. Để đối chứng, vết sâu 0,05 mm cũng được thử. Có ảnh màu thì không vết nào trong 87 bị giữ; chỉ đo hình dạng thì 1 trên 86. Ánh sáng chỉ là giả lập, không có bóng đổ, và chưa có vết lõm thật để so.

Giới hạn nằm ở chỗ ảnh có cho thấy vết lõm không. Vết làm độ sáng đổi từ 40 mức trên 255 trở lên bị bắt 81%, dưới 15 mức chỉ 4%. Mạng được dạy thêm loại vết này chỉ bắt thêm 4 điểm phần trăm ở độ sâu 0,5 mm. Mức đặt trước là 15, nên không dùng.

## Ảnh quét hỏng và đo lại (giả lập)

- Khay trống, vật lạ, mất 40% điểm, lệch khung: cả 136 lần thử `dowel` và 92 lần thử `cable_gland` đều ra `UNMEASURABLE`.
- Hàng tốt bị báo nhầm `UNMEASURABLE`: 0/300 với `dowel`. Với `cable_gland`: 5/199 mẫu `train` và `validation`, 0/21 mẫu `test`.
- Đo lại cùng một sản phẩm sau khi xoay, nghiêng, thêm nhiễu: điểm lệch chuẩn 0,012–0,025 mm, không trường hợp nào trong 40 trường hợp đổi kết luận.

## Tốc độ

Laptop Ryzen 7 5800H, không dùng card đồ họa, tính cả đọc file, không tính nạp mô hình. Trung vị:

| | Một con, mọi nhân | Sáu con trong một khung, mọi nhân | Sáu con, một nhân |
|---|---|---|---|
| `dowel` | 0,08 s | 0,52 s | 1,9 s |
| `cable_gland`, hình dạng | 0,15 s | 0,93 s | 4,3 s |
| `cable_gland`, hình dạng và ảnh màu | 0,21 s | **1,3–1,4 s** | 5,9 s |

Nạp mô hình mất thêm 0,5 giây (`dowel`) tới 2,4 giây (`cable_gland` có ảnh màu), nên ở trạm phải nạp một lần rồi kiểm tra nhiều ảnh. Dùng nhiều nhất 0,48 GB bộ nhớ, khi khung có sáu con.

Bản Python của phép đo hình dạng cho cùng điểm với chương trình C++, lệch không quá 0,0001 mm, trên cả 711 ảnh đối chiếu, và từ chối đúng những ảnh đó. Ngưỡng xem lại chỉ có trong chương trình C++.

## Nhiều sản phẩm trong một khung

`--multi` cho mỗi con nằm rời một kết luận riêng. Phần này thử trên khung ghép từ các ảnh quét đơn, chưa phải băng chuyền thật:

- `cable_gland` có ảnh màu, thử bằng bản hiện tại: tìm đủ số con, 3/176 con đổi kết luận so với lúc chụp riêng. Cả ba là hàng tốt: một con từ `REVIEW` sang `OK`, một con từ `OK` sang `REVIEW` và một con từ `OK` sang `NG`.
- Phép đo hình dạng được thử bằng các bản cũ, chậm hơn. `cable_gland` đạt: không kết luận nào đổi vì có con bên cạnh.
- `dowel` **không đạt**: điểm lệch tới 0,027 mm ở mốc 95%, mức cho phép là 0,02 mm. Một trên 170 kết luận đổi dù điểm không sát ngưỡng. Coi như chưa được kiểm chứng.
- Hai con chạm nhau chưa lần nào ra `OK`.

## Xem lại các con nghi ngờ

`scripts/review_page.py` ghép log và ảnh màu thành một file HTML mở được khi không có mạng. Mỗi chỗ nghi ngờ được phóng to và khoanh sẵn. Người xem chỉ bấm vào con hỏng, rồi lưu câu trả lời ra CSV.

![Trang xem lại: hai mươi chỗ nghi ngờ phóng to, mỗi chỗ một vòng khoanh vàng; ba con đã bị đánh dấu hỏng](images/review.jpg)

*Một màn hình của bài thử bên dưới, đã đánh dấu ba lỗi thật. Ảnh phỏng theo [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

Một người đã thử một lần trên 120 con `cable_gland`. Chín phần mười là hàng tốt, giống ngoài dây chuyền:

| | Một con mỗi màn | 20 con mỗi màn |
|---|---|---|
| Thời gian mỗi con | 1,25 giây | 1,16 giây |
| Lỗi bị bỏ qua | 0/3 | 0/9 |
| Hàng tốt bị đánh dấu hỏng | 1/27 | 5/81 |

**Hiện 20 con một lúc không nhanh hơn.** Mức chốt trước khi thử là nhanh gấp đôi. Với tốc độ này, 5.000 tới 7.000 con tốt bị giữ trong mỗi 100.000 con cần khoảng hai giờ để xem. Phần lớn con tốt trong bài thử có điểm dưới ngưỡng xem lại, nên con bị giữ thật có thể mất nhiều thời gian hơn.

Bốn trong sáu con tốt bị đánh dấu hỏng thật sự có đốm nhỏ, mép ren xơ hoặc đường khuôn. Bộ dữ liệu coi chúng là tốt, nên người xem cần một danh sách thống nhất: thế nào vẫn còn chấp nhận được.

## Giới hạn

- Dữ liệu phòng thí nghiệm. Ảnh quét hỏng, lỗi theo cỡ và khung nhiều con là giả lập hoặc ghép.
- Mạng mới biết bốn kiểu lỗi thật, do người tạo ra cho bộ dữ liệu. Trong các kiểu khác, mới thử vết lõm và cục lồi giả lập, và phần lớn vết nông vẫn lọt.
- Mạng chịu được các kiểu ảnh kém ở bảng trên, nhưng chúng do phần mềm tạo ra; máy ảnh thật có thể kém theo cách khác. Chương trình nhận ra ảnh quá tối, quá sáng hoặc sai cỡ, nhưng không nhận ra điểm ảnh chết, thứ làm mạng giữ lại phần lớn hàng tốt.
- Kết luận của mạng chưa thật ổn định ở sát ngưỡng. Dời ảnh một pixel làm 3/91 con tốt và 1/85 lỗi (chính là vết cắt nói ở trên) đổi kết luận.
- `dowel` chỉ dùng hình dạng, nên vết xước và lỗi màu sẽ bị sót.
- Mỗi sản phẩm mới cần bộ mẫu tốt và giới hạn đầu vào riêng.
- Mặt khay phải chiếm hơn nửa số điểm đo được.
- Vật lạ thấp hơn 4 mm không được báo, vì bản thân mặt khay gợn.
- Kích thước lỗi báo ra là ước lượng, thường nhỏ hơn thật với lỗi nông.
