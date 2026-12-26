# Thử nghiệm: ảnh màu và kết luận "cần người xem"

Câu hỏi: một mạng nhỏ nhìn ảnh màu cùng bản đồ sai lệch có bắt được lỗi mà phép đo hình dạng bỏ
sót không, và có đủ nhanh để chạy ở trạm không. Bản ghi giữ lại điều kiện đặt ra trước khi đo và
mọi kết quả, dù tốt hay xấu. Cách làm nằm trong
[thiết kế](../specs/2026-12-25-human-review-colour-design.md).

Vài công cụ chỉ dùng cho một lần thử (`speed_gate`, lỗi giả trên mẫu `train`, phép đo vết lõm lần 1) đã bỏ khỏi code
sau khi xong; chúng còn trong lịch sử git.

## 1. Mạng có chạy được trong C++ không, và mất bao lâu

Đo ngày 2026-12-25 bằng mạng **chưa huấn luyện**: tốc độ không phụ thuộc vào việc đã học hay chưa.
PyTorch 2.16.0 xuất ra ONNX (opset 11), chương trình C++ đọc bằng OpenCV 4.6. Đầu vào là một mẫu
tốt `train` của mỗi sản phẩm (`010`), ảnh 400×400.

**Điều kiện đặt trước:** xác suất lệch so với PyTorch ≤ 0,001 ở mọi pixel, và thêm ≤ 0,3 giây trên
một nhân. Chậm hơn thì giảm số kênh đầu từ 16 xuống 12 rồi 8, lấy số lớn nhất đạt.

**Khớp với PyTorch: đạt.** Lệch nhiều nhất 0,00001 ở cả ba cỡ mạng và cả hai sản phẩm.

**Tốc độ**, Ryzen 7 5800H, trung vị của 20 lần chạy sau một lần bỏ đi:

| Số kênh đầu | Tham số | Riêng mạng, một luồng | Riêng mạng, 8 luồng | Cả phần thêm, một nhân |
|---|---|---|---|---|
| 16 | 1,94 triệu | 0,293–0,301 s | 0,060 s | 0,300–0,305 s |
| **12** | 1,09 triệu | 0,184–0,186 s | 0,038 s | **0,188–0,190 s** |
| 8 | 0,49 triệu | 0,106 s | 0,022 s | chưa đo |

"Cả phần thêm" gồm đọc ảnh màu, chuẩn bị đầu vào, chạy mạng và làm mượt; đo năm lượt trên
`cable_gland`, ghim vào một nhân bằng `taskset`. Khoảng số là từ lượt nhanh nhất tới lượt chậm nhất.

**Chọn 12 kênh.** Lần đo đầu của mạng 16 kênh là 0,294 giây, nhìn như đạt. Đo lặp lại và tính đủ
phần thêm thì nó nằm ngay trên mức cho phép, nên không chọn. Mạng 12 kênh còn dư khoảng một phần ba.

Chưa biết: mạng nhỏ hơn có kém chính xác hơn không. Cổng ở mục 3 sẽ trả lời.

## 2. Dạy mạng trên `cable_gland`

Chỉ dùng mẫu tốt và lỗi giả. Dữ liệu: 103 mẫu để học, 68 mẫu để chỉnh, 23 mẫu cho cổng; 5 mẫu bị
bỏ vì có vật lạ trong ảnh. Mọi lựa chọn dưới đây dựa trên nhóm học và nhóm chỉnh. Nhóm của cổng
không được đọc tới.

**Những điều đã đổi so với kế hoạch, và vì sao:**

| Lúc đầu | Đổi thành | Vì sao |
|---|---|---|
| Mỗi ảnh tối đa một lỗi | Tới bốn vết màu, có thể kèm một lỗi hình dạng | Lỗi quá thưa: mạng học cách luôn trả lời "tốt" và gần như không thấy vết đổi màu nào |
| Dùng mọi lỗi lõm, mất điểm giả | Bỏ lỗi làm bản đồ lệch tăng dưới 0,2 mm | 47% lỗi `dent`, 70% `hollow` và 35% `lost` không hiện rõ trên bản đồ. Dạy những lỗi này là dạy mạng báo nhầm |
| Học trên cả ảnh | Cắt ô 256×256 quanh vật | Phần còn lại là khay đen; học nhanh gần gấp ba, tính cả việc chuẩn bị ảnh song song |
| Tốc độ học cố định, dừng ở mốc tốt nhất | Tốc độ giảm dần về 0, so ba độ dài | Kết quả dao động mạnh giữa các mốc |

**Đã thử nhưng không giữ:** phạt kiểu focal (54% sau 1.500 bước, so với 59%), trọng số lấy trung bình
theo thời gian, khoá số liệu chuẩn hoá ở nửa sau (57% so với 62%). Một nhóm so sánh khác bị bỏ hẳn vì
chấm điểm khi mạng còn ở chế độ học; hàm chấm điểm giờ từ chối trường hợp đó.

**Số bước học**, hạt giống 0, đo trên 68 mẫu chỉnh với 10% mẫu tốt không ra `OK`:

| Lỗi giả (kiểu đã học) | 4.000 bước | 8.000 | **16.000** | Chỉ đo hình dạng |
|---|---|---|---|---|
| Vết đổi màu Ø 2 mm | 22% | 54% | 65% | 9% |
| Vết đổi màu Ø 3 mm | 41% | 74% | 91% | 9% |
| Vết đổi màu Ø 5 mm | 72% | 94% | 99% | 9% |
| Vết đổi màu Ø 8 mm | 90% | 99% | 100% | 9% |
| Mảnh lạ Ø 2 mm | 22% | 68% | 82% | 9% |
| Mảnh lạ Ø 3 mm | 38% | 88% | 96% | 9% |
| Mảnh lạ Ø 5 mm | 82% | 99% | 100% | 9% |
| Mảnh lạ Ø 8 mm | 93% | 100% | 100% | 9% |
| `dent` | 63% | 71% | 76% | 68% |
| `hollow` | 28% | 38% | 37% | 26% |
| `lost` | 57% | 60% | 66% | 57% |
| **Trung bình** | 55% | 77% | **83%** | |

Chọn 16.000 bước, là số lớn nhất đã thử; học lâu hơn nữa có thể còn khá hơn. "Chỉ đo hình dạng" không
thấy vết màu nào: 9% là phần mẫu tốt vốn đã bị giữ lại. Lỗi hình dạng có độ sâu ngẫu nhiên từ 0,3 mm,
nên nhiều lỗi quá nông để bắt.

## 3. Cổng kiểm tra trên `cable_gland` (chốt trước khi huấn luyện)

Lỗi giả dùng ở cổng là những kiểu mạng **chưa được học**. Mỗi loại đặt vào 8 vị trí trên từng mẫu
trong 23 mẫu `validation`, tức 184 lần: vết sần Ø 3 và Ø 7 mm, vết xước dài 5 và 10 mm, lồi, cụt.
Ngưỡng lấy từ nhóm chỉnh ngưỡng, sao cho 10% mẫu tốt ở nhóm đó không ra `OK`.

**Đi tiếp khi đạt cả ba, với hạt giống 0:**

1. Vết sần và vết xước, từng cỡ: ít nhất 90% không ra `OK` (166/184).
2. Lồi và cụt, từng loại: không kém bản chỉ đo hình dạng quá 2 điểm phần trăm (kém tối đa 3/184).
3. Không quá 5/23 mẫu tốt bị giữ lại.

Chạy tối đa hai lần, ghi lại cả hai. Không đạt thì không đưa mạng vào chương trình C++.

### Lần 1 (2026-12-25): không đạt

Quyết định theo hạt giống 0, như đã chốt. Hạt giống 2 đạt cả ba điều kiện, nhưng chọn lại hạt giống
sau khi xem kết quả thì cổng không còn ý nghĩa.

| Không ra `OK`, trên 184 lần | Cần | **Hạt giống 0** | 1 | 2 | Chỉ đo hình dạng |
|---|---|---|---|---|---|
| Vết sần Ø 3 mm | ≥ 166 | 180 | 181 | 182 | 16 |
| Vết sần Ø 7 mm | ≥ 166 | 184 | 184 | 184 | 16 |
| Vết xước 5 mm | ≥ 166 | **150, trượt** | 177 | 175 | 16 |
| Vết xước 10 mm | ≥ 166 | **153, trượt** | 177 | 178 | 16 |
| Lồi Ø 4 mm | ≥ 24 | 76 | 95 | 74 | 27 |
| Cụt Ø 3 mm | ≥ 171 | 176 | 175 | 175 | 174 |
| Mẫu tốt bị giữ lại | ≤ 5/23 | 5 | 6, trượt | 4 | 2 |
| Kết luận | | **Không đạt** | Không đạt | Đạt | |

**Cách đếm trên làm số đẹp hơn thực tế.** Mẫu tốt vốn đã bị giữ lại thì vết nào đặt lên nó cũng được
đếm là bắt được. Chỉ đếm trên những mẫu vốn ra `OK`:

| Bắt được | **Hạt giống 0** | 1 | 2 | Chỉ đo hình dạng |
|---|---|---|---|---|
| Vết sần Ø 3 mm | 140/144 (97%) | 98% | 99% | 0% |
| Vết sần Ø 7 mm | 144/144 (100%) | 100% | 100% | 0% |
| Vết xước 5 mm | 110/144 (76%) | 95% | 94% | 0% |
| Vết xước 10 mm | 113/144 (78%) | 96% | 96% | 0% |
| Lồi Ø 4 mm | 39/144 (27%) | 35% | 28% | 7% |
| Cụt Ø 3 mm | 136/144 (94%) | 93% | 94% | 94% |

Điều kiện của cổng giữ nguyên như đã chốt, nhưng mọi kết quả sau này phải ghi kèm cách đếm này. Bảng
ở mục 2 cũng bị ảnh hưởng: 6/68 mẫu chỉnh bị giữ lại, nên có sẵn 9%.

**Vì sao sót vết xước** (hạt giống 0, 65 lần sót):

- 35 lần mạng đã thấy rõ, nhưng bước làm mượt kéo điểm xuống. Vết xước rộng khoảng hai pixel; dù mạng
  tô đúng từng pixel thì trung bình trong ô 5×5 cũng chỉ khoảng 0,5–0,6, dưới ngưỡng 0,73.
- 19 lần mạng không thấy, 11 lần chỉ thấy yếu.

**Điều chưa ổn, kể cả ở phần đạt:**

- Mẫu tốt bị giữ lại là 4–6/23 (17–26%), trong khi mục tiêu là 10%. Nhóm này nhỏ, nhưng cả ba lần đều cao.
- Ngưỡng điểm bề mặt dao động từ 0,04 đến 0,73 giữa ba hạt giống, vì nó do vài mẫu tốt cao điểm nhất
  quyết định.
- Lồi 1 mm vẫn bị sót khoảng 70%. Điều kiện số 2 chỉ đòi không kém hơn trước.
- Vết giả vẽ bằng máy tính, chưa có số nào trên lỗi thật.

**Đề xuất cho lần 2, chưa chạy:** chỉ đổi cách tính điểm bề mặt, từ trung bình ô 5×5 sang 25 pixel đáng
ngờ nhất trên vật, để vết mảnh không bị thiệt. Đề xuất này có sau khi đã xem lỗi bị sót trên chính các
mẫu của cổng, nên lần 2 nếu đạt là bằng chứng yếu hơn lần 1.

### Quy tắc cho lần 2 (chốt trước khi đo)

- **Một thay đổi duy nhất:** điểm bề mặt là trung bình của 25 pixel đáng ngờ nhất trong vùng vật.
- **Dùng lại đúng ba mạng của lần 1.** Huấn luyện lại sẽ là thêm một lần bốc thăm.
- **Thử trên 68 mẫu chỉnh trước,** chỉ với các kiểu lỗi đã học. Nếu tỉ lệ bắt được trung bình của ba hạt
  giống giảm quá 1 điểm phần trăm so với cách cũ thì không chạy cổng và báo lại.
- Ba điều kiện của cổng, mức cần đạt và cách quyết định theo hạt giống 0 giữ nguyên. Công bố kèm cách
  đếm chỉ trên mẫu vốn ra `OK`.
- Đây là lần cuối. Không đạt thì không đưa mạng vào chương trình C++.

### Lần 2 (2026-12-25, lần cuối): không đạt

Trên nhóm chỉnh, tỉ lệ bắt được trung bình đi từ 83,2% xuống 82,9%, trong mức đã chốt, nên cổng được chạy.

| Không ra `OK`, trên 184 lần | Cần | **Hạt giống 0** | 1 | 2 |
|---|---|---|---|---|
| Vết sần Ø 3 mm | ≥ 166 | 177 | 181 | 182 |
| Vết sần Ø 7 mm | ≥ 166 | 184 | 184 | 184 |
| Vết xước 5 mm | ≥ 166 | **147, trượt** | 178 | 175 |
| Vết xước 10 mm | ≥ 166 | **151, trượt** | 177 | 178 |
| Lồi Ø 4 mm | ≥ 24 | 69 | 95 | 73 |
| Cụt Ø 3 mm | ≥ 171 | 175 | 175 | 175 |
| Mẫu tốt bị giữ lại | ≤ 5/23 | 4 | 6, trượt | 4 |
| Kết luận | | **Không đạt** | Không đạt | Đạt |

Chỉ đếm trên mẫu vốn ra `OK`, hạt giống 0 bắt được 115/152 (76%) vết xước 5 mm và 119/152 (78%) vết
xước 10 mm: không hơn lần 1.

**Chẩn đoán sau lần 1 chưa đủ.** Bỏ ô vuông thì điểm của vết xước tăng, nhưng điểm của vài mẫu tốt bị
nghi oan cũng tăng, kéo ngưỡng của hạt giống 0 từ 0,73 lên 0,96. Vấn đề chính là ngưỡng bề mặt do vài
mẫu tốt cao điểm nhất quyết định, và mạng này cho chúng điểm gần tuyệt đối. Hai hạt giống kia có ngưỡng
0,05 và 0,14 nên bắt được 94–96% vết xước.

**Kết luận.** Theo điều kiện đã chốt, không đưa mạng vào chương trình C++ và không chạy cổng lần ba.
Ảnh màu có ích: cả ba mạng thấy những vết mà phép đo hình dạng không thấy. Nhưng cách huấn luyện này
chưa cho kết quả ổn định giữa các lần học. `cable_gland` chưa đủ tốt để dùng ở trạm, vì lỗ thủng và
hỏng ren vẫn bị sót nhiều. Muốn thử lại thì phải có mẫu tốt mới làm nhóm kiểm tra, vì 23 mẫu này đã được
xem hai lần.

## 4. Hai ngưỡng theo mm, không dùng mạng

Ngưỡng `NG` là mức 99% của mọi mẫu tốt `train` không làm tham chiếu. Ngưỡng "cần người xem" giữ lại
không quá 10% nhóm chỉnh. `validation` không tham gia chọn ngưỡng nào.

| | Cần người xem | `NG` | Nhóm chỉnh bị giữ lại |
|---|---|---|---|
| `dowel` | > 0,234 mm | > 0,331 mm | 9/96 |
| `cable_gland` | > 0,330 mm | > 0,421 mm | 6/68 |

## 5. Nhiều sản phẩm trong một khung hình

### Cách chạy cổng (chốt trước khi đọc `validation`)

Mỗi mẫu tốt `validation` xuất hiện ở cả bốn hướng, và một lần kèm lỗi giả (cụt hoặc lõm Ø 4 mm), xếp ngẫu
nhiên vào các khung 3–6 sản phẩm. Thêm ba khung hai con sát hoặc đè nhau cho mỗi mẫu. Bốn điều kiện nằm ở
mục 12 của thiết kế; "bị giữ lại" tính trung bình bốn hướng. Mỗi sản phẩm chạy **một lần**; trượt thì dừng
và báo lại.

Điểm "đo riêng" lấy từ ảnh ghép chỉ có sản phẩm đó, cùng hướng và cùng cỡ pixel. Độ lệch so với ảnh quét
gốc được ghi thêm, vì gồm cả sai số lấy mẫu lại khi ghép.

### Tổng duyệt trên 8 mẫu `train`, và những gì đã sửa

| Thấy gì | Nguyên nhân | Đã làm |
|---|---|---|
| Cắt riêng từng con ra khỏi chính ảnh gốc làm điểm đổi tới 0,07 mm | Cửa sổ nới 5 mm không đủ mặt khay để quy đổi mm → pixel | Đo trong cửa sổ nới 25 mm |
| Điểm đổi tới 0,19 mm trong khung ghép | Máy quét có hai bước pixel lệch nhau và hơi xiên; xoay rồi ghép thì mỗi ô theo một lưới khác nhau | Lấy mẫu lại mọi con theo một lưới chung |
| Một con lệch 0,115 mm | Khung và ảnh "đo riêng" dùng hai cỡ pixel khác nhau | Một cỡ pixel cho mọi ảnh ghép |

Hai dòng sau là lỗi của ảnh thử, không phải của chương trình. Đã thử quy đổi mm → pixel chỉ từ điểm của
sản phẩm, nhưng `cable_gland` kém hơn (p95 0,063 mm) nên không giữ.

Lần duyệt cuối: `cable_gland` đạt cả bốn điều kiện; `dowel` trượt điều kiện 2, p95 0,0213 mm so với mức
0,02. Cách chạy được giữ nguyên từ đây.

### Kết quả trên `validation` (2026-12-25, chạy một lần): `cable_gland` đạt, `dowel` không đạt

| | Cần | `dowel` | `cable_gland` |
|---|---|---|---|
| Khung tách đúng số con | mọi khung | 38/38 | 24/24 |
| Vị trí lệch nhiều nhất | ≤ 2 mm | 0,13 mm | 0,17 mm |
| Điểm lệch so với đo riêng, mốc 95% | ≤ 0,02 mm | **0,027 mm, trượt** | 0,015 mm |
| Lệch nhiều nhất | | 0,088 mm | 0,071 mm |
| Kết luận đổi khi điểm cách ngưỡng hơn 0,02 mm | 0 | **1/170, trượt** | 0/115 |
| Hai con bị gộp mà ra `OK` | 0 | 0/76 | 0/35 |
| Mẫu tốt bị giữ lại, trung bình bốn hướng | ≤ 7/34 và ≤ 5/23 | 5,0 | 2,0 |

Ở `dowel` có hai lượt đổi kết luận, đều là mẫu tốt, đổi giữa `OK` và `REVIEW`; một lượt có điểm sát ngưỡng
nên được phép. Không mẫu mang lỗi giả nào đổi kết luận, và không mẫu nào thành `NG` oan.

**Nguyên nhân: chưa chắc chắn.** Khi bóc bốn ca tệ nhất của `dowel` trên `train`, bỏ hết các con bên cạnh
thì ba ca vẫn lệch như cũ. Điểm đổi theo phần khay quanh sản phẩm nhiều hơn là theo con bên cạnh. Chưa biết
điều này nằm ở phép đo hay ở khay ghép.

**Mức 0,02 mm được đặt từ một lần thử chỉ có sáu con,** nên có thể quá chặt cho 170 lượt. Mức đó vẫn giữ
nguyên, vì nới ra sau khi thấy kết quả thì cổng không còn ý nghĩa.

Độ lệch giữa ảnh ghép và ảnh quét gốc (mốc 95%: 0,053 và 0,035 mm) lớn hơn độ lệch do có con bên cạnh: ảnh
ghép chỉ gần đúng với ảnh thật.

**Kết luận.** Theo quy tắc đã chốt: dừng, chưa công bố khả năng kiểm tra nhiều con.

## 6. Tăng tốc phép đo hình dạng (2026-12-25)

Ryzen 7 5800H (8 nhân), khung ghép 6 con từ mẫu `train`, tính cả đọc file, không tính nạp mô hình. Mục
tiêu đặt trước: 6 con `cable_gland` ≤ 3 giây với mọi nhân. Một thay đổi chỉ được giữ khi điểm đổi
≤ 0,005 mm, không kết luận nào đổi và nhanh hơn ít nhất 10%; thử tối đa hai thay đổi.

**Thời gian nằm ở đâu**, trước khi sửa:

| 6 con | `cable_gland`, một nhân | mọi nhân | `dowel`, một nhân | mọi nhân |
|---|---|---|---|---|
| Đọc file | 0,01 s | 0,01 s | 0,02 s | 0,01 s |
| Tách nền, gom cụm (chỉ chạy một nhân) | 1,15 s | 1,14 s | 0,39 s | 0,38 s |
| Khớp thô với 48 mẫu | 13,8 s | 2,2 s | 1,5 s | 0,24 s |
| Khớp tinh, vẽ bản đồ | 14,7 s | 2,9 s | 4,1 s | 0,80 s |

Khoảng 88% thời gian một nhân của `cable_gland` là tìm điểm gần nhất: 69 triệu lượt.

**Hai thay đổi đã thử** (trung vị 5 lần, mọi nhân; so với bản ngay trước đó):

| Thay đổi | `cable_gland` | `dowel` | Điểm | Giữ? |
|---|---|---|---|---|
| Báo trước khoảng cách tối đa cho phép tìm, vì cặp xa hơn đằng nào cũng bị bỏ | 6,03 → 4,76 s (−21%) | 1,47 → 1,44 s | Giống hệt | **Giữ** |
| Bắt đầu tìm từ câu trả lời trước đó | 4,76 → 4,35 s (−9%) | 1,44 → 1,31 s (−10%) | Giống hệt | Bỏ: chưa tới 10% |

"Giống hệt" là trùng từng chữ số ở 57 mẫu `validation` và hai khung 6 con.

**Kết quả:** 6 con `cable_gland` từ 6,0 xuống **4,8 giây. Không đạt mục tiêu 3 giây.** Ảnh một con (trung vị
9 ảnh, mọi nhân): `cable_gland` 1,01 → 0,75 giây, `dowel` không đổi, 0,22 giây. Một nhân: `cable_gland`
5,0 → 3,6 giây.

Chỗ còn lại: bước gom cụm mất 1,1 giây và chỉ dùng một nhân.

### Thử nháp sau đó: bảng tra điểm gần nhất (chưa đưa vào chương trình)

Tính sẵn cho mỗi mẫu tham chiếu một lưới ô vuông, mỗi ô nhớ điểm gần tâm ô nhất. Lúc khớp chỉ tra bảng;
phép đo cuối vẫn tìm chính xác. Mẫu `train`, mọi nhân:

| | Hiện tại | Ô 0,5 mm | Ô 0,25 mm |
|---|---|---|---|
| 6 con `cable_gland` | 5,2 s | 2,3 s | 2,3 s |
| 6 con `dowel` | 1,5 s | 0,83 s | 0,83 s |
| Điểm lệch nhiều nhất, 14 mẫu mỗi sản phẩm | | 0,045 mm | 0,017 mm |
| Đổi kết luận | | 1/28 | 1/28 |

Như vậy 3 giây là đạt được mà không phải bớt lượt khớp. Đổi lại điểm thay đổi quá mức 0,005 mm, nên phải
lấy lại ngưỡng và kiểm tra lại khả năng bắt lỗi trước khi dùng.

Chi phí của bảng tra với `cable_gland` (47 mẫu tham chiếu): ô 0,5 mm cần 0,36 GB bộ nhớ và 3,4 giây cho một
lần chạy gồm cả nạp mô hình (bản hiện tại 0,20 GB, 1,5 giây); ô 0,25 mm cần 1,3 GB và 14 giây. Đã thử tra
bảng rồi chạy thêm 2–30 vòng tìm chính xác: điểm vẫn lệch tới 0,06 mm mà chậm hơn, nên không dùng.

## 7. Đưa bảng tra vào chương trình (2026-12-25)

### Điều kiện nhận (chốt trước khi đo)

Mỗi bản tự lấy ngưỡng theo cùng một quy tắc, rồi so với nhau trên mẫu `train` không làm tham chiếu và
`validation`. Nhận bản mới khi **cả hai sản phẩm** đạt:

1. 6 con trong một khung, mọi nhân: `cable_gland` ≤ 2,0 giây, `dowel` ≤ 1,0 giây. Trượt mức này thì vẫn nhận nếu
   nhanh hơn ít nhất 30%.
2. Tỉ lệ lỗi giả không ra `OK`, trung bình 17 loại, giảm không quá 2 điểm phần trăm.
3. Mẫu tốt không ra `OK` tăng không quá 3 điểm phần trăm, đếm trên các mẫu không dùng để lấy ngưỡng xem.
   Thiết kế ghi 2; chủ dự án đã đồng ý nới thành 3 trước khi đo.
4. Bốn sự cố đầu vào vẫn 100% `UNMEASURABLE`.

Trượt 2, 3 hoặc 4 thì trả lại cách đo cũ.

### Khác với kế hoạch

- **Bảng tra có thêm một bước.** Chỉ tra ô thì sai: ô to bằng khoảng cách giữa hai điểm mẫu, nên trên mặt
  phẳng đều, mọi điểm nằm sát mép ô bị ghép về cùng một phía. Test khớp hình bắt được: vật trượt 0,27 mm. Giờ từ
  điểm trong ô, chương trình xét thêm 8 điểm kề bên tính sẵn và đi sang điểm gần hơn. 99% lần tra ra đúng điểm
  gần nhất. Trên 48 ảnh `train`, điểm chỉ lệch 0,0015 mm (trung vị) và 0,018 mm (lớn nhất) so với bản cũ; bản
  nháp ở mục 6 lệch 0,012 và 0,045 mm.
- **Gom cụm không chia cho nhiều nhân.** Đã thử, và khi máy đang bận thì chậm hẳn (`dowel` 0,9 → 7 giây), vì các
  nhân phải chờ nhau ở từng lớp. Thay vào đó mặt khay được chia thành ô nhỏ; điểm chung ô chắc chắn là hàng
  xóm nên không phải tìm. Nhanh khoảng 10 lần dù chỉ dùng một nhân. Cụm giống hệt bản cũ, cả thứ tự điểm, trên
  toàn bộ 568 ảnh `train` và `validation` của hai sản phẩm.

### Kết quả (2026-12-25): nhận

| | `cable_gland`, bản cũ | bản mới | `dowel`, bản cũ | bản mới |
|---|---|---|---|---|
| 6 con, mọi nhân (trung vị 5 lần) | 4,53 s | **1,67 s** | 1,38 s | **0,82 s** |
| 6 con, một nhân | 21,8 s | 7,3 s | 5,8 s | 2,9 s |
| Lỗi giả không ra `OK`, trung bình 17 loại | 55,1% | 55,4% | 92,8% | 92,6% |
| Như trên, chỉ tính mẫu vốn ra `OK` | 324/629 | 326/629 | 988/1071 | 967/1054 |
| Mẫu tốt bị giữ, trên mẫu không dùng lấy ngưỡng xem | 8/126 | 9/126 | 17/178 | 16/178 |
| Bốn sự cố đầu vào | 100% bị từ chối | 100% | 100% | 100% |
| Ngưỡng `NG` / ngưỡng xem (mm) | 0,421 / 0,330 | 0,421 / 0,327 | 0,331 / 0,234 | 0,331 / 0,237 |
| Bộ nhớ, và thời gian cả nạp mô hình cho một ảnh | 0,20 GB; 1,5 s | 0,34 GB; 2,3 s | | 0,20 GB; 0,7 s |

Cả hai sản phẩm đạt cả bốn điều kiện. Thời gian ở bảng đo ngay sau một đợt chạy nặng; lúc máy nguội, bản mới chạy
1,39 giây (`cable_gland`) và 0,61 giây (`dowel`).

**Chỉ nhanh hơn, không chính xác hơn.** `cable_gland` vẫn để lọt gần nửa số lỗi giả nhỏ. Riêng việc nạp mô hình
chậm thêm khoảng 1 giây mỗi lần gọi chương trình, nên ở trạm phải nạp một lần rồi kiểm tra nhiều ảnh.

## 8. Học từ lỗi thật (`cable_gland`)

### Cách chạy cổng (chốt trước khi mở ảnh lỗi)

- **Chia đôi 87 ảnh lỗi của `test`** theo từng loại, mỗi nửa là một khối số thứ tự liền nhau. Ảnh chụp cùng một
  con hỏng được xếp hết về một nửa; danh sách này tìm bằng mắt trước khi huấn luyện.
- **Mỗi nửa được chấm bởi ba mạng chỉ học nửa kia** (hạt giống 0, 1, 2), lấy trung bình xác suất. Mỗi mạng 16.000
  bước: 25% số ảnh không có lỗi, 37,5% là lỗi thật, 37,5% là lỗi giả đủ bảy kiểu.
- **Ngưỡng** từ 91 mẫu tốt: 68 mẫu chỉnh và 23 mẫu `validation` (đã xem hai lần ở mục 3, nên không còn dùng để
  kiểm tra được). 10% mẫu tốt được phép không ra `OK`, chia chung cho điểm hình dạng và điểm bề mặt.
- **21 ảnh tốt của `test` chỉ dùng để chấm.**

**Đạt** khi đủ cả ba:

1. Không quá 11/87 lỗi thật ra `OK`. Hai lỗi máy từ chối đo không ra `OK`, nên không tính là sót.
2. Không quá 5/21 mẫu tốt không ra `OK`, lấy trung bình hai nửa.
3. `bent` và `cut`: mỗi loại sót không nhiều hơn bản chỉ đo hình dạng, chấm trên cùng các ảnh.

**Chỉ chấm một lần.** Chương trình ghi dấu ngay trước khi chấm và từ chối chấm lại, kể cả khi bị ngắt giữa chừng.
Không đạt thì `cable_gland` dùng bản chỉ đo hình dạng.

Điều đã biết từ trước: điểm hình dạng của các ảnh `test` này đã được chấm hai lần và vài ảnh lỗi đã được xem khi
thiết kế cách đo. Mạng thì chưa từng thấy ảnh nào trong số đó.

### Trước khi huấn luyện

- Code của cổng ở commit `72aec2e`. Đã diễn tập trọn vẹn bằng lỗi giả đặt trên mẫu nhóm chỉnh, không đọc ảnh
  `test`. Để chắc quy trình thật sự học được, một lần diễn tập 2.000 bước với một mạng bắt được 12/17 vết xước 8 mm;
  phép đo hình dạng bắt được 2/17.
- **Tìm con bị chụp nhiều lần.** Đã xem cả 87 ảnh lỗi, xoay về cùng chiều và phóng to chỗ hỏng. Chỉ so các cặp nằm ở
  hai bên ranh giới của hai khối, dùng chữ CE và M32X1.5 đúc trên thân để định vị chỗ hỏng. Có 6 cặp
  **không loại trừ được**, nên coi như cùng một con và xếp về một nửa: `bent` 002–013, 005–012, 007–014, 008–017;
  `thread` 009–020, 010–016. Giống nhất là `bent` 007–014, rất có thể đúng là một con. Đây là đánh giá bằng mắt, vẫn có thể sót.
- Vì vậy hai nửa không đều: nửa đầu có 15 `bent` và 13 `thread`, nửa sau có 6 và 9.

### Kết quả: đạt

| 87 lỗi thật, ra `OK` (sót) | Chỉ đo hình dạng | Có mạng học lỗi thật |
|---|---|---|
| `bent` | 0/21 | 0/21 |
| `cut` | 4/22 | 1/22 |
| `hole` | 9/22 | 1/22 |
| `thread` | 9/22 | 0/22 |
| **Tổng** | **22/87** | **2/87** |
| Mẫu tốt không ra `OK` | 0/21 | trung bình 3/21 (4 và 2) |

Hai cột dùng cùng ảnh và cùng mức 10% mẫu tốt được phép giữ lại trên nhóm chỉnh. Hai lỗi máy từ chối đo
(`bent/013`, `hole/009`) nằm trong mẫu số và không tính là sót. Mạng bắt thêm 21 lỗi và làm mất 1 lỗi (`hole/018`).

| Điều kiện | Mức | Kết quả |
|---|---|---|
| Lỗi thật ra `OK` | ≤ 11/87 | 2, đạt |
| Mẫu tốt không ra `OK` | ≤ 5/21 | 3, đạt |
| `bent` và `cut` không kém bản chỉ đo hình dạng | 0 và 4 | 0 và 1, đạt |

**Mẫu bị sót, xem bằng mắt**

- `cut/013`: vết cắt nông sát chân ren, màu gần giống nhựa xung quanh, nằm cạnh vệt lóa. Lệch hình dạng 0,22 mm, ngang
  mẫu tốt. Mạng gần như không thấy (0,13, ngưỡng 0,35).
- `hole/018`: hai lỗ nhỏ trên mặt lục giác, mắt người thấy rõ. Mạng chỉ đúng chỗ nhưng điểm 0,345, ngay dưới ngưỡng
  0,350. Bản chỉ đo hình dạng giữ được lỗi này; bản có mạng thì không, vì phải chia 10% cho hai điểm nên ngưỡng
  hình dạng tăng từ 0,31 lên 0,36 mm.

**Mẫu tốt bị giữ lại, xem bằng mắt**

- `good/015` (cả hai nửa giữ): ren bị sờn thấy rõ ở mép, dù bộ ảnh ghi là tốt. Vẫn tính là giữ nhầm.
- `good/003`: một chấm nhỏ có thật trên mặt lục giác.
- `good/002` (cả hai nửa giữ) và `good/018`: không thấy hỏng. Mạng nhầm một khe trên vòng ngón và vệt lóa trên ren.

**Mạng có nhìn đúng chỗ hỏng không?** Kiểm tra sau khi chấm, không đổi kết quả: 83/85 lỗi đo được vượt ngưỡng bề mặt,
và cả 83 có pixel đáng ngờ nhất nằm trong vùng lỗi được đánh dấu hoặc cách không quá 5 pixel. Che vùng lỗi đi thì chỉ
còn 8/85 ảnh vượt ngưỡng, gần bằng tỉ lệ giữ nhầm trên mẫu tốt.

### Kết quả này chưa chứng minh điều gì

- **Tỉ lệ sót thật có thể tới 7,1%** (cận trên 95%), vì chỉ có 87 lỗi.
- **Giữ nhầm 3/21 là 14%, cao hơn mức 10% mong muốn.** 21 mẫu quá ít để biết con số thật.
- **Chỉ đúng với bốn kiểu lỗi đã học.** Lỗi trong bộ ảnh do người tạo ra, các ảnh cùng loại khá giống nhau. Kiểu lỗi mới
  chưa được thử với các mạng này.
- **Hai nửa không độc lập hoàn toàn:** việc tìm con bị chụp hai lần làm bằng mắt. `cut` và `hole` không có cặp nào đáng
  ngờ, và 12 trong 21 lỗi bắt thêm thuộc hai loại này.
- **Mạng giao đi sẽ học đủ 87 lỗi**, nên không còn ảnh lỗi nào để chấm chính nó. Kết quả trên là của sáu mạng chỉ học
  một nửa.

## 9. Mạng giao đi và tốc độ khi có ảnh màu (`cable_gland`)

Mục này nói về mạng giao đi đầu tiên. Nó đã được thay bằng mạng ở mục 11, cùng cỡ và cùng chương trình.

Ba mạng học cả 85 lỗi thật đo được, cùng công thức đã qua cổng ở mục 8. Tạo bằng `train_network.py final`.

| | Mức | Kết quả |
|---|---|---|
| 6 con trong một khung, có ảnh màu, mọi nhân (trung vị 5 lần) | ≤ 3 s | **2,34 s** và 2,54 s ở hai lượt đo, đạt |
| Như trên, một nhân | | 9,6 s và 10,1 s |
| Như trên, chỉ đo hình dạng, đo cùng buổi | | 1,52 s |
| Một ảnh một con, không tính nạp mô hình | | 0,37 s (chỉ hình dạng: 0,25 s) |
| Một ảnh, cả nạp mô hình; bộ nhớ | | 2,8 s; 0,43 GB |
| Xác suất từng pixel, C++ so với PyTorch, cùng đầu vào, 91 mẫu tốt | ≤ 0,001 | 0,00001 |
| Điểm bề mặt cả chương trình C++ so với Python, 91 mẫu tốt | ≤ 0,001 | 0,0005 |
| Mẫu nhóm chỉnh không ra `OK`: Python / C++ | bằng nhau | 8 / 8 trên 91, đúng cùng các mẫu |

Ngưỡng: `NG` 0,421 mm, xem lại 0,363 mm, bề mặt 0,585; độ sáng của vật 86–171.

### Vấn đề gặp phải: mạng coi răng cưa là lỗi

Phép thử thêm: đặt 91 mẫu tốt nhóm chỉnh và 85 lỗi thật vào 30 khung sáu con, rồi so kết luận với lúc chụp riêng.
Lần đầu, **81/83 con tốt đang `OK` bị giữ lại**. Nguyên nhân nằm ở công cụ ghép khung, không ở chương trình: khi đổi
lưới pixel, nó lấy màu của pixel gần nhất, làm mép vật bị răng cưa. Thử riêng trên 91 mẫu tốt, chỉ đổi cách lấy màu:

| Cách lấy màu | Bị giữ vì bề mặt |
|---|---|
| Ảnh gốc | 5/91 |
| Xoay 90° | 4/91 |
| Pixel gần nhất | 89/91 |
| Nội suy bốn pixel | 4/91 |

Sau khi sửa công cụ, 5/176 con đổi kết luận giữa `OK` và không `OK`; mẫu tốt không ra `OK` là 7/91 trong khung và 8/91
khi chụp riêng. Cả 85 lỗi vẫn không ra `OK`, nhưng mạng này đã học chính các lỗi đó nên đây không phải bằng chứng về
khả năng bắt lỗi.

### Kết quả này chưa chứng minh điều gì

- **Không có số bắt lỗi của riêng mạng giao đi**, vì nó đã học mọi ảnh lỗi. Số để dẫn là 2/87 ở mục 8. Ngưỡng bề mặt
  của nó cao hơn hai nửa ở cổng (0,585 so với 0,339 và 0,350), nên lỗi mờ có thể khó bắt hơn; không còn ảnh nào để đo.
- **Mạng nhạy với chất lượng ảnh.** Đổi máy ảnh, độ phân giải hay cách nén ảnh thì phải thử lại, có thể phải học lại.
  Chương trình chỉ tự nhận ra ảnh quá tối, quá sáng hoặc sai cỡ, không nhận ra ảnh răng cưa.
- **Khung sáu con là khung ghép**, không phải ảnh băng chuyền thật: không có bóng của con này đổ lên con kia.

## 10. Lần chấm cuối trên bộ ảnh thi

### Chốt trước khi chấm

- **Code:** commit `f4bc73e`. Từ đó tới lúc chấm không đổi code, tham số hay ngưỡng.
- **Hai lần chạy, mỗi sản phẩm một lần:** `evaluate_3d.py` cho `dowel` và cho `cable_gland`, cả hai chỉ đo hình dạng.
  Bản `cable_gland` có mạng không chấm ở đây, vì mạng đã học các ảnh lỗi đó; số của nó là kết quả cổng ở mục 8.
- **Ngưỡng** đã có từ mẫu `train`, script phải tính ra đúng các số này:

| | `NG` (mm) | Xem lại (mm) | Mẫu tham chiếu |
|---|---|---|---|
| `dowel` | 0,3314 | 0,2368 | 48 |
| `cable_gland` | 0,4214 | 0,3274 | 47 |

- **Mức đề ra cho `dowel`:** không quá 3/104 lỗi ra `OK`, bằng bản trước. Khoảng 10% hàng tốt không ra `OK` là đúng thiết
  kế, tức là 2–3 con trên 26.
- **`cable_gland` không có mức đề ra.** Cổng ở mục 8 đã cho biết bản chỉ đo hình dạng sót khoảng 22/87. Ở đó ngưỡng xem
  là 0,310 mm vì lấy từ 91 mẫu; ở đây là 0,327 mm, lấy từ 68 mẫu, nên có thể sót nhiều hơn một chút.
- **Đã biết từ trước:** bộ ảnh thi của hai sản phẩm đã được chấm nhiều lần bằng các bản cũ. Kết quả vì vậy là bằng chứng
  yếu hơn một bộ ảnh hoàn toàn mới.

### Kết quả (chấm một lần, 2026-12-25)

Ngưỡng script tính ra đúng như đã chốt. Cả hai sản phẩm chấm bằng chương trình C++, chỉ đo hình dạng.

| `dowel` | `OK` (sót) | `REVIEW` | `NG` | Tổng |
|---|---|---|---|---|
| `bent` | 1 | 2 | 24 | 27 |
| `combined` | 0 | 0 | 26 | 26 |
| `contamination` | 2 | 3 | 21 | 26 |
| `cut` | 0 | 0 | 25 | 25 |
| **Lỗi** | **3** | 5 | 96 | 104 |
| **Hàng tốt** | 25 | 1 | 0 | 26 |

- **Đạt mức đề ra:** sót 3/104, bằng bản trước. Tỉ lệ sót thật có thể tới 7,3% (cận trên 95%).
- **Không loại nhầm con nào** (bản trước 1/26). Con tốt đó, `good/012`, giờ được chuyển cho người xem. Tỉ lệ loại nhầm
  thật có thể tới 10,9%, tỉ lệ bị giữ lại có thể tới 17,0%.
- Mẫu tốt của `train` không dùng để lấy ngưỡng xem: 16/178 (9%) bị giữ lại, đúng mức 10% đã định.
- Ba lỗi sót vẫn là ba lỗi cũ: `bent/014`, `contamination/019`, `contamination/021`. Điểm của chúng chỉ 0,19–0,21 mm:
  muốn bắt cả ba thì phải giữ lại 83/274 hàng tốt của `train` và `validation` (30%).

| `cable_gland`, chỉ đo hình dạng | `OK` (sót) | `REVIEW` | `NG` | Từ chối đo | Tổng |
|---|---|---|---|---|---|
| `bent` | 0 | 0 | 20 | 1 | 21 |
| `cut` | 4 | 3 | 15 | 0 | 22 |
| `hole` | 13 | 4 | 4 | 1 | 22 |
| `thread` | 13 | 6 | 3 | 0 | 22 |
| **Lỗi** | **30** | 13 | 42 | 2 | 87 |
| **Hàng tốt** | 21 | 0 | 0 | 0 | 21 |

- **Sót 30/87, tệ hơn con số 22/87 ở cổng.** Hai lần dùng cùng cách đo, cùng điểm; chỉ khác ngưỡng xem (0,327 thay vì
  0,310 mm). Tám lỗi nằm giữa hai ngưỡng đó. Kết luận vì vậy rất nhạy với ngưỡng, và 30/87 là số để dẫn cho bản chỉ
  đo hình dạng, vì ngưỡng của nó không lấy từ mẫu `validation`.
- Bản trước sót 35/87. Phần giảm đến từ việc chuyển ca gần ngưỡng cho người xem, không phải từ cách đo: AUROC vẫn 0,866.
- **Vì vậy `cable_gland` cần mạng nhìn ảnh màu.** Số của bản có mạng là 2/87 ở mục 8, chấm trên ảnh mà mạng chưa học.

### Hai bảng này không so trực tiếp được với bài báo

Các bài báo về bộ dữ liệu này chỉ được học từ hàng tốt. Bản có mạng ở đây học thêm một nửa số lỗi thật rồi chấm nửa còn
lại, nên 2/87 phải để riêng, không đặt cạnh số của họ.

## 11. Dạy mạng quen với ảnh xấu

### Vì sao phải làm

Sau khi chấm xong, mạng giao đi được thử với ảnh màu xấu đi một chút. Hình dạng giữ nguyên, 91 mẫu tốt nhóm chỉnh:

| Ảnh màu | Mẫu tốt bị giữ lại |
|---|---|
| Ảnh gốc | 8/91 |
| Tối hơn 15% hoặc 30%, hơi mờ, mờ, độ phân giải 75% | 6–8/91 |
| Sáng hơn 15%, ngả vàng nhẹ | 12/91, 11/91 |
| Làm nét | 33/91 |
| Nén JPEG mức 90, mức 70 | 44/91, 74/91 |
| Nhiễu với độ lệch chuẩn 3/255 hoặc 6/255 | **91/91** |

Máy ảnh thật luôn có nhiễu, nên bản này gần như không dùng được ở trạm. Mạng chỉ được học trên ảnh sạch, đổi sáng và
xoay. Mép răng cưa ở mục 9 là cùng một chuyện; lúc đó chỉ sửa công cụ ghép mà không thử các kiểu ảnh xấu khác.

### Cách sửa

Lúc học, một nửa số ảnh được làm xấu ngẫu nhiên: ngả màu, mờ, đổi cỡ, nhiễu, làm nét, nén JPEG, theo thứ tự bất kỳ.
Mọi thứ khác giữ nguyên: cỡ mạng, 16.000 bước, ba hạt giống, cách chia hai nửa, cách lấy ngưỡng (từ ảnh sạch).

### Mức đạt (chốt trước khi huấn luyện)

**Mạng thử:** một mạng (hạt giống 0, chấm nửa A), chỉ xem mẫu tốt nhóm chỉnh, không đọc ảnh lỗi thật nó chưa học. Đi
tiếp khi cả 12 kiểu ảnh nhẹ ở dưới giữ lại không quá 18/91, và tỉ lệ bắt vết giả vẽ trên nhóm chỉnh giảm không quá 3 điểm
phần trăm so với mạng cũ cùng hạt giống.

**Cổng, sáu mạng:**

1. Ảnh gốc: không quá 4/87 lỗi thật ra `OK` (bản cũ 2), không quá 5/21 mẫu tốt bị giữ lại, `bent` và `cut` không kém bản chỉ
   đo hình dạng.
2. Từng kiểu trong 12 kiểu ảnh nhẹ: không quá 18/91 mẫu tốt nhóm chỉnh bị giữ lại (gấp đôi mức mong muốn), và không quá 8/87
   lỗi thật ra `OK`.

- Mẫu tốt bị giữ lại tính theo nửa tệ hơn trong hai nửa, dùng ngưỡng lấy từ ảnh sạch.
- **12 kiểu nhẹ:** sáng hơn 15%, tối hơn 15%, ngả vàng, hơi mờ, làm nét, nhiễu 3/255, JPEG 90, độ phân giải 75%, răng cưa;
  và ba kiểu **không có trong lúc học**: nhòe do chuyển động 3 pixel, đổi gamma, ảnh màu lệch 2 pixel so với ảnh 3D.
- **5 kiểu nặng, chỉ công bố:** nhiễu 6/255, JPEG 70, mờ 1,2 pixel, tối hơn 30%, 0,2% pixel chết.

Không đạt điều kiện 1 thì giữ mạng cũ. Đạt 1 mà trượt 2 thì công bố đúng số đo được và hỏi chủ dự án.

**Đây là lần chấm thứ hai trên cùng 87 ảnh lỗi.** Thiết kế cũ ghi "không chạy lần hai". Chủ dự án đã đồng ý làm lại, biết rằng
kết quả là bằng chứng yếu hơn lần đầu. Kiểu ảnh xấu được chọn sau khi thấy mạng cũ hỏng trên mẫu tốt, không phải sau khi nhìn
lỗi nào bị sót. Kết quả của cả hai lần đều được giữ.

### Mạng thử (2026-12-25): đạt

Một mạng, hạt giống 0, chấm nửa A; so với mạng cũ cùng hạt giống. Số mẫu tốt nhóm chỉnh bị giữ lại, trên 91:

| Ảnh màu | Mạng cũ | Mạng mới |
|---|---|---|
| Ảnh gốc | 8 | 8 |
| Nhiễu 3/255, JPEG 90, răng cưa | 34, 35, 85 | 8, 9, 10 |
| Sáu kiểu nhẹ khác có trong lúc học | 7–12 | 7–10 |
| Ba kiểu không có trong lúc học (nhòe chuyển động, gamma, lệch 2 pixel) | 6–8 | 7–9 |
| Nặng: nhiễu 6/255, JPEG 70, mờ, tối hơn 30% | 39, 60, 5, 7 | 7, 7, 6, 11 |
| Nặng: 0,2% pixel chết | 90 | **42** |

Vết giả vẽ trên nhóm chỉnh, chỉ tính mẫu vốn ra `OK`: bắt được 64% (mạng cũ 55%), nên mạng không phải trả giá bằng khả năng
bắt lỗi. Riêng vết xước giả vẫn kém: 14/83 (mạng cũ 3/83), vì ngưỡng của một mạng đơn lẻ gần bằng 1.


### Cổng, sáu mạng (2026-12-25): đạt

Ảnh gốc, 87 lỗi thật, mỗi nửa chấm bằng mạng chưa học nó:

| Ra `OK` (sót) | Chỉ đo hình dạng | Mạng cũ (mục 8) | Mạng mới |
|---|---|---|---|
| `bent` | 0/21 | 0/21 | 0/21 |
| `cut` | 4/22 | 1/22 | 1/22 |
| `hole` | 9/22 | 1/22 | 0/22 |
| `thread` | 9/22 | 0/22 | 0/22 |
| **Tổng** | **22/87** | **2/87** | **1/87** |
| Mẫu tốt không ra `OK`, hai nửa | 0 và 0 trên 21 | 4 và 2 trên 21 | 2 và 1 trên 21 |

| Điều kiện | Mức | Kết quả |
|---|---|---|
| Ảnh gốc: lỗi thật ra `OK` | ≤ 4/87 | 1, đạt |
| Ảnh gốc: mẫu tốt không ra `OK` | ≤ 5/21 | trung bình 1,5, đạt |
| `bent` và `cut` không kém bản chỉ đo hình dạng | 0 và 4 | 0 và 1, đạt |
| 12 kiểu nhẹ: mẫu tốt nhóm chỉnh bị giữ lại, kiểu tệ nhất | ≤ 18/91 | 11 (làm nét), đạt |
| 12 kiểu nhẹ: lỗi thật ra `OK`, kiểu tệ nhất | ≤ 8/87 | 2, đạt |

Kiểu nặng, chỉ công bố:

| Ảnh màu | Mẫu tốt nhóm chỉnh bị giữ, trên 91 | Mẫu tốt `test` bị giữ, trên 21 | Lỗi ra `OK`, trên 87 |
|---|---|---|---|
| Nhiễu 6/255 | 8 | 0 | 2 |
| JPEG 70 | 10 | 2 | 2 |
| Mờ 1,2 pixel | 8 | 0 | 2 |
| Tối hơn 30% | 11 | 3 | 2 |
| 0,2% pixel chết | **81** | **17** | 1 |

**Chỗ còn yếu**

- **Nên hiểu là sót 1–2/87, không phải mạng mới giỏi gấp đôi.** Hơn kém một lỗi trên 87 nằm trong mức may rủi. `cut/017`
  chỉ vừa vượt ngưỡng trên ảnh gốc (0,63 so với 0,60) và ra `OK` ở 13 trong 17 kiểu ảnh xấu. `cut/013` bị sót ở mọi kiểu.
- **Pixel chết vẫn làm hỏng việc.** Máy ảnh có pixel chết phải được sửa pixel trước khi đưa ảnh vào. Chương trình chưa tự
  nhận ra trường hợp này.
- **Tỉ lệ sót thật có thể tới 5,3%** (cận trên 95%, tính với 1/87), hoặc 7,1% nếu tính 2/87. Lần chấm thứ hai trên cùng ảnh nên các
  số này còn hơi lạc quan.
- Ảnh xấu ở đây do máy tính tạo ra. Máy ảnh thật có thể xấu theo cách khác.

**Mẫu tốt bị giữ lại:** `good/015` (cả hai nửa) và `good/002` (một nửa), đều đã gặp ở mục 8: con đầu có ren sờn thấy rõ, con sau
không thấy hỏng.

**Mạng có nhìn đúng chỗ hỏng không?** Kiểm tra sau khi chấm, không đổi kết quả: 84/85 lỗi đo được vượt ngưỡng bề mặt, và cả 84
có pixel đáng ngờ nhất nằm trong vùng lỗi được đánh dấu hoặc cách không quá 5 pixel. Che vùng lỗi đi thì chỉ còn 4/85 ảnh
vượt ngưỡng.

### Mạng giao đi mới (2026-12-25)

Ba mạng học cả 85 lỗi thật đo được, tạo bằng `train_network.py final`. Ngưỡng `NG` 0,421 mm và xem lại 0,363 mm như cũ, ngưỡng bề
mặt 0,347. Số mẫu tốt nhóm chỉnh bị giữ lại, trên 91, dùng ngưỡng của từng mạng:

| Ảnh màu | Mạng giao đi cũ | Mạng giao đi mới |
|---|---|---|
| Ảnh gốc | 8 | 9 |
| Nhiễu 3/255, JPEG 90, làm nét, răng cưa | 91, 44, 33, 90 | 9, 10, 13, 9 |
| Năm kiểu nhẹ khác có trong lúc học | 6–12 | 8–10 |
| Ba kiểu không có trong lúc học (nhòe chuyển động, gamma, lệch 2 pixel) | 8, 9, 8 | 12, 11, 11 |
| Nặng: nhiễu 6/255, JPEG 70, mờ, tối hơn 30% | 91, 74, 6, 8 | 7, 9, 7, 10 |
| Nặng: 0,2% pixel chết | 91 | **74** |

- **Ba kiểu chưa học tăng nhẹ** (8–9 lên 11–12), vẫn quanh mức 10% đã định. Đây là cái giá của ngưỡng bề mặt thấp hơn.
- **C++ và Python cho cùng kết luận** ở cả 91 mẫu; điểm bề mặt lệch nhiều nhất 0,0006.
- **Tốc độ:** sáu con một khung 2,62 s mọi nhân, 10,2 s một nhân; một con 0,39 s. Bản cũ đo được 2,34 s và 2,54 s. Cỡ mạng không
  đổi; lần này máy vừa chạy huấn luyện ba tiếng, và bản chỉ đo hình dạng đo cùng lúc cũng chậm hơn 5–10%.
- **Sáu con trong một khung ghép:** 5/176 con đổi kết luận so với lúc chụp riêng, bằng bản cũ. Cả 85 lỗi không ra `OK`, nhưng
  mạng đã học chính các lỗi đó.
- Mạng này không có số bắt lỗi của riêng nó, như đã nói ở mục 9. Số để dẫn là 1/87 ở cổng, hoặc 2/87 khi ảnh kém đi.

## 12. Cắt ảnh sát từng con trước khi cho mạng nhìn

### Vì sao

Sáu con trong một khung mất khoảng 2,5 s khi có ảnh màu và 1,5 s khi không có. Đo riêng mạng: một ô 400 × 400 mất 0,13 s, một ô
256 × 256 mất 0,056 s. Con lớn nhất trong 300 ảnh dài 218 pixel, phần còn lại của ô 400 chỉ là khay đen. Lúc học, mạng cũng
được nhìn ô 256 pixel.

### Cách làm

Mạng chỉ nhìn ô 256 × 256 có vật ở giữa, cả khi ảnh có một con lẫn nhiều con. Con nào không vừa ô (thêm lề 8 pixel mỗi bên)
thì vẫn nhìn ô 400 như cũ, nên không con nào bị từ chối thêm. **Không huấn luyện lại.** Ngưỡng bề mặt được tính lại từ 91 mẫu tốt
nhóm chỉnh, vì điểm có thể đổi chút ít.

### Mức đạt (chốt trước khi sửa code)

1. **Tốc độ:** sáu con có ảnh màu nhanh hơn bản cũ ít nhất 0,35 s, đo xen kẽ hai bản trong cùng một buổi.
2. **Sáu mạng của cổng, ảnh gốc:** không lỗi nào ngoài `cut/013` (vốn đã sót) và `cut/017` (vốn sát ngưỡng) ra `OK`; mỗi nửa giữ
   lại không quá 5/21 mẫu tốt.
3. **Sáu mạng của cổng, 12 kiểu ảnh nhẹ:** mỗi kiểu không quá 3/87 lỗi ra `OK` và không quá 18/91 mẫu tốt nhóm chỉnh bị giữ lại.
4. **Mạng giao đi:** không quá 4/91 mẫu tốt nhóm chỉnh đổi kết luận; C++ và Python cho cùng kết luận ở mọi mẫu.
5. **Sáu con trong một khung ghép:** không quá 9/176 con đổi kết luận so với lúc chụp riêng (bản cũ 5).

Trượt bất kỳ mức nào thì giữ bản cũ và báo lại. Các ảnh lỗi ở đây chỉ để kiểm tra rằng kết quả không kém đi, không để chọn
cỡ ô hay lề. Vì vậy số để dẫn vẫn là kết quả ở mục 11.

### Kết quả (2026-12-26): đạt cả năm mức

| Điều kiện | Mức | Kết quả |
|---|---|---|
| Sáu con có ảnh màu nhanh hơn, trung vị 6 cặp đo xen kẽ | ≥ 0,35 s | 2,50 s xuống **2,01 s**; từng cặp nhanh hơn 0,43–0,63 s, đạt |
| Sáu mạng của cổng, ảnh gốc: lỗi ra `OK` | chỉ `cut/013`, `cut/017` | chỉ `cut/013`, đạt |
| Như trên: mẫu tốt không ra `OK` mỗi nửa | ≤ 5/21 | 2 và 1, như cũ, đạt |
| 12 kiểu ảnh nhẹ, kiểu tệ nhất: lỗi ra `OK`; mẫu tốt nhóm chỉnh bị giữ | ≤ 3/87; ≤ 18/91 | 2; 13 (làm nét), đạt |
| Mạng giao đi: mẫu tốt nhóm chỉnh đổi kết luận | ≤ 4/91 | 2, đạt |
| Mạng giao đi: C++ và Python cùng kết luận | mọi mẫu | 91/91, đạt |
| Sáu con trong một khung ghép: đổi kết luận so với chụp riêng | ≤ 9/176 | 2 (bản cũ 5), đạt |

Một nhân: 9,30 s xuống 7,42 s. `measure_speed.py` chạy riêng sau đó cho 1,95 s và 7,78 s; một con 0,30 s (trước 0,39 s). Chỉ đo hình dạng, cùng buổi: 1,56 s; vậy phần ảnh màu giờ tốn 0,45 s thay vì 0,94 s. Ngưỡng mới của mạng
giao đi: xem lại 0,340 mm, bề mặt 0,456.

Mạng giao đi với ảnh xấu, số mẫu tốt nhóm chỉnh bị giữ lại trên 91: ảnh gốc 9; 12 kiểu nhẹ 8–12; nhiễu 6/255, JPEG 70, mờ, tối hơn 30%:
8, 8, 7, 10; 0,2% pixel chết 62.

### Lỗi tìm được trên đường đi: card đồ họa tính bớt chính xác

Lần đóng gói đầu tiên bị bước tự kiểm tra chặn lại: điểm bề mặt của C++ lệch 0,0014 so với Python (mức cho phép 0,001), và một con ngay
ngưỡng đổi kết luận. C++ đúng. PyTorch mặc định cho card đồ họa tính tích chập bằng số thực rút gọn (TF32); tính bằng CPU hoặc bằng số
64 bit thì ra đúng như C++. Sửa ở `appearance.probability`, không nới mức kiểm tra. Độ lệch lớn nhất giờ là 0,0000014, trước đó ở mục 11 là
0,0005. Kết quả chấm ở mục 8 và 11 được tính trước khi sửa. Sáu mạng với ô 256 được chấm cả trước và sau khi sửa: số lỗi sót và số mẫu tốt bị giữ
trên ảnh gốc như nhau.

### Điều mới biết: sát ngưỡng thì kết luận chưa ổn định

Dời ô ảnh một pixel theo bốn hướng, giữ nguyên ngưỡng:

| | Nhìn cả ảnh | Nhìn ô 256 |
|---|---|---|
| Lỗi thật đổi kết luận, sáu mạng của cổng | 1/85 (`cut/017`) | 1/85 (`cut/017`) |
| Mẫu tốt nhóm chỉnh đổi kết luận, mạng giao đi | 2/91 | 4/91 |

Có con điểm nhảy từ 0,004 tới 0,66 chỉ vì một pixel. Chuyện này có từ trước, không phải do ô nhỏ. 84 lỗi còn lại không đổi ở hướng nào.
Hệ quả: `cut/017` không được coi là chắc chắn bắt được, nên số để dẫn là sót 1–2/87. Hướng sửa có thể thử sau: cho mạng nhìn hai ba lần, mỗi
lần lệch một chút, rồi lấy trung bình; đổi lại thì chậm hơn.

## 13. Khớp hình bằng một phần tư số điểm

### Vì sao

Sáu `cable_gland`, chỉ đo hình dạng, mất 1,5 s. Trong phần khớp tinh, 74% thời gian CPU là khớp hình (ICP) với 20 mẫu. Bản nháp chỉ
dùng một phần số điểm **lúc khớp**, phép đo sau đó vẫn dùng đủ điểm. Thử trên mẫu tốt của `validation`:

| Điểm dùng để khớp | 6 `cable_gland` | 6 `dowel` | Điểm số lệch, mốc 95% (`cable_gland`, `dowel`) |
|---|---|---|---|
| Tất cả (nay) | 1,52 s | 0,64 s | |
| 1/2 | 1,10 s | | 0,011 và 0,010 mm |
| **1/4 (chọn)** | **0,97 s** | **0,54 s** | 0,017 và 0,009 mm |
| 1/8 | 0,89 s | | 0,014 và 0,010 mm |
| Gộp điểm theo ô 1 mm | 1,06 s | | 0,017 và 0,034 mm |

Chọn 1/4: từ 1/8 trở đi chỉ nhanh thêm 0,08 s. Mức lệch cỡ sai số khi đo lại cùng một con (0,012–0,022 mm).

### Mức đạt (chốt trước khi sửa code)

| # | Điều kiện | Mức | Nay | Lấy từ đâu |
|---|---|---|---|---|
| 1 | 6 `cable_gland` có ảnh màu, đo xen kẽ bản cũ và mới | ≤ 1,6 s | 2,0 s | ước tính 1,45 s, thêm 10% |
| 2 | `speed_gate` cho từng sản phẩm, trên lỗi giả và mẫu tốt của `train` | nhận | | quy tắc cũ: bắt lỗi giảm ≤ 2 điểm %, giữ nhầm tăng ≤ 3 điểm % |
| 3 | `dowel`, bộ `test`: lỗi ra `OK`; hàng tốt không ra `OK` | ≤ 3/104; ≤ 4/26 | 3; 1 | không được kém đi. Hiện không con nào nằm trong ±0,02 mm quanh ngưỡng |
| 4 | Sáu mạng của cổng, ảnh gốc: lỗi ra `OK`; mẫu tốt bị giữ mỗi nửa | ≤ 2/87; ≤ 5/21 | 1; 2 và 1 | `cut/017` vốn đã lúc bắt lúc sót |
| 5 | Như trên, từng kiểu trong 12 kiểu ảnh kém nhẹ | ≤ 3/87; ≤ 18/91 | 2; 13 | như mục 12 của bản ghi |
| 6 | C++ và Python: lệch điểm; kết luận | ≤ 0,001 mm; giống hệt | 0,0001 | 0,001 mm bằng khoảng 1% khoảng cách giữa hai ngưỡng |
| 7 | Con đổi kết luận khi nằm trong khung sáu con | ≤ 9/176 | 2 | như mục 12 của bản ghi |

`cable_gland` chỉ đo hình dạng (nay sót 30/87) chỉ công bố, không có mức: 12 lỗi nằm trong ±0,02 mm quanh ngưỡng, nên số này
chắc chắn sẽ nhảy.

Trượt mức nào thì dừng và giữ bản cũ. Bộ ảnh `test` được dùng thêm một lần, chỉ để kiểm tra rằng kết quả không kém đi; không tham số
nào được chọn từ đó.

### Kết quả

Mô hình mới, ngưỡng tính lại từ mẫu tốt theo đúng cách cũ:

| Ngưỡng (mm), cũ → mới | `dowel` | `cable_gland` |
|---|---|---|
| Loại (`NG`) | 0,331 → 0,329 | 0,421 → 0,422 |
| Cần người xem (`REVIEW`) | 0,237 → 0,236 | 0,327 → 0,343 |

**Điều kiện 2, trên lỗi giả và mẫu tốt của `train`: nhận cả hai sản phẩm.** Hai bản đo trong cùng một buổi sáng.

| Cũ → mới | `dowel` | `cable_gland` (chỉ hình dạng) |
|---|---|---|
| Sáu sản phẩm một khung | 0,60 → 0,53 s | 1,37 → 0,94 s |
| Như trên, một nhân CPU | 2,33 → 1,87 s | 5,95 → 4,34 s |
| Lỗi giả bị bắt | 92,6 → 92,7% | 55,4 → 54,1% |
| Như trên, chỉ tính lỗi đặt lên mẫu vốn ra `OK` | 967 → 967/1.054 | 326 → 330/629 |
| Mẫu tốt không dùng lấy ngưỡng bị giữ | 16 → 16/178 | 9 → 8/126 |

`cable_gland` bắt lỗi giả giảm 1,3 điểm %, trong mức cho phép 2 điểm. Cả phần giảm nằm ở lỗi đặt lên ba mẫu vốn đã bị giữ dù chưa có
lỗi nào (51 → 38/51); trên mẫu vốn ra `OK`, bản mới bắt nhiều hơn 4 lỗi.

**Điều kiện 4 và 5, sáu mạng của cổng: đạt.** Không huấn luyện lại, mỗi mạng vẫn chỉ chấm nửa nó chưa học (`train_network.py recheck`).

| | Mức | Cũ | Mới |
|---|---|---|---|
| Ảnh gốc: lỗi ra `OK` | ≤ 2/87 | 1 (`cut/013`) | 1 (`cut/013`) |
| Ảnh gốc: mẫu tốt không ra `OK`, mỗi nửa | ≤ 5/21 | 2 và 1 | 2 và 1 |
| 12 kiểu ảnh nhẹ, kiểu tệ nhất: lỗi ra `OK` | ≤ 3/87 | 2 | 2 |
| Như trên: mẫu tốt nhóm chỉnh bị giữ | ≤ 18/91 | 13 | 12 |

`cut/017` vẫn sát ngưỡng: lọt ở 11 trên 17 kiểu ảnh đã đổi (trước 13), nên số để dẫn vẫn là sót 1–2/87. Đây là lần thứ ba chấm trên cùng
các ảnh lỗi, chỉ để biết bản mới có kém đi không.

**Điều kiện 1 và 7, mạng giao đi đóng gói lại: đạt.** Ngưỡng người xem: hình dạng 0,351 mm, bề mặt 0,527. C++ và Python cùng kết luận ở
91/91 mẫu, giữ lại 9.

| | Mức | Cũ | Mới |
|---|---|---|---|
| Sáu con có ảnh màu, trung vị 6 cặp đo xen kẽ | ≤ 1,6 s | 1,86 s | **1,34 s** |
| Như trên, một nhân CPU | | 7,58 s | 5,76 s |
| Con đổi kết luận khi nằm trong khung sáu con | ≤ 9/176 | 2 | 2 |

Hai con đổi kết luận đều là mẫu tốt, từ `REVIEW` sang `OK`; cả 85 lỗi đều bị giữ, trong khung cũng như chụp riêng. Các mạng này đã học
85 lỗi đó, nên số ấy không phải khả năng bắt lỗi.

Mạng giao đi với ảnh xấu, số mẫu tốt nhóm chỉnh bị giữ lại trên 91: ảnh gốc 9; 12 kiểu nhẹ 7–12; nhiễu 6/255, JPEG 70, mờ, tối hơn 30%:
7, 8, 7, 9; 0,2% pixel chết 54 (trước 62). Dời ô ảnh một pixel: 3/91 mẫu tốt và 1/85 lỗi (`cut/017`) đổi kết luận.

**Điều kiện 3 và 6, bộ ảnh `test`, mỗi sản phẩm một lần: đạt.**

| | Mức | Cũ | Mới |
|---|---|---|---|
| `dowel`: lỗi ra `OK` | ≤ 3/104 | 3 | 3, vẫn ba con cũ |
| `dowel`: hàng tốt không ra `OK` | ≤ 4/26 | 1 | 1 |
| C++ và Python, 404 ảnh `dowel` và 307 ảnh `cable_gland`: lệch điểm | ≤ 0,001 mm | 0,0001 | 0,0001 |
| Như trên: kết luận theo cùng một ngưỡng | giống hệt | giống hệt | giống hệt |
| `cable_gland` chỉ đo hình dạng: lỗi ra `OK` | không đặt mức | 30/87 | 32/87 |

Với `dowel` chỉ `cut/018` đổi, từ `NG` sang `REVIEW`. Với `cable_gland`, `hole/004` và `thread/013` từ `REVIEW` sang `OK`, `thread/015` từ
`REVIEW` sang `NG`. Lấy cùng một ngưỡng 0,327 mm thì bản cũ sót 30, bản mới sót 29, nên phần kém đi đến từ ngưỡng chứ không phải từ
điểm số.

**Kém đi trên lỗi giả của nhóm `validation`, `cable_gland` chỉ đo hình dạng:** tính trên 21 mẫu vốn ra `OK`, 229 xuống 217 trên 357 lần
thử (64,1% xuống 60,8%), chủ yếu ở vết lõm và chỗ lồi nông. `dowel`: 476 xuống 475 trên 527. Điều kiện 2 chỉ xét nhóm `train`, ở đó
`cable_gland` giảm 1,3 điểm % nên đạt; nếu xét nhóm này thì đã vượt mức 2 điểm %. Vẫn nhận bản mới, vì mức đạt đã chốt trước trên nhóm
`train`, và mô hình giao đi dùng thêm ảnh màu với kết quả trên lỗi thật không đổi. Số mới được ghi trong README.

**Tốc độ, đo cả bảng trong một buổi khi máy rảnh:**

| | Một con | Sáu con | Sáu con, một nhân | Nạp mô hình | Bộ nhớ |
|---|---|---|---|---|---|
| `dowel` | 0,08 s | 0,52 s | 1,87 s | 0,53 s | 0,29 GB |
| `cable_gland`, hình dạng | 0,15 s | 0,93 s | 4,33 s | 1,95 s | 0,42 GB |
| `cable_gland`, có ảnh màu | 0,21 s | 1,31 s | 5,77 s | 2,41 s | 0,48 GB |

README cũ ghi `dowel` 0,82 s, có lẽ vì lần đó đo lúc máy nóng: bản cũ đo lại sáng nay được 0,60 s.

### Đã thử và bỏ: cho mạng nhìn vài lần để ổn định hơn

91 mẫu tốt nhóm chỉnh, dời ảnh một pixel theo bốn hướng, mạng giao đi: hiện 4 con đổi kết luận. Ba mạng nhìn lệch nhau: 5 và 7. Mỗi
mạng nhìn hai lần hoặc bốn lần rồi lấy trung bình: vẫn 4. Không cách nào giảm được số con đổi kết luận.

## 14. Ảnh màu giúp bắt vết lõm và cục lồi nhỏ được bao nhiêu

### Vì sao

Bộ ảnh `test` không có vết lõm hay cục lồi nào, chỉ có cong, khuyết, thủng và hỏng ren. Trên lỗi giả, riêng phép đo hình dạng hay sót
loại này. Bản giao đi còn có mạng nhìn ảnh màu, nhưng chưa ai đo nó với loại lỗi này.

Lỗi giả từ trước tới nay chỉ dời điểm 3D, ảnh màu giữ nguyên. Vết lõm thật thì chỗ đó đổi hướng nên sáng tối khác đi.

### Cách đo (chốt trước khi đo)

- **Mẫu:** các mẫu `validation` đo được của `cable_gland`. Mạng chưa học mẫu nào trong đó, nhưng ngưỡng có lấy từ chúng.
- **Lỗi:** `dent`, `bump` (thành đứng), `hollow`, `bulge` (chỏm cầu trơn), sâu hoặc cao 1 mm, Ø 2, 3, 4, 6 mm. Mỗi cỡ một lỗi trên mỗi mẫu, vị
  trí ngẫu nhiên, cùng hạt giống với `characterize_3d.py`.
- **Ba cách kiểm tra trên cùng các lỗi đó:**
  1. chỉ đo hình dạng (mô hình `inspector_cpp`);
  2. mô hình giao đi, ảnh màu giữ nguyên: trường hợp xấu nhất, camera không thấy gì;
  3. mô hình giao đi, ảnh màu được tô lại sáng tối.
- **Tô sáng tối:** trên mỗi ảnh, khớp độ sáng theo hướng bề mặt bằng một hàm bậc nhất, rồi nhân màu với tỉ lệ độ sáng mới trên cũ. Thử trên 13
  mẫu `train`: hàm này giải thích 51–68% độ sáng của những pixel không dùng để khớp. Không có bóng đổ và ánh loá.
- **Số chính:** tỉ lệ lỗi không ra `OK`, chỉ tính trên mẫu vốn ra `OK` với chính cách kiểm tra đó.
- **Không có mức đạt.** Đo một lần, công bố dù ra sao; không chỉnh ngưỡng, mạng hay cách tô theo kết quả.

Biết trước khi đo:

- Lúc huấn luyện, mạng đã gặp `dent` và `hollow` giả (trên mẫu khác, ảnh màu giữ nguyên), nên hai loại này có lợi thế. `bump` và `bulge` thì chưa.
- Thành đứng của `dent` và `bump` tạo một viền sáng tối gắt hơn vết lõm thật. `hollow` và `bulge` gần thật hơn.
- Ít mẫu, nên số của từng cỡ dao động nhiều; số gộp đáng tin hơn.

### Kết quả lần 1 (2026-12-26): ảnh sạch, một con mỗi ảnh

Lỗi không ra `OK`, trên mẫu vốn ra `OK`. Phần chỉ đo hình dạng ra đúng số đã công bố ở các cỡ trùng nhau.

| Lỗi sâu hoặc cao 1 mm | Chỉ đo hình dạng | Ảnh màu giữ nguyên | Ảnh màu tô sáng tối |
|---|---|---|---|
| `dent`, Ø 2, 3, 4, 6 mm | 7, 13, 14, 17/21 | 10, 12, 13, 15/19 | 18, 19, 19, 19/19 |
| `bump`, Ø 2, 3, 4, 6 mm | 0, 11, 15, 16/21 | 7, 11, 13, 14/19 | 17, 18, 18, 19/19 |
| `hollow`, Ø 2, 3, 4, 6 mm | 0, 5, 7, 13/21 | 3, 7, 9, 13/19 | 16, 17, 17, 17/19 |
| `bulge`, Ø 2, 3, 4, 6 mm | 0, 0, 2, 11/21 | 0, 3, 9, 11/19 | 14, 17, 17, 18/19 |
| Riêng chỏm cầu trơn | 38/168 (23%) | 55/152 (36%) | **133/152 (88%)** |

Khi chưa có lỗi, mô hình có mạng giữ lại 4/23 mẫu, phép đo hình dạng 2/23.

**Chưa nên tin con số 88%.** Xem ảnh các ca bị bắt và bị sót thì thấy ba chỗ khác xa điều kiện sản xuất:

1. Lỗi sâu 1 mm là quá rõ, nhất là khi chỉ rộng 2 mm.
2. Vị trí lỗi trên một mẫu giống nhau ở mọi cỡ, vì dùng chung hạt giống. Vậy thật ra chỉ có 19 vị trí, không phải 152 lần thử độc lập.
3. Ảnh chụp sạch, mỗi ảnh một con.

### Cách đo lần 2: giống sản xuất hơn (chốt trước khi đo)

- **Mẫu:** cả 91 mẫu tốt nhóm chỉnh. Mạng chưa học mẫu nào, nhưng ngưỡng lấy từ chúng.
- **Khung:** sáu con một khung như trên băng chuyền, mỗi con xoay một góc vuông khác nhau, chung một camera. Mỗi khung chịu một trong 12 kiểu
  ảnh kém nhẹ ở mục 11, lần lượt từng kiểu.
- **Lỗi:** chỉ chỏm cầu trơn (`hollow`, `bulge`), sâu 0,3, 0,5 và 1 mm, Ø 2, 4 và 6 mm. Mỗi loại trên 45 hoặc 46 con, vị trí bốc lại mỗi lần.
- **Vết không đáng kể:** một lượt thêm vết sâu 0,05 mm, Ø 4 hoặc 6 mm. Nếu lượt này cũng bị giữ nhiều thì máy đang bắt dấu vết của cách tô chứ
  không phải bắt lỗi, và kết quả của các cỡ khác không có giá trị.
- Cách tô sáng tối giữ y như lần 1. Tính trên con vốn ra `OK` trong đúng khung đó khi chưa có lỗi. So với phép đo chỉ hình dạng trên cùng các khung.
- **Không có mức đạt.** Đo một lần, công bố dù ra sao; không chỉnh ngưỡng, mạng hay cách tô theo kết quả. Dự đoán: thấp hơn lần 1.

### Kết quả lần 2 (2026-12-26): sáu con một khung, ảnh kém nhẹ, lỗi nông

Lỗi không ra `OK`, trên con vốn ra `OK` trong cùng khung:

| Chỏm cầu trơn, gộp Ø 2, 4, 6 mm | Chỉ đo hình dạng | Hình dạng và ảnh màu |
|---|---|---|
| Sâu hoặc cao 1 mm | 52/255 (20%) | **178/252 (71%)** |
| 0,5 mm | 5/255 (2%) | 74/252 (29%) |
| 0,3 mm | 0/255 | 16/252 (6%) |
| Vết không đáng kể 0,05 mm | 0/85 | 0/84 |
| Con bị giữ khi chưa có lỗi | 6/91 | 7/91 |

- **Phép thử hợp lệ:** không vết 0,05 mm nào bị giữ, nên máy không bắt nhầm dấu vết của cách tô.
- **Ảnh màu giúp nhiều,** nhất là với vết hẹp: Ø 2 mm, sâu 1 mm, đo hình dạng gần như không thấy (2/85), có ảnh màu bắt được 60/84.
- **Vết nông hơn 1 mm thì phần lớn vẫn lọt.** Đây là điểm yếu thật của bản giao đi. Số sót 1/87 không nói lên điều này, vì bộ ảnh thi
  không có vết lõm nào.
- Kiểu ảnh kém ảnh hưởng không rõ: 24% (ngả vàng) tới 50% (mờ), nhưng mỗi kiểu chỉ có một hoặc hai khung.
- Xem ngẫu nhiên các ca bị sót: nhiều vết nằm sát cạnh hoặc trên vành tối. Nhưng có vết nằm giữa mặt phẳng, mắt người nhìn thấy, mà máy vẫn
  cho qua.

**Nguyên nhân có thể, chưa kiểm chứng:** lúc huấn luyện, lỗi lõm giả được đặt lên bản đồ lệch nhưng ảnh màu giữ nguyên. Mạng vì vậy chưa bao
giờ được dạy rằng vết lõm làm bề mặt đổi sáng tối.

**Giới hạn:** sáng tối là ước tính, không có bóng đổ và ánh loá. Khung là khung ghép, ảnh kém là do phần mềm. Chưa có vết lõm thật nào để
đối chiếu.

## 15. Dạy mạng rằng vết lõm làm đổi sáng tối

### Vì sao

Mục 14 cho thấy phần lớn vết lõm nông hơn 1 mm vẫn lọt. Trong lúc dạy có hai chỗ khiến mạng không học được loại này:

1. Lỗi lõm giả chỉ đổi bản đồ lệch, ảnh màu giữ nguyên.
2. Lỗi nào làm bản đồ lệch tăng dưới 0,2 mm thì bị bỏ, vì khi đó không hiện trên đầu vào nào (mục 2: 47% `dent`, 70% `hollow`).

### Cách sửa

- Ảnh màu của `dent` và `hollow` giả lúc dạy được tô sáng tối như mục 14, độ gắt nhân ngẫu nhiên 0,7–1,3.
- Lỗi được dạy khi hiện rõ trên ít nhất một đầu vào: bản đồ lệch tăng hơn 0,2 mm như cũ, hoặc ít nhất 25 pixel sáng lên hay tối đi 15 mức
  trên 255.
- Mọi thứ khác giữ nguyên: cỡ mạng, 16.000 bước, cách làm xấu ảnh, cách chia hai nửa, cách lấy ngưỡng. `bulge` (cục lồi) cố ý không được dạy, để
  xem mạng có hiểu rộng hơn bài học không.

### Mạng thử: cách chấm và mức đạt (chốt trước khi huấn luyện)

Hai mạng hạt giống 0, mỗi mạng học một nửa số lỗi thật. So với hai mạng cũ cùng hạt giống, chấm lại cùng lúc bằng cùng một cách. **Không thay mô
hình giao đi.**

Vết lõm được chấm trong khung sáu con như lần 2 của mục 14, dưới ba kiểu sáng:

- **như lúc dạy:** hàm bậc nhất theo hướng bề mặt;
- **đèn mờ** (chưa dạy): độ sáng đổi ít hơn hẳn, tỉ lệ lấy căn bậc hai;
- **bề mặt bóng** (chưa dạy): cộng thêm vệt loá theo góc phản xạ.

Chỉ hai kiểu chưa dạy được tính vào mức đạt. Nếu chấm bằng đúng kiểu đã dạy thì chỉ chứng minh được mạng thuộc bài.

| # | Điều kiện | Mức |
|---|---|---|
| 1 | Lỗi thật, ảnh gốc: lỗi ra `OK`; mẫu tốt `test` bị giữ | nhiều hơn mạng cũ không quá 1/87; ≤ 5/21 mỗi nửa |
| 2 | Lỗi thật, từng kiểu trong 12 kiểu ảnh nhẹ: lỗi ra `OK`; mẫu tốt nhóm chỉnh bị giữ | nhiều hơn mạng cũ không quá 2/87; ≤ 18/91 |
| 3 | Vết lõm và cục lồi, hai kiểu sáng chưa dạy, gộp hai mạng | sâu 0,5 mm bắt thêm ít nhất 15 điểm %; sâu 1 mm không kém đi |
| 4 | Trong khung: vết 0,05 mm bị giữ; mẫu tốt bị giữ | ≤ 3 trên khoảng 84; ≤ 14/91, từng mạng, từng kiểu sáng |

Đạt cả bốn thì đề nghị làm đủ sáu mạng và chạy cổng. Trượt mức nào thì công bố và dừng. Đây là lần thứ tư các ảnh lỗi thật được chấm.

### Kết quả mạng thử (2026-12-26): trượt điều kiện 3, không dùng

Nhờ tô sáng tối, số lỗi `dent` và `hollow` giả dạy được tăng từ 168 lên 373 trên 412. Hai mạng học 44 phút.

| # | Điều kiện | Mức | Mạng cũ | Mạng thử | |
|---|---|---|---|---|---|
| 1 | Lỗi thật, ảnh gốc: lỗi ra `OK` | ≤ mạng cũ + 1 | 2/87 | 1/87 | đạt |
| 1 | Mẫu tốt `test` bị giữ, mỗi nửa | ≤ 5/21 | 1 và 0 | 2 và 0 | đạt |
| 2 | 12 kiểu nhẹ, kiểu tệ nhất: lỗi ra `OK` | ≤ mạng cũ + 2 | 2/87 | 2/87 | đạt |
| 2 | 12 kiểu nhẹ, kiểu tệ nhất: mẫu tốt bị giữ | ≤ 18/91 | 15 | 13 | đạt |
| 3 | Vết sâu 0,5 mm, hai kiểu sáng chưa dạy | ≥ mạng cũ + 15 điểm % | 247/972 (25%) | 290/984 (29%) | **trượt, chỉ thêm 4 điểm** |
| 3 | Vết sâu 1 mm, như trên | không kém đi | 587/972 (60%) | 623/984 (63%) | đạt |
| 4 | Vết 0,05 mm bị giữ, từng mạng, từng kiểu sáng | ≤ 3 | 0 | 0 và 1 | đạt |
| 4 | Mẫu tốt trong khung bị giữ | ≤ 14/91 | 11 và 9 | 10 và 8 | đạt |

Theo quy tắc đã chốt thì dừng ở đây. Code huấn luyện trở lại như cũ, mô hình giao đi không đổi. Phần tô ba kiểu sáng được giữ, vì phép đo dùng tới.
Cách chấm bằng Python được kiểm tra trước: trên mô hình giao đi, nó cho đúng cả 1.001 kết luận mà chương trình C++ đã cho.

### Vì sao dạy thêm không giúp nhiều

Xem sau khi đã có kết quả, chỉ để giải thích. Với mỗi vết, đếm xem 25 pixel đổi nhiều nhất sáng lên hay tối đi ít nhất bao nhiêu mức trên 255:

| Vết lõm hoặc lồi làm ảnh đổi | Mạng cũ bắt | Mạng thử bắt |
|---|---|---|
| dưới 8 mức | 1% | 2% |
| 8–15 | 5% | 8% |
| 15–25 | 28% | 34% |
| 25–40 | 52% | 54% |
| 40–60 | 82% | 87% |
| trên 60 | 84% | 87% |

Vết sâu 0,5 mm chỉ làm ảnh đổi 10–25 mức (trung vị, tùy kiểu sáng), trên nền sáng trung bình khoảng 115. Vậy **phỏng đoán ở mục 14 chỉ đúng một
phần nhỏ**: thiếu bài học không phải nguyên nhân chính, mà là vết lõm gần như không hiện trên ảnh. Ở nhà máy, cách sửa nên thử trước là đổi đèn, ví dụ
chiếu xiên thấp để vết lõm đổ bóng, chứ không phải dạy mạng thêm. Dự án này chưa thử được, vì bộ ảnh chỉ có một kiểu đèn.

### Mô hình giao đi dưới ba kiểu sáng

| Chỏm cầu trơn, sâu hoặc cao | Khớp theo ảnh | Đèn mờ | Bề mặt bóng |
|---|---|---|---|
| 1 mm | 178/252 (71%) | 125/252 (50%) | 192/252 (76%) |
| 0,5 mm | 74/252 (29%) | 29/252 (12%) | 110/252 (44%) |
| 0,3 mm | 16/252 (6%) | 1/252 (0%) | 31/252 (12%) |
| 0,05 mm | 0/84 | 0/84 | 0/84 |

Bảng này lấy từ chương trình C++ (`characterize_colour.py --frames`). Gộp ba kiểu sáng: vết làm ảnh đổi từ 40 mức trở lên bị bắt 292/348 (84%), dưới 15
mức chỉ 45/880 (5%). Riêng cách đếm theo mức đổi sáng, và việc chấm hai mạng thử, làm bằng script tạm không kèm trong repo.

## 16. Bớt hàng tốt phải xem lại: từ 10% xuống 5%

### Vì sao và chọn thế nào

Chủ dự án muốn người phải xem lại càng ít càng tốt. Mức này là một con số duy nhất (`review_share`): phần mẫu tốt ở nhóm chỉnh được phép
không ra `OK`. Mạng và phép đo giữ nguyên, chỉ ngưỡng đổi. Bảng dưới chấm sáu mạng của cổng trên lỗi thật, mỗi mạng chỉ chấm nửa nó
chưa học, và `dowel` bằng điểm số đã có:

| Mức | `cable_gland` có ảnh màu: lỗi ra `OK` | Như trên, 12 kiểu ảnh kém nhẹ, kiểu tệ nhất | `dowel`: lỗi ra `OK` |
|---|---|---|---|
| 10% (cũ) | 1/87 | 2/87 | 3/104 |
| **5% (chọn)** | **1/87** | **2/87** | **3/104** |
| 3% | 1/87 | 2/87 | 4/104 |
| 2% | 4/87 | 5/87 | 6/104 |
| 1% | 4/87 | 5/87 | 9/104 |

Ngưỡng dựa trên ít mẫu tốt (91 và 96), nên một nhóm chỉnh khác sẽ cho ngưỡng khác. Bốc lại nhóm chỉnh 1.000 lần, số lỗi ra `OK` trung bình
và mốc 95%:

| Mức | `cable_gland` có ảnh màu | `dowel` |
|---|---|---|
| 10% | 1,0; ≤ 1 | 3,0; ≤ 3 |
| **5%** | 1,5; ≤ 4 | 3,3; ≤ 4 |
| 3% | 2,6; ≤ 8 | 4,4; ≤ 9 |

Mức 3% trông cũng tốt trên bộ ảnh này, nhưng nằm sát chỗ số lỗi lọt tăng vọt. Chủ dự án chọn 5%.

**Điểm yếu của cách chọn này:** các mức được so trên chính ảnh lỗi `test`, lần thứ năm chúng được dùng. Vì vậy số 1/87 và 3/104 không còn là
phép thử độc lập cho mức 5%, và có thể hơi đẹp hơn thực tế.

### Quy tắc (chốt trước khi đóng gói lại)

| # | Điều kiện | Mức | Đã biết trước chưa |
|---|---|---|---|
| 1 | `train_network.py recheck`: lỗi ra `OK`; mẫu tốt mỗi nửa; 12 kiểu ảnh kém | ≤ 2/87; ≤ 5/21; ≤ 3/87 và ≤ 18/91 | rồi, từ bảng trên |
| 2 | `dowel`, chương trình C++: lỗi ra `OK`; hàng tốt không ra `OK` | ≤ 3/104; ≤ 4/26 | rồi |
| 3 | Mạng giao đi: C++ và Python cùng kết luận trên nhóm chỉnh | 91/91 | chưa |
| 4 | Con đổi kết luận khi nằm trong khung sáu con | ≤ 9/176 | chưa |

Trượt mức nào thì giữ mức 10%. Lỗi giả lập, vết lõm và bản chỉ đo hình dạng của `cable_gland` sẽ kém đi, vì ngưỡng cao hơn; các số đó đo lại
và công bố, không đặt mức.

### Kết quả (2026-12-26): đạt cả bốn điều kiện, dùng mức 5%

Ngưỡng cần người xem, cũ → mới: `dowel` 0,236 → 0,253 mm; `cable_gland` chỉ đo hình dạng 0,343 → 0,351 mm; mô hình giao đi 0,351 → 0,384 mm và
điểm bề mặt 0,527 → 0,665. Ngưỡng `NG` không đổi.

| # | Điều kiện | Mức | 10% | 5% |
|---|---|---|---|---|
| 1 | Sáu mạng của cổng, ảnh gốc: lỗi ra `OK` | ≤ 2/87 | 1 | 1 (`cut/013`) |
| 1 | Mẫu tốt không ra `OK`, mỗi nửa | ≤ 5/21 | 2 và 1 | 2 và 0 |
| 1 | 12 kiểu ảnh kém nhẹ, kiểu tệ nhất: lỗi ra `OK`; mẫu tốt nhóm chỉnh bị giữ | ≤ 3/87; ≤ 18/91 | 2; 12 | 2; 9 |
| 2 | `dowel`: lỗi ra `OK`; hàng tốt không ra `OK` | ≤ 3/104; ≤ 4/26 | 3; 1 | 3; 1 |
| 3 | Mạng giao đi: C++ và Python cùng kết luận | 91/91 | 91 | 91, giữ lại 3 |
| 4 | Con đổi kết luận khi nằm trong khung sáu con | ≤ 9/176 | 2 | 3 |

- **Mô hình giao đi giữ 3/91 (3%) chứ không phải 5%:** hai loại điểm dùng chung một thứ hạng, nới thêm một bậc thì số bị giữ nhảy từ 3 lên 5.
- Điều kiện 4: một con tốt từ `REVIEW` sang `OK`, hai con từ `OK` sang `REVIEW` và `NG`. Cả 85 lỗi đều bị giữ, nhưng các mạng này đã học
  chúng nên số ấy không phải khả năng bắt lỗi.

**Phần kém đi, đúng như dự đoán:**

| | 10% | 5% |
|---|---|---|
| `cable_gland` chỉ đo hình dạng: lỗi ra `OK` | 32/87 | 34/87 (thêm `hole/001`, `hole/020`) |
| Lỗi giả trên `validation`, mẫu vốn ra `OK`: `dowel` | 475/527 (90%) | 460/527 (87%) |
| Như trên, `cable_gland` chỉ đo hình dạng | 217/357 (61%) | 215/357 (60%) |
| `cut/017` lọt, trên 17 kiểu ảnh đã đổi | 11 | 13 |
| `thread/012` lọt, như trên | 0 | 3 (hai kiểu nặng, một kiểu nhẹ) |

**Vết lõm và cục lồi trơn trong khung sáu con, mô hình giao đi** (cách đo như mục 14 và 15, chương trình C++):

| Không ra `OK`, trên con vốn ra `OK` | 10% | 5% |
|---|---|---|
| 1 mm: khớp theo ảnh; đèn mờ; bề mặt bóng | 71%; 50%; 76% | 67%; 47%; 73% |
| 0,5 mm, như trên | 29%; 12%; 44% | 26%; 10%; 39% |
| 0,3 mm, như trên | 6%; 0%; 12% | 5%; 0%; 9% |
| Chỉ đo hình dạng: 1 mm; 0,5 mm; 0,3 mm | 20%; 2%; 0% | 20%; 2%; 1% |
| Vết 0,05 mm bị giữ: có ảnh màu; chỉ hình dạng | 0/84; 0/85 | 0/87; 1/86 |
| Mẫu tốt trong khung bị giữ: có ảnh màu; chỉ hình dạng | 7/91; 6/91 | 4/91; 5/91 |

Mỗi độ sâu 252–261 vết cho mỗi kiểu sáng. Vết làm ảnh đổi từ 40 mức trở lên bị bắt 290/358 (81%, trước 84%), dưới 15 mức 36/917 (4%, trước 5%).
Kém đi 0 tới 5 điểm %, nhẹ hơn mức 12 điểm % ước tính trước đó từ hai mạng đơn lẻ của mục 15.

**Tốc độ không đổi:** đo liền nhau, sáu `cable_gland` có ảnh màu mất 1,35 s với cả hai mức (một nhân 5,9 và 6,0 s). Buổi sáng cùng ngày đo được
1,31 s, nên README ghi 1,3–1,4 s.

## 17. Màn hình xem nhanh: trượt mức thời gian

[Thiết kế](../specs/2026-12-26-review-screen-design.md) và mức đạt đã chốt trước khi thử. Một người thử một lần, 120 con `cable_gland` có ảnh màu: 108 con tốt mà
các mạng chấm chưa học, 12 lỗi thật vốn ra `REVIEW`. Người thử đã xem sáu ví dụ và chưa từng thấy 120 con này trong bài thử nào khác.

| | Lượt 1: một con mỗi màn | Lượt 2: 20 con mỗi màn | Mức | |
|---|---|---|---|---|
| Thời gian mỗi con | 1,25 s | 1,16 s | lượt 2 ≤ một nửa lượt 1 | **trượt** |
| Lỗi bị bỏ qua | 0/3 | 0/9 | lượt 2: 0/9 | đạt |
| Hàng tốt bị bấm là hỏng | 1/27 | 5/81 | không đặt mức | |

Từng màn của lượt 2: 20, 26, 16, 15 và 27 giây; màn cuối chỉ có 10 con.

- **Xếp nhiều con cạnh nhau không nhanh hơn.** Nút `Next` bị khóa 0,6 giây mỗi màn, chỉ làm lượt 1 chậm đi, nên chênh lệch thật còn nhỏ hơn.
- **Giả định 5 giây mỗi con là sai.** Đã phóng to và khoanh sẵn thì xem từng con cũng chỉ 1,25 giây. Vậy 5.000–7.000 con cần khoảng hai giờ, không
  phải 7–10 giờ. Cách xem cũ, tức ảnh cả sản phẩm có vòng khoanh, chưa được đo nên chưa biết phóng to giúp được bao nhiêu.
- **Sáu con tốt bị bấm là hỏng** (`validation_006`, `055`, `017`, `test_015`, `validation_017`, `test_009`): xem lại thì bốn con có đốm nhỏ, mép ren xơ hoặc
  đường khuôn; hai con không thấy gì. Bộ dữ liệu coi cả sáu là tốt.
- **Chưa kết luận được về tỉ lệ sai:** 0/12 lỗi bị bỏ qua vẫn có thể ứng với tỉ lệ thật tới 22%. Phần lớn con tốt có điểm dưới ngưỡng nên có thể dễ
  nhìn hơn con bị giữ thật, và 120 con thì chưa đủ để thấy mỏi mắt.

Vẫn giữ trang này, vì trước đó chương trình không có chỗ nào để người xem trả lời và lưu lại. Không quảng cáo rằng xếp 20 con thì nhanh hơn.
