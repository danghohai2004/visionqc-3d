# Đo nhanh hơn, và học từ lỗi thật — Kế hoạch

**Mục tiêu:** 6 `cable_gland` trong một khung ≤ 3 giây kể cả mạng, và không quá 11/87 lỗi thật của
`cable_gland` ra `OK`.

**Cách làm:** phần A đổi phép tìm điểm gần nhất lúc khớp hình sang bảng tra, rồi lấy lại ngưỡng. Phần B dạy
mạng bằng cả lỗi thật, mỗi lỗi được chấm bởi mạng chưa từng thấy nó. Phần C chỉ đưa mạng vào C++ khi qua cổng.

**Công cụ:** như [kế hoạch trước](2026-12-25-human-review-colour.md), gọi tắt là **kế hoạch cũ**. Không cài
thêm gì.

**Thiết kế:** [2026-12-25-speed-and-real-defects-design.md](../specs/2026-12-25-speed-and-real-defects-design.md)

## Khác với thiết kế, cần chủ dự án đồng ý

Điều kiện 3 của phần A: mẫu tốt không ra `OK` tăng không quá **3** điểm phần trăm, thiết kế ghi 2. Ở bản nháp
khoảng 1/28 mẫu đổi kết luận. Mô phỏng với tỉ lệ đó cho thấy một bản không hề tệ hơn vẫn trượt mức 2 điểm
trong 8–11% số lần, mức 3 điểm trong 1–5%. Không đồng ý thì giữ mức 2.

## Quy định chung

- Viết test trước, chạy thấy hỏng, rồi mới viết code. Trên nhánh `feature/human-review-colour`.
- **Kiểm tra chung** phải qua hết ở cuối mỗi Task:

```bash
cmake --build cpp/build -j8 && ctest --test-dir cpp/build -j4 --output-on-failure && .venv/bin/pytest -q
```

- Không commit `datasets/`, `results/`, `models/` hay trọng số mạng.
- Không mở ảnh trong `test` trước Task 7. Mọi code và tham số của phần B phải commit trước lúc đó.
- Mỗi điều kiện nhận hay bỏ được ghi vào `docs/thu-nghiem/anh-mau-va-nguoi-xem.md` trước khi đo. Kết quả ghi
  dù đạt hay không.
- Tỉ lệ bắt lỗi giả luôn kèm số chỉ tính trên mẫu vốn ra `OK`.
- Mạng không bao giờ tạo ra `NG`.

## Tình huống dễ bị bỏ quên

1. Sản phẩm to hơn mọi mẫu tham chiếu, có điểm nằm ngoài bảng tra: coi như không ghép được, không đọc ra ngoài
   mảng (Task 2).
2. Dùng lại file mô hình của cách đo trước: phải từ chối, vì ngưỡng không còn đúng (Task 2).
3. Đổi số nhân máy tính: kết quả không được đổi, kể cả với khung nhiều con (Task 3).
4. Ảnh đánh dấu lỗi khác cỡ hoặc trống: phải báo lỗi, không học nhầm thành mẫu tốt (Task 5).
5. Lần chấm ở cổng bị ngắt giữa chừng: không được lặng lẽ chấm lại từ đầu (Task 6).

## Các file

| File | Trách nhiệm | Task |
|---|---|---|
| `scripts/measure_speed.py` (mới) | Thời gian khung 6 con; điều kiện nhận phần A | 1, 4 |
| `scripts/evaluate_3d.py`, `characterize_3d.py` | Thêm số đếm trên mẫu không dùng lấy ngưỡng, và trên mẫu vốn `OK` | 1 |
| `cpp/…/geometry`, `inspector`, `model` | Bảng tra; gom cụm nhiều nhân | 2, 3 |
| `src/visionqc/baseline3d.py` | Cùng cách khớp với bản C++ | 2 |
| `scripts/train_network.py` | Nhóm lỗi thật, chia hai nửa, cổng mới | 5, 6 |
| `src/visionqc/appearance.py` | Học có lỗi thật, trung bình ba mạng | 6, 8 |
| `cpp/…/surface.hpp`, `surface.cpp` (mới) | Đọc và chạy mạng | 8 |

---

# Phần A — Đo nhanh hơn

### Task 1: Thước đo và mốc so sánh

**File:** tạo `scripts/measure_speed.py`, `tests/test_measure_speed.py`; sửa `evaluate_3d.py`,
`characterize_3d.py`; test `tests/test_scripts.py`.

**Tạo ra:**

```python
# measure_speed.py: python scripts/measure_speed.py --config <yaml> --model-dir <thư mục>
def speed_gate(before: dict, after: dict, target_s: float) -> dict[str, bool]: ...
    # khóa: "fast", "catches", "good", "problems", "accepted"

# evaluate_3d.calibrate trả về thêm "other_held", "other_parts":
#   mẫu tốt không ra OK, trên các mẫu không dùng lấy ngưỡng xem (nhóm học và validation)
# characterize_3d: mỗi mục "detection" thêm "detected_on_ok_parts": [số bắt được, số mẫu vốn OK]
```

`measure_speed.py` ghép khung từ sáu mẫu `train` thứ 5, 35, 65, 95, 125, 155, hướng 0, 1, 2, 3, 0, 1, lưới 2×3,
ô 340 pixel; chạy 5 lần với mọi nhân, lấy trung vị cột `seconds`; ghi `speed.json`.

`speed_gate`: `fast` là thời gian ≤ `target_s`; `catches` là trung bình các loại lỗi giả giảm ≤ 2 điểm;
`good` là `other_held` tăng ≤ 3 điểm; `problems` là cả bốn sự cố vẫn 100% `UNMEASURABLE`. `accepted` khi đạt
`catches`, `good`, `problems`, và (`fast` hoặc nhanh hơn ít nhất 30%).

- [x] **Bước 1: Viết test.**

```python
def test_gate_accepts_a_method_that_is_faster_and_no_worse(): ...
def test_gate_rejects_each_condition_on_its_own(): ...
    # bắt lỗi giảm 2,0 điểm đạt, 2,1 không; giữ thêm 3,0 đạt, 3,1 không; một sự cố ra OK → không
def test_slow_method_needs_thirty_percent(): ...      # trượt mức giây: nhanh hơn 30% nhận, 29% không
def test_parts_used_for_the_review_limit_are_not_counted_as_other(): ...
```

- [x] **Bước 2: Viết code.** Đếm bằng số nguyên rồi mới so, để không sai vì làm tròn.
- [x] **Bước 3: Lấy mốc** bằng chương trình hiện tại, vào `results/<sản phẩm>/method3/`:
  `evaluate_3d.py --skip-test`, `characterize_3d.py --parts train`, `measure_speed.py`. Phải thấy: ngưỡng như
  đã ghi (0,331 và 0,234; 0,421 và 0,330 mm), `other_parts` 178 (`dowel`) và 126 (`cable_gland`), thời gian
  gần 1,4 và 4,8 giây. Khác ngưỡng hoặc khác số mẫu thì tìm nguyên nhân trước.
- [x] **Bước 4:** kiểm tra chung, commit `feat: measure speed and the cost of a faster method`.

### Task 2: Bảng tra điểm gần nhất

**File:** sửa `geometry.hpp/.cpp`, `inspector.hpp/.cpp`, `model.cpp`, `baseline3d.py`; test
`test_geometry.cpp`, `test_inspector.cpp`, `test_model.cpp`, `tests/test_baseline3d.py`.

**Tạo ra:**

```cpp
// Mỗi ô nhớ điểm của đám mây gần tâm ô nhất, trong vùng cách đám mây tới `reach` mm.
class NearestTable {
public:
    NearestTable(const NearestNeighbor& cloud, double cell_mm, double reach_mm);
    const Points& points() const;
    NearestNeighbor::Matches nearest(const Points& queries, double limit) const;   // limit ≤ reach
};
Eigen::Matrix4d icp(const Points& source, const NearestTable& target, double radius,
                    const Eigen::Matrix4d& initial);

struct Template { NearestNeighbor fine, coarse; double pixel_mm; NearestTable fine_table, coarse_table; };
Template build_template(Points fine, Points coarse, double pixel_mm);   // make_template và load_model cùng gọi
```

- Ô 0,5 mm cho `fine` (tầm 1 mm), ô 1 mm cho `coarse` (tầm 3 mm). Gốc lưới là góc nhỏ nhất của đám mây trừ
  tầm; ô chứa điểm tính bằng `floor`. Bản Python dùng đúng quy ước này.
- `nearest` trả về điểm ghi trong ô, với khoảng cách tính thật; ngoài lưới hoặc quá `limit` thì −1.
- Phép đo cuối (`distances`) vẫn tìm chính xác bằng cây.
- `load_model` dựng bảng song song. File mô hình không chứa bảng. `kMethod` từ 3 lên 4.
- Python: `_icp` tự viết bằng numpy, cùng số vòng (30) và cùng điều kiện dừng (1e-6) với C++; bảng dựng bằng
  `open3d.core.nns.NearestNeighborSearch`.

- [x] **Bước 1: Viết test.**

```cpp
TEST(NearestTable, FindsAPointAlmostAsCloseAsTheNearest)   // dài hơn tối đa một đường chéo ô
TEST(NearestTable, PointsOutsideTheGridHaveNoMatch)        // cả tọa độ âm, 1e9 và NaN
TEST(Icp, RecoversKnownMotion)                             // sửa test cũ: dùng bảng, dung sai 0,05 mm
TEST(Inspect, PartLargerThanEveryReferenceIsNg)            // khối dài gấp rưỡi → NG, không hỏng bộ nhớ
TEST_F(ModelFile, RejectsModelFromAnOlderMethod)           // đã có; thêm trường hợp method: 3
```

```python
def test_matches_python_for_every_axis_direction(...): ...   # đã có, giữ dung sai 1e-4 mm
def test_table_lookup_agrees_with_the_cpp_rule(): ...        # vài điểm sát ranh giới ô, tính tay
```

- [x] **Bước 2: Viết code.** Chạy thêm một lần với `-fsanitize=address,undefined` trong thư mục nháp.
- [x] **Bước 3:** kiểm tra chung, commit `perf: look up nearest points while matching`.

### Task 3: Gom cụm trên nhiều nhân

**File:** sửa `geometry.cpp`; test `test_geometry.cpp`, `test_inspector.cpp`.

- [x] **Bước 1: Viết test.**

```cpp
TEST(ReadScene, ClustersDoNotDependOnThreadCount)    // cảnh 6 vật có điểm nhiễu; 1 và 8 luồng: cùng cụm,
                                                     // cùng thứ tự điểm trong cụm
TEST(InspectFrame, ResultDoesNotDependOnThreadCount)
```

- [x] **Bước 2: Lưu mốc rồi viết code.** Trước khi sửa, ghi cụm của sáu ảnh `train` mỗi sản phẩm và hai khung
  6 con. Sau khi sửa phải giống hệt, cả thứ tự điểm. Tìm hàng xóm của từng điểm chạy song song; phần gán nhãn
  giữ nguyên thứ tự cũ.
- [x] **Bước 3:** bước gom cụm của 6 ốc phải nhanh hơn ít nhất một nửa (đang là 1,1 giây); không được thì bỏ
  thay đổi này. Kiểm tra chung, commit `perf: cluster points on every core`.

### Task 4: Nhận hay bỏ phần A

- [x] **Bước 1:** ghi điều kiện của Task 1 vào bản ghi thử nghiệm, kèm mức giây: 2,0 cho `cable_gland`, 1,0 cho
  `dowel`. Commit.
- [x] **Bước 2:** chạy lại ba script của Task 1, Bước 3, vào `results/<sản phẩm>/method4/`; chạy `speed_gate`
  cho từng sản phẩm.
- [x] **Bước 3:** ghi kết quả, gồm ngưỡng mới, thời gian một nhân, bộ nhớ và thời gian nạp. Commit
  `docs: result of the faster measurement`.

**Cả hai sản phẩm phải `accepted`.** Một sản phẩm trượt `catches`, `good` hoặc `problems` thì trả code về trước
Task 2, giữ Task 3 nếu nó đạt, rồi **dừng và báo lại**.

---

# Phần B — Học từ lỗi thật

### Task 5: Lỗi thật thành dữ liệu học, chia hai nửa

**File:** sửa `scripts/train_network.py`, `configs/cable_gland.yaml`; test `tests/test_train_network.py`.

**Tạo ra:**

```python
@dataclass(frozen=True)
class RealDefect:            # một ảnh lỗi của test
    kind: str; stem: str; rgb: np.ndarray; heat: np.ndarray; score: float
    mask: np.ndarray         # vật
    region: np.ndarray
    defect: np.ndarray       # vùng lỗi đánh dấu sẵn (bool)

def split_halves(names: list[str], same_part: list[list[str]]) -> tuple[list[str], list[str]]: ...
    # names: "hole/009". Mỗi loại xếp theo số thứ tự, nửa đầu vào A (loại lẻ: A nhiều hơn một).
    # Mỗi nhóm trong same_part về nửa đang giữ nhiều ảnh của nhóm hơn; bằng nhau thì về A.
def load_defects(folder: Path) -> list[RealDefect]: ...
```

Lệnh `data` tạo bốn nhóm: `learn` như cũ, `tune` gồm nhóm chỉnh cũ và `validation`, `real`, `good` (21 ảnh tốt
của `test`). Bỏ nhóm `gate` và các lỗi giả của nó. `config`: `network.same_part: []`.

- [x] **Bước 1: Viết test.**

```python
def test_halves_are_blocks_of_neighbouring_numbers(): ...    # 21 cong → 000–010 và 011–020
def test_same_part_never_sits_in_both_halves(): ...
def test_unknown_name_in_same_part_is_an_error(): ...
def test_every_defect_is_in_exactly_one_half(): ...
def test_defect_without_a_usable_mask_is_an_error(): ...     # mask trống; khác cỡ ảnh
def test_unmeasurable_defect_is_kept_as_not_ok(): ...        # không để học, nhưng vẫn có trong index.json
def test_good_test_parts_are_never_in_learn_or_tune(): ...
```

- [x] **Bước 2: Viết code**, kiểm tra chung, commit `feat: real defects as training data`. **Chưa chạy lệnh
  `data`:** nó đọc `test`, để tới Task 7.

### Task 6: Học có lỗi thật, và cổng mới

**File:** sửa `src/visionqc/appearance.py`, `scripts/train_network.py`; test `tests/test_appearance.py`,
`tests/test_train_network.py`.

**Tạo ra:**

```python
LEARNED = ("stain", "patch", "rough", "scratch", "dent", "hollow", "lost")    # bỏ UNSEEN
STEPS = 16000
def draw_example(part, others, kinds, rng, real=()) -> tuple[list[str], np.ndarray, np.ndarray]: ...
def train(parts, kinds, steps, seed, base=12, device=None, workers=0, real=()) -> SurfaceNet: ...
def probability(nets: Sequence[SurfaceNet], rgb, heat) -> np.ndarray: ...     # trung bình xác suất

def real_gate_passed(result: dict) -> dict[str, bool]: ...   # "missed", "good", "bent_and_cut"
def run_real_gate(folder: Path) -> dict: ...                 # ghi real_gate.json
```

- Một phần tư số ảnh không có lỗi. Ảnh còn lại: một nửa là một ảnh `real` chọn đều, một nửa là lỗi giả như cũ.
  `real` trống thì mọi lỗi là lỗi giả.
- Mỗi nửa: ba mạng, hạt giống 0, 1, 2, học từ `learn` và lỗi thật của **nửa kia**. Ngưỡng
  `review_limits([s, p], 0.10)` trên nhóm `tune`; bản chỉ đo hình dạng `review_limits([s], 0.10)` trên cùng nhóm.
- `missed`: tổng lỗi thật ra `OK` ở hai nửa ≤ 11; mẫu không đo được tính là không `OK`. `good`: trung bình hai
  nửa số mẫu `good` không ra `OK` ≤ 5. `bent_and_cut`: mỗi loại sót không nhiều hơn bản chỉ đo hình dạng.
- Báo cáo thêm: từng loại lỗi, cận trên 95% (`upper_bound`), số lỗi bản hình dạng cho qua mà mạng giữ lại, và
  ngược lại.
- Huấn luyện xong và lưu trọng số trước. Ngay trước khi chấm, ghi `real_gate.json` với `"status": "started"`.
  File đã có thì dừng bằng `SystemExit`, không chấm lại.
- `real-gate --rehearse`: thay lỗi thật bằng mẫu `tune` mang lỗi giả, 200 bước, ghi vào thư mục tạm.
- Xoá lệnh `steps`, `gate` và các hàm chỉ chúng dùng; bản ghi thử nghiệm và git vẫn giữ.

- [x] **Bước 1: Viết test.**

```python
def test_real_defects_make_up_their_share(): ...            # 2.000 lượt: 25% sạch, 37,5% ± 4 điểm lỗi thật
def test_real_mask_follows_its_own_image(): ...             # mask và ảnh cùng một mẫu, cùng phép cắt
def test_training_without_real_defects_still_works(): ...
def test_probability_is_the_mean_of_the_networks(): ...
def test_each_half_is_judged_by_networks_that_never_saw_it(tiny_run): ...   # ghi lại dữ liệu đưa vào train
def test_gate_conditions_at_their_edges(): ...              # 11 đạt, 12 không; 5,0 đạt, 5,5 không;
                                                            # cụt sót hơn bản hình dạng 1 → không
def test_gate_runs_once(tiny_run): ...                      # có real_gate.json, kể cả "started" → SystemExit
```

- [x] **Bước 2: Viết code**, chạy `real-gate --rehearse` trọn vẹn một lần, kiểm tra chung, commit
  `feat: train on real defects and judge the unseen half`.
- [x] **Bước 3:** chép ba điều kiện và cách chạy vào bản ghi thử nghiệm, commit
  `docs: rules for the real defect gate`.

### Task 7: Chạy cổng, một lần

- [x] **Bước 1:** `git status` phải sạch. Ghi hash commit vào bản ghi.
- [x] **Bước 2: Tìm con bị chụp nhiều lần.** Xem ảnh màu của 87 ảnh lỗi, xếp theo loại và số thứ tự. Chỉ tìm con
  trùng; không đổi gì khác sau khi xem. Ghi vào `network.same_part`, commit. Có con trùng nằm ở hai loại khác
  nhau thì cũng ghi thành một nhóm.
- [x] **Bước 3:** chạy `data`. Phải thấy `learn` 103, `tune` 91, `real` 85 ảnh đo được và 2 ảnh `extra_object`,
  `good` 21. Khác thì tìm nguyên nhân trước.
- [x] **Bước 4:** chạy `real-gate`: sáu lần huấn luyện, ước tính 2 giờ, chạy ở nền.
- [x] **Bước 5:** xem ảnh mọi lỗi bị sót và mọi mẫu tốt bị giữ lại, ghi nguyên nhân. Ghi kết quả dù đạt hay
  không, commit `docs: result of learning from real defects`.

**DỪNG và báo kết quả.** Không đạt: bỏ Task 8–10, làm Task 11 với bản chỉ đo hình dạng.

---

# Phần C — Đưa vào chương trình và công bố

### Task 8: Mạng trong thư viện C++

Theo Task 10 của kế hoạch cũ, với các thay đổi:

- `export_onnx(nets: Sequence[SurfaceNet], path, size=(400, 400))`: một file chứa cả ba mạng, đầu ra là trung
  bình xác suất. `SurfaceNetwork` vẫn chỉ đọc một file.
- Điểm bề mặt là trung bình 25 pixel cao nhất trong vùng vật, như `surface_score`, không phải ô 5×5. Vật có ít
  hơn 25 pixel thì vẫn chia cho 25.
- Vùng `Appearance` để khoanh: các pixel có xác suất lớn hơn ngưỡng nghi ngờ. Điểm vượt ngưỡng thì pixel cao nhất
  cũng vượt, nên luôn có ít nhất một vùng.
- `kMethod` giữ 4.
- Ô cắt quanh từng con được dời vào trong khung nếu khung đủ lớn, nên ảnh một con cho cùng điểm ở cả hai chế độ.
  Vật không nằm trọn trong ô thì là `part_out_of_view`.

- [x] **Bước 1:** test như kế hoạch cũ, thêm `TEST(SurfaceNetwork, AveragesItsNetworks)` và
  `TEST(Inspect, ThinScratchIsScoredLikeInPython)`, so với số Python tính sẵn, lệch ≤ 0,001.
- [x] **Bước 2:** code, kiểm tra chung, commit `feat: surface network in the C++ inspector`.

### Task 9: Tham số, log và ảnh cho người xem

Đúng Task 11 của kế hoạch cũ; cột `part,row,col` và việc từ chối log cũ đã có.

- [x] **Bước 1:** test và code, kiểm tra chung, commit
  `feat: colour images and marked pictures for the reviewer`.
- [x] **Bước 2 (thêm khi làm):** lưu mạng trong file mô hình dưới dạng base64. Lưu từng byte bằng chữ số làm mỗi
  lần gọi chương trình chậm thêm hơn 2 giây.

### Task 10: Mạng giao đi

- [x] **Bước 1:** lệnh `final` huấn luyện ba mạng với cả 85 lỗi thật, lấy ngưỡng và khoảng độ sáng (nới 20%)
  từ `tune`, xuất ONNX, tạo mô hình.
- [x] **Bước 2:** trên 91 mẫu `tune`: xác suất C++ lệch so với PyTorch ≤ 0,001 ở mọi pixel, và số mẫu không ra
  `OK` đúng bằng số Python tính.
- [x] **Bước 3:** `measure_speed.py` với ảnh màu: 6 `cable_gland` ≤ 3 giây. Ghi số đo dù đạt hay không. Commit
  `feat: final network for cable_gland`.
- [x] **Bước 4 (thêm khi làm):** so kết luận của từng con khi chụp riêng và khi nằm chung khung. Lộ ra công cụ ghép
  khung làm ảnh màu bị răng cưa; đã sửa, có test.

### Task 11: Bộ ảnh thi của `dowel`, tài liệu, gộp nhánh

- [x] **Bước 1: Chốt.** Ghi commit và ngưỡng của từng sản phẩm vào bản ghi, commit.
- [ ] **Bước 2:** chạy `evaluate_3d.py` cho `dowel` một lần, và cho `cable_gland` bản chỉ đo hình dạng một lần.
  Sau bước này không chỉnh gì nữa.
- [ ] **Bước 3: Công bố:** lỗi sót kèm cận trên 95%, từng loại lỗi; hàng tốt bị giữ và bị loại; mẫu không đo
  được; thời gian; so với bản trước. Kết quả có học lỗi thật để ở bảng riêng, ghi rõ khác cách đánh giá của các
  bài báo và vài ảnh lỗi đã được xem từ trước. Mức đề ra cho `dowel`: sót không quá 3/104 như bản trước.
- [ ] **Bước 4: Tài liệu** như Task 14, Bước 4 của kế hoạch cũ. Phần nhiều sản phẩm trong một khung ghi là chưa
  qua cổng với `dowel`.
- [ ] **Bước 5:** xoá hai kế hoạch, kiểm tra chung, soát thông tin riêng tư. Đẩy nhánh, mở pull request vào
  `develop`; chỉ gộp vào `main` khi CI đạt và chủ dự án đồng ý.
