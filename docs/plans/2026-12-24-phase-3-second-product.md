# Giai đoạn 3: sản phẩm thứ hai, CI, README tiếng Anh

**Goal:** Biết bộ kiểm tra có dùng được cho một sản phẩm khác hay không, bằng một con số chưa ai xem trước, và để người lạ dựng lại được kết quả.

**Architecture:** Không đổi thuật toán trước khi đo. Phần đọc dữ liệu thôi viết cứng theo `dowel`; kết quả mỗi sản phẩm nằm ở thư mục riêng. CI chạy đúng các lệnh có trong README.

**Tech Stack:** như giai đoạn 2, thêm GitHub Actions.

**Spec:** `docs/specs/2026-12-24-visionqc-inspection-design.md`, mục 6, giai đoạn 3

## Global Constraints

- Không push, không tạo remote. Không commit `datasets/`, `results/`, `models/`.
- Chỉ tải `cable_gland.tar.xz` (354 MB, trang chính thức của MVTec) sau khi xem giấy phép.
- Không chọn tham số bằng `test`.
- Bản Python và C++ phải cùng kết luận; tiêu chí của giai đoạn 2 giữ nguyên.
- Dữ liệu CC BY-NC-SA 4.0: ảnh minh hoạ trong repo phải ghi nguồn và giấy phép.

## Cách thử `cable_gland` (chốt trước khi có dữ liệu)

1. **Lần A, giữ nguyên mọi tham số.** Chạy một lần trên cả `test`. Đây là con số khách quan của dự án và được công bố dù tốt hay xấu.
2. **Chẩn đoán chỉ bằng `train` + `validation`:** tỉ lệ mẫu tốt `UNMEASURABLE`, ngưỡng, độ khớp với mẫu, tỉ lệ bắt lỗi giả theo cỡ, độ đổi điểm khi xoay sản phẩm.
3. **Chỉ sửa khi chẩn đoán chỉ ra nguyên nhân cụ thể.** Sửa ở cả hai bản, có test, và `dowel` không được xấu đi: chạy lại `dowel`, tổng số lỗi giả bắt được giảm không quá 2 %.
4. **Lần B (nếu có sửa):** chạy lại `test`, ghi cạnh lần A, nói rõ `test` đã được xem một lần.

Rủi ro đoán trước: thuật toán giả định sản phẩm có trục dài rõ ràng và chỉ thử hai chiều đầu/đuôi. Vật gần tròn sẽ khớp sai góc xoay.

## Review Focus

- Chạy sản phẩm thứ hai rồi mất mô hình của sản phẩm thứ nhất → mỗi sản phẩm một thư mục (Task 1).
- File XYZ hoặc GT không có ảnh RGB tương ứng → báo lỗi, không lặng lẽ bỏ qua (Task 1).
- Thư mục rỗng do giải nén dở → báo lỗi, không báo "0 mẫu" (Task 1).
- Mask có nhãn lạ so với `class_ids.json` → báo lỗi, nêu file (Task 1).
- CI xanh trong khi test C++ bị bỏ qua vì chưa build → build trước, và CI hỏng nếu `test_cpp_engine.py` bị bỏ qua (Task 2).

---

### Task 1: Đọc dữ liệu của sản phẩm bất kỳ

**Files:** Modify `src/visionqc/mvtec3d.py`, `scripts/inspect_dataset.py`, `scripts/evaluate_3d.py`, `scripts/characterize_3d.py`, `scripts/compare_engines.py`; Test `tests/test_mvtec3d.py`

**Interfaces:**
- `load_label_names(root: str | Path) -> dict[int, str]` thay cho hằng `LABEL_NAMES`, đọc `class_ids.json`.
- `output_dir(root: Path, engine: str) -> Path` trong `evaluate_3d.py` trả về `results/<tên thư mục dữ liệu>/<engine>`.
- `compare_engines.py --product dowel`.

- [ ] Viết test, chạy, thấy đỏ:
  - `test_label_names_come_from_class_ids`
  - `test_xyz_without_rgb_is_an_error`, `test_gt_without_rgb_is_an_error`: `FileNotFoundError` có tên mẫu
  - `test_empty_folder_is_an_error`
  - `test_each_product_has_its_own_results`: `output_dir` của hai sản phẩm khác nhau
- [ ] Viết code, chạy lại, xanh. `inspect_dataset.py` báo lỗi khi mask có nhãn không nằm trong `class_ids.json`.
- [ ] Chạy `inspect_dataset.py` trên `dowel` thật: vẫn 452 mẫu, không lỗi.
- [ ] Commit `feat: read any MVTec 3D-AD product and keep results apart`

### Task 2: CI

**Files:** Create `.github/workflows/ci.yml`

- [ ] Một job trên `ubuntu-24.04`, chạy khi push và mở pull request: cài gói apt như README, build C++, `ctest`, cài `requirements.txt`, `pytest`. Quyền `contents: read`. Test cần dữ liệu thật tự bỏ qua; `test_cpp_engine.py` bị bỏ qua thì CI hỏng.
- [ ] Kiểm chứng bằng đúng các lệnh đó trong container Ubuntu 24.04 sạch, trên bản clone.
- [ ] Làm hỏng một test có chủ ý, CI phải báo lỗi.
- [ ] Commit `ci: build and test on Ubuntu 24.04`

### Task 3: Thử trên `cable_gland`

- [ ] Tải, giải nén vào thư mục mới, kiểm tra không có đường dẫn lạ, chạy `inspect_dataset.py`.
- [ ] Làm theo mục "Cách thử" ở trên, chạy cả hai bản và `compare_engines.py`.
- [ ] Commit thay đổi, nếu có.

### Task 4: README tiếng Anh và giải thích

**Files:** `README.md` (tiếng Anh), `README.vi.md` (bản tiếng Việt hiện có, cập nhật), `docs/images/`, `docs/giai-thich/giai-doan-3.md`

- [ ] README tiếng Anh: bài toán, ảnh minh hoạ có ghi nguồn, kết quả hai sản phẩm, cách chạy, Limitations.
- [ ] Làm theo README trên một bản clone sạch, ra cùng số liệu.
- [ ] Commit `docs: English README with results for two products`
