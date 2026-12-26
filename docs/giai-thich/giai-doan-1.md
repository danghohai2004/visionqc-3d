# Giai đoạn 1: cách đo và lý do chọn

Số liệu chính thức nằm trong README; con số ở đây có từ trước khi sửa cách đo ở
[giai đoạn 4](giai-doan-4.md). Tài liệu này giải thích lý do.

## Tóm tắt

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
   tinh 20 mẫu giống nhất.
5. **Đo sai lệch hai chiều** và tách từng vùng vượt ngưỡng thành một lỗi.

## Câu hỏi thường gặp

**Vì sao đo khoảng cách hai chiều?**
Vật → mẫu cho biết phần thừa hoặc biến dạng. Nhưng nếu sản phẩm bị mất một mảnh,
các điểm còn lại vẫn nằm đúng trên mẫu nên chiều này không thấy gì. Phải đo thêm
mẫu → vật mới thấy chỗ trống.

**Vì sao cần tới 48 mẫu tham chiếu?**
Sản phẩm nằm trên khay ở nhiều góc lăn khác nhau, camera thấy những mặt khác nhau.
Với 3 mẫu, 1% mẫu tốt có điểm trên 1,06 mm; với 48 mẫu còn 0,63 mm (đo ở bản đầu). Điểm của mẫu
tốt càng thấp thì ngưỡng càng thấp và bắt được lỗi càng nhỏ.

**Vì sao lấy sai lệch nhỏ nhất trong 20 mẫu?**
Một vị trí chỉ cần giống một mẫu tốt nào đó là chấp nhận được. Mặt trái là lỗi nông
có thể tình cờ giống một mẫu, nên lấy càng nhiều mẫu không phải lúc nào cũng càng tốt.

**Vì sao là 20?**
Bản đầu dùng 7. Tôi đo lại trên các mẫu `train` không dùng làm tham chiếu, mỗi mức dùng
ngưỡng 95% của chính nó. Mức 7 bắt được 79/120 lỗi giả, mức
20 bắt được 111/120, mức 48 giảm còn 104/120. Từ 12 đến 30 gần như nhau về số lỗi bắt
được; tôi chọn 20 vì khi xoay sản phẩm 180° điểm chỉ đổi tối đa 0,06 mm, trong khi mức
12 đổi tới 0,31 mm. Cái giá là thời gian tăng gấp đôi trên một nhân.

| Số mẫu | Ngưỡng (mm) | Bắt được | Điểm đổi nhiều nhất khi xoay 180° |
|---|---|---|---|
| 7 (bản đầu) | 0,503 | 79/120 | 0,168 mm |
| 12 | 0,377 | 110/120 | 0,306 mm |
| 16 | 0,341 | 109/120 | 0,072 mm |
| **20** | 0,307 | 111/120 | 0,060 mm |
| 30 | 0,297 | 109/120 | 0,068 mm |
| 48 | 0,274 | 104/120 | 0,030 mm |

80 mẫu tốt để đặt ngưỡng, và 40 mẫu khác cho mỗi loại lỗi giả: lõm 1 mm Ø 3 và Ø 4 mm, khuyết Ø 2,5 mm.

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

**Khi soát lại có tìm ra lỗi nào không?**
Có. Bản đầu chỉ nhận ra mất điểm rải rác. Khi cảm biến mất trọn một đầu sản phẩm, hệ
thống tưởng sản phẩm bị gãy và báo NG. Không nguy hiểm vì không báo OK, nhưng sẽ làm
người ta vứt một sản phẩm tốt. Tôi viết test tái hiện, đo mảng trống tự nhiên trên mẫu
tốt, rồi thêm điều kiện cho mảng trống liền.

**AUROC cao vậy có đáng tin không?**
AUROC chỉ nói hệ thống xếp hạng tốt trên bộ dữ liệu này. Nó không nói sẽ chọn ngưỡng
nào, và 26 mẫu tốt thì chưa đủ để kết luận về tỉ lệ loại nhầm: tôi đo được 0/26, nhưng
con số đó vẫn phù hợp với tỉ lệ thật tới 11%. Vì vậy tôi báo thêm cận tin cậy, bảng
đánh đổi ngưỡng và tỉ lệ phát hiện theo cỡ lỗi.

**Không sót, không loại nhầm: vậy hệ thống hoàn hảo?**
Không.

- Tập `test` đã được chạy nhiều lần: bản đầu tiên sót 2, bản dùng 7 mẫu sót 3 và loại nhầm
  3, bản này 0 và 0. Tôi chọn số 20 bằng `train`, nhưng tôi quay lại chọn sau khi đã thấy bản
  trước bỏ sót gì. Vì vậy `test` không còn hoàn toàn khách quan.
- Lỗi nhẹ nhất chỉ hơn ngưỡng 0,01 mm. Đo lại có thể ra kết luận khác.
- Ngưỡng được đặt để chấp nhận khoảng 5% loại nhầm. Gặp 0/26 có phần may mắn: xác suất
  khoảng 26%.

Muốn có con số khách quan, phải thử trên một sản phẩm mới chưa xem kết quả lần nào.

**Chọn ngưỡng thế nào?**
Ngưỡng là quyết định kinh doanh, không phải kỹ thuật thuần tuý. Bỏ sót đắt thì hạ
ngưỡng và chấp nhận loại nhầm nhiều hơn. Mặc định giữ lại 95% mẫu tốt, nghĩa là
khoảng 5% mẫu tốt sẽ phải xem lại.

**Lỗi lõm 2 mm bắt được 24% nghĩa là gì?**
Không thể trông cậy vào hệ thống ở cỡ này: cứ bốn vết thì sót ba. Khoảng 5% trong đó còn
là báo động có sẵn của mẫu tốt chứ không phải nhờ thấy lỗi. Từ 6 mm trở lên thì bắt được cả
34/34 vết.

**Lỗi giả có thay được lỗi thật không?**
Không. Lỗi giả có hình tròn và cạnh gọn, dùng để biết giới hạn theo kích thước. Kết
quả trên lỗi thật lấy từ tập `test`.

**Điểm yếu lớn nhất là gì?**
Lỗi nông, sản phẩm mềm dễ biến dạng, và lỗi chỉ thấy bằng màu sắc. Phương pháp này
so hình dạng nên không thấy vết bẩn phẳng.
