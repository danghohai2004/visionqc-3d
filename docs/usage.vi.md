# Chạy lại kết quả, huấn luyện và kiểm tra

[Về README](../README.vi.md) · [English](usage.md)

Trước hết hãy build chương trình và cài các gói Python như trong [README](../README.vi.md#cài-đặt-và-chạy).

## Dữ liệu

Tải `dowel` và `cable_gland` từ [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), giải nén vào `datasets/mvtec_3d_ad/<sản phẩm>/`. Giấy phép CC BY-NC-SA 4.0, không đưa lên GitHub.

| | `train` (tốt) | `validation` (tốt) | `test` |
|---|---|---|---|
| `dowel` | 288 | 34 | 26 tốt, 104 lỗi |
| `cable_gland` | 223 | 23 | 21 tốt, 87 lỗi |

- Ảnh màu: PNG 400×400. Ảnh 3D: TIFF 400×400×3, float32, đơn vị mét, cùng lưới pixel với ảnh màu; `(0, 0, 0)` là điểm không đo được.
- Kiểm tra dữ liệu đã tải: `.venv/bin/python scripts/inspect_dataset.py`

## Chạy lại kết quả

```bash
.venv/bin/python scripts/evaluate_3d.py
```

```bash
.venv/bin/python scripts/characterize_3d.py
```

Hai lệnh trên dùng `dowel`. Số về vết lõm có ảnh màu lấy từ `scripts/characterize_colour.py --config configs/cable_gland.yaml`, cần mạng đã huấn luyện và mất khoảng 20 phút. Sản phẩm thứ hai thêm `--config configs/cable_gland.yaml`, mỗi lệnh mất 2–4 phút trên 8 nhân. Kết quả nằm trong `results/<sản phẩm>/`.

Đối chiếu với bản Python (mất khoảng 9 phút với `cable_gland`):

```bash
.venv/bin/python scripts/evaluate_3d.py --engine python
```

```bash
.venv/bin/python scripts/compare_engines.py --product dowel
```

## Huấn luyện mạng

Chỉ cần cho `cable_gland`. Trọng số không kèm trong repo, vì giấy phép của bộ dữ liệu không cho dùng thương mại. Các gói thêm khá nặng; card đồ họa 4 GB là đủ.

```bash
.venv/bin/pip install -r requirements-train.txt
```

```bash
.venv/bin/python scripts/train_network.py data --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/train_network.py real-gate --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/train_network.py final --config configs/cable_gland.yaml
```

`real-gate` huấn luyện sáu mạng, chấm mỗi nửa ảnh lỗi đúng một lần và từ chối chấm lại. `final` chỉ chạy khi cổng đã đạt; nó huấn luyện ba mạng trên mọi ảnh lỗi rồi ghi mô hình vào `results/cable_gland/with_network/`. Trên card RTX 3050 của laptop, mỗi mạng mất khoảng 20 phút.

Khi cách đo thay đổi, `recheck` chấm lại sáu mạng mà không huấn luyện, và dừng nếu kết quả kém đi. Lệnh này cũng tạo hai mô hình dùng cho ảnh động trong README, trong đó mỗi mạng chỉ gặp những lỗi nó chưa học:

```bash
.venv/bin/python scripts/train_network.py recheck --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/make_demo.py
```

## Kiểm tra một sản phẩm

`evaluate_3d.py` tạo sẵn file mô hình gồm các mẫu tốt và ngưỡng:

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

Mô hình có mạng thì cần thêm ảnh màu, là file PNG cùng tên:

```bash
cpp/build/visionqc inspect --model results/cable_gland/with_network/model.yml.gz --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/cable_gland/test/hole/xyz/010.tiff
```

- Mã thoát: 0 `OK`, 1 `REVIEW`, 2 `NG`, 3 `UNMEASURABLE`, 4 lỗi chương trình. Nhiều file thì lấy mã cao nhất, nên 0 luôn nghĩa là mọi sản phẩm đều đạt.
- Một sản phẩm quét ở nhiều góc thì truyền mọi ảnh quét của nó trong một lệnh: mã thoát là kết luận xấu nhất trong các góc. Đây mới là cách gộp; bộ ảnh không có sản phẩm nào quét ở nhiều góc để thử.
- Log CSV có một dòng cho mỗi sản phẩm: thời điểm, kết luận, lý do, điểm, ngưỡng, vị trí và kích thước từng lỗi.
- `--heatmap-dir` ghi bản đồ lệch và ảnh khoanh lỗi. `--multi` cho phép nhiều sản phẩm nằm rời trong một ảnh.
- Thiếu ngưỡng `NG`, hoặc mô hình có mạng mà thiếu ảnh màu, thì chương trình từ chối kiểm tra.

### Chạy thường trực ở trạm

`--stdin` thay cho danh sách file: chương trình nạp mô hình một lần rồi chờ. Mỗi dòng gửi vào là một file XYZ. Mỗi file được trả lời ngay, kết thúc bằng dòng `DONE  <mã>  <file>`, với mã như bảng mã thoát ở trên:

```bash
echo datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff | cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --stdin
```

File hỏng hoặc không có thì trả mã 4 và chương trình chạy tiếp. Chương trình dừng khi đầu vào đóng lại. Phần nối với tín hiệu chụp và cơ cấu gạt hàng thì chưa có, vì tùy máy ở trạm.

## Thêm sản phẩm và xem lại

Sản phẩm mới: thu ảnh quét hàng tốt và đặt giới hạn trong một file mới ở `configs/`.

Để xem lại các con nghi ngờ của một lượt, dùng log riêng cho lượt đó rồi tạo trang xem:

```bash
.venv/bin/python scripts/review_page.py --log results/log.csv --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --out results/review.html
```
