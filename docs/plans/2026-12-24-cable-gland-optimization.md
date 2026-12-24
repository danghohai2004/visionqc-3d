# Tối ưu `cable_gland`: bớt nhiễu của phép đo thiếu vật liệu

**Goal:** Bắt được nhiều lỗi nông hơn trên `cable_gland` mà không loại nhầm thêm hàng tốt, và không làm `dowel` kém đi.

**Architecture:** Giữ nguyên cách khớp mẫu. Chỉ sửa chiều đo "mẫu → vật": chỗ bị che khuất không còn bị tính là thiếu vật liệu, còn chỗ cảm biến không trả về điểm vẫn được đo như cũ. Sửa cả bản Python và C++. Phần dùng ảnh màu là một phép thử riêng ở cuối, chưa đưa vào sản phẩm.

**Tech Stack:** không thêm thư viện nào cho Task 1–4.

**Spec:** `docs/specs/2026-12-24-visionqc-inspection-design.md`, mục 4 và mục 9

## Đang ở đâu

Trên `test`: bắt 43/85 lỗi, loại nhầm 0/21, image AUROC 0,793. Cong 20/20, khuyết 16/22, hỏng ren 4/22, thủng 3/21.

Máy đo hai chiều rồi lấy số lớn hơn làm điểm:

- **vật → mẫu**: tìm phần thừa hoặc biến dạng;
- **mẫu → vật**: tìm phần bị thiếu.

Đo trên 82 mẫu tốt của `train` (không đọc `test`): 95 % mẫu tốt có điểm chiều thứ nhất dưới 0,29 mm, nhưng chiều thứ hai tới 0,57 mm. Vật cao tự che khuất, nên phần bị che ở lần chụp này nhưng nhìn thấy ở mẫu tham chiếu bị coi là "thiếu". Ngưỡng chung vì thế bị chiều thứ hai đẩy lên, và lỗi nông chìm xuống dưới.

### Đã thử gì

Mỗi loại lỗi giả đặt lên 24 mẫu tốt, cách nào cũng dùng ngưỡng giữ lại 95 % mẫu tốt của chính nó:

| Lỗi giả | Hiện tại | Bỏ qua mọi chỗ che khuất và chỗ trống | **Đề xuất** |
|---|---|---|---|
| Khuyết Ø 3 mm | 50 % | 88 % | **88 %** |
| Lõm 1 mm Ø 3 mm | 0 % | 54 % | **46 %** |
| Lõm 1 mm Ø 4 mm | 21 % | 62 % | **50 %** |
| Lõm 0,5 mm Ø 7 mm | 0 % | 25 % | **8 %** |
| Chỏm cầu lõm 1 mm Ø 4 mm | 0 % | 38 % | **29 %** |
| Chỏm cầu lồi 1 mm Ø 4 mm | 0 % | 17 % | **8 %** |
| Mất điểm Ø 4 mm | 79 % | 4 % | **83 %** |
| Mất điểm Ø 6 mm | 92 % | 0 % | **88 %** |
| **Trung bình** | **30 %** | **36 %** | **50 %** |

Những hướng đã thử và loại:

| Hướng | Kết quả |
|---|---|
| Đo tới mặt phẳng thay vì tới điểm mẫu gần nhất | Lõm Ø 3 và Ø 4 mm: 30 % và 53 %, so với 37 % và 50 %. Không hơn |
| Trừ hoặc chia cho độ nhiễu thường có ở từng vị trí | Có ích khi dùng một mình, nhưng ghép với quy tắc che khuất thì không thêm gì (53–56 % so với 55 %, bốn loại lỗi) |
| Đặt ngưỡng riêng cho từng chiều | 53 % so với 50 %, nằm trong sai số của 24 mẫu; thêm tham số, chưa đáng |
| So độ sáng tại cùng vị trí trên bề mặt | Vết sẫm 40 % Ø 3 mm: 33 %; vết xước Ø 7 mm: 7 %. Quá yếu |

**Cần đọc các con số này dè dặt.** Cách đề xuất được chọn sau khi so vài chục cách trên cùng một nhóm nhỏ, nên con số thật nhiều khả năng thấp hơn. Task 4 đo lại trên các mẫu chưa dùng.

### Kỳ vọng thực tế

Khuyết và một phần lỗ thủng sẽ khá lên. **Hỏng ren có lẽ vẫn bị sót**: loại lỗi giả giống nó nhất (nông 0,5 mm, rộng 7 mm) mới đạt 8 %. Muốn bắt nó thì phải nhìn ảnh màu. Kết quả đã công bố cho `cable_gland` ([M3DM, CVPR 2023, bảng 1](https://arxiv.org/abs/2303.00601)) cũng nói vậy: chỉ dùng 3D, cách tốt nhất trong bảng đạt AUROC 0,747 (dự án này 0,793, nhưng chưa tính 2 mẫu lỗi không đo được); chỉ dùng ảnh màu đạt 0,703–0,930; dùng cả hai không phải lúc nào cũng hơn (0,748–0,909 với ba cách mới nhất).

## Global Constraints

- Không push, không tạo remote. Không commit `datasets/`, `results/`, `models/`.
- Không chọn tham số bằng `test`. `test` của `cable_gland` đã được xem một lần; lần chạy ở Task 4 là lần thứ hai và phải ghi rõ như vậy. Lần xem đầu cũng đã ảnh hưởng tới plan này: cỡ lỗi giả Ø 4 và Ø 7 mm chọn theo cỡ lỗ thủng và vùng hỏng ren thấy trong `test`.
- Bản Python và C++ khớp nhau theo tiêu chí cũ: cùng kết luận ở mọi mẫu cách ngưỡng hơn 0,05 mm, cùng lý do ở mọi mẫu không đo được, image AUROC lệch ≤ 0,005.
- Mỗi thay đổi hành vi có test đỏ trước.
- Task 5 cần tải thêm: xem nguồn và giấy phép trước.

## Điều kiện nhận hay bỏ (chốt trước khi viết code)

Đo ở Task 4, trên mẫu chưa dùng để chọn cách làm:

1. Trung bình 8 loại lỗi giả ở bảng trên tăng ít nhất 10 điểm phần trăm so với bản hiện tại.
2. "Mất điểm" Ø 4 và Ø 6 mm giảm không quá 10 điểm mỗi loại.
3. `dowel`: trung bình các lỗi giả giảm không quá 2 điểm, và bốn sự cố đầu vào vẫn 100 % `UNMEASURABLE`.
4. Thời gian mỗi sản phẩm tăng không quá 10 %.

Hỏng điều 1, 2 hoặc 4 thì không nhận. Hỏng riêng điều 3 thì quy tắc mới thành một mục trong `inspection:` của config, chỉ bật cho `cable_gland`. Kết quả `test` được công bố dù tốt hay xấu và không dùng để chỉnh lại.

## Review Focus

- Lỗ thủng làm cảm biến không trả về điểm nào → vẫn phải ra NG (Task 2, 3).
- Chiều cao ở pixel trống là NaN; `np.minimum` truyền NaN còn `std::min` thì không → điểm số phải hữu hạn ở cả hai bản (Task 2, 3).
- Mô hình tạo bằng cách đo cũ mang ngưỡng 0,537 mm; dùng với chương trình mới sẽ bỏ sót lỗi mà không báo gì → từ chối nạp (Task 3).
- Điểm mẫu chiếu ra ngoài khung ảnh → không được đọc ngoài mảng (Task 2, 3).
- Khuyết ở mép vật, nơi phía sau là mặt khay → vẫn phải ra NG (test thiếu cánh có sẵn ở cả hai bản).

---

### Task 1: Lỗi giả không tạo theo hướng đo

Lõm và lồi hiện có dời điểm đúng theo trục camera, cùng hướng mà quy tắc mới đo, nên dễ cho kết quả đẹp quá mức. Thêm lỗi theo hướng khác trước khi sửa thuật toán.

**Files:** Modify `src/visionqc/synthetic.py`, `scripts/characterize_3d.py`, `scripts/evaluate_3d.py`; Test `tests/test_synthetic.py`, `tests/test_scripts.py`

**Interfaces:**
- `KINDS = ("dent", "bump", "cut", "hollow", "bulge", "lost")`, chữ ký `add_defect` giữ nguyên.
  - `hollow` / `bulge`: chỏm cầu lõm / lồi, dời điểm dọc pháp tuyến trung bình của vùng lỗi một đoạn `depth * (1 - (r / R)**2)`, `r` là khoảng cách 3D tới tâm.
  - `lost`: mọi điểm trong vùng thành (0, 0, 0); không dùng `depth`.
- `characterize_3d.py --parts validation|train` (mặc định `validation`). `train`: các mẫu có vị trí từ 120 trở đi trong `train`, không làm tham chiếu, lấy cách một; kết quả ghi vào `characterization_train.json`. Các mẫu này chưa được dùng để chọn cách làm, nhưng có góp vào ngưỡng (khoảng 1/5 số mẫu), nên kết quả vẫn hơi lạc quan.
- `evaluate_3d.py --skip-test`: tạo mô hình, ngưỡng và `metrics.json` chỉ có `threshold_mm`, không mở file nào trong `test/`.
- `SHAPES` thành danh sách `(loại, độ sâu mm, đường kính mm)`: 12 mục cũ, thêm `dent 0,5 Ø7`, `hollow 1 Ø4`, `bulge 1 Ø4`, `lost Ø4`, `lost Ø6`.

- [x] Viết test, chạy, thấy đỏ:
  - `test_hollow_and_bulge_follow_the_surface_normal`: trên mặt nghiêng 45°, điểm giữa vùng lỗi dời 1,0 ± 0,05 mm, và phần dời theo pháp tuyến chiếm hơn 95 %
  - `test_hollow_fades_to_nothing_at_its_edge`: điểm ngoài đường kính không đổi; điểm sát mép dời dưới 0,1 mm
  - `test_lost_defect_has_no_valid_points`: `valid_mask` sai ở mọi pixel của mask, đúng như cũ ở ngoài
  - `test_skip_test_never_reads_the_test_split`: chạy trên bộ dữ liệu nhỏ không có thư mục `test` vẫn ra ngưỡng
- [x] Viết code, chạy lại, xanh.
- [x] Ghi mốc "trước khi sửa" bằng bản C++ hiện tại, cả hai sản phẩm, cả hai nhóm mẫu; chép bốn file JSON sang `results/before-occlusion/`.
- [x] Commit `feat: simulate faults along the surface normal and lost patches`

### Task 2: Sửa phép đo ở bản Python

**Files:** Modify `src/visionqc/baseline3d.py` (`deviation_map`); Test `tests/test_baseline3d.py`, `tests/test_inspection.py`

**Interfaces:**
- `CUT_PIXELS = 9` cạnh `SMOOTH_PIXELS = 15`.
- `_split_missing(distance: np.ndarray, gap: np.ndarray) -> tuple[np.ndarray, np.ndarray]` trả về `(cut, lost)` cho từng điểm mẫu. `gap` = chiều cao điểm mẫu trừ chiều cao đo được ở pixel nó chiếu vào, NaN nếu pixel trống.
  - `cut = min(distance, max(gap, 0))` ở pixel có điểm, 0 ở pixel trống. Bề mặt đo được cao hơn điểm mẫu nghĩa là điểm mẫu bị che, nên bằng 0.
  - `lost = distance` ở pixel trống, 0 ở pixel có điểm.
- Pixel của điểm mẫu: làm tròn rồi giới hạn trong khung ảnh.
- Bản đồ sai lệch = max của `extra` (cửa sổ 15), `cut` (cửa sổ 9), `lost` (cửa sổ 15); cả ba tính bằng mm, vẫn một ngưỡng.

- [x] Viết test, chạy, thấy đỏ:
  - `test_hidden_point_is_not_missing_material`: `_split_missing([.5, .5, .5, .5], [0, -2, .3, nan])` trả về `cut = [0, 0, .3, 0]`, `lost = [0, 0, 0, .5]`
  - `test_part_hidden_in_this_view_is_ok`: dựng `Template` trực tiếp, thêm vào `fine` một mảng 4×4 mm nằm dưới bề mặt vật 2 mm (ảnh quét không thể chứa hai độ cao ở một pixel); vật là khối chuẩn → bản đồ giống hệt khi không có mảng đó, lệch ≤ 0,02 mm (bản cũ cho điểm 1,96). *Sửa khi làm: plan đầu ghi "dưới 0,1 mm", nhưng vật bình thường đã có sẵn 0,162 mm nhiễu ở chiều vật → mẫu.*
- [x] Viết test giữ an toàn, phải xanh cả trước và sau:
  - `test_hole_without_returned_points_is_ng`: khối chuẩn, xoá điểm trong hình tròn Ø 6 mm giữa vật, `Limits(max_missing_share=0.35)` → `NG`, đỉnh cách tâm ≤ 10 pixel
  - `test_scores_are_finite_with_empty_pixels`: bản đồ không có NaN khi vật có pixel trống
- [x] Viết code, chạy toàn bộ `pytest`, xanh. Thử đổi `lost` thành 0 ở mọi nơi: `test_hole_without_returned_points_is_ng` phải đỏ, rồi hoàn lại.
- [x] Commit `feat: do not count hidden surface as missing material`

### Task 3: Sửa phép đo ở bản C++

**Files:** Modify `cpp/src/inspector.cpp`, `cpp/src/model.cpp`; Test `cpp/tests/test_inspector.cpp`, `cpp/tests/test_model.cpp`

**Interfaces:**
- `smooth(const cv::Mat1d& image, int size)`; `kCutPixels = 9`.
- Cùng quy tắc `cut` / `lost` như Task 2.
- File mô hình có thêm `method: 2`. `load_model` ném lỗi nếu thiếu hoặc khác 2, thông báo có chữ "hãy tạo lại mô hình".

- [x] Viết test, chạy, thấy đỏ:
  - `Inspect.PartHiddenInThisViewIsOk`, `Inspect.HoleWithoutReturnedPointsIsNg`: cùng cảnh và cùng con số với Task 2
  - `ModelFile.RejectsModelFromAnOlderMethod`: xoá dòng `method` khỏi file mô hình → `std::runtime_error`
- [x] Viết code. `ctest` xanh, kể cả `ResultDoesNotDependOnThreadCount` và `MissingWingIsNg`.
- [x] Commit `feat(cpp): do not count hidden surface as missing material`

### Task 4: Đo lại và quyết định

**Files:** `README.md`, `README.vi.md`, `docs/images/cable_gland.jpg`, `docs/giai-thich/giai-doan-4.md`, spec mục 4

- [x] Với cả hai sản phẩm: tạo mô hình và ngưỡng mới chỉ từ `train` + `validation`, chạy `characterize_3d.py` với cả hai nhóm mẫu. Dùng `--skip-test`, chưa chấm `test`.
- [x] So với `results/before-occlusion/` theo bốn điều kiện nhận hay bỏ, trên nhóm `train`. Ghi quyết định vào cuối plan này và commit **trước khi** chấm `test`.
- [x] Chạy `test` của cả hai sản phẩm **một lần**, cả hai bản, rồi `compare_engines.py`: không có vấn đề nào.
- [x] Đo thời gian lúc máy rảnh: một nhân và mọi nhân, cả hai sản phẩm.
- [x] README ghi ba lần chạy `cable_gland` cạnh nhau (tham số `dowel`; sau giai đoạn 3; sau plan này), nói rõ `test` đã xem hai lần. Cập nhật bảng lỗi giả, tốc độ, hình.
- [x] Viết giải thích bằng lời thường: vì sao sản phẩm tự che mình lại làm máy bỏ sót lỗi; giả thuyết nào sai.
- [x] Commit `docs: cable_gland results after the occlusion fix`

**Dừng ở đây, xem lại kết quả trước khi đi tiếp.**

### Task 5: Thử xem ảnh màu có đáng làm không

Phép thử bỏ đi, không commit code. Chỉ làm sau khi xem kết quả Task 4.

Ý tưởng: một mạng nhận dạng ảnh đã huấn luyện sẵn mô tả từng vùng nhỏ của ảnh màu; vùng nào không giống vùng nào của các mẫu tốt thì là lỗi. Không cần huấn luyện. OpenCV 4.6 đang dùng có sẵn phần chạy mạng (`dnn`), nên nếu đáng làm thì bản C++ không cần thư viện mới.

- [x] Tải hai thứ vào thư mục tạm: `opencv-python-headless`, và mạng ResNet-18 định dạng ONNX từ kho chính thức của ONNX. Xem nguồn, dung lượng và giấy phép trước khi tải.
- [ ] (bỏ qua, chỉ cần khi đưa vào C++) Kiểm tra trước tiên: OpenCV 4.6 lấy được đầu ra của lớp giữa trong mạng. Không được thì dừng và báo.
- [x] Đo trên `train` + `validation`, 47 mẫu tham chiếu, ngưỡng 95 %: vết sẫm 40 % Ø 3 mm và vết xước ±20 % Ø 7 mm, 24 mẫu mỗi loại; thời gian mỗi ảnh trên một nhân.
- [x] **Đáng làm nếu:** cả hai loại đạt ít nhất 60 % (so sánh độ sáng đơn giản đạt 33 % và 7 %), và khi ghép với phép đo 3D ở cùng mức loại nhầm 5 %, trung bình 8 loại lỗi 3D giảm không quá 5 điểm.
- [x] Đáng làm → viết plan riêng cho bản C++. Không → ghi vào phần giới hạn của README, dừng.

**Kết quả: không đạt, không đưa vào.** Dùng anomalib 2.9.1 (PatchCore, `timm/resnet18.tv_in1k`) thay cho OpenCV + ONNX. Ngưỡng lấy từ 146 mẫu tốt. Thử năm cấu hình trên nhóm `dev` (23 mẫu `validation`, 1 mẫu `train`), chọn ảnh 800 px có thêm 6 góc xoay, rồi xác nhận trên 24 mẫu `train` khác.

| | Mức cần | `dev` | xác nhận |
|---|---|---|---|
| Vết sẫm 40 % Ø 3 mm | ≥ 60 % | 71 % | 75 % |
| Vết xước ±20 % Ø 7 mm | ≥ 60 % | 58 % | **58 %** |
| Ghép ở mức loại nhầm 5 %: trung bình 8 lỗi 3D | giảm ≤ 5 điểm | 57,8 → 50,5 % (−7,3) | 54,7 → 49,5 % (**−5,2**) |

Thời gian: 1,08 giây mỗi ảnh trên một nhân, 0,26 giây với 8 luồng. Chỗ điểm cao trên ốc tốt thường là chữ dập nổi trên vành lục giác và ánh lóe trên ren. Vết giả chưa chắc giống hỏng ren thật; `test` không được mở.

## Không làm trong plan này

- **5/199 mẫu tốt bị báo "không đo được".** Máy nghiêng về phía an toàn, chỉ tốn công xem lại 2,5 %.
- **Tăng tốc.** 4,9 giây trên một nhân là chậm, nhưng chưa có yêu cầu nhịp sản xuất cụ thể.
- **Huấn luyện mạng 3D hoặc 2D.** Chỉ có mẫu tốt, và phép thử ở Task 5 sẽ cho biết có cần đi xa hơn không.

## Quyết định (ghi trước khi chấm `test`)

**Nhận, dùng cho cả hai sản phẩm.** Đo bằng chương trình C++ trên nhóm `train` từ vị trí 120 trở đi:

| Điều kiện | Kết quả | Đạt |
|---|---|---|
| 1. Trung bình 8 loại lỗi giả tăng ≥ 10 điểm | `cable_gland` 37,8 % → 49,4 % (+11,6), 40 mẫu mỗi loại | có, sát mức |
| 2. "Mất điểm" giảm ≤ 10 điểm mỗi loại | Ø 4 mm 75 % → 75 %; Ø 6 mm 88 % → 85 % | có |
| 3. `dowel` giảm ≤ 2 điểm, sự cố vẫn 100 % | 78,6 % → 89,9 % (17 loại, 70 mẫu mỗi loại); sự cố 280/280 | có |
| 4. Chậm hơn ≤ 10 % | tối đa 3 % (`cable_gland` 1,07 → 1,10 giây mọi nhân; một nhân 5,35 → 5,32) | có |

Mức tăng ở phép thử lúc viết plan là 20 điểm; trên mẫu chưa dùng chỉ còn 11,6. Đúng như đã lo: phép thử ban đầu lạc quan.

Có chỗ kém đi: trên `dowel`, chỏm cầu lõm Ø 4 mm 84 % → 81 % và lồi 81 % → 77 %.

Ngưỡng mới: `dowel` 0,262 mm (cũ 0,339), `cable_gland` 0,362 mm (cũ 0,537).

## Kết quả trên `test` (chấm một lần, sau khi commit quyết định)

| | Trước | Sau |
|---|---|---|
| `cable_gland` | 43/85, loại nhầm 0/21, AUROC 0,793 | 50/85, 0/21, 0,866 (thêm 12 lỗi, mất 5) |
| `dowel` | 104/104, loại nhầm 0/26, AUROC 1,000 | 101/104, 1/26, 0,995 |

Bản Python và C++ cùng kết luận trên cả 711 mẫu, điểm lệch tối đa 0,0001 mm. Không chỉnh gì sau khi thấy kết quả.
