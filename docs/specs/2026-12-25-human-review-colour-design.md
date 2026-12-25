# Thêm ảnh màu và kết luận "cần người xem" — Thiết kế

Ngày: 2026-12-25 · Trạng thái: đã làm xong. Mạng học từ lỗi giả không đạt [cổng](../thu-nghiem/anh-mau-va-nguoi-xem.md);
mạng đang dùng học theo [thiết kế sau](2026-12-25-speed-and-real-defects-design.md). Mức sót ≤ 1% ở mục 2 **chưa đạt**

Bản này bổ sung cho [thiết kế bộ kiểm tra](2026-12-24-visionqc-inspection-design.md). Dòng
"Deep learning 2D, ONNX: chưa có số đo nào đòi hỏi" ở mục 2 của bản đó không còn đúng: phép
đo hình dạng chỉ bắt được 5/21 lỗi lỗ thủng và 8/22 lỗi hỏng ren của `cable_gland`.

## 1. Vì sao làm

Nhà máy không dùng được một trạm để lọt nhiều lỗi. Trạm này sẽ tự quyết ca rõ ràng và chuyển
ca khó cho người, thay vì buộc phải chọn OK hoặc NG cho mọi sản phẩm.

Tỉ lệ sót hiện tại, nếu cho phép 10% hàng tốt không được qua thẳng (ước lượng từ tập `test`):

| Sản phẩm | Còn sót | Vì sao |
|---|---|---|
| `dowel` | 3/104 (2,9%) | Độ lệch nằm trong khoảng dao động của hàng tốt |
| `cable_gland` | 23/85 (27%) | Lỗ thủng và hỏng ren thấy rõ trên ảnh màu nhưng làm lệch hình dạng rất ít |

## 2. Mức cần đạt

| Chỉ số | Mức | Ai chốt |
|---|---|---|
| Vai trò của trạm | Máy quyết ca rõ ràng, người xem ca khó; ưu tiên không sót | Chủ dự án, 2026-12-25 |
| Hàng tốt không được qua thẳng | Khoảng 10% | Chủ dự án, 2026-12-25 |
| Lỗi bị sót | ≤ 1% | Đề xuất kèm lựa chọn trên |
| Hàng tốt bị loại thẳng (`NG`) | ≤ 1%, nằm trong 10% ở trên | Đề xuất |
| Cỡ lỗi nhỏ nhất phải bắt | Vết trên bề mặt Ø 3 mm, xước dài 5 mm | Chủ dự án, 2026-12-25 |
| Thời gian thêm mỗi sản phẩm | ≤ 0,3 giây trên một nhân | Đề xuất |

**Sót** nghĩa là sản phẩm lỗi được kết luận `OK`. `REVIEW`, `NG` và `UNMEASURABLE` đều không
phải sót, vì sản phẩm không đi tiếp khi chưa có người xử lý.

**Dữ liệu này không chứng minh được mức 1%.** Muốn khẳng định sót ≤ 1% với độ tin cậy 95% cần
khoảng 299 sản phẩm lỗi mà không sót cái nào. Tập `test` chỉ có 104 và 87. Không sót cái nào
thì mới nói được sót ≤ 2,8% (`dowel`) và ≤ 3,4% (`cable_gland`). Mọi chỗ công bố kết quả phải
ghi kèm cận này.

## 3. Phạm vi

| Làm | Không làm |
|---|---|
| Kết luận thứ tư `REVIEW` | Thay phép đo hình dạng: nó vẫn là phần chính |
| Mạng nhỏ nhìn ảnh màu và bản đồ sai lệch | Để mạng tự loại hàng (`NG`) |
| Ảnh khoanh chỗ nghi ngờ cho người xem | Giao diện, phần mềm cho người xem bấm nút |
| Chạy mạng bằng OpenCV trong chương trình C++ | ONNX Runtime, card đồ họa ở trạm |
| Huấn luyện chỉ từ hàng tốt và lỗi giả | Dùng ảnh lỗi của `test` để huấn luyện hay chỉnh |
| Nhiều con nằm rời trong một khung hình (mục 12) | Gọi tên loại lỗi; học tiếp từ quyết định của người |

**Coi là thất bại, kể cả khi số đẹp:**

- Báo `OK` khi thiếu ảnh màu, ảnh màu hỏng hoặc mạng không chạy.
- Chỉ bắt được đúng những kiểu lỗi giả đã học.
- Công bố "đạt 1%" mà không nói dữ liệu chưa đủ để chứng minh.

## 4. Các cách đã cân nhắc

| Cách | Được | Mất | Kết luận |
|---|---|---|---|
| **Tự huấn luyện mạng nhỏ, nhìn cùng lúc màu và sai lệch** | Hai mạng học từ lỗi giả (EasyNet, DAS3D) đạt AUROC 0,97–0,998 với `cable_gland`, theo [bảng của DAS3D](https://arxiv.org/pdf/2410.09821); phép đo hiện tại 0,866 | Nhiều việc nhất; phụ thuộc lỗi giả có giống lỗi thật không | **Đã chọn, 2026-12-25** |
| Dùng cách có sẵn trong anomalib, chỉ nhìn màu | Ít code, thử nhanh | Lần thử trước làm giảm 5,2 điểm phần trăm số lỗi hình dạng bắt được | Không chọn |
| Thử cả hai rồi so | Chắc hơn | Gấp đôi công thử | Không chọn |
| So độ sáng cùng vị trí với mẫu | Không cần mạng | Đã thử: 33% vết sẫm, 7% vết xước | Loại |
| 3DSR | Có code, Apache-2.0 | AUROC 0,867, không hơn hiện tại | Loại |

Mạng ở đây đơn giản hơn EasyNet và DAS3D, nên hai con số đó cho thấy hướng đi có cơ sở, không
phải kết quả sẽ đạt được.

## 5. Cách ra quyết định

```text
ảnh XYZ ──► phép đo hình dạng ──► bản đồ sai lệch (mm) ──► điểm hình dạng s (mm)
                                        │
ảnh màu ────────────────────────────────┴──► mạng ──► bản đồ nghi ngờ ──► điểm bề mặt p
```

Xét từ trên xuống, dừng ở dòng đầu tiên đúng:

| Điều kiện | Kết luận | Lý do ghi trong log |
|---|---|---|
| Đầu vào bất thường | `UNMEASURABLE` | Như hiện tại, thêm `bad_colour_image` |
| s > ngưỡng loại | `NG` | `deviation` |
| s > ngưỡng xem | `REVIEW` | `near_limit` |
| p > ngưỡng nghi ngờ | `REVIEW` | `appearance` |
| Còn lại | `OK` | |

**Mạng không bao giờ tự loại hàng.** Mọi `NG` đều có số mm để giải thích; mạng chỉ được phép
nhờ người xem. Vì vậy mạng sai thì tốn công người, không làm mất hàng tốt.

**Lấy ngưỡng:**

- Ngưỡng loại: mức 99% của s trên mọi mẫu tốt `train` không làm mẫu tham chiếu.
- Ngưỡng xem và ngưỡng nghi ngờ: cùng một mức phần trăm của s và p, chọn sao cho 10% mẫu tốt ở
  nhóm chỉnh ngưỡng không ra `OK`. Chỉ có một con số phải chọn, và không cần nhìn lỗi nào.

**`bad_colour_image`:** đèn tắt hoặc ảnh cháy sáng làm mạng không thấy gì và im lặng. Độ sáng
trung vị trên vật phải nằm trong khoảng của mẫu tốt, nới thêm 20% mỗi đầu.

## 6. Mạng và cách huấn luyện

**Đầu vào:** ảnh 400×400, bốn kênh: đỏ, lục, lam (chia 255) và sai lệch (mm, chặn ở 2). Giữ
nguyên cỡ ảnh để 1 pixel luôn ứng với cùng số mm. Bản đồ sai lệch luôn lấy từ chương trình
C++, để lúc học và lúc chạy giống nhau.

**Mạng:** U-Net nhỏ, bốn lần giảm cỡ, bắt đầu từ 12 kênh (16 kênh vượt mức 0,3 giây, xem
[bản ghi](../thu-nghiem/anh-mau-va-nguoi-xem.md)). Đầu ra là xác suất lỗi của từng pixel.
Chỉ dùng phép tính mà OpenCV 4.6 đọc được.

**Điểm p:** trung bình của 25 pixel có xác suất cao nhất trong vùng vật (khoảng 1 mm²). Bản đầu lấy
trung bình trong ô 5×5, làm thiệt các vết mảnh. Vùng vật tính như `missing_share` hiện có (từ pixel đầu tới pixel cuối của mỗi hàng),
để lỗ thủng làm mất điểm vẫn nằm trong vùng.

**Chia mẫu tốt**, theo thứ tự tên file, không mẫu nào ở hai nhóm:

| Nhóm | Lấy từ | `cable_gland` | `dowel` | Dùng để |
|---|---|---|---|---|
| Tham chiếu | `train`, như hiện tại | 47 (bỏ 1 ảnh không đo được) | 48 | Đo hình dạng |
| Học | 3/5 phần còn lại của `train` | 106 | 144 | Huấn luyện mạng |
| Chỉnh ngưỡng | 2/5 phần còn lại của `train` | 70 | 96 | Lấy ngưỡng, chọn cách huấn luyện |
| Cổng kiểm tra | `validation` | 23 | 34 | Quyết định đi tiếp hay dừng |
| Thi | `test` | 21 tốt, 87 lỗi | 26 tốt, 104 lỗi | Chạy sau khi đã chốt hết |

Mẫu không đo được bị bỏ khỏi nhóm của nó và ghi rõ số lượng.

**Lỗi giả:**

| Kiểu | Mô tả | Dùng ở |
|---|---|---|
| Vết đổi màu | Vùng méo Ø 1,5–8 mm, sáng hoặc tối đi 15–60%, có thể ngả màu | Học |
| Dán mảnh | Mảnh bề mặt từ chỗ khác hoặc mẫu khác, Ø 2–8 mm | Học |
| Lõm, mất điểm | `dent`, `hollow`, `lost` trong `synthetic.py`; ảnh màu giữ nguyên | Học |
| Vết sần | Nhiễu hạt nhân lên màu 20%, Ø 3 và 7 mm | **Cổng** |
| Vết xước | Đường rộng 0,5 mm, dài 5 và 10 mm, sáng hoặc tối đi 30% | **Cổng** |
| Lồi, cụt | `bulge` Ø 4 mm cao 1 mm, `cut` Ø 3 mm trong `synthetic.py`; ảnh màu giữ nguyên | **Cổng** |

Kiểu dùng ở cổng không được xuất hiện khi học. Qua cổng rồi mới huấn luyện bản cuối với đủ mọi
kiểu, lấy lại ngưỡng, và bản cuối phải đạt lại điều kiện số 3 của cổng. Ảnh học được xoay góc bất kỳ và đổi độ sáng ±15%.

**Số bước huấn luyện chọn trước** bằng nhóm chỉnh ngưỡng, không chọn theo `test`. Huấn luyện ba
lần với ba hạt giống định sẵn, công bố cả ba; bản đưa vào chương trình là hạt giống đầu tiên.

## 7. Thay đổi trong chương trình C++

| Phần | Thay đổi |
|---|---|
| Kết luận và mã thoát | Theo mức nặng: 0 `OK`, 1 `REVIEW`, 2 `NG`, 3 `UNMEASURABLE`, 4 lỗi chương trình. Nhiều file vẫn lấy mã cao nhất. Mã cũ của `NG`, `UNMEASURABLE` và lỗi chương trình tăng thêm 1 |
| `build-model` | Thêm `--review-mm`, `--network`, `--review-network`, `--brightness-min`, `--brightness-max` |
| `inspect` | Thêm `--rgb-dir`: ảnh màu là file `.png` cùng tên với file `.tiff` |
| File mô hình | Mạng nằm luôn trong file mô hình, nên không thể ghép nhầm mạng của sản phẩm khác. Tăng số `method` để chương trình cũ từ chối mô hình mới thay vì lặng lẽ bỏ qua mạng |
| Log CSV | Thêm cột `appearance`; vùng nghi ngờ ghi thêm loại `shape` hoặc `appearance` |
| Ảnh cho người xem | `--heatmap-dir` lưu thêm ảnh màu có khoanh: đỏ là lệch hình dạng kèm số mm, vàng là bề mặt đáng ngờ |

**Mô hình không có mạng vẫn dùng được** và chạy như hiện tại, có thể kèm ngưỡng xem.

**Phải báo lỗi, không được đoán:** mô hình có mạng mà thiếu `--rgb-dir`; thiếu ảnh màu của một
file; ảnh màu khác cỡ ảnh XYZ; có `--rgb-dir` mà mô hình không có mạng; có mạng mà thiếu ngưỡng;
mạng trả về số không hữu hạn.

**Phía Python:** lỗi giả trên ảnh màu thêm vào `synthetic.py`; định nghĩa mạng và cách học nằm
trong một file mới `src/visionqc/appearance.py`, chạy bằng `scripts/train_network.py`.
`scripts/evaluate_3d.py` thêm hai chỉ số ở mục 2. Bản Python tham chiếu vẫn chỉ đo hình dạng, và
phép so hai bản vẫn chạy với mô hình không có mạng. PyTorch
nằm trong `requirements-train.txt` riêng: người chỉ kiểm tra sản phẩm không phải cài.

## 8. Các bước và cổng dừng

### Bước 0 — Thử đường đi

Xuất một mạng chưa huấn luyện sang ONNX, đọc bằng OpenCV 4.6 trong C++. Làm trước vì PyTorch mới
có thể xuất ra kiểu file mà OpenCV 4.6 không đọc được.

**Đi tiếp khi:** xác suất lệch so với PyTorch ≤ 0,001 ở mọi pixel, và chạy ≤ 0,3 giây trên một
nhân. Không đạt thì đổi cách xuất hoặc thu nhỏ mạng trước khi huấn luyện.

### Bước 1 — Huấn luyện và cổng kiểm tra trên `cable_gland`

Đặt mỗi kiểu lỗi của cổng vào 8 vị trí trên từng mẫu `validation`. Cổng được chạy **tối đa hai
lần**, cả hai đều ghi vào `docs/thu-nghiem/`.

**Đi tiếp khi đạt cả ba:**

1. Vết sần và vết xước: ở từng cỡ, ít nhất 90% không ra `OK`. Lần thử ảnh màu trước, tính ở mức loại nhầm
   5%, được 58% với vết sần Ø 7 mm.
2. Lồi và cụt: không kém phép đo hình dạng một mình quá 2 điểm phần trăm, khi cả hai cùng cho
   10% hàng tốt không qua thẳng.
3. Không quá 5/23 mẫu tốt bị giữ lại. Nếu tỉ lệ thật đúng 10% thì khả năng trượt oan là 2,3%.

**Không đạt thì dừng:** ghi lại kết quả, không đưa mạng vào C++. Khi đó chỉ làm phần `REVIEW`
theo mm, và nói rõ `cable_gland` chưa đủ để dùng.

### Bước 2 — Đưa vào C++

**Xong khi:** các mục ở phần 7 đều có test; mọi trường hợp "phải báo lỗi" có test riêng; CI chạy
không cần dataset, dùng một mạng tí hon với trọng số ngẫu nhiên đặt trong thư mục test. Với mạng đã
huấn luyện, xác suất trên cả nhóm `validation` lệch so với PyTorch ≤ 0,001.

### Bước 3 — Cả hai sản phẩm và công bố

1. Huấn luyện `dowel` cùng cách, kiểm tra ở cổng với giới hạn 7/34 mẫu tốt bị giữ lại. Nếu lồi và
   cụt kém đi quá 2 điểm thì `dowel` dùng mô hình không có mạng.
2. Chốt mọi thứ, rồi mới chạy `test`. Sau lần chạy này không chỉnh nữa.
3. Công bố từng sản phẩm: số lỗi sót kèm cận 95%, phần hàng tốt bị giữ lại, phần bị loại thẳng,
   thời gian, và kết quả của cả ba hạt giống.

**Đạt mức đề ra khi:** `cable_gland` sót 0/87, `dowel` sót không quá 1/104, và hàng tốt không qua
thẳng khoảng 10%. **Không đạt vẫn công bố đúng số đo được**, không quay lại chỉnh theo `test`.

## 9. Giới hạn đã biết

- **Người xem cũng có thể sót.** Mức 1% chỉ tính phần máy; dự án không đo khả năng của người.
- **`test` không còn hoàn toàn mới.** Ảnh lỗ thủng và hỏng ren đã được xem trước khi viết bản
  này. Biết trước loại lỗi thì giống nhà máy thật, nhưng kết quả có thể đẹp hơn thực tế.
- **Nhóm chỉnh ngưỡng nhỏ.** Với 70 mẫu, mức 10% đo được có thể ứng với khoảng 4–20% ngoài thực tế.
- **Ánh sáng và camera cố định.** Đổi đèn hoặc camera là phải lấy lại ngưỡng, có thể phải học lại.
- **Không phát hiện được ảnh màu của sản phẩm khác** nếu độ sáng vẫn bình thường.
- **Giấy phép CC BY-NC-SA 4.0** của dataset: không đưa trọng số mạng lên kho mã. Người khác tự
  huấn luyện lại, kết quả có thể lệch nhẹ, nên công bố cả ba hạt giống.

## 10. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Mạng chỉ nhớ kiểu lỗi giả | Cổng ở bước 1 dùng kiểu chưa học |
| Chữ dập nổi và ánh lóe trên ren bị coi là lỗi, như lần thử trước | Mạng học trên 106 mẫu tốt có đủ hai thứ này; không đủ thì cổng số 3 chặn lại |
| OpenCV 4.6 không đọc được mạng | Bước 0 làm trước khi huấn luyện |
| Card đồ họa chỉ có 4 GB | Mạng nhỏ; giảm số ảnh mỗi lượt nếu thiếu |

## 11. Để người làm tự quyết

Hàm mất mát, tốc độ học, số ảnh mỗi lượt, cách tạo vùng méo, cách bố trí test. Chọn bằng nhóm học
và nhóm chỉnh ngưỡng, ghi lại trong bản ghi thử nghiệm.

**Cần hỏi trước khi làm:** tải PyTorch bản chạy card đồ họa và gói xuất ONNX.

## 12. Nhiều sản phẩm trong một khung hình (bổ sung)

### Vì sao

Trên băng chuyền thường có 3–6 con nằm rời trong tầm nhìn camera. Hiện chương trình thấy hai vật là
báo `UNMEASURABLE` (`extra_object`) cho cả ảnh, nên không dùng được cho trạm kiểu này.

### Làm và không làm

| Làm | Không làm |
|---|---|
| Các con nằm rời, xoay hướng bất kỳ, cùng một loại sản phẩm | Tách hai con dính hoặc đè nhau: chuyển cho người |
| Mỗi con một kết luận riêng kèm vị trí | Nhiều loại sản phẩm trong một khung |
| Ảnh chụp lúc hàng đứng yên, hoặc máy quét đã bù chuyển động | Tự bù chuyển động của băng chuyền |
| | Theo dõi một con qua nhiều khung; điều khiển cơ cấu gạt |

### Cách làm

Tính mặt khay một lần cho cả khung, tách vật như hiện nay, rồi đo từng con trong một cửa sổ quanh nó,
nới thêm 25 mm. Phép đo hình dạng và ngưỡng giữ nguyên. (Bản đầu chỉ nới 5 mm: không đủ mặt khay để quy
đổi mm sang pixel, làm điểm đổi tới 0,07 mm.)

- Điểm của con bên cạnh bị bỏ ra khỏi cửa sổ, và không tính là "mất điểm".
- Mảng mất điểm chỉ xét trong hộp nới 5 mm quanh từng con. Mảng nằm ngoài mọi hộp mà đủ lớn để che một
  con thì có một kết quả `missing_points` riêng. Chạm mép **khung hình** thì con đó là `part_out_of_view`.
- Mạng nhận ô 400×400 pixel quanh từng con. Chỗ có con bên cạnh, hoặc nằm ngoài khung, được tô bằng
  màu trung vị của khay, vì lúc học mạng chưa từng thấy hai con.

**Cỡ của vật** là số ô 0,5 mm nó chiếm, chia cho trung vị của các mẫu tham chiếu:

| Cỡ | Hiểu là | Kết luận của vật đó |
|---|---|---|
| < 0,5 | Mảnh vụn hoặc vật lạ | `UNMEASURABLE`, `extra_object` |
| 0,5–1,3 | Một sản phẩm | Đo bình thường |
| > 1,3 | Hai con dính hoặc đè nhau | `UNMEASURABLE`, `parts_touching` |

Hàng tốt nằm trong 0,93–1,07 (`dowel`, 322 mẫu) và 0,89–1,17 (`cable_gland`, 241 mẫu). Con gãy còn hơn
nửa vẫn được đo bằng mm. Hai con đè nhau che khuất nhiều, cỡ có thể dưới 1,3, thì phép đo mm phải bắt;
cổng dưới đây kiểm tra trường hợp này.

**Đơn vị pixel:** các cửa sổ làm mượt và mạng đều tính theo pixel, nên khung rộng hơn phải giữ cùng độ
nét. Mô hình lưu số mm mỗi pixel của mẫu tham chiếu; ảnh lệch quá 10% thì cả khung là `UNMEASURABLE`,
`wrong_scale`. Để chứa 6 con với khe 10 mm, camera cần thấy khoảng 195×130 mm, tức khoảng 930×620 pixel
ở 0,21 mm mỗi pixel. Camera của dataset chỉ thấy khoảng 84×84 mm.

**Cách gọi:** `inspect --multi`. Không có cờ này thì chạy như cũ, vì ở trạm một sản phẩm, vật thứ hai là
bất thường. Log ghi mỗi vật một dòng, thêm cột `part`, `row`, `col` (số thứ tự từ trái sang phải và tâm
vật theo pixel). Khung không có vật nào ghi một dòng `no_part`. Mã thoát vẫn là mức nặng nhất.

### Đã thử trước khi viết

Ghép 6 mẫu tốt `validation` thành một khung 900×600, đo bằng bản Python với 8–10 mẫu tham chiếu:

| Phép thử | `dowel` | `cable_gland` |
|---|---|---|
| Tách đủ 6 con | 2/2 khung | 2/2 khung |
| Điểm lệch so với đo riêng, cùng hướng đặt (6 con) | ≤ 0,014 mm | ≤ 0,020 mm |
| Hai con bị gộp khi khe thật | ≤ 1,0 mm | ≤ 1,9 mm |
| Cỡ khi bị gộp | 2,05–2,06 | 1,93 |
| Điểm đổi khi xoay 180° | tới 0,095 mm | tới 0,124 mm |

Dòng cuối không do cách tách: đo riêng rồi xoay 180° cũng đổi như vậy. Chương trình C++ dùng 48 mẫu tham
chiếu và so kỹ 20 mẫu nên ổn định hơn (`dowel` tới 0,060 mm, đo trước đây), nhưng hàng trên băng chuyền
nằm đủ mọi hướng, nên cổng phải đo lại điều này.

### Thời gian

Thời gian tăng gần như theo số con. Với 6 con, ước tính trên laptop, chưa tính mạng: `dowel` khoảng 1,6
giây, `cable_gland` khoảng 6,6 giây. Mạng thêm khoảng 1,1 giây một nhân.

**Mục tiêu (đề xuất): 6 con `cable_gland` ≤ 3 giây trên laptop, chưa tính mạng**, tức nhanh hơn khoảng hai
lần. Đo xem thời gian nằm ở đâu trước rồi mới tối ưu. Điểm không được đổi quá 0,005 mm và không kết luận
nào được đổi. Chưa chắc đạt được; không đạt thì công bố đúng số đo.

### Cổng kiểm tra

Ghép khung từ mẫu `validation`, mỗi khung 3–6 con, hướng đặt ngẫu nhiên, có cả con mang lỗi giả:

1. Tách đúng số con ở mọi khung có khe ≥ 5 mm; vị trí lệch ≤ 2 mm.
2. So với đo riêng cùng hướng đặt: điểm lệch ≤ 0,02 mm ở 95% số con. Kết luận chỉ được khác khi điểm
   cách ngưỡng không quá 0,02 mm.
3. Hai con dính hoặc đè nhau: vật bị gộp không lần nào ra `OK`.
4. Mỗi mẫu tốt được đo ở cả bốn hướng. Số mẫu bị giữ lại, trung bình trên bốn hướng, không quá 5/23
   (`cable_gland`) và 7/34 (`dowel`).

Trượt mục nào thì dừng và báo lại, chưa công bố khả năng này.

### Giới hạn

- **Khung ghép không phải ảnh băng chuyền thật.** Khay phẳng, không có bóng của con này đổ lên con kia,
  và mọi con được chụp từ giữa ảnh. README phải ghi rõ.
- **Góc nhìn ở rìa khung chưa được thử.** Với vật cao 40 mm, camera thấy một bên thành và che bên kia. Lắp
  thật thì phải quét mẫu tham chiếu ở nhiều vị trí trong khung.
- **Khay phải chiếm hơn nửa số điểm.** Khung thử có 85% (`dowel`) và 66% (`cable_gland`); hàng dày hơn nhiều
  thì cách tìm mặt khay không còn đúng.
