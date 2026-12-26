"""Mạng nhỏ nhìn ảnh màu cùng bản đồ sai lệch để tìm chỗ đáng ngờ trên bề mặt.

Chỉ dùng khi huấn luyện, nên cần requirements-train.txt. Ở trạm kiểm tra, chương trình
C++ đọc file ONNX bằng OpenCV.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import torch
from torch import Tensor, nn
from torch.nn import functional as F
from torch.utils.data import DataLoader, Dataset

from visionqc.camera import degrade
from visionqc.inspection import SURFACE_PIXELS
from visionqc.synthetic import SURFACE_KINDS, paint_defect

MAX_HEAT_MM = 2.0  # lệch hơn mức này thì phép đo hình dạng đã tự loại

LEARNED = ("stain", "patch", "rough", "scratch", "dent", "hollow", "lost")  # các kiểu lỗi giả
SURFACE_SIZES = {  # mm; vết xước tính theo chiều dài
    "stain": (1.5, 8.0),
    "patch": (2.0, 8.0),
    "rough": (2.0, 8.0),
    "scratch": (3.0, 12.0),
}
BATCH = 8
MAX_MARKS = 4  # số vết màu nhiều nhất trên một ảnh học
CROP = 256  # pixel; đủ chứa trọn vật, bỏ bớt khay đen
SHIFT = 20  # pixel; ô cắt lệch ngẫu nhiên quanh tâm vật
VISIBLE_MM = 0.2  # lỗi hình dạng làm bản đồ lệch tăng ít hơn mức này thì bản đồ không cho thấy
VISIBLE_LIGHT = 15  # mức trên 255: ít nhất SURFACE_PIXELS pixel đổi sáng tối chừng này thì ảnh màu cho thấy
LIGHT_STRENGTH = (0.7, 1.3)  # nhân độ gắt của sáng tối quanh vết lõm, vì đèn ở mỗi trạm một khác


def network_input(rgb: np.ndarray, heat: np.ndarray) -> np.ndarray:
    """Ghép ảnh màu (H, W, 3) uint8 và sai lệch (H, W) mm thành (4, H, W) float32."""
    color = rgb.astype(np.float32).transpose(2, 0, 1) / 255
    return np.concatenate([color, np.clip(heat, 0, MAX_HEAT_MM).astype(np.float32)[None]])


def _block(channels_in: int, channels_out: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    for channels in (channels_in, channels_out):
        layers += [
            nn.Conv2d(channels, channels_out, 3, padding=1, bias=False),
            nn.BatchNorm2d(channels_out),
            nn.ReLU(inplace=True),
        ]
    return nn.Sequential(*layers)


class SurfaceNet(nn.Module):
    """U-Net bốn lần giảm cỡ; cạnh ảnh phải chia hết cho 16."""

    def __init__(self, base: int = 12) -> None:
        super().__init__()
        # 16 kênh chậm hơn mức 0,3 giây trên một nhân (docs/thu-nghiem/anh-mau-va-nguoi-xem.md)
        widths = [base * 2**level for level in range(5)]
        self.down = nn.ModuleList(map(_block, [4, *widths[:-1]], widths))
        self.pool = nn.MaxPool2d(2)
        self.up = nn.ModuleList(
            nn.ConvTranspose2d(2 * width, width, 2, stride=2) for width in widths[-2::-1]
        )
        self.merge = nn.ModuleList(_block(2 * width, width) for width in widths[-2::-1])
        self.head = nn.Conv2d(base, 1, 1)
        # Khởi đầu coi gần như mọi pixel là tốt (1% là lỗi), vì lỗi luôn chiếm rất ít pixel.
        nn.init.constant_(self.head.bias, -4.6)

    def forward(self, x: Tensor) -> Tensor:
        """(N, 4, H, W) → logit (N, 1, H, W)."""
        skips = []
        for level, block in enumerate(self.down):
            x = block(self.pool(x) if level else x)
            skips.append(x)
        for up, merge, skip in zip(self.up, self.merge, skips[-2::-1]):
            x = merge(torch.cat([up(x), skip], dim=1))
        return self.head(x)


class _Average(nn.Module):
    """Xác suất lỗi của từng pixel, trung bình của các mạng: (N, 4, H, W) → (N, 1, H, W)."""

    def __init__(self, nets: Sequence[nn.Module]) -> None:
        super().__init__()
        if not nets:
            raise ValueError("Cần ít nhất một mạng")
        if any(net.training for net in nets):
            raise ValueError("Phải gọi net.eval() trước khi dùng mạng")
        self.nets = nn.ModuleList(nets)
        self.eval()  # bộ xuất ONNX trả các mạng về chế độ của lớp này

    def forward(self, x: Tensor) -> Tensor:
        first, *others = (net(x).sigmoid() for net in self.nets)
        return sum(others, first) / len(self.nets)


def export_onnx(
    nets: Sequence[nn.Module], path: Path, size: tuple[int, int] = (400, 400)
) -> None:
    """Ghi các mạng vào một file ONNX mà OpenCV 4.6 đọc được; đầu ra là xác suất trung bình."""
    average = _Average(nets)
    torch.onnx.export(
        average,
        (torch.zeros(1, 4, *size, device=next(average.parameters()).device),),
        str(path),
        input_names=["image"],
        output_names=["probability"],
        opset_version=11,
        dynamo=False,  # bộ xuất mới mặc định ghi opset 18, mới hơn OpenCV 4.6
    )


def _visible(fault, part) -> bool:
    """Lỗi hiện rõ trên ít nhất một đầu vào; dạy lỗi không hiện ở đâu là dạy mạng báo nhầm."""
    change = np.abs(fault.rgb.astype(np.int16) - part.rgb)[fault.mask].max(axis=1)
    return (
        (fault.heat - part.heat)[fault.mask].max() > VISIBLE_MM
        or np.count_nonzero(change >= VISIBLE_LIGHT) >= SURFACE_PIXELS
    )


def draw_example(
    part, others: Sequence, kinds: Sequence[str], rng: np.random.Generator, real: Sequence = ()
) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    """Tạo một ảnh học: các kiểu lỗi có trên ảnh, đầu vào, mask lỗi, mask vật.

    Một phần tư số ảnh là mẫu tốt ``part`` không có lỗi. Ảnh còn lại một nửa là một ảnh lỗi
    thật trong ``real`` (nếu có), một nửa là ``part`` mang lỗi giả: có thể một lỗi hình dạng
    đo sẵn và tới MAX_MARKS vết màu. Mỗi ảnh chỉ một vết thì lỗi quá thưa, mạng học mãi
    không thấy. Các mẫu do ``scripts/train_network.py`` đo; ``others`` để lấy mảnh dán.
    """
    rgb, heat, mask, faults = part.rgb, part.heat, np.zeros_like(part.mask), []
    if rng.random() < 0.25:
        return faults, network_input(rgb, heat), mask, part.mask
    if real and rng.random() < 0.5:
        seen = real[rng.integers(len(real))]
        return [seen.kind], network_input(seen.rgb, seen.heat), seen.defect, seen.mask
    shapes = [
        fault
        for fault in part.shapes
        if fault.kind in kinds and np.isfinite(fault.score) and _visible(fault, part)
    ]
    if shapes and rng.random() < 0.5:
        fault = shapes[rng.integers(len(shapes))]
        heat, mask = fault.heat, fault.mask
        change = fault.rgb.astype(np.float64) - part.rgb
        rgb = np.clip(np.round(part.rgb + rng.uniform(*LIGHT_STRENGTH) * change), 0, 255).astype(np.uint8)
        faults.append(fault.kind)
    surface = [kind for kind in kinds if kind in SURFACE_KINDS]
    for _ in range(rng.integers(0 if faults else 1, MAX_MARKS + 1) if surface else 0):
        kind = str(rng.choice(surface))
        other = others[rng.integers(len(others))]
        donor = (other.rgb, other.mask) if rng.random() < 0.5 else None
        size = rng.uniform(*SURFACE_SIZES[kind])
        rgb, mark = paint_defect(rgb, part.mask, part.ground_xy, kind, size, rng, donor)
        mask = mask | mark
        faults.append(kind)
    return faults, network_input(rgb, heat), mask, part.mask


class _Examples(Dataset):
    """Ảnh học thứ ``i`` chỉ phụ thuộc hạt giống và ``i``, không phụ thuộc số tiến trình."""

    def __init__(
        self, parts: Sequence, kinds: Sequence[str], count: int, seed: int, real: Sequence = ()
    ) -> None:
        self.parts, self.kinds, self.count, self.seed = parts, kinds, count, seed
        self.real = real

    def __len__(self) -> int:
        return self.count

    def __getitem__(self, i: int) -> tuple:
        rng = np.random.default_rng((self.seed, i))
        part = self.parts[rng.integers(len(self.parts))]
        _, x, mask, inside = draw_example(part, self.parts, self.kinds, rng, self.real)
        # Xoay lệch làm ảnh hơi nhòe, nên một nửa chỉ xoay tròn góc vuông để giữ nét.
        turns = rng.integers(4) + rng.uniform() * rng.integers(2)
        center = np.round(np.argwhere(inside).mean(axis=0) + rng.uniform(-SHIFT, SHIFT, 2))
        light = rng.uniform(0.85, 1.15)
        rgb = degrade(np.round(x[:3].transpose(1, 2, 0) * 255).astype(np.uint8), rng)
        return (
            np.concatenate([network_input(rgb, x[3]), mask[None]], dtype=np.float32),
            np.float32(turns),
            center[::-1].astype(np.float32),
            np.float32(light),
        )


def crop_part(images: Tensor, turns: Tensor, centers: Tensor) -> Tensor:
    """Cắt ô vuông quanh ``centers`` (cột, hàng), xoay ``turns`` góc vuông; chỗ trống tô 0."""
    side = images.shape[-1]
    size = min(CROP, side)
    angles, shift = turns * torch.pi / 2, centers * 2 / side - 1
    cos, sin = angles.cos() * size / side, angles.sin() * size / side
    rows = [cos, -sin, shift[:, 0], sin, cos, shift[:, 1]]
    matrix = torch.stack(rows, dim=1).view(-1, 2, 3)
    grid = F.affine_grid(matrix, [*images.shape[:2], size, size], align_corners=False)
    return F.grid_sample(images, grid, align_corners=False)


def _loss(logits: Tensor, target: Tensor) -> Tensor:
    """BCE cho từng pixel, cộng Dice để vết nhỏ không bị nền lấn át."""
    seen = logits.sigmoid()
    overlap = (2 * (seen * target).sum() + 1) / (seen.sum() + target.sum() + 1)
    return F.binary_cross_entropy_with_logits(logits, target) + 1 - overlap


def train(
    parts: Sequence,
    kinds: Sequence[str],
    steps: int,
    seed: int,
    base: int = 12,
    device: str | None = None,
    workers: int = 0,
    real: Sequence = (),
) -> SurfaceNet:
    """Huấn luyện từ đầu. Tốc độ học giảm dần về 0, nên bản học 2.000 bước không phải
    là bản học 4.000 bước dừng giữa chừng.
    """
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(seed)
    net = SurfaceNet(base).to(device).train()
    optimizer = torch.optim.AdamW(net.parameters())
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 2e-3, total_steps=steps)
    scaler = torch.amp.GradScaler(enabled=device == "cuda")
    examples = _Examples(parts, kinds, steps * BATCH, seed, real)
    batches = DataLoader(examples, BATCH, num_workers=workers)
    for batch in batches:
        images, turns, centers, light = (item.to(device) for item in batch)
        images = crop_part(images, turns, centers)
        color = (images[:, :3] * light[:, None, None, None]).clamp(max=1)
        target = (images[:, 4:] > 0.5).float()
        with torch.autocast(device, torch.float16, enabled=device == "cuda"):
            logits = net(torch.cat([color, images[:, 3:4]], dim=1))
        loss = _loss(logits.float(), target)
        optimizer.zero_grad()
        scaler.scale(loss).backward()
        scaler.step(optimizer)
        scaler.update()
        schedule.step()
    return net.eval()


@torch.no_grad()
def probability(nets: Sequence[nn.Module], rgb: np.ndarray, heat: np.ndarray) -> np.ndarray:
    """Xác suất lỗi của từng pixel (H, W), trung bình của các mạng; mạng phải ở chế độ eval()."""
    average = _Average(nets)
    x = torch.from_numpy(network_input(rgb, heat))[None].to(next(average.parameters()).device)
    # Mặc định card tính tích chập bằng số thực rút gọn, đủ lệch để đổi kết luận của mẫu sát ngưỡng.
    with torch.backends.cudnn.flags(enabled=True, allow_tf32=False):
        return average(x)[0, 0].cpu().numpy()
