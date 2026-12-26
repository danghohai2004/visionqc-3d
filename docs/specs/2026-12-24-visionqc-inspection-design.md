# VisionQC 3D — Thiết kế bộ kiểm tra sản phẩm

Ngày: 2026-12-24 · Trạng thái: đã làm xong ba giai đoạn, sau đó sửa cách đo phần bị che khuất
([bản ghi thử nghiệm](../thu-nghiem/cable-gland.md))

Hai bản sau đã thay đổi vài chỗ ở đây, chỗ nào khác nhau thì theo bản mới:
[ảnh màu và người xem](2026-12-25-human-review-colour-design.md) thêm kết luận `REVIEW`, đổi mã thoát và cách đặt
ngưỡng; [tốc độ và lỗi thật](2026-12-25-speed-and-real-defects-design.md) đổi cách tìm điểm gần nhất.

## 1. Mục tiêu

Xây một bộ kiểm tra ngoại quan 3D gần với cách nhà máy dùng thật: đưa vào point
cloud của một sản phẩm, trả về kết luận kèm vị trí và kích thước lỗi, và nói rõ
giới hạn của phép đo.

Mọi thành phần phải có lý do từ chính bài toán kiểm tra: một nhu cầu QC có thật,
hoặc một giới hạn đã đo được. Không thêm công nghệ mà bài toán không cần.

**Người dùng**

- *Người vận hành* cần biết: đạt, lỗi, hay phải đo lại; nếu lỗi thì ở đâu.
- *Kỹ sư chất lượng* cần biết: bắt được lỗi từ cỡ nào, bỏ sót và loại nhầm bao
  nhiêu, đổi sang sản phẩm mới cần gì.

## 2. Phạm vi

| Làm | Không làm |
|---|---|
| Kết luận OK / NG / không đo được, kèm lý do | ROS 2: không có robot trong bài toán |
| Vị trí, kích thước lỗi (mm), log CSV | Giao diện, SQLite: CSV là đủ |
| Đo khả năng phát hiện theo cỡ lỗi, độ lặp lại | Deep learning 2D, ONNX: chưa có số đo nào đòi hỏi (sau này có, xem [thiết kế mới](2026-12-25-human-review-colour-design.md)) |
| Bộ kiểm tra bằng C++ | FPFH: chỉ xét lại nếu ICP không đủ ở sản phẩm thứ hai |
| Thử một sản phẩm thứ hai (`cable_gland`) | Chỉ số PRO: thay bằng "điểm nóng nhất có trúng lỗi không" và đường cong theo cỡ lỗi |

## 3. Kết luận của một lần kiểm tra

Nguyên tắc: **chỉ báo OK khi phép đo đáng tin.**

| Kết luận | Khi nào | Người vận hành làm gì |
|---|---|---|
| `OK` | Đo được, mọi sai lệch ≤ ngưỡng | Cho qua |
| `NG` | Đo được, có vùng sai lệch > ngưỡng | Loại hoặc xem lại vùng được đánh dấu |
| `UNMEASURABLE` | Đầu vào bất thường | Xử lý theo lý do rồi đo lại |

Lý do của `UNMEASURABLE`:

| Lý do | Điều kiện | Căn cứ (322 mẫu tốt `dowel` của train + validation) |
|---|---|---|
| `no_part` | Không có cụm nào đủ lớn và đủ cao | Mặt khay gợn tới 2,9 mm → vật phải cao hơn 4 mm |
| `extra_object` | Có từ hai vật trở lên | Điểm bay tối đa 12 pixel → vật phải có ≥ 50 pixel |
| `part_out_of_view` | Vật chạm mép ảnh | Mẫu tốt cách mép ≥ 41 pixel |
| `missing_points` | Mất rải rác > 5% điểm trên vật, một mảng trống liền > 5% diện tích vật, hoặc > 50% cả ảnh | Mẫu tốt: rải rác tối đa 1,2%, mảng liền tối đa 2,6% |

Ba giới hạn phụ thuộc hình dạng vật và mặt khay nên đặt riêng cho từng sản phẩm, đo
trên mẫu tốt của chính nó và lưu trong file mô hình (bổ sung ở giai đoạn 3):

| Giới hạn (mục `inspection` trong config) | `dowel` | `cable_gland` | Căn cứ của `cable_gland` (246 mẫu tốt) |
|---|---|---|---|
| `cluster_radius_mm`: hai cụm gần hơn mức này là một vật | 1 | 2 | Bóng che tách vành khỏi thân; 3 mm thì gom cả điểm nhiễu |
| `max_missing_share`: phần điểm mất tối đa | 0,05 | 0,35 | Vật cao tự che khuất, mẫu tốt mất tới 28% |
| `min_height_mm`: thấp hơn mức này là gợn của khay | 2 | 4 | Khay gợn quá 3 mm ở 5% số ảnh |

Mảng trống chỉ tính vùng rộng từ 3 pixel, để khay lấm tấm không bị nối thành một mảng.

Hệ quả cần ghi rõ: vật lạ thấp hơn 4 mm nằm trên khay sẽ **không** được phát hiện.

## 4. Cách đo

1. Fit mặt nền, đưa điểm về hệ có z là chiều cao. Bắt đầu từ nửa số điểm gần mặt phẳng
   nhất, vì vật cao kéo lệch lần fit đầu. Cần khay chiếm hơn nửa số điểm.
2. Gom các điểm cao hơn `min_height_mm` thành cụm; kiểm tra đầu vào theo mục 3.
3. Khớp ICP với các mẫu tốt, giữ 20 mẫu giống nhất (bản đầu 7, chọn lại trên `train`).
4. Đo khoảng cách hai chiều vật ↔ mẫu, lấy sai lệch nhỏ nhất trong 20 mẫu, làm mượt.
   Chiều mẫu → vật chỉ tính chỗ đo được thấp hơn mẫu và chỗ cảm biến không trả về điểm;
   điểm mẫu nằm dưới bề mặt đo được là bị che khuất, không phải thiếu.
5. Mỗi vùng vượt ngưỡng là một lỗi: vị trí, sai lệch lớn nhất, đường kính tương đương.

**Mẫu tham chiếu:** 48 mẫu, lấy đều từ `train`. Đo trên 60 mẫu tốt giữ riêng, mức
99% của điểm mẫu tốt là 1,06 mm với 3 mẫu, 0,82 với 12, 0,70 với 24 và 0,63 với 48.

**Ngưỡng:** lấy từ 274 mẫu tốt không dùng làm tham chiếu (240 `train` + 34
`validation`), thay vì chỉ 34 mẫu như trước. Mặc định giữ lại 95% mẫu tốt. Báo cáo
luôn kèm bảng đánh đổi ở các mức 90–100% vì chi phí bỏ sót và loại nhầm khác nhau
giữa các nhà máy.

## 5. Kiến trúc

```
C++ (chạy trên dây chuyền)            Python (làm ngoài dây chuyền)
  đọc XYZ → kiểm tra đầu vào            tạo lỗi và sự cố giả
  → khớp mẫu → kết luận                 chọn ngưỡng, AUROC, FN/FP
  → CSV, ảnh sai lệch                   đo khả năng, làm báo cáo
        ▲                                      │
        └────── gọi chương trình C++ ──────────┘   (từ giai đoạn 2)
```

Dùng C++ vì khi triển khai, bộ kiểm tra thường nằm trên máy tính công nghiệp cạnh
SDK camera và PLC, và cài một chương trình dễ hơn một môi trường Python 1,3 GB.
Tốc độ là lợi ích có thể có, chưa phải lời hứa.

Thuật toán được chốt bằng Python trước rồi mới chuyển sang C++. Sau khi hai bản
khớp nhau, C++ là bản chính: script đánh giá gọi chương trình C++, để số liệu công
bố đo đúng thứ sẽ triển khai.

Để hai bản cho cùng kết quả, các quy tắc sau phải giống nhau:

| Bước | Quy tắc |
|---|---|
| Đọc TIFF | `cv::imread(IMREAD_UNCHANGED)` trả về Z, Y, X nên phải đảo kênh. Chỉ nhận `CV_32FC3` |
| Điểm hợp lệ | Hữu hạn và khác (0, 0, 0) |
| Gom cụm | DBSCAN như Open3D: đếm cả chính nó, từ 8 điểm; điểm biên thuộc cụm chạm tới trước |
| Tư thế chuẩn | Trục dài nghiêng về x thì lấy chiều x âm, nghiêng về y thì lấy chiều y dương, như LAPACK trả về |
| Giảm điểm | Lưới voxel bắt đầu từ `min − voxel/2`, lấy trung bình mỗi ô |
| ICP | Điểm–điểm, tối đa 30 vòng, dừng khi fitness và RMSE đổi dưới 1e-6 |
| Làm tròn pixel | Nửa về số chẵn (`std::nearbyint`), như `numpy.round` |
| Kích thước lỗi | Vùng liên thông 8 hướng, đường kính tương đương |

## 6. Ba giai đoạn

### Giai đoạn 1 — Chốt thuật toán bằng Python

Kết luận ba trạng thái, kích thước lỗi, ngưỡng từ nhiều mẫu hơn, bộ tạo lỗi giả,
script đo khả năng.

**Xong khi:**

- Bốn loại sự cố giả đều cho `UNMEASURABLE`, không trường hợp nào ra `OK`.
- Không mẫu tốt nào bị `UNMEASURABLE`.
- Có bảng tỉ lệ phát hiện theo cỡ lỗi kèm cận tin cậy, và độ lặp lại tính bằng mm.
- Có số liệu trên `test`, chạy một lần sau khi đã chốt tham số.

### Giai đoạn 2 — Bộ kiểm tra C++

- Thư viện `visionqc_core` và chương trình `visionqc`:
  - `visionqc build-model --out <model> <xyz...>` tạo mô hình từ các mẫu tốt.
  - `visionqc inspect --model <model> [--log <csv>] [--heatmap-dir <dir>] <xyz...>`.
  - Mã thoát khi kiểm tra một file: 0 OK, 1 NG, 2 không đo được, 3 lỗi chương trình (đã đổi ở bản sau).
- OpenCV đọc TIFF (lưu ý: trả về thứ tự Z, Y, X), FLANN cho kd-tree, Eigen cho phép
  biến đổi, GTest cho test. Vòng lặp ICP tự viết để cùng quy tắc với bản Python.
  (Bản đầu dùng PCL, nhưng lớp bọc của nó hỏi từng điểm một: chậm hơn 3–7 lần so với
  gọi thẳng FLANN bên dưới, và dùng float.)
- Script đánh giá Python chuyển sang gọi `visionqc`.

**Xong khi:**

- So với Python trên `validation` + `test`: cùng kết luận ở mọi mẫu có điểm cách
  ngưỡng hơn 0,05 mm (độ lặp lại đo được khoảng 0,03 mm); image AUROC lệch ≤ 0,005.
- Có số đo thời gian mỗi sản phẩm (trung vị và p95, gồm cả đọc file) của cả hai bản,
  trên cùng máy, ở hai chế độ một nhân và mọi nhân. Công bố đúng số đo được.

### Giai đoạn 3 — Sản phẩm thứ hai và công bố

- Loader báo lỗi khi thiếu hoặc thừa file, đọc nhãn từ `class_ids.json`.
- Chạy `cable_gland` với nguyên tham số; ghi lại phần nào phải chỉnh và vì sao.
- README tiếng Anh có mục Limitations, ảnh minh hoạ, CI build và chạy test.

**Xong khi:** người lạ clone về, làm theo README và ra cùng số liệu.

Nếu thiếu thời gian, cắt sản phẩm thứ hai trước. Không cắt xử lý đầu vào bất thường.

## 7. Kiểm thử

- Test đơn vị dùng cảnh tổng hợp nhỏ, không cần dataset, chạy trong vài giây.
- Mỗi sự cố ở mục 3 có một test riêng; mỗi lỗi sửa về sau kèm test tái hiện.
- Số liệu trên dữ liệu thật do script tạo ra và lưu trong `results/`.
- Không chọn tham số bằng tập `test`.

## 8. Tài liệu giải thích

Cuối mỗi giai đoạn có một tài liệu trong `docs/giai-thich/`: vì sao chọn cách này, đã
thử gì và kết quả ra sao.

## 9. Giới hạn đã biết

- Dữ liệu là bộ phòng thí nghiệm MVTec 3D-AD, không phải dữ liệu nhà máy. Sự cố và
  lỗi theo cỡ là giả lập. Giấy phép CC BY-NC-SA 4.0: phi thương mại, không phân phối
  lại dataset.
- Tập `test` chỉ có 26 mẫu tốt: 0/26 loại nhầm vẫn phù hợp với tỉ lệ thật tới 10,9%.
- Tập `test` đã được dùng để đánh giá bản baseline trước, nên không còn hoàn toàn
  "chưa từng thấy"; tham số mới vẫn chỉ chọn trên `train` và `validation`.
- Phương pháp so hình dạng cần vật tương đối cứng.

## 10. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Hai bản Python và C++ lệch nhau | Tiêu chí khớp ở giai đoạn 2, sau đó chỉ công bố số đo từ C++ |
| Vết lõm nông khó phát hiện | Đo và công bố; chỉ đổi thuật toán khi có yêu cầu cỡ lỗi cụ thể |
| ICP kém trên sản phẩm thứ hai | Ghi nhận là kết quả, xét FPFH lúc đó |
