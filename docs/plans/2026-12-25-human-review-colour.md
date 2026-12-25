# Ảnh màu và kết luận "cần người xem" — Kế hoạch

**Mục tiêu:** trạm tự quyết ca rõ ràng, chuyển ca khó cho người, và bắt được lỗi bề mặt mà phép đo
hình dạng bỏ sót.

**Cách làm:** thử đường xuất mạng trước, rồi huấn luyện mạng nhỏ bằng lỗi giả và cho qua cổng kiểm
tra. Chỉ khi qua cổng mới đưa mạng vào C++. Phần `REVIEW` theo mm làm trong mọi trường hợp.

**Công cụ:** C++17, OpenCV 4.6 (`dnn`), Python 3.12, PyTorch 2.16.0, onnx 1.24.0.

**Thiết kế:** [2026-12-25-human-review-colour-design.md](../specs/2026-12-25-human-review-colour-design.md)

## Quy định chung

- Không tải, không cài gì khi chưa được đồng ý (Task 1).
- Không đọc `test` trước Task 14. Không chọn tham số nào từ `test`.
- Trước khi qua cổng (Task 6), không sửa file nào trong `cpp/`.
- Không commit `datasets/`, `results/`, `models/` hay trọng số mạng của dataset.
- Mạng không bao giờ tạo ra `NG`. Không báo `OK` khi ảnh màu thiếu, hỏng, hoặc mạng không chạy.
- Hàng tốt không qua thẳng: 10%. Hàng tốt bị loại thẳng: 1%. Thời gian thêm: ≤ 0,3 giây trên một nhân.
- Lỗi nhỏ nhất phải bắt: vết Ø 3 mm, xước dài 5 mm.
- Viết test trước, chạy thấy hỏng, rồi mới viết code. Một commit cho mỗi Task, trên nhánh
  `feature/human-review-colour`.
- Lệnh kiểm tra đầy đủ, gọi tắt là **kiểm tra chung**; phải qua hết ở cuối mỗi Task:

```bash
cmake --build cpp/build -j8 && ctest --test-dir cpp/build -j4 --output-on-failure && .venv/bin/pytest -q
```

## Tình huống dễ bị bỏ quên

Thiết kế không nói tới, nhưng người dùng dễ gặp. Mỗi dòng đã có test trong Task ghi kèm.

1. Ghi tiếp vào file log của bản cũ, khác số cột: phải báo lỗi, không trộn hai kiểu cột (Task 11).
2. Ảnh XYZ và ảnh màu cùng cỡ nhưng khác cỡ lúc huấn luyện: 1 pixel không còn ứng với cùng số mm,
   phải báo lỗi (Task 10).
3. Ảnh màu là ảnh xám hoặc 16 bit: phải báo lỗi, không tự đổi rồi chạy tiếp (Task 10).
4. Truyền `--threshold` thấp hơn ngưỡng xem trong mô hình: phải báo lỗi (Task 7).
5. Tạo dữ liệu huấn luyện bị ngắt giữa chừng: lần sau không được coi là đã đủ (Task 4).

## Các file

| File | Trách nhiệm | Task |
|---|---|---|
| `requirements-train.txt` (mới) | Gói chỉ cần khi huấn luyện | 1 |
| `src/visionqc/appearance.py` (mới) | Mạng, đầu vào của mạng, huấn luyện, xuất ONNX | 1, 5 |
| `src/visionqc/synthetic.py` | Thêm lỗi giả trên ảnh màu | 2 |
| `src/visionqc/evaluate.py`, `inspection.py` | Chọn cặp ngưỡng; điểm bề mặt, độ sáng | 3 |
| `scripts/evaluate_3d.py` | Chia nhóm mẫu; ngưỡng mới; chỉ số mới | 3, 7, 12 |
| `scripts/train_network.py` (mới) | Tạo dữ liệu, chọn số bước, chạy cổng, huấn luyện bản cuối | 4–6, 12 |
| `cpp/…/surface.hpp`, `surface.cpp` (mới) | Đọc và chạy mạng | 10 |
| `cpp/…/inspector`, `model`, `main.cpp` | `REVIEW`, nhiều con trong khung, mô hình có mạng, tham số mới | 7–11 |
| `src/visionqc/cpp_engine.py` | Truyền ảnh màu, đọc cột mới | 7, 8, 11 |
| `src/visionqc/frames.py`, `scripts/evaluate_frames.py` (mới) | Ghép khung nhiều con, chạy cổng của mục 12 | 8 |
| `docs/thu-nghiem/anh-mau-va-nguoi-xem.md` (mới) | Điều kiện đặt trước và mọi kết quả | 1, 6, 8, 9, 12–14 |

---

# Phần A — Có nên làm không

### Task 1: Thử đường đi từ PyTorch sang OpenCV

**File:** tạo `requirements-train.txt`, `src/visionqc/appearance.py`, `tests/test_appearance.py`,
`docs/thu-nghiem/anh-mau-va-nguoi-xem.md`.

**Tạo ra:**

```python
class SurfaceNet(nn.Module):
    def __init__(self, base: int = 12) -> None: ...   # 16 chậm hơn mức cho phép
    def forward(self, x: Tensor) -> Tensor: ...    # (N, 4, H, W) → logit (N, 1, H, W)

def network_input(rgb: np.ndarray, heat: np.ndarray) -> np.ndarray: ...   # float32 (4, H, W)
def export_onnx(net: SurfaceNet, path: Path, size: tuple[int, int] = (400, 400)) -> None: ...
```

- [x] **Bước 1: Hỏi rồi mới cài.** Khoảng 2,6 GB từ PyPI: `torch==2.16.0` (547 MB, kèm thư viện
  CUDA 13) và `onnx==1.24.0` (4 MB, bộ xuất của PyTorch cần tới). `requirements-train.txt` gồm
  `-r requirements.txt` và hai gói này. Cài vào `.venv`.

Kiểm tra: `.venv/bin/python -c "import torch; print(torch.cuda.is_available())"` in ra `True`.

- [x] **Bước 2: Viết test** trong `tests/test_appearance.py`, mở đầu bằng `pytest.importorskip("torch")`
  vì CI không cài PyTorch.

```python
def test_input_is_scaled_and_deviation_is_capped():
    rgb = np.full((32, 32, 3), 255, np.uint8)
    x = network_input(rgb, np.full((32, 32), 5.0))
    assert x.shape == (4, 32, 32) and x.dtype == np.float32
    assert x[:3].max() == 1.0 and x[3].max() == 2.0

def test_network_keeps_the_image_size():
    assert SurfaceNet(base=2)(torch.zeros(1, 4, 64, 64)).shape == (1, 1, 64, 64)

def test_exported_file_returns_probabilities(tmp_path):
    export_onnx(SurfaceNet(base=2).eval(), tmp_path / "n.onnx", size=(64, 64))
    graph = onnx.load(tmp_path / "n.onnx").graph
    assert [i.name for i in graph.input] == ["image"]
    assert [o.name for o in graph.output] == ["probability"]
    assert graph.node[-1].op_type == "Sigmoid"
```

- [x] **Bước 3: Viết code.** U-Net bốn lần giảm cỡ, số kênh `base × (1, 2, 4, 8, 16)`; mỗi tầng hai
  lần (Conv 3×3, BatchNorm, ReLU); giảm cỡ bằng MaxPool 2, tăng cỡ bằng ConvTranspose 2×2.
  `export_onnx` dùng `torch.onnx.export(..., dynamo=False, opset_version=11)` và gắn Sigmoid ở cuối.
- [x] **Bước 4: Đo bằng một chương trình C++ tạm trong thư mục nháp**, không đưa vào repo. Đầu vào
  là một mẫu `train` thật; đọc mạng bằng `cv::dnn::readNetFromONNX`; đo 20 lần sau một lần chạy bỏ đi,
  với `cv::setNumThreads(1)`.

**Đi tiếp khi:** lệch so với PyTorch ≤ 0,001 ở mọi pixel, và trung vị ≤ 0,3 giây. Nếu chậm hơn, thử
lần lượt `base` 12 rồi 8, lấy số lớn nhất đạt và đổi giá trị mặc định. Nếu OpenCV không đọc được hoặc
`base` 8 vẫn quá chậm thì dừng và báo lại.

- [x] **Bước 5: Ghi kết quả** vào `docs/thu-nghiem/anh-mau-va-nguoi-xem.md`, chép kèm ba điều kiện của
  cổng ở Task 6 **trước khi** huấn luyện. Commit `feat: small network that OpenCV can run`,
  trước đó là một commit riêng `docs: design and plan for human review and colour`.

### Task 2: Lỗi giả trên ảnh màu

**File:** sửa `src/visionqc/synthetic.py`; test `tests/test_synthetic.py`.

**Tạo ra:**

```python
SURFACE_KINDS = ("stain", "patch", "rough", "scratch")

def height_map(xyz, limits) -> tuple[mask, height, ground_xy]      # đổi tên từ _height_map

def paint_defect(
    rgb: np.ndarray, part: np.ndarray, ground_xy: np.ndarray, kind: str, size_mm: float,
    rng: np.random.Generator, donor: tuple[np.ndarray, np.ndarray] | None = None,
) -> tuple[np.ndarray, np.ndarray]:      # ảnh mới và mask lỗi; không sửa ảnh đầu vào
```

`size_mm` là đường kính, riêng `scratch` là chiều dài. `donor` là ảnh lấy mảnh cho `patch` kèm mask
vật của nó, để không lấy nhầm khay; bỏ trống thì lấy từ chính `rgb`. Hàm nhận sẵn `part` và `ground_xy` vì tách nền lại cho từng ảnh thì quá chậm.

| Kiểu | Giá trị cố định |
|---|---|
| `stain` | Viền méo; nhân mỗi kênh với `1 ± a`, a từ 0,15 đến 0,60, lệch giữa các kênh tối đa 0,1 |
| `patch` | Viền méo; mảnh lấy từ vùng vật của `donor`, dời ít nhất một đường kính |
| `rough` | Hình tròn; nhân với `1 + 0,2 × nhiễu đã làm mượt, độ lệch chuẩn 1` |
| `scratch` | Đoạn thẳng rộng 0,5 mm, hướng bất kỳ; nhân với 0,7 hoặc 1,3 |

- [x] **Bước 1: Viết test**, chạy với cả bốn kiểu trên `make_scene()` và một ảnh màu có vân.

```python
def test_paint_changes_only_the_mask_on_the_part(kind): ...
    # edited[~mask] == rgb[~mask]; mask nằm trong part; ảnh đầu vào không đổi
def test_paint_has_the_requested_size(kind): ...
    # stain, patch, rough cỡ 4 mm: đường kính tương đương từ 2,8 đến 4,4 mm
    # scratch cỡ 10 mm: khoảng cách xa nhất giữa hai pixel ≤ 10,8 mm, diện tích ≤ 7,5 mm²
def test_paint_is_mostly_on_the_part(kind): ...
    # 50 hạt giống: phần nhìn thấy luôn ≥ một nửa diện tích danh nghĩa
def test_same_seed_paints_the_same(kind): ...
def test_unknown_surface_kind_is_rejected(): ...      # ValueError có chữ "kind"
```

- [x] **Bước 2: Viết code.** Tâm lấy ngẫu nhiên trên vật; chọn lại tâm tới khi thấy được ít nhất nửa
  diện tích. Giá trị màu chặn trong 0–255.
- [x] **Bước 3: Nhìn bằng mắt.** Lưu mỗi kiểu ba ảnh trên mẫu `train` của `cable_gland` vào `results/`
  và xem: vết phải nằm trên vật và trông như vết trên bề mặt.
- [x] **Bước 4:** kiểm tra chung, commit `feat: simulated surface marks on the colour image`.

### Task 3: Chia nhóm mẫu, chọn cặp ngưỡng, điểm bề mặt

**File:** sửa `src/visionqc/evaluate.py`, `src/visionqc/inspection.py`, `scripts/evaluate_3d.py`; test
`tests/test_evaluate.py`, `tests/test_inspection.py`, `tests/test_scripts.py`.

**Tạo ra:**

```python
# evaluate.py
def review_limits(scores: ArrayLike, share: float) -> list[float]: ...
    # scores (số loại điểm, số mẫu tốt). Lấy cùng một thứ hạng k cho mọi loại điểm; k là số nhỏ nhất
    # để tỉ lệ mẫu có ít nhất một điểm lớn hơn ngưỡng của nó không vượt quá share.

# inspection.py
def part_region(part: np.ndarray) -> np.ndarray: ...   # từ pixel đầu tới pixel cuối của vật ở mỗi hàng
def surface_score(probability: np.ndarray, region: np.ndarray) -> float: ...
def brightness(rgb: np.ndarray, part: np.ndarray) -> float: ...    # trung vị độ xám trên vật

# scripts/evaluate_3d.py
def split_held_out(held_out: list[Sample]) -> tuple[list[Sample], list[Sample]]: ...   # học, chỉnh
```

- [x] **Bước 1: Viết test.**

```python
def test_one_score_keeps_the_requested_share():
    assert review_limits([np.arange(1, 101)], 0.10) == [90]

def test_two_scores_share_one_budget():
    up = np.arange(100); down = up[::-1]
    assert review_limits([up, down], 0.10) == [94, 94]       # 5 mẫu mỗi bên, tổng 10%

def test_surface_score_ignores_marks_off_the_part(): ...      # điểm 1.0 ngoài vùng → 0
def test_surface_score_averages_a_5x5_window(): ...           # một pixel 1.0 giữa vùng → 1/25
def test_part_region_covers_lost_points_inside_the_part(): ...
def test_good_parts_are_split_three_to_two():
    # 175 mẫu → 105 và 70; không trùng; thứ tự đầu vào không ảnh hưởng (xếp theo stem trước)
```

- [x] **Bước 2: Viết code.** `part_region` tách từ `_missing_share`, và `_missing_share` dùng lại nó.
  `split_held_out`: xếp theo `stem`, vị trí `i % 5 < 3` vào nhóm học. `brightness` dùng công thức xám
  của PIL (`convert("L")`), cùng công thức với OpenCV, lệch tối đa 1 mức do làm tròn.
- [x] **Bước 3:** kiểm tra chung, commit `feat: paired review limits and surface score`.

### Task 4: Tạo dữ liệu huấn luyện

**File:** tạo `scripts/train_network.py`, `tests/test_train_network.py`.

**Dùng:** `add_defect`, `height_map`, `choose_references`, `split_held_out`,
`cpp_engine.inspect_files(..., heatmaps=True)`.

**Tạo ra:** lệnh `python scripts/train_network.py data --config <yaml>`, và

```python
@dataclass(frozen=True)
class Part:                # một mẫu tốt đo được
    stem: str; rgb: np.ndarray; heat: np.ndarray; score: float
    mask: np.ndarray; region: np.ndarray; ground_xy: np.ndarray
    shapes: list[ShapeFault]     # kind, heat, mask, region, score của mỗi lỗi hình dạng giả

def load_group(folder: Path, group: str) -> list[Part]: ...    # group: "learn", "tune", "gate"
```

Lưu ở `results/<sản phẩm>/network/data/`. Mỗi mẫu tốt có một lần đo gốc, cộng thêm:

| Nhóm | Lỗi hình dạng cho mỗi mẫu |
|---|---|
| `learn` | 2 × `dent`, 2 × `hollow` (Ø 2–8 mm, sâu 0,3–1,5 mm), 2 × `lost` (Ø 2–6 mm) |
| `tune` | 1 × mỗi kiểu trên |
| `gate` | 8 × `bulge` Ø 4 mm cao 1 mm, 8 × `cut` Ø 3 mm |

Với `cable_gland` là khoảng 1.380 lần đo, mỗi lần 5,3 giây một nhân: chừng 15–20 phút với 8 tiến
trình, chạy ở nền. (Đo thật: 31 phút, vì tám tiến trình tranh nhau bộ nhớ.)

- [x] **Bước 1: Viết test** với chương trình C++ và cảnh `make_scene`. Script chỉ nạp
  PyTorch khi huấn luyện, nên test này chạy được cả trên CI.

```python
def test_unmeasurable_parts_are_left_out_and_counted(): ...
def test_unfinished_data_is_not_used(tmp_path): ...    # xoá index.json → load_group ném FileNotFoundError
def test_groups_do_not_share_parts(): ...
```

- [x] **Bước 2: Viết code.** `index.json` ghi sau cùng, gồm số mẫu mỗi nhóm và mẫu bị bỏ; `load_group`
  chỉ đọc khi có file này. Hạt giống của lỗi thứ `j` trên mẫu thứ `i` là `(i, j)`.
- [x] **Bước 3:** chạy cho `cable_gland`. Phải thấy: `learn` 103, `tune` 68, `gate` 23 mẫu đo được, 5
  mẫu bị bỏ kèm lý do. Khác số này thì tìm nguyên nhân trước.
- [x] **Bước 4:** kiểm tra chung, commit `feat: training data from good parts`.

### Task 5: Huấn luyện và chọn số bước

**File:** sửa `src/visionqc/appearance.py`, `scripts/train_network.py`; test `tests/test_appearance.py`.

**Tạo ra:**

```python
LEARNED = ("stain", "patch", "dent", "hollow", "lost")
UNSEEN = ("rough", "scratch", "bulge", "cut")

def train(parts, kinds, steps, seed, base=12, device=None, workers=0) -> SurfaceNet: ...
def probability(net: SurfaceNet, rgb: np.ndarray, heat: np.ndarray) -> np.ndarray: ...   # (H, W)
```

Lệnh `python scripts/train_network.py steps --config <yaml>` ghi `steps.json`.

- [x] **Bước 1: Viết test.**

```python
def test_training_never_draws_an_unseen_kind(): ...    # ghi lại kiểu của 500 lượt lấy mẫu
def test_same_seed_gives_the_same_network(): ...       # 3 bước, base=2, CPU
def test_network_learns_one_obvious_mark(): ...        # base=2, 200 bước: trong vết > 0,5, ngoài < 0,5
```

- [x] **Bước 2: Viết code.** Một phần tư số ảnh học không có lỗi; ảnh còn lại có tới bốn vết màu và có
  thể kèm một lỗi hình dạng. Cỡ lấy đều trong khoảng: `stain` 1,5–8 mm, `patch` 2–8, `rough` 2–8,
  `scratch` 3–12; hai kiểu sau chỉ dùng ở Task 12. Bỏ lỗi hình dạng không hiện trên bản đồ lệch. Cắt
  ô 256×256 quanh vật, xoay góc bất kỳ, nhân độ sáng 0,85–1,15. BCE + Dice, AdamW, tốc độ học tăng tới
  2e-3 rồi giảm về 0, 8 ảnh mỗi lượt, độ chính xác hỗn hợp. Lý do của từng lựa chọn nằm trong bản ghi.
- [x] **Bước 3: Chọn số bước** với hạt giống 0: huấn luyện riêng 4.000, 8.000 và 16.000 bước, đo trên
  `tune` tỉ lệ lỗi giả kiểu đã học không ra `OK` khi 10% mẫu tốt bị giữ lại. Lấy số cao nhất; bằng nhau
  thì lấy số bước ít hơn. **Không đọc nhóm `gate`.**
- [x] **Bước 4:** ghi đường cong vào bản ghi thử nghiệm; kiểm tra chung; commit
  `feat: train the surface network on simulated faults`.

### Task 6: Cổng kiểm tra trên `cable_gland`

**File:** sửa `scripts/train_network.py`, hai file trong `configs/`,
`docs/thu-nghiem/anh-mau-va-nguoi-xem.md`; test `tests/test_train_network.py`.

**Tạo ra:** lệnh `python scripts/train_network.py gate --config <yaml>`, ghi thêm một mục vào
`gate.json` (số bắt được, tổng số vị trí và số mẫu bị giữ, cho từng hạt giống), và

```python
def gate_passed(result: dict, max_held: int) -> dict[str, bool]: ...   # đúng ba điều kiện dưới đây
```

**Lỗi ở cổng:** 8 vị trí trên mỗi mẫu cho từng loại `rough` Ø 3, `rough` Ø 7, `scratch` 5 mm,
`scratch` 10 mm, `bulge`, `cut`. **Ngưỡng** lấy từ `tune` bằng `review_limits([s, p], 0.10)`; bản chỉ
đo hình dạng dùng `review_limits([s], 0.10)`.

**Đi tiếp khi đạt cả ba, với hạt giống 0:**

1. Mỗi loại `rough` và `scratch`: ít nhất 90% không ra `OK` (166/184).
2. `bulge` và `cut`, xét riêng từng loại: không kém bản chỉ đo hình dạng quá 2 điểm phần trăm
   (kém tối đa 3/184).
3. Không quá 5/23 mẫu tốt bị giữ lại. Giới hạn này đọc từ `network.gate_max_held` trong file cấu
   hình: `cable_gland` 5, `dowel` 7.

So bằng số lượng, không so bằng tỉ lệ: `0.91 - 0.93 >= -0.02` là sai vì làm tròn.

- [x] **Bước 1: Viết test.**

```python
def test_gate_needs_all_three_conditions(): ...
    # trên 184 vị trí: 166 đạt, 165 không; kém 3 đạt, kém 4 không; giữ lại 5 đạt, 6 không
def test_gate_refuses_a_third_run(tmp_path): ...   # gate.json có 2 mục → SystemExit, không huấn luyện
```

- [x] **Bước 2: Viết code, commit, rồi mới chạy cổng.** Huấn luyện hạt giống 0, 1, 2 với số bước đã
  chọn; quyết định theo hạt giống 0, công bố cả ba.
- [x] **Bước 3: Xem ảnh** của vài lỗi bị sót và mọi mẫu tốt bị giữ lại, ghi nguyên nhân.
- [x] **Bước 4:** ghi kết quả vào bản ghi thử nghiệm dù đạt hay không; commit
  `docs: gate result for the surface network`.

**DỪNG và báo kết quả.** Không đạt lần đầu thì đề xuất đúng một thay đổi dựa trên nguyên nhân đã thấy,
rồi chạy lần thứ hai. Không đạt lần hai: bỏ Task 10–13, làm Task 7–9 rồi Task 14 cho mô hình
không có mạng.

---

# Phần B — Đưa vào chương trình

**Cổng không đạt cả hai lần (2026-12-25): bỏ Task 10–13, làm Task 7–9 rồi Task 14 cho mô hình không có
mạng.**

### Task 7: Kết luận `REVIEW` theo mm

**File:** sửa `inspector.hpp/.cpp`, `model.cpp`, `main.cpp`, `cpp_engine.py`, `inspection.py` (chỉ thêm
`Verdict.REVIEW`), `evaluate_3d.py`, hai file trong `configs/`; test ở cả hai phía.

**Tạo ra:**

```cpp
enum class Verdict { OK, REVIEW, NG, UNMEASURABLE };   // giá trị cũng là mã thoát; lỗi là 4
struct Model { /* như cũ, thêm ở cuối: */ std::optional<double> review_mm; };
```

- `score > threshold_mm` → `NG`, `deviation`; `score > review_mm` → `REVIEW`, `near_limit`.
- `defects` liệt kê mọi vùng vượt ngưỡng xem (không có ngưỡng xem thì vượt ngưỡng loại).
- `build-model --review-mm <mm>`. File mô hình thêm `review_mm`, `kMethod` từ 2 lên 3.
- `configs`: thay `good_keep` bằng `reject_keep: 0.99` và `review_share: 0.10`.
- `cpp_engine.build_model(out, xyz_paths, nearest, threshold=None, limits=Limits(), review=None)`.
- `evaluate_3d.py`: ngưỡng loại từ mọi mẫu `train` không làm tham chiếu; ngưỡng xem từ nhóm chỉnh,
  chặn trên bằng ngưỡng loại vì `build-model` từ chối trường hợp ngược lại. Bản Python không có
  ngưỡng xem: `review_mm` là `null`.
  `metrics.json` giữ `threshold_mm`, thêm `review_mm`, `missed`, `missed_rate_upper_95`, `good_held`,
  `good_rejected`; "sót" là lỗi ra `OK`.

- [x] **Bước 1: Viết test.**

```cpp
TEST(Inspect, ScoreBetweenTheLimitsNeedsReview)   // REVIEW, "near_limit", có vị trí
TEST(Inspect, RejectsAReviewLimitAboveTheThreshold)   // cả NaN, 0 và số âm: std::invalid_argument
TEST_F(ModelFile, RoundTripKeepsEverything)       // thêm review_mm
```

```python
def test_exit_code_tells_the_worst_verdict(parts):   # good 0, near 1, dent 2, empty 3, broken 4
def test_threshold_below_the_review_limit_is_an_error(parts): ...    # mã 4
def test_limits_come_from_the_right_groups(...): ...  # validation không ảnh hưởng tới hai ngưỡng
```

- [x] **Bước 2: Viết code**, sửa mọi chỗ dùng mã thoát cũ: `_FAILED` trong `cpp_engine.py` thành 4,
  dòng hướng dẫn trong `main.cpp`, các test cũ.
- [x] **Bước 3:** kiểm tra chung. Chạy `evaluate_3d.py --skip-test` cho cả hai sản phẩm. Phải thấy
  ngưỡng loại 0,331 mm (`dowel`) và 0,421 mm (`cable_gland`); ngưỡng xem 0,234 và 0,330 mm, giữ lại
  9/96 và 6/68 mẫu của nhóm chỉnh.
- [x] **Bước 4:** commit `feat: send parts near the limit to a person`.

### Task 8: Nhiều con trong một khung hình

**File:** sửa `geometry`, `inspector`, `model`, `main.cpp`, `cpp_engine.py`; tạo `src/visionqc/frames.py`,
`scripts/evaluate_frames.py`, `tests/test_frames.py`; test C++ trong `test_inspector.cpp`, `test_model.cpp`.

**Tạo ra:**

```cpp
struct PartResult { int row, col; Inspection inspection; };   // tâm vật theo pixel của cả khung
// Trái → phải; rỗng nghĩa là không có vật nào.
std::vector<PartResult> inspect_frame(const cv::Mat3f& xyz_m, const Model& model);
// Model thêm: double pixel_mm = 0;   build-model tự tính, trung vị của các mẫu tham chiếu
```

```python
def compose_frame(parts: list[np.ndarray], cells: tuple[int, int], cell: int, turns: list[int],
                  gap: int | None = None) -> tuple[np.ndarray, list[tuple[float, float]]]: ...
    # ảnh XYZ (mét) và tâm từng con; turns: số lần xoay 90°; gap: khe giữa hai con đầu
def inspect_frames(paths, model, threshold, workers) -> list[list[dict]]: ...   # thêm "row", "col"
```

- Quy tắc cỡ, hộp cắt, `parts_touching`, `wrong_scale` theo mục 12 của thiết kế. `inspect` cho một sản
  phẩm giữ nguyên hành vi; hai hàm dùng chung phần đo một vật. `wrong_scale` áp dụng cho cả hai.
- Vị trí của `Defect` trả về theo pixel của cả khung.
- `inspect --multi`; log luôn có thêm cột `part`, `row`, `col` sau cột `file`, để trống khi không có `--multi`.
  `--heatmap-dir` lưu một ảnh cho cả khung, ghi số thứ tự và kết luận cạnh từng con.
- Ghép khung: đưa từng con về hệ mặt khay, xoay, dời vào ô, lấp khay phẳng, rồi đổi sang mét với z ngược dấu
  bằng phép quay **không** đổi hướng đặt trên ảnh. Quay nhầm 180° làm điểm đổi tới 0,1 mm.

- [x] **Bước 1: Viết test.**

```cpp
TEST(InspectFrame, EachPartGetsItsOwnVerdict)        // 6 con, con thứ 3 bị lõm: chỉ con đó NG, đúng vị trí
TEST(InspectFrame, TouchingPartsAreNeverOk)          // "parts_touching"; bốn con còn lại vẫn có kết luận
TEST(InspectFrame, FragmentDoesNotBlockTheOthers)    // mảnh nhỏ: "extra_object" cho riêng nó
TEST(InspectFrame, PartAtTheEdgeIsOutOfView)
TEST(InspectFrame, NeighbourDoesNotCountAsMissing)   // khe 3 mm: không ra "missing_points"
TEST(InspectFrame, EmptyTrayHasNoParts)
TEST(Inspect, WrongScaleIsUnmeasurable)              // ảnh giãn 1,2 lần
TEST_F(ModelFile, RoundTripKeepsEverything)          // thêm pixel_mm
```

```python
def test_single_part_mode_still_refuses_two_parts(...): ...   # không có --multi → "extra_object"
def test_multi_writes_one_row_per_part(...): ...              # khung trống: một dòng "no_part"
def test_composed_part_scores_like_the_original(...): ...     # turns = 0: lệch ≤ 0,02 mm
```

- [x] **Bước 2: Viết code**, kiểm tra chung, commit `feat: inspect several parts in one frame`.
- [x] **Bước 3: Chạy cổng của mục 12** bằng `scripts/evaluate_frames.py`, cho cả hai sản phẩm, mỗi mẫu tốt
  `validation` xuất hiện ở đủ bốn hướng. Ghi kết quả dù đạt hay không, commit
  `docs: gate result for frames with several parts`. **Trượt thì dừng và báo lại.**

### Task 9: Tăng tốc phép đo hình dạng

**File:** `inspector.cpp`, `geometry.cpp`; bản ghi thử nghiệm.

- [ ] **Bước 1: Đo trước khi sửa.** Ghi thời gian từng phần (đọc file, tách vật, khớp thô, khớp tinh, vẽ bản
  đồ) của 6 con `cable_gland`, với một nhân và mọi nhân. Lưu điểm của mọi mẫu `validation` làm mốc.
- [ ] **Bước 2:** đề xuất tối đa hai thay đổi ở phần tốn nhất, làm từng cái, đo lại sau mỗi cái. Giữ lại khi
  điểm đổi ≤ 0,005 mm, không kết luận nào đổi và nhanh hơn ít nhất 10%.
- [ ] **Bước 3:** mục tiêu 6 con `cable_gland` ≤ 3 giây với mọi nhân. Đạt hay không đều ghi lại; commit
  `perf: faster shape measurement`.
- [ ] **Bước 4:** nếu có sửa, chạy lại `train_network.py data` để mạng bản cuối học từ đúng phép đo mới.

### Task 10: Mạng trong thư viện C++

**File:** tạo `cpp/include/visionqc/surface.hpp`, `cpp/src/surface.cpp`, `cpp/tests/test_surface.cpp`,
`cpp/tests/data/make_data.py` và các file nó tạo; sửa `inspector`, `model`, `CMakeLists.txt` (thêm `dnn`);
`main.cpp` và `test_inspector.cpp` chỉ đổi tên `peak_mm` thành `peak`.

**Tạo ra:**

```cpp
class SurfaceNetwork {
public:
    explicit SurfaceNetwork(std::vector<uchar> onnx);   // std::invalid_argument nếu không đọc được
    const std::vector<uchar>& onnx() const;
    cv::Mat1f probability(const cv::Mat3b& bgr, const cv::Mat1d& heat_mm) const;
};

struct Appearance {                    // đủ cả năm giá trị, hoặc không có gì
    SurfaceNetwork network;
    double review;
    double brightness_min, brightness_max;
    cv::Size image_size;               // cỡ ảnh lúc huấn luyện, cũng là cỡ ô cắt quanh từng con
};

enum class DefectKind { Shape, Appearance };
struct Defect { int row, col; double peak, size_mm; DefectKind kind = DefectKind::Shape; };
// Model thêm: std::optional<Appearance> appearance;
// Inspection thêm: std::optional<double> appearance;

Inspection inspect(const cv::Mat3f& xyz_m, const Model& model, const cv::Mat3b& bgr = {});
std::vector<PartResult> inspect_frame(const cv::Mat3f& xyz_m, const Model& model, const cv::Mat3b& bgr = {});
cv::Mat3b load_rgb(const std::string& path);   // 8 bit, 3 hoặc 4 kênh; khác đi thì std::runtime_error
```

Thứ tự kết luận: đầu vào bất thường → `bad_colour_image` → `NG` → `near_limit` → `appearance` → `OK`.
`defects` gồm cả vùng `Shape` lẫn `Appearance`, `Shape` đứng trước.

`make_data.py` tạo: `marker.onnx` (một lớp Conv 1×1: xác suất = sigmoid(20 × đỏ − 15)), `nan.onnx`
(như trên nhưng trọng số NaN), `tiny.onnx` (`SurfaceNet(base=2)`, hạt giống 0, ảnh 64×64) và
`tiny_expected.tiff`. Đầu vào của `tiny` tính bằng công thức để C++ tạo lại được: B = 3r mod 256,
G = 5c mod 256, R = (r + c) mod 256, sai lệch = 0,01 × (r × c mod 300).

- [ ] **Bước 1: Viết test.**

```cpp
TEST(SurfaceNetwork, MatchesPytorch)                 // tiny: lệch ≤ 0,001 ở mọi pixel
TEST(SurfaceNetwork, RejectsGarbage)
TEST(Inspect, MarkOnThePartNeedsReview)              // đốm đỏ Ø 3 mm → REVIEW, "appearance", đúng vị trí
TEST(Inspect, MarkOnTheTrayIsIgnored)                // → OK
TEST(Inspect, NetworkNeverRejects)                   // cả vật đỏ → REVIEW, không phải NG
TEST(Inspect, DeviationWinsOverAppearance)           // lõm + đốm đỏ → NG, có cả hai loại vùng
TEST(Inspect, BadColourImageIsUnmeasurable)          // đen hẳn, cháy sáng → "bad_colour_image"
TEST(Inspect, RefusesToGuessAboutColour)             // thiếu ảnh; khác cỡ XYZ; khác cỡ lúc học;
                                                     // có ảnh mà mô hình không có mạng; NaN → ném lỗi
TEST(InspectFrame, MarkOnOnePartDoesNotFlagItsNeighbour)   // khung lớn hơn ảnh lúc học vẫn chạy
TEST_F(ModelFile, RoundTripKeepsTheNetwork)          // cùng byte, cùng giới hạn
TEST_F(ModelFile, RejectsANetworkWithoutItsLimits)
TEST_F(ModelFile, RejectsBadRgb)                     // file chữ, ảnh xám, ảnh 16 bit
```

- [ ] **Bước 2: Viết code.** `inspect_frame` cắt ô `image_size` quanh từng con, tô con bên cạnh và phần
  ngoài khung bằng màu trung vị của khay, sai lệch 0; độ sáng tính riêng từng con. `inspect` vẫn đòi ảnh
  đúng cỡ lúc học. Lưu mạng thành `cv::Mat` 1×N kiểu `CV_8U`. Điểm bề mặt: `boxFilter` 5×5,
  viền là 0, lấy lớn nhất trong vùng vật như `part_region` bên Python. `missing_share` dùng chung hàm
  tính vùng này. Vùng `Appearance` tách từ bản đồ đã làm mượt, nên có `appearance` thì luôn có ít nhất
  một vùng để khoanh. `kMethod` giữ 3 vì bản của Task 7 chưa phát hành.
- [ ] **Bước 3:** kiểm tra chung, commit `feat: surface network in the C++ inspector`.

### Task 11: Tham số, log và ảnh cho người xem

**File:** sửa `main.cpp`, `src/visionqc/cpp_engine.py`; test `tests/test_cpp_engine.py`.

**Tạo ra:**

- `build-model --network <onnx> --review-network <0–1> --brightness-min <x> --brightness-max <x>`:
  phải có đủ cả bốn hoặc không có gì. `image_size` lấy từ ảnh tham chiếu; các ảnh phải cùng cỡ.
- `inspect --rgb-dir <thư mục>`: ảnh màu là `<tên file XYZ>.png`.
- Log: `file,part,row,col,verdict,reason,score_mm,appearance,threshold_mm,defects,seconds,heatmap`. Mỗi vùng ghi
  `hàng:cột:đỉnh:cỡ:loại`, loại là `shape` hoặc `appearance`. Cột `appearance` ghi bằng `%.6g`, vì điểm
  của hàng tốt có thể rất nhỏ.
- `--heatmap-dir` lưu thêm `<tên>_colour.png`, phóng 2 lần: vòng đỏ kèm số mm, vòng vàng cho bề mặt.
- `cv::setNumThreads(omp_get_max_threads())` ở đầu `main`, để `OMP_NUM_THREADS=1` giới hạn cả mạng.

```python
@dataclass(frozen=True)
class NetworkModel:
    onnx: Path; review: float; brightness_min: float; brightness_max: float

def build_model(..., network: NetworkModel | None = None) -> None: ...
def inspect_files(paths, model, threshold, workers, heatmaps=False, rgb_paths=None) -> list[dict]: ...
    # rgb_paths song song với paths; gom theo thư mục ảnh màu; mỗi kết quả thêm "appearance"
```

- [ ] **Bước 1: Viết test** với `cpp/tests/data/marker.onnx`.

```python
def test_mark_on_the_part_is_sent_to_a_person(...): ...     # mã 1; ảnh có vòng vàng
def test_shape_defect_is_circled_in_red(...): ...
def test_network_model_without_rgb_dir_is_an_error(...): ...        # mã 4
def test_rgb_dir_without_a_network_is_an_error(...): ...            # mã 4
def test_missing_colour_image_does_not_stop_the_batch(...): ...     # file đó ERROR, file khác vẫn có kết luận
def test_incomplete_network_options_are_an_error(...): ...          # bỏ lần lượt từng tham số
def test_old_log_with_other_columns_is_refused(...): ...            # mã 4, file log không đổi
def test_same_name_in_two_folders_uses_the_right_colour(...): ...   # hai thư mục đều có 000.tiff
```

- [ ] **Bước 2: Viết code**, cập nhật dòng hướng dẫn trong `main.cpp`.
- [ ] **Bước 3:** kiểm tra chung, commit `feat: colour images and marked pictures for the reviewer`.

---

# Phần C — Chốt và công bố

### Task 12: Bản cuối cho `cable_gland`

**File:** sửa `scripts/train_network.py` (lệnh `final`), `scripts/evaluate_3d.py` (`--network <file onnx>`),
bản ghi thử nghiệm; test `tests/test_scripts.py`.

`--network` lưu vào `results/<sản phẩm>/inspector_cpp_network/`, trừ khi có `--out-dir`. Thư mục
`inspector_cpp` giữ mô hình không có mạng, vì `characterize_3d.py` và `compare_engines.py` đọc ở đó.

- [ ] **Bước 1: Viết test.** `evaluate_3d.py --network … --skip-test` với `marker.onnx` tạo ra mô hình
  có mạng, và hai ngưỡng xem bằng `review_limits` của hai cột trong log C++ trên nhóm chỉnh.
- [ ] **Bước 2: `final`:** đo thêm `bulge` (Ø 2–8 mm, cao 0,3–1,5 mm) và `cut` (Ø 2–6 mm) cho nhóm
  `learn`; huấn luyện hạt giống 0, 1, 2 với mọi kiểu lỗi; xuất `seed0.onnx` đến `seed2.onnx`. Độ sáng
  cho phép, từ 0,8 × nhỏ nhất đến 1,2 × lớn nhất của mẫu tốt `train`, ghi vào `brightness.json` cùng
  thư mục để `evaluate_3d.py` đọc.
- [ ] **Bước 3: `evaluate_3d.py --network`** lấy cả hai điểm từ log của chương trình C++ rồi mới tính
  ngưỡng; không gọi PyTorch. Lần đo đầu dùng ngưỡng nghi ngờ bằng 1 và độ sáng từ 0,001 đến 255 để
  không mẫu nào bị chặn.
- [ ] **Bước 4: Kiểm tra trên 23 mẫu `validation`.** Xác suất C++ và PyTorch lệch ≤ 0,001 ở mọi
  pixel (chương trình tạm của Task 1, giờ gọi `SurfaceNetwork::probability`); không quá 5/23 mẫu bị
  giữ lại; thời gian thêm ≤ 0,3 giây với `OMP_NUM_THREADS=1`; mô hình nạp không chậm thêm
  quá 1 giây. `compare_engines.py` vẫn đạt với mô hình không có mạng. Không đạt thì dừng và báo lại.
- [ ] **Bước 5:** ghi lại, commit `feat: evaluate the inspector with the surface network`.

### Task 13: `dowel`

- [ ] **Bước 1:** chạy `data`, `steps`, `gate` với `configs/config.yaml`, giới hạn 7/34 mẫu tốt bị giữ
  lại.
- [ ] **Bước 2:** đạt thì chạy `final` và kiểm tra như Task 12. Không đạt thì `dowel` dùng mô hình
  không có mạng; đây là kết quả hợp lệ, không chỉnh thêm.
- [ ] **Bước 3:** ghi lại, commit `docs: gate result for dowel`.

### Task 14: Chạy `test`, tài liệu, gộp nhánh

- [ ] **Bước 1: Chốt.** Ghi vào bản ghi thử nghiệm: commit, hai ngưỡng, hạt giống, số bước của từng sản
  phẩm. Commit trước khi chạy `test`.
- [ ] **Bước 2: Chạy `evaluate_3d.py` trên `test`** cho từng sản phẩm và từng hạt giống, mỗi hạt
  giống một `--out-dir`. Sau bước này không chỉnh ngưỡng, mạng hay cách đo.
- [ ] **Bước 3: Công bố**, dù đạt hay không: số lỗi sót kèm cận trên 95%, theo từng loại lỗi; hàng tốt
  bị giữ lại; hàng tốt bị loại thẳng; mẫu không đo được; thời gian; cả ba hạt giống; so với bản trước.
  Kết quả khung nhiều con để ở bảng riêng, ghi rõ là khung ghép, chưa phải ảnh băng chuyền.
  Mức đề ra: `cable_gland` sót 0/87, `dowel` không quá 1/104. Ghi rõ bộ ảnh này không chứng minh được 1%.
- [ ] **Bước 4: Tài liệu.** `README.md` và `README.vi.md`: số liệu, mã thoát mới, tham số mới, cách
  huấn luyện, ảnh minh hoạ có khoanh, và việc trọng số không kèm trong repo vì giấy phép của dataset.
  Thêm `docs/giai-thich/giai-doan-5.md` bằng lời thường. Sửa dòng "Deep learning 2D, ONNX" trong thiết
  kế cũ, trỏ sang thiết kế mới.
- [ ] **Bước 5:** xoá kế hoạch này như các kế hoạch trước, kiểm tra chung, soát thông tin riêng tư. Đẩy
  nhánh, mở pull request vào `develop`; chỉ gộp vào `main` khi CI đạt và chủ dự án đồng ý.
