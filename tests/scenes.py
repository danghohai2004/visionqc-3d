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
