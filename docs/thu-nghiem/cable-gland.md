# Thử nghiệm trên `cable_gland`

Hai câu hỏi: bộ kiểm tra có dùng được cho một sản phẩm khác không, và làm sao bắt được
nhiều lỗi nông hơn mà không loại nhầm thêm hàng tốt. Bản ghi này giữ lại điều kiện đặt ra
trước khi đo, các hướng đã thử, và kết quả dù tốt hay xấu.

## 1. Cách thử sản phẩm thứ hai (chốt trước khi có dữ liệu)

1. **Lần A, giữ nguyên mọi tham số.** Kết quả được công bố dù tốt hay xấu.
2. **Tìm nguyên nhân chỉ bằng `train` + `validation`:** tỉ lệ mẫu tốt `UNMEASURABLE`, ngưỡng,
   tỉ lệ bắt lỗi giả theo cỡ, độ đổi điểm khi xoay sản phẩm.
3. **Chỉ sửa khi có nguyên nhân cụ thể.** Sửa ở cả hai bản, có test, và `dowel` không được
   xấu đi: tổng số lỗi giả bắt được giảm không quá 2%.
4. **Lần B:** chạy lại `test`, ghi cạnh lần A, nói rõ `test` đã được xem một lần.

Lần A không đo được mẫu tốt nào. Lần B bắt được 43/85 lỗi (cột "Trước"
ở mục 7). Nguyên nhân và cách sửa nằm trong
[giải thích giai đoạn 3](../giai-thich/giai-doan-3.md).

## 2. Vì sao vẫn sót nhiều lỗi

Trên `test`: bắt 43/85 lỗi, loại nhầm 0/21, image AUROC 0,793. Cong 20/20, khuyết 16/22, hỏng ren 4/22, thủng 3/21.

Máy đo hai chiều rồi lấy số lớn hơn làm điểm:

- **vật → mẫu**: tìm phần thừa hoặc biến dạng;
- **mẫu → vật**: tìm phần bị thiếu.

Đo trên 82 mẫu tốt của `train` (không đọc `test`): 95% mẫu tốt có điểm chiều thứ nhất dưới 0,29 mm, nhưng chiều thứ hai tới 0,57 mm. Vật cao tự che khuất, nên phần bị che ở lần chụp này nhưng nhìn thấy ở mẫu tham chiếu bị coi là "thiếu". Ngưỡng chung vì thế bị chiều thứ hai đẩy lên, và lỗi nông chìm xuống dưới.

## 3. Các hướng đã thử

Mỗi loại lỗi giả đặt lên 24 mẫu tốt, cách nào cũng dùng ngưỡng giữ lại 95% mẫu tốt của chính nó:

| Lỗi giả | Hiện tại | Bỏ qua mọi chỗ che khuất và chỗ trống | **Đề xuất** |
|---|---|---|---|
| Khuyết Ø 3 mm | 50% | 88% | **88%** |
| Lõm 1 mm Ø 3 mm | 0% | 54% | **46%** |
| Lõm 1 mm Ø 4 mm | 21% | 62% | **50%** |
| Lõm 0,5 mm Ø 7 mm | 0% | 25% | **8%** |
| Chỏm cầu lõm 1 mm Ø 4 mm | 0% | 38% | **29%** |
| Chỏm cầu lồi 1 mm Ø 4 mm | 0% | 17% | **8%** |
| Mất điểm Ø 4 mm | 79% | 4% | **83%** |
| Mất điểm Ø 6 mm | 92% | 0% | **88%** |
| **Trung bình** | **30%** | **36%** | **50%** |

Những hướng đã thử và loại:

| Hướng | Kết quả |
|---|---|
| Đo tới mặt phẳng thay vì tới điểm mẫu gần nhất | Lõm Ø 3 và Ø 4 mm: 30% và 53%, so với 37% và 50%. Không hơn |
| Trừ hoặc chia cho độ nhiễu thường có ở từng vị trí | Có ích khi dùng một mình, nhưng ghép với quy tắc che khuất thì không thêm gì (53–56% so với 55%, bốn loại lỗi) |
| Đặt ngưỡng riêng cho từng chiều | 53% so với 50%, nằm trong sai số của 24 mẫu; thêm tham số, chưa đáng |
| So độ sáng tại cùng vị trí trên bề mặt | Vết sẫm 40% Ø 3 mm: 33%; vết xước Ø 7 mm: 7%. Quá yếu |

Các con số này lạc quan: cách đề xuất được chọn sau khi so vài chục cách trên cùng một nhóm
nhỏ, nên phải đo lại trên các mẫu chưa dùng (mục 6).

**Kỳ vọng lúc đó.** Khuyết và một phần lỗ thủng sẽ khá lên. **Hỏng ren có lẽ vẫn bị sót**: loại lỗi giả giống nó nhất (nông 0,5 mm, rộng 7 mm) mới đạt 8%. Muốn bắt nó thì phải nhìn ảnh màu. Kết quả đã công bố cho `cable_gland` ([M3DM, CVPR 2023, bảng 1](https://arxiv.org/abs/2303.00601)) cũng nói vậy: chỉ dùng 3D, cách tốt nhất trong bảng đạt AUROC 0,747 (dự án này 0,793, nhưng chưa tính 2 mẫu lỗi không đo được); chỉ dùng ảnh màu đạt 0,703–0,930; dùng cả hai không phải lúc nào cũng hơn (0,748–0,909 với ba cách mới nhất).

## 4. Quy tắc được chọn

Với mỗi điểm của mẫu, so chiều cao của nó với chiều cao đo được ở đúng pixel đó:

- Bề mặt đo được **cao hơn** điểm mẫu: điểm mẫu bị che, không tính.
- Bề mặt đo được **thấp hơn**: thiếu vật liệu, tính phần chênh nhưng không quá khoảng cách tới
  điểm gần nhất.
- Pixel **không có điểm nào**: vẫn tính như cũ, vì lỗ thủng thật cũng có thể trông như vậy.

File mô hình ghi thêm phiên bản cách đo. Mô hình tạo bằng cách cũ mang ngưỡng cao hơn, dùng lại
sẽ bỏ sót lỗi mà không báo gì, nên chương trình từ chối nạp.

## 5. Điều kiện nhận hay bỏ (chốt trước khi viết code)

Đo trên mẫu chưa dùng để chọn cách làm:

1. Trung bình 8 loại lỗi giả ở bảng trên tăng ít nhất 10 điểm phần trăm so với bản hiện tại.
2. "Mất điểm" Ø 4 và Ø 6 mm giảm không quá 10 điểm mỗi loại.
3. `dowel`: trung bình các lỗi giả giảm không quá 2 điểm, và bốn sự cố đầu vào vẫn 100% `UNMEASURABLE`.
4. Thời gian mỗi sản phẩm tăng không quá 10%.

Hỏng điều 1, 2 hoặc 4 thì không nhận. Hỏng riêng điều 3 thì quy tắc mới thành một mục trong `inspection:` của config, chỉ bật cho `cable_gland`. Kết quả `test` được công bố dù tốt hay xấu và không dùng để chỉnh lại.

## 6. Quyết định (ghi trước khi chấm `test`)

**Nhận, dùng cho cả hai sản phẩm.** Đo bằng chương trình C++ trên nhóm `train` từ vị trí 120 trở đi:

| Điều kiện | Kết quả | Đạt |
|---|---|---|
| 1. Trung bình 8 loại lỗi giả tăng ≥ 10 điểm | `cable_gland` 37,8% → 49,4% (+11,6), 40 mẫu mỗi loại | có, sát mức |
| 2. "Mất điểm" giảm ≤ 10 điểm mỗi loại | Ø 4 mm 75% → 75%; Ø 6 mm 88% → 85% | có |
| 3. `dowel` giảm ≤ 2 điểm, sự cố vẫn 100% | 78,6% → 89,9% (17 loại, 70 mẫu mỗi loại); sự cố 280/280 | có |
| 4. Chậm hơn ≤ 10% | tối đa 3% (`cable_gland` 1,07 → 1,10 giây mọi nhân; một nhân 5,35 → 5,32) | có |

Mức tăng ở phép thử ban đầu là 20 điểm; trên mẫu chưa dùng chỉ còn 11,6. Đúng như đã lo: phép thử ban đầu lạc quan.

Có chỗ kém đi: trên `dowel`, chỏm cầu lõm Ø 4 mm 84% → 81% và lồi 81% → 77%.

Ngưỡng mới: `dowel` 0,262 mm (cũ 0,339), `cable_gland` 0,362 mm (cũ 0,537).

## 7. Kết quả trên `test` (chấm một lần, sau khi commit quyết định)

| | Trước | Sau |
|---|---|---|
| `cable_gland` | 43/85, loại nhầm 0/21, AUROC 0,793 | 50/85, 0/21, 0,866 (thêm 12 lỗi, mất 5) |
| `dowel` | 104/104, loại nhầm 0/26, AUROC 1,000 | 101/104, 1/26, 0,995 |

Bản Python và C++ cùng kết luận trên cả 711 mẫu, điểm lệch tối đa 0,0001 mm. Không chỉnh gì sau khi thấy kết quả.

`test` của `cable_gland` đã được xem hai lần. Lần xem đầu cũng ảnh hưởng tới phép thử: cỡ lỗi giả
Ø 4 và Ø 7 mm chọn theo cỡ lỗ thủng và vùng hỏng ren thấy trong `test`.

## 8. Thử ảnh màu

Ý tưởng: một mạng nhận dạng ảnh đã huấn luyện sẵn mô tả từng vùng nhỏ của ảnh màu; vùng nào không
giống vùng nào của các mẫu tốt thì là lỗi. Điều kiện đặt trước: bắt được ít nhất 60% ở cả hai loại
vết giả, và khi ghép với phép đo 3D ở cùng mức loại nhầm 5%, trung bình 8 loại lỗi 3D giảm không
quá 5 điểm.

**Kết quả: không đạt, không đưa vào.** Dùng anomalib 2.9.1 (PatchCore, `timm/resnet18.tv_in1k`), 47 mẫu tham chiếu. Ngưỡng lấy từ 146 mẫu tốt. Thử năm cấu hình trên nhóm `dev` (23 mẫu `validation`, 1 mẫu `train`), chọn ảnh 800 px có thêm 6 góc xoay, rồi xác nhận trên 24 mẫu `train` khác.

| | Mức cần | `dev` | xác nhận |
|---|---|---|---|
| Vết sẫm 40% Ø 3 mm | ≥ 60% | 71% | 75% |
| Vết xước ±20% Ø 7 mm | ≥ 60% | 58% | **58%** |
| Ghép ở mức loại nhầm 5%: trung bình 8 lỗi 3D | giảm ≤ 5 điểm | 57,8 → 50,5% (−7,3) | 54,7 → 49,5% (**−5,2**) |

Thời gian: 1,08 giây mỗi ảnh trên một nhân, 0,26 giây với 8 luồng. Chỗ điểm cao trên ốc tốt thường là chữ dập nổi trên vành lục giác và ánh lóe trên ren. Vết giả chưa chắc giống hỏng ren thật; `test` không được mở.
