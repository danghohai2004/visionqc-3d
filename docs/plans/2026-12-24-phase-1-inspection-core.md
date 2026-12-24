# VisionQC giai đoạn 1: Bộ kiểm tra bằng Python — Implementation Plan

**Goal:** Kiểm tra một sản phẩm và trả về OK, NG hoặc không đo được, kèm vị trí và kích thước lỗi; đo được khả năng và giới hạn của phép đo đó.

**Architecture:** Tách phần đọc cảnh (mặt nền, cụm điểm) khỏi phần so khớp mẫu trong `baseline3d.py`. Module `inspection.py` kiểm tra đầu vào trước, rồi mới đo và kết luận. Bộ tạo lỗi giả `synthetic.py` dùng chung cho test và script đo khả năng.

**Tech Stack:** Python 3.12, NumPy, Open3D, tifffile, Pillow, PyYAML, matplotlib, pytest. Không cài thêm thư viện nào.

**Spec:** `docs/specs/2026-12-24-visionqc-inspection-design.md`

## Global Constraints

- Làm trên nhánh `feat/inspection-v1`. Không push, không tạo remote.
- Không chọn tham số bằng tập `test`; tập này chỉ chạy ở Task 3 và chỉ để báo cáo.
- Chỉ báo `OK` khi phép đo đáng tin; đầu vào bất thường phải cho `UNMEASURABLE`.
- Khoảng cách trong code tính bằng mm; ảnh XYZ vào và ra tính bằng mét.
- Docstring và comment bằng tiếng Việt, tên hàm và biến bằng tiếng Anh, theo code hiện có.
- `datasets/`, `results/`, `models/` không bao giờ được commit.
- Chạy mọi lệnh từ thư mục gốc của project.

## Bản đồ file

| File | Vai trò | Task |
|---|---|---|
| `src/visionqc/baseline3d.py` | Đọc cảnh, so khớp mẫu, bản đồ sai lệch | 1 (sửa) |
| `src/visionqc/inspection.py` | Kiểm tra đầu vào, tách lỗi, kết luận | 2 (mới) |
| `src/visionqc/evaluate.py` | Chỉ số, ngưỡng, cận tin cậy | 3 (sửa) |
| `scripts/evaluate_3d.py` | Chọn ngưỡng, đánh giá trên `test` | 3 (sửa) |
| `src/visionqc/synthetic.py` | Tạo lỗi và sự cố giả | 4 (mới) |
| `scripts/characterize_3d.py` | Cỡ lỗi phát hiện được, độ lặp lại, sự cố | 5 (mới) |
| `tests/scenes.py` | Cảnh tổng hợp dùng chung cho test | 1 (mới) |
| `README.md`, `requirements.txt`, `docs/giai-thich/` | Tài liệu | 6 |

Thứ tự phụ thuộc: 1 → 2 → 3 → 5 → 6 và 2 → 4 → 5. Task 3 và 4 không phụ thuộc nhau.

Mọi khối `diff` áp dụng được bằng `git apply`: lưu nội dung khối vào một file tạm rồi chạy `git apply <file>`.

---

### Task 1: Tách phần đọc cảnh khỏi phần so khớp

**Vì sao:** Bước kiểm tra đầu vào cần biết trên khay có bao nhiêu vật trước khi đo. Hiện `anomaly_map` tự lấy cụm lớn nhất và bỏ qua phần còn lại, nên vật lạ nằm cạnh sản phẩm vẫn được báo OK.

**Files:**
- Create: `tests/scenes.py`
- Modify: `tests/test_baseline3d.py`
- Modify: `src/visionqc/baseline3d.py`

**Interfaces:**
- Consumes: `plane_frame(xyz) -> (points (N,3) mm, valid (H,W) bool)` đã có.
- Produces:
  - `Scene(points, valid, clusters)`; `clusters` là danh sách mảng chỉ số điểm, cụm lớn nhất trước; `Scene.mask(index) -> (H,W) bool`.
  - `read_scene(xyz) -> Scene`; khay trống cho `clusters == []`, không báo lỗi.
  - `deviation_map(scene, templates) -> (H,W) float` tính bằng mm.
  - `anomaly_map(xyz, templates)` và `object_mask(xyz)` giữ nguyên hành vi.
  - `scenes.make_scene(angle_deg=0.0, edit=None) -> (200,200,3) float32`, `scenes.PITCH`, `scenes.SIZE`.

- [ ] **Step 1: Viết test.** Tạo `tests/scenes.py` (chuyển từ `test_baseline3d.py` để test khác dùng chung):

````python
"""Cảnh tổng hợp dùng chung cho các test: khối bậc thang trên nền nghiêng."""

import numpy as np

PITCH = 0.25  # mm/pixel
SIZE = 200


def make_scene(angle_deg: float = 0.0, edit=None) -> np.ndarray:
    """Ảnh XYZ (mét): khối 30×10 mm bất đối xứng, camera nhìn theo +z."""
    axis = (np.arange(SIZE) - SIZE / 2) * PITCH
    x, y = np.meshgrid(axis, axis)
    a = np.radians(angle_deg)
    u, v = np.cos(a) * x + np.sin(a) * y, -np.sin(a) * x + np.cos(a) * y
    height = np.where((np.abs(u) < 15) & (np.abs(v) < 5), 8.0, 0.0)
    height[(np.abs(u - 10) < 5) & (np.abs(v) < 5)] = 5.0  # bậc thấp ở một đầu
    height[(np.abs(u + 5) < 3) & (v >= 5) & (v < 8)] = 4.0  # cánh ở một bên
    if edit is not None:
        edit(height, u, v)
    z = 500.0 + 0.1 * x - height
    return (np.stack([x, y, z], axis=-1) / 1000.0).astype(np.float32)
````

Sửa `tests/test_baseline3d.py`:

````diff
diff --git a/tests/test_baseline3d.py b/tests/test_baseline3d.py
--- a/tests/test_baseline3d.py
+++ b/tests/test_baseline3d.py
@@ -3,34 +3,23 @@
 import numpy as np
 import pytest
 
-from visionqc.baseline3d import anomaly_map, make_template, object_mask, plane_frame
-
-PITCH = 0.25  # mm/pixel
-SIZE = 200
-
-
-def _scene(angle_deg: float = 0.0, edit=None) -> np.ndarray:
-    """Ảnh XYZ (mét): khối 30×10 mm bất đối xứng, camera nhìn theo +z."""
-    axis = (np.arange(SIZE) - SIZE / 2) * PITCH
-    x, y = np.meshgrid(axis, axis)
-    a = np.radians(angle_deg)
-    u, v = np.cos(a) * x + np.sin(a) * y, -np.sin(a) * x + np.cos(a) * y
-    height = np.where((np.abs(u) < 15) & (np.abs(v) < 5), 8.0, 0.0)
-    height[(np.abs(u - 10) < 5) & (np.abs(v) < 5)] = 5.0  # bậc thấp ở một đầu
-    height[(np.abs(u + 5) < 3) & (v >= 5) & (v < 8)] = 4.0  # cánh ở một bên
-    if edit is not None:
-        edit(height, u, v)
-    z = 500.0 + 0.1 * x - height
-    return (np.stack([x, y, z], axis=-1) / 1000.0).astype(np.float32)
+from scenes import PITCH, SIZE, make_scene
+from visionqc.baseline3d import (
+    anomaly_map,
+    make_template,
+    object_mask,
+    plane_frame,
+    read_scene,
+)
 
 
 @pytest.fixture(scope="module")
 def templates():
-    return [make_template(_scene(angle)) for angle in (0, 5)]
+    return [make_template(make_scene(angle)) for angle in (0, 5)]
 
 
 def test_plane_frame_measures_height_above_tilted_ground() -> None:
-    points, mask = plane_frame(_scene())
+    points, mask = plane_frame(make_scene())
 
     assert mask.all()
     height = points[:, 2].reshape(SIZE, SIZE)
@@ -40,7 +29,7 @@ def test_plane_frame_measures_height_above_tilted_ground() -> None:
 
 def test_plane_frame_is_repeatable_on_noisy_ground() -> None:
     noise = np.random.default_rng(0).normal(0, 3e-4, (SIZE, SIZE))
-    xyz = _scene()
+    xyz = make_scene()
     xyz[..., 2] += noise
 
     first = plane_frame(xyz)[0]
@@ -52,23 +41,41 @@ def test_object_mask_ignores_small_separate_blob() -> None:
     def add_blob(height, u, v):
         height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0
 
-    mask = object_mask(_scene(edit=add_blob))
+    mask = object_mask(make_scene(edit=add_blob))
 
     assert mask[SIZE // 2, SIZE // 2]
     assert not mask[SIZE // 2 + 80, SIZE // 2 + 80]
 
 
+def test_read_scene_lists_clusters_largest_first() -> None:
+    def add_blob(height, u, v):
+        height[(np.abs(u - 20) < 1) & (np.abs(v - 20) < 1)] = 5.0
+
+    scene = read_scene(make_scene(edit=add_blob))
+
+    assert len(scene.clusters) == 2
+    assert len(scene.clusters[0]) > len(scene.clusters[1])
+    assert scene.mask(scene.clusters[1])[SIZE // 2 + 80, SIZE // 2 + 80]
+
+
+def test_read_scene_of_empty_tray_has_no_clusters() -> None:
+    def remove_all(height, u, v):
+        height[:] = 0.0
+
+    assert read_scene(make_scene(edit=remove_all)).clusters == []
+
+
 def test_object_mask_raises_when_nothing_on_ground() -> None:
     def remove_all(height, u, v):
         height[:] = 0.0
 
     with pytest.raises(ValueError, match="vật thể"):
-        object_mask(_scene(edit=remove_all))
+        object_mask(make_scene(edit=remove_all))
 
 
 @pytest.mark.parametrize("angle", [40, 175, 290])
 def test_good_part_scores_low_at_any_rotation(templates, angle) -> None:
-    assert anomaly_map(_scene(angle), templates).max() < 0.4
+    assert anomaly_map(make_scene(angle), templates).max() < 0.4
 
 
 def _dent(height, u, v):
@@ -84,7 +91,7 @@ def _missing_fin(height, u, v):
 )
 def test_defect_is_detected_and_localized(templates, edit, center) -> None:
     angle = 175
-    heat = anomaly_map(_scene(angle, edit), templates)
+    heat = anomaly_map(make_scene(angle, edit), templates)
 
     a = np.radians(angle)
     x = np.cos(a) * center[0] - np.sin(a) * center[1]
@@ -97,4 +104,4 @@ def test_defect_is_detected_and_localized(templates, edit, center) -> None:
 
 def test_anomaly_map_requires_templates() -> None:
     with pytest.raises(ValueError, match="mẫu"):
-        anomaly_map(_scene(), [])
+        anomaly_map(make_scene(), [])
````

- [ ] **Step 2: Chạy test, phải thấy lỗi**

Run: `.venv/bin/pytest -q tests/test_baseline3d.py`
Expected: lỗi khi nạp file, `ImportError: cannot import name 'read_scene'`

- [ ] **Step 3: Sửa `src/visionqc/baseline3d.py`**

````diff
diff --git a/src/visionqc/baseline3d.py b/src/visionqc/baseline3d.py
--- a/src/visionqc/baseline3d.py
+++ b/src/visionqc/baseline3d.py
@@ -30,6 +30,21 @@ class Template:
     coarse: np.ndarray
 
 
+@dataclass(frozen=True)
+class Scene:
+    """Các điểm hợp lệ trong hệ mặt nền và những cụm điểm nhô lên khỏi nền."""
+
+    points: np.ndarray  # (N, 3) mm, cột z là chiều cao
+    valid: np.ndarray  # (H, W) bool, thứ tự điểm theo argwhere(valid)
+    clusters: list[np.ndarray]  # chỉ số điểm của từng cụm, cụm lớn nhất trước
+
+    def mask(self, index: np.ndarray) -> np.ndarray:
+        """Mask (H, W) của các điểm được chọn."""
+        mask = np.zeros(self.valid.shape, dtype=bool)
+        mask[tuple(np.argwhere(self.valid)[index].T)] = True
+        return mask
+
+
 def _cloud(points: np.ndarray) -> o3d.geometry.PointCloud:
     return o3d.geometry.PointCloud(
         o3d.utility.Vector3dVector(np.asarray(points, dtype=np.float64))
@@ -78,23 +93,29 @@ def plane_frame(xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
     return frame, mask
 
 
-def _object_indices(points: np.ndarray) -> np.ndarray:
-    """Chỉ số các điểm thuộc cụm lớn nhất nằm trên mặt nền."""
+def read_scene(xyz: np.ndarray) -> Scene:
+    """Tách mặt nền và gom các điểm nhô lên thành từng cụm."""
+    points, valid = plane_frame(xyz)
     raised = np.flatnonzero(points[:, 2] > MIN_HEIGHT)
+    if not len(raised):
+        return Scene(points, valid, [])
     # Gom cụm theo hình chiếu để thành đứng không tách vật làm đôi.
     footprint = points[raised] * [1.0, 1.0, 0.0]
     labels = np.array(_cloud(footprint).cluster_dbscan(CLUSTER_RADIUS, 8), dtype=int)
-    if not (labels >= 0).any():
+    clusters = [raised[labels == label] for label in range(labels.max() + 1)]
+    return Scene(points, valid, sorted(clusters, key=len, reverse=True))
+
+
+def _part_index(scene: Scene) -> np.ndarray:
+    if not scene.clusters:
         raise ValueError("Không tìm thấy vật thể trên mặt nền")
-    return raised[labels == np.bincount(labels[labels >= 0]).argmax()]
+    return scene.clusters[0]
 
 
 def object_mask(xyz: np.ndarray) -> np.ndarray:
     """Mask (H, W) các pixel thuộc vật thể."""
-    points, valid = plane_frame(xyz)
-    mask = np.zeros(valid.shape, dtype=bool)
-    mask[tuple(np.argwhere(valid)[_object_indices(points)].T)] = True
-    return mask
+    scene = read_scene(xyz)
+    return scene.mask(_part_index(scene))
 
 
 def _canonical_pose(points: np.ndarray) -> np.ndarray:
@@ -109,8 +130,8 @@ def _canonical_pose(points: np.ndarray) -> np.ndarray:
 
 def make_template(xyz: np.ndarray) -> Template:
     """Tạo mẫu tham chiếu từ ảnh XYZ của một sản phẩm tốt."""
-    points, _ = plane_frame(xyz)
-    part = points[_object_indices(points)]
+    scene = read_scene(xyz)
+    part = scene.points[_part_index(scene)]
     part = _transform(_canonical_pose(part), part)
     return Template(_downsample(part, FINE_VOXEL), _downsample(part, COARSE_VOXEL))
 
@@ -173,7 +194,7 @@ def _box_mean(image: np.ndarray, size: int) -> np.ndarray:
     return np.maximum(window + total[:-size, :-size], 0.0) / size**2
 
 
-def anomaly_map(xyz: np.ndarray, templates: list[Template]) -> np.ndarray:
+def deviation_map(scene: Scene, templates: list[Template]) -> np.ndarray:
     """Bản đồ sai lệch (H, W) tính bằng mm; điểm số của ảnh là giá trị lớn nhất.
 
     Đo hai chiều: vật → mẫu bắt phần thừa/biến dạng, mẫu → vật bắt phần bị thiếu.
@@ -182,8 +203,7 @@ def anomaly_map(xyz: np.ndarray, templates: list[Template]) -> np.ndarray:
     """
     if not templates:
         raise ValueError("Cần ít nhất một mẫu tham chiếu")
-    points, valid = plane_frame(xyz)
-    index = _object_indices(points)
+    points, valid, index = scene.points, scene.valid, _part_index(scene)
     pose = _canonical_pose(points[index])
     points = _transform(pose, points)
     part = points[index]
@@ -214,3 +234,8 @@ def anomaly_map(xyz: np.ndarray, templates: list[Template]) -> np.ndarray:
         _box_mean(extra_map, SMOOTH_PIXELS),
         _box_mean(np.min(missing, axis=0), SMOOTH_PIXELS),
     )
+
+
+def anomaly_map(xyz: np.ndarray, templates: list[Template]) -> np.ndarray:
+    """Bản đồ sai lệch tính thẳng từ ảnh XYZ."""
+    return deviation_map(read_scene(xyz), templates)
````

- [ ] **Step 4: Chạy lại toàn bộ test**

Run: `.venv/bin/pytest -q`
Expected: `29 passed`

- [ ] **Step 5: Commit**

```bash
git add tests/scenes.py tests/test_baseline3d.py src/visionqc/baseline3d.py
git commit -m "refactor: separate scene reading from template matching"
```

---

### Task 2: Kết luận OK / NG / không đo được

**Vì sao:** Đây là phần người vận hành nhìn thấy. Sản phẩm lỗi và phép đo hỏng cần hai cách xử lý khác nhau: hiện mất 40% số điểm bị báo NG, còn khay trống làm chương trình dừng vì lỗi.

**Files:**
- Create: `src/visionqc/inspection.py`
- Test: `tests/test_inspection.py`

**Interfaces:**
- Consumes: `Scene`, `read_scene`, `deviation_map`, `Template`, `make_template` từ Task 1; `valid_mask` từ `mvtec3d`; `make_scene`, `SIZE` từ `scenes`.
- Produces:
  - `Verdict.OK | NG | UNMEASURABLE` (giá trị là chuỗi cùng tên).
  - `Defect(row, col, peak_mm, size_mm)`.
  - `Inspection(verdict, reason, score_mm, defects, heat)`; khi `UNMEASURABLE` thì `score_mm` và `heat` là `None`, `reason` là `no_part`, `extra_object`, `part_out_of_view` hoặc `missing_points`.
  - `input_problem(scene) -> str | None`, `find_defects(heat, threshold, pixel_mm) -> list[Defect]`, `inspect(xyz, templates, threshold) -> Inspection`.

- [ ] **Step 1: Viết test** `tests/test_inspection.py`:

````python
"""Kiểm thử kết luận OK / NG / không đo được."""

import numpy as np
import pytest

from scenes import SIZE, make_scene
from visionqc.baseline3d import make_template
from visionqc.inspection import Verdict, find_defects, inspect

THRESHOLD = 0.5


@pytest.fixture(scope="module")
def templates():
    return [make_template(make_scene(angle)) for angle in (0, 5)]


def test_find_defects_separates_regions_and_sorts_by_peak() -> None:
    heat = np.zeros((50, 50))
    heat[5:9, 5:9] = 1.0
    heat[30:40, 30:40] = 2.0
    heat[35, 36] = 3.0

    defects = find_defects(heat, THRESHOLD, pixel_mm=0.2)

    assert [defect.peak_mm for defect in defects] == [3.0, 1.0]
    assert (defects[0].row, defects[0].col) == (35, 36)
    # 100 pixel ↔ đường kính tương đương 11,28 pixel
    assert defects[0].size_mm == pytest.approx(11.28 * 0.2, abs=0.01)


def test_find_defects_joins_diagonal_neighbours() -> None:
    heat = np.zeros((10, 10))
    heat[2, 2] = heat[3, 3] = 1.0

    assert len(find_defects(heat, THRESHOLD, pixel_mm=0.2)) == 1


def test_find_defects_on_clean_map_is_empty() -> None:
    assert find_defects(np.zeros((10, 10)), THRESHOLD, pixel_mm=0.2) == []


def test_good_part_is_ok(templates) -> None:
    result = inspect(make_scene(40), templates, THRESHOLD)

    assert result.verdict is Verdict.OK
    assert result.reason == ""
    assert result.score_mm < THRESHOLD
    assert result.defects == []


def test_dented_part_is_ng_with_location_and_size(templates) -> None:
    def dent(height, u, v):
        height[np.hypot(u + 8, v) < 2.5] -= 2.0

    result = inspect(make_scene(0, dent), templates, THRESHOLD)

    assert result.verdict is Verdict.NG
    defect = result.defects[0]
    assert abs(defect.col - (SIZE / 2 - 32)) < 10
    assert abs(defect.row - SIZE / 2) < 10
    assert 3.0 < defect.size_mm < 8.0


def _empty(height, u, v):
    height[:] = 0.0


def _ground_ripple_only(height, u, v):
    height[:] = np.where(np.abs(u) < 10, 2.9, 0.0)


def _foreign_block(height, u, v):
    height[(np.abs(u) < 2) & (np.abs(v - 18) < 2)] = 6.0


def _shifted_out(height, u, v):
    height[:] = np.where((u > 5) & (np.abs(v) < 5), 8.0, 0.0)


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (_empty, "no_part"),
        (_ground_ripple_only, "no_part"),
        (_foreign_block, "extra_object"),
        (_shifted_out, "part_out_of_view"),
    ],
)
def test_abnormal_scene_is_unmeasurable(templates, edit, reason) -> None:
    result = inspect(make_scene(edit=edit), templates, THRESHOLD)

    assert result.verdict is Verdict.UNMEASURABLE
    assert result.reason == reason
    assert result.score_mm is None


@pytest.mark.parametrize("lost_share", [0.4, 0.9, 1.0])
def test_lost_points_are_unmeasurable_not_ng(templates, lost_share) -> None:
    xyz = make_scene()
    xyz[np.random.default_rng(0).random(xyz.shape[:2]) < lost_share] = 0.0

    result = inspect(xyz, templates, THRESHOLD)

    assert result.verdict is Verdict.UNMEASURABLE
    assert result.reason == "missing_points"


def test_few_flying_points_do_not_block_inspection(templates) -> None:
    xyz = make_scene()
    xyz[20:23, 20:23, 2] -= 0.025  # 9 pixel bay cao 25 mm, có thật trong dữ liệu

    assert inspect(xyz, templates, THRESHOLD).verdict is Verdict.OK
````

- [ ] **Step 2: Chạy test, phải thấy lỗi**

Run: `.venv/bin/pytest -q tests/test_inspection.py`
Expected: `ModuleNotFoundError: No module named 'visionqc.inspection'`

- [ ] **Step 3: Tạo `src/visionqc/inspection.py`**

````python
"""Kiểm tra một sản phẩm: OK, NG hoặc không đo được.

Nguyên tắc: chỉ báo OK khi phép đo đáng tin. Đầu vào bất thường cho kết quả
UNMEASURABLE kèm lý do để người vận hành xử lý, không bị tính là sản phẩm lỗi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np
import open3d as o3d

from visionqc.baseline3d import Scene, Template, deviation_map, read_scene
from visionqc.mvtec3d import valid_mask

# Giới hạn đầu vào, chọn trên 322 mẫu tốt của train + validation.
MIN_VALID_SHARE = 0.5  # mẫu tốt: ≥ 0,98
MIN_OBJECT_HEIGHT = 4.0  # mặt khay gợn tới 2,9 mm, nên vật phải cao hơn mức này
MIN_OBJECT_PIXELS = 50  # cụm nhỏ hơn là điểm bay (mẫu tốt có tới 12 pixel)
MAX_MISSING_SHARE = 0.05  # mẫu tốt: ≤ 0,012


class Verdict(str, Enum):
    OK = "OK"
    NG = "NG"
    UNMEASURABLE = "UNMEASURABLE"


@dataclass(frozen=True)
class Defect:
    """Một vùng sai lệch vượt ngưỡng."""

    row: int
    col: int
    peak_mm: float
    size_mm: float  # đường kính tương đương của vùng vượt ngưỡng


@dataclass(frozen=True)
class Inspection:
    verdict: Verdict
    reason: str
    score_mm: float | None = None
    defects: list[Defect] = field(default_factory=list)
    heat: np.ndarray | None = None


def _unmeasurable(reason: str) -> Inspection:
    return Inspection(Verdict.UNMEASURABLE, reason)


def _is_object(scene: Scene, cluster: np.ndarray) -> bool:
    if len(cluster) < MIN_OBJECT_PIXELS:
        return False
    return np.percentile(scene.points[cluster, 2], 95) > MIN_OBJECT_HEIGHT


def _missing_share(mask: np.ndarray, valid: np.ndarray) -> float:
    """Tỉ lệ pixel mất điểm nằm giữa các pixel của vật trên cùng một hàng."""
    from_left = np.maximum.accumulate(mask, axis=1)
    from_right = np.maximum.accumulate(mask[:, ::-1], axis=1)[:, ::-1]
    span = from_left & from_right
    return float((span & ~valid).sum() / span.sum())


def input_problem(scene: Scene) -> str | None:
    """Lý do không thể đo, hoặc None nếu đầu vào bình thường."""
    objects = [cluster for cluster in scene.clusters if _is_object(scene, cluster)]
    if not objects:
        return "no_part"
    if len(objects) > 1:
        return "extra_object"
    mask = scene.mask(objects[0])
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        return "part_out_of_view"
    if _missing_share(mask, scene.valid) > MAX_MISSING_SHARE:
        return "missing_points"
    return None


def find_defects(
    heat: np.ndarray, threshold: float, pixel_mm: float
) -> list[Defect]:
    """Tách vùng vượt ngưỡng thành từng lỗi, lỗi nặng nhất trước."""
    pixels = np.argwhere(heat > threshold)
    if not len(pixels):
        return []
    # DBSCAN bán kính 1,5 pixel chính là gom thành phần liên thông 8 hướng.
    cloud = o3d.geometry.PointCloud(
        o3d.utility.Vector3dVector(np.column_stack([pixels, np.zeros(len(pixels))]))
    )
    labels = np.array(cloud.cluster_dbscan(1.5, 1), dtype=int)
    defects = []
    for label in range(labels.max() + 1):
        region = pixels[labels == label]
        values = heat[tuple(region.T)]
        row, col = region[values.argmax()]
        size = 2.0 * np.sqrt(len(region) / np.pi) * pixel_mm
        defects.append(Defect(int(row), int(col), float(values.max()), float(size)))
    return sorted(defects, key=lambda defect: defect.peak_mm, reverse=True)


def _pixel_mm(scene: Scene) -> float:
    """Khoảng cách trung vị giữa hai pixel kề nhau trên mặt nền."""
    grid = np.full((*scene.valid.shape, 2), np.nan)
    grid[scene.valid] = scene.points[:, :2]
    step = np.linalg.norm(np.diff(grid, axis=1), axis=-1)
    return float(np.nanmedian(step))


def inspect(
    xyz: np.ndarray, templates: list[Template], threshold: float
) -> Inspection:
    """Kiểm tra một ảnh XYZ (mét) và trả về kết luận kèm vị trí lỗi."""
    if valid_mask(xyz).mean() < MIN_VALID_SHARE:
        return _unmeasurable("missing_points")
    scene = read_scene(xyz)
    problem = input_problem(scene)
    if problem is not None:
        return _unmeasurable(problem)
    heat = deviation_map(scene, templates)
    defects = find_defects(heat, threshold, _pixel_mm(scene))
    verdict = Verdict.NG if defects else Verdict.OK
    reason = "deviation" if defects else ""
    return Inspection(verdict, reason, float(heat.max()), defects, heat)
````

- [ ] **Step 4: Chạy lại toàn bộ test**

Run: `.venv/bin/pytest -q`
Expected: `42 passed`

- [ ] **Step 5: Commit**

```bash
git add src/visionqc/inspection.py tests/test_inspection.py
git commit -m "feat: report OK, NG or unmeasurable with defect location and size"
```

### Checkpoint A

- [ ] Toàn bộ test đạt, cây làm việc sạch (`git status --short` không in gì).
- [ ] Ghi lại Task 1–2: vì sao có trạng thái thứ ba, các giới hạn đầu vào lấy từ đâu.

---

### Task 3: Chọn ngưỡng từ nhiều mẫu hơn và báo cáo cận tin cậy

**Vì sao:** Ngưỡng cũ dựa trên 34 mẫu. 240 mẫu `train` không dùng làm tham chiếu cũng là mẫu tốt chưa từng được so khớp, nên dùng được để chọn ngưỡng. Báo cáo cũng cần nói rõ 0/26 loại nhầm vẫn phù hợp với tỉ lệ thật tới 10,9%.

**Files:**
- Modify: `src/visionqc/evaluate.py`, `scripts/evaluate_3d.py`, `configs/config.yaml`
- Test: `tests/test_evaluate.py`

**Interfaces:**
- Consumes: `inspect`, `Verdict` từ Task 2; `make_template`, `Template` từ `baseline3d`.
- Produces:
  - `upper_bound(errors: int, total: int, confidence: float = 0.95) -> float`.
  - `split_train(train, count) -> (references, held_out)` và `build_templates(samples, workers) -> list[Template]` trong `scripts/evaluate_3d.py`.
  - `results/baseline3d/metrics.json` có các khoá `threshold_mm`, `templates`, `calibration_parts`, `image_auroc`, `peak_on_defect`, `TP`, `FN`, `FP`, `TN`, `missed_rate_upper_95`, `false_reject_rate_upper_95`, `unmeasurable`, `per_defect`, `threshold_tradeoff`.
  - Cấu hình `baseline3d.templates: 48` và `threshold.good_keep: 0.95` (thay `validation_keep`).

- [ ] **Step 1: Thêm test vào `tests/test_evaluate.py`**

````diff
diff --git a/tests/test_evaluate.py b/tests/test_evaluate.py
--- a/tests/test_evaluate.py
+++ b/tests/test_evaluate.py
@@ -3,7 +3,7 @@
 import numpy as np
 import pytest
 
-from visionqc.evaluate import auroc, confusion, threshold_from_good
+from visionqc.evaluate import auroc, confusion, threshold_from_good, upper_bound
 
 
 def test_auroc_perfect_reversed_and_tied() -> None:
@@ -34,3 +34,17 @@ def test_confusion_counts_missed_defects_and_false_rejects() -> None:
 
     # đúng bằng ngưỡng vẫn là OK
     assert result == {"TP": 1, "FN": 2, "FP": 1, "TN": 1}
+
+
+def test_upper_bound_matches_known_values() -> None:
+    # 0 lỗi trên n mẫu: 1 - 0,05^(1/n)
+    assert upper_bound(0, 26) == pytest.approx(0.1088, abs=1e-4)
+    assert upper_bound(0, 300) == pytest.approx(0.0099, abs=1e-4)
+    # giá trị tra bảng Clopper-Pearson 95% một phía cho 2/100
+    assert upper_bound(2, 100) == pytest.approx(0.0616, abs=1e-4)
+    assert upper_bound(5, 5) == 1.0
+
+
+def test_upper_bound_rejects_impossible_counts() -> None:
+    with pytest.raises(ValueError):
+        upper_bound(3, 2)
````

- [ ] **Step 2: Chạy test, phải thấy lỗi**

Run: `.venv/bin/pytest -q tests/test_evaluate.py`
Expected: `ImportError: cannot import name 'upper_bound'`

- [ ] **Step 3: Thêm `upper_bound` vào `src/visionqc/evaluate.py`**

````diff
diff --git a/src/visionqc/evaluate.py b/src/visionqc/evaluate.py
--- a/src/visionqc/evaluate.py
+++ b/src/visionqc/evaluate.py
@@ -2,6 +2,8 @@
 
 from __future__ import annotations
 
+from math import comb
+
 import numpy as np
 from numpy.typing import ArrayLike
 
@@ -31,3 +33,26 @@ def confusion(scores: ArrayLike, is_defect: ArrayLike, threshold: float) -> dict
         "FP": int((rejected & ~defect).sum()),
         "TN": int((~rejected & ~defect).sum()),
     }
+
+
+def upper_bound(errors: int, total: int, confidence: float = 0.95) -> float:
+    """Tỉ lệ lỗi thật cao nhất còn phù hợp với ``errors``/``total`` quan sát được.
+
+    Cận trên một phía Clopper-Pearson; 0 lỗi trên ít mẫu không có nghĩa là 0%.
+    """
+    if not 0 <= errors <= total or total == 0:
+        raise ValueError(f"Không hợp lệ: {errors} lỗi trên {total} mẫu")
+    if errors == total:
+        return 1.0
+    low, high = errors / total, 1.0
+    for _ in range(50):
+        rate = (low + high) / 2
+        at_most = sum(
+            comb(total, k) * rate**k * (1 - rate) ** (total - k)
+            for k in range(errors + 1)
+        )
+        if at_most > 1 - confidence:
+            low = rate
+        else:
+            high = rate
+    return high
````

- [ ] **Step 4: Chạy lại toàn bộ test**

Run: `.venv/bin/pytest -q`
Expected: `44 passed`

- [ ] **Step 5: Sửa `configs/config.yaml`**

````diff
diff --git a/configs/config.yaml b/configs/config.yaml
--- a/configs/config.yaml
+++ b/configs/config.yaml
@@ -8,7 +8,7 @@ dataset:
   invalid_value: 0.0        # pixel XYZ = (0, 0, 0) là điểm không hợp lệ
 
 baseline3d:
-  templates: 24             # số mẫu tốt trong train dùng làm tham chiếu
+  templates: 48             # số mẫu tốt của train làm tham chiếu; phần còn lại để chọn ngưỡng
 
 threshold:
-  validation_keep: 0.95     # ngưỡng OK/NG = mức giữ lại 95% mẫu tốt của validation
+  good_keep: 0.95           # ngưỡng OK/NG = mức giữ lại 95% mẫu tốt không dùng làm tham chiếu
````

- [ ] **Step 6: Thay toàn bộ `scripts/evaluate_3d.py`**

````python
"""Đánh giá bộ kiểm tra 3D: mẫu tham chiếu và ngưỡng từ mẫu tốt, đánh giá trên test.

Ví dụ:
    python scripts/evaluate_3d.py
    python scripts/evaluate_3d.py --workers 4 --figures 0
"""

from __future__ import annotations

import os

# Mỗi tiến trình con dùng 1 luồng; phải đặt trước khi import numpy/open3d.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from inspect_dataset import (  # noqa: E402  (cũng thêm src/ vào sys.path)
    DEFAULT_CONFIG,
    DEFAULT_OUT_DIR,
    resolve_dataset_root,
)
from visionqc.baseline3d import Template, make_template  # noqa: E402
from visionqc.evaluate import (  # noqa: E402
    auroc,
    confusion,
    threshold_from_good,
    upper_bound,
)
from visionqc.inspection import Verdict, inspect  # noqa: E402
from visionqc.mvtec3d import (  # noqa: E402
    Sample,
    binary_mask,
    list_samples,
    load_gt,
    load_rgb,
    load_xyz,
)

_templates: list[Template] = []


def _set_templates(templates: list[Template]) -> None:
    _templates[:] = templates


def _template_of(sample: Sample) -> Template:
    return make_template(load_xyz(sample.xyz_path))


def split_train(train: list[Sample], count: int) -> tuple[list[Sample], list[Sample]]:
    """Chia đều train thành mẫu tham chiếu và phần còn lại để chọn ngưỡng."""
    chosen = set(np.linspace(0, len(train) - 1, min(count, len(train))).astype(int))
    return (
        [sample for i, sample in enumerate(train) if i in chosen],
        [sample for i, sample in enumerate(train) if i not in chosen],
    )


def build_templates(samples: list[Sample], workers: int) -> list[Template]:
    with get_context("spawn").Pool(workers) as pool:
        return pool.map(_template_of, samples)


def _measure(sample: Sample) -> dict:
    """Đo một mẫu, chưa so ngưỡng. Chỉ giữ bản đồ của test để tiết kiệm bộ nhớ."""
    result = inspect(load_xyz(sample.xyz_path), _templates, np.inf)
    keep_heat = sample.split == "test" and result.heat is not None
    return {
        "score": result.score_mm,
        "reason": result.reason,
        "heat": result.heat.astype(np.float32) if keep_heat else None,
    }


def _peak_on_defect(heat: np.ndarray, gt: np.ndarray, margin: int = 8) -> bool:
    """Điểm nóng nhất có nằm trong (hoặc sát) vùng lỗi thật không."""
    row, col = np.unravel_index(heat.argmax(), heat.shape)
    window = gt[max(row - margin, 0) : row + margin + 1, max(col - margin, 0) : col + margin + 1]
    return bool(window.any())


def save_figure(path: Path, sample: Sample, heat: np.ndarray, threshold: float) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gt = binary_mask(load_gt(sample.gt_path))
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2))
    axes[0].imshow(load_rgb(sample.rgb_path))
    axes[0].set_title(f"{sample.defect_type}/{sample.stem}")
    axes[1].imshow(gt, cmap="gray")
    axes[1].set_title("ground truth")
    image = axes[2].imshow(heat, vmin=0, vmax=2 * threshold, cmap="inferno")
    axes[2].set_title(f"score {heat.max():.2f} mm (ngưỡng {threshold:.2f})")
    fig.colorbar(image, ax=axes[2], fraction=0.046)
    for ax in axes:
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR / "baseline3d")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--figures", type=int, default=6, help="Số ảnh FN và FP tệ nhất cần lưu"
    )
    args = parser.parse_args()

    root = resolve_dataset_root(args)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    keep = config["threshold"]["good_keep"]

    references, held_out = split_train(
        list_samples(root, "train"), config["baseline3d"]["templates"]
    )
    calibration = held_out + list_samples(root, "validation")
    test = list_samples(root, "test")
    samples = calibration + test

    templates = build_templates(references, args.workers)
    with get_context("spawn").Pool(args.workers, _set_templates, (templates,)) as pool:
        measured = pool.map(_measure, samples, chunksize=1)

    good_scores = [m["score"] for m in measured[: len(calibration)] if m["score"] is not None]
    threshold = threshold_from_good(good_scores, keep)

    records = [(s, m) for s, m in zip(test, measured[len(calibration) :]) if m["heat"] is not None]
    kinds = np.array([sample.defect_type for sample, _ in records])
    scores = np.array([m["score"] for _, m in records])
    heats = np.stack([m["heat"] for _, m in records])
    masks = np.stack([binary_mask(load_gt(sample.gt_path)) for sample, _ in records])
    defect = kinds != "good"
    counts = confusion(scores, defect, threshold)
    unmeasurable = [
        f"{s.split}/{s.defect_type}/{s.stem}: {m['reason']}"
        for s, m in zip(samples, measured)
        if m["score"] is None
    ]
    metrics = {
        "templates": len(templates),
        "calibration_parts": len(good_scores),
        "threshold_mm": threshold,
        "image_auroc": auroc(scores[defect], scores[~defect]),
        "pixel_auroc": auroc(heats[masks], heats[~masks]),
        "peak_on_defect": float(
            np.mean([_peak_on_defect(h, g) for h, g in zip(heats[defect], masks[defect])])
        ),
        **counts,
        "missed_rate_upper_95": upper_bound(counts["FN"], int(defect.sum())),
        "false_reject_rate_upper_95": upper_bound(counts["FP"], int((~defect).sum())),
        "unmeasurable": unmeasurable,
        "per_defect": {
            str(kind): {
                "auroc": auroc(scores[kinds == kind], scores[~defect]),
                "missed": int((scores[kinds == kind] <= threshold).sum()),
                "total": int((kinds == kind).sum()),
            }
            for kind in np.unique(kinds[defect])
        },
        "threshold_tradeoff": [
            {
                "good_keep": level,
                "threshold_mm": (value := threshold_from_good(good_scores, level)),
                "missed": confusion(scores, defect, value)["FN"],
                "false_reject": confusion(scores, defect, value)["FP"],
            }
            for level in (0.90, 0.95, 0.98, 0.99, 1.0)
        ],
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with open(args.out_dir / "scores.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["split", "type", "stem", "verdict", "reason", "score_mm"])
        for s, m in zip(samples, measured):
            if m["score"] is None:
                row = [Verdict.UNMEASURABLE.value, m["reason"], ""]
            elif m["score"] > threshold:
                row = [Verdict.NG.value, "deviation", f"{m['score']:.4f}"]
            else:
                row = [Verdict.OK.value, "", f"{m['score']:.4f}"]
            writer.writerow([s.split, s.defect_type, s.stem, *row])

    for old in [*args.out_dir.glob("FN_*.png"), *args.out_dir.glob("FP_*.png")]:
        old.unlink()  # ảnh của lần chạy trước không còn khớp với số liệu mới
    order = np.argsort(scores)
    missed = [i for i in order if defect[i] and scores[i] <= threshold]
    rejected = [i for i in order[::-1] if not defect[i] and scores[i] > threshold]
    for name, indices in (("FN", missed), ("FP", rejected)):
        for i in indices[: args.figures]:
            sample = records[i][0]
            path = args.out_dir / f"{name}_{kinds[i]}_{sample.stem}.png"
            save_figure(path, sample, heats[i], threshold)

    print(json.dumps(metrics, indent=2))
    print(f"Đã lưu kết quả vào {args.out_dir}")


if __name__ == "__main__":
    main()
````

- [ ] **Step 7: Chạy đánh giá trên dữ liệu thật** (khoảng 80 giây)

Run: `.venv/bin/python scripts/evaluate_3d.py`
Expected: `"templates": 48`, `"calibration_parts": 274`, `"threshold_mm"` khoảng 0,511; danh sách `"unmeasurable"` không có dòng nào chứa `/good/`.

Đây là lần đầu xem số liệu `test` của cấu hình này. Dù kết quả ra sao cũng ghi lại đúng như vậy, không quay lại chỉnh tham số theo nó. Nếu có mẫu lỗi nào nằm trong `"unmeasurable"`, ghi rõ trong README: mẫu đó không bị báo OK, nhưng cũng không được tính là đã phát hiện.

- [ ] **Step 8: Commit**

```bash
git add src/visionqc/evaluate.py tests/test_evaluate.py scripts/evaluate_3d.py configs/config.yaml
git commit -m "feat: calibrate threshold on held-out good parts and report bounds"
```

---

### Task 4: Bộ tạo lỗi và sự cố giả

**Vì sao:** Dataset không cho biết kích thước từng lỗi, không có sự cố đầu vào và không có lần đo lại. Muốn nói "bắt được lỗi từ mấy mm" thì phải tự tạo lỗi có kích thước biết trước trên mẫu tốt thật.

**Files:**
- Create: `src/visionqc/synthetic.py`
- Test: `tests/test_synthetic.py`

**Interfaces:**
- Consumes: `read_scene`, `plane_frame` từ Task 1; `input_problem` từ Task 2.
- Produces:
  - `add_defect(xyz, kind, diameter, depth, rng) -> (xyz, mask)`, `kind` là `dent`, `bump` hoặc `cut`; `diameter` và `depth` tính bằng mm.
  - `remeasure(xyz, rng) -> xyz`.
  - `INPUT_PROBLEMS: dict[str, Callable[[xyz, rng], xyz]]`, khoá trùng với `reason` của Task 2.

- [ ] **Step 1: Viết test** `tests/test_synthetic.py`:

````python
"""Kiểm thử bộ tạo lỗi và sự cố giả."""

import numpy as np
import pytest

from scenes import make_scene
from visionqc.baseline3d import plane_frame, read_scene
from visionqc.inspection import input_problem
from visionqc.synthetic import INPUT_PROBLEMS, add_defect, remeasure


def _height(xyz: np.ndarray) -> np.ndarray:
    points, valid = plane_frame(xyz)
    height = np.zeros(valid.shape)
    height[valid] = points[:, 2]
    return height


@pytest.mark.parametrize(("kind", "change"), [("dent", -1.0), ("bump", 1.0)])
def test_defect_moves_surface_by_depth_inside_mask_only(kind, change) -> None:
    xyz = make_scene()
    edited, mask = add_defect(xyz, kind, 4.0, 1.0, np.random.default_rng(0))

    moved = _height(edited) - _height(xyz)
    assert mask.any()
    assert moved[mask].mean() == pytest.approx(change, abs=0.05)
    assert np.abs(moved[~mask]).max() < 0.05


def test_cut_removes_material_down_to_ground() -> None:
    edited, mask = add_defect(make_scene(), "cut", 4.0, 0.0, np.random.default_rng(0))

    assert np.abs(_height(edited)[mask]).max() < 0.2


def test_defect_size_matches_requested_diameter() -> None:
    _, mask = add_defect(make_scene(), "dent", 4.0, 1.0, np.random.default_rng(3))
    rows, cols = np.nonzero(mask)

    # bước pixel 0,25 mm; lỗi có thể bị mép vật cắt bớt nên chỉ chặn trên
    assert max(np.ptp(rows), np.ptp(cols)) * 0.25 <= 4.05


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="kind"):
        add_defect(make_scene(), "scratch", 4.0, 1.0, np.random.default_rng(0))


def test_remeasure_keeps_shape_but_changes_pose() -> None:
    xyz = make_scene()
    again = remeasure(xyz, np.random.default_rng(0))

    assert not np.allclose(again, xyz, atol=1e-3)
    assert np.percentile(_height(again), 99) == pytest.approx(8.0, abs=0.2)


@pytest.mark.parametrize("reason", INPUT_PROBLEMS)
def test_each_simulated_problem_is_recognised(reason) -> None:
    xyz = INPUT_PROBLEMS[reason](make_scene(), np.random.default_rng(0))

    assert input_problem(read_scene(xyz)) == reason
````

- [ ] **Step 2: Chạy test, phải thấy lỗi**

Run: `.venv/bin/pytest -q tests/test_synthetic.py`
Expected: `ModuleNotFoundError: No module named 'visionqc.synthetic'`

- [ ] **Step 3: Tạo `src/visionqc/synthetic.py`**

````python
"""Tạo lỗi và sự cố giả từ mẫu tốt thật, để đo khả năng của hệ thống.

Các phép biến đổi dời điểm dọc trục camera (z), đúng cách cảm biến nhìn thấy
một bề mặt lõm, lồi hoặc bị khuyết. Đầu vào và đầu ra là ảnh XYZ tính bằng mét.
"""

from __future__ import annotations

import numpy as np

from visionqc.baseline3d import read_scene
from visionqc.mvtec3d import valid_mask

KINDS = ("dent", "bump", "cut")


def _height_map(xyz: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mask vật, chiều cao (mm) và tọa độ mặt nền (mm) theo từng pixel."""
    scene = read_scene(xyz)
    height = np.zeros(scene.valid.shape)
    height[scene.valid] = scene.points[:, 2]
    ground_xy = np.full((*scene.valid.shape, 2), np.inf)
    ground_xy[scene.valid] = scene.points[:, :2]
    return scene.mask(scene.clusters[0]), height, ground_xy


def add_defect(
    xyz: np.ndarray, kind: str, diameter: float, depth: float, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Thêm một lỗi tròn vào vị trí ngẫu nhiên, trả về ảnh mới và mask lỗi.

    ``cut`` bỏ hết vật liệu xuống tới mặt nền nên không dùng ``depth``.
    """
    if kind not in KINDS:
        raise ValueError(f"kind phải là một trong {KINDS}, nhận {kind!r}")
    part, height, ground_xy = _height_map(xyz)
    allowed = part if kind == "cut" else part & (height > 5.0)
    center = tuple(rng.choice(np.argwhere(allowed)))
    distance = np.linalg.norm(ground_xy - ground_xy[center], axis=-1)
    mask = part & (distance <= diameter / 2)
    shift = {"dent": depth, "bump": -depth, "cut": height[mask]}[kind]
    out = xyz.copy()
    out[mask, 2] += shift / 1000.0
    return out, mask


def remeasure(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Mô phỏng đặt lại sản phẩm rồi đo lại: xoay, nghiêng, dịch, nhiễu, mất điểm."""
    valid = valid_mask(xyz)
    points = xyz[valid].astype(np.float64)
    center = points.mean(axis=0)
    a, b, c = np.radians(rng.uniform([-1, -1, -180], [1, 1, 180]))
    tilt_x = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    tilt_y = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    spin = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    points = (points - center) @ (spin @ tilt_y @ tilt_x).T + center
    points += rng.uniform(-0.005, 0.005, 3)
    points[:, 2] += rng.normal(0.0, 2e-5, len(points))
    points[rng.random(len(points)) < 0.005] = 0.0
    out = np.zeros_like(xyz)
    out[valid] = points
    return out


def empty_tray(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Bỏ sản phẩm ra khỏi khay."""
    part, height, _ = _height_map(xyz)
    out = xyz.copy()
    out[part, 2] += height[part] / 1000.0
    return out


def foreign_block(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Đặt một khối 5×5 mm, cao 6 mm lên khay, tách khỏi sản phẩm."""
    part, _, ground_xy = _height_map(xyz)
    part_xy = ground_xy[part][::20]
    rows, cols = part.shape
    while True:
        row, col = rng.integers(30, rows - 30), rng.integers(30, cols - 30)
        center = ground_xy[row, col]
        if np.isfinite(center).all() and (
            np.linalg.norm(part_xy - center, axis=1).min() > 8.0
        ):
            break
    block = np.abs(ground_xy - center).max(axis=-1) <= 2.5
    out = xyz.copy()
    out[block, 2] -= 0.006
    return out


def lose_points(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Cảm biến mất 40% số điểm trên sản phẩm."""
    part, _, _ = _height_map(xyz)
    out = xyz.copy()
    out[part & (rng.random(part.shape) < 0.4)] = 0.0
    return out


def out_of_view(xyz: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Sản phẩm nằm lệch, một phần ra ngoài khung hình."""
    rows = np.flatnonzero(_height_map(xyz)[0].any(axis=1))
    return xyz[int(rows.mean()) :].copy()


INPUT_PROBLEMS = {
    "no_part": empty_tray,
    "extra_object": foreign_block,
    "missing_points": lose_points,
    "part_out_of_view": out_of_view,
}
````

- [ ] **Step 4: Chạy lại toàn bộ test**

Run: `.venv/bin/pytest -q`
Expected: `54 passed`

- [ ] **Step 5: Commit**

```bash
git add src/visionqc/synthetic.py tests/test_synthetic.py
git commit -m "feat: simulate sized defects, input problems and re-measurement"
```

### Checkpoint B

- [ ] Toàn bộ test đạt, `metrics.json` đã có.
- [ ] Xem số liệu `test` kèm bảng đánh đổi ngưỡng, và xét lại mức `good_keep` nếu cần khác 95%.

---

### Task 5: Đo khả năng thực tế

**Vì sao:** Đây là phần trả lời câu hỏi của kỹ sư chất lượng: lỗi nhỏ đến đâu thì bắt được, đo lại có ra cùng kết quả không, sự cố có bị báo nhầm là OK không.

**Files:**
- Create: `scripts/characterize_3d.py`

**Interfaces:**
- Consumes: `split_train`, `build_templates` từ Task 3; `metrics.json` (khoá `threshold_mm`); `inspect`; `add_defect`, `remeasure`, `INPUT_PROBLEMS` từ Task 4; `upper_bound` từ Task 3.
- Produces: `results/baseline3d/characterization.json` với các khoá `threshold_mm`, `detection` (danh sách `kind`, `depth_mm`, `diameter_mm`, `detected`, `detected_lower_95`), `input_problems`, `repeatability`.

- [ ] **Step 1: Tạo `scripts/characterize_3d.py`**

````python
"""Đo khả năng thực tế của bộ kiểm tra bằng lỗi và sự cố giả trên mẫu validation.

Trả lời ba câu hỏi: lỗi nhỏ đến đâu thì bắt được, đo lại có ra cùng kết quả
không, và đầu vào bất thường có bị báo nhầm là OK không. Cần chạy
evaluate_3d.py trước để có ngưỡng.

Ví dụ:
    python scripts/characterize_3d.py
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse  # noqa: E402
import json  # noqa: E402
from collections import Counter  # noqa: E402
from multiprocessing import get_context  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from evaluate_3d import build_templates, split_train  # noqa: E402
from inspect_dataset import (  # noqa: E402
    DEFAULT_CONFIG,
    DEFAULT_OUT_DIR,
    resolve_dataset_root,
)
from visionqc.baseline3d import Template  # noqa: E402
from visionqc.evaluate import upper_bound  # noqa: E402
from visionqc.inspection import inspect  # noqa: E402
from visionqc.mvtec3d import list_samples, load_xyz  # noqa: E402
from visionqc.synthetic import INPUT_PROBLEMS, add_defect, remeasure  # noqa: E402

DIAMETERS = (2.0, 3.0, 4.0, 6.0)  # mm
SHAPES = (("dent", 1.0), ("bump", 1.0), ("cut", 0.0))  # loại, độ sâu mm
REPEAT_PARTS, REPEATS = 10, 5

_state: dict = {}


def _set_state(templates: list[Template], threshold: float) -> None:
    _state.update(templates=templates, threshold=threshold)


def _run(job: tuple) -> tuple[str, float | None]:
    path, seed, steps = job
    xyz, rng = load_xyz(path), np.random.default_rng(seed)
    for name, *values in steps:
        if name == "defect":
            xyz, _ = add_defect(xyz, *values, rng)
        elif name == "remeasure":
            xyz = remeasure(xyz, np.random.default_rng(1000 + values[0]))
        else:
            xyz = INPUT_PROBLEMS[name](xyz, rng)
    result = inspect(xyz, _state["templates"], _state["threshold"])
    return result.verdict.value, result.score_mm


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR / "baseline3d")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()

    metrics_path = args.out_dir / "metrics.json"
    if not metrics_path.exists():
        raise SystemExit(f"Chưa có {metrics_path}; hãy chạy scripts/evaluate_3d.py trước.")
    threshold = json.loads(metrics_path.read_text())["threshold_mm"]
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    root = resolve_dataset_root(args)
    references, _ = split_train(
        list_samples(root, "train"), config["baseline3d"]["templates"]
    )
    paths = [sample.xyz_path for sample in list_samples(root, "validation")]

    jobs, keys = [], []
    for shape in SHAPES:
        for diameter in DIAMETERS:
            for seed, path in enumerate(paths):
                keys.append(("detect", shape[0], diameter))
                jobs.append((path, seed, [("defect", shape[0], diameter, shape[1])]))
    for problem in INPUT_PROBLEMS:
        for seed, path in enumerate(paths):
            keys.append(("problem", problem, None))
            jobs.append((path, seed, [(problem,)]))
    for state, defect in (("good", []), ("cut 4 mm", [("defect", "cut", 4.0, 0.0)])):
        for part, path in enumerate(paths[:: max(1, len(paths) // REPEAT_PARTS)][:REPEAT_PARTS]):
            for repeat in range(REPEATS):
                keys.append(("repeat", state, part))
                jobs.append((path, part, [*defect, ("remeasure", repeat)]))

    templates = build_templates(references, args.workers)
    with get_context("spawn").Pool(args.workers, _set_state, (templates, threshold)) as pool:
        results = pool.map(_run, jobs, chunksize=2)
    grouped: dict[tuple, list] = {}
    for key, result in zip(keys, results):
        grouped.setdefault(key, []).append(result)

    report: dict = {"threshold_mm": threshold, "detection": [], "input_problems": {}, "repeatability": {}}
    print(f"Ngưỡng {threshold:.3f} mm\n\nTỉ lệ phát hiện theo kích thước lỗi (cận dưới 95%):")
    for shape, depth in SHAPES:
        for diameter in DIAMETERS:
            verdicts = [verdict for verdict, _ in grouped["detect", shape, diameter]]
            missed = verdicts.count("OK")
            entry = {
                "kind": shape,
                "depth_mm": depth or None,
                "diameter_mm": diameter,
                "detected": 1 - missed / len(verdicts),
                "detected_lower_95": 1 - upper_bound(missed, len(verdicts)),
            }
            report["detection"].append(entry)
            print(
                f"  {shape:5s} Ø{diameter:.0f} mm: {entry['detected']:5.0%}"
                f"  (≥ {entry['detected_lower_95']:.0%})"
            )

    print("\nĐầu vào bất thường:")
    for problem in INPUT_PROBLEMS:
        counts = Counter(verdict for verdict, _ in grouped["problem", problem, None])
        report["input_problems"][problem] = dict(counts)
        print(f"  {problem}: {dict(counts)}")

    print("\nĐo lại cùng một sản phẩm:")
    for state in ("good", "cut 4 mm"):
        groups = [value for key, value in grouped.items() if key[:2] == ("repeat", state)]
        spread = [np.std([score for _, score in g if score is not None], ddof=1) for g in groups]
        changed = sum(len({verdict for verdict, _ in g}) > 1 for g in groups)
        report["repeatability"][state] = {
            "score_sd_mm": float(np.sqrt(np.mean(np.square(spread)))),
            "parts_with_changing_verdict": changed,
            "parts": len(groups),
        }
        print(
            f"  {state}: độ lệch chuẩn {report['repeatability'][state]['score_sd_mm']:.3f} mm,"
            f" {changed}/{len(groups)} sản phẩm đổi kết luận"
        )

    path = args.out_dir / "characterization.json"
    path.write_text(json.dumps(report, indent=2))
    print(f"\nĐã lưu {path}")


if __name__ == "__main__":
    main()
````

- [ ] **Step 2: Kiểm tra nhánh báo lỗi khi chưa có ngưỡng**

Run: `.venv/bin/python scripts/characterize_3d.py --out-dir results/khong-ton-tai; echo "exit $?"`
Expected: `Chưa có results/khong-ton-tai/metrics.json; hãy chạy scripts/evaluate_3d.py trước.` và `exit 1`

- [ ] **Step 3: Chạy phép đo thật** (khoảng 2 phút, 644 lần kiểm tra)

Run: `.venv/bin/python scripts/characterize_3d.py`
Expected, với ngưỡng 0,511 mm: 

| Phép đo | Kết quả của bản nháp |
|---|---|
| Khuyết (`cut`) Ø 3 / 4 mm | 97% / 100% |
| Lõm (`dent`) sâu 1 mm, Ø 4 / 6 mm | 82% / 91% |
| Lồi (`bump`) cao 1 mm, Ø 4 / 6 mm | 88% / 94% |
| Bốn loại sự cố | 34/34 `UNMEASURABLE`, không có `OK` |
| Độ lặp lại | khoảng 0,03 mm, 0/10 sản phẩm đổi kết luận |

**Điều kiện bắt buộc:** không loại sự cố nào có kết luận `OK`. Nếu có, dừng lại tìm nguyên nhân gốc trước khi đi tiếp.

- [ ] **Step 4: Commit**

```bash
git add scripts/characterize_3d.py
git commit -m "feat: measure detectable defect size, repeatability and input safety"
```

---

### Task 6: Tài liệu, thư viện và bản giải thích

**Vì sao:** README đang ghi tốc độ chưa rõ điều kiện, roadmap cũ và cài 10 thư viện không dùng tới. Cũng cần tài liệu để giải thích được project.

**Files:**
- Modify: `requirements.txt`, `README.md`
- Create: `docs/giai-thich/giai-doan-1.md`

- [ ] **Step 1: Thay toàn bộ `requirements.txt`** (chỉ những thư viện đang được import, ghim đúng bản đang dùng):

```text
numpy==2.5.5
Pillow==13.0.0
PyYAML==6.0.5
tifffile==2026.12.12
matplotlib==3.11.2
open3d==0.20.0
pytest==9.2.0
```

Run: `.venv/bin/python -m pip install --dry-run --no-deps --no-index -r requirements.txt 2>&1 | grep -c "already satisfied"`
Expected: `7`

- [ ] **Step 2: Đo thời gian mỗi sản phẩm** khi máy rảnh. Lưu đoạn sau vào một file tạm ngoài repo, ví dụ `/tmp/speed.py`:

````python
import sys, time
sys.path.insert(0, "src")
import numpy as np
from visionqc.baseline3d import make_template
from visionqc.inspection import inspect
from visionqc.mvtec3d import list_samples, load_xyz
root = "datasets/mvtec_3d_ad/dowel"
train = list_samples(root, "train")
templates = [make_template(load_xyz(train[i].xyz_path)) for i in np.linspace(0, 287, 48).astype(int)]
times = []
for sample in list_samples(root, "validation"):
    start = time.perf_counter()
    inspect(load_xyz(sample.xyz_path), templates, 0.5)
    times.append(time.perf_counter() - start)
print(f"median {np.median(times):.2f} s, p95 {np.quantile(times, 0.95):.2f} s")
````

Run: `OMP_NUM_THREADS=1 taskset -c 2 .venv/bin/python /tmp/speed.py` rồi `OMP_NUM_THREADS=1 .venv/bin/python /tmp/speed.py`
Expected trên Ryzen 7 5800H: khoảng 0,8 giây trên một nhân và 0,4 giây khi dùng mọi nhân.

- [ ] **Step 3: In các bảng số liệu cho README**

Run:

```bash
.venv/bin/python - <<'EOF'
import json
m = json.load(open("results/baseline3d/metrics.json"))
c = json.load(open("results/baseline3d/characterization.json"))
defects, good = m["TP"] + m["FN"], m["FP"] + m["TN"]
print("| Image AUROC | Bỏ sót | Loại nhầm | Điểm nóng nhất trúng vùng lỗi |\n|---|---|---|---|")
print(f"| {m['image_auroc']:.3f} | {m['FN']}/{defects} (tỉ lệ thật ≤ {m['missed_rate_upper_95']:.1%}) "
      f"| {m['FP']}/{good} (tỉ lệ thật ≤ {m['false_reject_rate_upper_95']:.1%}) | {m['peak_on_defect']:.0%} |")
print("\n| Giữ lại mẫu tốt | Ngưỡng (mm) | Bỏ sót | Loại nhầm |\n|---|---|---|---|")
for t in m["threshold_tradeoff"]:
    print(f"| {t['good_keep']:.0%} | {t['threshold_mm']:.3f} | {t['missed']}/{defects} | {t['false_reject']}/{good} |")
sizes = sorted({d["diameter_mm"] for d in c["detection"]})
print("\n| Loại lỗi giả | " + " | ".join(f"Ø {s:.0f} mm" for s in sizes) + " |\n|---|" + "---|" * len(sizes))
for kind, name in (("dent", "Lõm 1 mm"), ("bump", "Lồi 1 mm"), ("cut", "Khuyết")):
    row = [f"{d['detected']:.0%} (≥ {d['detected_lower_95']:.0%})" for d in c["detection"] if d["kind"] == kind]
    print(f"| {name} | " + " | ".join(row) + " |")
print("\nĐộ lặp lại:", c["repeatability"])
print("Không đo được:", m["unmeasurable"])
EOF
```

- [ ] **Step 4: Sửa `README.md`**

Trước hết, thay câu giới thiệu đầu tiên (đang nói tới ảnh 2D, phần không còn trong phạm vi) bằng: `Kiểm tra lỗi hình học của sản phẩm bằng point cloud (dữ liệu MVTec 3D-AD): so hình dạng với các mẫu tốt, kết luận OK / NG / không đo được, kèm vị trí và kích thước lỗi.` Sau đó:

1. Trong "Trạng thái hiện tại", thay các dòng từ `- [x] Baseline 3D` tới hết danh sách bằng:

```markdown
- [x] Kiểm tra một sản phẩm: OK / NG / không đo được, kèm vị trí và kích thước lỗi.
- [x] Đánh giá: AUROC, FN/FP, bảng đánh đổi ngưỡng, cỡ lỗi phát hiện được, độ lặp lại.
- [ ] Bộ kiểm tra bằng C++.
- [ ] Sản phẩm thứ hai (`cable_gland`), README tiếng Anh, CI.
```

2. Trong "Cấu trúc", dưới `baseline3d.py` thêm `inspection.py` (kiểm tra đầu vào, kết luận) và `synthetic.py` (lỗi và sự cố giả); dưới `evaluate_3d.py` thêm `characterize_3d.py` (cỡ lỗi phát hiện được, độ lặp lại); trong `tests/` thêm `scenes.py`, `test_inspection.py`, `test_synthetic.py`.
3. Xoá đoạn lưu ý về `torch`/`torchvision` trong "Cài đặt".
4. Thay toàn bộ mục "Baseline 3D" bằng nội dung dưới đây, chèn ba bảng của Step 3 vào đúng vị trí ghi trong ngoặc vuông và số đo của Step 2 vào dòng tốc độ:

```markdown
## Kiểm tra sản phẩm

| Kết luận | Ý nghĩa |
|---|---|
| `OK` | Đo được và mọi sai lệch trong ngưỡng |
| `NG` | Đo được và có vùng sai lệch vượt ngưỡng |
| `UNMEASURABLE` | Đầu vào bất thường: khay trống, có vật lạ, sản phẩm ra ngoài khung, mất điểm |

Cách đo:

1. Fit mặt nền, gom các điểm cao hơn 2 mm thành cụm, kiểm tra đầu vào.
2. Khớp ICP với 48 mẫu tốt của `train`, giữ 7 mẫu giống nhất.
3. Đo khoảng cách hai chiều vật ↔ mẫu; mỗi vùng vượt ngưỡng là một lỗi.
4. Ngưỡng giữ lại 95% trong 274 mẫu tốt không dùng làm tham chiếu (`threshold.good_keep`).

### Kết quả trên `test` của `dowel`

[bảng 1]

Đổi ngưỡng thì đánh đổi giữa bỏ sót và loại nhầm:

[bảng 2]

### Lỗi nhỏ đến đâu thì bắt được

Lỗi giả có kích thước biết trước, đặt ngẫu nhiên lên 34 mẫu `validation`. Trong ngoặc là cận dưới 95%:

[bảng 3]

### Giới hạn

- Dữ liệu phòng thí nghiệm, không phải dữ liệu nhà máy. Sự cố và lỗi theo cỡ là giả lập.
- Vết lõm hoặc lồi nông (1 mm) vẫn có thể bị sót dù rộng 6 mm.
- Vật lạ thấp hơn 4 mm trên khay không được phát hiện, vì bản thân mặt khay gợn tới 2,9 mm.
- Kích thước lỗi báo ra là ước lượng, thường nhỏ hơn thật với lỗi nông.
- Mới thử trên một loại sản phẩm.
- Tốc độ (Ryzen 7 5800H, gồm đọc file): [một nhân] và [mọi nhân] giây mỗi sản phẩm.

Chạy lại:
```

Ngay sau đó là khối lệnh:

```bash
.venv/bin/python scripts/evaluate_3d.py
.venv/bin/python scripts/characterize_3d.py
```

5. Thay mục "Roadmap" bằng: `Thiết kế và các giai đoạn tiếp theo: docs/specs/2026-12-24-visionqc-inspection-design.md.`

Run: `grep -nE "validation_keep|PatchCore|PySide6|ONNX|torch|\[bảng|\[một nhân\]|\[mọi nhân\]" README.md; echo "exit $?"`
Expected: chỉ in `exit 1` (không còn nội dung cũ hoặc chỗ chưa điền)

- [ ] **Step 5: Tạo `docs/giai-thich/giai-doan-1.md`**

````markdown
# Giai đoạn 1: giải thích để tự trình bày được

Số liệu chính thức nằm trong README. Tài liệu này giải thích lý do.

## Tóm tắt trong 30 giây

Hệ thống nhận point cloud của một sản phẩm, so hình dạng với các mẫu tốt và trả
về OK, NG hoặc "không đo được". Nó chỉ cần mẫu tốt, vì trong sản xuất mẫu lỗi hiếm
và không ai liệt kê hết được các kiểu lỗi. Điểm số là sai lệch bề mặt tính bằng mm
nên người vận hành hiểu được, và tôi đo được hệ thống bắt được lỗi từ cỡ nào.

## Luồng xử lý

1. **Tìm mặt nền.** Vật chỉ chiếm khoảng 7% số điểm. Nếu khớp ICP cả cảnh, kết quả
   sẽ khớp mặt khay chứ không khớp sản phẩm. Mặt nền được fit lặp bằng bình phương
   tối thiểu, mỗi vòng loại các điểm ở xa.
2. **Gom cụm.** Các điểm cao hơn nền 2 mm được gom theo hình chiếu xuống mặt nền.
3. **Kiểm tra đầu vào.** Bất thường thì dừng ở đây và nêu lý do.
4. **Khớp mẫu.** Khớp thô với 48 mẫu, mỗi mẫu thử hai chiều đầu và đuôi, rồi khớp
   tinh 7 mẫu giống nhất.
5. **Đo sai lệch hai chiều** và tách từng vùng vượt ngưỡng thành một lỗi.

## Câu hỏi thường gặp

**Vì sao đo khoảng cách hai chiều?**
Vật → mẫu cho biết phần thừa hoặc biến dạng. Nhưng nếu sản phẩm bị mất một mảnh,
các điểm còn lại vẫn nằm đúng trên mẫu nên chiều này không thấy gì. Phải đo thêm
mẫu → vật mới thấy chỗ trống.

**Vì sao cần tới 48 mẫu tham chiếu?**
Sản phẩm nằm trên khay ở nhiều góc lăn khác nhau, camera thấy những mặt khác nhau.
Với 3 mẫu, 1% mẫu tốt có điểm trên 1,06 mm; với 48 mẫu còn 0,63 mm. Điểm của mẫu
tốt càng thấp thì ngưỡng càng thấp và bắt được lỗi càng nhỏ.

**Vì sao lấy sai lệch nhỏ nhất trong 7 mẫu?**
Một vị trí chỉ cần giống một mẫu tốt nào đó là chấp nhận được. Mặt trái là lỗi nông
có thể tình cờ giống một mẫu, nên vết lõm 1 mm vẫn có thể bị sót.

**Vì sao không dùng RANSAC để tìm mặt nền?**
Tôi đã dùng. RANSAC của Open3D chạy đa luồng nên cho kết quả hơi khác nhau mỗi lần
dù đặt seed, và có mẫu lệch điểm tới 0,55 mm giữa hai lần chạy. Một máy kiểm tra
đo lại mà ra kết quả khác thì không dùng được. Ở đây mặt nền chiếm đa số điểm nên
bình phương tối thiểu lặp là đủ, và cho kết quả giống hệt nhau. Nếu vật chiếm phần
lớn khung hình thì phải xét lại.

**Vì sao có trạng thái "không đo được"?**
Nếu cảm biến mất điểm mà báo NG thì ta loại một sản phẩm tốt; nếu báo OK thì có thể
để lọt lỗi. Cả hai đều sai, vì thứ hỏng là phép đo chứ không phải sản phẩm.

**Các giới hạn 4 mm, 50 pixel, 5% lấy ở đâu?**
Từ 322 mẫu tốt: mặt khay gợn tới 2,9 mm, điểm bay tối đa 12 pixel, mất điểm tối đa
1,2%. Giới hạn đặt cao hơn các mức này để không báo nhầm.

**AUROC cao vậy có đáng tin không?**
AUROC chỉ nói hệ thống xếp hạng tốt trên bộ dữ liệu này. Nó không nói sẽ chọn ngưỡng
nào và với 26 mẫu tốt thì chưa thể kết luận về tỉ lệ loại nhầm: 0/26 vẫn phù hợp với
tỉ lệ thật tới 10,9%. Vì vậy tôi báo thêm cận tin cậy, bảng đánh đổi ngưỡng và tỉ lệ
phát hiện theo cỡ lỗi.

**Chọn ngưỡng thế nào?**
Ngưỡng là quyết định kinh doanh, không phải kỹ thuật thuần tuý. Bỏ sót đắt thì hạ
ngưỡng và chấp nhận loại nhầm nhiều hơn. Mặc định giữ lại 95% mẫu tốt, nghĩa là
khoảng 5% mẫu tốt sẽ phải xem lại.

**Tỉ lệ phát hiện lỗi 2 mm khoảng 9% nghĩa là gì?**
Gần như không phát hiện được. Khoảng 5% mẫu tốt vốn đã vượt ngưỡng, nên con số này
chủ yếu là báo động có sẵn chứ không phải nhờ thấy lỗi.

**Lỗi giả có thay được lỗi thật không?**
Không. Lỗi giả có hình tròn và cạnh gọn, dùng để biết giới hạn theo kích thước. Kết
quả trên lỗi thật lấy từ tập `test`.

**Điểm yếu lớn nhất là gì?**
Lỗi nông, sản phẩm mềm dễ biến dạng, và lỗi chỉ thấy bằng màu sắc. Phương pháp này
so hình dạng nên không thấy vết bẩn phẳng.

## Tự kiểm tra

1. Nếu bỏ chiều đo mẫu → vật, loại lỗi nào sẽ bị sót?
2. Nếu khay bị nghiêng 5°, bước nào giúp kết quả không đổi?
3. Muốn giảm bỏ sót mà không tăng loại nhầm, nên thử thay đổi gì trước?
````

- [ ] **Step 6: Kiểm tra lần cuối và commit**

Run: `.venv/bin/pytest -q && git status --short`
Expected: `54 passed`; chỉ `README.md`, `requirements.txt` và `docs/giai-thich/` thay đổi.

```bash
git add README.md requirements.txt docs/giai-thich/giai-doan-1.md
git commit -m "docs: report measured capability and explain phase 1"
```

### Checkpoint C: xong giai đoạn 1

- [ ] Đối chiếu từng dòng "Xong khi" của giai đoạn 1 trong spec.
- [ ] Đọc lại `docs/giai-thich/giai-doan-1.md`, sửa chỗ chưa rõ.
- [ ] Viết plan giai đoạn 2 (C++) dựa trên thuật toán đã chốt.

## Rủi ro

| Rủi ro | Ảnh hưởng | Cách xử lý |
|---|---|---|
| Mẫu lỗi thật bị xếp vào `UNMEASURABLE` | Vừa | Liệt kê trong báo cáo; vẫn an toàn vì không ra `OK` |
| Kết quả `test` kém hơn bản baseline | Vừa | Công bố đúng số đo; không chỉnh theo `test` |
| Người đọc hiểu nhầm lỗi giả là lỗi thật | Cao | README ghi rõ là giả lập ở ngay phần kết quả |
