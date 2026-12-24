# VisionQC 3D

[English](README.md) (bản chính, ngắn hơn)

Kiểm tra lỗi hình học của sản phẩm bằng point cloud (dữ liệu MVTec 3D-AD): so hình dạng với các mẫu tốt, kết luận OK / NG / không đo được, kèm vị trí và kích thước lỗi.

Dự án đang ở giai đoạn prototype trên benchmark, chưa phải hệ thống triển khai nhà máy.

## Trạng thái hiện tại

- [x] Tải và kiểm tra dữ liệu `dowel` của MVTec 3D-AD.
- [x] Module đọc dữ liệu: RGB, XYZ (float32, mét), ground-truth mask, mask điểm invalid.
- [x] Script kiểm tra toàn bộ dataset và xuất point cloud mẫu.
- [x] Kiểm tra một sản phẩm: OK / NG / không đo được, kèm vị trí và kích thước lỗi.
- [x] Đánh giá: AUROC, FN/FP, bảng đánh đổi ngưỡng, cỡ lỗi phát hiện được, độ lặp lại.
- [x] Bộ kiểm tra bằng C++, cho cùng kết luận với bản Python trên cả 711 mẫu đối chiếu.
- [x] Sản phẩm thứ hai (`cable_gland`): đo được, còn sót 35/85 lỗi.
- [x] README tiếng Anh. CI dựng chương trình và chạy test trên GitHub, đã đạt.

## Cấu trúc

```
visionqc-3d/
├── README.md                    # tiếng Anh
├── README.vi.md
├── LICENSE                      # MIT, chỉ cho phần code
├── .github/workflows/ci.yml     # build và chạy test
├── requirements.txt
├── .gitignore
├── pytest.ini
├── configs/
│   ├── config.yaml              # dowel: dataset, giới hạn đầu vào, ngưỡng
│   └── cable_gland.yaml
├── src/visionqc/
│   ├── __init__.py
│   ├── mvtec3d.py               # đọc RGB/XYZ/GT, list sample, thống kê
│   ├── baseline3d.py            # tách nền, so khớp mẫu, bản đồ sai lệch
│   ├── inspection.py            # kiểm tra đầu vào, kết luận, tách lỗi
│   ├── cpp_engine.py            # gọi chương trình C++ từ Python
│   ├── synthetic.py             # lỗi và sự cố giả
│   └── evaluate.py              # AUROC, chọn ngưỡng, FN/FP, cận tin cậy
├── scripts/
│   ├── inspect_dataset.py       # kiểm tra dataset + visualize point cloud
│   ├── evaluate_3d.py           # chọn ngưỡng, đánh giá trên test
│   ├── characterize_3d.py       # cỡ lỗi phát hiện được, độ lặp lại, sự cố
│   └── compare_engines.py       # đối chiếu bản C++ với bản Python
├── cpp/                         # chương trình kiểm tra visionqc (C++17)
│   ├── include/visionqc/        # geometry, inspector, model
│   ├── src/                     # thư viện và main.cpp
│   └── tests/                   # GTest
├── tests/
│   ├── scenes.py                # cảnh tổng hợp dùng chung
│   ├── test_mvtec3d.py
│   ├── test_baseline3d.py
│   ├── test_inspection.py
│   ├── test_synthetic.py
│   ├── test_cpp_engine.py       # bỏ qua nếu chưa build C++
│   ├── test_compare_engines.py
│   ├── test_evaluate.py
│   ├── test_scripts.py
│   └── test_inspect_dataset.py
├── datasets/                    # MVTec 3D-AD (không đưa lên GitHub)
├── results/                     # PLY/PNG, heatmap, log
└── docs/                        # thiết kế, bản ghi thử nghiệm, giải thích
```

## Dữ liệu

Dùng hai sản phẩm `dowel` và `cable_gland` của MVTec 3D-AD, đặt trong `datasets/mvtec_3d_ad/<sản phẩm>/`. Bảng dưới là của `dowel`; `cable_gland` có 223 mẫu `train`, 23 `validation` và 108 `test`.

| Split | Số mẫu |
|---|---|
| `train/good` | 288 mẫu tốt: 48 làm tham chiếu, 240 để chọn ngưỡng |
| `validation/good` | 34 mẫu tốt: chọn ngưỡng, đặt lỗi giả |
| `test` | 130 mẫu: `good` 26, `bent` 27, `combined` 26, `contamination` 26, `cut` 25 |

- Ảnh RGB: PNG 400×400, uint8.
- XYZ: TIFF 400×400×3, float32, đơn vị mét, pixel-aligned với RGB; pixel `(0, 0, 0)` là điểm không hợp lệ (~1,17% trung bình).
- GT mask: PNG 400×400, `0 = good`; tên các nhãn khác đọc từ `class_ids.json`. `combined` chứa nhiều nhãn.
- License: CC BY-NC-SA 4.0 (phi thương mại, ghi nguồn). Không đưa `datasets/` lên GitHub.

## Cài đặt

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Phần C++ (Ubuntu 24.04):

```bash
sudo apt install cmake g++ pkg-config libeigen3-dev libopencv-dev libflann-dev libgtest-dev
```

```bash
cmake -S cpp -B cpp/build && cmake --build cpp/build -j4
```

## Kiểm tra dữ liệu

```bash
.venv/bin/python scripts/inspect_dataset.py
```

- Kiểm tra toàn bộ 452 mẫu: ghép cặp RGB/XYZ/GT, shape, phần trăm pixel invalid.
- Lưu point cloud mẫu đầu tiên (`train/good/000`) ra `results/train_good_000_cloud.ply` và `.png`.
- Tuỳ chọn: `--limit 3` để kiểm tra nhanh vài mẫu, `--show` để mở cửa sổ Open3D.

Kết quả lần chạy đầu: 452 mẫu hợp lệ; invalid pixel 0,86%–1,54% (trung bình 1,17%).

## Kiểm tra sản phẩm

| Kết luận | Ý nghĩa |
|---|---|
| `OK` | Đo được và mọi sai lệch trong ngưỡng |
| `NG` | Đo được và có vùng sai lệch vượt ngưỡng |
| `UNMEASURABLE` | Đầu vào bất thường: khay trống, có vật lạ, sản phẩm ra ngoài khung, mất điểm (rải rác hoặc cả mảng) |

Cách đo:

1. Fit mặt nền, gom các điểm cao hơn mặt khay thành cụm, kiểm tra đầu vào. Giới hạn đầu vào đặt riêng cho từng sản phẩm trong `configs/`.
2. Khớp ICP với 48 mẫu tốt của `train`, giữ 20 mẫu giống nhất (chọn trên `train`, xem bên dưới).
3. Đo khoảng cách hai chiều vật ↔ mẫu, bỏ qua bề mặt chỉ bị che khuất trong lần chụp; mỗi vùng vượt ngưỡng là một lỗi.
4. Ngưỡng giữ lại 95% trong 274 mẫu tốt không dùng làm tham chiếu (`threshold.good_keep`).

### Dùng chương trình

`evaluate_3d.py` tạo sẵn mô hình kèm ngưỡng. Kiểm tra một sản phẩm:

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

- Mã thoát: 0 OK, 1 NG, 2 không đo được, 3 lỗi. Nhiều file thì lấy mã cao nhất, nên 0 luôn có nghĩa là mọi file đều OK.
- Log CSV ghi nối: kết luận, lý do, điểm (mm), ngưỡng, vị trí và kích thước từng lỗi (`hàng:cột:đỉnh mm:cỡ mm`), thời gian. File hỏng cũng có dòng `ERROR`.
- Ảnh `.png` khoanh lỗi cho người xem, `.tiff` là bản đồ sai lệch (mm). Không ghi đè ảnh cũ.
- Thiếu ngưỡng thì chương trình từ chối kiểm tra. Tạo mô hình cho sản phẩm khác: `visionqc build-model --out <model.yml.gz> --threshold <mm> <xyz mẫu tốt...>`.

### Kết quả trên `test` của `dowel`

Mọi số liệu dưới đây đo từ chính chương trình C++. Bản Python cho cùng kết luận trên 404 mẫu, điểm lệch không quá 0,0001 mm (`compare_engines.py`).

| Image AUROC | Bỏ sót | Loại nhầm | Điểm nóng nhất trúng vùng lỗi |
|---|---|---|---|
| 0,995 | 3/104 (tỉ lệ thật ≤ 7,3%) | 1/26 (tỉ lệ thật ≤ 17,0%) | 98% |

Đọc số liệu này cần dè dặt:

- **`test` đã được dùng nhiều lần** trong lúc phát triển, nên không còn hoàn toàn khách quan.
- **Bản trước đạt 104/104 và 0/26**, nhưng với khoảng cách tới ngưỡng rất hẹp. Bản này sót `contamination/019`, `contamination/021`, `bent/014` và loại nhầm `good/012`. Hai mẫu bẩn có vết nhô lên: bản cũ đếm phần bề mặt dưới vết bẩn là "thiếu" nên vô tình có thêm một dấu hiệu.
- **Loại nhầm thật vẫn khoảng 5%**, vì ngưỡng được đặt như vậy: trên các mẫu tốt dùng để chọn ngưỡng là 14/274.

Đổi ngưỡng thì đánh đổi giữa bỏ sót và loại nhầm:

| Giữ lại mẫu tốt | Ngưỡng (mm) | Bỏ sót | Loại nhầm |
|---|---|---|---|
| 90% | 0,234 | 3/104 | 1/26 |
| 95% | 0,262 | 3/104 | 1/26 |
| 98% | 0,295 | 5/104 | 1/26 |
| 99% | 0,324 | 6/104 | 1/26 |
| 100% | 0,448 | 12/104 | 0/26 |

### Chọn số mẫu so kỹ

*Đo bằng cách đo trước khi sửa phần che khuất.*

Đo trên phần `train` không làm tham chiếu: 80 mẫu tốt, và 40 mẫu khác cho mỗi loại lỗi giả (lõm 1 mm Ø 3 và Ø 4 mm, khuyết Ø 2,5 mm). Mỗi dòng dùng ngưỡng 95% của chính nó.

| Số mẫu | Ngưỡng (mm) | Bắt được | Điểm đổi nhiều nhất khi xoay sản phẩm 180° |
|---|---|---|---|
| 7 (bản trước) | 0,503 | 79/120 | 0,168 mm |
| 12 | 0,377 | 110/120 | 0,306 mm |
| 16 | 0,341 | 109/120 | 0,072 mm |
| **20** | 0,307 | 111/120 | 0,060 mm |
| 30 | 0,297 | 109/120 | 0,068 mm |
| 48 | 0,274 | 104/120 | 0,030 mm |

Nếu chỉ xét số lỗi bắt được thì từ 12 đến 30 gần như nhau. Chọn 20 vì điểm ổn định hơn mức 12, và nhanh hơn các mức trên.

### Lỗi nhỏ đến đâu thì bắt được

Lỗi giả có kích thước biết trước, đặt ngẫu nhiên lên 34 mẫu `validation`. Trong ngoặc là cận dưới 95%:

| Loại lỗi giả | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Lõm 1 mm | 79% (≥ 65%) | 97% (≥ 87%) | 97% (≥ 87%) | 100% (≥ 92%) |
| Lồi 1 mm | 56% (≥ 40%) | 88% (≥ 75%) | 94% (≥ 83%) | 97% (≥ 87%) |
| Khuyết | 88% (≥ 75%) | 94% (≥ 83%) | 97% (≥ 87%) | 100% (≥ 92%) |

2 trong 34 mẫu này vốn đã bị báo NG khi chưa tạo lỗi, nên tới 6 điểm phần trăm trong các tỉ lệ ở cỡ nhỏ không phải do thấy lỗi. Chỏm cầu lồi thoai thoải khó thấy hơn: cao 1 mm, Ø 4 mm bắt được 79%.

### Đầu vào bất thường và đo lại (giả lập)

- Khay trống, vật lạ bên cạnh, mất 40% điểm, lệch khung: 136/136 lần ra `UNMEASURABLE`, không lần nào ra `OK`. Không mẫu tốt nào trong 300 mẫu đo bị báo `UNMEASURABLE`.
- Đo lại cùng một sản phẩm sau khi xoay, nghiêng, thêm nhiễu: điểm lệch chuẩn 0,014 mm (mẫu tốt) và 0,022 mm (khuyết 4 mm); 0/20 trường hợp đổi kết luận. Với `cable_gland`: 0,012 mm cả hai, 1/20 đổi kết luận.

### Kết quả trên sản phẩm thứ hai, `cable_gland`

![Năm ốc siết cáp: cong và khuyết bị báo NG, lỗ nhỏ và ren mòn bị sót](docs/images/cable_gland.jpg)

*Ảnh phỏng theo MVTec 3D-AD, CC BY-NC-SA 4.0.*

**Lần chạy đầu, giữ nguyên tham số của `dowel`: không đo được mẫu tốt nào.** Nguyên nhân tìm trên `train` và `validation`: vật cao gần 40 mm kéo lệch mặt khay, khay tối mất điểm lấm tấm, vật tự che khuất và khay gợn cao hơn. Tham số mới được commit trước khi chấm `test`: bắt 43/85 lỗi.

**Lần chạy thứ hai: chỗ bị che khuất không phải là thiếu vật liệu.** Xem [cách thử và số đo](docs/thu-nghiem/cable-gland.md) và [giải thích](docs/giai-thich/giai-doan-4.md).

| | Lần đầu | Lần hai |
|---|---|---|
| `cable_gland`: bắt được, loại nhầm, AUROC | 43/85, 0/21, 0,793 | 50/85, 0/21, 0,866 |
| `dowel`: bắt được, loại nhầm, AUROC | 104/104, 0/26, 1,000 | 101/104, 1/26, 0,995 |
| Lỗi giả trên mẫu `cable_gland` chưa dùng để chọn cách làm (8 loại) | 38% | 49% |
| Lỗi giả trên `dowel` (17 loại) | 79% | 90% |

`test` của `cable_gland` đã được chấm hai lần, và lần đầu có ảnh hưởng tới cỡ lỗi giả được chọn, nên con số thứ hai kém khách quan hơn. Cách mới làm `dowel` kém đi 3 lỗi; quyết định dùng chung đã commit trước khi chấm nên không đổi lại theo `test`.

Kết quả lần hai:

| Image AUROC | Bỏ sót | Loại nhầm | Điểm nóng nhất trúng vùng lỗi |
|---|---|---|---|
| 0,866 | 35/85 (tỉ lệ thật ≤ 50,7%) | 0/21 (tỉ lệ thật ≤ 13,3%) | 72% |

| Loại lỗi | Bắt được |
|---|---|
| Cong | 20/20 |
| Khuyết | 17/22 |
| Thủng | 5/21 |
| Hỏng ren | 8/22 |

Hai mẫu lỗi khác ra `UNMEASURABLE`, không phải `OK`. Trong 199 mẫu tốt giữ riêng của `train` và `validation` có 5 mẫu bị báo `UNMEASURABLE`.

Lỗi thủng và hỏng ren bị sót vì chúng nông: một nửa số mẫu này có điểm dưới 0,32 mm, trong khi ngưỡng là 0,362 mm vì các mẫu tốt vốn đã khác nhau. Ảnh màu nhìn rõ các lỗi này, nên sản phẩm này có lẽ cần dùng thêm màu.

**Đã thử ảnh màu, chưa đưa vào.** PatchCore (anomalib, ResNet-18), vết giả trên mẫu tốt, không dùng ảnh `test`. Trên 24 mẫu để riêng: bắt 75% vết sẫm Ø 3 mm và 58% vết xước Ø 7 mm (mức đặt trước: 60% cả hai). Ghép với 3D ở cùng mức loại nhầm 5% thì tỉ lệ bắt lỗi 3D giảm từ 55% xuống 50% (mức cho phép: 5 điểm). Chi tiết trong [bản ghi thử nghiệm](docs/thu-nghiem/cable-gland.md).

Lỗi giả trên 23 mẫu `validation` (cận dưới 95%):

| Loại lỗi giả | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Lõm 1 mm | 35% (≥ 19%) | 61% (≥ 42%) | 70% (≥ 50%) | 78% (≥ 60%) |
| Lồi 1 mm | 4% (≥ 0%) | 52% (≥ 34%) | 74% (≥ 55%) | 74% (≥ 55%) |
| Khuyết | 78% (≥ 60%) | 96% (≥ 81%) | 96% (≥ 81%) | 96% (≥ 81%) |

### Muốn đưa vào nhà máy thì còn thiếu gì

Bản này chấm các ảnh quét đã lưu thành file. Những phần dùng lại được cho trạm thật:

- Ảnh quét hỏng được báo "không đo được", không bị coi là hàng tốt.
- Chạy bằng CPU, không cần card đồ họa, dùng dưới 200 MB bộ nhớ.
- Cài đặt sản phẩm mới chỉ cần mẫu tốt. Nhà máy thường có rất ít mẫu lỗi.
- Mỗi sản phẩm có thể lưu một dòng log CSV và ảnh khoanh lỗi để tra lại.

Những việc còn phải làm, gần đúng theo thứ tự:

| Còn thiếu | Vì sao cần | Bước đầu tiên |
|---|---|---|
| Máy quét và sản phẩm thật | Mọi ảnh đều từ một bộ dữ liệu công khai. Máy quét khác thì nhiễu và điểm mù cũng khác | Quét khoảng 50 mẫu tốt và các lỗi đã biết của một sản phẩm, rồi đo lại như ở trên |
| Độ lặp lại trên vật thật | Hiện mới giả lập | Quét 10 sản phẩm, mỗi cái 10 lần, nhấc ra đặt lại giữa các lần |
| Danh sách lỗi phải bắt | Thế nào là đủ tốt tùy thiệt hại của mỗi lần sót. `cable_gland` vẫn sót 35/85 lỗi | Thống nhất với bộ phận chất lượng cỡ lỗi nhỏ nhất phải bắt, rồi thử đúng cỡ đó |
| Cách xử lý loại nhầm | Ngưỡng loại khoảng 5% hàng tốt, tức cứ 1.000 cái có khoảng 50 cái phải xem lại | Chọn người xem lại, hoặc chấp nhận sót nhiều hơn để báo nhầm ít đi |
| Kết nối dây chuyền | Chương trình đọc file, chưa có tín hiệu chụp và tín hiệu gạt hàng lỗi | Cho chương trình chạy thường trực. Hiện mỗi lần gọi phải nạp lại mô hình, thêm 0,35 giây (`dowel`) hoặc 0,75 giây (`cable_gland`) |
| Tốc độ theo nhịp trạm | Trên laptop đang dùng, riêng phần tính cho phép khoảng 3 `dowel` mỗi giây, hoặc 50 `cable_gland` mỗi phút, chưa kể quét và đưa hàng vào | Hỏi thời gian cho phép mỗi sản phẩm trước, rồi đo trên máy tính sẽ dùng |
| Theo dõi trôi lệch | Khuôn mòn hoặc máy quét bị xê dịch làm điểm đổi dần | Mỗi ca đo lại một mẫu chuẩn và vẽ điểm của nó |

Với các số hiện tại, chỗ dùng thực tế đầu tiên là trạm kiểm tra lấy mẫu, hoặc lớp kiểm tra thêm bên cạnh người kiểm hàng, cho sản phẩm như `dowel`. Chưa đủ để thay người kiểm hàng.

### Giới hạn

- Dữ liệu phòng thí nghiệm, không phải dữ liệu nhà máy. Sự cố và lỗi theo cỡ là giả lập.
- Vết lõm hoặc lồi nông (1 mm) rộng từ 4 mm trở xuống vẫn có thể bị sót.
- Vật lạ thấp hơn 4 mm trên khay không được phát hiện, vì bản thân mặt khay gợn tới 2,9 mm.
- Kích thước lỗi báo ra là ước lượng, thường nhỏ hơn thật với lỗi nông.
- Mỗi sản phẩm mới cần bộ mẫu tốt và giới hạn đầu vào riêng. Trên sản phẩm thứ hai vẫn sót 35/85 lỗi.
- Chỉ dùng hình dạng. Hư hại nông, vết xước, lỗi màu sẽ bị sót. Lần thử ảnh màu đầu tiên chưa đạt mức đặt ra.
- Mặt khay phải chiếm hơn nửa số điểm đo được.

### Tốc độ

Ryzen 7 5800H, mẫu `validation`, gồm đọc file, không gồm lúc nạp mô hình (khoảng 0,35 giây với `dowel`, 0,75 giây với `cable_gland`):

| | Một nhân: trung vị (p95) | Mọi nhân: trung vị (p95) |
|---|---|---|
| `dowel`, C++ | 1,01 s (1,24) | 0,26 s (0,31) |
| `cable_gland`, C++ | 5,32 s (5,59) | 1,10 s (1,19) |

Phần sửa che khuất làm chậm tối đa 3% so với bản trước đo cùng lúc. Bản Python + Open3D đo lần cuối trước khi sửa: 1,46 s một nhân, 0,82 s mọi nhân (`dowel`).

"Một nhân" là ghim tiến trình bằng `taskset`; chỉ đặt `OMP_NUM_THREADS=1` thì Open3D vẫn dùng thêm luồng.

Chạy lại:

```bash
.venv/bin/python scripts/evaluate_3d.py
.venv/bin/python scripts/characterize_3d.py
```

Sản phẩm thứ hai: thêm `--config configs/cable_gland.yaml` (khoảng 5 phút mỗi script). Thêm `--engine python` để chạy bản tham chiếu (lưu vào `results/dowel/baseline3d/`), rồi đối chiếu:

```bash
.venv/bin/python scripts/evaluate_3d.py --engine python
.venv/bin/python scripts/compare_engines.py --product dowel
```

Điểm từng mẫu, `metrics.json`, `characterization.json` và ảnh các ca sai nằm trong `results/dowel/inspector_cpp/`.

## Kiểm thử

```bash
.venv/bin/pytest -q
ctest --test-dir cpp/build -j4
```

Nếu môi trường đã source ROS 2 và pytest báo lỗi plugin `launch_testing`, chạy:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest -q
```

## Tài liệu

[Bản thiết kế](docs/specs/2026-12-24-visionqc-inspection-design.md) · [Thử nghiệm trên cable_gland](docs/thu-nghiem/cable-gland.md) · [Giải thích giai đoạn 1](docs/giai-thich/giai-doan-1.md) · [Giải thích giai đoạn 2](docs/giai-thich/giai-doan-2.md) · [Giải thích giai đoạn 3](docs/giai-thich/giai-doan-3.md) · [Giải thích giai đoạn 4](docs/giai-thich/giai-doan-4.md)

## Giấy phép

Code dùng [giấy phép MIT](LICENSE). Giấy phép này không áp dụng cho bộ dữ liệu và các ảnh trong `docs/images/`: chúng theo [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), chỉ dùng phi thương mại.
