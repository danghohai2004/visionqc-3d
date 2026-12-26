"""Ghép nhiều ảnh quét thật của từng sản phẩm thành một khung hình.

Khung ghép không phải ảnh băng chuyền thật: khay phẳng, không có bóng của sản phẩm này đổ
lên sản phẩm kia, và mỗi sản phẩm được chụp từ giữa ảnh của nó.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from visionqc.baseline3d import Limits, Scene, read_scene

MARGIN = 24  # pixel khay thật giữ lại quanh vật, để gợn và bóng che sát vật còn nguyên
DISTANCE = 500.0  # mm từ camera tới khay
TRAY_NOISE = 0.05  # mm


def turn_part(xyz: np.ndarray, turns: int) -> np.ndarray:
    """Xoay cả ảnh quét ``turns`` góc vuông, như khi xoay camera quanh trục nhìn."""
    turned = np.rot90(xyz, turns).copy()
    for _ in range(turns % 4):  # rot90 đưa cột thành hàng ngược: (x, y) → (y, −x)
        turned[..., :2] = np.stack([turned[..., 1], -turned[..., 0]], axis=-1)
    return turned


def compose_frame(
    parts: Sequence[np.ndarray],
    cells: tuple[int, int],
    cell: int,
    turns: Sequence[int],
    gap: int | None = None,
    limits: Limits = Limits(),
    pitch: float | None = None,
) -> tuple[np.ndarray, list[np.ndarray]]:
    """Đặt mỗi sản phẩm vào giữa một ô vuông ``cell`` pixel, theo hàng rồi theo cột.

    Trả về ảnh XYZ (mét) và tâm (hàng, cột) của từng sản phẩm. ``gap`` dời sản phẩm thứ hai
    theo chiều ngang tới khi khe hẹp nhất giữa nó và sản phẩm thứ nhất, tính trên cùng một
    hàng pixel, đúng bằng ``gap``; số âm là đè lên nhau, chỗ đè lấy bề mặt cao hơn.
    ``pitch`` là cỡ pixel (mm) của camera giả; bỏ trống thì lấy theo ảnh đầu tiên. Các khung
    để so với nhau phải dùng chung một số.
    """
    shape = (cells[0] * cell, cells[1] * cell)
    grid, pasted = _place(parts, cells, cell, turns, limits, pitch)
    if gap is not None:
        pasted[1]["corner"][1] -= _gap_between(*pasted[:2]) - gap

    tray = np.stack(np.indices(shape), axis=-1) @ grid
    frame = np.dstack([tray, np.random.default_rng(0).normal(0, TRAY_NOISE, shape)])
    valid, owned = np.ones(shape, dtype=bool), np.zeros(shape, dtype=bool)
    centres = []
    for item in pasted:
        rows, cols = item["part"].shape
        row, col = item["corner"]
        if row < 0 or col < 0 or row + rows > shape[0] or col + cols > shape[1]:
            raise ValueError("Ô quá nhỏ: sản phẩm nằm ngoài khung")
        window = (slice(row, row + rows), slice(col, col + cols))
        moved = item["points"] + np.append(item["corner"] @ grid, 0.0)
        # Khay và bóng che của sản phẩm này không được xoá sản phẩm đã đặt trước.
        higher = item["part"] & (moved[..., 2] > frame[window][..., 2])
        write = np.where(owned[window], higher, True)
        frame[window][write] = moved[write]
        valid[window] = np.where(write, item["valid"], valid[window])
        owned[window] |= item["part"]
        centres.append(np.argwhere(item["part"]).mean(axis=0) + item["corner"])
    # Trở lại hệ camera bằng phép quay (x, z đổi dấu), giữ nguyên chiều đặt trên ảnh.
    camera = (frame * [-1.0, 1.0, -1.0] + [0.0, 0.0, DISTANCE]) / 1000.0
    camera[~valid] = 0.0
    return camera.astype(np.float32), centres


def paint_frame(
    parts: Sequence[np.ndarray],
    colours: Sequence[np.ndarray],
    cells: tuple[int, int],
    cell: int,
    turns: Sequence[int],
    limits: Limits = Limits(),
    pitch: float | None = None,
) -> np.ndarray:
    """Ảnh màu của khung mà ``compose_frame`` ghép từ cùng các tham số (không dời theo ``gap``)."""
    _, pasted = _place(parts, cells, cell, turns, limits, pitch)
    frame = np.empty((cells[0] * cell, cells[1] * cell, 3), np.uint8)
    frame[:] = np.median(colours[0].reshape(-1, 3), axis=0)  # khay chiếm phần lớn ảnh
    for item, colour, turn in zip(pasted, colours, turns):
        row, col = item["corner"]
        rows, cols = item["part"].shape
        inside = item["inside"]
        patch = _blend(np.rot90(colour, turn), item["exact"])
        frame[row : row + rows, col : col + cols][inside] = patch[inside]
    return frame


def _blend(image: np.ndarray, where: np.ndarray) -> np.ndarray:
    """Màu tại các vị trí lẻ, nội suy từ bốn pixel quanh nó.

    Lấy pixel gần nhất thì mép vật bị răng cưa, điều không máy ảnh nào chụp ra; mạng nhìn bề
    mặt coi răng cưa là lỗi và giữ lại gần hết hàng tốt.
    """
    last = np.array(image.shape[:2]) - 1
    where = np.clip(where, 0, last)
    low = np.minimum(where.astype(int), last - 1)
    down, right = np.moveaxis(where - low, -1, 0)[..., None]
    row, col = np.moveaxis(low, -1, 0)
    top = image[row, col] * (1 - right) + image[row, col + 1] * right
    bottom = image[row + 1, col] * (1 - right) + image[row + 1, col + 1] * right
    return np.rint(top * (1 - down) + bottom * down).astype(np.uint8)


def _place(
    parts: Sequence[np.ndarray],
    cells: tuple[int, int],
    cell: int,
    turns: Sequence[int],
    limits: Limits,
    pitch: float | None,
) -> tuple[np.ndarray, list[dict]]:
    """Lưới pixel của khung, và miếng cắt của từng sản phẩm kèm chỗ đặt nó (góc trên bên trái)."""
    pitch = pitch or pixel_pitch(parts[0], limits)
    grid = np.array([[0.0, pitch], [-pitch, 0.0]])
    pasted = []
    for i, (xyz, turn) in enumerate(zip(parts, turns)):
        scene = read_scene(turn_part(xyz, turn), limits)
        patch = _on_grid(scene, _tray_grid(scene), grid)
        middle = np.add(patch["part"].shape, -1) / 2
        target = np.array([(i // cells[1] + 0.5) * cell, (i % cells[1] + 0.5) * cell])
        pasted.append({**patch, "corner": np.round(target - middle).astype(int)})
    return grid, pasted


def pixel_pitch(xyz: np.ndarray, limits: Limits = Limits()) -> float:
    """Cỡ pixel trên mặt khay (mm), trung bình nhân của bước hàng và bước cột."""
    return float(np.sqrt(abs(np.linalg.det(_tray_grid(read_scene(xyz, limits))[:2]))))


def _tray_grid(scene: Scene) -> np.ndarray:
    """Phép affine (hàng, cột, 1) → tọa độ mm trên mặt khay của một ảnh quét, cỡ (3, 2)."""
    tray = scene.points[:, 2] < 2.0
    pixels = np.argwhere(scene.valid)[tray]
    design = np.column_stack([pixels, np.ones(len(pixels))])
    return np.linalg.lstsq(design, scene.points[tray][:, :2], rcond=None)[0]


def _on_grid(scene: Scene, fit: np.ndarray, grid: np.ndarray) -> dict:
    """Cắt vật kèm lề khay, lấy mẫu lại (điểm gần nhất) theo lưới pixel chung của khung.

    Máy quét có bước hàng và bước cột lệch nhau khoảng 1 % và hơi xiên. Dán thẳng các ảnh đã
    xoay thì mỗi ô của khung theo một lưới khác nhau, điều không camera nào chụp ra. Tọa độ
    mm của vật giữ nguyên, chỉ chọn lại pixel nào chứa điểm nào.
    """
    points = np.zeros((*scene.valid.shape, 3))
    points[scene.valid] = scene.points
    part = scene.mask(scene.clusters[0])
    where = np.argwhere(part)
    origin = np.append((where.min(axis=0) + where.max(axis=0)) / 2, 1.0) @ fit
    # Pixel nguồn s và pixel khung g cùng chỉ một chỗ trên khay: s @ J + c = g @ grid + gốc.
    inverse = np.linalg.inv(fit[:2])
    span = (where - where.mean(axis=0)) @ fit[:2] @ np.linalg.inv(grid)
    half = np.ceil(np.abs(span).max(axis=0)).astype(int) + MARGIN
    wanted = np.stack(np.meshgrid(*(np.arange(-n, n + 1) for n in half), indexing="ij"), -1)
    exact = (wanted @ grid + origin - fit[2]) @ inverse
    source = np.rint(exact).astype(int)
    inside = ((source >= 0) & (source < part.shape)).all(axis=-1)
    row, col = np.clip(source, 0, np.array(part.shape) - 1).reshape(-1, 2).T
    taken = points[row, col].reshape(*inside.shape, 3)
    taken[..., :2] -= origin - half @ grid  # gốc là góc trên bên trái của miếng cắt
    valid = scene.valid[row, col].reshape(inside.shape) & inside
    tray = np.stack(np.indices(inside.shape), axis=-1) @ grid
    taken[~inside] = np.dstack([tray, np.zeros(inside.shape)])[~inside]
    return {
        "points": taken,
        "valid": valid | ~inside,  # ngoài ảnh gốc: coi như khay phẳng
        "part": part[row, col].reshape(inside.shape) & inside,
        "exact": exact,  # (hàng, cột) lẻ trong ảnh gốc của từng pixel
        "inside": inside,
    }


def _gap_between(left: dict, right: dict) -> int:
    """Số pixel trống ít nhất giữa hai sản phẩm trên cùng một hàng."""
    first = min(left["corner"][0], right["corner"][0])
    last = max(item["corner"][0] + len(item["part"]) for item in (left, right))
    gaps = []
    for row in range(first, last):
        spans = []
        for item in (left, right):
            line = row - item["corner"][0]
            if 0 <= line < len(item["part"]) and item["part"][line].any():
                spans.append(np.flatnonzero(item["part"][line])[[0, -1]] + item["corner"][1])
        if len(spans) == 2:
            gaps.append(spans[1][0] - spans[0][1] - 1)
    return min(gaps)
