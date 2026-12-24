# Giai đoạn 1: giải thích để tự trình bày được

Số liệu chính thức nằm trong README. Tài liệu này giải thích lý do.

## Tóm tắt trong 30 giây

Hệ thống nhận point cloud của một sản phẩm, so hình dạng với các mẫu tốt và trả
về OK, NG hoặc "không đo được". Nó chỉ cần mẫu tốt, vì trong sản xuất mẫu lỗi hiếm
và không ai liệt kê hết được các kiểu lỗi. Điểm số là sai lệch bề mặt tính bằng mm
nên người vận hành hiểu được, và tôi đo được hệ thống bắt được lỗi từ cỡ nào.

## Luồng xử lý

1. **Tìm mặt nền.** Vật chỉ chiếm khoảng 7% số điểm. Nếu khớp ICP cả cảnh, kết quả
   sẽ khớp mặt khay chứ không khớp sản phẩm. Mặt nền được fit lặp bằng bình phương
   tối thiểu, mỗi vòng loại các điểm ở xa.
2. **Gom cụm.** Các điểm cao hơn nền 2 mm được gom theo hình chiếu xuống mặt nền.
3. **Kiểm tra đầu vào.** Bất thường thì dừng ở đây và nêu lý do.
4. **Khớp mẫu.** Khớp thô với 48 mẫu, mỗi mẫu thử hai chiều đầu và đuôi, rồi khớp
   tinh 7 mẫu giống nhất.
5. **Đo sai lệch hai chiều** và tách từng vùng vượt ngưỡng thành một lỗi.

## Câu hỏi thường gặp

**Vì sao đo khoảng cách hai chiều?**
Vật → mẫu cho biết phần thừa hoặc biến dạng. Nhưng nếu sản phẩm bị mất một mảnh,
các điểm còn lại vẫn nằm đúng trên mẫu nên chiều này không thấy gì. Phải đo thêm
mẫu → vật mới thấy chỗ trống.

**Vì sao cần tới 48 mẫu tham chiếu?**
Sản phẩm nằm trên khay ở nhiều góc lăn khác nhau, camera thấy những mặt khác nhau.
Với 3 mẫu, 1% mẫu tốt có điểm trên 1,06 mm; với 48 mẫu còn 0,63 mm. Điểm của mẫu
tốt càng thấp thì ngưỡng càng thấp và bắt được lỗi càng nhỏ.

**Vì sao lấy sai lệch nhỏ nhất trong 7 mẫu?**
Một vị trí chỉ cần giống một mẫu tốt nào đó là chấp nhận được. Mặt trái là lỗi nông
có thể tình cờ giống một mẫu, nên vết lõm 1 mm vẫn có thể bị sót.

**Số 7 đó đã tốt nhất chưa?**
Chưa. Tôi thử lại trên các mẫu `train` không dùng làm tham chiếu (80 mẫu tốt, 40 mẫu
cho mỗi loại lỗi giả), mỗi dòng dùng ngưỡng 95% của chính nó:

| Số mẫu khớp tinh | Ngưỡng 95% (mm) | Lõm 1 mm, Ø 4 mm | Khuyết Ø 2,5 mm |
|---|---|---|---|
| 3 | 0,682 | 65% | 25% |
| 7 (đang dùng) | 0,503 | 78% | 62% |
| 12 | 0,377 | 95% | 95% |
| 20 | 0,307 | 95% | 95% |

Khi so với nhiều mẫu hơn, điểm của mẫu tốt giảm nhanh hơn điểm của mẫu lỗi, nên hai
nhóm tách nhau rõ hơn. Cái giá là thời gian: 20 mẫu mất khoảng 1,6 giây trên một nhân,
so với 0,85 giây.

**Vì sao không dùng RANSAC để tìm mặt nền?**
Tôi đã dùng. RANSAC của Open3D chạy đa luồng nên cho kết quả hơi khác nhau mỗi lần
dù đặt seed, và có mẫu lệch điểm tới 0,55 mm giữa hai lần chạy. Một máy kiểm tra
đo lại mà ra kết quả khác thì không dùng được. Ở đây mặt nền chiếm đa số điểm nên
bình phương tối thiểu lặp là đủ, và cho kết quả giống hệt nhau. Nếu vật chiếm phần
lớn khung hình thì phải xét lại.

**Vì sao có trạng thái "không đo được"?**
Nếu cảm biến mất điểm mà báo NG thì ta loại một sản phẩm tốt; nếu báo OK thì có thể
để lọt lỗi. Cả hai đều sai, vì thứ hỏng là phép đo chứ không phải sản phẩm.

**Các giới hạn 4 mm, 50 pixel, 5% lấy ở đâu?**
Từ 322 mẫu tốt: mặt khay gợn tới 2,9 mm, điểm bay tối đa 12 pixel, mất điểm rải rác
tối đa 1,2%, mảng trống liền lớn nhất bằng 2,6% diện tích vật. Giới hạn đặt cao hơn
các mức này để không báo nhầm.

**Có lỗi nào bạn tự tìm ra khi soát lại không?**
Có. Bản đầu chỉ nhận ra mất điểm rải rác. Khi cảm biến mất trọn một đầu sản phẩm, hệ
thống tưởng sản phẩm bị gãy và báo NG. Không nguy hiểm vì không báo OK, nhưng sẽ làm
người ta vứt một sản phẩm tốt. Tôi viết test tái hiện, đo mảng trống tự nhiên trên mẫu
tốt, rồi thêm điều kiện cho mảng trống liền.

**AUROC cao vậy có đáng tin không?**
AUROC chỉ nói hệ thống xếp hạng tốt trên bộ dữ liệu này. Nó không nói sẽ chọn ngưỡng
nào, và 26 mẫu tốt thì chưa đủ để kết luận về tỉ lệ loại nhầm: tôi đo được 3/26, và
con số đó vẫn phù hợp với tỉ lệ thật tới 27%. Vì vậy tôi báo thêm cận tin cậy, bảng
đánh đổi ngưỡng và tỉ lệ phát hiện theo cỡ lỗi.

**Bản đầu tiên không loại nhầm mẫu nào, sao bản sau lại loại nhầm 3/26?**
Bản đầu chọn ngưỡng từ 34 mẫu và gặp may. Bản sau chọn từ 274 mẫu, chấp nhận khoảng
5% loại nhầm, nên với 26 mẫu thì ra từ 3 ca trở lên là chuyện có thể xảy ra (xác suất
khoảng 14%). Điểm của cùng một mẫu tốt cũng lệch khoảng 0,08 mm khi đổi bộ tham
chiếu. Tôi giữ nguyên số liệu này, vì chỉnh tham số cho đẹp trên `test` thì `test`
không còn đo được gì nữa.

**Chọn ngưỡng thế nào?**
Ngưỡng là quyết định kinh doanh, không phải kỹ thuật thuần tuý. Bỏ sót đắt thì hạ
ngưỡng và chấp nhận loại nhầm nhiều hơn. Mặc định giữ lại 95% mẫu tốt, nghĩa là
khoảng 5% mẫu tốt sẽ phải xem lại.

**Tỉ lệ phát hiện lỗi 2 mm khoảng 9% nghĩa là gì?**
Gần như không phát hiện được. Khoảng 5% mẫu tốt vốn đã vượt ngưỡng, nên con số này
chủ yếu là báo động có sẵn chứ không phải nhờ thấy lỗi.

**Lỗi giả có thay được lỗi thật không?**
Không. Lỗi giả có hình tròn và cạnh gọn, dùng để biết giới hạn theo kích thước. Kết
quả trên lỗi thật lấy từ tập `test`.

**Điểm yếu lớn nhất là gì?**
Lỗi nông, sản phẩm mềm dễ biến dạng, và lỗi chỉ thấy bằng màu sắc. Phương pháp này
so hình dạng nên không thấy vết bẩn phẳng.

## Tự kiểm tra

1. Nếu bỏ chiều đo mẫu → vật, loại lỗi nào sẽ bị sót?
2. Nếu khay bị nghiêng 5°, bước nào giúp kết quả không đổi?
3. Muốn giảm bỏ sót mà không tăng loại nhầm, nên thử thay đổi gì trước?
