# VisionQC 3D

Kiểm tra lỗi sản phẩm bằng ảnh RGB + point cloud (MVTec 3D-AD): phát hiện lỗi hình học từ 3D và lỗi bề mặt từ 2D, sau đó gộp kết quả thành OK/NG kèm vùng lỗi.

Dự án đang ở giai đoạn prototype trên benchmark, chưa phải hệ thống triển khai nhà máy.

## Trạng thái hiện tại

- [x] Tải và kiểm tra dữ liệu `dowel` của MVTec 3D-AD.
- [x] Module đọc dữ liệu: RGB, XYZ (float32, mét), ground-truth mask, mask điểm invalid.
- [x] Script kiểm tra toàn bộ dataset và xuất point cloud mẫu.
- [x] Baseline 3D (nhiều mẫu tham chiếu + ICP + khoảng cách bề mặt), đánh giá AUROC và FN/FP.
- [ ] Chỉ số PRO cho baseline 3D.
- [ ] PatchCore 2D (ResNet-18 baseline) + so sánh 2D / 3D / fusion.
- [ ] Robustness (tối, mờ, nhiễu, mất điểm 3D).
- [ ] ONNX + suy luận C++, giao diện, SQLite.

## Cấu trúc

```
vision-qc-inspection/
├── README.md
├── requirements.txt
├── .gitignore
├── pytest.ini
├── configs/
│   └── config.yaml              # category, dataset root, image size, ngưỡng
├── src/visionqc/
│   ├── __init__.py
│   ├── mvtec3d.py               # đọc RGB/XYZ/GT, list sample, thống kê
│   ├── baseline3d.py            # tách nền, so khớp mẫu, bản đồ sai lệch
│   ├── train.py                 # huấn luyện PatchCore (sẽ làm)
│   ├── infer.py                 # 1 ảnh → OK/NG + heatmap (sẽ làm)
│   ├── evaluate.py              # AUROC, chọn ngưỡng, FN/FP
│   ├── robustness.py            # thử ảnh tối, mờ, xoay, mất điểm
│   ├── export_onnx.py           # xuất ONNX
│   ├── database.py              # lịch sử SQLite
│   └── measure.py               # đo kích thước (để sau)
├── scripts/
│   ├── inspect_dataset.py       # kiểm tra dataset + visualize point cloud
│   └── evaluate_3d.py           # chạy và đánh giá baseline 3D
├── cpp/                         # suy luận C++ (sẽ làm)
├── app/                         # giao diện PySide6 (sẽ làm)
├── tests/
│   ├── test_mvtec3d.py
│   ├── test_baseline3d.py
│   ├── test_evaluate.py
│   └── test_inspect_dataset.py
├── datasets/                    # MVTec 3D-AD (không đưa lên GitHub)
├── models/
├── results/                     # PLY/PNG, heatmap, log
└── docs/
```

## Dữ liệu

Đã tải riêng category `dowel` của MVTec 3D-AD vào `datasets/mvtec_3d_ad/dowel/`.

| Split | Số mẫu |
|---|---|
| `train/good` | 288 mẫu tốt (RGB + XYZ) |
| `validation/good` | 34 mẫu tốt (dùng chọn ngưỡng) |
| `test` | 130 mẫu: `good` 26, `bent` 27, `combined` 26, `contamination` 26, `cut` 25 |

- Ảnh RGB: PNG 400×400, uint8.
- XYZ: TIFF 400×400×3, float32, đơn vị mét, pixel-aligned với RGB; pixel `(0, 0, 0)` là điểm không hợp lệ (~1,17% trung bình).
- GT mask: PNG 400×400, `0 = good`, `253 = cut`, `254 = contamination`, `255 = bent`; `combined` chứa nhiều nhãn.
- License: CC BY-NC-SA 4.0 (phi thương mại, ghi nguồn). Không đưa `datasets/` lên GitHub.

## Cài đặt

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Lưu ý: `torch`/`torchvision` cho GPU cần cài theo hướng dẫn của PyTorch nếu dùng CUDA; bản CPU vẫn chạy được baseline 3D.

## Kiểm tra dữ liệu

```bash
.venv/bin/python scripts/inspect_dataset.py
```

- Kiểm tra toàn bộ 452 mẫu: ghép cặp RGB/XYZ/GT, shape, phần trăm pixel invalid.
- Lưu point cloud mẫu đầu tiên (`train/good/000`) ra `results/train_good_000_cloud.ply` và `.png`.
- Tuỳ chọn: `--limit 3` để kiểm tra nhanh vài mẫu, `--show` để mở cửa sổ Open3D.

Kết quả lần chạy đầu: 452 mẫu hợp lệ; invalid pixel 0,86%–1,54% (trung bình 1,17%).

## Baseline 3D

```bash
.venv/bin/python scripts/evaluate_3d.py
```

1. Fit mặt nền, giữ cụm điểm lớn nhất cao hơn nền 2 mm.
2. Khớp ICP với 24 mẫu tốt lấy đều từ `train`, giữ 7 mẫu giống nhất (vật có nhiều góc lăn nên một mẫu không đủ).
3. Đo khoảng cách hai chiều vật ↔ mẫu, làm mượt 15×15 pixel. Điểm số là sai lệch lớn nhất (mm).
4. Ngưỡng OK/NG giữ lại 95% mẫu tốt của `validation` (`threshold.validation_keep`).

Kết quả trên `test` của `dowel` (104 mẫu lỗi, 26 mẫu tốt), ngưỡng 0,496 mm:

| Image AUROC | Pixel AUROC | Bỏ sót (FN) | Loại nhầm (FP) |
|---|---|---|---|
| 0,999 | 0,996 | 2/104 | 0/26 |

Ghi chú khi đọc kết quả:

- Tham số được chọn trên `train`/`validation` với lỗi giả (lõm, lồi, cắt), không dùng `test`.
- Số FN/FP nhạy với ngưỡng: giữ 90% → FN 1, FP 1; giữ 100% → FN 11, FP 0. Chỉ có 34 mẫu validation nên ngưỡng còn dao động.
- Hai lỗi bị sót (`contamination/019`, `cut/018`) đều rất nhỏ.
- Pixel AUROC cao một phần vì phần lớn pixel là nền; cần thêm PRO để đánh giá định vị.
- Khoảng 0,3 giây/ảnh khi chạy riêng một tiến trình trên Ryzen 7 5800H. Mới thử trên `dowel`.

Điểm từng mẫu, `metrics.json` và ảnh các ca sai nằm trong `results/baseline3d/`.

## Kiểm thử

```bash
.venv/bin/pytest -q
```

Nếu môi trường đã source ROS 2 và pytest báo lỗi plugin `launch_testing`, chạy:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest -q
```

## Roadmap

1. **Bản 1 — 3D only:** đã có baseline hình học, anomaly map, image/pixel AUROC và FN/FP tại ngưỡng; còn thiếu PRO.
2. **Bản 2 — 2D + fusion:** PatchCore ResNet-18 trên RGB, so sánh 2D vs 3D vs fusion; robustness với ảnh tối/mờ/nhiễu/mất điểm.
3. **Bản 3 — triển khai:** export ONNX, suy luận C++, giao diện PySide6, lưu lịch sử SQLite.
