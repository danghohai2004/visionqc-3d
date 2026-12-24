# VisionQC giai đoạn 2: Bộ kiểm tra C++ — Implementation Plan

**Goal:** Một chương trình `visionqc` chạy độc lập, nhận file point cloud và trả về cùng kết luận với bản Python; số liệu công bố sau đó đo từ chính chương trình này.

**Architecture:** Thư viện `visionqc_core` gồm ba phần: hình học (`geometry`), kiểm tra (`inspector`), file mô hình (`model`). `main.cpp` chỉ đọc tham số, ghi log và ảnh. Python giữ vai trò chọn ngưỡng, tạo lỗi giả, tính chỉ số, và gọi chương trình C++.

**Tech Stack:** C++17, Eigen 3.4, OpenCV 4.6 (TIFF, file mô hình, ảnh), FLANN 1.9 (kd-tree), OpenMP, GTest 1.14, CMake ≥ 3.16. Tất cả đã có trên máy.

**Spec:** `docs/specs/2026-12-24-visionqc-inspection-design.md`, mục 3, 4, 5 và giai đoạn 2 của mục 6.

## Global Constraints

- Làm trên nhánh `feat/inspection-v1`. Không push, không cài thêm gói.
- Bản Python là chuẩn. Không đổi thuật toán hay tham số ở giai đoạn này. Số mẫu khớp tinh giữ là 7, nhưng nằm trong file mô hình để đổi được mà không phải biên dịch lại.
- Không có ngưỡng thì không kiểm tra: chương trình phải báo lỗi, không được tự chọn.
- File hỏng hoặc không đọc được là lỗi chương trình (mã 3), không bao giờ là OK.
- Kết quả phải giống hệt nhau giữa các lần chạy và không phụ thuộc số luồng.
- Khoảng cách trong code tính bằng mm; file XYZ tính bằng mét.
- Chỉ nói về tốc độ sau khi đo.

## Những điểm phải khớp với Python

| Bước | Quy tắc |
|---|---|
| Đọc TIFF | `cv::imread(IMREAD_UNCHANGED)` trả về Z, Y, X; phải đảo kênh. Chỉ nhận `CV_32FC3` |
| Điểm hợp lệ | Hữu hạn và khác (0, 0, 0) |
| Mặt nền | Fit `z = ax + by + c`, các vòng 5, 2, 1, 1, 1 mm |
| Gom cụm | DBSCAN như Open3D: đếm cả chính nó, ≥ 8 điểm trong 1 mm; điểm biên thuộc cụm chạm tới trước |
| Tư thế chuẩn | Trục dài nghiêng về x thì lấy chiều x âm, nghiêng về y thì lấy chiều y dương, như LAPACK trả về (đối chiếu trên 452 mẫu; bản đầu của plan ghi sai là luôn y dương) |
| Giảm điểm | Lưới voxel bắt đầu từ `min − voxel/2`, lấy trung bình mỗi ô |
| ICP | Điểm–điểm, tối đa 30 vòng, dừng khi fitness và RMSE đổi < 1e-6 |
| Làm tròn pixel | Nửa về số chẵn (`std::nearbyint`), như `numpy.round` |
| Làm mượt | Ô 15×15, ngoài ảnh tính là 0, chia cho 225 |
| Kích thước lỗi | Vùng liên thông 8 hướng, đường kính tương đương |

Tiêu chí khớp nằm ở Task 4.

## Thay đổi so với bản đầu của plan

- PCL → FLANN: PCL hỏi từng điểm, mỗi lần mở một vùng song song, làm C++ chậm hơn Python ba lần. FLANN hỏi cả loạt, nhanh hơn 3–7 lần, dùng double.
- Quy tắc chiều trục dài ban đầu sai trên 105/452 mẫu; đối chiếu hai bản phát hiện ra, đã sửa và có test.
- `make_template` từ chối mẫu tham chiếu không đo được.
- `icp`, `NearestNeighbor` và `Template` có chữ ký gọn hơn phần "Produces"; xem các file `.hpp`.

## Bản đồ file

| File | Vai trò | Task |
|---|---|---|
| `cpp/include/visionqc/geometry.hpp`, `cpp/src/geometry.cpp` | Mặt nền, cụm, voxel, kd-tree, ICP | 1 |
| `cpp/include/visionqc/inspector.hpp`, `cpp/src/inspector.cpp` | Kiểm tra đầu vào, bản đồ sai lệch, kết luận | 2 |
| `cpp/include/visionqc/model.hpp`, `cpp/src/model.cpp` | Đọc TIFF, đọc và ghi file mô hình | 3 |
| `cpp/src/main.cpp` | Lệnh `build-model`, `inspect` | 3 |
| `cpp/tests/` | Test GTest, cùng cảnh tổng hợp với Python | 1–3 |
| `src/visionqc/cpp_engine.py` | Python gọi chương trình C++ | 4 |
| `scripts/evaluate_3d.py`, `scripts/characterize_3d.py` | Thêm `--engine cpp\|python`, mặc định `cpp` | 4 |
| `scripts/compare_engines.py` | Đối chiếu hai bản, thoát mã 1 nếu không đạt | 4 |

Khung rỗng `inspector.hpp/.cpp` hiện có được thay thế.

---

### Task 1: Hình học

**Produces** (namespace `visionqc`):
- `using Points = Eigen::Matrix<double, 3, Eigen::Dynamic>`
- `struct Scene { Points points; cv::Mat1b valid; std::vector<cv::Point> pixels; std::vector<std::vector<int>> clusters; cv::Mat1b mask(const std::vector<int>&) const; }`
- `Scene read_scene(const cv::Mat3f& xyz_m)`
- `Points downsample(const Points&, double voxel)`
- `class NearestNeighbor { explicit NearestNeighbor(const Points&); bool find(const Eigen::Vector3d&, int& index, double& squared) const; std::vector<int> within(const Eigen::Vector3d&, double radius) const; }`
- `Eigen::Matrix4d icp(const Points& source, const NearestNeighbor& target, double radius, const Eigen::Matrix4d& initial)`

**Test trước, xem hỏng, rồi viết code:**
- [ ] Chiều cao đo đúng trên nền nghiêng (8 mm ± 0,1).
- [ ] Khối nhỏ tách riêng thành cụm thứ hai; khay trống không có cụm nào.
- [ ] Điểm NaN và (0, 0, 0) bị loại.
- [ ] `downsample` lấy trung bình trong mỗi ô.
- [ ] ICP tìm lại được phép dịch và xoay nhỏ đã biết (sai số < 0,01 mm).
- [ ] Commit: `feat(cpp): add scene reading and registration`

### Task 2: Đo và kết luận

**Consumes:** toàn bộ Task 1.

**Produces:**
- `struct Template { Points fine, coarse; }`, `Template make_template(const cv::Mat3f&)`
- `struct Model { std::vector<Template> templates; int nearest = 7; std::optional<double> threshold_mm; }`
- `enum class Verdict { OK, NG, UNMEASURABLE }`
- `struct Defect { int row, col; double peak_mm, size_mm; }`
- `struct Inspection { Verdict verdict; std::string reason; std::optional<double> score_mm; std::vector<Defect> defects; cv::Mat1d heat; }`
- `Inspection inspect(const cv::Mat3f& xyz_m, const Model&)`; ném `std::invalid_argument` nếu thiếu mẫu hoặc thiếu ngưỡng.

**Test:** cùng các ca với `tests/test_inspection.py`:
- [ ] Mẫu tốt ở góc 40°, 175°, 290° → OK.
- [ ] Vết lõm → NG, đúng vị trí ± 10 pixel, kích thước 3–8 mm; thiếu cánh → NG.
- [ ] Khay trống, nền gợn, vật lạ, ra ngoài khung, mất 40/90/100% điểm, mất trọn một đầu → đúng lý do, không có điểm số.
- [ ] Vài điểm bay không cản việc đo.
- [ ] Thiếu ngưỡng hoặc thiếu mẫu → ném lỗi.
- [ ] Chạy hai lần với 1 và 8 luồng cho bản đồ giống hệt nhau.
- [ ] Commit: `feat(cpp): inspect a part and report verdict with defects`

### Task 3: File mô hình và chương trình

**Produces:**
- `cv::Mat3f load_xyz(const std::string&)`, `void save_model(const std::string&, const Model&)`, `Model load_model(const std::string&)`; mọi file hỏng đều ném `std::runtime_error`.
- `visionqc build-model --out <model.yml.gz> [--threshold mm] [--nearest n] <xyz...>`
- `visionqc inspect --model <model> [--threshold mm] [--log <csv>] [--heatmap-dir <dir>] <xyz...>`
- CSV: `file,verdict,reason,score_mm,threshold_mm,defects,seconds,heatmap`; `defects` dạng `row:col:peak:size` cách nhau bằng `;`. File log đã có thì ghi nối.
- Ảnh: `<tên>.tiff` (float32, mm) để tính chỉ số, `<tên>.png` khoanh lỗi cho người xem.
- Mã thoát: 0 OK, 1 NG, 2 không đo được, 3 lỗi. Nhiều file thì lấy mã cao nhất, để 0 luôn có nghĩa là mọi file đều OK.

**Test:**
- [ ] Ghi rồi đọc lại mô hình giữ nguyên mẫu, ngưỡng, số mẫu khớp tinh.
- [ ] TIFF sai kiểu, file hỏng, file không tồn tại → ném lỗi.
- [ ] `load_xyz` trả về đúng thứ tự X, Y, Z.
- [ ] Chạy thật trên dữ liệu: bốn mã thoát 0, 1, 2, 3.
- [ ] Commit: `feat(cpp): add model file and command line inspector`

### Task 4: Python gọi C++, đối chiếu hai bản

**Produces:**
- `cpp_engine.build_model(out, xyz_paths, nearest, threshold=None)`
- `cpp_engine.inspect_files(paths, model, threshold, workers, heatmaps=False) -> list[dict]`, đúng thứ tự đầu vào; ném lỗi nếu chương trình trả mã 3 hoặc thiếu dòng.
- `compare_engines.py <python scores.csv> <cpp scores.csv> --threshold <mm>`

**Tiêu chí khớp (spec), trên 34 mẫu `validation` và 130 mẫu `test`:**
- [ ] Cùng kết luận ở mọi mẫu có điểm cách ngưỡng hơn 0,05 mm; cùng lý do ở mọi mẫu không đo được.
- [ ] Image AUROC lệch ≤ 0,005.
- [ ] Commit: `feat: run evaluation on the C++ inspector and compare with Python`

Không đạt thì tìm nguyên nhân bằng cách so từng bước trung gian. Không nới tiêu chí.

### Task 5: Đo tốc độ và tài liệu

- [ ] Trung vị và p95 mỗi sản phẩm, gồm đọc file, cả hai bản, một nhân và mọi nhân, trên cùng 34 mẫu `validation`.
- [ ] Chạy lại `characterize_3d.py` bằng C++; bốn sự cố không được có OK.
- [ ] README: cách build, cách dùng, số liệu đo từ C++. `docs/giai-thich/giai-doan-2.md` bằng lời thường.
- [ ] Commit: `docs: publish results measured on the C++ inspector`

## Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Điểm hai bản lệch vì khác thư viện | Đo phân bố độ lệch, công bố con số |
| C++ không nhanh hơn | Công bố đúng; lý do dùng C++ là triển khai |
| Đầu vào lạ làm chương trình dừng đột ngột | Bắt mọi ngoại lệ ở `main`, trả mã 3 |
