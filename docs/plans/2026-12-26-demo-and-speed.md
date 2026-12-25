# Đo nhanh hơn, và bản demo nhìn là hiểu — Kế hoạch

**Mục tiêu:** sáu `cable_gland` có ảnh màu trong một khung mất không quá 1,6 giây (nay 2,0). Đầu README có ảnh động cho
thấy máy khoanh lỗi và kết luận từng con.

**Cách làm:** phần A bớt số điểm dùng lúc khớp hình, chỗ đang tốn thời gian nhất, rồi lấy lại ngưỡng và kiểm tra lại. Phần B
viết một script tạo ảnh động từ kết quả thật của chương trình C++. Làm A trước, vì demo dùng số và mô hình của A.

**Trên nhánh** `feature/demo-and-speed`, tách từ `feature/human-review-colour`. Không cài thêm gì.

## Đã đo trước khi viết kế hoạch

Sáu `cable_gland`, chỉ đo hình dạng, 1,5 giây. Trong phần khớp tinh, tính theo thời gian CPU:

| Việc | Phần |
|---|---|
| Khớp hình (ICP) với 20 mẫu | 74% |
| Đo khoảng cách hai chiều, sau khi đã khớp | 25% |
| Vẽ lên ảnh | 1–2% |

Bản nháp chỉ dùng một phần số điểm **lúc khớp**; phép đo sau đó vẫn dùng đủ điểm. Thử trên mẫu tốt của `validation`:

| Điểm dùng để khớp | 6 `cable_gland` | 6 `dowel` | Điểm số lệch, mốc 95% (`cable_gland`, `dowel`) |
|---|---|---|---|
| Tất cả (nay) | 1,52 s | 0,64 s | |
| 1/2 | 1,10 s | | 0,011 và 0,010 mm |
| **1/4 (chọn)** | **0,97 s** | **0,54 s** | 0,017 và 0,009 mm |
| 1/8 | 0,89 s | | 0,014 và 0,010 mm |
| Gộp điểm theo ô 1 mm | 1,06 s | | 0,017 và 0,034 mm |

Chọn 1/4: từ 1/8 trở đi chỉ nhanh thêm 0,08 giây. Mức lệch cỡ sai số khi đo lại cùng một con (0,012–0,022 mm). Phần ảnh màu
tốn thêm 0,45 giây, nên **ước tính** còn khoảng 1,4–1,5 giây.

## Không làm: "ổn định hơn ở sát ngưỡng"

Đã thử bốn cách trên 91 mẫu tốt, dời ảnh một pixel theo bốn hướng:

| Cách | Con đổi kết luận | Thời gian thêm |
|---|---|---|
| Như hiện nay | 4 | |
| Ba mạng nhìn lệch nhau, hai kiểu | 5 và 7 | 0 |
| Mỗi mạng nhìn hai lần | 4 | khoảng 0,3 s |
| Mỗi mạng nhìn bốn lần | 4 | khoảng 1 s |

Không cách nào giảm được. Muốn sửa tận gốc phải đổi cấu trúc mạng, học lại sáu mạng và chấm lần ba trên cùng 87 ảnh lỗi. Việc đó
không đáng, vì chỉ có một lỗi (`cut/017`) bị ảnh hưởng, và README đã ghi là sót 1–2/87.

## Quy định chung

- Viết test trước, chạy riêng để thấy nó hỏng, rồi mới sửa code. Hai bước này không nằm trong cùng một lệnh.
- Cuối mỗi việc: mọi test C++ và Python phải qua.
- Mức đạt ghi vào `docs/thu-nghiem/anh-mau-va-nguoi-xem.md` và commit **trước** khi đo. Kết quả ghi dù đạt hay không.
- Không commit `datasets/`, `results/` hay trọng số mạng. Không huấn luyện lại mạng nào.
- Trượt mức nào thì dừng, giữ bản hiện tại và báo lại.

## Mức đạt của phần A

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

**Nói thẳng:** bộ ảnh `test` lại được dùng thêm một lần, chỉ để kiểm tra rằng kết quả không kém đi. Không tham số nào được chọn
từ đó. README phải ghi điều này.

---

# Phần A — Đo nhanh hơn

### Việc 1: Mốc so sánh

- [ ] Cất chương trình và mô hình hiện tại vào `results/truoc_khi_bot_diem/` để còn so được, vì bản mới sẽ từ chối
      mô hình cũ.
- [ ] Chạy `measure_speed.py` cho `method4` của hai sản phẩm (số giây của bản cũ, đo cùng buổi với bản mới).
- [ ] Ghi bảng mức đạt ở trên thành mục 13 của bản ghi thử nghiệm, commit.

### Việc 2: Khớp bằng một phần tư số điểm

**File:** `cpp/src/inspector.cpp`, `cpp/src/model.cpp`, `src/visionqc/baseline3d.py`; test `cpp/tests/test_inspector.cpp`,
`tests/test_baseline3d.py`.

- C++: `constexpr int kAlignEvery = 4;`. Trong `deviation_map`, `icp` nhận các điểm 0, 4, 8… của `fine`. Mọi phép đo sau đó vẫn dùng
  `part` và mẫu tham chiếu đầy đủ.
- Python: `ALIGN_EVERY = 4`. **Phải sắp `fine` theo ô (x, y, z) trước khi lấy**, như `std::map` bên C++. Open3D trả điểm theo thứ tự
  khác, lấy thẳng thì hai bên chọn điểm khác nhau.
- `kMethod` từ 4 lên 5, để mô hình cũ bị từ chối.

- [ ] Test hỏng trước: `test_alignment_points_follow_the_cell_order` (Python: xáo trộn điểm đầu vào thì vẫn ra đúng một tập điểm);
      `Inspect.FewPointsStillAlign` (vật nhỏ nhất được nhận vẫn đo được); test có sẵn so C++ với Python phải hỏng khi mới sửa một bên.
- [ ] Sửa code, chạy lại mọi test, commit.

### Việc 3: Có nhận cách đo mới không

- [ ] Cho cả hai sản phẩm, vào `results/<sản phẩm>/method5`: `evaluate_3d.py --skip-test`, `characterize_3d.py --parts train`, rồi
      `measure_speed.py --before results/<sản phẩm>/method4`, `--target 1.2` cho `cable_gland` và `--target 0.7` cho `dowel`.
- [ ] Ghi kết quả điều kiện 2, kèm tỉ lệ bắt lỗi chỉ tính trên mẫu vốn ra `OK`. Trượt thì dừng ở đây.

### Việc 4: Chấm lại sáu mạng đã có

Bản đồ lệch đổi chút ít, nên điểm của mạng cũng đổi. Hiện việc chấm lại làm bằng lệnh tạm, người khác không lặp lại được.

**File:** `scripts/train_network.py`, `tests/test_train_network.py`.

```python
# train_network.py recheck --config configs/cable_gland.yaml
def recheck(folder: Path, data: GateData, same_part: list[list[str]]) -> dict: ...
    # ghi folder/recheck.json (cùng các trường với real_gate.json, thêm "passed")
    # và mô hình folder/half_A, folder/half_B: mỗi mô hình chỉ dùng cho nửa mà mạng của nó chưa học
def recheck_passed(result: dict) -> dict[str, bool]: ...  # khóa "missed", "good", "mild_images"
```

- Đọc lại sáu file trọng số, thiếu file nào thì dừng, **không bao giờ huấn luyện**. Không đụng tới `real_gate.json`.
- Phần tính tổng của `run_real_gate` và phần đóng gói của `make_final` tách thành hai hàm dùng chung.

- [ ] Test hỏng trước: `test_recheck_never_trains`, `test_recheck_leaves_the_gate_result_alone`, `test_recheck_needs_a_passed_gate`,
      `test_recheck_conditions_at_their_edges` (đúng mức thì đạt, hơn một thì trượt), `test_half_model_judges_like_python`.
- [ ] Đổi tên thư mục dữ liệu cũ, chạy `train_network.py data` rồi `recheck`. Ghi kết quả điều kiện 4 và 5.

### Việc 5: Mô hình mới và số công bố

- [ ] `train_network.py final`; đo xen kẽ với bản cũ (điều kiện 1); thử 176 con trong khung (điều kiện 7).
- [ ] Mỗi sản phẩm một lần: `evaluate_3d.py` trên `test` bằng C++ và bằng Python, `compare_engines.py`, `characterize_3d.py` (điều kiện 3, 6).
- [ ] Cập nhật mọi bảng trong `README.md`, `README.vi.md`, `giai-doan-5.md`. Đo lại **toàn bộ** bảng tốc độ trong cùng một buổi: số 0,82 s
      của `dowel` trong README đo lúc máy nóng, tối nay đo được 0,64 s.

---

# Phần B — Demo

### Người xem thấy gì

Ba cảnh, mỗi cảnh khoảng 6 giây, lặp lại:

1. Khung sáu con trượt vào như trên băng chuyền.
2. Dòng "Measuring…", rồi từng con hiện vòng khoanh và nhãn `OK` (xanh), `REVIEW` (vàng), `NG` (đỏ).
3. Thời gian đo thật ở trên cùng. Dưới mỗi nhãn là sự thật: "actually: hole". Lỗi bị sót hiện "missed" bằng chữ đỏ.

Cảnh 1 và 2 là `cable_gland`, cảnh 3 là `dowel`. Chữ tiếng Anh, dùng chung cho hai README.

**Trung thực:** mỗi cảnh gồm 2 con tốt và mỗi loại lỗi một con, **chọn ngẫu nhiên với hạt giống 0, không chọn lại cho đẹp**. Mạng chưa
học con nào trong cảnh. Chú thích ghi rõ khung được ghép từ ảnh quét từng con, không phải băng chuyền thật.

| Cách khác | Vì sao không chọn |
|---|---|
| Trang web để người xem tự bấm | Phải có bộ ảnh và mô hình mới chạy được; nhà tuyển dụng ít khi cài |
| Video trên YouTube | Phải bấm ra ngoài; README không phát được video để trong repo |

### Việc 6: Script tạo demo

**File:** tạo `scripts/make_demo.py`, `tests/test_make_demo.py`.

```python
# python scripts/make_demo.py --out docs/images/demo.gif --video results/demo.mp4
def choose(names: dict[str, list[str]], seed: int) -> list[tuple[str, str]]: ...
    # names: loại → các ảnh được phép dùng, gồm "good"; trả về 2 con tốt và mỗi loại lỗi một con, đã xáo trộn
def marks(defects: list[dict]) -> list[dict]: ...
    # cùng loại, cách nhau dưới 40 pixel thì chỉ giữ vòng nặng nhất
def draw(picture: Image, parts: list[dict], shown: int, title: str, truth: list[str] | None) -> Image: ...
def save_gif(steps: list[tuple[Image, int]], path: Path, width: int = 800) -> None: ...  # (ảnh, mili giây)
```

- Ghép khung bằng `compose_frame` và `paint_frame` có sẵn. `cable_gland` dùng `half_A`, `half_B` của việc 4.
- Gọi chương trình bằng `measure_speed.environment()`. Import `train_network` hay gọi qua `cpp_engine` thì chỉ chạy một nhân, và demo
  sẽ khoe nhầm con số 8 giây.
- Có `ffmpeg` thì xuất thêm MP4 để gắn vào CV; không có thì bỏ qua và báo.

- [ ] Test hỏng trước: `test_scene_has_two_good_parts_and_one_of_each_defect`, `test_same_seed_gives_the_same_scene`,
      `test_close_marks_become_one`, `test_shape_and_surface_marks_stay_apart`, `test_missed_defect_is_said_to_be_missed`,
      `test_unmeasurable_part_gets_its_own_label`, `test_gif_keeps_every_step_and_its_time`.
- [ ] Viết script, commit.

### Việc 7: Đưa vào README

- [ ] Tạo ảnh động thật, xem từng cảnh bằng mắt. File không quá 6 MB (bản nháp 1,6 MB một cảnh).
- [ ] Đặt ngay dưới dòng giới thiệu của hai README, kèm chú thích và giấy phép CC BY-NC-SA 4.0. Ảnh `cable_gland.jpg` chuyển xuống mục
      kết quả.
- [ ] Chạy mọi test, tìm thông tin riêng tư, xoá file kế hoạch này, commit. Báo kết quả rồi dừng. **Chưa đẩy lên GitHub khi chủ dự án
      chưa đồng ý.**

## Tình huống dễ bị bỏ quên

1. Dùng lại mô hình cũ với chương trình mới: phải bị từ chối, vì ngưỡng không còn đúng (việc 2).
2. Vật nhỏ, còn rất ít điểm để khớp: vẫn phải đo được hoặc báo không đo được, không được ra `OK` bừa (việc 2).
3. Máy thiếu file trọng số: `recheck` dừng và báo, không lặng lẽ học lại ba tiếng (việc 4).
4. Trong cảnh demo có con bị sót hoặc không đo được: vẫn hiện đúng như vậy (việc 6).
5. Nhãn đè lên sản phẩm khi vật cao gần kín ô: nhãn nằm ở lề trên của ô (việc 6).
